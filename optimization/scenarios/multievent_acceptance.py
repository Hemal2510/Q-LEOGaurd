"""Synthetic fixed and controlled crossings requiring a coordinated two-burn plan."""

from dataclasses import asdict

import numpy as np

from evaluation.objectives import BWM_PROFILE
from models import SpacecraftParams, StateVector
from scenarios.acceptance import END, burn, crossing, reference_arc
from scenarios.fleet_research import synthetic_fleet
from scenarios.research import json_data
from validation.replay import replay


def coordinated_multievent():
    config = synthetic_fleet(profile=BWM_PROFILE)
    actor_a, actor_b = config["actors"].values()
    scenario = crossing()
    actor_a["state"] = asdict(scenario.own_state)
    actor_b["state"] = asdict(scenario.primary_state)
    spacecraft = SpacecraftParams(**actor_a["spacecraft"])

    def target(plan, time, cross_track_speed):
        arcs = replay(scenario.own_state, spacecraft, plan, END, 1.)
        point = next(trajectory(time) for begin, end, trajectory in arcs if begin <= time <= end)
        point[5] += cross_track_speed
        initial = reference_arc(point, time, 0.)(0.)
        return asdict(StateVector(initial[:3], initial[3:]))

    early = burn(start=50.)
    late = burn(start=350.)

    def plan(command, events):
        return {**asdict(command), "event_burns": events}

    actor_a["plans"] = [
        plan(early, {"A-early": [0], "A-B": [0]}),
        plan(late, {"A-late": [0], "A-B": [0]}),
        {"dv_total_m_s": 1., "t_b_s": [50., 350.], "u_rtn": [[0, 1, 0]]*2, "alpha": [.5, .5],
         "event_burns": {"A-early": [0], "A-late": [1], "A-B": [0, 1]}},
    ]
    actor_b["plans"] = [plan(burn(start=100., direction=(0., -1., 0.)), {"A-B": [0]})]
    actor_b["primary"] = "T-1"
    config["fixed"]["T-1"]["state"] = target(None, 300., 200.)
    config["fixed"]["T-2"]["state"] = target(early, 600., -200.)
    config["base"]["screening_step_s"] = 2.

    def event(label, first, second, nominal, floor, deadline):
        return {"id": label, "first": first, "second": second, "nominal_tca_s": nominal,
                "start_s": nominal - 50., "end_s": nominal + 50.,
                "min_distance_m": floor, "hard_body_radius_m": 2., "max_probability": 1e-4,
                "deadlines_s": {name: deadline for name in (first, second) if name in config["actors"]}}

    config["events"] = [
        event("A-early", "SC-1", "T-1", 300., 100., 260.),
        event("A-late", "SC-1", "T-2", 600., 100., 560.),
        event("A-B", "SC-1", "SC-2", 600., 440., 550.),
    ]
    return json_data(config)
