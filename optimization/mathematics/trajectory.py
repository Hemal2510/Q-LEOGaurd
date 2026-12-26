"""Two-body trajectory adapter for short-impulse research cases."""

from dataclasses import dataclass
from math import ceil, pi, sqrt
from typing import Callable

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from config import MU_EARTH_M3_S2
from mathematics.derived import burn_durations, mass_chain
from models import BurnPlan, SpacecraftParams, StateVector
from evaluation.formulation import Encounter


@dataclass(frozen=True)
class EncounterMinimum:
    tca_s: float
    miss_distance_m: float


Trajectory = Callable[[float], np.ndarray]


def propagate(state: np.ndarray, start_s: float, end_s: float) -> Trajectory:
    if start_s == end_s:
        return lambda _: state

    def derivative(_time: float, y: np.ndarray) -> np.ndarray:
        r = y[:3]
        return np.r_[y[3:], -MU_EARTH_M3_S2 * r / np.linalg.norm(r)**3]

    solution = solve_ivp(
        derivative, (start_s, end_s), state, dense_output=True,
        method="DOP853", rtol=1e-11, atol=1e-8, max_step=60.0,
    )
    if not solution.success or solution.sol is None:
        raise RuntimeError(f"Two-body propagation failed: {solution.message}")
    return solution.sol


def state_array(state: StateVector, epoch_s: float) -> np.ndarray:
    y = np.r_[state.r_m, state.v_m_s]
    if state.t_s != epoch_s or not np.isfinite(y).all() or np.linalg.norm(y[:3]) == 0:
        raise ValueError("All states must be finite, geocentric, and share one epoch")
    return y


def closest_approach(
    own: Trajectory, other: Trajectory, start_s: float, end_s: float, step_s: float,
) -> EncounterMinimum:
    return min(approach_candidates(own, other, start_s, end_s, step_s),
               key=lambda candidate: (candidate.miss_distance_m, candidate.tca_s))


def approach_candidates(
    own: Trajectory, other: Trajectory, start_s: float, end_s: float, step_s: float,
) -> tuple[EncounterMinimum, ...]:
    """Return boundary and bracketed local minima on a smooth overlapping arc."""
    def distance_rate(t: float) -> float:
        relative = own(t) - other(t)
        return float(relative[:3] @ relative[3:])

    times = np.linspace(start_s, end_s, ceil((end_s - start_s) / step_s) + 1)
    rates = [distance_rate(float(t)) for t in times]
    candidates = [start_s, end_s]
    for index, (a, b, rate_a, rate_b) in enumerate(zip(times[:-1], times[1:], rates[:-1], rates[1:])):
        if index and rate_a == 0 and rates[index - 1] < 0 < rate_b:
            candidates.append(float(a))
        elif rate_a < 0 < rate_b:
            candidates.append(brentq(distance_rate, a, b))

    def distance(t: float) -> float:
        return float(np.linalg.norm((own(t) - other(t))[:3]))

    return tuple(EncounterMinimum(t, distance(t)) for t in sorted(set(candidates)))


@dataclass(frozen=True)
class AppliedBurn:
    state: StateVector
    axis_eci: np.ndarray
    period_s: float
    delta_v_m_s: float


@dataclass(frozen=True)
class Arc:
    start_s: float
    end_s: float
    trajectory: Trajectory


class BurnHorizonError(ValueError):
    """A candidate's impulse epochs cannot be propagated on the declared horizon."""


def build_arcs(
    initial: StateVector, end_s: float, spacecraft: SpacecraftParams, plan: BurnPlan | None = None,
) -> tuple[tuple[Arc, ...], tuple[AppliedBurn, ...]]:
    if not np.isfinite(end_s) or end_s <= initial.t_s:
        raise ValueError("Trajectory requires a finite end after its epoch")
    y = state_array(initial, initial.t_s)
    start = initial.t_s
    arcs, applied = [], []
    if plan is not None:
        before, _ = mass_chain(spacecraft.mass_kg, plan.dv_j_m_s, spacecraft.isp_s)
        midpoint = plan.t_b_s + burn_durations(
            before, plan.dv_j_m_s, spacecraft.isp_s, spacecraft.thrust_max_n,
        ) / 2
        if (not np.isfinite(midpoint).all() or np.any(np.diff(midpoint) <= 0)
                or midpoint[0] < start or midpoint[-1] > end_s):
            raise BurnHorizonError("Burn midpoints must be ordered inside the propagation horizon")
        for time, dv, direction in zip(midpoint, plan.dv_j_m_s, plan.u_rtn):
            coast = propagate(y, start, float(time))
            arcs.append(Arc(start, float(time), coast))
            y = coast(time).copy()
            r, v = y[:3], y[3:]
            radius = np.linalg.norm(r)
            energy = v @ v / 2 - MU_EARTH_M3_S2 / radius
            momentum = np.cross(r, v)
            if energy >= 0 or np.linalg.norm(momentum) == 0:
                raise ValueError("Pre-burn state must define a bound orbit and RTN frame")
            axis_r = r / radius
            axis_n = momentum / np.linalg.norm(momentum)
            axis = direction @ np.stack((axis_r, np.cross(axis_n, axis_r), axis_n))
            period = 2 * pi * sqrt((-MU_EARTH_M3_S2 / (2 * energy))**3 / MU_EARTH_M3_S2)
            y[3:] += dv * axis
            applied.append(AppliedBurn(
                StateVector(y[:3].copy(), y[3:].copy(), float(time)), axis, period, float(dv),
            ))
            start = float(time)
    arcs.append(Arc(start, end_s, propagate(y, start, end_s)))
    return tuple(arcs), tuple(applied)


def observe_encounter(
    own: tuple[Arc, ...],
    other: Arc,
    covariance_at_tca,
    hard_body_radius_m: float,
    screening_step_s: float = 10,
) -> Encounter:
    """The covariance provider receives TCA in seconds and returns relative position covariance."""
    if not np.isfinite(screening_step_s) or screening_step_s <= 0:
        raise ValueError("Screening step must be positive and finite")
    if other.start_s > own[0].start_s or other.end_s < own[-1].end_s:
        raise ValueError("Other trajectory must cover the full screening horizon")
    encounter, winning_arc = min((
        (closest_approach(arc.trajectory, other.trajectory, arc.start_s, arc.end_s, screening_step_s), arc)
        for arc in own
    ), key=lambda item: item[0].miss_distance_m)
    tca = encounter.tca_s
    relative = winning_arc.trajectory(tca) - other.trajectory(tca)
    return Encounter(tca, relative[:3], relative[3:], covariance_at_tca(tca), hard_body_radius_m)


def position_covariance_at(
    arcs: tuple[Arc, ...],
    burns: tuple[AppliedBurn, ...],
    initial_covariance: np.ndarray,
    time_s: float,
    sigma_magnitude: float = 0.0,
    sigma_pointing_rad: float = 0.0,
) -> np.ndarray:
    """Transport covariance through two-body arcs and inject each impulse's noise.

    Linearizes the coast dynamics. Commanded inertial thrust directions are
    held fixed in this covariance model. Per-burn magnitude and pointing
    errors are independent and pointing error is small and isotropic.
    """
    covariance = np.asarray(initial_covariance, dtype=float).copy()
    if (covariance.shape != (6, 6) or not np.isfinite(covariance).all()
            or not np.allclose(covariance, covariance.T)
            or np.linalg.eigvalsh(covariance)[0] <= 0):
        raise ValueError("Initial state covariance must be finite, symmetric and positive definite")
    if len(burns) != len(arcs) - 1 or not arcs[0].start_s <= time_s <= arcs[-1].end_s:
        raise ValueError("Burn transitions and covariance query must match the arc sequence")
    if not np.isfinite((sigma_magnitude, sigma_pointing_rad)).all() or min(sigma_magnitude, sigma_pointing_rad) < 0:
        raise ValueError("Execution-error standard deviations must be finite and nonnegative")
    identity = np.eye(3)
    for index, arc in enumerate(arcs):
        if index:
            burn = burns[index - 1]
            along = np.outer(burn.axis_eci, burn.axis_eci)
            covariance[3:, 3:] += burn.delta_v_m_s**2 * (
                sigma_magnitude**2 * along + sigma_pointing_rad**2 * (identity - along)
            )
        stop = min(time_s, arc.end_s)
        if stop > arc.start_s:
            def variational(t, transition):
                r = arc.trajectory(t)[:3]
                radius = np.linalg.norm(r)
                gradient = MU_EARTH_M3_S2 / radius**3 * (3 * np.outer(r, r) / radius**2 - identity)
                matrix = transition.reshape((6, 6))
                return np.vstack((matrix[3:], gradient @ matrix[:3])).ravel()

            integration = solve_ivp(
                variational, (arc.start_s, stop), np.eye(6).ravel(),
                method="DOP853", rtol=1e-10, atol=1e-10, max_step=60,
            )
            if not integration.success:
                raise RuntimeError(f"Covariance transport failed: {integration.message}")
            transition = integration.y[:, -1].reshape((6, 6))
            covariance = transition @ covariance @ transition.T
        if time_s <= arc.end_s:
            block = covariance[:3, :3]
            return (block + block.T) / 2
    raise RuntimeError("Covariance query did not match an arc")
