import numpy as np
import pytest
from scipy.optimize import linprog

from config import MU_EARTH_M3_S2
from evaluation.fleet_encounters import ScreenWindow, Track, screen_pair
from evaluation.objectives import BWM_PROFILE, WEIGHT_PROFILES
from mathematics.equinoctial import mean_equinoctial
from mathematics.trajectory import Arc, propagate
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet
from scenarios.multievent_acceptance import coordinated_multievent
from validation.binary_reference import solve_instance


def test_bwm_profile_matches_the_published_comparisons_linear_program():
    indices = np.array([1, 5, 2, 4, 6, 9, 8])
    best_to_others = np.array([1, 2, 3, 6, 7, 8, 9])
    others_to_worst = np.array([9, 8, 6, 3, 2, 1, 1])
    basis = np.eye(7)
    deviations = np.vstack((basis[0] - best_to_others[:, None] * basis,
                            basis - others_to_worst[:, None] * basis[-1]))
    tolerances = np.column_stack((np.vstack((deviations, -deviations)), -np.ones(28)))
    result = linprog([0]*7 + [1], A_ub=tolerances, b_ub=np.zeros(28),
                     A_eq=[[1]*7 + [0]], b_eq=[1], bounds=(0, None))
    assert result.success
    weights = np.array(WEIGHT_PROFILES[BWM_PROFILE])
    assert set(np.flatnonzero(weights)) == set(indices)
    assert weights[indices] == pytest.approx(result.x[:7], abs=1e-13)
    assert result.fun == pytest.approx(72/1111, abs=1e-13)


def test_kepler_elements_match_independent_classical_elements_and_mean_motion():
    a, e, inclination, node, periapsis, eccentric = 7.2e6, .12, .63, .4, 1.2, .6

    def rotate_z(angle):
        c, s = np.cos(angle), np.sin(angle)
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

    c, s = np.cos(inclination), np.sin(inclination)
    rotation = rotate_z(node) @ np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) @ rotate_z(periapsis)
    beta = np.sqrt(1 - e*e)
    radius = a * np.array([np.cos(eccentric) - e, beta*np.sin(eccentric), 0])
    velocity = np.sqrt(MU_EARTH_M3_S2/a) / (1 - e*np.cos(eccentric)) * np.array(
        [-np.sin(eccentric), beta*np.cos(eccentric), 0],
    )
    state = np.r_[rotation @ radius, rotation @ velocity]
    mean = eccentric - e*np.sin(eccentric)
    expected = np.array([a, e*np.sin(node + periapsis), e*np.cos(node + periapsis),
                         np.tan(inclination/2)*np.sin(node), np.tan(inclination/2)*np.cos(node),
                         mean + node + periapsis])
    initial = mean_equinoctial(state)
    assert initial == pytest.approx(expected, rel=1e-12, abs=1e-12)
    final = mean_equinoctial(propagate(state, 0., 300.)(300.))
    assert final[:5] == pytest.approx(expected[:5], rel=1e-9, abs=1e-11)
    assert (final[-1] - initial[-1]) % (2*np.pi) == pytest.approx(
        300*np.sqrt(MU_EARTH_M3_S2/a**3), abs=1e-10,
    )
    circular = mean_equinoctial([a, 0, 0, 0, np.sqrt(MU_EARTH_M3_S2/a), 0])
    assert circular == pytest.approx([a, 0, 0, 0, 0, 0], abs=1e-8)


def test_all_seven_active_bwm_terms_vary_over_a_synthetic_candidate_grid():
    config = synthetic_fleet(1, 2, 2, profile=BWM_PROFILE)
    for entry in (config["actors"] | config["fixed"]).values():
        entry["covariance_diagonal"][:3] = [2000.]*3
    result = run_fleet_experiment(config)
    assert result["validation_status"] == "passed"
    candidates = result["local_candidates"]["SC-1"]
    active = {"f2", "f3", "f5", "f6", "f7", "f9", "f10"}
    for candidate in candidates:
        terms = candidate["objective_terms"]
        assert {key for key, term in terms.items() if term["weight"] > 0} == active
        assert candidate["score"] == pytest.approx(sum(term["contribution"] for term in terms.values()))
        for key, term in terms.items():
            if key in active:
                assert term["contribution"] == pytest.approx(term["weight"] * term["normalized"])
            else:
                assert term["contribution"] == 0.
    assert candidates[0]["objective_terms"]["f5"]["normalized"] == 0.
    feasible = [row for row in candidates if row["feasible"]]
    for key in active:
        assert len({row["objective_terms"][key]["normalized"] for row in feasible}) > 1, key


def test_multievent_coordination_matches_enumeration_and_independent_milp():
    config = coordinated_multievent()
    enumeration = run_fleet_experiment(dict(config, method="enumeration"))
    bounded = run_fleet_experiment(config, export_instance=True)
    assert bounded["validation_status"] == "passed"
    assert bounded["alternatives"] == enumeration["alternatives"]
    best, = bounded["alternatives"]
    assert best["indices"] == [3, 1]
    first = best["commands"]["SC-1"]
    assert first["event_burns"]["A-early"] == [0] and first["event_burns"]["A-late"] == [1]
    assert first["plan"]["t_b_s"][1] > config["events"][0]["deadlines_s"]["SC-1"]
    assert all(not row["feasible"] for row in bounded["local_candidates"]["SC-1"][:3])
    assert bounded["local_candidates"]["SC-2"][0]["feasible"]
    instance = bounded["optimization_instance"]
    assert next(row for row in instance["pair_table"] if row["second_candidate"] == 0)["incompatible"]
    oracle = solve_instance(instance)
    assert oracle["candidate_ids"] == best["indices"]
    assert oracle["cost"] == pytest.approx(best["score"], abs=1e-10)


def test_event_reassignment_and_telemetry_are_hard_gates():
    config = coordinated_multievent()
    last = config["actors"]["SC-1"]["plans"][-1]
    last["event_burns"]["A-early"] = [0, 1]
    result = run_fleet_experiment(config)
    assert result["status"] == "infeasible_grid"
    assert result["local_candidates"]["SC-1"][-1]["rejections"]["g11"][0] > 0
    last["event_burns"]["A-early"] = [0]
    config["base"]["synthetic_mission"]["telemetry_windows"] = [[0., 200.]]
    result = run_fleet_experiment(config)
    assert result["status"] == "infeasible_grid"
    assert result["local_candidates"]["SC-1"][-1]["rejections"]["g22"] == ["inf"]
    config["base"]["synthetic_mission"]["telemetry_windows"] = [[0., 750.]]
    config["actors"]["SC-2"]["telemetry_windows"] = [[0., 80.]]
    result = run_fleet_experiment(config, export_instance=True)
    assert result["status"] == "infeasible_grid"
    pair = next(row for row in result["optimization_instance"]["pair_table"] if row["second_candidate"] == 1)
    event = next(check for check in pair["checks"] if check["label"] == "A-B")
    assert event["timing_residuals"]["SC-2"]["g22"] == "inf"


def test_window_reports_maximum_modeled_pc_at_a_different_local_minimum(monkeypatch):
    def state(t):
        phase = np.clip((t - 2.) / 6., 0., 1.)
        y = 10. + 10. * phase**2 * (3. - 2. * phase)
        return np.array([10*(t - 2)*(t - 8), y, 0., 10*(2*t - 10), 10*phase*(1-phase), 0.])

    # Controlled covariance fixture that widens between the two encounters.
    monkeypatch.setattr("evaluation.fleet_encounters.position_covariance_at",
                        lambda arcs, burns, initial, time, *args: np.eye(3) * (.125 if time < 5 else 50.))
    origin = Track((Arc(0, 10, lambda _: np.zeros(6)),), (), np.eye(6))
    repeat = Track((Arc(0, 10, state),), (), np.eye(6))
    checks = screen_pair(origin, repeat, (ScreenWindow("repeat", 0, 10, 5, 2, 1e-4, True),), step_s=.25)
    check, = checks
    assert check.tca_s == pytest.approx(2.)
    assert check.probability_tca_s == pytest.approx(8.)
    assert check.distance_residual_m < 0 < check.probability_residual
