import json

import numpy as np
import pytest
from scipy.integrate import dblquad
from scipy.optimize import brentq

from evaluation.formulation import Encounter
from evaluation.fleet_encounters import ScreenWindow, Track, screen_pair
from mathematics.trajectory import Arc
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet
from validation.binary_reference import solve_instance


def test_out_of_horizon_candidate_is_rejected_and_other_plans_are_ranked():
    config = synthetic_fleet(1, 1)
    config["actors"]["SC-1"]["plans"][0]["t_b_s"] = [900.]
    result = run_fleet_experiment(config)
    assert result["local_candidates"]["SC-1"][1]["rejections"] == {"burn_horizon": [1.]}
    assert result["alternatives"][0]["indices"] == [2]
    assert result["validation_status"] == "passed"


def test_malformed_plan_keeps_its_id_without_displacing_other_candidates():
    config = synthetic_fleet(1, 1)
    config["actors"]["SC-1"]["plans"][0]["alpha"] = [2.]
    result = run_fleet_experiment(config, export_instance=True)
    assert result["local_candidates"]["SC-1"][1]["rejections"] == {"candidate_definition": [1.]}
    assert result["alternatives"][0]["indices"] == [2]
    assert solve_instance(result["optimization_instance"])["candidate_ids"] == [2]


@pytest.mark.parametrize(("covariance", "mean"), [
    ([[9., 5.], [5., 4.]], [2., -1.]),
    ([[16., 0.], [0., .04]], [9., .5]),
    ([[4., 0.], [0., 4.]], [8., 0.]),
])
def test_disk_probability_against_independent_polar_integral(covariance, mean):
    expected = polar_probability(covariance, mean)
    assert modeled_probability(covariance, mean) == pytest.approx(expected, rel=1e-8, abs=1e-12)


def polar_probability(covariance, mean):
    """Integrate the full bivariate density in the original axes."""
    inverse = np.linalg.inv(covariance)
    normalizer = 2 * np.pi * np.sqrt(np.linalg.det(covariance))
    radius = 2.

    def density(r, theta):
        offset = r * np.array([np.cos(theta), np.sin(theta)]) - mean
        return r * np.exp(-0.5 * offset @ inverse @ offset) / normalizer

    return dblquad(density, 0, 2 * np.pi, 0, radius, epsabs=1e-13, epsrel=1e-10)[0]


def modeled_probability(covariance, mean):
    covariance_3d = np.eye(3)
    covariance_3d[:2, :2] = covariance
    event = Encounter(100., np.r_[mean, 0.], np.array([0., 0., 200.]), covariance_3d, 2.)
    return event.probability()


def test_anisotropic_pc_classification_on_both_sides_of_threshold():
    covariance = [[9., 1.5], [1.5, 2.]]
    threshold = 1e-4
    boundary = brentq(lambda x: polar_probability(covariance, [x, .3]) - threshold, 2., 20.)
    for sign in (-1, 1):
        mean = [boundary + sign * .0001, .3]
        reference = polar_probability(covariance, mean)
        actual = modeled_probability(covariance, mean)
        assert (actual > threshold) == (reference > threshold) == (sign < 0)
        assert actual == pytest.approx(reference, rel=1e-8, abs=1e-12)


def test_export_has_all_locally_feasible_pairs_and_exact_reference():
    config = synthetic_fleet()
    config["node_budget"] = 1
    config["pair_preference"] = {"distance_m": 14_000_100., "scale_m": 100., "weight": .01}
    result = run_fleet_experiment(config, export_instance=True, precompute_pairs=True)
    instance = result["optimization_instance"]
    assert result["status"] == "budget_exhausted"
    assert result["search"]["precomputed_pairs"] == 9
    assert instance["classical_reference"]["method"] == "enumeration"
    assert len(instance["pair_table"]) == 9
    assert all(row["preference_cost"] > 0 for row in instance["pair_table"])
    best = instance["classical_reference"]["solutions"][0]
    first, second = best["candidate_ids"]
    pair = next(row for row in instance["pair_table"]
                if (row["first_candidate"], row["second_candidate"]) == (first, second))
    costs = [instance["spacecraft_candidates"][name][index]["score"]
             for name, index in zip(instance["spacecraft_order"], best["candidate_ids"])]
    assert not pair["incompatible"]
    assert best["cost"] == pytest.approx(sum(costs) + pair["preference_cost"])
    json.dumps(instance, allow_nan=False)
    independent = solve_instance(instance)
    assert independent["status"] == "optimal"
    assert independent["cost"] == pytest.approx(best["cost"], abs=1e-9)


def test_missing_required_formation_safety_is_a_scenario_error():
    config = synthetic_fleet(1, 1)
    config["base"]["synthetic_mission"]["formation_required"] = True
    with pytest.raises(ValueError, match="formation safety has no partner distance evidence"):
        run_fleet_experiment(config)


def test_actor_nominal_tca_sets_its_own_deadline_and_action_lead():
    config = synthetic_fleet()
    config["actors"]["SC-2"]["nominal_tca_s"] = 500.
    result = run_fleet_experiment(config)
    first = result["local_candidates"]["SC-1"][3]
    second = result["local_candidates"]["SC-2"][3]
    assert first["feasible"]
    assert not second["feasible"] and "g11" in second["rejections"]
    assert first["objective_terms"]["f4"]["raw"]["lead_s"] == 515.
    assert second["objective_terms"]["f4"]["raw"]["lead_s"] == 415.


def test_refined_repeat_encounters_converge_across_screening_cadences():
    origin = Track((Arc(0, 10, lambda _: np.zeros(6)),), (), None)

    def state(t):
        x = (t - 2.3) * (t - 7.4)
        return np.array([x, 77., 0., 2 * t - 9.7, 0., 0.])

    other = Track((Arc(0, 10, state),), (), None)
    windows = (ScreenWindow("early", 0, 5, 75, 2), ScreenWindow("late", 5, 10, 80, 2))
    for step in (2., 1., .5, .25):
        early, late = screen_pair(origin, other, windows, step_s=step)
        assert [early.tca_s, late.tca_s] == pytest.approx([2.3, 7.4], abs=1e-9)
        assert [early.distance_m, late.distance_m] == pytest.approx([77., 77.])
        assert early.feasible and not late.feasible


def test_farther_encounter_can_exceed_pc_limit_when_closer_encounter_passes():
    velocity = np.array([0., 0., 200.])
    near = Encounter(100., np.array([10., 0., 0.]), velocity, np.eye(3) * .25, 2.)
    far = Encounter(200., np.array([20., 0., 0.]), velocity, np.eye(3) * 100., 2.)
    assert near.distance_m < far.distance_m
    assert near.probability() < 1e-4 < far.probability()


def test_fine_cadence_detects_a_narrow_minimum_missed_by_coarse_samples():
    origin = Track((Arc(0, 10, lambda _: np.zeros(6)),), (), None)

    def state(t):
        offset = t - 4.2
        exponential = np.exp(-(offset / .12)**2)
        x = 100. + t - 90. * exponential
        velocity = 1. + 180. * offset / .12**2 * exponential
        return np.array([x, 0., 0., velocity, 0., 0.])

    other = Track((Arc(0, 10, state),), (), None)
    window = (ScreenWindow("narrow", 0, 10, 75, 2),)
    coarse, = screen_pair(origin, other, window, step_s=10.)
    fine, = screen_pair(origin, other, window, step_s=.1)
    finer, = screen_pair(origin, other, window, step_s=.025)
    assert coarse.feasible and not fine.feasible
    assert fine.distance_m == pytest.approx(finer.distance_m, abs=1e-8)
