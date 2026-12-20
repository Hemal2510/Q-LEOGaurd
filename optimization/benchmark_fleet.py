"""Reproducible search-only benchmark with a known feasible assignment."""

import argparse
import json
from math import prod
from platform import python_version

import numpy as np

from classical.fleet import Option, PairCheck, optimize_fleet
from models import BurnPlan, EvaluationResult


def benchmark(size: int, option_count: int, seed: int, exact_limit: int, budget: int):
    rng = np.random.default_rng(seed)
    names = tuple(f"SC-{i + 1}" for i in range(size))
    plans = (None, *(BurnPlan(i / 10, [100], [[0., 1., 0.]], [1.]) for i in range(1, option_count)))
    ids = {id(plan): i for i, plan in enumerate(plans)}
    choices = {
        name: tuple(Option(plan, EvaluationResult(float(score), {"synthetic_cost": float(score)}, {}, {}, True))
                    for plan, score in zip(plans, rng.integers(0, 1000, option_count)))
        for name in names
    }
    names_to_indices = {name: i for i, name in enumerate(names)}
    forbidden = rng.random((size, size, option_count, option_count)) < .35
    forbidden[:, :, -1, -1] = False

    def check(a, opt_a, b, opt_b):
        conflict = forbidden[names_to_indices[a], names_to_indices[b], ids[id(opt_a.plan)], ids[id(opt_b.plan)]]
        yield PairCheck("synthetic conflict", 0., 0. if conflict else 2., None, 1. if conflict else -1., None)

    def summarize(result):
        winner = result.alternatives[0] if result.alternatives else None
        score = winner.score if winner else None
        return {
            "status": result.status, "certified": result.certified, "best_score": score,
            "best_indices": winner.indices if winner else None, "lower_bound": result.lower_bound,
            "absolute_gap_bound": score - result.lower_bound if score is not None else None,
            "elapsed_s": result.elapsed_s, "nodes_visited": result.nodes_visited,
            "assignments_screened": result.assignments_screened, "pair_evaluations": result.pair_evaluations,
        }

    total = prod(len(group) for group in choices.values())
    bounded = optimize_fleet(choices, check, top_k=3, node_budget=budget)
    exact = None
    if total <= exact_limit:
        exact = optimize_fleet(choices, check, method="enumeration", top_k=3)
        if bounded.certified and bounded.alternatives != exact.alternatives:
            raise RuntimeError("Certified branch-and-bound alternatives disagree with enumeration")
    return {"satellites": size, "choices_per_satellite": option_count, "grid_size": total,
            "seed": seed, "node_budget": budget, "branch_and_bound": summarize(bounded),
            "enumeration": summarize(exact) if exact is not None else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261221)
    parser.add_argument("--choices", type=int, default=5)
    parser.add_argument("--exact-limit", type=int, default=10_000)
    parser.add_argument("--node-budget", type=int, default=20_000)
    parser.add_argument("--sizes", type=int, nargs="+", default=(2, 4, 6, 8))
    args = parser.parse_args()
    if min(args.choices, args.node_budget, *args.sizes) < 1 or args.seed < 0 or args.exact_limit < 0:
        parser.error("Sizes, choices and node budget must be positive; seed and exact limit must be nonnegative")
    report = {"description": "Seeded pair-constraint search with synthetic costs; no orbital propagation",
              "python": python_version(), "numpy": np.__version__,
              "cases": [benchmark(size, args.choices, args.seed, args.exact_limit, args.node_budget)
                        for size in args.sizes]}
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
