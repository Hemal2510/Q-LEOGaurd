import numpy as np
import pytest

from config import G0_M_S2
from mathematics import derived as d
from models import BurnPlan

ISP = 220.0
VE = G0_M_S2 * ISP
M0 = 500.0
T = 1.0


def _plan(dv=3.0, alpha=(0.5, 0.3, 0.2)):
    n = len(alpha)
    return BurnPlan(dv_total_m_s=dv, t_b_s=np.arange(n) * 5000.0 + 100.0,
                    u_rtn=np.tile([0.0, 1.0, 0.0], (n, 1)), alpha=np.array(alpha))


def test_chain_total_equals_closed_form():
    p = _plan()
    mb, ma = d.mass_chain(M0, p.dv_j_m_s, ISP)
    assert np.isclose(M0 - ma[-1], d.total_propellant(M0, p.dv_total_m_s, ISP), rtol=1e-12)


def test_chain_is_consistent():
    p = _plan()
    mb, ma = d.mass_chain(M0, p.dv_j_m_s, ISP)
    assert mb[0] == M0
    assert np.allclose(mb[1:], ma[:-1])
    assert np.all(np.diff(ma) < 0)


def test_per_burn_propellant_sums_to_total():
    p = _plan()
    mb, ma = d.mass_chain(M0, p.dv_j_m_s, ISP)
    dm_j = d.propellant_mass(mb, p.dv_j_m_s, ISP)
    assert np.isclose(dm_j.sum(), d.total_propellant(M0, p.dv_total_m_s, ISP), rtol=1e-12)


def test_split_conserves_total_dv():
    p = _plan(dv=7.5, alpha=(0.1, 0.2, 0.7))
    assert np.isclose(p.dv_j_m_s.sum(), 7.5)


def test_small_dv_limit():
    dv = 1e-3
    approx = M0 * dv / VE
    assert np.isclose(d.total_propellant(M0, dv, ISP), approx, rtol=1e-3)


def test_inverse_rocket_equation_roundtrip():
    dm = d.total_propellant(M0, 5.0, ISP)
    assert np.isclose(d.dv_from_propellant(M0, dm, ISP), 5.0, rtol=1e-12)


def test_tau_matches_definition():
    p = _plan()
    mb, _ = d.mass_chain(M0, p.dv_j_m_s, ISP)
    tau = d.burn_durations(mb, p.dv_j_m_s, ISP, T)
    dm = d.propellant_mass(mb, p.dv_j_m_s, ISP)
    assert np.allclose(tau, dm * G0_M_S2 * ISP / T)


def test_tau_zero_for_zero_dv():
    assert np.allclose(d.burn_durations([M0], [0.0], ISP, T), 0.0)


def test_dv_cap_roundtrip():
    tau_max = 1800.0
    cap = d.dv_cap_from_burn_duration([M0], tau_max, T, ISP)[0]
    tau = d.burn_durations([M0], [cap], ISP, T)[0]
    assert np.isclose(tau, tau_max, rtol=1e-9)


def test_dv_cap_infinite_when_tank_binds_first():
    cap = d.dv_cap_from_burn_duration([1.0], 1e6, T, ISP)[0]
    assert np.isinf(cap)


def test_burn_end_times():
    assert np.allclose(d.burn_end_times([100.0, 200.0], [10.0, 20.0]), [110.0, 220.0])


def test_dv_vectors_rtn():
    v = d.delta_v_vectors_rtn([1.0, 2.0], [[0, 1, 0], [1, 0, 0]])
    assert np.allclose(v, [[0, 1, 0], [2, 0, 0]])


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        d.mass_chain(-1.0, [1.0], ISP)
    with pytest.raises(ValueError):
        d.total_propellant(M0, -1.0, ISP)
    with pytest.raises(ValueError):
        d.burn_durations([M0], [1.0], ISP, 0.0)
    with pytest.raises(ValueError):
        d.dv_from_propellant(M0, M0, ISP)
