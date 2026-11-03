import numpy as np
import pytest
from models import BurnPlan


def _ok(**kw):
    args = dict(dv_total_m_s=1.0, t_b_s=[100.0, 5000.0],
                u_rtn=[[0, 1, 0], [0, 1, 0]], alpha=[0.4, 0.6])
    args.update(kw)
    return BurnPlan(**args)


def test_valid_plan_and_split():
    p = _ok()
    assert p.n == 2
    assert np.isclose(p.dv_j_m_s.sum(), 1.0)


def test_alpha_must_sum_to_one():
    with pytest.raises(ValueError):
        _ok(alpha=[0.4, 0.5])


def test_direction_must_be_unit():
    with pytest.raises(ValueError):
        _ok(u_rtn=[[0, 2, 0], [0, 1, 0]])


def test_times_must_increase():
    with pytest.raises(ValueError):
        _ok(t_b_s=[5000.0, 100.0])
