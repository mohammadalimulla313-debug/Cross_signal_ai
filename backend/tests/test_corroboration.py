"""Task 3B.2A operational checks and independent synthetic evaluation."""

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from backend.app.api.routes.correlation import list_correlation_results
from backend.app.services.graph_builder import build_evidence_graph
from backend.app.models import AuditLog, Entity, Relationship, RelationshipEvidence, ReportEntity, User
from backend.app.services.correlation_engine import record_analyst_decision, run_cross_channel_correlation
from backend.app.services.file_processor import ingest_report_record
from backend.tests.held_out_corroboration import HELD_OUT
from backend.tests.test_cross_channel_baseline import Pair, E, S, C, baseline


def ingest(db, pairs):
    keys = {}
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for i, pair in enumerate(pairs):
        ids = []
        for side, text in enumerate((pair.left, pair.right)):
            report = ingest_report_record(
                db, original_content=text, channel=pair.channels[side],
                filename=f"example-{i}-{side}.txt", source_type="synthetic_dataset",
                dataset_classification="synthetic",
                report_timestamp=start + timedelta(days=i * 30, hours=side * pair.hours),
            )
            ids.append(report.id)
        keys[tuple(ids)] = pair
    db.commit()
    return keys


def test_original_comparison(baseline):
    with (Path(__file__).parent / "synthetic_3b1" / "pairs.csv").open() as stream:
        original = {row["scenario"]: row for row in csv.DictReader(stream)}
    assert len(original) == len(baseline) == 36
    for row in baseline:
        old = original[row["scenario"]]
        assert row["expected"] == int(old["expected"])
        if row["candidate"] != int(old["candidate"]):
            print("Changed", row["scenario"], old["outcome"], row["outcome"])
        if old["final"]:
            assert row["final"] == float(old["final"])
        if old["outcome"] == "FP" and old["saved_evidence"]:
            assert row["outcome"] == "TN"


def test_held_out(test_client):
    _, sessions = test_client
    with sessions() as db:
        keys = ingest(db, HELD_OUT)
        result = run_cross_channel_correlation(db)
    with sessions() as db:
        saved = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
        assert set(result["relationship_ids"]) == {r.id for r in saved.values()}
        links = {(link.report_id, link.entity_id) for link in db.query(ReportEntity)}
        for key, rel in saved.items():
            for item in rel.evidence_items:
                if item.evidence_type == "shared_entity":
                    assert all((rid, item.entity_id) in links for rid in key)
        for key, pair in keys.items():
            print("Held-out", pair.scenario, pair.related, key in saved)
        for group in ("all", "cross", "same"):
            subset = [k for k, p in keys.items() if group == "all" or
                      (p.channels[0] == p.channels[1]) == (group == "same")]
            truth = [keys[k].related for k in subset]
            actual = [k in saved for k in subset]
            tn, fp, fn, tp = confusion_matrix(truth, actual, labels=[False, True]).ravel()
            p, r, f, _ = precision_recall_fscore_support(truth, actual, average="binary", zero_division=0)
            print("Synthetic held-out", group, "TP TN FP FN P R F1 Acc FPR",
                  tp, tn, fp, fn, p, r, f, (tp + tn) / len(subset), fp / (fp + tn))


def test_common_evidence(test_client):
    _, sessions = test_client
    script = "DHL collect the missing customs duty immediately"
    pairs = [
        Pair("bank", False, (E, S), 0, "Citibank interest rates revised", "Citibank prize draw now open"),
        Pair("public", False, (C, C), 0, "UPS vacation hold set", "UPS job slots available"),
        Pair("links", False, (E, C), 0, "IRS fees https://t.co/fictionOne", "IRS news https://t.co/fictionTwo"),
        Pair("bare", False, (S, S), 0, "Amazon PayPal Microsoft", "Amazon PayPal Microsoft"),
        Pair("provider", False, (E, S), 0, "Rent qline47@gmail.com", "Festival treewind84@gmail.com"),
        Pair("storage", False, (E, E), 0, "Agenda https://drive.google.com/a", "Photo https://drive.google.com/b"),
        Pair("recipient", True, (S, C), 1, "Pay dunecrest62@gmail.com", "Refund via dunecrest62@gmail.com"),
        Pair("greeting", False, (S, S), 0, "Apple thanks you", "Apple thanks you"),
        Pair("phone", True, (S, C), 2, "DHL call +1 202 555 0182", "DHL hotline +1-202-555-0182"),
        Pair("pay", True, (E, E), 3, "IRS pay tax@levy.example.org", "IRS send to tax@levy.example.org"),
        Pair("dual", True, (C, E), 4, "Use https://gate.example.net/a +1 312 555 0181",
             "Call +1-312-555-0181 or https://gate.example.net/a"),
        Pair("script", True, (S, E), 1, script, script.upper()),
    ]
    with sessions() as db:
        keys = ingest(db, pairs)
        run_cross_channel_correlation(db)
    with sessions() as db:
        saved = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
        for key, pair in keys.items():
            assert (key in saved) == pair.related, pair.scenario
            if pair.related:
                rel = saved[key]
                kinds = [e.indicator_value.split(":")[0] for e in rel.evidence_items
                         if e.evidence_type == "shared_entity"]
                if pair.scenario == "dual":
                    assert len(kinds) == 2 and "phone" in kinds
                elif pair.scenario == "script":
                    assert "corroborated" in rel.explanation_text
                elif pair.scenario == "recipient":
                    assert "email" in kinds
                else:
                    assert "organisation" in kinds
                    assert ("email" if pair.scenario == "pay" else "phone") in kinds


def test_unlisted_organisation_and_reactivation(test_client):
    _, sessions = test_client
    with sessions() as db:
        ids, = ingest(db, [Pair("new-org", False, (S, E), 0,
                                "Windgrove dividend", "Windgrove staff meeting")])

        # Supply extracted links directly so the test is independent of optional NER.
        def link(kind, value):
            entity = Entity(entity_type=kind, canonical_sample=value, normalized_value=value,
                            is_common_indicator=False, frequency=2)
            for rid in ids:
                db.add(ReportEntity(report_id=rid, entity=entity, entity_type=kind, original_value=value))
            db.commit()

        link("organisation", "Windgrove")
        assert not run_cross_channel_correlation(db, min_score=0)["relationships_saved"]
        old = Relationship(report_a_id=ids[0], report_b_id=ids[1], channel_pair="email <-> sms",
                           overall_score=0.3, priority_tier="low", explanation_text="Previous")
        db.add(old)
        db.commit()
        run_cross_channel_correlation(db)
        assert old.status == "suppressed"
        link("phone", "+14155550189")
        assert run_cross_channel_correlation(db)["relationship_ids"] == [old.id]
        assert old.status == "candidate"
        assert len([e for e in old.evidence_items if e.evidence_type == "shared_entity"]) == 2


def test_rescore_history(test_client):
    _, sessions = test_client
    with sessions() as db:
        pairs = [Pair(str(i), False, (E, S), 0, f"USPS stamp offer {i}", f"USPS customs notice {i}")
                 for i in range(4)]
        keys = ingest(db, pairs)
        analyst = db.query(User).filter_by(role="investigator").one()
        history = {}
        for key, decision in zip(keys, ("candidate", "confirmed", "rejected", "needs_review")):
            # Seed an older stored candidate, including its supporting evidence.
            row = Relationship(report_a_id=key[0], report_b_id=key[1], channel_pair="email <-> sms",
                               overall_score=0.2, priority_tier="minimal", explanation_text="Original")
            row.evidence_items.append(RelationshipEvidence(evidence_type="temporal", indicator_value="same hour"))
            db.add(row)
            db.flush()
            if decision != "candidate":
                record_analyst_decision(db, row.id, decision=decision, analyst=analyst, reason="Review")
            history[row.id] = (decision, row.evidence_items[0].id)
        db.commit()
        for _ in range(2):
            assert not run_cross_channel_correlation(db)["relationships_saved"]
    with sessions() as db:
        log = db.query(AuditLog).filter_by(action="correlation_run").order_by(AuditLog.id.desc()).first()
        excluded = json.loads(log.details_json)["excluded_existing"]
        graph = build_evidence_graph(db)
        visible = {edge.get("relationship_id") for edge in graph["edges"]}
        options = dict(db=db, min_score=0, limit=50, offset=0)
        assert list_correlation_results(**options)["total"] == 3
        assert list_correlation_results(status="suppressed", **options)["total"] == 1
        for rid, (decision, eid) in history.items():
            assert (rid in visible) == (decision != "candidate")
            row = db.get(Relationship, rid)
            assert "Common indicators" in excluded[str(rid)]
            assert [item.id for item in row.evidence_items] == [eid]
            if decision == "candidate":
                assert row.status == "suppressed"
                assert row.explanation_text.count("Suppressed") == 1
            else:
                assert row.status == decision and row.explanation_text == "Original"
                assert [item.decision for item in row.decisions] == [decision]



def test_changed_evidence_archived_once(test_client):
    _, sessions = test_client
    with sessions() as db:
        ingest(db, [Pair("host", True, (S, E), 1, "Visit https://claims.example.net/a",
                         "Apply https://claims.example.net/b")])
        run_cross_channel_correlation(db)
        rel = db.query(Relationship).one()
        analyst = db.query(User).filter_by(role="investigator").one()
        record_analyst_decision(db, rel.id, decision="confirmed", analyst=analyst, reason="Verified")
        prior = {item.id for item in rel.evidence_items}
        # More reports change global rarity without changing the reviewed pair.
        ingest(db, [Pair("other", False, (C, S), 1, "Season schedule updated", "New piano lessons")])
        for _ in range(2):
            run_cross_channel_correlation(db, report_ids=[rel.report_a_id, rel.report_b_id])
            assert all(e.rarity_weight == rel.rarity_score for e in rel.evidence_items
                       if e.evidence_type == "shared_entity")
    with sessions() as db:
        logs = db.query(AuditLog).filter_by(action="correlation_run").order_by(AuditLog.id.desc()).all()
        assert json.loads(logs[0].details_json)["prior_evidence"] == []
        archived = json.loads(logs[1].details_json)["prior_evidence"]
        assert {item["id"] for item in archived} == prior
        row = db.query(Relationship).one()
        assert row.status == "confirmed" and len(row.decisions) == 1
        assert len(row.evidence_items) == len(prior)
