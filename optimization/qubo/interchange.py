"""Lossless solver interchange and resource summaries."""

from decimal import Decimal
from fractions import Fraction
import json
from math import isfinite

from .instance import BASELINE_COMMIT
from .ising import to_ising


SCHEMA = "q-leoguard.qubo"


def _exact_json(value):
    if isinstance(value, (Decimal, Fraction)):
        return str(value)
    if isinstance(value, dict):
        return {key: _exact_json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_exact_json(item) for item in value]
    return value


def dumps(value):
    return json.dumps(_exact_json(value), allow_nan=False, indent=2) + "\n"


def _resources(model):
    n = model.size
    coefficients = model.coefficients
    _, z, zz = to_ising(model.offset, coefficients, n)
    edges = [(i, j) for i, j in sorted(coefficients) if i != j]
    magnitudes = [abs(value) for value in coefficients.values()]
    minimum, maximum = min(magnitudes, default=None), max(magnitudes, default=None)
    largest_objective = max(
        [abs(c.score) for c in model.fleet.candidates] +
        [abs(p.score) for p in model.fleet.pairs.values()], default=Fraction())
    penalty = model.certificate.get("penalty")
    return {
        "decision_bits": len(model.fleet.candidates),
        "auxiliary_bits": len(model.auxiliaries),
        "raw_candidate_counts": model.fleet.counts,
        "retained_candidate_counts": list(map(len, model.fleet.groups)),
        "nonzero_linear": len(coefficients) - len(edges),
        "nonzero_quadratic": len(edges),
        "upper_triangle_density": Fraction(2 * len(coefficients), n * (n + 1)) if n else None,
        "interaction_edges": edges,
        "min_nonzero_magnitude": minimum,
        "max_magnitude": maximum,
        "dynamic_range": maximum / minimum if minimum else None,
        "penalty_to_largest_objective": penalty / largest_objective if largest_objective and penalty else None,
        "logical_z": sum(bool(value) for value in z),
        "logical_zz": len(zz),
    }


def _binary64_precision(offset, coefficients, margin):
    values = [offset, *coefficients.values()]
    try:
        rounded = [float(value) for value in values]
    except OverflowError:
        return {"supported": False}
    if not all(map(isfinite, rounded)):
        return {"supported": False}
    errors = [abs(value - Fraction(approx)) for value, approx in zip(values, rounded, strict=True)]
    bound = sum(errors, Fraction())
    return {"supported": True, "coefficient_cast_energy_error_bound": bound,
            "preserves_certified_invalid_gap_on_cast": 2 * bound < margin,
            "includes_evaluation_roundoff": False}


def artifact(model, instance_id, source_digest):
    fleet = model.fleet
    usable = model.status != "infeasible"
    ising = to_ising(model.offset, model.coefficients, model.size) if usable else None
    return {
        "schema": SCHEMA,
        "schema_version": 1,
        "instance_id": instance_id,
        "source": {"baseline_commit": BASELINE_COMMIT, "sha256": source_digest,
                   "sha256_basis": "UTF-8 source text with LF line endings",
                   "schema": "q-leoguard.finite-fleet", "schema_version": fleet.schema_version},
        "status": model.status,
        "variable_order": [
            {"index": i, "kind": "plan", "spacecraft": c.spacecraft, "candidate_id": c.id,
             "no_burn": c.no_burn, "local_score": c.score, "fuel_kg": c.fuel}
            for i, c in enumerate(fleet.candidates)
        ] + [{"index": z, "kind": "product", "inputs": [a, b]} for z, a, b in model.auxiliaries],
        "one_hot_groups": [{"spacecraft": name, "variables": group}
                           for name, group in zip(fleet.names, fleet.groups, strict=True)],
        "endianness": {"assignment": "ascending variable index",
                       "qiskit_count_string": "variable 0 at rightmost position"},
        "energy_scale": "1",
        "precision": {"encoding": "exact rational strings", "serialization_error_bound": "0",
                      "binary64_qubo": _binary64_precision(model.offset, model.coefficients,
                                                           model.certificate["strict_margin"]) if usable else None,
                      "binary64_ising": _binary64_precision(ising[0], {
                          **{(i, i): h for i, h in enumerate(ising[1])}, **ising[2]},
                          model.certificate["strict_margin"]) if usable else None},
        "matrix": {
            "convention": "upper_triangular_once",
            "dimensions": [model.size, model.size],
            "offset": model.offset,
            "entries": [[i, j, value] for (i, j), value in sorted(model.coefficients.items())],
            "contributions": [[i, j, terms] for (i, j), terms in sorted(model.contributions.items())],
        } if usable else None,
        "ising": {"offset": ising[0], "z": ising[1],
                  "zz": [[i, j, v] for (i, j), v in sorted(ising[2].items())]} if usable else None,
        "objective_configuration": fleet.objectives,
        "comparison": {"objective": "exact sum of JSON decimal coefficients",
                       "objective_ties": "exact equality",
                       "fuel": "CPython 3.12 binary64 compensated sum in spacecraft order, reject if greater",
                       "fuel_limit_kg": fleet.cap,
                       "incompatible_pairs": [key for key, pair in sorted(fleet.pairs.items()) if pair.incompatible],
                       "forbidden_fuel_tuples": model.forbidden_fuel},
        "penalty_certificate": model.certificate,
        "reference": {
            "frozen_executable": fleet.source_reference,
            "mathematical_optimum": model.optimum,
            "optimal_assignments": [[fleet.candidates[i].id for i in selection]
                                    for selection in model.optima],
        },
        "resources": _resources(model) if usable else {
            "raw_candidate_counts": fleet.counts, "retained_candidate_counts": list(map(len, fleet.groups)),
        },
    }


def reconstruct(document):
    """Recover (size, offset, coefficients) and verify the contribution ledger."""
    if document["schema"] != SCHEMA or document["schema_version"] != 1:
        raise ValueError("Unsupported QUBO interchange")
    matrix = document["matrix"]
    if matrix is None:
        raise ValueError("No matrix for a certified infeasible instance")
    size = len(document["variable_order"])
    if matrix["dimensions"] != [size, size] or matrix["convention"] != "upper_triangular_once":
        raise ValueError("Invalid QUBO dimensions or convention")
    coefficients = {}
    for i, j, value in matrix["entries"]:
        if (type(i) is not int or type(j) is not int or not 0 <= i <= j < size
                or (i, j) in coefficients or not isinstance(value, str)):
            raise ValueError("Invalid sparse QUBO coefficient")
        coefficients[i, j] = Fraction(value)
        if not coefficients[i, j]:
            raise ValueError("Sparse QUBO coefficients must be nonzero")
    ledger = {}
    for i, j, components in matrix["contributions"]:
        if type(i) is not int or type(j) is not int or not 0 <= i <= j < size or (i, j) in ledger:
            raise ValueError("Invalid coefficient contribution")
        ledger[i, j] = sum(Fraction(value) for value in components.values())
    if {key: value for key, value in ledger.items() if value} != coefficients:
        raise ValueError("QUBO coefficient contributions do not sum to the matrix")
    return size, Fraction(matrix["offset"]), coefficients
