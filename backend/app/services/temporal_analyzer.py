"""Temporal evidence analyzer comparing report timestamps transparently."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from ..models import Report


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def analyze_temporal_proximity(
    report_a: Report,
    report_b: Report,
    window_hours: int = 72,
) -> Dict[str, Any]:
    """Compare timestamps between two reports and return actual dates used + score [0, 1]."""
    ts_a = report_a.report_timestamp or report_a.upload_timestamp
    ts_b = report_b.report_timestamp or report_b.upload_timestamp
    src_a = "report_metadata" if report_a.report_timestamp else "upload_time_fallback"
    src_b = "report_metadata" if report_b.report_timestamp else "upload_time_fallback"

    if ts_a is None or ts_b is None:
        return {
            "score": 0.0,
            "delta_hours": None,
            "date_a": None,
            "date_b": None,
            "source_a": "missing",
            "source_b": "missing",
            "within_window": False,
            "note": "Temporal metadata missing on one or both reports.",
        }

    dt_a = _ensure_utc(ts_a)
    dt_b = _ensure_utc(ts_b)
    delta_hours = abs((dt_a - dt_b).total_seconds()) / 3600.0

    # Discount upload_time fallback slightly so upload batching isn't overstated as campaign timing
    reliability_factor = 1.0 if (src_a == "report_metadata" and src_b == "report_metadata") else 0.55

    if delta_hours <= window_hours:
        raw_score = 1.0 - (delta_hours / max(1.0, float(window_hours))) * 0.75
    elif delta_hours <= window_hours * 4:
        raw_score = 0.25 * (1.0 - (delta_hours - window_hours) / (window_hours * 3.0))
    else:
        raw_score = 0.0

    score = round(max(0.0, min(1.0, raw_score * reliability_factor)), 4)
    return {
        "score": score,
        "delta_hours": round(delta_hours, 2),
        "date_a": dt_a.isoformat(),
        "date_b": dt_b.isoformat(),
        "source_a": src_a,
        "source_b": src_b,
        "within_window": delta_hours <= window_hours,
        "note": (
            f"Timestamps are {delta_hours:.1f}h apart "
            f"(sources: {src_a} vs {src_b}, window={window_hours}h)."
        ),
    }
