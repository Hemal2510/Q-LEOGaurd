"""Exhaustive search on a declared candidate grid."""

from typing import Callable, Iterable

from evaluation.formulation import Mission, ObjectiveConfig, Observations, SoftLimit, evaluate
from models import BurnPlan


def optimize_grid(
    candidates: Iterable[BurnPlan],
    mission: Mission,
    observe: Callable[[BurnPlan | None], Observations],
    objectives: ObjectiveConfig = ObjectiveConfig(),
    soft_limits: Callable[[BurnPlan | None], Iterable[SoftLimit]] = lambda _: (),
):
    """Rank all feasible candidates from the supplied grid, including no burn."""
    rows = tuple((plan, evaluate(plan, mission, observe(plan), objectives, soft_limits(plan)))
                 for plan in (None, *candidates))
    best = min((row for row in rows if row[1].feasible), key=lambda row: row[1].j_total, default=None)
    return best, rows
