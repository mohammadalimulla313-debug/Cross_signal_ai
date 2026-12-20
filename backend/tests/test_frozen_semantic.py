"""Evaluation only. Print all classifications without fitting to outcomes."""
from backend.app.models import Relationship
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.tests.frozen_semantic import FROZEN
from backend.tests.test_corroboration import ingest


def test_frozen_semantic(test_client):
    _, sessions = test_client
    with sessions() as db:
        keys = ingest(db, FROZEN)
        result = run_cross_channel_correlation(db)
    with sessions() as db:
        active = {(r.report_a_id, r.report_b_id): r.id
                  for r in db.query(Relationship).filter_by(status="candidate")}
        assert set(active.values()) == set(result["relationship_ids"])
        assert len(keys) == len(FROZEN)
        for key, pair in keys.items():
            print("Frozen", pair.scenario, "same" if pair.channels[0] == pair.channels[1] else "cross",
                  pair.related, key in active)
