"""Provisional profiles and transparent per-objective scoring."""

from dataclasses import dataclass
from math import fsum, isfinite


# Engineering sensitivity settings. Fuel, separation, probability and
# operational workload get different emphasis, without a mission utility claim.
PROFILES = {
    "Fuel only": (0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0),
    "Balanced": (1, .5, 1, .3, .2, .5, .3, .2, .2, .2, .2),
    "Safety priority": (3, 2, .4, .5, .1, 2, .1, .1, .1, .1, .2),
    "Fuel priority": (.2, .1, 3, .1, .1, .1, .1, .1, .1, .1, .1),
}

# Exact linear BWM solution, expressed as rational weights in f1–f11 order.
BWM_PROFILE = "BWM provisional"
WEIGHT_PROFILES = PROFILES | {BWM_PROFILE: tuple(
    numerator / 1111 for numerator in (0, 432, 168, 0, 84, 252, 72, 0, 40, 63, 0)
)}


@dataclass(frozen=True)
class ObjectiveTerm:
    raw: dict[str, float] | None
    normalized: float | None
    weight: float
    scale: float
    contribution: float
    unavailable_reason: str | None = None


def score_terms(raw, normalized, weights, scales, reasons=None):
    """Build a ledger; an active objective requires a computed value."""
    reasons = reasons or {}
    terms = {}
    for i, (source, value, weight, scale) in enumerate(zip(raw, normalized, weights, scales, strict=True), 1):
        key = f"f{i}"
        if value is None and weight != 0:
            raise ValueError(f"Active objective {key} is unavailable: {reasons.get(key, 'missing evaluation')}")
        if value is not None and not isfinite(value):
            raise ValueError(f"Nonfinite normalized value for {key}")
        contribution = 0.0 if weight == 0 else float(weight * value)
        if not isfinite(contribution):
            raise ValueError(f"Nonfinite weighted contribution for {key}")
        terms[key] = ObjectiveTerm(source, None if value is None else float(value),
                                   float(weight), float(scale), contribution, reasons.get(key) if value is None else None)
    return terms, fsum(term.contribution for term in terms.values())
