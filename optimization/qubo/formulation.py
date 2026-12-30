"""Exact one-hot QUBO construction for validated fleet instances."""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, product
from math import prod

from .instance import Fleet


@dataclass(frozen=True)
class Qubo:
    fleet: Fleet
    status: str
    offset: Fraction
    coefficients: dict
    contributions: dict
    auxiliaries: tuple
    forbidden_fuel: tuple
    certificate: dict
    optimum: Fraction | None
    optima: tuple

    @property
    def size(self):
        return len(self.fleet.candidates) + len(self.auxiliaries)

    def _validate_bits(self, bits):
        if self.status == "infeasible":
            raise ValueError("No QUBO for a certified infeasible instance")
        if len(bits) != self.size or any(type(bit) is not int or bit not in (0, 1) for bit in bits):
            raise ValueError(f"Expected {self.size} binary values in variable order")

    def energy(self, bits):
        self._validate_bits(bits)
        return self.offset + sum(value for (i, j), value in self.coefficients.items() if bits[i] and bits[j])

    def encode(self, candidate_ids):
        if self.status == "infeasible":
            raise ValueError("No QUBO for a certified infeasible instance")
        if len(candidate_ids) != len(self.fleet.groups):
            raise ValueError("Provide one candidate ID for each spacecraft")
        bits = [0] * self.size
        for candidate_id, group in zip(candidate_ids, self.fleet.groups, strict=True):
            match = next((i for i in group if self.fleet.candidates[i].id == candidate_id), None)
            if match is None:
                raise ValueError(f"Candidate ID {candidate_id!r} was not retained in its group")
            bits[match] = 1
        for z, a, b in self.auxiliaries:
            bits[z] = bits[a] * bits[b]
        return tuple(bits)

    def decode(self, bits):
        self._validate_bits(bits)
        groups = [tuple(i for i in group if bits[i]) for group in self.fleet.groups]
        one_hot = all(len(group) == 1 for group in groups)
        selected = tuple(group[0] for group in groups) if one_hot else ()
        consistent = all(bits[z] == bits[a] * bits[b] for z, a, b in self.auxiliaries)
        feasible = one_hot and self.fleet.feasible(selected)
        return {
            "candidate_ids": [self.fleet.candidates[i].id for i in selected] if one_hot else None,
            "one_hot": one_hot,
            "auxiliaries_consistent": consistent,
            "classically_feasible": feasible,
            "valid": feasible and consistent,
            "objective": self.fleet.score(selected) if one_hot else None,
            "energy": self.energy(bits),
        }


def formulate(fleet: Fleet, *, tuple_limit=100_000, auxiliary_limit=10_000):
    """Use exact exported objectives and bounded, exact fuel tuple enumeration."""
    if type(tuple_limit) is not int or tuple_limit < 1 or type(auxiliary_limit) is not int or auxiliary_limit < 0:
        raise ValueError("Invalid formulation limits")
    combinations_count = prod(map(len, fleet.groups))
    if fleet.cap is not None and combinations_count > tuple_limit:
        raise ValueError(f"Shared fuel requires {combinations_count} tuples, above limit {tuple_limit}")

    optimum = None
    optima = []
    forbidden = []
    auxiliary_count = 0
    certified = combinations_count <= tuple_limit
    if certified:
        for selected in product(*fleet.groups):
            if fleet.fuel_failed(selected):
                auxiliary_count += max(0, len(selected) - 2)
                if auxiliary_count > auxiliary_limit:
                    raise ValueError(f"Shared fuel requires more than {auxiliary_limit} product auxiliaries")
                forbidden.append(selected)
                continue
            if any(fleet.pairs[key].incompatible for key in combinations(selected, 2)):
                continue
            score = fleet.score(selected)
            if optimum is None or score < optimum:
                optimum, optima = score, [selected]
            elif score == optimum:
                optima.append(selected)
        if optimum is None:
            return Qubo(fleet, "infeasible", Fraction(), {}, {}, (), tuple(forbidden),
                        {"certification": "empty_group" if not combinations_count else "exhaustive",
                         "classical_tuples": combinations_count}, None, ())

    all_costs = [candidate.score for candidate in fleet.candidates]
    all_costs.extend(pair.score for pair in fleet.pairs.values())
    lower = sum((min(Fraction(), cost) for cost in all_costs), Fraction())
    upper = sum((max(Fraction(), cost) for cost in all_costs), Fraction())
    target = optimum if certified else upper
    # Reserve a relative separation gap above the exact strict threshold.
    margin = max(upper - lower, Fraction(1)) / 1024
    penalty = target - lower + margin
    consistency = penalty + margin
    certificate = {
        "certification": "exhaustive" if certified else "all_state_objective_bound",
        "classical_tuples": combinations_count,
        "lower": lower,
        "upper": upper,
        "target": target,
        "penalty": penalty,
        "minimum_nonzero_violation": 1,
        "strict_margin": margin,
        "auxiliary_consistency_penalty": consistency if auxiliary_count else None,
        "maximum_fuel_saving_per_chain": penalty if auxiliary_count else None,
    }

    contributions = defaultdict(dict)

    def add(i, j, label, value):
        if value:
            row = contributions[min(i, j), max(i, j)]
            row[label] = row.get(label, Fraction()) + value

    for i, candidate in enumerate(fleet.candidates):
        add(i, i, "local_objective", candidate.score)
        add(i, i, "one_hot", -penalty)
    for group in fleet.groups:
        for i, j in combinations(group, 2):
            add(i, j, "one_hot", 2 * penalty)
    for (i, j), pair in fleet.pairs.items():
        add(i, j, "pair_objective", pair.score)
        if pair.incompatible:
            add(i, j, "incompatibility", penalty)

    auxiliaries = []
    for pattern in forbidden:
        if len(pattern) == 1:
            add(pattern[0], pattern[0], "shared_fuel", penalty)
            continue
        left = pattern[0]
        for right in pattern[1:-1]:
            z = len(fleet.candidates) + len(auxiliaries)
            auxiliaries.append((z, left, right))
            add(left, right, "product_consistency", consistency)
            add(left, z, "product_consistency", -2 * consistency)
            add(right, z, "product_consistency", -2 * consistency)
            add(z, z, "product_consistency", 3 * consistency)
            left = z
        add(left, pattern[-1], "shared_fuel", penalty)

    coefficients = {key: value for key, terms in contributions.items() if (value := sum(terms.values()))}
    return Qubo(fleet, "feasible" if certified else "uncertified", penalty * len(fleet.groups),
                coefficients, dict(contributions), tuple(auxiliaries), tuple(forbidden),
                certificate, optimum, tuple(optima))
