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
    parts = weighted_components(dict(exact_entity=exact_entity_score, rarity=rarity_score,
                                     semantic=semantic_score, temporal=temporal_score,
                                     threat_intel=threat_intel_score), weights)
    return clamp_unit(sum(parts.values()))


def weighted_components(scores, weights):
    """Single source for unrounded normalized score contributions."""
    total = sum(weights.values())
    return {name: score * weights[name] / total for name, score in scores.items()}
