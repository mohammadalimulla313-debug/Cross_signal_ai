"""Batch 1 independent development cases using the real extractor and engine."""
import json

import pytest
from sqlalchemy import event

from backend.app.models import Relationship
from backend.app.services.entity_extractor import extract_entities_from_text
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.tests.test_corroboration import ingest
from backend.tests.test_cross_channel_baseline import Pair, E, S, C


def values(text, kind):
    hits = extract_entities_from_text(text)
    for h in hits:
        assert text[h["start_offset"]:h["end_offset"]] == h["original_value"]
        assert h["original_value"] in h["supporting_excerpt"]
    return [h["normalized_value"] for h in hits if h["entity_type"] == kind]


@pytest.mark.parametrize("host", ["node.example.in", "up.deep.example.co.in", "x.test",
                                  "one.two.three.example.org", "multi-part.example.invalid"])
def test_hostname_boundaries(host):
    assert values(f"See ({host}).", "domain") == [host]
    path = "/store/Claim?ticket=AbC&count=8"
    for prefix in ("", "https://", "http://"):
        text = f"Open “{prefix}{host.upper()}{path}” today."
        assert values(text, "domain") == [host]
        assert values(text, "url") == [(prefix or "http://")+host+path]


def test_overlaps():
    assert values("Reach one.two@mx.example.in", "url") == []
    text = "See https://a.example.org/go?to=user@sub.example.org&n=9876501234"
    for k in ("phone","email","upi"):
        assert not values(text, k)
    assert values(text, "domain") == ["a.example.org"]
    assert values("Pay 9876501234@fiction", "phone") == []
    assert values("Pay 9876501234@fiction", "upi") == ["9876501234@fiction"]


@pytest.mark.parametrize("label", ["Consignment", "Manifest no.", "Application slip", "Payment ref",
                                    "Incident reference", "Transaction ID", "Docket ref", "Document number"])
@pytest.mark.parametrize("sep", ["/", "-", "_", " "])
def test_reference(label, sep):
    assert values(f"{label}: TK{sep}92R7.", "campaign_reference") == ["TK-92R7"]


@pytest.mark.parametrize("text", ["OTP slip TK92R7", "Verification document TK92R7",
                                   "Manifest 2025/10/31", "Docket 54", "Payment reference INR 9000",
                                   "Application slip FORM-12345", "Manifest 123456789",
                                   "Token reference TK92R7", "Document: annual notice",
                                   "Consignment DD/68/WZ"])
def test_exclude(text):
    assert not values(text, "campaign_reference")


def test_upi_context():
    assert values("UPI ID: Leaf.Store-7@fiction.", "upi") == ["leaf.store-7@fiction"]
    assert values("Use leaf@fiction in the chat", "upi") == []
    assert values("UPI pending. Email: leaf@fiction", "upi") == []
    assert values("UPI help via leaf@fiction.example.org", "upi") == []
    assert values("Pay leaf@fiction.example.org", "email") == ["leaf@fiction.example.org"]
    assert not values("Pay leaf@fiction", "domain")


def test_correlate(test_client):
    pairs = [
        Pair("tenants", False, (E,S), 0, "See team.example.org/a/files", "See team.example.org/b/files"),
        Pair("selectors", False, (E,C), 0, "docs.example.in/view?id=30", "docs.example.in/view?id=31"),
        Pair("provider", False, (E,C), 0, "drive.google.com/file/a", "drive.google.com/file/b"),
        Pair("same", True, (S,C), 1, "drive.google.com/file/az76", "https://drive.google.com/file/az76"),
        Pair("dedicated", True, (S,E), 1, "Visit mv.example.in/reserve", "Open mv.example.in/collect"),
        Pair("nested", True, (E,C), 2, "See bz.example.org/onboard/start", "Open bz.example.org/onboard/finish"),
        Pair("upipay", True, (E,C), 1, "Pay Lotus-7@demo", "UPI beneficiary lotus-7@demo"),
        Pair("unrelated", False, (S,C), 0, "Pay pearl@demo", "Transfer to pearls@demo"),
        Pair("ref", True, (S,C), 96, "Consignment DD/68R/WZ", "Quote dd-68r-wz"),
        Pair("support", True, (S,C), 0, "UPI merchant river@fiction via drive.google.com/u",
             "Pay river@fiction via drive.google.com/v"),
        Pair("common", False, (S,E), 0, "Pay chain@fiction", "UPI merchant chain@fiction"),
        Pair("common2", True, (E,C), 0, "Pay chain@fiction +1 202 555 0127",
             "Transfer to chain@fiction +1 202 555 0127"),
    ]
    _, sessions = test_client
    with sessions() as db:
        keys = ingest(db,pairs)
        run_cross_channel_correlation(db)
    with sessions() as db:
        rows = {(r.report_a_id,r.report_b_id):r for r in db.query(Relationship)}
        for key,p in keys.items():
            assert (key in rows) == p.related, p.scenario
            if not p.related:
                continue
            rel = rows[key]
            assert rel.status == "candidate"
            evidence = [i for i in rel.evidence_items if i.evidence_type=="shared_entity"]
            if p.scenario in ("same","dedicated"):
                assert len(evidence)==1
            if p.scenario in ("upipay","common2"):
                item, = [e for e in evidence if e.indicator_value.startswith("upi:")]
                detail = json.loads(item.details_json)
                assert detail["frequent"] == (p.scenario=="common2")
                assert detail["source_a"]["original"] in detail["excerpt_a"]
                assert "UPI destination" in rel.explanation_text
        def reads(selection):
            seen = []
            def count(conn,cursor,sql,*args):
                if sql.lstrip().upper().startswith("SELECT"):
                    seen.append(sql)
            bind = db.get_bind()
            event.listen(bind, "before_cursor_execute", count)
            try:
                run_cross_channel_correlation(db,report_ids=selection)
            finally:
                event.remove(bind, "before_cursor_execute", count)
            return len(seen)
        assert reads(list(next(k for k,v in keys.items() if v.scenario=="same"))) == reads(None) > 0
