"""Reference-sheet residuals and objectives on explicit mission and trajectory data."""

from dataclasses import dataclass
from typing import Callable, Iterable

import numpy as np
from evaluation.objectives import score_terms
from scipy.integrate import quad, trapezoid
from scipy.special import ndtr

from config import MU_EARTH_M3_S2, R_EARTH_EQ_M, PolicyConfig
from mathematics.derived import burn_durations, mass_chain, total_propellant
from models import BurnPlan, EvaluationResult, SpacecraftParams, StateVector


@dataclass(frozen=True)
class Encounter:
    time_s: float
    relative_position_m: np.ndarray
    relative_velocity_m_s: np.ndarray
    relative_covariance_m2: np.ndarray
    radius_m: float

    @property
    def distance_m(self) -> float:
        return float(np.linalg.norm(self.relative_position_m))

    def probability(self) -> float:
        """Integrate a short rectilinear Gaussian encounter over its hard-body disk."""
        velocity = np.asarray(self.relative_velocity_m_s, dtype=float)
        speed = np.linalg.norm(velocity)
        covariance = np.asarray(self.relative_covariance_m2, dtype=float)
        if speed <= 0 or not np.isfinite(speed) or not np.isfinite(self.radius_m) or self.radius_m <= 0:
            raise ValueError("Encounter probability requires nonzero relative speed and positive radius")
        if (covariance.shape != (3, 3) or not np.isfinite(covariance).all()
                or not np.allclose(covariance, covariance.T)
                or np.linalg.eigvalsh(covariance)[0] <= 0):
            raise ValueError("Encounter covariance must be symmetric positive definite")
        axis = velocity / speed
        first = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
        first /= np.linalg.norm(first)
        projection = np.stack((first, np.cross(axis, first)))
        eig, rotation = np.linalg.eigh(projection @ covariance @ projection.T)
        mean_x, mean_y = rotation.T @ projection @ self.relative_position_m
        sx, sy = np.sqrt(eig)
        radius = self.radius_m

        def density(x: float) -> float:
            edge = np.sqrt(max(0.0, radius**2 - x**2))
            lo, hi = (-edge - mean_y) / sy, (edge - mean_y) / sy
            span = ndtr(-lo) - ndtr(-hi) if lo > 0 else ndtr(hi) - ndtr(lo)
            return float(np.exp(-0.5 * ((x - mean_x) / sx)**2) * span / (sx * np.sqrt(2 * np.pi)))

        points = [value for value in (mean_x - 8*sx, mean_x, mean_x + 8*sx) if -radius < value < radius]
        return float(np.clip(quad(density, -radius, radius, points=points, epsabs=1e-13)[0], 0, 1))


@dataclass(frozen=True)
class ObjectiveConfig:
    weights: tuple[float, ...] = (0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0)
    scales: tuple[float, ...] = (1000, 1, 1, 3600, 1, 1000, 3600, 1, 1, 3600, 1)
    orbit_scales: tuple[float, ...] = (1000, .001, .001, .001, .001, .01)
    turn_scale_rad: float = np.pi
    lead_cap_s: float = 86400

    def __post_init__(self) -> None:
        if len(self.weights) != 11 or len(self.scales) != 11 or len(self.orbit_scales) != 6:
            raise ValueError("Expected eleven objective weights/scales and six orbit-element scales")
        if not np.isfinite(self.weights).all() or min(self.weights) < 0:
            raise ValueError("Objective weights must be finite and nonnegative")
        scales = (*self.scales, *self.orbit_scales, self.turn_scale_rad, self.lead_cap_s)
        if not np.isfinite(scales).all() or min(scales) <= 0:
            raise ValueError("Objective scales and lead cap must be finite and positive")


@dataclass(frozen=True)
class Mission:
    epoch_s: float
    nominal_tca_s: float
    spacecraft: SpacecraftParams
    policy: PolicyConfig
    max_burns: int
    allowed_windows: tuple[tuple[float, float], ...]
    preferred_windows: tuple[tuple[float, float], ...]
    upload_windows: tuple[tuple[float, float], ...]
    telemetry_windows: tuple[tuple[float, float], ...]
    existing_burns: tuple[tuple[float, float], ...]
    plan_submit_s: float
    authorized: bool
    initial_thrust_axis_eci: np.ndarray
    initial_temperature_k: float
    orbit_data_epoch_s: float
    orbit_position_covariances_m2: tuple[np.ndarray, ...]
    disposal_plan_exists: bool
    service_demand: Callable[[float], float]
    event_scheduling: bool = False


@dataclass(frozen=True)
class BurnObservations:
    thrust_axis_eci: np.ndarray
    direction_margin_rad: float
    battery_without_plan_j: float
    burn_and_slew_energy_j: float
    preparation_s: float
    recovery_s: float
    post_burn_state: StateVector
    pre_burn_period_s: float


@dataclass(frozen=True)
class Observations:
    """Candidate-dependent outputs from trajectory, spacecraft and environment models."""

    primary: Encounter
    secondary: tuple[Encounter, ...]
    burns: tuple[BurnObservations, ...]
    mean_equinoctial_delta: np.ndarray
    # Each row is the sum of squared, physically normalized partner deviations.
    formation_times_s: np.ndarray
    formation_squared_deviation: np.ndarray
    minimum_partner_distances_m: tuple[float, ...]
    debris_times_s: np.ndarray
    debris_impact_rate_s: np.ndarray
    disposal_propellant_kg: float


@dataclass(frozen=True)
class SoftLimit:
    residual: float
    scale: float
    weight: float

    def cost(self) -> float:
        if (not np.isfinite((self.residual, self.scale, self.weight)).all()
                or self.scale <= 0 or self.weight < 0):
            raise ValueError("Invalid soft limit")
        return self.weight * max(0, self.residual / self.scale)**2


def _interval_margin(start, end, windows):
    return min((max(lo - start, end - hi) for lo, hi in windows), default=np.inf)


def _overlap(interval, window):
    return max(0.0, min(interval[1], window[1]) - max(interval[0], window[0]))


def _union(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _angle(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if not np.isclose(np.linalg.norm(a), 1) or not np.isclose(np.linalg.norm(b), 1):
        raise ValueError("Thrust axes must be finite unit vectors in a common frame")
    return float(np.arccos(np.clip(a @ b, -1, 1)))


def _orbit_limits(state, policy):
    r, v = state.r_m, state.v_m_s
    radius = np.linalg.norm(r)
    if radius <= 0 or not np.isfinite(np.r_[r, v]).all():
        raise ValueError("Invalid post-burn state")
    energy = v @ v / 2 - MU_EARTH_M3_S2 / radius
    eccentricity = np.linalg.norm(np.cross(v, np.cross(r, v)) / MU_EARTH_M3_S2 - r / radius)
    if energy >= 0 or eccentricity >= 1:
        return [np.inf, np.inf, max(eccentricity - 1 + 1e-9, 1e-9)]
    a = -MU_EARTH_M3_S2 / (2 * energy)
    return [
        policy.h_min_m - (a * (1 - eccentricity) - R_EARTH_EQ_M),
        a * (1 + eccentricity) - R_EARTH_EQ_M - policy.h_max_m,
        eccentricity - 1 + 1e-9,
    ]


def _integral(times, values):
    times, values = np.asarray(times), np.asarray(values)
    if (times.ndim != 1 or times.size < 2 or values.shape != times.shape
            or not np.isfinite(times).all() or not np.isfinite(values).all()
            or np.any(np.diff(times) <= 0) or np.any(values < 0)):
        raise ValueError("Expected increasing sample times and nonnegative finite data")
    return float(trapezoid(values, times))


def evaluate(
    plan: BurnPlan | None,
    mission: Mission,
    observations: Observations,
    objectives: ObjectiveConfig = ObjectiveConfig(),
    soft_limits: Iterable[SoftLimit] = (),
) -> EvaluationResult:
    """Compute f1–f11 and g1–g23. Each residual must be nonpositive."""
    s, p = mission.spacecraft, mission.policy
    nominal = mission.nominal_tca_s
    n = 0 if plan is None else plan.n
    if len(observations.burns) != n:
        raise ValueError("Each active burn needs one set of burn observations")
    if not 0 < p.pc_floor <= p.pc_max <= 1 or not 0 < p.pc_max_secondary <= 1:
        raise ValueError("Invalid probability thresholds")
    if p.d_pref_secondary_m < p.d_safe_secondary_m or p.d_cap_m < p.d_safe_m:
        raise ValueError("Preferred distance and distance cap must cover the corresponding hard floors")
    primary = observations.primary
    pc = primary.probability()
    secondary_distances = np.array([event.distance_m for event in observations.secondary])
    secondary_pc = np.array([event.probability() for event in observations.secondary])
    dv = 0 if plan is None else plan.dv_total_m_s
    fuel = total_propellant(s.mass_kg, dv, s.isp_s)
    g = {f"g{i}": [] for i in range(1, 24)}
    g.update(
        g1=max(p.d_safe_m, primary.radius_m) - primary.distance_m,
        g2=pc - p.pc_max,
        g3=np.r_[
            np.maximum(p.d_safe_secondary_m, [event.radius_m for event in observations.secondary]) - secondary_distances,
            secondary_pc - p.pc_max_secondary,
        ],
        g4=fuel - s.m_fuel_avail_kg,
        g5=fuel + s.m_reserve_kg - s.m_fuel_avail_kg,
        g6=dv - s.dv_max_m_s,
        g20=p.d_min_partner_m - np.asarray(observations.minimum_partner_distances_m),
        g23=[1 - int(mission.disposal_plan_exists),
             fuel + observations.disposal_propellant_kg - s.m_fuel_avail_kg],
        burn_count=n - mission.max_burns,
    )
    if not mission.orbit_position_covariances_m2:
        raise ValueError("Orbit-data quality requires position covariance for the tracked objects")
    sigmas = []
    for covariance in mission.orbit_position_covariances_m2:
        covariance = np.asarray(covariance)
        if covariance.shape != (3, 3) or not np.isfinite(covariance).all() or not np.allclose(covariance, covariance.T):
            raise ValueError("Invalid orbit-data covariance")
        eigenvalues = np.linalg.eigvalsh(covariance)
        if eigenvalues[0] <= 0:
            raise ValueError("Orbit-data covariance must be positive definite")
        sigmas.append(np.sqrt(eigenvalues[-1]))
    age_at = plan.t_b_s[0] if plan is not None else mission.epoch_s
    age = age_at - mission.orbit_data_epoch_s
    g["g21"] = [max(sigmas) + p.k_age_m_s * age - p.sigma_max_m, -age]

    lead = rotation = downtime = timing = 0.0
    if plan is not None:
        starts = plan.t_b_s
        before, after = mass_chain(s.mass_kg, plan.dv_j_m_s, s.isp_s)
        durations = burn_durations(before, plan.dv_j_m_s, s.isp_s, s.thrust_max_n)
        ends = starts + durations
        lead = nominal - starts[0]
        intervals = list(zip(starts, ends))
        history = _union([*mission.existing_burns, *intervals])
        breakpoints = {boundary + shift for interval in history for boundary in interval for shift in (0, s.w_duty_s)}
        duty = max(
            sum(_overlap(interval, (time - s.w_duty_s, time)) for interval in history)
            for time in breakpoints
        )
        g.update(
            g7=durations - s.tau_max_s,
            g9=s.dv_min_fire_m_s - plan.dv_j_m_s,
            g10=np.r_[ends[:-1] + s.t_cool_s - starts[1:], duty - s.tau_duty_max_s],
            g11=[mission.epoch_s - starts[0]],
            g14=[1 - int(mission.authorized)],
            g17=(s.thrust_max_n / after[-1] - s.a_struct_max_m_s2) if after[-1] > 0 else np.inf,
        )
        if not mission.event_scheduling:
            g["g11"].insert(0, ends[-1] + p.t_min_lead_s - min(nominal, primary.time_s))
        for i, (start, end) in enumerate(intervals):
            for other_start, other_end in [*mission.existing_burns, *intervals[:i]]:
                g["g19"].append(min(end + s.t_cool_s - other_start, other_end + s.t_cool_s - start))
        gaps = []
        preceding_axis = mission.initial_thrust_axis_eci
        temperature = mission.initial_temperature_k
        spent_energy = 0.0
        latency = p.tau_up_s + p.tau_lat_s
        for j, (start, end, burn) in enumerate(zip(starts, ends, observations.burns)):
            if not np.isfinite(burn.pre_burn_period_s) or burn.pre_burn_period_s <= 0:
                raise ValueError("An impulse requires a positive pre-burn orbital period")
            g.setdefault("impulse_validity", []).append(durations[j] - p.eps_imp * burn.pre_burn_period_s)
            ready_at = max(mission.epoch_s, mission.plan_submit_s + p.tau_review_s)
            latest = [min(hi - p.tau_up_s, start - latency) for lo, hi in mission.upload_windows
                      if min(hi - p.tau_up_s, start - latency) >= max(lo, mission.epoch_s)]
            upload = max(latest, default=-np.inf)
            g["g13"].append(upload + latency - start if np.isfinite(upload) else np.inf)
            g["g14"].append(ready_at - upload)
            angle = _angle(preceding_axis, burn.thrust_axis_eci)
            first_upload_end = min((
                max(lo, ready_at) + latency for lo, hi in mission.upload_windows
                if max(lo, ready_at) + p.tau_up_s <= hi
                and max(lo, ready_at) + latency <= start
            ), default=start)
            prior_end = ends[j - 1] if j else first_upload_end
            if j:
                rotation += angle
                temperature = s.theta_env_k + (temperature - s.theta_env_k) * np.exp(
                    -max(0.0, start - prior_end) / s.tau_th_s
                )
            g["g8"].extend([burn.direction_margin_rad, angle / s.omega_slew_rad_s + s.t_settle_s - (start - prior_end)])
            preceding_axis = burn.thrust_axis_eci
            g["g12"].append(_interval_margin(start, end, mission.allowed_windows))
            spent_energy += burn.burn_and_slew_energy_j
            g["g15"].append(s.bc_min_j + spent_energy - burn.battery_without_plan_j)
            temperature += s.k_th_k_s * durations[j]
            g["g16"].append(temperature - s.theta_th_max_k)
            g["g18"].extend(_orbit_limits(burn.post_burn_state, p))
            gaps.append((start - burn.preparation_s, end + burn.recovery_s))
            preferred_distance = max(0.0, _interval_margin(start, start, mission.preferred_windows)) if mission.preferred_windows else 0.0
            timing += preferred_distance**2
        downtime = sum(quad(mission.service_demand, max(a, mission.epoch_s), b)[0]
                       for a, b in _union(gaps) if b > max(a, mission.epoch_s))
        if not mission.event_scheduling:
            telemetry = min((max(lo, ends[-1]) for lo, hi in mission.telemetry_windows
                             if max(lo, ends[-1]) + p.tau_verify_s <= hi), default=np.inf)
            g["g22"] = telemetry + p.tau_verify_s + p.t_corr_s - nominal

    scales = objectives.scales
    elements = orbit = formation = debris = None
    if observations.mean_equinoctial_delta is not None:
        elements = np.asarray(observations.mean_equinoctial_delta, dtype=float).copy()
        if elements.shape != (6,):
            raise ValueError("Expected six common-epoch mean-equinoctial differences")
        elements[-1] = (elements[-1] + np.pi) % (2 * np.pi) - np.pi
        orbit = np.sum((elements / objectives.orbit_scales)**2)
    if observations.formation_squared_deviation is not None:
        formation = _integral(observations.formation_times_s, observations.formation_squared_deviation)
        formation /= observations.formation_times_s[-1] - observations.formation_times_s[0]
    if observations.debris_impact_rate_s is not None:
        debris = _integral(observations.debris_times_s, observations.debris_impact_rate_s)
    capped = min(primary.distance_m, p.d_cap_m)
    log_excess = np.log10(max(pc, p.pc_floor)) - np.log10(p.pc_max)
    capped_lead = min(lead, objectives.lead_cap_s)
    secondary_deficit = np.sum(np.maximum(p.d_pref_secondary_m - secondary_distances, 0)**2)
    raw = (
        {"miss_distance_m": primary.distance_m, "capped_distance_m": capped},
        {"probability": pc, "log10_excess": log_excess},
        {"fuel_kg": fuel}, {"lead_s": lead, "capped_lead_s": capped_lead},
        None if elements is None else dict(zip(("a_m", "h", "k", "p", "q", "longitude_rad"), elements)),
        {"squared_distance_deficit_m2": secondary_deficit}, {"downtime_s": downtime},
        None if formation is None else {"mean_scaled_deviation_squared": formation},
        {"burn_count": n, "direction_change_rad": rotation}, {"squared_time_offset_s2": timing},
        None if debris is None else {"expected_impacts": debris},
    )
    values = (
        -capped / scales[0],
        log_excess / scales[1],
        fuel / scales[2],
        -capped_lead / scales[3],
        None if orbit is None else orbit / scales[4],
        secondary_deficit / scales[5]**2,
        downtime / scales[6],
        None if formation is None else formation / scales[7],
        n / scales[8] + rotation / objectives.turn_scale_rad,
        timing / scales[9]**2,
        None if debris is None else debris / scales[10],
    )
    terms, cost = score_terms(raw, values, objectives.weights, scales, {
        "f5": "Mean equinoctial differences were not supplied",
        "f8": "Formation deviation history was not supplied",
        "f11": "Debris impact-rate history was not supplied",
    } if any(value is None for value in values) else {})
    f = {name: term.normalized for name, term in terms.items() if term.normalized is not None}
    residuals = {key: np.atleast_1d(value).astype(float) for key, value in g.items()}
    if any(np.isnan(row).any() for row in residuals.values()):
        raise ValueError("Nonfinite objective or undefined constraint residual")
    classes = {}
    for label, rows in {
        "A": (17, 21), "B": (12, 13, 14, 22),
        "C": (4, 5, 6, 7, 8, 9, 10, 11, 15, 16, 19),
        "D": (1, 2, 3, 18, 20, 23),
    }.items():
        classes.update({f"g{i}": label for i in rows})
    classes["burn_count"] = "C"
    classes["impulse_validity"] = "C"
    soft_cost = sum(limit.cost() for limit in soft_limits)
    return EvaluationResult(cost + soft_cost, f, residuals, classes,
                            all(np.all(row <= 0) for row in residuals.values()), terms, soft_cost)
