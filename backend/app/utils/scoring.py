"""Deterministic heuristic scoring utilities for CrossSignal AI."""

from __future__ import annotations

from typing import Dict


def normalize_priority_tier(score: float, high_thr: float, med_thr: float, low_thr: float) -> str:
    """Map normalized 0-1 heuristic priority score to priority label (not a probability)."""
    if score >= high_thr:
        return "high"
    if score >= med_thr:
        return "medium"
    if score >= low_thr:
        return "low"
    return "minimal"


def clamp_unit(value: float) -> float:
    return round(max(0.0, min(1.0, float(value))), 4)


def compute_weighted_relationship_score(
    exact_entity_score: float,
    rarity_score: float,
    semantic_score: float,
    temporal_score: float,
    threat_intel_score: float,
    weights: Dict[str, float],
) -> float:
    """Compute normalized [0, 1] heuristic relationship score from independent feature contributions."""
    w_sum = sum(max(0.0, float(v)) for v in weights.values()) or 1.0
    raw = (
        exact_entity_score * weights.get("exact_entity", 0.36)
        + rarity_score * weights.get("rarity", 0.22)
        + semantic_score * weights.get("semantic", 0.22)
        + temporal_score * weights.get("temporal", 0.12)
        + threat_intel_score * weights.get("threat_intel", 0.08)
    ) / w_sum
    return clamp_unit(raw)
