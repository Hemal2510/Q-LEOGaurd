"""Exhaustive search on a declared candidate grid."""

from dataclasses import dataclass
from time import perf_counter
from typing import Callable, Iterable

from evaluation.formulation import Mission, ObjectiveConfig, Observations, SoftLimit, evaluate
from models import BurnPlan, EvaluationResult


GridRow = tuple[BurnPlan | None, EvaluationResult]


@dataclass(frozen=True)
class RankedGrid:
    status: str
    alternatives: tuple[GridRow, ...]
    rows: tuple[GridRow, ...]
    elapsed_s: float


def optimize_grid(
    candidates: Iterable[BurnPlan],
    mission: Mission,
    observe: Callable[[BurnPlan | None], Observations],
    objectives: ObjectiveConfig = ObjectiveConfig(),
    soft_limits: Callable[[BurnPlan | None], Iterable[SoftLimit]] = lambda _: (),
):
    """Compatibility entry point returning the best row and all evaluations."""
    result = rank_grid(candidates, mission, observe, objectives, soft_limits)
    return (result.alternatives[0] if result.alternatives else None), result.rows


def rank_grid(
    candidates: Iterable[BurnPlan],
    mission: Mission,
    observe: Callable[[BurnPlan | None], Observations],
    objectives: ObjectiveConfig = ObjectiveConfig(),
    soft_limits: Callable[[BurnPlan | None], Iterable[SoftLimit]] = lambda _: (),
    *,
    top_k: int = 1,
) -> RankedGrid:
    """Return up to top_k feasible rows in score order, with stable ties."""
    if type(top_k) is not int or top_k < 1:
        raise ValueError("top_k must be a positive integer")
    start = perf_counter()
    rows = tuple((plan, evaluate(plan, mission, observe(plan), objectives, soft_limits(plan)))
                 for plan in (None, *candidates))
    alternatives = tuple(sorted((row for row in rows if row[1].feasible),
                                key=lambda row: row[1].j_total)[:top_k])
    if not alternatives:
        status = "infeasible_grid"
    else:
        status = "feasible_no_burn" if alternatives[0][0] is None else "feasible_maneuver"
    return RankedGrid(status, alternatives, rows, perf_counter() - start)
