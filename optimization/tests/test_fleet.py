"""Exact-oracle and independent physics checks for fleet candidate selection."""

import numpy as np
import pytest

from classical.candidates import burn_grid
from classical.fleet import Option, PairCheck, optimize_fleet
from evaluation.fleet_encounters import ScreenWindow, Track, screen_pair
from mathematics.trajectory import build_arcs
from mathematics.derived import burn_durations
from models import BurnPlan, EvaluationResult, StateVector
from scenarios.acceptance import CRAFT, END, crossing, reference_arc


def row(plan, score):
    return Option(plan, EvaluationResult(score, {"f3": score}, {}, {}, True))


def test_burn_grid_uses_distinct_times_and_correct_magnitude_shares():
    plans = list(burn_grid([90, 50, 90], [.2, .5], [(0, 1, 0)], max_burns=2))
    assert len(plans) == 8
    assert [plan.n for plan in plans] == [1]*4 + [2]*4
    np.testing.assert_allclose(plans[-2].dv_j_m_s, [.5, .2])
    np.testing.assert_allclose(plans[-2].t_b_s, [50, 90])


def test_bounded_search_matches_exact_order_in_seeded_fleets():
    rng = np.random.default_rng(9201)
    for _ in range(10):
        names = ("A", "B", "C", "D")
        plans = tuple(BurnPlan(dv, [100], [[0, 1, 0]], [1.]) for dv in (.2, .4, .6))
        ids = {id(plan): i for i, plan in enumerate((None, *plans))}
        choices = {name: tuple(row(plan, float(rng.integers(-3, 4))) for plan in (None, *plans)) for name in names}
        conflicts = rng.random((4, 4, 4, 4)) < .25

        def check(a, opt_a, b, opt_b):
            conflict = conflicts[names.index(a), ids[id(opt_a.plan)], names.index(b), ids[id(opt_b.plan)]]
            return [PairCheck("test", 0., 0. if conflict else 2., None, 1. if conflict else -1., None)]

        exact = optimize_fleet(choices, check, method="enumeration", top_k=3)
        bounded = optimize_fleet(choices, check, top_k=3)
        assert exact.certified == bounded.certified
        assert exact.status == bounded.status
        assert exact.alternatives == bounded.alternatives
        assert bounded.assignments_screened <= exact.assignments_screened


def test_no_burn_infeasible_and_budget_status_remain_distinct():
    choices = {name: (row(None, 0.),) for name in ("A", "B")}
    clear = lambda *_: [PairCheck("window", 0., 2., None, -1., None)]
    collision = lambda *_: [PairCheck("window", 0., 0., None, 1., None)]
    assert optimize_fleet(choices, clear).status == "feasible_no_burn"
    assert optimize_fleet(choices, collision).status == "infeasible_grid"
    limited = optimize_fleet(choices, clear, node_budget=1)
    assert limited.status == "budget_exhausted"
    assert not limited.certified
    assert limited.lower_bound == 0
    with pytest.raises(ValueError, match="Missing pair"):
        optimize_fleet(choices, lambda *_: ())


def test_two_maneuvering_objects_require_both_candidates_and_replay_independently():
    scenario = crossing()
    first = BurnPlan(.5, [100], [[0, 1, 0]], [1.])
    second = BurnPlan(.5, [100], [[0, -1, 0]], [1.])
    states = {"A": scenario.own_state, "B": scenario.primary_state}
    choices = {"A": (row(None, 0.), row(first, .5)), "B": (row(None, 0.), row(second, .5))}
    tracks = {}
    for name in choices:
        for option in choices[name]:
            arcs, applied = build_arcs(states[name], END, CRAFT, option.plan)
            tracks[name, option.plan] = Track(arcs, applied, np.diag([4, 4, 4, 1e-5, 1e-5, 1e-5]))
    coverage = (ScreenWindow("crossing", 500, 700, 350, 2, 1e-4),)

    def check(a, opt_a, b, opt_b):
        return screen_pair(tracks[a, opt_a.plan], tracks[b, opt_b.plan], coverage, step_s=10)

    result = optimize_fleet(choices, check, method="enumeration", top_k=4)
    assert result.status == "feasible_maneuver"
    assert [plan.indices for plan in result.alternatives] == [(1, 1)]
    event = result.alternatives[0].pairs[0][-1]
    # Replay with the independently defined RK45 fixture integrator and dense sampling.
    samples = np.linspace(500, 700, 4001)
    positions = []
    for name, plan in (("A", first), ("B", second)):
        state = states[name]
        applied = tracks[name, plan].burns[0]
        t = applied.state.t_s
        y = reference_arc(np.r_[state.r_m, state.v_m_s], 0, t)(t)
        radial = y[:3] / np.linalg.norm(y[:3])
        normal = np.cross(y[:3], y[3:])
        normal /= np.linalg.norm(normal)
        y[3:] += plan.dv_total_m_s * plan.u_rtn[0, 1] * np.cross(normal, radial)
        positions.append(reference_arc(y, t, END)(samples)[:3])
    minimum = np.min(np.linalg.norm(positions[0] - positions[1], axis=0))
    assert minimum > 350
    assert event.distance_m == pytest.approx(minimum, abs=.1)


def test_distinct_windows_report_separate_approaches():
    from mathematics.trajectory import Arc

    origin = Arc(0, 10, lambda _: np.zeros(6))
    repeat = Arc(0, 10, lambda t: np.array([(t-2)*(t-8), 2, 0, 2*t-10, 0, 0]))
    evidence = screen_pair(Track((origin,), (), None), Track((repeat,), (), None),
                           (ScreenWindow("early", 0, 5, 1, .5),
                            ScreenWindow("late", 5, 10, 3, .5)), step_s=.5)
    assert [e.tca_s for e in evidence] == [2, 8]
    assert [e.feasible for e in evidence] == [True, False]


def test_two_burns_required_on_grid_for_two_distinct_threats():
    own = crossing().own_state
    first = BurnPlan(.5, [50], [[0, 1, 0]], [1.])
    late = BurnPlan(.5, [350], [[0, 1, 0]], [1.])
    both = BurnPlan(1., [50, 350], [[0, 1, 0], [0, 1, 0]], [.5, .5])
    initial = np.r_[own.r_m, own.v_m_s]

    def replay(plan):
        segments = []
        state, epoch, mass = initial.copy(), 0., CRAFT.mass_kg
        for start, dv in zip(plan.t_b_s, plan.dv_j_m_s) if plan is not None else ():
            duration = float(burn_durations(mass, dv, CRAFT.isp_s, CRAFT.thrust_max_n))
            middle = start + duration / 2
            coast = reference_arc(state, epoch, middle)
            segments.append((middle, coast))
            state = coast(middle)
            axis = np.array([-state[1], state[0], 0])
            state[3:] += dv * axis / np.linalg.norm(axis)
            mass *= np.exp(-dv / (CRAFT.isp_s * 9.80665))
            epoch = middle
        segments.append((END, reference_arc(state, epoch, END)))
        return lambda t: next(trajectory(t) for end, trajectory in segments if t <= end)

    def incoming(target, time):
        state = target(time)
        state[5] += 200
        arc = reference_arc(state, time, 0)
        y = arc(0)
        return StateVector(y[:3], y[3:])

    threats = (
        (incoming(replay(None), 300), ScreenWindow("early", 250, 350, 75, 2)),
        (incoming(replay(first), 600), ScreenWindow("late", 550, 650, 75, 2)),
    )
    expected = ((False, True), (True, False), (False, True), (True, True))
    for candidate, anticipated in zip((None, first, late, both), expected):
        arcs, burns = build_arcs(own, END, CRAFT, candidate)
        for (threat, window), should_pass in zip(threats, anticipated):
            other_arcs, _ = build_arcs(threat, END, CRAFT)
            evidence, = screen_pair(Track(arcs, burns, None), Track(other_arcs, (), None), (window,), step_s=10)
            assert evidence.feasible == should_pass
            samples = np.linspace(window.start_s, window.end_s, 2001)
            independent = reference_arc(np.r_[threat.r_m, threat.v_m_s], 0, END)
            own_replay = replay(candidate)
            minimum = min(np.linalg.norm((own_replay(time) - independent(time))[:3]) for time in samples)
            assert evidence.distance_m == pytest.approx(minimum, abs=.25)
