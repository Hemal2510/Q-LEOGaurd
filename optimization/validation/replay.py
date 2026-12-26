"""Independent RK45 replay of the declared impulsive, two-body model."""

from math import ceil

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar

from config import G0_M_S2, MU_EARTH_M3_S2


def replay(state, spacecraft, plan, end_s, step_s):
    """Return independently integrated arcs with exact impulse boundaries."""
    def integrate(y, start, end):
        if start == end:
            return lambda _: y

        def rhs(_, x):
            r = x[:3]
            return np.r_[x[3:], (-MU_EARTH_M3_S2 / (r @ r)**1.5) * r]

        solver = solve_ivp(rhs, (start, end), y, method="RK45", rtol=2e-12,
                           atol=1e-9, max_step=step_s, dense_output=True)
        if not solver.success:
            raise RuntimeError(solver.message)
        return solver.sol

    arcs, epoch = [], state.t_s
    vector = np.r_[state.r_m, state.v_m_s]
    mass = spacecraft.mass_kg
    exhaust = G0_M_S2 * spacecraft.isp_s
    if plan is not None:
        for start, delta, direction in zip(plan.t_b_s, plan.dv_j_m_s, plan.u_rtn, strict=True):
            after = mass * np.exp(-delta / exhaust)
            middle = start + (mass - after) * exhaust / (2 * spacecraft.thrust_max_n)
            coast = integrate(vector, epoch, middle)
            arcs.append((epoch, middle, coast))
            vector = coast(middle).copy()
            radial = vector[:3] / np.linalg.norm(vector[:3])
            cross_track = np.cross(radial, vector[3:])
            cross_track /= np.linalg.norm(cross_track)
            in_track = np.cross(cross_track, radial)
            vector[3:] += delta * (direction[0]*radial + direction[1]*in_track + direction[2]*cross_track)
            mass, epoch = after, middle
    arcs.append((epoch, end_s, integrate(vector, epoch, end_s)))
    return arcs


def replay_minimum(first, second, step_s, *, window=None):
    """Minimize geometric separation on independently sampled overlapping arcs."""
    minima = []
    for a, b, x in first:
        for c, d, y in second:
            start, end = max(a, c), min(b, d)
            if window is not None:
                start, end = max(start, window[0]), min(end, window[1])
            if start > end:
                continue

            def squared(t):
                relative = (x(t) - y(t))[:3]
                return relative @ relative

            times = np.linspace(start, end, ceil((end - start)/step_s) + 1)
            values = [squared(t) for t in times]
            minima.extend(((values[0], start), (values[-1], end)))
            for i in range(1, len(times) - 1):
                if values[i] <= values[i - 1] and values[i] <= values[i + 1]:
                    match = minimize_scalar(squared, bounds=(times[i - 1], times[i + 1]),
                                            method="bounded", options={"xatol": 1e-8})
                    minima.append((match.fun, match.x))
    value, time = min(minima)
    return float(time), float(np.sqrt(value))
