"""Fixed-corpus regressions for correlation document frequency."""

import math
from datetime import datetime, timezone

import pytest
from sqlalchemy import event

from backend.app.core.permissions import create_access_token
from backend.app.models import Entity, Relationship, RelationshipEvidence, Report, ReportEntity, User
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.app.services.entity_normalizer import normalize_entity


def make_report(index):
    # Identical semantic input and timestamps isolate the indicator component.
    return Report(
        report_uid=f"sample-{index}", channel="sms" if index % 2 else "email",
        dataset_classification="public" if 2 <= index < 6 else "synthetic",
        original_content="Verify your delivery details", content_hash=str(index),
        report_timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def corpus(test_client):
    client, sessions = test_client
    with sessions() as db:
        reports = [make_report(i) for i in range(10)]
        db.add_all(reports)
        for kind, raw, indices in [
            ("domain", "www.rare.test", [0, 1]),
            ("url", "https://rare.test/access", [0, 1]),
            ("domain", "frequent.test", [2, 3, 4, 5, 8, 8, 8, 9]),
            ("domain", "bit.ly", [6, 7]),
        ]:
            value, common = normalize_entity(kind, raw)
            entity = Entity(entity_type=kind, canonical_sample=raw, normalized_value=value,
                            is_common_indicator=common, frequency=len(indices))
            for i in indices:
                db.add(ReportEntity(report=reports[i], entity=entity, entity_type=kind, original_value=raw))
        db.commit()
        ids = [r.id for r in reports]
        user = db.query(User).filter_by(role="investigator").one()
        client.headers["Authorization"] = f"Bearer {create_access_token(user)}"
    return client, sessions, ids


def run_pair(corpus, pair, **selection):
    client, sessions, _ = corpus
    response = client.post("/api/correlation/run", json={"min_score": 0, **selection})
    assert response.status_code == 200
    result = response.json()
    assert set(result) == {"pairs_evaluated", "relationships_saved", "relationship_ids"}
    with sessions() as db:
        row = db.query(Relationship).filter_by(report_a_id=pair[0], report_b_id=pair[1]).one()
        assert row.id in result["relationship_ids"]
        shared = db.query(RelationshipEvidence).filter_by(relationship_id=row.id, evidence_type="shared_entity").all()
        assert len(shared) == (1 if row.rarity_score else 0)
        assert bool(row.exact_entity_score) == bool(shared)
        if shared:
            assert shared[0].rarity_weight == row.rarity_score
        for value in (row.exact_entity_score, row.rarity_score, row.semantic_score, row.temporal_score,
                      row.threat_intel_score, row.overall_score):
            assert 0 <= value <= 1
        return row.rarity_score, row.overall_score


def test_selection_does_not_change_global_rarity(corpus):
    _, _, ids = corpus
    pair = ids[8:10]
    scores = [
        run_pair(corpus, pair),
        run_pair(corpus, pair, report_ids=pair),
        run_pair(corpus, pair, dataset_classification="synthetic"),
        run_pair(corpus, pair, limit_reports=2),
    ]
    expected = round(math.log1p(10 / 7) / math.log1p(10), 4)
    assert scores[0][0] == expected  # Eight links, six distinct reports.
    assert scores == [scores[0]] * 4


def test_rare_common_and_unshared_indicators(corpus):
    _, _, ids = corpus
    rare, frequent, flagged, unrelated = [
        run_pair(corpus, pair, report_ids=pair)
        for pair in (ids[:2], ids[8:10], ids[6:8], [ids[0], ids[9]])
    ]
    raw = math.log1p(10 / 3) / math.log1p(10)
    assert rare[0] == round(raw, 4)
    assert flagged[0] == round(raw * 0.15, 4)
    assert unrelated[0] == 0
    assert rare[0] > frequent[0] > flagged[0]
    assert rare[1] > frequent[1]


def test_rescoring_keeps_review_and_other_evidence_without_per_pair_reads(corpus):
    _, sessions, ids = corpus
    with sessions() as db:
        run_cross_channel_correlation(db, min_score=0)
        reviewed = db.query(Relationship).filter_by(report_a_id=ids[8], report_b_id=ids[9]).one()
        reviewed.status = "confirmed"
        other = db.query(Relationship).filter_by(report_a_id=ids[0], report_b_id=ids[1]).one()
        other_evidence = {e.id for e in other.evidence_items}
        assert other_evidence
        db.commit()

    def count_reads(selection):
        reads = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                reads.append(statement)

        with sessions() as db:
            engine = db.get_bind()
            event.listen(engine, "before_cursor_execute", capture)
            try:
                run_cross_channel_correlation(db, report_ids=selection, min_score=0)
            finally:
                event.remove(engine, "before_cursor_execute", capture)
        return len(reads)

    # One versus 28 existing pairs, both excluding the first two reports.
    assert 0 < count_reads(ids[8:]) == count_reads(ids[2:])
    with sessions() as db:
        pair = db.get(Relationship, reviewed.id)
        assert pair.status == "confirmed"
        assert sorted(e.evidence_type for e in pair.evidence_items) == ["semantic", "shared_entity", "temporal"]
        assert {e.id for e in db.get(Relationship, other.id).evidence_items} == other_evidence


@pytest.mark.parametrize("size", [0, 1])
def test_insufficient_population(test_client, size):
    _, sessions = test_client
    with sessions() as db:
        if size:
            db.add(make_report(0))
            db.commit()
        result = run_cross_channel_correlation(db)
        assert result == {"pairs_evaluated": 0, "relationships_saved": 0, "relationships": []}
        assert db.query(Relationship).count() == 0
