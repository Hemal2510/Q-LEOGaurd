import json

import numpy as np
import pytest

from classical.fleet import Option, PairCheck, optimize_fleet
from evaluation.objectives import PROFILES
from mathematics.trajectory import build_arcs
from models import BurnPlan, EvaluationResult, SpacecraftParams, StateVector
from scenarios.acceptance import reference_arc
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet


def test_provisional_profiles_require_eleven_nonnegative_weights():
    assert set(PROFILES) == {"Fuel only", "Balanced", "Safety priority", "Fuel priority"}
    assert all(len(weights) == 11 and min(weights) >= 0 and sum(weights) > 0 for weights in PROFILES.values())


def test_propagated_tradeoff_changes_winner_without_changing_hard_gates():
    config = synthetic_fleet(1, 1, 1)
    fuel = run_fleet_experiment(config)
    config["base"]["objectives"]["weights"] = [1, 0, .01, 0, 0, 0, 0, 0, 0, 0, 0]
    margin = run_fleet_experiment(config)
    assert fuel["validation_status"] == margin["validation_status"] == "passed"
    a, b = fuel["alternatives"][0]["commands"]["SC-1"], margin["alternatives"][0]["commands"]["SC-1"]
    assert a["delta_v_m_s"] == .5
    assert b["delta_v_m_s"] == 1.
    assert [row["feasible"] for row in fuel["local_candidates"]["SC-1"]] == [
        row["feasible"] for row in margin["local_candidates"]["SC-1"]
    ]
    for row in margin["local_candidates"]["SC-1"]:
        terms = row["objective_terms"]
        assert len(terms) == 11
        assert terms["f3"]["normalized"] == pytest.approx(terms["f3"]["raw"]["fuel_kg"] / terms["f3"]["scale"])
        assert terms["f2"]["contribution"] == 0.
        assert terms["f5"]["raw"] is None
        assert terms["f5"]["unavailable_reason"]
        assert row["score"] == pytest.approx(sum(term["contribution"] for term in terms.values()))


def test_active_missing_objective_fails_explicitly():
    config = synthetic_fleet(1, 1, 1)
    config["base"]["objectives"]["weights"] = PROFILES["Balanced"]
    with pytest.raises(ValueError, match="Active objective f5 is unavailable"):
        run_fleet_experiment(config)


def test_shared_fuel_gate_and_coupled_cost_agree_with_enumeration():
    plan = BurnPlan(.5, [10], [[0, 1, 0]], [1])
    options = tuple(Option(value, EvaluationResult(cost, {}, {}, {}, True))
                    for value, cost in ((None, 0), (plan, 1)))
    choices = {"A": options, "B": options}

    def pair(a, x, b, y):
        distance = 200 if x.plan or y.plan else 100
        return (PairCheck("horizon", 1, distance, None, 50 - distance, None),)

    args = {"shared_constraints": lambda selected: {
                "fleet_budget": sum(row.plan is not None for row in selected.values()) - 1,
            },
            "coupled_cost": lambda evidence: {
                "preference": max(0, (200 - evidence[0][2].distance_m) / 20),
            },
            "top_k": 3}
    expected = optimize_fleet(choices, pair, method="enumeration", **args)
    actual = optimize_fleet(choices, pair, **args)
    assert expected.alternatives == actual.alternatives
    assert [item.indices for item in actual.alternatives] == [(0, 1), (1, 0), (0, 0)]
    assert actual.alternatives[-1].coupled_contributions["preference"] == 5
    assert actual.alternatives[0].shared_residuals["fleet_budget"] == 0


def test_full_horizon_checks_catalog_and_json_round_trip():
    config = synthetic_fleet(2, 2, 1)
    result = run_fleet_experiment(json.loads(json.dumps(config)))
    assert result["validation_status"] == "passed"
    assert result["search"]["certified"]
    assert len(result["independent_replay"]) == 5  # four controlled–fixed pairs plus one controlled pair
    assert all(row["pass"] for row in result["independent_replay"])
    assert result["timing_s"]["with_replay"] >= result["timing_s"]["optimization_total"] > 0
    json.dumps(result, allow_nan=False)


def test_catalog_screen_rejects_secondary_after_primary_window():
    config = synthetic_fleet(1, 1, 1)
    actor = config["actors"]["SC-1"]
    low = BurnPlan(**actor["plans"][1])
    arcs, _ = build_arcs(StateVector(**actor["state"]), 750., SpacecraftParams(**actor["spacecraft"]), low)
    late_tca = 710.
    target = arcs[-1].trajectory(late_tca).copy()
    target[5] += 200.
    y = reference_arc(target, late_tca, 0)(0.)
    config["fixed"]["Late secondary"] = {
        "state": {"r_m": y[:3].tolist(), "v_m_s": y[3:].tolist(), "t_s": 0.},
        "covariance_diagonal": [4., 4., 4., 1e-5, 1e-5, 1e-5], "combined_radius_m": 2.,
    }
    result = run_fleet_experiment(config)
    rejected = result["local_candidates"]["SC-1"][2]
    assert "g1" not in rejected["rejections"] and "g3" in rejected["rejections"]
    assert result["alternatives"][0]["commands"]["SC-1"]["delta_v_m_s"] == 1.
    assert result["validation_status"] == "passed"
    late, = [row for row in result["independent_replay"] if row["second"] == "Late secondary"]
    assert late["tca_s"] > config["base"]["nominal_tca_s"] + 100
