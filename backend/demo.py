"""Run with python -m backend.demo verify or serve. No workspace survives exit."""
import argparse
from contextlib import contextmanager
import csv
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import secrets
import socket
import tempfile
import threading
import time

import httpx
import uvicorn

from .demo_data import reports
from .isolated_workspace import configure

EMAIL = "investigator@training.example"


@contextmanager
def server(port):
    # Start the same import target as the normal repository-root command.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
        config = uvicorn.Config("backend.app.main:app", host="127.0.0.1", port=port,
                                loop="asyncio", access_log=False)
        service = uvicorn.Server(config)
        thread = threading.Thread(target=service.run, kwargs={"sockets":[listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 45
            while not service.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("Uvicorn startup failed")
                time.sleep(.1)
            with httpx.Client(base_url=f"http://127.0.0.1:{listener.getsockname()[1]}",
                              trust_env=False, timeout=httpx.Timeout(180,connect=4)) as client:
                yield client
        finally:
            service.should_exit = True
            thread.join(timeout=60)
            if thread.is_alive():
                raise RuntimeError("Server failed to stop")


@contextmanager
def local_wakeup():
    """Exercise ASGI directly on Windows hosts denying even socketpair loopback."""
    import asyncio
    from contextlib import ExitStack
    from unittest.mock import patch

    def wakeup(loop):
        import msvcrt
        from asyncio.windows_utils import PipeHandle, pipe
        reader, writer = pipe(overlapped=(True, False))
        loop._ssock = PipeHandle(reader)
        fd = msvcrt.open_osfhandle(writer, os.O_WRONLY | os.O_BINARY)
        loop._csock = os.fdopen(fd, "wb", buffering=0)
        loop._csock.send = loop._csock.write
        loop._internal_fds += 1

    with ExitStack() as stack:
        if os.name == "nt":
            stack.enter_context(patch.object(asyncio.ProactorEventLoop, "_make_self_pipe", wakeup))
        yield


@contextmanager
def asgi_server(port):
    from fastapi.testclient import TestClient
    from .app.main import app
    with local_wakeup(), TestClient(app) as client:
        yield client


def seed(password):
    from .app.core.permissions import hash_password
    from .app.database import SessionLocal
    from .app.models import Report, User
    from .app.ml.train_classifier import train_and_save_classifier
    from .app.services.dataset_service import SYNTHETIC_CROSS_CHANNEL_CORPUS, EXTRA_BENIGN_TRAINING_SAMPLES
    with SessionLocal() as db:
        if db.query(User).count() or db.query(Report).count():
            raise RuntimeError("Refusing to initialize a populated workspace")
        db.add(User(email=EMAIL, role="investigator", full_name="Demo Investigator",
                    password_hash=hash_password(password), is_active=True))
        training = [(r["text"],r["label"]) for r in SYNTHETIC_CROSS_CHANNEL_CORPUS]
        training.extend((text,"non_suspicious") for text in EXTRA_BENIGN_TRAINING_SAMPLES)
        result = train_and_save_classifier(db, training, dataset_scope="demo_training_only")
        print("Isolated binary classifier", result["confusion_matrix"], flush=True)


def login(client, password):
    response = client.post("/api/auth/login", json=dict(email=EMAIL,password=password))
    client.headers["Authorization"] = "Bearer " + response.raise_for_status().json()["access_token"]


def upload(client):
    rows = list(reports())
    start = datetime(2026, 4, 6, 9, tzinfo=timezone.utc)
    ids = []
    for channel in ("email","sms","call_transcript"):
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["content","timestamp"])
        for index, (source,text) in enumerate(rows[:-1]):
            if source == channel:
                writer.writerow([text,(start + timedelta(hours=index*2)).isoformat()])
        result = client.post("/api/reports/upload",files={"file":(channel+".csv",stream.getvalue().encode(),"text/csv")},
                             data={"channel":channel,"dataset_classification":"synthetic"}).raise_for_status().json()
        assert result["duplicates_detected"] == 0
        ids.extend(r["id"] for r in result["reports"])
    last = client.post("/api/reports/text",json=dict(channel=rows[-1][0], content=rows[-1][1],
                       report_timestamp=(start+timedelta(hours=94)).isoformat())).raise_for_status().json()
    ids.append(last["id"])
    assert len(set(ids)) == len(rows)
    return ids


def workflow(client, password, verify):
    from .app.database import SessionLocal
    from .app.models import Report, Relationship, InvestigationCase, AnalystDecision, TimelineEvent
    from .app.services.semantic_similarity import SEMANTIC_ENGINE
    from .app.services import entity_extractor

    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").raise_for_status().json()
    if verify:
        Path(__file__).with_name("openapi.json").write_text(
            json.dumps(schema, indent=2, ensure_ascii=False)+"\n", encoding="utf8")
    assert client.get("/api/health").json()["database"] == "connected"
    assert client.get("/api/reports").status_code == 401
    login(client,password)
    assert client.get("/api/reports/999999").status_code == 404
    assert client.get("/api/graph").json()["nodes"] == []
    ids = upload(client)
    assert client.get("/api/entities").json()["total"] > 0
    assert client.get("/api/dashboard/overview").is_success
    result = client.post("/api/correlation/run",json={"include_threat_intel":False}).raise_for_status().json()
    assert result["pairs_evaluated"] == len(ids)*(len(ids)-1)//2
    health = client.get("/api/health").json()["subsystems"]["semantic_model"]
    if verify:
        assert health["active"] == os.environ["SEMANTIC_PROVIDER"] and not health["fallback"], health
        assert entity_extractor._SPACY_NLP is not None
        if health["active"] != "tfidf":
            assert SEMANTIC_ENGINE.encoded_count == len(ids)
    graph = client.get("/api/graph?limit_reports=100").raise_for_status().json()
    assert any(e["relationship_id"] for e in graph["edges"])
    clusters = client.post("/api/clusters/generate").raise_for_status().json()
    campaigns = client.post("/api/campaigns/analyse").raise_for_status().json()["items"]
    multi = [c for c in campaigns if c["channel_diversity"] == 3]
    if len(multi) < 2:
        raise RuntimeError("Expected multiple recovered three-channel examples")
    print("Reports",len(ids),"relationships",result["relationships_saved"],"clusters",clusters["generated_count"],
          "campaigns",len(campaigns),"three-channel",len(multi),"semantic",health, flush=True)
    with SessionLocal() as db:
        assert db.query(Report).filter(Report.classification_label.isnot(None)).count() == len(ids)
        assert db.query(Relationship).count() == result["relationships_saved"]
    if verify:
        group = multi[0]["report_ids"]
        case = client.post("/api/cases", json=dict(title="Classroom investigation",
            description="Isolated synthetic case",lead_analyst="Demo Investigator",
            report_ids=group,cluster_ids=[])).raise_for_status().json()
        links = client.get("/api/correlation/results?limit=200").json()["items"]
        rel = next(r for r in links if {r["report_a_id"],r["report_b_id"]} <= set(group))
        assert rel["evidence_items"] and rel["semantic_model_version"] == health["detail"]
        decision = client.post(f"/api/correlation/{rel['id']}/decision",json={
            "decision":"confirmed","reason":"Synthetic investigator checked the supporting evidence."})
        assert decision.raise_for_status().json()["status"] == "confirmed"
        events = client.get(f"/api/timeline?report_id={rel['report_a_id']}").json()["items"]
        assert any(e["event_type"] == "analyst_decision" for e in events)
        pdf = client.get(f"/api/exports/case/{case['id']}/pdf?sections=summary,reports,graph,decisions,limitations")
        assert pdf.raise_for_status().content.startswith(b"%PDF")
        with SessionLocal() as db:
            assert db.get(InvestigationCase, case["id"])
            assert db.get(Relationship,rel["id"]).status == "confirmed"
            assert db.query(AnalystDecision).filter_by(relationship_id=rel["id"]).count() == 1
            assert db.query(TimelineEvent).filter_by(event_type="analyst_decision").count() > 0
        print("Workflow verified, PDF bytes",len(pdf.content))
    assert client.post("/api/auth/logout").is_success
    assert client.get("/api/auth/me").status_code == 401


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["serve","verify","verify-asgi"])
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--provider", choices=["tfidf","sentence_transformer","hybrid"],
                        default=os.environ.get("SEMANTIC_PROVIDER") or "sentence_transformer")
    args = parser.parse_args()
    verify = args.action != "serve"
    launch = asgi_server if args.action == "verify-asgi" else server
    with tempfile.TemporaryDirectory(prefix="crosssignal-demo-") as tmp:
        configure(Path(tmp),args.provider)
        from .app.database import engine
        password = secrets.token_urlsafe(18)
        try:
            if args.action == "verify-asgi":
                # Probe the real server separately even when client sockets are denied.
                with local_wakeup(), server(0):
                    print("Uvicorn listener started")
            with launch(0 if verify else args.port) as client:
                seed(password)
                workflow(client,password,verify)
                if not verify:
                    print("Local demo",client.base_url, "login",EMAIL,"one-session password",password,flush=True)
                    try:
                        while True:
                            time.sleep(1)
                    except KeyboardInterrupt:
                        pass
            if verify:
                with launch(0) as client:
                    login(client,password)
                    assert client.get("/api/reports").json()["total"] == len(list(reports()))
                    assert client.post("/api/auth/logout").is_success
                    print("Restart verified")
        finally:
            engine.dispose()
    assert not Path(tmp).exists()


if __name__ == "__main__":
    main()
