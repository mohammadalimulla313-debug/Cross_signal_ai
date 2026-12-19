"""Regression checks against the synthetic 3B.1 run."""

import json

from backend.app.models import Entity, RelationshipEvidence, ReportEntity
from backend.tests.test_cross_channel_baseline import baseline


def test_no_new_classification_errors(baseline):
    # Preserve correct 3B.1 decisions while allowing fixes to known errors.
    # These exceptions never change labels or remove pairs from metrics.
    known = {
        "FN": {"grant-reference", "wallet-reference", "supplier-transfer", "call-bail"},
        "FP": {"unrelated-bank", "generic-kyc", "shortener-prize-vs-rent",
               "shared-retailer", "card-script", "shared-software-brand",
               "independent-deliveries", "email-brand", "sms-login", "call-bank"},
    }
    for outcome, scenarios in known.items():
        errors = {row["scenario"] for row in baseline if row["outcome"] == outcome}
        assert errors <= scenarios


def test_shared_indicator_provenance(baseline, test_client):
    rows = {row["scenario"]: row for row in baseline}
    assert len(rows) >= 30
    # A URL and its derived domain count as one host.
    assert rows["job-portal"]["exact"] == rows["tax-domain"]["exact"]
    assert len(rows["job-portal"]["saved_evidence"].split(";")) == 1

    _, sessions = test_client
    with sessions() as db:
        excerpts = {(link.report_id, link.entity_id): link.supporting_excerpt
                    for link in db.query(ReportEntity)}
        seen = set()
        for item in db.query(RelationshipEvidence).filter_by(evidence_type="shared_entity"):
            entity = db.get(Entity, item.entity_id)
            assert item.indicator_value == f"{entity.entity_type}:{entity.normalized_value}"
            rel = item.relationship_ref
            details = json.loads(item.details_json)
            assert details["excerpt_a"] == excerpts[rel.report_a_id, entity.id]
            assert details["excerpt_b"] == excerpts[rel.report_b_id, entity.id]
            assert entity.entity_type not in {"amount", "date"}
            key = (rel.id, details["dedup_key"])
            assert key not in seen
            seen.add(key)
        assert seen
