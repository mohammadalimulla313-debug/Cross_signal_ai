"""FastAPI application entrypoint for CrossSignal AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.routes import (
    analytics,
    assistant,
    auth,
    campaigns,
    cases,
    classification,
    clusters,
    correlation,
    dashboard,
    evaluation,
    evidence,
    exports,
    extraction,
    graph,
    health,
    intelligence,
    notifications,
    reports,
    rules,
    search,
    timeline,
    views,
)
from .config import get_settings
from .core.exceptions import CrossSignalError, crosssignal_exception_handler
from .core.logging import logger
from .core.permissions import get_current_user, seed_default_users
from .database import SessionLocal, init_db
from .services.campaign_dna import analyze_campaign_dna
from .services.dataset_service import bootstrap_initial_workspace
from .services.detection_rules import seed_default_detection_rules


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.ensure_directories()
    init_db()
    db = SessionLocal()
    try:
        if settings.environment.lower() in {"development", "test"} and settings.seed_development_users:
            seed_default_users(db)
        seed_default_detection_rules(db)
        res = bootstrap_initial_workspace(db) if settings.bootstrap_workspace else {"bootstrapped": False}
        from .models import CampaignCandidate, Relationship
        if db.query(CampaignCandidate).count() == 0 and db.query(Relationship).count() > 0:
            analyze_campaign_dna(db, actor="startup")
        logger.info("CrossSignal AI startup check: %s", res)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="CrossSignal AI — Explainable Cross-Channel Scam Intelligence",
        description="Cross-channel scam intelligence, entity extraction, ML classification, correlation, forensics, and evidence graphs.",
        version=settings.app_version,
        lifespan=lifespan,
    )

    application.add_exception_handler(CrossSignalError, crosssignal_exception_handler)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    auth_dep = [Depends(get_current_user)]
    api_prefix = "/api"

    # Public routes: /api/health and /api/auth/login
    application.include_router(health.router, prefix=api_prefix)
    application.include_router(auth.router, prefix=api_prefix)

    # Authenticated / RBAC-enforced routes
    application.include_router(dashboard.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(analytics.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(reports.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(extraction.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(classification.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(correlation.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(graph.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(clusters.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(cases.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(timeline.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(intelligence.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(exports.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(evaluation.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(evidence.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(notifications.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(search.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(views.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(campaigns.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(rules.router, prefix=api_prefix, dependencies=auth_dep)
    application.include_router(assistant.router, prefix=api_prefix, dependencies=auth_dep)

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.exists():
        application.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

    return application


app = create_app()
