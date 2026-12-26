"""Independent MILP check of a finite fleet export using SciPy/HiGHS."""

import argparse
from itertools import combinations, product
import json
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix


def solve_instance(instance):
    if instance["schema"] != "q-leoguard.finite-fleet" or instance["schema_version"] not in (1, 2):
        raise ValueError("Unsupported finite fleet schema")
    names = instance["spacecraft_order"]
    groups = {
        name: [candidate for candidate in instance["spacecraft_candidates"][name] if candidate["feasible"]]
        for name in names
    }
    if any(not group for group in groups.values()):
        return {"status": "infeasible_grid"}
    options = [(name, candidate) for name in names for candidate in groups[name]]
    indices = {(name, candidate["id"]): i for i, (name, candidate) in enumerate(options)}
    expected_pairs = {
        (a, x["id"], b, y["id"])
        for a, b in combinations(names, 2) for x, y in product(groups[a], groups[b])
    }
    pair_keys = [(entry["first"], entry["first_candidate"], entry["second"], entry["second_candidate"])
                 for entry in instance["pair_table"]]
    if set(pair_keys) != expected_pairs or len(pair_keys) != len(expected_pairs):
        raise ValueError("Pair table must cover each combination of admissible candidates exactly once")
    costs = [candidate["score"] for _, candidate in options]
    constraints, lower, upper = [], [], []

    def constrain(coefficients, lo, hi):
        constraints.append(coefficients)
        lower.append(lo)
        upper.append(hi)

    for name in names:
        constrain({indices[name, candidate["id"]]: 1 for candidate in groups[name]}, 1, 1)
    for pair in instance["pair_table"]:
        a = indices[pair["first"], pair["first_candidate"]]
        b = indices[pair["second"], pair["second_candidate"]]
        if pair["incompatible"]:
            constrain({a: 1, b: 1}, -np.inf, 1)
        elif pair["preference_cost"]:
            interaction = len(costs)
            costs.append(pair["preference_cost"])
            constrain({interaction: 1, a: -1}, -np.inf, 0)
            constrain({interaction: 1, b: -1}, -np.inf, 0)
            constrain({a: 1, b: 1, interaction: -1}, -np.inf, 1)
    fuel_limit = instance["shared_limits"]["fuel_kg"]
    if fuel_limit is not None:
        constrain({i: candidate["fuel_kg"] for i, (_, candidate) in enumerate(options)}, -np.inf, fuel_limit)

    rows, columns, values = [], [], []
    for row, coefficients in enumerate(constraints):
        for column, value in coefficients.items():
            rows.append(row)
            columns.append(column)
            values.append(value)
    matrix = csc_matrix((values, (rows, columns)), shape=(len(constraints), len(costs)))
    result = milp(costs, integrality=np.ones(len(costs)), bounds=Bounds(0, 1),
                  constraints=LinearConstraint(matrix, lower, upper), options={"mip_rel_gap": 0})
    if result.status == 2:
        return {"status": "infeasible_grid"}
    if not result.success:
        raise RuntimeError(f"Independent MILP failed: {result.message}")
    assignment = np.rint(result.x)
    residual = matrix @ assignment
    if np.any(residual < np.array(lower) - 1e-9) or np.any(residual > np.array(upper) + 1e-9):
        raise RuntimeError("Decoded MILP solution violates exported constraints")
    selected = {name: candidate["id"] for i, (name, candidate) in enumerate(options) if assignment[i]}
    return {"status": "optimal", "candidate_ids": [selected[name] for name in names],
            "cost": float(np.dot(costs, assignment))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path)
    args = parser.parse_args()
    print(json.dumps(solve_instance(json.loads(args.instance.read_text(encoding="utf-8"))), indent=2))
