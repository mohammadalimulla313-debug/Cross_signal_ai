"""Regression tests for database, lifespan, storage, network and ML isolation."""

from __future__ import annotations

import asyncio
import hashlib
import socket
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from socket import getaddrinfo as resolver_at_collection

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.config import PROJECT_ROOT, get_settings
from backend.app.ml import model_loader, train_classifier
from backend.app.services import dataset_service, entity_extractor
from backend.app.services.semantic_similarity import SEMANTIC_ENGINE


def _sqlite_path(url: str) -> Path:
    return Path(url.removeprefix("sqlite:///"))


def test_lifespan_and_api_sessions_share_temporary_database(test_client):
    """FastAPI lifespan writes and API reads must hit the same temp SQLite file."""
    import backend.app.database as database_mod
    import backend.app.main as main_mod

    client, _ = test_client
    db_path = _sqlite_path(get_settings().database_url).resolve()
    real_db = (PROJECT_ROOT / "crosssignal.db").resolve()

    assert db_path.exists()
    assert db_path != real_db
    assert Path(database_mod.engine.url.database).resolve() == db_path
    assert Path(main_mod.SessionLocal.kw["bind"].url.database).resolve() == db_path

    # Lifespan init_db() + seed_default_users() wrote the baseline accounts here.
    with closing(sqlite3.connect(db_path)) as con:
        users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        assert con.execute("SELECT COUNT(*) FROM users WHERE last_login IS NOT NULL").fetchone()[0] == 0
    assert users == 3

    # The API can only authenticate against those rows if it uses the same file.
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@crosssignal.ai", "password": "Admin@123"},
    )
    assert login.status_code == 200
    with closing(sqlite3.connect(db_path)) as con:
        assert con.execute("SELECT id FROM users WHERE last_login IS NOT NULL").fetchall() == [
            (login.json()["user"]["id"],)
        ]


def test_lifespan_seeds_once_and_releases_connections(isolated_app):
    app, sessions = isolated_app
    engine = sessions.kw["bind"]
    assert not Path(engine.url.database).exists()
    expected = [
        ("admin@crosssignal.ai", "administrator"),
        ("investigator@crosssignal.ai", "investigator"),
        ("viewer@crosssignal.ai", "viewer"),
    ]
    for _ in range(2):
        with TestClient(app) as client:
            assert client.get("/api/health").status_code == 200
            with engine.connect() as conn:
                assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
                assert conn.exec_driver_sql("SELECT email, role FROM users ORDER BY email").all() == expected
                assert conn.exec_driver_sql("SELECT COUNT(*) FROM reports").scalar_one() == 0
        assert engine.pool.checkedout() == 0
        # Force the next startup to use a new physical connection.
        engine.dispose()


def test_sqlite_foreign_keys_enforced(test_client):
    """The test engine must enable PRAGMA foreign_keys like production does."""
    import backend.app.database as database_mod

    with database_mod.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_storage_paths_are_temporary(test_client):
    """Upload/export/model/backup dirs must live outside the repository."""
    settings = get_settings()
    temp_root = Path(tempfile.gettempdir()).resolve()
    repo_root = Path(PROJECT_ROOT).resolve()

    for raw_path in (settings.upload_dir, settings.export_dir, settings.model_dir, settings.backup_dir):
        path = Path(raw_path).resolve()
        assert path.exists(), raw_path
        assert temp_root in path.parents, raw_path
        assert repo_root not in path.parents, raw_path


def test_external_socket_connections_blocked(test_client):
    """TestClient uses ASGI directly and needs no TCP exception."""
    client, _ = test_client
    assert client.get("/api/health").status_code == 200
    assert socket.socket.connect.__name__ == "_blocked_network"
    assert socket.socket.connect_ex is socket.socket.connect
    sock = socket.socket()
    try:
        with pytest.raises(RuntimeError, match="Blocked outbound network request"):
            sock.connect(("external.invalid", 443))
        with pytest.raises(RuntimeError, match="Blocked outbound network request"):
            sock.connect_ex(("192.0.2.1", 53))
        with pytest.raises(RuntimeError, match="Blocked outbound network request"):
            sock.connect(("127.0.0.1", 8000))
    finally:
        sock.close()


def test_dns_blocked_before_test_module_imports():
    # A function imported during collection would escape a fixture-only patch.
    assert resolver_at_collection.__name__ == "_blocked_network"
    for resolver, args in (
        (resolver_at_collection, ("external.invalid", 443)),
        (socket.gethostbyname, ("external.invalid",)),
        (socket.gethostbyname_ex, ("external.invalid",)),
        (socket.gethostbyaddr, ("192.0.2.1",)),
        (socket.getnameinfo, (("192.0.2.1", 443), 0)),
    ):
        assert resolver is resolver_at_collection
        with pytest.raises(RuntimeError, match="Blocked outbound network request"):
            resolver(*args)


def test_udp_blocked():
    assert socket.socket.sendto is resolver_at_collection
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for args in ((b"test",), (b"test", 0)):
            with pytest.raises(RuntimeError, match="Blocked outbound network request"):
                sock.sendto(*args, ("192.0.2.1", 53))


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_http_transports_blocked(scheme):
    url = f"{scheme}://external.invalid/"
    assert httpx.HTTPTransport.handle_request is resolver_at_collection
    assert httpx.AsyncHTTPTransport.handle_async_request is resolver_at_collection
    with httpx.Client(trust_env=False) as client:
        with pytest.raises(RuntimeError, match="Blocked outbound network request"):
            client.get(url)

    async def request():
        async with httpx.AsyncClient(trust_env=False) as client:
            with pytest.raises(RuntimeError, match="Blocked outbound network request"):
                await client.get(url)

    asyncio.run(request())


def test_mock_http_transport_remains_available():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="offline"))
    with httpx.Client(transport=transport, trust_env=False) as client:
        assert client.get("https://external.invalid/").text == "offline"


def test_event_loop_cross_thread_wakeup():
    async def wakeup():
        loop = asyncio.get_running_loop()
        result = loop.create_future()
        await asyncio.to_thread(loop.call_soon_threadsafe, result.set_result, "awake")
        assert await result == "awake"

    asyncio.run(asyncio.wait_for(wakeup(), timeout=5))


def test_urlhaus_credentials_disabled(test_client):
    """Tests must never be able to call the real URLhaus service."""
    settings = get_settings()
    assert settings.urlhaus_api_key == ""
    assert "127.0.0.1" in settings.urlhaus_endpoint


@pytest.mark.parametrize("existing", [False, True], ids=["absent", "existing"])
def test_developer_database_preserved(tmp_path, monkeypatch, request, existing):
    """Simulate a developer setting before the app fixture takes control."""
    import backend.app.database as database_mod

    protected = tmp_path / "developer" / "crosssignal.db"
    protected.parent.mkdir()
    if existing:
        with closing(sqlite3.connect(protected)) as con:
            con.execute("CREATE TABLE sentinel (value TEXT)")
            con.execute("INSERT INTO sentinel VALUES ('preserve me')")
            con.commit()
        before = protected.read_bytes(), protected.stat().st_mtime_ns

    url = f"sqlite:///{protected.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(get_settings(), "database_url", url)
    # Delay fixture setup until the simulated developer configuration is active.
    app, _ = request.getfixturevalue("isolated_app")
    expected_db = tmp_path.resolve() / "test_crosssignal.db"
    assert Path(database_mod.engine.url.database).resolve() == expected_db
    assert _sqlite_path(get_settings().database_url).resolve() == expected_db
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        with pytest.raises(RuntimeError, match="Blocked SQLite connection"):
            with closing(sqlite3.connect(protected)):
                pytest.fail("Direct SQLite connection was allowed")
        other = create_engine(url)
        try:
            with pytest.raises(RuntimeError, match="Blocked SQLite connection"):
                with other.connect():
                    pytest.fail("SQLAlchemy connection was allowed")
        finally:
            other.dispose()

    if existing:
        assert (protected.read_bytes(), protected.stat().st_mtime_ns) == before
    else:
        assert not protected.exists()
    assert list(protected.parent.iterdir()) == ([protected] if existing else [])


def test_classifier_cache_isolated_on_error(isolate_global_state):
    assert model_loader._CACHED_BUNDLE is None
    assert model_loader._CACHED_MTIME == 0.0
    original = {"version_tag": "outer"}
    model_loader._CACHED_BUNDLE = original
    model_loader._CACHED_MTIME = 123.0
    with pytest.raises(RuntimeError, match="interrupted"):
        with isolate_global_state():
            assert model_loader._CACHED_BUNDLE is None
            assert model_loader._CACHED_MTIME == 0.0
            model_loader._CACHED_BUNDLE = {}
            model_loader._CACHED_MTIME = 456.0
            raise RuntimeError("interrupted")
    assert model_loader._CACHED_BUNDLE is original
    assert model_loader._CACHED_MTIME == 123.0


def test_semantic_cache_and_model_isolated(isolate_global_state):
    engine = SEMANTIC_ENGINE
    assert not engine._st_checked and engine._st_model is None
    assert not engine._embedding_cache
    cache = engine._embedding_cache
    cache["outer"] = np.array([1.0])
    model = object()
    engine._st_model, engine._st_checked, engine.model_version = model, True, "outer"
    with isolate_global_state():
        assert engine._st_model is None and not engine._st_checked
        assert engine._embedding_cache == {}
        engine._embedding_cache["inner"] = np.array([0.0])
    assert engine._embedding_cache is cache and set(cache) == {"outer"}
    assert engine._st_model is model and engine._st_checked
    assert engine.model_version == "outer"


def test_spacy_singleton_isolated(isolate_global_state):
    assert entity_extractor._SPACY_NLP is None and not entity_extractor._SPACY_CHECKED
    model = object()
    entity_extractor._SPACY_NLP = model
    entity_extractor._SPACY_CHECKED = True
    with isolate_global_state():
        assert entity_extractor._SPACY_NLP is None and not entity_extractor._SPACY_CHECKED
        assert entity_extractor._get_spacy_nlp() is None
    assert entity_extractor._SPACY_NLP is model and entity_extractor._SPACY_CHECKED


def test_optional_models_fall_back_to_tfidf_and_regex():
    text = "Parcel delivery fee requested by alerts@example.invalid"
    score, version, method = SEMANTIC_ENGINE.compute_similarity(text, text)
    assert (score, version, method) == (1.0, "tfidf-word-char-cosine-v1", "tfidf_cosine_fallback")
    assert SEMANTIC_ENGINE._st_checked and SEMANTIC_ENGINE._st_model is None
    entities = entity_extractor.extract_entities_from_text(text)
    assert entity_extractor._SPACY_CHECKED and entity_extractor._SPACY_NLP is None
    assert any(e["extraction_method"] == "regex_email" and
               e["normalized_value"] == "alerts@example.invalid" for e in entities)


def test_training_is_reproducible_and_local_data_independent(tmp_path, monkeypatch):
    from backend.app.database import Base

    assert dataset_service.PUBLIC_SMISHTANK_CSV.parent == tmp_path
    assert not dataset_service.PUBLIC_SMISHTANK_CSV.exists()
    monkeypatch.setattr(dataset_service.pd, "read_csv", lambda *a, **kw: pytest.fail("Unexpected CSV read"))
    split = train_classifier.train_test_split
    splits = []

    def checked_split(texts, labels, **kwargs):
        assert kwargs["random_state"] == 42
        assert labels.count(0) == labels.count(1) == 12
        assert len({text.casefold() for text in texts}) == len(texts)
        result = split(texts, labels, **kwargs)
        train, test, _, _ = result
        assert set(train).isdisjoint(test)
        splits.append(result)
        return result

    monkeypatch.setattr(train_classifier, "train_test_split", checked_split)
    filename = "scam_classifier_latest.joblib"
    real = PROJECT_ROOT / "backend" / "models" / filename

    def fingerprint():
        if real.exists():
            return real.stat().st_mtime_ns, hashlib.sha256(real.read_bytes()).digest()
        return None

    before = fingerprint()
    bundles = []
    for run in ("first", "second"):
        directory = tmp_path / run
        directory.mkdir()
        monkeypatch.setattr(get_settings(), "model_dir", str(directory))
        model_loader.clear_classifier_cache()
        assert model_loader.load_classifier_bundle() is None
        # Separate databases avoid collisions between second-resolution version tags.
        engine = create_engine("sqlite://")
        try:
            Base.metadata.create_all(engine)
            with Session(engine) as db:
                dataset_service.load_synthetic_benchmark_records(db)
                metrics = dataset_service.train_classifier_from_labelled_data(db)
        finally:
            engine.dispose()
        assert Path(metrics["artifact_path"]) == directory / filename
        bundle = model_loader.load_classifier_bundle()
        assert bundle is not None and model_loader.load_classifier_bundle() is bundle
        assert bundle["classifier"].random_state == 42
        bundles.append(bundle)
        assert fingerprint() == before

    assert len(splits) == 2 and splits[0] == splits[1]
    first, second = bundles
    assert first is not second
    assert first["metrics"] == second["metrics"]
    assert first["vectorizer"].vocabulary_ == second["vectorizer"].vocabulary_
    np.testing.assert_allclose(first["classifier"].coef_, second["classifier"].coef_)
    np.testing.assert_allclose(first["classifier"].intercept_, second["classifier"].intercept_)
