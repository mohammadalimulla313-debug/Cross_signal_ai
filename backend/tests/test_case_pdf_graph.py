"""Check the graph summary printed in case exports against known evidence."""

import base64
import re
import zlib

import pytest

from backend.app.core.permissions import create_access_token
from backend.app.models import CaseReport, Entity, InvestigationCase, Relationship, Report, ReportEntity, User


def pdf_stats(response):
    """Read the ASCII graph summary from ReportLab's PDF page streams."""
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    pages = []
    for stream in re.findall(rb"\bstream\r?\n(.*?)endstream", response.content, re.S):
        if stream.rstrip().endswith(b"~>"):
            stream = base64.a85decode(stream.rstrip(), adobe=True)
        pages.append(zlib.decompress(stream) if stream.startswith(b"x") else stream)
    matches = re.findall(
        rb"Graph nodes: (\d+), Edges: (\d+), Connected components: (\d+)\.",
        b"\n".join(pages),
    )
    assert len(matches) == 1
    return tuple(map(int, matches[0]))


def add_reports(db, associations):
    entities = {e.normalized_value: e for e in db.query(Entity)}
    ids = {}
    for name, domains in associations.items():
        report = Report(report_uid=name, channel="sms", original_content=name, content_hash=name)
        db.add(report)
        db.flush()
        ids[name] = report.id
        for domain in domains:
            if domain not in entities:
                entities[domain] = Entity(entity_type="domain", normalized_value=domain, canonical_sample=domain)
            db.add(ReportEntity(report=report, entity=entities[domain], entity_type="domain", original_value=domain))
    return ids


def link(db, a, b, score):
    db.add(Relationship(report_a_id=a, report_b_id=b, channel_pair="sms", overall_score=score,
                        priority_tier="high"))


@pytest.fixture
def investigations(test_client):
    client, sessions = test_client
    with sessions() as db:
        user = db.query(User).filter_by(role="investigator").one()
        client.headers["Authorization"] = f"Bearer {create_access_token(user)}"
        ids = add_reports(db, {
            "A1": ["alpha.test", "shared.test"], "A2": ["alpha.test"],
            "B1": ["shared.test", "beta.test"], "B2": ["gamma.test"], "B3": ["delta.test"],
        })
        link(db, ids["A1"], ids["A2"], 0.75)
        link(db, ids["B1"], ids["B2"], 0.85)
        link(db, ids["A2"], ids["B1"], 0.80)  # Cross-case edge belongs to neither PDF.
        cases = {}
        for name, members in {"A": ["A1", "A2"], "B": ["B1", "B2", "B3"],
                              "empty": [], "single": ["B1"]}.items():
            case = InvestigationCase(case_uid=name, title=name)
            db.add(case)
            db.flush()
            cases[name] = case.id
            db.add_all(CaseReport(case_id=case.id, report_id=ids[key]) for key in members)
        db.commit()
    return client, sessions, cases


def add_unrelated_pair(sessions):
    with sessions() as db:
        ids = add_reports(db, {"X": ["outside.test"], "Y": []})
        # This newer pair ranks first in the global graph.
        link(db, ids["X"], ids["Y"], 0.99)
        db.commit()


@pytest.mark.parametrize("name, expected", [
    ("A", (4, 4, 1)),  # Two reports, two domains, three domain links and one report pair.
    ("B", (7, 5, 2)),  # B3 and its domain form a separate component.
    ("empty", (0, 0, 0)),
    ("single", (3, 2, 1)),
])
def test_case_pdf_graph_scope(investigations, name, expected):
    client, sessions, cases = investigations
    add_unrelated_pair(sessions)
    response = client.get(f"/api/exports/case/{cases[name]}/pdf")
    assert pdf_stats(response) == expected


def test_graph_only_exports_ignore_new_global_evidence(investigations):
    client, sessions, cases = investigations

    def summaries():
        return [
            pdf_stats(client.post("/api/exports/pdf", json={"case_id": cases[name], "sections": ["graph"]}))
            for name in ("A", "B")
        ]

    before = summaries()
    add_unrelated_pair(sessions)
    assert summaries() == before == [(4, 4, 1), (7, 5, 2)]


def test_global_graph_still_includes_all_associations(investigations):
    client, sessions, _ = investigations
    add_unrelated_pair(sessions)
    response = client.get("/api/graph")
    assert response.status_code == 200
    graph = response.json()
    stats = graph["stats"]
    assert (stats["node_count"], stats["edge_count"], stats["connected_components"]) == (13, 12, 3)
    labels = {node["id"]: node["label"] for node in graph["nodes"]}
    edges = {(labels[e["source"]], labels[e["target"]]) for e in graph["edges"]}
    assert {("A1", "shared.test"), ("B1", "shared.test"), ("A2", "B1"), ("X", "Y")} <= edges
