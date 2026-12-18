"""Regression coverage for the experiment interface used by the dashboard."""

import json

import pytest

from scenarios.research import preset, run_experiment


@pytest.mark.parametrize("name, status, selection, gate", [
    ("Already safe", "feasible_no_burn", 0, None),
    ("One feasible avoidance burn", "feasible_maneuver", 1, None),
    ("Several feasible burns", "feasible_maneuver", 2, None),
    ("Too late", "no_feasible_candidate", None, "g11"),
    ("Hardware limit", "no_feasible_candidate", None, "g7"),
    ("Secondary conjunction", "no_feasible_candidate", None, "g3"),
])
def test_dashboard_preset_round_trips_as_json(name, status, selection, gate):
    config = json.loads(json.dumps(preset(name)))
    result = run_experiment(config)
    assert result["status"] == status
    assert result["selected_id"] == selection
    assert result["candidate_count"] == 1 + len(config["plans"])
    if gate:
        assert gate in result["candidates"][1]["rejections"]
    if status == "feasible_maneuver":
        assert "Optimized / Primary" in result["separation_m"]
        assert result["encounters"][-1]["miss_distance_m"] > config["policy"]["d_safe_m"]
    if name == "Secondary conjunction":
        assert "Nominal / Secondary 1" in result["separation_m"]
    json.dumps(result, allow_nan=False)


def test_custom_expanded_grid_reports_all_objectives_and_constraint_groups():
    config = preset("One feasible avoidance burn")
    config["solver"] = "expanded"
    config["max_burns"] = 2
    config["policy"].update(tau_up_s=2, tau_lat_s=2, tau_review_s=2, tau_verify_s=4,
                            t_corr_s=10, h_max_m=800000, k_age_m_s=0)
    config["spacecraft"]["t_cool_s"] = 20
    config["plans"].append({"dv_total_m_s": .8, "t_b_s": [100, 225],
                            "u_rtn": [[0, 1, 0], [0, 1, 0]], "alpha": [.5, .5]})
    result = run_experiment(config)
    assert result["status"] == "feasible_maneuver"
    assert result["candidate_count"] == 3
    for row in result["candidates"]:
        assert set(row["objectives"]) == {f"f{i}" for i in range(1, 12)}
        assert {f"g{i}" for i in range(1, 24)} <= row["residuals"].keys()
    assert result["encounters"][0]["pc"] > result["encounters"][-1]["pc"]


def test_invalid_epoch_raises_before_optimization():
    config = preset("Already safe")
    config["states"][1]["t_s"] = 1
    with pytest.raises(ValueError, match="common epoch"):
        run_experiment(config)
