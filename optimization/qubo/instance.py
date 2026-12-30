"""Validated input for the frozen finite-fleet decomposition."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
import json
from math import isfinite
from pathlib import Path


BASELINE_COMMIT = "912a2384675d3c0ba8df8c3586b9123d230d3045"

_CANDIDATE_FIELDS = {
    "id", "score", "plan", "fuel_kg", "residuals", "feasible", "burn_durations_s",
    "classes", "constraint_status", "delta_v_m_s", "event_burns", "event_checks",
    "objective_status", "objective_terms", "objectives", "per_burn_delta_v_m_s",
    "rejections", "soft_cost",
}
_PAIR_FIELDS = {"first", "second", "first_candidate", "second_candidate",
                "preference_cost", "incompatible", "checks"}


def _unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"Nonfinite JSON number: {value}")


def parse_json(source):
    return json.loads(source, parse_float=Decimal, parse_constant=_invalid_constant,
                      object_pairs_hook=_unique_object)


def read_json(path):
    return parse_json(Path(path).read_text(encoding="utf-8"))


def number(value):
    """A finite number in the numeric domain of the frozen evaluator."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, Fraction)):
        raise ValueError(f"Expected finite number, got {value!r}")
    try:
        if isfinite(float(value)):
            return Fraction(str(value))
    except (OverflowError, ValueError):
        pass
    raise ValueError(f"Expected finite number, got {value!r}")


def _positive_residual(value):
    if value in ("inf", "-inf"):
        return value == "inf"
    # Signs are evaluated in the source evaluator's binary64 domain.
    return float(number(value)) > 0


def fuel_total(fuels):
    """Frozen CPython 3.12 binary64 float sum, in spacecraft order."""
    total = correction = 0.0
    for fuel in fuels:
        value = float(fuel)
        updated = total + value
        if not isfinite(updated):
            return updated
        if abs(total) >= abs(value):
            correction += (total - updated) + value
        else:
            correction += (value - updated) + total
        total = updated
    return total + correction if correction and isfinite(correction) else total


def _pair_failed(check):
    residuals = [check["distance_residual_m"]]
    if check["probability_residual"] is not None:
        residuals.append(check["probability_residual"])
    residuals.extend(value for row in check.get("timing_residuals", {}).values() for value in row.values())
    return any([_positive_residual(value) for value in residuals])


@dataclass(frozen=True)
class Candidate:
    spacecraft: str
    id: int
    score: Fraction
    fuel: Fraction
    no_burn: bool


@dataclass(frozen=True)
class Pair:
    score: Fraction
    incompatible: bool


@dataclass(frozen=True)
class Fleet:
    names: tuple
    groups: tuple
    candidates: tuple
    pairs: dict
    cap: Fraction | None
    counts: tuple
    objectives: dict
    source_reference: dict | None
    schema_version: int

    def score(self, selected):
        return (sum((self.candidates[i].score for i in selected), Fraction())
                + sum(self.pairs[i, j].score for i, j in combinations(selected, 2)))

    def fuel_failed(self, selected):
        return self.cap is not None and fuel_total(
            self.candidates[i].fuel for i in selected) > float(self.cap)

    def feasible(self, selected):
        return (not any(self.pairs[i, j].incompatible for i, j in combinations(selected, 2))
                and not self.fuel_failed(selected))


def _parse(data):
    supported = {"schema", "schema_version", "spacecraft_order", "spacecraft_candidates",
                 "pair_table", "shared_limits", "scenario", "software",
                 "objective_configuration", "classical_reference"}
    if (data["schema"] != "q-leoguard.finite-fleet" or type(data["schema_version"]) is not int
            or data["schema_version"] not in (1, 2) or data.keys() - supported):
        raise ValueError("Unsupported finite-fleet schema or top-level fields")
    limits = data["shared_limits"]
    if limits.keys() != {"fuel_kg"}:
        raise ValueError("Only the shared fuel_kg limit is supported")
    cap = None if limits["fuel_kg"] is None else number(limits["fuel_kg"])
    if cap is not None and cap < 0:
        raise ValueError("Fuel cap must be nonnegative")
    names = tuple(data["spacecraft_order"])
    rows = data["spacecraft_candidates"]
    if (not isinstance(data["spacecraft_order"], list) or not names
            or any(not isinstance(name, str) or not name for name in names)
            or len(names) != len(set(names)) or set(names) != rows.keys()):
        raise ValueError("Invalid spacecraft order or candidate groups")
    groups, candidates, counts = [], [], []
    index = {}
    for name in names:
        if not isinstance(rows[name], list):
            raise ValueError("Spacecraft candidates must be arrays")
        ids = [row["id"] for row in rows[name]]
        if any(type(i) is not int or i < 0 for i in ids) or len(ids) != len(set(ids)):
            raise ValueError(f"Invalid or duplicate candidate ID for {name}")
        groups.append([])
        counts.append(len(ids))
        for row in sorted(rows[name], key=lambda row: row["id"]):
            if row.keys() - _CANDIDATE_FIELDS:
                raise ValueError("Unsupported candidate fields")
            residuals = row["residuals"]
            if any(not isinstance(values, list) for values in residuals.values()):
                raise ValueError("Local residuals must be arrays")
            feasible = not any([_positive_residual(value)
                                for values in residuals.values() for value in values])
            if type(row["feasible"]) is not bool or row["feasible"] != feasible:
                raise ValueError(f"Local residual/feasibility mismatch for {name}/{row['id']}")
            fuel = number(row["fuel_kg"])
            score = number(row["score"])
            if fuel < 0:
                raise ValueError("Candidate fuel must be nonnegative")
            if row["plan"] is not None and not isinstance(row["plan"], dict):
                raise ValueError("Candidate plan must be an object or null")
            if feasible:
                groups[-1].append(len(candidates))
                index[name, row["id"]] = len(candidates)
                candidates.append(Candidate(name, row["id"], score, fuel, row["plan"] is None))

    pairs = {}
    for row in data["pair_table"]:
        if row.keys() != _PAIR_FIELDS:
            raise ValueError("Unsupported or incomplete pair fields")
        for key in ("first_candidate", "second_candidate"):
            if type(row[key]) is not int:
                raise ValueError("Pair candidate IDs must be integers")
        first = index[row["first"], row["first_candidate"]]
        second = index[row["second"], row["second_candidate"]]
        key = first, second
        if first >= second or candidates[first].spacecraft == candidates[second].spacecraft or key in pairs:
            raise ValueError("Duplicate pair or invalid pair ordering")
        if type(row["incompatible"]) is not bool or not isinstance(row["checks"], list):
            raise ValueError("Invalid pair incompatibility or evidence")
        if row["incompatible"] != any([_pair_failed(check) for check in row["checks"]]):
            raise ValueError("Pair evidence disagrees with incompatibility")
        pairs[key] = Pair(number(row["preference_cost"]), row["incompatible"])
    expected = sum(len(a) * len(b) for a, b in combinations(groups, 2))
    if len(pairs) != expected:
        raise ValueError("Pair table must cover every retained cross-spacecraft pair")
    objectives = data["objective_configuration"]
    if objectives.keys() != {"weights", "scales", "orbit_scales", "turn_scale_rad", "lead_cap_s"}:
        raise ValueError("Unsupported or incomplete objective configuration")
    for key, size, strictly_positive in (("weights", 11, False), ("scales", 11, True),
                                         ("orbit_scales", 6, True)):
        values = [number(value) for value in objectives[key]]
        if len(values) != size or any(value < 0 or (strictly_positive and not value) for value in values):
            raise ValueError(f"Invalid objective configuration: {key}")
    for key in ("turn_scale_rad", "lead_cap_s"):
        if number(objectives[key]) <= 0:
            raise ValueError(f"Invalid objective configuration: {key}")
    return Fleet(names, tuple(map(tuple, groups)), tuple(candidates), pairs, cap, tuple(counts),
                 objectives, data.get("classical_reference"), data["schema_version"])


def parse_instance(data):
    try:
        return _parse(data)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Malformed finite-fleet instance: {error}") from error
