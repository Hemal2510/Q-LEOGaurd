"""Frozen acceptance inputs shared by the baseline tests and dashboard."""

from dataclasses import replace

import numpy as np
from scipy.integrate import solve_ivp

from config import MU_EARTH_M3_S2, PolicyConfig
from mathematics.derived import burn_durations
from models import BurnPlan, Scenario, StateVector, reference_smallsat

RADIUS = 7_000_000.0
TCA = 600.0
END = 750.0
INITIAL = np.array([RADIUS, 0, 0, 0, np.sqrt(MU_EARTH_M3_S2 / RADIUS), 0])
POLICY = PolicyConfig(d_safe_m=100, d_safe_secondary_m=100, t_min_lead_s=60)
CRAFT = replace(reference_smallsat(), thrust_max_n=20.0)


def reference_arc(y, start, end):
    def derivative(_t, state):
        x, y, z, vx, vy, vz = state
        factor = -MU_EARTH_M3_S2 / (x*x + y*y + z*z)**1.5
        return [vx, vy, vz, factor*x, factor*y, factor*z]

    return solve_ivp(
        derivative, (start, end), y, dense_output=True, rtol=2e-12, atol=1e-9,
        max_step=5,
    ).sol


def intruder(position, velocity):
    initial = reference_arc(
        np.r_[position, velocity + [0, 0, 200]], TCA, 0,
    )(0)
    return StateVector(initial[:3], initial[3:])


def crossing():
    target = reference_arc(INITIAL, 0, TCA)(TCA)
    return Scenario(
        "synthetic crossing", StateVector(INITIAL[:3], INITIAL[3:]),
        intruder(target[:3], target[3:]), TCA, 2.0, np.eye(3), np.eye(3), CRAFT,
    )


def burn(dv=0.5, start=100, direction=(0, 1, 0)):
    return BurnPlan(dv, [start], [direction], [1.0])


EXPECTED = {
    "Already safe": "Feasible no burn and zero fuel",
    "One feasible avoidance burn": "Select the only feasible burn",
    "Several feasible burns": "Fuel-only scoring selects the 0.5 m/s burn",
    "Too late": "No feasible candidate and a positive g11 residual",
    "Hardware limit": "No feasible candidate and a positive g7 residual",
    "Secondary conjunction": "Reject the burn on g3 even though g1 passes",
}

def acceptance_case(name):
    scenario = crossing()
    command = burn()
    secondary = ()
    plans = (command,)
    if name == "Already safe":
        target = reference_arc(INITIAL, 0, TCA)(TCA)
        threat = intruder(target[:3] + [0, 1000, 0], target[3:])
        scenario = replace(scenario, primary_state=threat)
    elif name == "Several feasible burns":
        plans = (burn(1.0), command)
    elif name == "Too late":
        plans = (burn(start=550),)
    elif name == "Hardware limit":
        scenario = replace(scenario, spacecraft=replace(CRAFT, tau_max_s=10.0))
    elif name == "Secondary conjunction":
        midpoint = command.t_b_s[0] + float(burn_durations(CRAFT.mass_kg, .5, CRAFT.isp_s, CRAFT.thrust_max_n)) / 2
        state = reference_arc(INITIAL, 0, midpoint)(midpoint)
        axis = np.array([-state[1], state[0], 0])
        state[3:] += .5 * axis / np.linalg.norm(axis)
        at_tca = reference_arc(state, midpoint, TCA)(TCA)
        secondary = (intruder(at_tca[:3], at_tca[3:]),)
    return scenario, plans, secondary
