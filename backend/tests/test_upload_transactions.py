"""Check committed upload state from sessions independent of each request."""

import hashlib
import json
from pathlib import Path

import pytest

from backend.app.api.routes import reports
from backend.app.config import get_settings
from backend.app.core.permissions import create_access_token
from backend.app.models import (
    AuditLog, Entity, EvidenceIntegrity, Notification, ProcessingJob, Report,
    ReportEntity, TimelineEvent, User,
)
from backend.app.services import file_processor

FIRST = "Verify delivery at https://parcel.example.com/claim"
SECOND = "Contact billing@example.org about your invoice"
ERROR = "Report content must be at least 3 characters"


@pytest.fixture
def uploads(test_client):
    client, sessions = test_client
    with sessions() as db:
        user = db.query(User).filter_by(role="investigator").one()
        client.headers["Authorization"] = f"Bearer {create_access_token(user)}"
    return client, sessions, Path(get_settings().upload_dir)


def csv_file(*rows, name="reports.csv"):
    return name, ("content\n" + "\n".join(rows) + "\n").encode(), "text/csv"


def upload(client, *rows):
    return client.post("/api/reports/upload", data={"channel": "sms"}, files={"file": csv_file(*rows)})


def assert_failed(sessions, directory, message):
    with sessions() as db:
        for model in (Report, Entity, ReportEntity, EvidenceIntegrity, TimelineEvent):
            assert db.query(model).count() == 0, model.__name__
        assert not list(directory.iterdir())
        job = db.query(ProcessingJob).one()
        assert (job.status, job.error_message) == ("failed", message)
        assert db.query(Notification).filter_by(category="upload_failed").count() == 1
        assert db.query(AuditLog).filter_by(action="report_ingested").count() == 0
        assert db.query(AuditLog).filter_by(action="upload_failed", target_id=str(job.id)).count() == 1


@pytest.mark.parametrize("position", [0, 1, 2], ids=["first", "middle", "last"])
def test_invalid_row_rolls_back_whole_csv(uploads, position):
    client, sessions, directory = uploads
    rows = [FIRST, SECOND]
    rows.insert(position, "x")
    response = upload(client, *rows)
    assert response.status_code == 422
    assert response.json() == {"detail": ERROR}
    assert_failed(sessions, directory, ERROR)


def test_valid_csv_and_corrected_retry(uploads):
    client, sessions, directory = uploads
    assert upload(client, FIRST, "x").status_code == 422
    assert_failed(sessions, directory, ERROR)

    response = upload(client, FIRST, SECOND)
    assert response.status_code == 200
    body = response.json()
    assert body["uploaded_count"] == 2 and body["duplicates_detected"] == 0
    stored, = directory.iterdir()
    payload = csv_file(FIRST, SECOND)[1]
    assert stored.read_bytes() == payload
    with sessions() as db:
        rows = db.query(Report).order_by(Report.id).all()
        assert [r.original_content for r in rows] == [FIRST, SECOND]
        assert [r.id for r in rows] == [r["id"] for r in body["reports"]]
        assert all(r.duplicate_of_report_id is None for r in rows)
        assert db.query(Entity).filter_by(normalized_value="billing@example.org").one()
        for row in rows:
            assert db.query(ReportEntity).filter_by(report_id=row.id).count() > 0
            assert db.query(TimelineEvent).filter_by(report_id=row.id, event_type="report_ingested").one()
            evidence = db.query(EvidenceIntegrity).filter_by(report_id=row.id).one()
            assert Path(evidence.stored_filename) == stored
            assert evidence.sha256_hash == hashlib.sha256(payload).hexdigest()
        assert db.query(AuditLog).filter_by(action="report_ingested").count() == 2
        assert db.query(ProcessingJob).filter_by(status="failed").count() == 1
        job = db.query(ProcessingJob).filter_by(job_uid=body["job_uid"]).one()
        assert job.status == "completed" and json.loads(job.result_json) == {"uploaded_count": 2}


def test_exception_after_flushed_writes(uploads, monkeypatch):
    client, sessions, directory = uploads

    def interrupt(db, job_id, result):
        assert db.query(Report).count() == db.query(EvidenceIntegrity).count() == 2
        assert len(list(directory.iterdir())) == 1
        raise RuntimeError("interrupted before completion")

    monkeypatch.setattr(reports, "complete_job", interrupt)
    with pytest.raises(RuntimeError, match="interrupted before completion"):
        upload(client, FIRST, SECOND)
    assert_failed(sessions, directory, "interrupted before completion")


def test_collision_preserves_existing_upload(uploads, monkeypatch):
    client, sessions, directory = uploads
    assert upload(client, FIRST).status_code == 200
    stored, = directory.iterdir()
    with sessions() as db:
        original = db.query(Report).one().report_uid
    monkeypatch.setattr(file_processor, "sanitize_filename", lambda name: stored.name)
    with pytest.raises(FileExistsError):
        upload(client, SECOND)
    assert list(directory.iterdir()) == [stored]
    assert stored.read_bytes() == csv_file(FIRST)[1]
    with sessions() as db:
        assert db.query(Report).one().report_uid == original
        assert db.query(EvidenceIntegrity).count() == 1
        assert db.query(ProcessingJob).filter_by(status="failed").count() == 1


def test_mixed_batch_commits_only_whole_files(uploads, monkeypatch):
    client, sessions, directory = uploads
    classify = reports.classify_report

    def interrupt(db, report):
        if report.original_content == "Interrupt this row":
            raise RuntimeError("classification interrupted")
        return classify(db, report)

    monkeypatch.setattr(reports, "classify_report", interrupt)
    files = [
        csv_file(FIRST, name="first.csv"),
        csv_file(SECOND, "x", name="invalid.csv"),
        csv_file(FIRST, "Interrupt this row", name="interrupted.csv"),
        csv_file(SECOND, name="last.csv"),
    ]
    response = client.post("/api/reports/batch-upload", data={"channel": "sms"},
                           files=[("files", item) for item in files])
    assert response.status_code == 200
    body = response.json()
    assert body["errors"] == [
        {"filename": "invalid.csv", "error": ERROR},
        {"filename": "interrupted.csv", "error": "classification interrupted"},
    ]
    assert body["uploaded_count"] == 2 and body["duplicates_detected"] == 0
    assert [r["filename"] for r in body["reports"]] == ["first.csv", "last.csv"]
    with sessions() as db:
        rows = db.query(Report).order_by(Report.id).all()
        assert [r.id for r in rows] == [r["id"] for r in body["reports"]]
        assert {Path(r.stored_file_path) for r in rows} == set(directory.iterdir())
        assert {p.read_bytes() for p in directory.iterdir()} == {files[0][1], files[-1][1]}
        assert db.query(EvidenceIntegrity).count() == 2
        assert db.query(AuditLog).filter_by(action="report_ingested").count() == 2
        assert db.query(AuditLog).filter_by(action="upload_failed").count() == 2
        assert db.query(Notification).filter_by(category="upload_failed").count() == 2
        job = db.query(ProcessingJob).one()
        assert job.status == "completed"
        assert json.loads(job.result_json) == {"uploaded_count": 2, "errors": 2}
