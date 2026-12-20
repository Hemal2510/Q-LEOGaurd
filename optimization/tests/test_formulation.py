from dataclasses import replace

import numpy as np
import pytest
from scipy.stats import ncx2

from config import MU_EARTH_M3_S2, PolicyConfig
from classical.grid import optimize_grid, rank_grid
from evaluation.formulation import (
    BurnObservations, Encounter, Mission, ObjectiveConfig, Observations, SoftLimit,
    evaluate,
)
from models import BurnPlan, StateVector, reference_smallsat
from mathematics.trajectory import build_arcs, observe_encounter, position_covariance_at


AXIS = np.array([0., 1., 0.])
RADIUS = 6_920_000.
OWN = StateVector([RADIUS, 0, 0], [0, np.sqrt(MU_EARTH_M3_S2 / RADIUS), 0])


def event(distance=350., covariance=25.):
    return Encounter(600., np.array([distance, 0, 0]), np.array([0, 0, 200.]),
                     np.eye(3) * covariance, 2.)


@pytest.fixture
def mission():
    spacecraft = replace(reference_smallsat(), thrust_max_n=25., t_settle_s=1.)
    policy = PolicyConfig(d_safe_m=100., d_safe_secondary_m=100., t_min_lead_s=30.,
                          tau_up_s=2., tau_lat_s=2., tau_review_s=2.,
                          tau_verify_s=4., t_corr_s=10., k_age_m_s=0.)
    return Mission(
        epoch_s=0., nominal_tca_s=600., spacecraft=spacecraft, policy=policy, max_burns=3,
        allowed_windows=((40., 530.),), preferred_windows=((60., 300.),),
        upload_windows=((0., 300.),), telemetry_windows=((125., 585.),), existing_burns=(),
        plan_submit_s=0., authorized=True, initial_thrust_axis_eci=AXIS,
        initial_temperature_k=280., orbit_data_epoch_s=0.,
        orbit_position_covariances_m2=(np.eye(3), np.eye(3)),
        disposal_plan_exists=True, service_demand=lambda _: .75,
    )


def observations(primary=None, burns=()):
    return Observations(
        primary=primary if primary is not None else event(), secondary=(event(500),),
        burns=burns, mean_equinoctial_delta=np.array([10, .0001, 0, 0, 0, .001]),
        formation_times_s=np.array([0., 20.]), formation_squared_deviation=np.array([.1, .2]),
        minimum_partner_distances_m=(6000.,), debris_times_s=np.array([0., 20.]),
        debris_impact_rate_s=np.array([1e-8, 1e-8]), disposal_propellant_kg=2.,
    )


def plan(dv=.5, start=100.):
    return BurnPlan(dv, [start], [[0, 1, 0]], [1.])


def burn_observation():
    return BurnObservations(AXIS, -.1, 300000., 500., 10., 20., OWN, 5700.)


def test_exact_grid_returns_ranked_feasible_alternatives(mission):
    low, high = plan(.4), plan(.8)

    def observe(candidate):
        if candidate is None:
            return observations(event(10))
        return observations(burns=(burn_observation(),))

    result = rank_grid((high, low), mission, observe, top_k=2)
    assert result.status == "feasible_maneuver"
    assert len(result.rows) == 3
    assert tuple(candidate for candidate, _ in result.alternatives) == (low, high)


def test_every_equation_returns_a_result_and_soft_penalties_do_not_relax_constraints(mission):
    data = observations(burns=(burn_observation(),))
    weights = ObjectiveConfig(weights=(1,) * 11)
    baseline = evaluate(plan(), mission, data, weights)
    assert baseline.feasible
    assert set(baseline.f) == {f"f{i}" for i in range(1, 12)}
    assert {f"g{i}" for i in range(1, 24)} <= baseline.g.keys()
    assert baseline.f["f7"] == pytest.approx(
        .75 * (30 + baseline.g["g7"][0] + mission.spacecraft.tau_max_s) / 3600,
    )
    assert baseline.f["f8"] == pytest.approx(.15)
    assert baseline.f["f11"] == pytest.approx(2e-7)
    penalized = evaluate(plan(), mission, data, weights, [SoftLimit(4, 2, 3)])
    assert penalized.j_total - baseline.j_total == pytest.approx(12)
    assert penalized.feasible


@pytest.mark.parametrize("distance", [0., 1., 8., 20.])
def test_gaussian_disk_matches_independent_isotropic_solution(distance):
    encounter = event(distance, 25.)
    expected = ncx2.cdf(4 / 25, 2, distance**2 / 25)
    assert encounter.probability() == pytest.approx(expected, rel=1e-8, abs=1e-12)


@pytest.mark.parametrize("row, change", [
    ("g1", lambda m, o: (m, replace(o, primary=event(20.)))),
    ("g2", lambda m, o: (replace(m, policy=replace(m.policy, d_safe_m=1.)), replace(o, primary=event(3.)))),
    ("g3", lambda m, o: (m, replace(o, secondary=(event(0.),)))),
    ("g4", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, m_fuel_avail_kg=.001)), o)),
    ("g5", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, m_reserve_kg=20.)), o)),
    ("g6", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, dv_max_m_s=.2)), o)),
    ("g7", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, tau_max_s=2.)), o)),
    ("g8", lambda m, o: (m, replace(o, burns=(replace(o.burns[0], direction_margin_rad=.1),)))),
    ("g9", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, dv_min_fire_m_s=.6)), o)),
    ("g10", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, tau_duty_max_s=2.)), o)),
    ("g11", lambda m, o: (replace(m, policy=replace(m.policy, t_min_lead_s=500.)), o)),
    ("g12", lambda m, o: (replace(m, allowed_windows=((101., 110.),)), o)),
    ("g13", lambda m, o: (replace(m, upload_windows=()), o)),
    ("g14", lambda m, o: (replace(m, authorized=False), o)),
    ("g15", lambda m, o: (m, replace(o, burns=(replace(o.burns[0], battery_without_plan_j=1.),)))),
    ("g16", lambda m, o: (replace(m, initial_temperature_k=360.), o)),
    ("g17", lambda m, o: (replace(m, spacecraft=replace(m.spacecraft, a_struct_max_m_s2=.01)), o)),
    ("g18", lambda m, o: (replace(m, policy=replace(m.policy, h_max_m=500000.)), o)),
    ("g19", lambda m, o: (replace(m, existing_burns=((101., 102.),)), o)),
    ("g20", lambda m, o: (m, replace(o, minimum_partner_distances_m=(2000.,)))),
    ("g21", lambda m, o: (replace(m, policy=replace(m.policy, sigma_max_m=.5)), o)),
    ("g22", lambda m, o: (replace(m, telemetry_windows=()), o)),
    ("g23", lambda m, o: (replace(m, disposal_plan_exists=False), o)),
])
def test_each_hard_gate_can_reject_a_plan(mission, row, change):
    mission, data = change(mission, observations(burns=(burn_observation(),)))
    result = evaluate(plan(), mission, data)
    assert np.any(result.g[row] > 0)
    assert not result.feasible


def test_rolling_overlap_counts_activity_started_before_window(mission):
    # A 10 s rolling window can fit 9 s of prior activity and 1 s of the new burn.
    mission = replace(
        mission, existing_burns=((89., 101.),),
        spacecraft=replace(mission.spacecraft, w_duty_s=10., tau_duty_max_s=9.5),
    )
    result = evaluate(plan(), mission, observations(burns=(burn_observation(),)))
    assert result.g["g10"][-1] == pytest.approx(.5)


def test_seeded_multi_burn_grid_uses_propagated_encounters(mission):
    rng = np.random.default_rng(746)
    mission = replace(mission, spacecraft=replace(mission.spacecraft, t_cool_s=20.))
    target, _ = build_arcs(OWN, 720., mission.spacecraft)
    state_at_tca = target[0].trajectory(600.)
    from mathematics.trajectory import propagate
    intruder = state_at_tca.copy()
    intruder[5] += 200
    initial = propagate(intruder, 600., 0.)(0.)
    threat, _ = build_arcs(StateVector(initial[:3], initial[3:]), 720., mission.spacecraft)

    def observe(candidate):
        own, applied = build_arcs(OWN, 720., mission.spacecraft, candidate)
        covariance = np.diag([4., 4., 4., 1e-5, 1e-5, 1e-5])

        def relative_covariance(t):
            return (
                position_covariance_at(own, applied, covariance, t, .01, .0087)
                + position_covariance_at(threat, (), covariance, t)
            )

        primary = observe_encounter(own, threat[0], relative_covariance, 2.)
        burns = tuple(
            replace(burn_observation(), thrust_axis_eci=burn.axis_eci, post_burn_state=burn.state,
                    pre_burn_period_s=burn.period_s)
            for burn in applied
        )
        return observations(primary, burns)

    plans = [plan(.8)] + [
        BurnPlan(dv, [start, start + 125], [[0, 1, 0], [0, 1, 0]], fractions)
        for start, dv, fractions in zip(rng.uniform(65, 115, 12), rng.uniform(.25, 1.2, 12),
                                        rng.dirichlet([4, 4], 12))
    ]
    best, rows = optimize_grid(plans, mission, observe)
    assert not rows[0][1].feasible
    assert best[1].feasible
    assert any(candidate is not None and candidate.n == 2 and result.feasible for candidate, result in rows)
    assert best[0].dv_total_m_s == min(candidate.dv_total_m_s for candidate, result in rows if result.feasible)
    assert observe(best[0]).primary.distance_m >= mission.policy.d_safe_m


def test_seeded_scoring_preserves_hard_gates_and_objective_order(mission):
    rng = np.random.default_rng(934285)
    plans = [plan(float(value)) for value in rng.uniform(.05, 1, 150)]

    def observe(candidate):
        if candidate is None:
            return observations(event(10))
        dv = candidate.dv_total_m_s
        return observations(event(250 * dv), (burn_observation(),))

    fuel_best, fuel_rows = optimize_grid(plans, mission, observe)
    margin_best, margin_rows = optimize_grid(plans, mission, observe,
                                             ObjectiveConfig(weights=(1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)))
    assert [result.feasible for _, result in fuel_rows] == [result.feasible for _, result in margin_rows]
    admitted = [candidate.dv_total_m_s for candidate in plans if candidate.dv_total_m_s >= .4]
    assert fuel_best[0].dv_total_m_s == min(admitted)
    assert margin_best[0].dv_total_m_s == max(admitted)


def test_covariance_injection_matches_independent_burn_perturbation(mission):
    command = plan()
    arcs, applied = build_arcs(OWN, 720., mission.spacecraft, command)
    covariance = np.diag([4., 4., 4., .0001, .0001, .0001])
    before_burn = applied[0].state.t_s - 1
    query_s = 600.
    sigma = .02
    def transported(time, magnitude=0):
        return position_covariance_at(arcs, applied, covariance, time, magnitude)

    np.testing.assert_allclose(transported(before_burn, sigma), transported(before_burn))
    added = transported(query_s, sigma) - transported(query_s)
    from mathematics.trajectory import propagate
    state = applied[0].state
    y = np.r_[state.r_m, state.v_m_s]
    epsilon = 1e-4
    offset = np.r_[np.zeros(3), applied[0].axis_eci * epsilon]
    plus = propagate(y + offset, state.t_s, query_s)(query_s)[:3]
    minus = propagate(y - offset, state.t_s, query_s)(query_s)[:3]
    sensitivity = (plus - minus) / (2 * epsilon)
    expected = (sigma * command.dv_total_m_s)**2 * np.outer(sensitivity, sensitivity)
    np.testing.assert_allclose(added, expected, atol=1e-5, rtol=1e-5)
