"""Data structures: spacecraft, decision vector, scenario, evaluation result."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict

import numpy as np


@dataclass(frozen=True)
class StateVector:
    """Inertial (ECI) state at time t_s (seconds since scenario epoch)."""
    r_m: np.ndarray
    v_m_s: np.ndarray
    t_s: float = 0.0

    def __post_init__(self):
        object.__setattr__(self, "r_m", np.asarray(self.r_m, dtype=float).reshape(3))
        object.__setattr__(self, "v_m_s", np.asarray(self.v_m_s, dtype=float).reshape(3))


@dataclass(frozen=True)
class SpacecraftParams:
    """Fixed spacecraft parameters. Default values come from reference_smallsat()."""
    mass_kg: float
    isp_s: float
    thrust_max_n: float
    tau_max_s: float              # max single-burn duration
    t_cool_s: float
    tau_duty_max_s: float         # max cumulative burn time per rolling window
    w_duty_s: float               # rolling window length
    dv_max_m_s: float
    dv_min_fire_m_s: float
    a_struct_max_m_s2: float
    m_fuel_avail_kg: float
    m_reserve_kg: float
    cd: float
    area_m2: float
    theta_th_max_k: float
    k_th_k_s: float
    tau_th_s: float
    theta_env_k: float
    bc_min_j: float
    omega_slew_rad_s: float
    t_settle_s: float

    @property
    def ballistic_coeff_kg_m2(self) -> float:
        """B = m / (Cd * A)  [kg/m^2]."""
        return self.mass_kg / (self.cd * self.area_m2)


def reference_smallsat() -> SpacecraftParams:
    """PLACEHOLDER reference satellite (~500 kg monoprop). Replace with researched values."""
    return SpacecraftParams(
        mass_kg=500.0, isp_s=220.0, thrust_max_n=1.0,
        tau_max_s=1800.0, t_cool_s=600.0, tau_duty_max_s=3600.0, w_duty_s=86400.0,
        dv_max_m_s=10.0, dv_min_fire_m_s=0.01, a_struct_max_m_s2=5.0,
        m_fuel_avail_kg=20.0, m_reserve_kg=5.0, cd=2.2, area_m2=4.0,
        theta_th_max_k=350.0, k_th_k_s=0.05, tau_th_s=600.0, theta_env_k=280.0,
        bc_min_j=2.0e5, omega_slew_rad_s=0.01, t_settle_s=60.0,
    )


@dataclass(frozen=True, eq=False)
class BurnPlan:
    """Decision vector x = {n, dv, (t_b_j, u_j, alpha_j)}.

    t_b_s      (n,)   burn start times [s], strictly increasing
    u_rtn      (n,3)  unit burn directions in RTN
    alpha      (n,)   delta-v split ratios, >= 0, sum = 1
    dv_total_m_s      sum of burn magnitudes [m/s]; dv_j = alpha_j * dv_total
    """
    dv_total_m_s: float
    t_b_s: np.ndarray
    u_rtn: np.ndarray
    alpha: np.ndarray

    def __post_init__(self):
        t = np.atleast_1d(np.asarray(self.t_b_s, dtype=float)).copy()
        u = np.atleast_2d(np.asarray(self.u_rtn, dtype=float)).copy()
        a = np.atleast_1d(np.asarray(self.alpha, dtype=float)).copy()
        n = t.size
        if n < 1:
            raise ValueError("BurnPlan needs n >= 1 (no-burn plan is evaluated separately)")
        if u.shape != (n, 3) or a.shape != (n,):
            raise ValueError("shape mismatch between t_b_s, u_rtn, alpha")
        if self.dv_total_m_s < 0:
            raise ValueError("dv_total_m_s must be >= 0")
        if np.any(a < 0) or not np.isclose(a.sum(), 1.0, atol=1e-9):
            raise ValueError("alpha must be >= 0 and sum to 1")
        if not np.allclose(np.linalg.norm(u, axis=1), 1.0, atol=1e-9):
            raise ValueError("u_rtn rows must be unit vectors")
        if np.any(np.diff(t) <= 0):
            raise ValueError("t_b_s must be strictly increasing")
        for arr in (t, u, a):
            arr.setflags(write=False)
        object.__setattr__(self, "t_b_s", t)
        object.__setattr__(self, "u_rtn", u)
        object.__setattr__(self, "alpha", a)

    @property
    def n(self) -> int:
        return int(self.t_b_s.size)

    @property
    def dv_j_m_s(self) -> np.ndarray:
        """Per-burn magnitudes [m/s]."""
        return self.alpha * self.dv_total_m_s


@dataclass(frozen=True, eq=False)
class Scenario:
    """One conjunction event. Fields grow as steps 3-5 need them."""
    name: str
    own_state: StateVector            # own satellite at epoch
    primary_state: StateVector        # threatening object at epoch
    t_tca_nom_s: float                # nominal TCA [s since epoch]
    hbr_m: float                      # combined hard-body radius [m]
    cov_own_m2: np.ndarray            # 3x3 position covariance of own sat at TCA [m^2]
    cov_primary_m2: np.ndarray        # 3x3 position covariance of primary at TCA [m^2]
    spacecraft: SpacecraftParams = field(default_factory=reference_smallsat)


@dataclass(frozen=True, eq=False)
class EvaluationResult:
    """Everything the evaluator returns for one plan."""
    j_total: float
    f: Dict[str, float]               # "f1".."f11"
    g: Dict[str, np.ndarray]          # constraint name -> values (<= 0 is feasible)
    g_class: Dict[str, str]           # constraint name -> "A" | "B" | "C" | "D"
    feasible: bool
    objective_terms: Dict[str, object] = field(default_factory=dict)
    soft_cost: float = 0.0
