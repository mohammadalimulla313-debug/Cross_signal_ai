"""Comprehensive 28-domain test suite for CrossSignal AI backend."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.permissions import seed_default_users
from backend.app.database import Base, get_db
from backend.app.main import create_app
from backend.app.services.dataset_service import (
    load_synthetic_benchmark_records,
    train_classifier_from_labelled_data,
)
from backend.app.services.email_parser import parse_eml_bytes
from backend.app.services.entity_extractor import extract_entities_from_text
from backend.app.services.entity_normalizer import normalize_entity
from backend.app.services.file_processor import parse_uploaded_payload
from backend.app.services.semantic_similarity import SEMANTIC_ENGINE
from backend.app.utils.validators import validate_upload_file


@pytest.fixture()
def test_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_crosssignal.db"
    test_engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    from backend.app.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "export_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(settings, "model_dir", str(tmp_path / "models"))
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(settings, "require_auth", True)
    settings.ensure_directories()

    import backend.app.main as main_mod
    monkeypatch.setattr(main_mod, "bootstrap_initial_workspace", lambda db: {"bootstrapped": False})

    db_seed = TestingSessionLocal()
    seed_default_users(db_seed)
    db_seed.close()

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal


def test_parsers_validation_and_normalization():
    eml = (
        b"From: alerts@evil-bank.xyz\r\n"
        b"To: victim@example.com\r\n"
        b"Subject: Urgent Lock\r\n"
        b"Date: Mon, 12 Oct 2026 09:15:00 +0000\r\n"
        b"Content-Type: text/html; charset=utf-8\r\n\r\n"
        b"<html><body><script>alert(1)</script><p>Verify at https://evil-bank.xyz/login</p></body></html>"
    )
    parsed = parse_eml_bytes(eml)
    assert "alerts@evil-bank.xyz" in parsed["text"]
    assert "alert(1)" not in parsed["text"]
    assert parsed["report_timestamp"] is not None

    sms_csv = b"content,sender,timestamp\n\"USPS parcel fee $3.50 at http://usps-fee.xyz\",\"+19175550101\",\"2026-10-12 10:00:00\"\n"
    sms_rows = parse_uploaded_payload("sms.csv", sms_csv, "sms")
    assert len(sms_rows) == 1
    assert "usps-fee.xyz" in sms_rows[0]["original_content"]

    call_txt = b"Caller (+1-312-555-0194): Calling from Bank of America fraud desk regarding $450.00."
    call_rows = parse_uploaded_payload("call.txt", call_txt, "call_transcript")
    assert len(call_rows) == 1
    assert call_rows[0]["metadata"]["preserved_speakers"] is True

    with pytest.raises(Exception):
        validate_upload_file("malware.exe", b"MZ", 1024)
    with pytest.raises(Exception):
        validate_upload_file("empty.txt", b"", 1024)

    ents = extract_entities_from_text(
        "Email alerts@evil-bank.xyz or visit https://www.evil-bank.xyz/auth before October 12, 2026 to pay $450.00. Call +1-800-555-0100."
    )
    types = {e["entity_type"] for e in ents}
    assert {"email", "url", "domain", "date", "amount", "phone"}.issubset(types)
    norm_dom, is_short = normalize_entity("domain", "WWW.Evil-Bank.XYZ/path")
    assert norm_dom == "evil-bank.xyz" and is_short is False
    _, is_shortener = normalize_entity("domain", "bit.ly")
    assert is_shortener is True


def test_auth_rbac_pipeline_integrity_search_and_exports(test_client):
    client, SessionMaker = test_client

    # Health is public
    h = client.get("/api/health")
    assert h.status_code == 200
    assert "subsystems" in h.json()

    # Protected route requires auth -> 401
    assert client.get("/api/reports").status_code == 401

    # Login as viewer, investigator, administrator
    viewer_tok = client.post("/api/auth/login", json={"email": "viewer@crosssignal.ai", "password": "Viewer@123"}).json()["access_token"]
    inv_tok = client.post("/api/auth/login", json={"email": "investigator@crosssignal.ai", "password": "Investigator@123"}).json()["access_token"]
    admin_tok = client.post("/api/auth/login", json={"email": "admin@crosssignal.ai", "password": "Admin@123"}).json()["access_token"]

    viewer_hdr = {"Authorization": f"Bearer {viewer_tok}"}
    inv_hdr = {"Authorization": f"Bearer {inv_tok}"}
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    assert client.get("/api/auth/me", headers=viewer_hdr).json()["role"] == "viewer"
    # Viewer blocked from mutating endpoints -> 403
    assert client.post(
        "/api/reports/text",
        json={"content": "Test message", "channel": "sms"},
        headers=viewer_hdr,
    ).status_code == 403

    # Seed synthetic benchmark & train TF-IDF + LogisticRegression
    db = SessionMaker()
    try:
        syn = load_synthetic_benchmark_records(db)
        assert syn["loaded"] >= 18
        ml = train_classifier_from_labelled_data(db)
        assert ml["accuracy"] >= 0.65
    finally:
        db.close()

    # Duplicate detection & file upload
    up = client.post(
        "/api/reports/upload",
        files={"file": ("sample.txt", b"USPS delivery alert: visit https://usps-parcel-hub.xyz/confirm now", "text/plain")},
        data={"channel": "sms", "dataset_classification": "synthetic"},
        headers=inv_hdr,
    )
    assert up.status_code == 200
    assert up.json()["uploaded_count"] == 1

    # Evidence integrity listing & SHA-256 verification
    ev_list = client.get("/api/evidence", headers=inv_hdr).json()["items"]
    assert len(ev_list) >= 1
    ev_ver = client.post(f"/api/evidence/{ev_list[0]['id']}/verify", headers=inv_hdr)
    assert ev_ver.status_code == 200
    assert ev_ver.json()["verification_status"] == "verified"

    # Global search
    srch = client.get("/api/search?q=usps-parcel-hub.xyz", headers=viewer_hdr)
    assert srch.status_code == 200
    assert srch.json()["total"] >= 1

    # Saved investigation views
    sv = client.post(
        "/api/views",
        json={"name": "High Priority SMS", "target_section": "correlation", "filters": {"priority_tier": "high"}},
        headers=inv_hdr,
    )
    assert sv.status_code == 200
    assert len(client.get("/api/views", headers=viewer_hdr).json()["items"]) == 1

    # Correlation run (never auto-confirms) + notifications
    corr_run = client.post("/api/correlation/run", json={"min_score": 0.12, "limit_reports": 50}, headers=inv_hdr)
    assert corr_run.status_code == 200
    assert corr_run.json()["relationships_saved"] >= 2

    notifs = client.get("/api/notifications", headers=inv_hdr).json()
    assert len(notifs["items"]) >= 1

    rels = client.get("/api/correlation/results?limit=50", headers=inv_hdr).json()["items"]
    assert all(r["status"] == "candidate" for r in rels)

    # Analyst decision + audit log
    dec = client.post(
        f"/api/correlation/{rels[0]['id']}/decision",
        json={"decision": "confirmed", "analyst_name": "Lead Investigator", "reason": "Shared unique phishing domain"},
        headers=inv_hdr,
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "confirmed"

    # Clusters, Cases, Custom PDF sections, CSVs, Backup
    clu = client.post("/api/clusters/generate?min_score=0.40", headers=inv_hdr).json()
    assert clu["generated_count"] >= 1

    case_res = client.post(
        "/api/cases",
        json={"title": "Case Alpha", "description": "Cross-channel", "lead_analyst": "Lead Investigator", "report_ids": clu["items"][0]["report_ids"], "cluster_ids": [clu["items"][0]["id"]]},
        headers=inv_hdr,
    ).json()
    pdf_res = client.get(f"/api/exports/case/{case_res['id']}/pdf?sections=summary,reports,decisions,limitations", headers=inv_hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"

    assert client.get("/api/exports/clusters/csv", headers=viewer_hdr).status_code == 200
    assert client.get("/api/exports/timeline/csv", headers=viewer_hdr).status_code == 200
    assert client.get("/api/exports/cases/csv", headers=viewer_hdr).status_code == 200

    # Backup requires admin
    assert client.post("/api/system/backup", headers=inv_hdr).status_code == 403
    bk = client.post("/api/system/backup", headers=admin_hdr)
    assert bk.status_code == 200
    assert bk.json()["size_bytes"] > 0

    # SSRF check on TI
    assert client.post("/api/intelligence/lookup", json={"indicator": "http://127.0.0.1/secret", "indicator_type": "url"}, headers=inv_hdr).status_code == 422

    # Audit log check
    aud = client.get("/api/audit", headers=admin_hdr)
    assert aud.status_code == 200
    assert len(aud.json()["items"]) >= 3

    # Aggregated Analytics endpoints
    ar = client.get("/api/analytics/reports", headers=viewer_hdr)
    ac = client.get("/api/analytics/correlation", headers=viewer_hdr)
    ae = client.get("/api/analytics/entities", headers=viewer_hdr)
    am = client.get("/api/analytics/models", headers=viewer_hdr)
    assert ar.status_code == 200 and ar.json()["record_count"] >= 18
    assert ac.status_code == 200 and len(ac.json()["channel_heatmap"]) == 9
    assert ae.status_code == 200 and ae.json()["record_count"] >= 5
    assert am.status_code == 200 and am.json()["latest_classifier"]["available"] is True
