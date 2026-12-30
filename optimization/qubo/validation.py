"""Exhaustive acceptance checks for small matrices and their classical oracle."""

from fractions import Fraction
from itertools import combinations, product
from math import isclose

from .ising import ising_energy


def _require(condition, message):
    if not condition:
        raise ValueError(f"Equivalence validation failed: {message}")


def _polynomial_reference(model, bits):
    """Evaluate the unexpanded objective and gates before matrix construction."""
    fleet = model.fleet
    active = [i for i in range(len(fleet.candidates)) if bits[i]]
    objective = sum((fleet.candidates[i].score for i in active), Fraction())
    objective += sum(row.score for (i, j), row in fleet.pairs.items() if bits[i] and bits[j])
    penalty = model.certificate["penalty"]
    violations = sum((sum(bits[i] for i in group) - 1) ** 2 for group in fleet.groups)
    violations += sum(row.incompatible for (i, j), row in fleet.pairs.items() if bits[i] and bits[j])
    # Each unshared chain stores the prefix product of one forbidden tuple.
    next_aux = len(fleet.candidates)
    for pattern in model.forbidden_fuel:
        if len(pattern) <= 2:
            violations += int(all(bits[i] for i in pattern))
        else:
            next_aux += len(pattern) - 2
            violations += bits[next_aux - 1] * bits[pattern[-1]]
    consistency = 0
    for z, a, b in model.auxiliaries:
        consistency += (3 * bits[z] if bits[a] == bits[b] == 0
                        else 1 - bits[z] if bits[a] == bits[b] == 1 else bits[z])
    return objective + penalty * violations + (model.certificate["auxiliary_consistency_penalty"] or 0) * consistency


def validate(model, serialized, reconstruction, *, max_bits=18):
    if model.status != "infeasible" and model.size > max_bits:
        raise ValueError(f"Exhaustive validation limited to {max_bits} bits")
    fleet = model.fleet
    objective = {}
    for selected in product(*fleet.groups):
        edges = [fleet.pairs[key] for key in combinations(selected, 2)]
        if not any(edge.incompatible for edge in edges) and not fleet.fuel_failed(selected):
            objective[selected] = (sum(fleet.candidates[i].score for i in selected)
                                   + sum(edge.score for edge in edges))
    if model.status == "infeasible":
        _require(not objective and serialized["matrix"] is None, "false infeasibility certificate")
        return {"status": "infeasible", "feasible_classical_assignments": 0}
    _require(bool(objective), "matrix provided for a jointly infeasible instance")
    size, offset, coefficients = reconstruction
    _require((size, offset, coefficients) == (model.size, model.offset, model.coefficients),
             "serialization changed an exact coefficient")
    ising_row = serialized["ising"]
    ising = (Fraction(ising_row["offset"]), tuple(map(Fraction, ising_row["z"])),
             {(i, j): Fraction(value) for i, j, value in ising_row["zz"]})
    optimum = min(objective.values())
    optima = {selected for selected, score in objective.items() if score == optimum}
    certificate = model.certificate
    _require(certificate["lower"] <= optimum <= certificate["target"]
             and certificate["penalty"] == certificate["target"] - certificate["lower"]
             + certificate["strict_margin"] and certificate["strict_margin"] > 0,
             "invalid strict penalty certificate")
    source = fleet.source_reference
    if model.optimum is not None:
        _require(model.optimum == optimum and set(model.optima) == optima, "incorrect optimum certificate")
    if source and source.get("solutions"):
        by_ids = {tuple(fleet.candidates[i].id for i in selected): score for selected, score in objective.items()}
        for row in source["solutions"]:
            ids = tuple(row["candidate_ids"])
            _require(ids in by_ids and isclose(float(by_ids[ids]), float(row["cost"]),
                                              rel_tol=1e-14, abs_tol=1e-14), "source score disagrees")
        _require(by_ids[tuple(source["solutions"][0]["candidate_ids"])] == optimum,
                 "source best candidate differs from exact objective optimum")

    invalid_min = None
    correct_optima = set()
    best_by_decisions = {}
    for bits in product((0, 1), repeat=size):
        energy = offset + sum(value for (i, j), value in coefficients.items() if bits[i] and bits[j])
        _require(energy == _polynomial_reference(model, bits), "matrix and unexpanded polynomial disagree")
        _require(energy == ising_energy(ising, bits), "Ising substitution changed a basis energy")
        chosen = [tuple(i for i in group if bits[i]) for group in fleet.groups]
        selected = tuple(row[0] for row in chosen) if all(len(row) == 1 for row in chosen) else None
        consistent = all(bits[z] == (bits[a] & bits[b]) for z, a, b in model.auxiliaries)
        expected_valid = selected in objective and consistent
        decoded = model.decode(bits)
        _require(decoded["valid"] == expected_valid and decoded["energy"] == energy,
                 "decode or energy mismatch")
        if expected_valid:
            _require(energy == objective[selected] == decoded["objective"], "feasible energy changed")
            _require(model.encode(decoded["candidate_ids"]) == bits, "encode/decode mismatch")
            if energy == optimum:
                correct_optima.add(selected)
        else:
            _require(energy > optimum, "invalid assignment matches or beats feasible incumbent")
            _require(energy - optimum >= certificate["strict_margin"], "energy violates certified margin")
            invalid_min = energy if invalid_min is None else min(energy, invalid_min)
        decision = bits[:len(fleet.candidates)]
        best_by_decisions[decision] = min(energy, best_by_decisions.get(decision, energy))
    for decision, minimum in best_by_decisions.items():
        consistent = list(decision) + [0] * len(model.auxiliaries)
        for z, a, b in model.auxiliaries:
            consistent[z] = consistent[a] * consistent[b]
        _require(minimum == _polynomial_reference(model, consistent),
                 "incorrect conditional auxiliary minimum")
    _require(correct_optima == optima, "incomplete optimal-assignment set")
    min_gap = None
    scores = sorted(set(objective.values()))
    if len(scores) > 1:
        min_gap = min(b - a for a, b in zip(scores, scores[1:]))
    return {"status": "validated", "binary_states": 2 ** size,
            "feasible_classical_assignments": len(objective), "optimal_assignments": len(optima),
            "minimum_invalid_gap": None if invalid_min is None else invalid_min - optimum,
            "minimum_distinct_feasible_gap": min_gap, "minimum_energy": optimum}
