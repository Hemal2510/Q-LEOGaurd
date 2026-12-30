from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, product
import json
from pathlib import Path
from random import Random

import pytest

from qubo.formulation import formulate
from qubo.instance import fuel_total, parse_instance, read_json
from qubo.interchange import artifact, dumps, reconstruct
from qubo.validation import validate


ROOT = Path(__file__).resolve().parents[1]


def finite_fleet(scores, *, fuels=None, cap=None, pairs=None, failures=()):
    names = [f"SC-{i}" for i in range(len(scores))]
    fuels = fuels or [[0] * len(group) for group in scores]
    pairs = pairs or {}
    rows = {}
    for i, name in enumerate(names):
        rows[name] = [
            {"id": j, "score": score, "plan": None if j == 0 else {},
             "fuel_kg": fuels[i][j], "residuals": {"g1": [int((i, j) in failures)]},
             "feasible": (i, j) not in failures}
            for j, score in enumerate(scores[i])
        ]
    table = []
    for i, j in combinations(range(len(names)), 2):
        for a, b in product(rows[names[i]], rows[names[j]]):
            if not a["feasible"] or not b["feasible"]:
                continue
            score, blocked = pairs.get((i, a["id"], j, b["id"]), (0, False))
            table.append({"first": names[i], "first_candidate": a["id"],
                          "second": names[j], "second_candidate": b["id"],
                          "preference_cost": score, "incompatible": blocked,
                          "checks": [{"distance_residual_m": int(blocked), "probability_residual": None}]})
    return {"schema": "q-leoguard.finite-fleet", "schema_version": 2,
            "spacecraft_order": names, "spacecraft_candidates": rows,
            "objective_configuration": {"weights": [0] * 11, "scales": [1] * 11,
                                        "orbit_scales": [1] * 6, "turn_scale_rad": 1, "lead_cap_s": 1},
            "shared_limits": {"fuel_kg": cap}, "pair_table": table}


def check(data, **limits):
    model = formulate(parse_instance(data), **limits)
    serialized = json.loads(dumps(artifact(model, "fixture", "fixture")))
    matrix = reconstruct(serialized) if model.status != "infeasible" else None
    return model, serialized, validate(model, serialized, matrix)


@pytest.mark.parametrize("file,bits,ids,expected,count", [
    ("example-finite-fleet.json", 6, [2, 2], "0.23172683195696198", 9),
    ("example-shared-fuel-fleet.json", 6, [2, 2], "0.2417268319573345", 5),
    ("example-coordinated-multievent.json", 3, [3, 1], "-2.4241493538479957", 1),
])
def test_frozen_examples(file, bits, ids, expected, count):
    model, artifact_data, results = check(read_json(ROOT / file))
    assert model.size == bits
    assert not model.auxiliaries
    assert results["binary_states"] == 2 ** bits
    assert results["feasible_classical_assignments"] == count
    assert results["optimal_assignments"] == 1
    assert results["minimum_invalid_gap"] >= model.certificate["strict_margin"]
    assert float(results["minimum_energy"]) == pytest.approx(float(expected), rel=1e-15)
    assert artifact_data["reference"]["optimal_assignments"] == [ids]
    assert model.decode(model.encode(ids))["valid"]
    assert model.offset == model.certificate["penalty"] * 2
    cast_bound = Fraction(artifact_data["precision"]["binary64_ising"]["coefficient_cast_energy_error_bound"])
    assert 2 * cast_bound < results["minimum_invalid_gap"]
    if results["minimum_distinct_feasible_gap"] is not None:
        assert 2 * cast_bound < results["minimum_distinct_feasible_gap"]


@pytest.mark.parametrize("scores,failures,expected", [
    ([[0, 3]], (), [[0]]),
    ([[0, 3]], ((0, 0),), [[1]]),
    ([[-3, -3, 0]], (), [[0], [1]]),
    ([[0, 3]], ((0, 0), (0, 1)), []),
])
def test_local_cases(scores, failures, expected):
    model, serialized, _ = check(finite_fleet(scores, failures=failures))
    assert serialized["reference"]["optimal_assignments"] == expected
    if not expected:
        assert model.status == "infeasible"
        assert serialized["matrix"] is None


def test_pair_rewards_and_joint_infeasibility():
    model, serialized, _ = check(finite_fleet([[0, 1], [0, 1]], pairs={
        (0, 1, 1, 1): (-3, False), (0, 0, 1, 0): (2, False),
    }))
    assert serialized["reference"]["optimal_assignments"] == [[1, 1]]
    assert model.optimum == -1
    model, _, _ = check(finite_fleet([[0], [0]], pairs={(0, 0, 1, 0): (0, True)}))
    assert model.status == "infeasible"


def test_three_way_shared_fuel_and_auxiliary_consistency():
    data = finite_fleet([[0, -1]] * 3, fuels=[[0, 1]] * 3, cap=2)
    model, artifact_data, results = check(data)
    assert len(model.auxiliaries) == 1
    assert results["binary_states"] == 128
    assert results["feasible_classical_assignments"] == 7
    assert artifact_data["reference"]["optimal_assignments"] == [[0, 1, 1], [1, 0, 1], [1, 1, 0]]
    for ids in ((0, 1, 1), (1, 0, 1), (1, 1, 0)):
        assert model.decode(model.encode(ids))["valid"]
    bits = model.encode([1, 1, 1])
    assert not model.decode(bits)["classically_feasible"]
    assert model.energy(bits) < model.energy((*bits[:-1], 0))
    with pytest.raises(ValueError, match="above limit"):
        formulate(parse_instance(data), tuple_limit=7)
    with pytest.raises(ValueError, match="product auxiliaries"):
        formulate(parse_instance(data), auxiliary_limit=0)


def test_fuel_binary64_boundary():
    model, _, _ = check(finite_fleet([[0, -1]] * 2, fuels=[[0, Decimal(".1")], [0, Decimal(".2")]],
                                    cap=Decimal(".3")))
    assert not model.decode(model.encode([1, 1]))["valid"]
    assert fuel_total([1e16, 1.0, 1.0]) == 1e16 + 2
    allowed, _, _ = check(finite_fleet([[0, -1]] * 2, fuels=[[0, Decimal(".1")], [0, Decimal(".2")]],
                                      cap=Decimal(".30000000000000004")))
    assert allowed.decode(allowed.encode([1, 1]))["valid"]


def test_four_craft_product_chain():
    data = finite_fleet([[0], [0], [0], [0, -1]], fuels=[[1], [1], [1], [0, 1]], cap=3)
    model, _, results = check(data)
    assert model.auxiliaries == ((5, 0, 1), (6, 5, 2))
    assert results["feasible_classical_assignments"] == 1
    assert not model.decode(model.encode([0, 0, 0, 1]))["valid"]


def test_decimal_precision_and_fallback_bound():
    data = finite_fleet([[Decimal("1.00000000000000001"), Decimal("1.00000000000000002")], [0]])
    model, _, results = check(data, tuple_limit=1)
    assert model.status == "uncertified"
    assert results["minimum_distinct_feasible_gap"] == Fraction(1, 10**17)
    assert model.energy(model.encode([0, 0])) < model.energy(model.encode([1, 0]))


@pytest.mark.parametrize("change", [
    lambda d: d["pair_table"].clear(),
    lambda d: d["pair_table"].append(d["pair_table"][0]),
    lambda d: d["shared_limits"].update(power=5),
    lambda d: d.update(global_objective=[]),
    lambda d: d["spacecraft_candidates"]["SC-0"][0].update(score=float("inf")),
    lambda d: d["spacecraft_candidates"]["SC-0"][0].update(residuals={"g1": [float("nan")]}),
    lambda d: d["spacecraft_candidates"]["SC-0"][0].update(feasible=False),
    lambda d: d["pair_table"][0].update(preference_cost=float("nan")),
    lambda d: d["pair_table"][0].update(incompatible=True),
])
def test_invalid_input(change):
    data = finite_fleet([[0], [0]])
    change(data)
    with pytest.raises(ValueError):
        parse_instance(data)


def test_serialization_rejects_changed_matrix():
    _, serialized, _ = check(finite_fleet([[0, 1]]))
    broken = deepcopy(serialized)
    broken["matrix"]["entries"][0][-1] = "100"
    with pytest.raises(ValueError, match="contributions"):
        reconstruct(broken)


def test_seeded_random_oracle():
    random = Random(1358)
    for _ in range(30):
        count = random.choice((2, 3))
        scores = [[random.randint(-3, 3) for _ in range(2)] for _ in range(count)]
        fuels = [[0, random.randrange(4)] for _ in range(count)]
        cap = random.randrange(5)
        pairs = {(i, a, j, b): (random.randint(-3, 3), random.random() < .15)
                 for i, j in combinations(range(count), 2) for a, b in product(range(2), repeat=2)}
        expected = {}
        for ids in product(range(2), repeat=count):
            cross = [pairs[i, ids[i], j, ids[j]] for i, j in combinations(range(count), 2)]
            if sum(fuels[i][p] for i, p in enumerate(ids)) <= cap and not any(block for _, block in cross):
                expected[ids] = sum(scores[i][p] for i, p in enumerate(ids)) + sum(v for v, _ in cross)
        model, serialized, _ = check(finite_fleet(scores, fuels=fuels, cap=cap, pairs=pairs))
        best = min(expected.values(), default=None)
        assert model.optimum == best
        assert {tuple(ids) for ids in serialized["reference"]["optimal_assignments"]} == {
            ids for ids, score in expected.items() if score == best
        }
