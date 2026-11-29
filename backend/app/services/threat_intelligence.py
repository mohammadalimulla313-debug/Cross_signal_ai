"""Optional URLhaus Threat Intelligence client with SSRF protection, caching, and explicit status."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..core.security import validate_public_url_for_enrichment
from ..models import ThreatIntelligenceResult

CACHE_TTL_HOURS = 12


def lookup_urlhaus_indicator(
    db: Session,
    indicator: str,
    indicator_type: str = "url",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Query URLhaus only when configured. Never treat unavailable/not_configured as clean."""
    settings = get_settings()
    clean_ind = (indicator or "").strip()

    # SSRF validation first
    normalized_url = validate_public_url_for_enrichment(clean_ind)
    lookup_key = normalized_url if indicator_type == "url" else clean_ind.lower()

    if not force_refresh:
        cached = (
            db.query(ThreatIntelligenceResult)
            .filter(
                ThreatIntelligenceResult.indicator_value == lookup_key,
                ThreatIntelligenceResult.source == "urlhaus",
            )
            .order_by(ThreatIntelligenceResult.retrieved_at.desc())
            .first()
        )
        if cached is not None:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=CACHE_TTL_HOURS)
            ret_dt = cached.retrieved_at
            if ret_dt.tzinfo is None:
                ret_dt = ret_dt.replace(tzinfo=timezone.utc)
            if ret_dt >= cutoff:
                return _serialize_ti(cached, cached=True)

    api_key = settings.urlhaus_api_key.strip()
    if not api_key:
        row = ThreatIntelligenceResult(
            indicator_value=lookup_key,
            indicator_type=indicator_type,
            source="urlhaus",
            lookup_status="not_configured",
            threat_level=None,
            tags_json="[]",
            raw_summary="URLHAUS_API_KEY is not configured; lookup skipped (do not treat as safe).",
        )
        db.add(row)
        db.commit()
        return _serialize_ti(row, cached=False)

    endpoint = (
        settings.urlhaus_endpoint
        if indicator_type == "url"
        else "https://urlhaus-api.abuse.ch/v1/host/"
    )
    payload = {"url": normalized_url} if indicator_type == "url" else {"host": clean_ind.lower()}

    try:
        with httpx.Client(timeout=settings.urlhaus_timeout_seconds) as client:
            resp = client.post(
                endpoint,
                data=payload,
                headers={"Auth-Key": api_key},
            )
        if resp.status_code == 429:
            status_val = "unavailable"
            summary = "URLhaus rate limit reached (HTTP 429); status unknown."
            tags = []
            threat = None
        elif resp.status_code >= 400:
            status_val = "unavailable"
            summary = f"URLhaus returned HTTP {resp.status_code}; status unknown."
            tags = []
            threat = None
        else:
            body = resp.json()
            q_status = str(body.get("query_status", "")).lower()
            if q_status == "ok":
                status_val = "confirmed_match"
                threat = str(body.get("threat") or body.get("url_status") or "malware_download")
                tags = list(body.get("tags") or [])
                summary = f"URLhaus confirmed indicator match (threat={threat})."
            elif q_status == "no_results":
                status_val = "no_match"
                threat = None
                tags = []
                summary = "URLhaus returned no_results for this indicator."
            else:
                status_val = "unavailable"
                threat = None
                tags = []
                summary = f"URLhaus returned status '{q_status}'."
    except Exception as exc:
        status_val = "unavailable"
        threat = None
        tags = []
        summary = f"URLhaus service unavailable ({type(exc).__name__}); do not treat as safe."

    row = ThreatIntelligenceResult(
        indicator_value=lookup_key,
        indicator_type=indicator_type,
        source="urlhaus",
        lookup_status=status_val,
        threat_level=threat,
        tags_json=json.dumps(tags),
        raw_summary=summary,
    )
    db.add(row)
    db.commit()
    return _serialize_ti(row, cached=False)


def _serialize_ti(row: ThreatIntelligenceResult, cached: bool) -> Dict[str, Any]:
    return {
        "id": row.id,
        "indicator_value": row.indicator_value,
        "indicator_type": row.indicator_type,
        "source": row.source,
        "lookup_status": row.lookup_status,
        "threat_level": row.threat_level,
        "tags": json.loads(row.tags_json or "[]"),
        "raw_summary": row.raw_summary,
        "retrieved_at": row.retrieved_at,
        "cached": cached,
    }
