"""Test-only isolation for storage and outbound network access.

Pytest imports this conftest before any test module, which lets us redirect the
application's storage settings *before* ``backend.app.main`` is imported. This
matters because the app builds its SQLAlchemy engine and calls
``Settings.ensure_directories()`` at import time; setting env vars here keeps
that import-time work inside temporary storage instead of the repository.

Nothing here changes production behavior - it only configures the test process.
"""

from __future__ import annotations

import atexit
import asyncio
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pytest

SESSION_ROOT = Path(tempfile.mkdtemp(prefix="crosssignal_pytest_"))

# The application reads these through pydantic-settings, so they must exist in
# the environment before backend.app.config is imported for the first time.
STORAGE_ENV = {
    "DATABASE_URL": f"sqlite:///{(SESSION_ROOT / 'startup.db').as_posix()}",
    "UPLOAD_DIR": str(SESSION_ROOT / "uploads"),
    "EXPORT_DIR": str(SESSION_ROOT / "exports"),
    "MODEL_DIR": str(SESSION_ROOT / "models"),
    "BACKUP_DIR": str(SESSION_ROOT / "backups"),
}
for _name, _value in STORAGE_ENV.items():
    os.environ[_name] = _value
for _sub in ("uploads", "exports", "models", "backups"):
    (SESSION_ROOT / _sub).mkdir(parents=True, exist_ok=True)

# Never allow tests to talk to the real threat-intelligence service.
os.environ["URLHAUS_API_KEY"] = ""
os.environ["URLHAUS_ENDPOINT"] = "http://127.0.0.1:9/urlhaus-disabled-in-tests/"
os.environ["SECRET_KEY"] = "test-only-secret-key"

atexit.register(lambda: shutil.rmtree(SESSION_ROOT, ignore_errors=True))


def _blocked_network(*args, **kwargs):
    raise RuntimeError("Blocked outbound network request during tests")


def _windows_wakeup_pipe(loop):
    """Use a local IOCP pipe instead of Windows' TCP-based socketpair."""
    import msvcrt
    from asyncio.windows_utils import PipeHandle, pipe

    reader, writer = pipe(overlapped=(True, False))
    loop._ssock = PipeHandle(reader)
    # A CRT descriptor also works with the main thread's signal.set_wakeup_fd.
    fd = msvcrt.open_osfhandle(writer, os.O_WRONLY | os.O_BINARY)
    loop._csock = os.fdopen(fd, "wb", buffering=0)
    loop._csock.send = loop._csock.write
    loop._internal_fds += 1


def pytest_configure(config):
    """Guard collection and application imports as well as test execution."""
    patch = pytest.MonkeyPatch()
    originals = []

    def replace(target, name, replacement=_blocked_network):
        originals.append((target, name, getattr(target, name)))
        patch.setattr(target, name, replacement)

    def restore():
        patch.undo()
        for target, name, original in originals:
            assert getattr(target, name) is original, f"Network patch leaked: {target}.{name}"

    config.add_cleanup(restore)
    for name in ("connect", "connect_ex", "sendto", "sendmsg"):
        if hasattr(socket.socket, name):
            replace(socket.socket, name)
    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        replace(socket, name)

    if sys.platform == "win32":
        from asyncio.windows_events import IocpProactor

        replace(asyncio.ProactorEventLoop, "_make_self_pipe", _windows_wakeup_pipe)
        # Overlapped I/O can bypass Python's socket methods.
        replace(IocpProactor, "connect")
        replace(IocpProactor, "sendto")

    import httpx

    # Leave in-process ASGI, TestClient and mock transports operational.
    replace(httpx.HTTPTransport, "handle_request")
    replace(httpx.AsyncHTTPTransport, "handle_async_request")


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    """Bind the real lifespan and get_db to a fresh database before startup."""
    from sqlalchemy.orm import sessionmaker

    import backend.app.database as database_mod
    import backend.app.main as main_mod
    from backend.app.config import PROJECT_ROOT, get_settings

    db_file = tmp_path.resolve() / "test_crosssignal.db"
    assert PROJECT_ROOT.resolve() not in db_file.parents
    assert not db_file.exists() and not db_file.is_symlink()
    connect = sqlite3.connect

    def guarded_connect(database, *args, **kwargs):
        # Check before SQLite can create a file, including via SQLAlchemy's DBAPI.
        if database != ":memory:" and Path(os.fsdecode(database)).resolve() != db_file:
            raise RuntimeError("Blocked SQLite connection outside the test database")
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", guarded_connect)
    monkeypatch.setattr(sqlite3.dbapi2, "connect", guarded_connect)
    settings = get_settings()
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "export_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(settings, "model_dir", str(tmp_path / "models"))
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(settings, "require_auth", True)
    # Tests must never reach the real URLhaus service.
    monkeypatch.setattr(settings, "urlhaus_api_key", "")
    settings.ensure_directories()

    test_engine = database_mod._build_engine()
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # The app builds its module-level engine/SessionLocal at import time, before this
    # fixture runs, so patching settings alone is not enough. Rebinding these globals
    # makes lifespan init_db(), lifespan SessionLocal(), and startup seeding all use the
    # temporary database; monkeypatch restores the originals during teardown.
    monkeypatch.setattr(database_mod, "engine", test_engine)
    monkeypatch.setattr(database_mod, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(main_mod, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(main_mod, "bootstrap_initial_workspace", lambda db: {"bootstrapped": False})

    try:
        yield main_mod.create_app(), TestingSessionLocal
    finally:
        test_engine.dispose()


@pytest.fixture()
def test_client(isolated_app):
    from fastapi.testclient import TestClient

    app, sessions = isolated_app
    with TestClient(app) as client:
        yield client, sessions


@contextmanager
def _isolated_models():
    """Swap mutable state without clearing objects owned by the caller."""
    from backend.app.ml import model_loader
    from backend.app.services import entity_extractor
    from backend.app.services.semantic_similarity import SEMANTIC_ENGINE, SemanticSimilarityEngine

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(model_loader, "_CACHED_BUNDLE", None)
        patch.setattr(model_loader, "_CACHED_MTIME", 0.0)
        # Other services import this singleton directly, so retain its identity.
        for name, value in vars(SemanticSimilarityEngine()).items():
            patch.setattr(SEMANTIC_ENGINE, name, value)
        patch.setattr(entity_extractor, "_SPACY_NLP", None)
        patch.setattr(entity_extractor, "_SPACY_CHECKED", False)
        # Exercise the real fallback branches even on machines with local models.
        for module in ("sentence_transformers", "spacy"):
            patch.setitem(sys.modules, module, None)
        yield


@pytest.fixture(autouse=True)
def isolate_global_state(monkeypatch, tmp_path):
    from collections import defaultdict, deque

    from backend.app.config import get_settings
    from backend.app.core import security
    from backend.app.services import dataset_service

    monkeypatch.setattr(security.EXPENSIVE_RATE_LIMITER, "_hits", defaultdict(deque))
    monkeypatch.setattr(dataset_service, "PUBLIC_SMISHTANK_CSV", tmp_path / "absent.csv")
    # Balance the checked-in benchmark (12 suspicious, 8 legitimate).
    monkeypatch.setattr(dataset_service, "EXTRA_BENIGN_TRAINING_SAMPLES", (
        "The library has renewed your books until Friday.",
        "Your parcel is ready for collection at the campus mailroom.",
        "The bank statement you requested is available in your mobile app.",
        "Please bring your notes to the project meeting tomorrow.",
    ))
    models = tmp_path / "models"
    models.mkdir()
    monkeypatch.setattr(get_settings(), "model_dir", str(models))
    with _isolated_models():
        yield _isolated_models


@pytest.fixture
def investigator_token(test_client):
    """Log in to the temporary workspace with a per-test credential."""
    import secrets
    from backend.app.core.permissions import hash_password
    from backend.app.models import User

    client, sessions = test_client
    password = secrets.token_urlsafe(24)
    with sessions() as db:
        user = db.query(User).filter_by(role="investigator").one()
        email = user.email
        user.password_hash = hash_password(password)
        db.commit()
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]
