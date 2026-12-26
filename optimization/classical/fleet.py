"""Top-k finite fleet search with additive local scores and pair constraints."""

from dataclasses import dataclass, field
from itertools import combinations, product
from math import isfinite, isnan
from time import perf_counter
from typing import Callable, Iterable

import numpy as np

from models import BurnPlan, EvaluationResult


@dataclass(frozen=True)
class Option:
    """A locally evaluated choice for one spacecraft."""

    plan: BurnPlan | None
    evaluation: EvaluationResult


@dataclass(frozen=True)
class PairCheck:
    """Per-encounter evidence for an identified pair."""

    label: str
    tca_s: float
    distance_m: float
    probability: float | None
    distance_residual_m: float
    probability_residual: float | None
    timing_residuals: dict[str, dict[str, float]] = field(default_factory=dict)
    probability_tca_s: float | None = None

    def __post_init__(self):
        if not all(map(isfinite, (self.tca_s, self.distance_m, self.distance_residual_m))) or self.distance_m < 0:
            raise ValueError("Pair distance evidence must be finite and nonnegative where applicable")
        if (self.probability is None) != (self.probability_residual is None):
            raise ValueError("Probability evidence and residual must be supplied together")
        if self.probability is not None and (not 0 <= self.probability <= 1 or not isfinite(self.probability_residual)):
            raise ValueError("Invalid pair probability evidence")
        if any(isnan(value) for residuals in self.timing_residuals.values() for value in residuals.values()):
            raise ValueError("Undefined event timing evidence")

    @property
    def feasible(self):
        return self.distance_residual_m <= 0 and (
            self.probability_residual is None or self.probability_residual <= 0
        ) and all(value <= 0 for residuals in self.timing_residuals.values() for value in residuals.values())


@dataclass(frozen=True)
class FleetPlan:
    """Indices into each spacecraft's original options and pair evidence."""

    indices: tuple[int, ...]
    score: float
    objective_components: dict[str, float]
    selected_options: tuple[Option, ...]
    fuel_by_spacecraft_kg: tuple[float, ...] | None
    pairs: tuple[tuple[str, str, PairCheck], ...]
    shared_residuals: dict[str, float] = field(default_factory=dict)
    coupled_contributions: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class FleetResult:
    spacecraft: tuple[str, ...]
    status: str
    alternatives: tuple[FleetPlan, ...]
    certified: bool
    lower_bound: float | None
    nodes_visited: int
    assignments_screened: int
    pair_evaluations: int
    elapsed_s: float
    feasible_assignments_seen: int = 0
    pruned_nodes: int = 0


PairEvaluator = Callable[[str, Option, str, Option], Iterable[PairCheck]]


def optimize_fleet(
    choices: dict[str, tuple[Option, ...]],
    check_pair: PairEvaluator,
    *,
    top_k: int = 1,
    method: str = "branch_and_bound",
    node_budget: int | None = None,
    fuel_kg: Callable[[str, Option], float] | None = None,
    shared_constraints: Callable[[dict[str, Option]], dict[str, float]] | None = None,
    coupled_cost: Callable[[tuple[tuple[str, str, PairCheck], ...]], dict[str, float]] | None = None,
) -> FleetResult:
    """Search named candidate sets, each containing exactly one no-burn option.

    Local evaluations must include full local checks and fixed-object screening.
    The pair evaluator must cover the declared controlled-object horizons.
    Shared hard residuals are checked on complete assignments. Coupled costs
    must be finite and nonnegative so the additive lower bound remains valid.
    """
    if (type(top_k) is not int or top_k < 1 or not choices
            or method not in ("enumeration", "branch_and_bound")
            or (node_budget is not None and (type(node_budget) is not int or node_budget < 1))):
        raise ValueError("Invalid fleet search configuration")
    started = perf_counter()
    names = tuple(choices)
    groups = tuple(tuple(choices[name]) for name in names)
    for group in groups:
        if sum(option.plan is None for option in group) != 1:
            raise ValueError("Each spacecraft must have exactly one no-burn candidate")
    available = []
    for group in groups:
        feasible = []
        for index, option in enumerate(group):
            row = option.evaluation
            if row.feasible != all(np.all(np.asarray(residual) <= 0) for residual in row.g.values()):
                raise ValueError("A local feasibility flag disagrees with its residuals")
            if row.feasible:
                if not isfinite(row.j_total) or not all(map(isfinite, row.f.values())):
                    raise ValueError("Feasible local choices require finite scores and objectives")
                feasible.append(index)
        available.append(sorted(feasible, key=lambda i: (group[i].evaluation.j_total, i)))
    if any(not indices for indices in available):
        return FleetResult(names, "infeasible_grid", (), True, None, 0, 0, 0, perf_counter() - started)

    scores = [{i: groups[j][i].evaluation.j_total for i in indices} for j, indices in enumerate(available)]
    root_bound = sum(row[indices[0]] for row, indices in zip(scores, available))
    ranked = []
    cache = {}
    nodes = screened = feasible_seen = pruned = 0
    truncated = False

    def pair(i, a, j, b):
        key = (i, a, j, b)
        if key not in cache:
            checks = tuple(check_pair(names[i], groups[i][a], names[j], groups[j][b]))
            if not checks:
                raise ValueError(f"Missing pair screening evidence for {names[i]} / {names[j]}")
            cache[key] = checks
        return cache[key]

    def visit():
        nonlocal nodes, truncated
        if node_budget is not None and nodes >= node_budget:
            truncated = True
            return False
        nodes += 1
        return True

    def accept(indices):
        nonlocal screened, feasible_seen
        screened += 1
        evidence = tuple(
            (names[i], names[j], check)
            for i, j in combinations(range(len(indices)), 2)
            for check in pair(i, indices[i], j, indices[j])
        )
        if any(not check.feasible for _, _, check in evidence):
            return
        selected = tuple(groups[i][index] for i, index in enumerate(indices))
        shared = {} if shared_constraints is None else shared_constraints(dict(zip(names, selected)))
        if not all(map(isfinite, shared.values())):
            raise ValueError("Shared constraints require finite signed residuals")
        if any(value > 0 for value in shared.values()):
            return
        feasible_seen += 1
        coupled = {} if coupled_cost is None else coupled_cost(evidence)
        if any(not isfinite(value) or value < 0 for value in coupled.values()):
            raise ValueError("Coupled costs must be finite and nonnegative")
        plan_score = sum(scores[i][index] for i, index in enumerate(indices)) + sum(coupled.values())
        if len(ranked) == top_k and (plan_score, indices) >= (ranked[-1].score, ranked[-1].indices):
            return
        components = {}
        fuel = []
        for i, index in enumerate(indices):
            option = groups[i][index]
            for term, value in option.evaluation.f.items():
                components[term] = components.get(term, 0.0) + value
            if fuel_kg is not None:
                value = fuel_kg(names[i], option)
                if not isfinite(value) or value < 0:
                    raise ValueError("Reported fuel must be finite and nonnegative")
                fuel.append(value)
        ranked.append(FleetPlan(indices, plan_score, components, selected,
                                tuple(fuel) if fuel_kg is not None else None, evidence, shared, coupled))
        ranked.sort(key=lambda plan: (plan.score, plan.indices))
        del ranked[top_k:]

    def search(prefix):
        nonlocal pruned
        j = len(prefix)
        for index in available[j]:
            if not visit():
                return
            current = (*prefix, index)
            cheapest_completion = (*current, *(options[0] for options in available[len(current):]))
            lower = sum(scores[i][choice] for i, choice in enumerate(cheapest_completion))
            if len(ranked) == top_k and lower > ranked[-1].score:
                pruned += 1
                continue
            if j + 1 == len(groups):
                accept(current)
            elif all(check.feasible for i, a in enumerate(prefix) for check in pair(i, a, j, index)):
                search(current)
                if truncated:
                    return
            else:
                pruned += 1

    if method == "enumeration":
        for indices in product(*available):
            if not visit():
                break
            accept(indices)
    else:
        search(())

    if truncated:
        status = "budget_exhausted"
    elif not ranked:
        status = "infeasible_grid"
    elif all(groups[i][index].plan is None for i, index in enumerate(ranked[0].indices)):
        status = "feasible_no_burn"
    else:
        status = "feasible_maneuver"
    bound = root_bound if truncated else (ranked[0].score if ranked else None)
    return FleetResult(names, status, tuple(ranked), not truncated, bound, nodes, screened, len(cache),
                       perf_counter() - started, feasible_seen, pruned)
