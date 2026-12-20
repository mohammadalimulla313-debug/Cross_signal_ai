"""Process-local settings for standalone synthetic runs. Call before importing app."""
from pathlib import Path
import os
import secrets
import sys


def configure(root: Path, provider: str, key=None):
    if "backend.app.config" in sys.modules:
        raise RuntimeError("Isolation must run before application imports")
    root = root.resolve(strict=True)
    os.environ.update(
        DATABASE_URL=f"sqlite:///{(root / 'workspace.sqlite').as_posix()}",
        SECRET_KEY=key or secrets.token_urlsafe(40), REQUIRE_AUTH="true",
        BOOTSTRAP_WORKSPACE="false", SEED_DEVELOPMENT_USERS="false",
        ENVIRONMENT="demo", URLHAUS_API_KEY="", API_AUTH_TOKEN="",
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
        DEFAULT_PHONE_REGION="IN", SEMANTIC_PROVIDER=provider, TOKENIZERS_PARALLELISM="false",
        **{name+"_DIR":str(root/name.lower()) for name in ("MODEL","BACKUP","UPLOAD","EXPORT")},
    )
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")
