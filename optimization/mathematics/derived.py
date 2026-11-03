"""Derived quantities (math sheet, Section 2). Pure functions, SI units.

ve = g0 * Isp is the effective exhaust velocity [m/s].
Mass chain:  m_{j+1} = m_j * exp(-dv_j / ve)
Propellant:  dm_j    = m_j * (1 - exp(-dv_j / ve))
Duration:    tau_j   = dm_j * ve / T_max        (constant full thrust)
"""
from __future__ import annotations

import numpy as np

from config import G0_M_S2


def _ve(isp_s: float) -> float:
    if isp_s <= 0:
        raise ValueError("isp_s must be > 0")
    return G0_M_S2 * isp_s


def propellant_mass(m_before_kg, dv_m_s, isp_s: float) -> np.ndarray:
    """dm = m * (1 - exp(-dv/ve))  [kg]. Uses expm1 for small-dv accuracy."""
    m = np.asarray(m_before_kg, dtype=float)
    dv = np.asarray(dv_m_s, dtype=float)
    if np.any(dv < 0):
        raise ValueError("dv must be >= 0")
    return -m * np.expm1(-dv / _ve(isp_s))


def mass_chain(m0_kg: float, dv_j_m_s, isp_s: float):
    """Return (m_before, m_after), each shape (n,), for sequential burns [kg]."""
    if m0_kg <= 0:
        raise ValueError("m0_kg must be > 0")
    dv = np.atleast_1d(np.asarray(dv_j_m_s, dtype=float))
    if np.any(dv < 0):
        raise ValueError("dv must be >= 0")
    m_after = m0_kg * np.cumprod(np.exp(-dv / _ve(isp_s)))
    m_before = np.concatenate(([m0_kg], m_after[:-1]))
    return m_before, m_after


def total_propellant(m0_kg: float, dv_total_m_s: float, isp_s: float) -> float:
    """Closed form dm = m0 * (1 - exp(-dv_total/ve)) [kg].

    Valid for any split of dv_total over sequential burns, because
    exp(-sum(dv_j)/ve) = prod(exp(-dv_j/ve)).
    """
    if m0_kg <= 0:
        raise ValueError("m0_kg must be > 0")
    if dv_total_m_s < 0:
        raise ValueError("dv_total_m_s must be >= 0")
    return float(-m0_kg * np.expm1(-dv_total_m_s / _ve(isp_s)))


def burn_durations(m_before_kg, dv_j_m_s, isp_s: float, thrust_max_n: float) -> np.ndarray:
    """tau_j = dm_j * ve / T_max  [s], full-throttle burns."""
    if thrust_max_n <= 0:
        raise ValueError("thrust_max_n must be > 0")
    dm = propellant_mass(m_before_kg, dv_j_m_s, isp_s)
    return dm * _ve(isp_s) / thrust_max_n


def burn_end_times(t_b_s, tau_s) -> np.ndarray:
    """t_end_j = t_b_j + tau_j  [s]."""
    return np.asarray(t_b_s, dtype=float) + np.asarray(tau_s, dtype=float)


def dv_cap_from_burn_duration(m_before_kg, tau_max_s: float,
                              thrust_max_n: float, isp_s: float) -> np.ndarray:
    """Largest dv_j a single burn can deliver within tau_max [m/s].

    dv_cap = -ve * ln(1 - T*tau_max / (m*ve)).
    Returns +inf where T*tau_max >= m*ve (duration never binds before the
    tank would be empty).
    """
    if thrust_max_n <= 0 or tau_max_s < 0:
        raise ValueError("thrust_max_n must be > 0 and tau_max_s >= 0")
    ve = _ve(isp_s)
    m = np.atleast_1d(np.asarray(m_before_kg, dtype=float))
    arg = thrust_max_n * tau_max_s / (m * ve)
    out = np.full(m.shape, np.inf)
    ok = arg < 1.0
    out[ok] = -ve * np.log1p(-arg[ok])
    return out


def dv_from_propellant(m0_kg: float, propellant_kg: float, isp_s: float) -> float:
    """Inverse rocket equation: dv = ve * ln(m0 / (m0 - dm))  [m/s]."""
    if not (0 <= propellant_kg < m0_kg):
        raise ValueError("need 0 <= propellant_kg < m0_kg")
    return float(_ve(isp_s) * np.log(m0_kg / (m0_kg - propellant_kg)))


def delta_v_vectors_rtn(dv_j_m_s, u_rtn) -> np.ndarray:
    """Burn velocity-change vectors dv_j * u_j in RTN, shape (n,3) [m/s]."""
    dv = np.atleast_1d(np.asarray(dv_j_m_s, dtype=float))
    u = np.atleast_2d(np.asarray(u_rtn, dtype=float))
    return dv[:, None] * u
