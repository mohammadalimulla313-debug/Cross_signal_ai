"""Report independent predictions, including misses, without fitting the detector."""
from backend.app.models import Relationship
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.tests.test_corroboration import ingest
from backend.tests.frozen_references import FROZEN


def test_reference_evaluation(test_client):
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
            print("Reference evaluation", pair.scenario, pair.related, key in active)
