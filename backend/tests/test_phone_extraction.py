"""Synthetic format probes. No subscriber lookups or message delivery."""
import json
import pytest

from backend.app.config import get_settings
from backend.app.models import Entity, Relationship, ReportEntity
from backend.app.services.entity_extractor import extract_entities_from_text
from backend.app.services.entity_normalizer import normalize_phone
from backend.app.services.correlation_engine import run_cross_channel_correlation
from backend.tests.test_corroboration import ingest
from backend.tests.test_cross_channel_baseline import Pair, E, S, C


def phones(text):
    return [e for e in extract_entities_from_text(text) if e["entity_type"] == "phone"]


@pytest.fixture
def india(monkeypatch):
    monkeypatch.setitem(vars(get_settings()), "default_phone_region", "IN")


@pytest.mark.parametrize("raw", [
    "9876501234", "98765 01234", "98765-01234", "987 650 1234",
    "+919876501234", "+91 98765 01234", "+91-98765-01234", "(+91) 98765 01234",
    "(91)-98765-01234", "09876501234", "0 98765 01234", "0-98765-01234",
    "91 98765 01234", "91-98765-01234",
])
def test_india(india, raw):
    text = f"Desk: {raw}, ask for a callback."
    hit, = phones(text)
    assert hit["normalized_value"] == "+919876501234"
    assert text[hit["start_offset"]:hit["end_offset"]] == raw == hit["original_value"]
    assert raw in hit["supporting_excerpt"] and hit["extraction_method"] == "regex_phone"
    assert normalize_phone(hit["normalized_value"]) == ("+919876501234", False)


@pytest.mark.parametrize("text", [
    "", None, "98765", "0000000000", "+91 12345 67890", "+91 09876501234",
    "1111111111", "123456789012345", "928-9876501234-55", "123 9876501234 123",
    "OTP: 9876501234", "9876501234 is your verification code", "Authentication code 9876501234",
    "Bank account no. 9876501234", "A/C: 9876501234", "Txn ID #9876501234",
    "Transaction number: 9876501234", "Reference: 9876501234", "PIN code 9876501234",
    "2025-11-01 12:50:00", "Timestamp: 1762000000", "₹ 9876501234", "9876501234 INR",
    "Rs. 9876501234", "https://example.org/9876501234", "9876501234@example.org",
    "id9876501234", "++91 9876501234", "Call +91-98765--01234",
    "+1 20255501234", "9876501234 rupees", "Date: 2025123112",
])
def test_exclusions(india, text):
    assert not phones(text)


def test_unscoped_and_international(monkeypatch):
    monkeypatch.setitem(vars(get_settings()), "default_phone_region", "")
    assert normalize_phone("9876501234") == ("local:9876501234", False)
    for value in ("local:9876501234", "+919876501234", "+449876501234", "+12025550124"):
        assert normalize_phone(value)[0] == value
    assert normalize_phone("not a number") == ("", False)
    assert normalize_phone("+1 (800) 555-0134") == ("+18005550134", True)
    assert normalize_phone("1-202-555-0124") == ("+12025550124", False)
    assert phones("Call (202) 555-0124")[0]["normalized_value"] == "local:2025550124"


def test_adjacent_reference(india):
    hit, = phones("File WX58QP7 +1 202 555 0147")
    assert hit["normalized_value"] == "+12025550147"


def test_cross_channel_identity(india, test_client):
    _, sessions = test_client
    with sessions() as db:
        keys = ingest(db, [
            Pair("contact", True, (E,S), 6, "Help 98765 01234, repeat 98765-01234", "Dial +91 9876501234"),
            Pair("other", False, (C,E), 1, "Agent: (+91) 98765 01235", "Office +44 98765 01234"),
        ])
        a,b = keys
        assert run_cross_channel_correlation(db)["pairs_evaluated"] == 6
    with sessions() as db:
        rel, = db.query(Relationship).all()
        assert (rel.report_a_id, rel.report_b_id) == a and rel.status == "candidate"
        entity = db.query(Entity).filter_by(normalized_value="+919876501234").one()
        links = db.query(ReportEntity).filter_by(entity_id=entity.id).all()
        assert len(links) == 3 and {x.report_id for x in links} == set(a)
        assert db.query(Entity).filter_by(entity_type="phone").count() == 3
        item, = [e for e in rel.evidence_items if e.evidence_type=="shared_entity"]
        assert item.entity_id == entity.id
        data = json.loads(item.details_json)
        assert "98765" in data["excerpt_a"] and "+91" in data["excerpt_b"]
        rarity = rel.rarity_score
        run_cross_channel_correlation(db, report_ids=list(a))
        assert rel.rarity_score == rarity and rarity > 0
