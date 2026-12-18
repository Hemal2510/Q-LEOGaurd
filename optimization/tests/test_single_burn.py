"""Deterministic acceptance cases with separately integrated encounter fixtures."""

from dataclasses import replace

import numpy as np
import pytest

from classical.single_burn import ObjectiveWeights, optimize_single_burn

from scenarios.acceptance import (
    CRAFT, END, INITIAL, POLICY, TCA, burn, crossing, intruder, reference_arc,
)


@pytest.fixture
def encounter():
    return crossing()


def solve(scenario, *plans, **options):
    return optimize_single_burn(scenario, plans, end_s=END, policy=POLICY, **options)


def replay(candidate, threat):
    start = candidate.plan.t_b_s[0]
    midpoint = start + candidate.burn_duration_s / 2
    pre = reference_arc(INITIAL, 0, midpoint)
    state = pre(midpoint)
    # Fixtures use prograde burns in the original circular orbital plane.
    tangential = np.array([-state[1], state[0], 0])
    state[3:] += candidate.plan.dv_total_m_s * tangential / np.linalg.norm(tangential)
    post = reference_arc(state, midpoint, END)
    other = reference_arc(np.r_[threat.r_m, threat.v_m_s], 0, END)
    times = np.linspace(0, END, 7501)
    own = np.column_stack((pre(times[times < midpoint]), post(times[times >= midpoint])))
    return post(TCA), float(np.min(np.linalg.norm((own - other(times))[:3], axis=0)))


def test_safe_encounter_chooses_no_burn(encounter):
    target = reference_arc(INITIAL, 0, TCA)(TCA)
    safe_threat = intruder(target[:3] + [0, 1000, 0], target[3:])
    result = solve(replace(encounter, primary_state=safe_threat), burn())
    assert result.best is result.candidates[0]
    assert result.best.plan is None
    assert result.best.fuel_kg == 0
    assert result.best.primary.miss_distance_m > POLICY.d_safe_m


def test_one_feasible_burn_matches_independent_replay(encounter):
    plan = burn()
    result = solve(encounter, plan, screening_step_s=20)
    assert not result.candidates[0].evaluation.feasible
    assert result.candidates[0].primary.miss_distance_m < 0.1
    assert result.best.plan is plan
    _, replay_distance = replay(result.best, encounter.primary_state)
    assert replay_distance > POLICY.d_safe_m
    assert result.best.primary.miss_distance_m == pytest.approx(replay_distance, abs=1.0)


def test_several_feasible_burns_respect_configurable_weights(encounter):
    low, high = burn(0.5), burn(1.0)
    fuel_only = solve(encounter, high, low)
    assert all(candidate.evaluation.feasible for candidate in fuel_only.candidates[1:])
    assert fuel_only.best.plan is low
    margin_only = solve(encounter, low, high, weights=ObjectiveWeights(f1=1, f3=0))
    assert margin_only.best.plan is high
    assert margin_only.best.primary.miss_distance_m > fuel_only.best.primary.miss_distance_m


def test_late_burn_returns_no_feasible_candidate(encounter):
    result = solve(encounter, burn(start=550))
    assert result.best is None
    assert result.candidates[1].evaluation.g["g11"][0] > 0


def test_burn_that_would_clear_encounter_is_blocked_by_hardware(encounter):
    plan = burn()
    assert solve(encounter, plan).best is not None
    limited = replace(encounter, spacecraft=replace(CRAFT, tau_max_s=10.0))
    result = solve(limited, plan)
    assert result.best is None
    assert result.candidates[1].evaluation.g["g7"][0] > 0


def test_primary_safe_burn_creates_secondary_conjunction(encounter):
    plan = burn()
    primary_only = solve(encounter, plan)
    state_at_tca, _ = replay(primary_only.best, encounter.primary_state)
    secondary = intruder(state_at_tca[:3], state_at_tca[3:])
    result = solve(encounter, plan, secondary_states=[secondary])
    candidate = result.candidates[1]
    assert result.candidates[0].evaluation.g["g3"][0] < 0
    assert candidate.evaluation.g["g1"][0] < 0
    assert candidate.evaluation.g["g3"][0] > 0
    assert result.best is None
