"""Development checks for contextual references, rarity and persisted provenance."""
import json
import pytest
from sqlalchemy import event

from backend.app.models import Relationship, ReportEntity
from backend.app.services.entity_extractor import extract_entities_from_text
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.tests.test_corroboration import ingest
from backend.tests.test_cross_channel_baseline import Pair, E, S, C


def refs(text):
    return [h for h in extract_entities_from_text(text) if h["entity_type"] == "campaign_reference"]


@pytest.mark.parametrize("text", [
    "", " ", None, "ref: A--D", "ref: 32", "file KYC", "reference: pending",
    "file 2026-10-01", "reference 20260101T140000Z", "Payment ref $780.50",
    "Reference USD-7500", "reference +1 212 555 0123", "file: help9P2@example.org",
    "Ref: https://sample.example.org/asset", "ref BZ91K8.example.org",
    "Reference SW1A1AA", "ref K1A0B1", "ref: 12345", "OTP reference VX73NL8",
    "Verification code VX73NL8", "Use VX73NL8 as your verification code",
    "employee reference VX73NL8", "Case ID CASE-12345", "Ref: ABC-123", "Item VX73NL8",
    "reference 123456", "file LOG-IN", "reference: XXXXXX",
])
def test_exclusions(text):
    assert refs(text) == []


def test_original_entities_and_offsets():
    text = "Use reference #BrZ – 9VQ. Contact sun@stone.example.org or +1 212 555 0186."
    hit, = refs(text)
    assert hit["normalized_value"] == "BRZ-9VQ"
    assert text[hit["start_offset"]:hit["end_offset"]] == hit["original_value"] == "BrZ – 9VQ"
    assert {"phone", "email", "domain"} <= {h["entity_type"] for h in extract_entities_from_text(text)}


def test_reference_pairs(test_client):
    _, sessions = test_client
    cases = [
        Pair("mixed", True, (E,S), 90, "Application ID: KZ72LG4. Quote KZ72LG4.", "Mention kz72lg4 to collect."),
        Pair("format", True, (S,C), 90, "Transaction ref: JNQ - 8PX", "Use jnq_8px at reception"),
        Pair("alpha", True, (E,C), 90, "Incident BRT-MAPLE", "Cite brt-maple tomorrow"),
        Pair("different", False, (E,S), 0, "File VX79RS8", "Quote VX79SR8"),
        Pair("instructions", False, (C,S), 0, "Use KP-7RX8", "Mention KP-7RX8"),
        Pair("admin", False, (S,S), 0, "Form reference RP85QA6", "Employee reference RP85QA6"),
    ]
    with sessions() as db:
        keys = ingest(db, cases)
        run_cross_channel_correlation(db)
    with sessions() as db:
        rows = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
        for key, pair in keys.items():
            assert (key in rows) == pair.related, pair.scenario
            if not pair.related:
                continue
            row = rows[key]
            assert row.status == "candidate"
            item, = [e for e in row.evidence_items if e.evidence_type == "shared_entity"]
            data = json.loads(item.details_json)
            assert data["document_frequency"] == 2 and not data["frequent"]
            assert data["normalized"] in row.explanation_text
            assert item.indicator_value == "campaign_reference:" + data["normalized"]
            for side, text in zip("ab", (pair.left, pair.right)):
                src = data["source_" + side]
                assert text[src["start"]:src["end"]] == src["original"]
                assert src["original"] in data["excerpt_" + side]
                assert data["excerpt_" + side] in text
        assert db.query(ReportEntity).filter_by(report_id=next(iter(keys))[0],
                                               entity_type="campaign_reference").count() == 2


def test_prevalence_and_queries(test_client):
    _, sessions = test_client
    cases = [
        Pair("rare", True, (E,S), 0, "File RW96TG5", "Mention RW96TG5"),
        Pair("shared", True, (S,C), 0, "File TX54NG9 +1 312 555 0141", "Ref TX54NG9 +1 312 555 0141"),
        Pair("common", False, (C,E), 0, "File TX54NG9", "Reference TX54NG9"),
    ]
    with sessions() as db:
        rare, shared, common = ingest(db, cases)
        run_cross_channel_correlation(db)
        def reads(ids):
            statements = []
            def capture(conn, cursor, sql, *args):
                if sql.lstrip().upper().startswith("SELECT"):
                    statements.append(sql)
            engine = db.get_bind()
            event.listen(engine, "before_cursor_execute", capture)
            try:
                run_cross_channel_correlation(db, report_ids=list(ids))
            finally:
                event.remove(engine, "before_cursor_execute", capture)
            return len(statements)
        small, large = reads(shared), reads(rare + shared + common)
        print("Reference SELECTs for 1 and 15 pairs", small, large)
        assert small == large > 0
        rows = {(r.report_a_id, r.report_b_id): r for r in db.query(Relationship)}
        assert common not in rows
        def reference(pair):
            return next(e for e in rows[pair].evidence_items if e.indicator_value.startswith("campaign_reference:"))
        assert reference(shared).rarity_weight < reference(rare).rarity_weight
        details = json.loads(reference(shared).details_json)
        assert details["document_frequency"] == 4 and details["frequent"]


def test_reference_lifecycle(test_client):
    _, sessions = test_client
    with sessions() as db:
        pair, = ingest(db, [Pair("original", True, (E,S), 2, "Payment ref PL4JK89", "Mention PL4JK89")])
        rid, = run_cross_channel_correlation(db)["relationship_ids"]
        row = db.get(Relationship, rid)
        evidence = {e.id for e in row.evidence_items}
        extra, = ingest(db, [Pair("reuse", False, (C,C), 0, "File PL4JK89", "Incident PL4JK89")])
        run_cross_channel_correlation(db, report_ids=list(pair))
        assert row.status == "suppressed" and "frequent reference" in row.explanation_text
        assert {e.id for e in row.evidence_items} == evidence
        # Simulate corrected extraction on the two additional synthetic reports.
        db.query(ReportEntity).filter(ReportEntity.report_id.in_(extra),
                                      ReportEntity.entity_type == "campaign_reference").delete()
        db.commit()
        assert run_cross_channel_correlation(db, report_ids=list(pair))["relationship_ids"] == [rid]
        assert row.status == "candidate"
