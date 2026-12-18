"""Exact enumeration of a finite one-burn grid with deterministic distance gates."""

from dataclasses import dataclass
from math import isfinite, pi, sqrt
from typing import Iterable

import numpy as np

from config import MU_EARTH_M3_S2, POLICY, PolicyConfig
from mathematics.derived import burn_durations, total_propellant
from mathematics.trajectory import EncounterMinimum, closest_approach, propagate, state_array
from models import BurnPlan, EvaluationResult, Scenario, StateVector


@dataclass(frozen=True)
class ObjectiveWeights:
    """Weights for capped primary separation (f1) and fuel (f3)."""

    f1: float = 0.0
    f3: float = 1.0
    distance_scale_m: float = 1000.0
    fuel_scale_kg: float = 1.0

    def __post_init__(self) -> None:
        weights = (self.f1, self.f3)
        scales = (self.distance_scale_m, self.fuel_scale_kg)
        if any(not isfinite(w) or w < 0 for w in weights) or not any(weights):
            raise ValueError("Weights must be finite and nonnegative, with at least one positive")
        if any(not isfinite(s) or s <= 0 for s in scales):
            raise ValueError("Objective scales must be finite and positive")


@dataclass(frozen=True)
class CandidateEvaluation:
    plan: BurnPlan | None
    evaluation: EvaluationResult
    fuel_kg: float
    burn_duration_s: float
    primary: EncounterMinimum | None
    secondaries: tuple[EncounterMinimum, ...]


@dataclass(frozen=True)
class GridResult:
    """A missing best candidate means the supplied grid has no feasible plan."""

    best: CandidateEvaluation | None
    candidates: tuple[CandidateEvaluation, ...]


def optimize_single_burn(
    scenario: Scenario,
    plans: Iterable[BurnPlan],
    *,
    end_s: float,
    secondary_states: Iterable[StateVector] = (),
    policy: PolicyConfig = POLICY,
    weights: ObjectiveWeights = ObjectiveWeights(),
    screening_step_s: float = 15.0,
) -> GridResult:
    """Evaluate no burn and supplied one-burn plans over [epoch, end_s].

    Uses point-mass Earth gravity and midpoint RTN impulses. Closest approach
    uses boundary checks and roots bracketed at the chosen screening cadence.
    The cadence controls which minima can be resolved. This model uses
    deterministic separation and assumes all input states share a frame.
    """
    start_s = scenario.own_state.t_s
    if not all(map(isfinite, (start_s, end_s, screening_step_s, scenario.t_tca_nom_s))):
        raise ValueError("Epoch, horizon, nominal TCA and screening step must be finite")
    if not start_s <= scenario.t_tca_nom_s <= end_s or end_s <= start_s or screening_step_s <= 0:
        raise ValueError("Require a positive horizon and cadence, with nominal TCA inside the horizon")
    limits = (
        policy.d_safe_m, policy.d_safe_secondary_m, policy.t_min_lead_s,
        policy.d_cap_m, policy.eps_imp, scenario.hbr_m,
    )
    if any(not isfinite(limit) or limit < 0 for limit in limits):
        raise ValueError("Distance, lead, hard-body radius and impulse limits must be finite and nonnegative")
    if policy.d_cap_m < max(policy.d_safe_m, scenario.hbr_m):
        raise ValueError("Capped separation objective must cover the primary safety floor")

    own_state = state_array(scenario.own_state, start_s)
    initial_energy = np.dot(own_state[3:], own_state[3:]) / 2 - MU_EARTH_M3_S2 / np.linalg.norm(own_state[:3])
    if initial_energy >= 0 or np.linalg.norm(np.cross(own_state[:3], own_state[3:])) == 0:
        raise ValueError("The controlled spacecraft must start in a bound orbit with a defined RTN frame")
    nominal_own = propagate(own_state, start_s, end_s)
    others = tuple(
        propagate(state_array(state, start_s), start_s, end_s)
        for state in (scenario.primary_state, *secondary_states)
    )
    spacecraft = scenario.spacecraft
    spacecraft_limits = (
        spacecraft.mass_kg, spacecraft.isp_s, spacecraft.thrust_max_n,
        spacecraft.tau_max_s, spacecraft.tau_duty_max_s, spacecraft.w_duty_s, spacecraft.dv_max_m_s,
        spacecraft.dv_min_fire_m_s, spacecraft.m_fuel_avail_kg, spacecraft.m_reserve_kg,
    )
    if any(not isfinite(limit) or limit < 0 for limit in spacecraft_limits) or min(spacecraft_limits[:3]) <= 0:
        raise ValueError("Spacecraft limits must be finite and nonnegative, with positive mass, Isp and thrust")
    if spacecraft.m_fuel_avail_kg >= spacecraft.mass_kg:
        raise ValueError("Available fuel must be less than spacecraft mass")

    def evaluate(plan: BurnPlan | None) -> CandidateEvaluation:
        residuals: dict[str, float | list[float]] = {}
        burn_duration_s = fuel_kg = dv = 0.0
        segments = [(nominal_own, start_s, end_s)]
        if plan is not None:
            if plan.n != 1:
                raise ValueError("The grid must contain only one-burn plans")
            burn_start = float(plan.t_b_s[0])
            dv = plan.dv_total_m_s
            if not isfinite(burn_start) or not isfinite(dv) or dv <= 0:
                raise ValueError("A candidate needs a finite start and positive, finite delta-v")
            fuel_kg = total_propellant(spacecraft.mass_kg, dv, spacecraft.isp_s)
            burn_duration_s = float(burn_durations(
                spacecraft.mass_kg, dv, spacecraft.isp_s, spacecraft.thrust_max_n,
            ))
            burn_end = burn_start + burn_duration_s
            burn_midpoint = burn_start + burn_duration_s / 2
            residuals.update(
                g5=fuel_kg + spacecraft.m_reserve_kg - spacecraft.m_fuel_avail_kg,
                g6=dv - spacecraft.dv_max_m_s,
                g7=burn_duration_s - spacecraft.tau_max_s,
                g9=spacecraft.dv_min_fire_m_s - dv,
                g10=min(burn_duration_s, spacecraft.w_duty_s) - spacecraft.tau_duty_max_s,
                g11=burn_end + policy.t_min_lead_s - scenario.t_tca_nom_s,
                horizon_start=start_s - burn_start,
                horizon_end=burn_end - end_s,
            )
            if start_s <= burn_midpoint <= end_s:
                y = nominal_own(burn_midpoint).copy()
                r, v = y[:3], y[3:]
                a = 1 / (2 / np.linalg.norm(r) - np.dot(v, v) / MU_EARTH_M3_S2)
                period = 2 * pi * sqrt(a**3 / MU_EARTH_M3_S2)
                residuals["impulse_validity"] = burn_duration_s - policy.eps_imp * period
                if max(residuals.values()) <= 0:
                    radial = r / np.linalg.norm(r)
                    normal = np.cross(r, v)
                    normal /= np.linalg.norm(normal)
                    transverse = np.cross(normal, radial)
                    y[3:] += dv * (plan.u_rtn[0] @ np.stack((radial, transverse, normal)))
                    segments = [
                        (nominal_own, start_s, burn_midpoint),
                        (propagate(y, burn_midpoint, end_s), burn_midpoint, end_s),
                    ]

        f = {"f3": fuel_kg / weights.fuel_scale_kg}
        encounters = ()
        if all(value <= 0 for value in residuals.values()):
            encounters = tuple(
                min(
                    (closest_approach(own, other, lo, hi, screening_step_s) for own, lo, hi in segments),
                    key=lambda encounter: (encounter.miss_distance_m, encounter.tca_s),
                )
                for other in others
            )
            primary = encounters[0]
            residuals["g1"] = max(policy.d_safe_m, scenario.hbr_m) - primary.miss_distance_m
            residuals["g3"] = [policy.d_safe_secondary_m - e.miss_distance_m for e in encounters[1:]]
            if plan is not None:
                residuals["g11"] = (
                    burn_end + policy.t_min_lead_s - min(scenario.t_tca_nom_s, primary.tca_s)
                )
            f["f1"] = -min(primary.miss_distance_m, policy.d_cap_m) / weights.distance_scale_m

        g = {name: np.atleast_1d(value) for name, value in residuals.items()}
        classes = {"g1": "D", "g3": "D"}
        feasible = all(np.all(values <= 0) for values in g.values())
        cost = weights.f1 * f.get("f1", 0.0) + weights.f3 * f["f3"]
        evaluation = EvaluationResult(
            cost if encounters else float("inf"), f, g,
            {name: classes.get(name, "C") for name in g}, feasible,
        )
        return CandidateEvaluation(
            plan, evaluation, fuel_kg, burn_duration_s,
            encounters[0] if encounters else None, encounters[1:],
        )

    candidates = (evaluate(None), *(evaluate(plan) for plan in plans))
    best = min(
        (candidate for candidate in candidates if candidate.evaluation.feasible),
        key=lambda candidate: (candidate.evaluation.j_total, candidate.fuel_kg),
        default=None,
    )
    return GridResult(best, candidates)
