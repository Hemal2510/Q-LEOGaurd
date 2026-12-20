"""Enumerate discrete burn sequences from an explicit per-slot command grid."""

from itertools import combinations, product
from typing import Iterable, Iterator

import numpy as np

from models import BurnPlan


def burn_grid(
    times_s: Iterable[float],
    magnitudes_m_s: Iterable[float],
    directions_rtn: Iterable[tuple[float, float, float]],
    *,
    max_burns: int,
) -> Iterator[BurnPlan]:
    """Yield active plans in burn-count order. Solvers supply no burn."""
    times = tuple(sorted(set(times_s)))
    magnitudes = tuple(dict.fromkeys(magnitudes_m_s))
    directions = tuple(dict.fromkeys(tuple(direction) for direction in directions_rtn))
    if (type(max_burns) is not int or max_burns < 1 or not times or not magnitudes or not directions
            or not np.isfinite(times).all() or not np.isfinite(magnitudes).all()
            or min(magnitudes) <= 0 or any(len(u) != 3 or not np.isclose(np.linalg.norm(u), 1) for u in directions)):
        raise ValueError("Supply finite epochs, positive magnitudes, unit RTN directions and a positive burn count")
    commands = tuple(product(magnitudes, directions))
    for count in range(1, min(max_burns, len(times)) + 1):
        for starts in combinations(times, count):
            for sequence in product(commands, repeat=count):
                delta_v, axes = zip(*sequence)
                total = sum(delta_v)
                yield BurnPlan(total, starts, axes, np.asarray(delta_v) / total)
