"""Physical constants, policy limits, horizons and solver settings.

All values are SI: metres, seconds, kilograms, radians, joules, kelvin.
Anything marked [CONFIRM] is a PLACEHOLDER pending team research.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---- Physical constants (WGS-84 / standard) --------------------------------
MU_EARTH_M3_S2 = 3.986004418e14   # Earth gravitational parameter [m^3/s^2]
J2_EARTH = 1.08262668e-3          # Earth oblateness coefficient [-]
R_EARTH_EQ_M = 6378137.0          # Earth equatorial radius [m]
G0_M_S2 = 9.80665                 # standard gravity [m/s^2]


@dataclass(frozen=True)
class PolicyConfig:
    """Hard-constraint thresholds and policy parameters."""
    d_safe_m: float = 1000.0            # [CONFIRM] min safe miss distance [m]
    d_cap_m: float = 5000.0             # [CONFIRM] saturation of f1 [m]
    pc_max: float = 1.0e-4              # [CONFIRM] acceptable collision probability [-]
    pc_floor: float = 1.0e-12           # numerical floor inside log10 in f2 [-]
    d_safe_secondary_m: float = 1000.0  # [CONFIRM] [m]
    d_pref_secondary_m: float = 3000.0  # [CONFIRM] must exceed d_safe_secondary_m [m]
    pc_max_secondary: float = 1.0e-4    # [CONFIRM] [-]
    t_min_lead_s: float = 1800.0        # [CONFIRM] margin between burn end and TCA [s]
    t_sep_s: float = 3600.0             # [CONFIRM] min separation between conjunction burns [s]
    h_min_m: float = 450.0e3            # [CONFIRM] min allowed altitude [m]
    h_max_m: float = 650.0e3            # [CONFIRM] max allowed altitude [m]
    d_min_partner_m: float = 5000.0     # [CONFIRM] min partner separation [m]
    sigma_max_m: float = 1000.0         # [CONFIRM] max tolerable position sigma [m]
    k_age_m_s: float = 0.5              # [CONFIRM] sigma growth with data age [m/s]
    tau_verify_s: float = 600.0         # [CONFIRM] [s]
    t_corr_s: float = 1800.0            # [CONFIRM] time for a corrective burn [s]
    tau_lat_s: float = 600.0            # [CONFIRM] upload+validation latency [s]
    tau_up_s: float = 60.0              # [CONFIRM] pass time needed to upload [s]
    tau_review_s: float = 1800.0        # [CONFIRM] max review time [s]
    l_max_s: float = 5.0 * 365.25 * 86400.0  # [CONFIRM] regulator + value [s]
    sigma_mag: float = 0.01             # [CONFIRM] fractional burn magnitude error [-]
    sigma_ang_rad: float = 8.7e-3       # [CONFIRM] pointing error per axis [rad]
    eps_imp: float = 0.05               # [CONFIRM] impulsive-burn validity: tau <= eps*P_orb


@dataclass(frozen=True)
class HorizonConfig:
    """Evaluation horizons (see math sheet, Section 1)."""
    enc_half_width_s: float = 600.0        # [CONFIRM] H_enc = tca_nom +/- this [s]
    sec_length_s: float = 7 * 86400.0      # [CONFIRM] H_sec length [s]
    geom_length_s: float = 2 * 86400.0     # [CONFIRM] H_geom length (t_f - t_b1) [s]
    deb_length_s: float = 7 * 86400.0      # [CONFIRM] H_deb length [s]


@dataclass(frozen=True)
class SolverConfig:
    seed: int = 42
    de_popsize: int = 20
    de_maxiter: int = 200
    de_tol: float = 1.0e-6
    n_burns: int = 1                    # fixed per run (DE cannot vary n)


POLICY = PolicyConfig()
HORIZONS = HorizonConfig()
SOLVER = SolverConfig()
