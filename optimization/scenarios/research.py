"""Serializable experiments shared by the dashboard and headless runner."""

from dataclasses import asdict
from importlib.metadata import version
from time import perf_counter

import numpy as np

from classical.grid import optimize_grid
from classical.single_burn import ObjectiveWeights, optimize_single_burn
from config import MU_EARTH_M3_S2, PolicyConfig
from evaluation.formulation import BurnObservations, Mission, ObjectiveConfig, Observations
from mathematics.derived import burn_durations, mass_chain
from mathematics.equinoctial import OrbitEvaluationError, mean_equinoctial
from mathematics.trajectory import build_arcs, observe_encounter, position_covariance_at
from models import BurnPlan, Scenario, SpacecraftParams, StateVector
from scenarios.acceptance import END, EXPECTED, POLICY, acceptance_case


CONSTRAINTS = (
    "Primary separation", "Primary collision probability", "Secondary separation and probability",
    "Available fuel", "Fuel reserve", "Total delta-v", "Burn duration",
    "Thrust direction and slew", "Minimum firing delta-v", "Cooldown and rolling duty",
    "Burn deadline", "Allowed burn window", "Upload availability", "Authorization and review",
    "Battery reserve", "Thermal limit", "Structural acceleration", "Orbital altitude and bound orbit",
    "Command spacing", "Formation separation", "Orbit-data quality", "Telemetry and correction time",
    "Disposal plan and propellant",
)

OBJECTIVES = (
    "Primary separation", "Collision probability", "Fuel", "Lead time", "Nominal orbit deviation",
    "Secondary margins", "Downtime", "Formation deviation", "Maneuver complexity",
    "Preferred timing", "Debris exposure",
)


def json_data(obj):
    """Convert numpy data and failed infinite residuals to portable JSON values."""
    if isinstance(obj, np.ndarray):
        return json_data(obj.tolist())
    if isinstance(obj, np.generic):
        return json_data(obj.item())
    if isinstance(obj, float) and not np.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {key: json_data(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_data(value) for value in obj]
    return obj


def preset(name):
    scenario, plans, secondaries = acceptance_case(name)
    return json_data({
        "schema_version": 1, "name": name, "expected": EXPECTED[name],
        "solver": "single", "end_s": END, "screening_step_s": 10.,
        "nominal_tca_s": scenario.t_tca_nom_s,
        "states": [asdict(s) for s in (scenario.own_state, scenario.primary_state, *secondaries)],
        "hard_body_radii_m": [scenario.hbr_m] * (1 + len(secondaries)),
        "initial_covariance_diagonals": [[4, 4, 4, .00001, .00001, .00001]] * (2 + len(secondaries)),
        "spacecraft": asdict(scenario.spacecraft),
        "policy": asdict(POLICY),
        "max_burns": 1, "plans": [asdict(plan) for plan in plans],
        "objectives": asdict(ObjectiveConfig()),
        "synthetic_mission": {
            "allowed_windows": [[0, END]], "preferred_windows": [[0, END]],
            "upload_windows": [[0, END]], "telemetry_windows": [[0, END]], "existing_burns": [],
            "plan_submit_s": 0, "authorized": True, "initial_thrust_axis_eci": [0, 1, 0],
            "initial_temperature_k": 280, "orbit_data_epoch_s": 0, "disposal_plan_exists": True,
            "constant_service_demand": 0.75, "direction_margin_rad": -0.1,
            "battery_without_plan_j": 300000, "burn_and_slew_energy_j": 500,
            "preparation_s": 10, "recovery_s": 20, "disposal_propellant_kg": 2,
            "mean_equinoctial_delta": [0] * 6, "minimum_partner_distances_m": [],
            "formation_squared_deviation": [0, 0], "debris_impact_rate_s": [0, 0],
            "formation_required": False,
        },
    })


def run_experiment(config):
    started = perf_counter()
    if config["schema_version"] != 1 or config["solver"] not in ("single", "expanded"):
        raise ValueError("Unknown configuration schema or solver")
    states = [StateVector(**entry) for entry in config["states"]]
    if len(states) < 2:
        raise ValueError("Supply the controlled state followed by at least the primary threat")
    own, primary, *secondaries = states
    end, step, nominal = (config[key] for key in ("end_s", "screening_step_s", "nominal_tca_s"))
    epoch = own.t_s
    if (not np.isfinite([epoch, end, step, nominal]).all() or not epoch <= nominal <= end
            or end <= epoch or step <= 0 or any(s.t_s != epoch for s in states)):
        raise ValueError("States need a common epoch, positive horizon and cadence, and in-horizon nominal TCA")
    maxima = config["max_burns"]
    if type(maxima) is not int or maxima < 1:
        raise ValueError("Maximum burn count must be a positive integer")
    plans, rejected_definitions = [], {}
    candidate_ids = [0]
    for candidate_id, definition in enumerate(config["plans"], start=1):
        try:
            plan = BurnPlan(**definition)
            if (plan.n > maxima or not np.isfinite(plan.t_b_s).all()
                    or not np.isfinite(plan.dv_total_m_s) or plan.dv_total_m_s <= 0):
                raise ValueError("Plans require finite times, positive delta-v and an allowed burn count")
            if config["solver"] == "single" and plan.n != 1:
                raise ValueError("The acceptance solver requires exactly one burn per active candidate")
        except (ValueError, TypeError, OverflowError) as error:
            rejected_definitions[candidate_id] = (definition, str(error))
        else:
            plans.append(plan)
            candidate_ids.append(candidate_id)
    radii = np.asarray(config["hard_body_radii_m"], dtype=float)
    diagonals = np.asarray(config["initial_covariance_diagonals"], dtype=float)
    if (radii.shape != (len(states) - 1,) or diagonals.shape != (len(states), 6)
            or not np.isfinite(radii).all() or not np.isfinite(diagonals).all()
            or min(radii) <= 0 or np.any(diagonals <= 0)):
        raise ValueError("Supply one positive radius per threat and six positive covariance variances per state")
    covariances = [np.diag(diagonal) for diagonal in diagonals]
    spacecraft = SpacecraftParams(**config["spacecraft"])
    policy = PolicyConfig(**config["policy"])
    weights = ObjectiveConfig(**config["objectives"])
    other_arcs = [build_arcs(s, end, spacecraft)[0][0] for s in states[1:]]
    geometry = {}

    def encounters(plan):
        if plan in geometry:
            return geometry[plan]
        arcs, burns = build_arcs(own, end, spacecraft, plan)

        def relative_covariance(i, t):
            return position_covariance_at(
                arcs, burns, covariances[0], t, policy.sigma_mag, policy.sigma_ang_rad,
            ) + position_covariance_at((other_arcs[i],), (), covariances[i + 1], t)

        events = tuple(observe_encounter(
            arcs, other, lambda t, i=i: relative_covariance(i, t), radius, step,
        ) for i, (other, radius) in enumerate(zip(other_arcs, radii)))
        geometry[plan] = arcs, burns, events
        return geometry[plan]

    formation_required = None
    if config["solver"] == "single":
        if any(weight and i not in (0, 2) for i, weight in enumerate(weights.weights)):
            raise ValueError("The acceptance solver supports one burn and only f1/f3 weights. Use expanded for other terms.")
        scenario = Scenario(config["name"], own, primary, nominal, float(radii[0]),
                            covariances[0][:3, :3], covariances[1][:3, :3], spacecraft)
        result = optimize_single_burn(
            scenario, plans, end_s=end, secondary_states=secondaries, policy=policy,
            weights=ObjectiveWeights(weights.weights[0], weights.weights[2], weights.scales[0], weights.scales[2]),
            screening_step_s=step,
        )
        rows = [(row.plan, row.evaluation) for row in result.candidates]
        best = result.best.evaluation if result.best is not None else None
    else:
        inputs = config["synthetic_mission"]
        formation_required = inputs.get("formation_required")
        if formation_required is not None and type(formation_required) is not bool:
            raise ValueError("formation_required must be a boolean declaration")
        if formation_required and not inputs.get("minimum_partner_distances_m"):
            raise ValueError("Required formation safety has no partner distance evidence")
        windows = ("allowed_windows", "preferred_windows", "upload_windows", "telemetry_windows", "existing_burns")
        mission = Mission(
            epoch, nominal, spacecraft, policy, maxima,
            **{key: tuple(tuple(pair) for pair in inputs[key]) for key in windows},
            **{key: inputs[key] for key in ("plan_submit_s", "authorized", "initial_thrust_axis_eci",
                                          "initial_temperature_k", "orbit_data_epoch_s", "disposal_plan_exists")},
            orbit_position_covariances_m2=tuple(cov[:3, :3] for cov in covariances),
            service_demand=lambda _: inputs["constant_service_demand"],
            event_scheduling=config.get("event_scheduling", False),
        )
        orbit_epoch = config.get("orbit_evaluation_epoch_s")
        if orbit_epoch is not None and (not np.isfinite(orbit_epoch) or not epoch <= orbit_epoch <= end):
            raise ValueError("The common orbit evaluation epoch must be inside the propagation horizon")

        def elements(arcs):
            arc = next(arc for arc in reversed(arcs) if arc.start_s <= orbit_epoch)
            return mean_equinoctial(arc.trajectory(orbit_epoch))

        nominal_elements = elements(encounters(None)[0]) if orbit_epoch is not None else None

        def observe(plan):
            if plan is not None and orbit_epoch is not None:
                before, _ = mass_chain(spacecraft.mass_kg, plan.dv_j_m_s, spacecraft.isp_s)
                durations = burn_durations(before, plan.dv_j_m_s, spacecraft.isp_s, spacecraft.thrust_max_n)
                if np.max(plan.t_b_s + durations) > orbit_epoch:
                    raise OrbitEvaluationError("f5 requires all burns to finish by the common evaluation epoch")
            arcs, burns, events = encounters(plan)
            observations = tuple(BurnObservations(
                burn.axis_eci, inputs["direction_margin_rad"], inputs["battery_without_plan_j"],
                inputs["burn_and_slew_energy_j"], inputs["preparation_s"], inputs["recovery_s"],
                burn.state, burn.period_s,
            ) for burn in burns)
            times = np.array([epoch, end])
            delta = (inputs.get("mean_equinoctial_delta") if nominal_elements is None
                     else elements(arcs) - nominal_elements)
            return Observations(
                events[0], events[1:], observations, delta,
                times, inputs.get("formation_squared_deviation"),
                tuple(inputs["minimum_partner_distances_m"]), times,
                inputs.get("debris_impact_rate_s"), inputs["disposal_propellant_kg"],
            )

        selected, rows = optimize_grid(plans, mission, observe, weights)
        best = selected[1] if selected is not None else None
    runtime = perf_counter() - started
    index = next((i for i, (_, row) in enumerate(rows) if row is best), None)
    candidates = []
    for i, (plan, row) in enumerate(rows):
        durations, fuel = [], 0.
        if plan is not None:
            before, after = mass_chain(spacecraft.mass_kg, plan.dv_j_m_s, spacecraft.isp_s)
            durations = burn_durations(before, plan.dv_j_m_s, spacecraft.isp_s, spacecraft.thrust_max_n)
            fuel = spacecraft.mass_kg - after[-1]
        terms = {key: asdict(value) for key, value in row.objective_terms.items()}
        if not terms:
            for j, (weight, scale) in enumerate(zip(weights.weights, weights.scales), 1):
                key = f"f{j}"
                value = row.f.get(key)
                raw = None
                if value is not None:
                    raw = {"capped_distance_m": -value * scale} if j == 1 else {"fuel_kg": value * scale}
                terms[key] = {"raw": raw, "normalized": value, "weight": weight, "scale": scale,
                              "contribution": 0. if weight == 0 else (weight * value if value is not None else None),
                              "unavailable_reason": None if value is not None else (
                                  "Candidate rejected before propagation"
                                  if {"burn_horizon", "orbit_evaluation"} & row.g.keys() or j == 1
                                  else "Outside baseline evaluator"
                              )}
        constraint_status = {}
        for j in range(1, 24):
            key = f"g{j}"
            if key in row.g and row.g[key].size:
                constraint_status[key] = "available"
            elif key in row.g and (key != "g20" or formation_required is False):
                constraint_status[key] = "inapplicable"
            else:
                constraint_status[key] = "unavailable"
        objective_status = {key: "available" if term["normalized"] is not None else "unavailable"
                            for key, term in terms.items()}
        if formation_required is False and objective_status["f8"] == "unavailable":
            objective_status["f8"] = "inapplicable"
        candidates.append({
            "id": candidate_ids[i], "plan": asdict(plan) if plan is not None else None, "feasible": row.feasible,
            "score": row.j_total, "objectives": row.f, "residuals": row.g, "classes": row.g_class,
            "objective_terms": terms, "soft_cost": row.soft_cost,
            "objective_status": objective_status, "constraint_status": constraint_status,
            "rejections": {key: values[values > 0] for key, values in row.g.items() if np.any(values > 0)},
            "fuel_kg": fuel, "burn_durations_s": durations,
            "delta_v_m_s": 0. if plan is None else plan.dv_total_m_s,
            "per_burn_delta_v_m_s": [] if plan is None else plan.dv_j_m_s,
        })
    for candidate_id, (definition, error) in rejected_definitions.items():
        candidates.append({
            "id": candidate_id, "plan": definition, "invalid_definition": error,
            "feasible": False, "score": np.inf, "objectives": {}, "objective_terms": {},
            "objective_status": {f"f{j}": "unavailable" for j in range(1, 12)},
            "constraint_status": {f"g{j}": "unavailable" for j in range(1, 24)},
            "residuals": {"candidate_definition": [1.]}, "classes": {"candidate_definition": "C"},
            "rejections": {"candidate_definition": [1.]}, "soft_cost": 0.,
            "fuel_kg": None, "burn_durations_s": [], "delta_v_m_s": None, "per_burn_delta_v_m_s": [],
        })
    candidates.sort(key=lambda row: row["id"])
    times = np.linspace(epoch, end, 361)
    trajectories = {}
    comparisons = []
    modes = [("Nominal", None)]
    if index is not None and index != 0:
        modes.append(("Optimized", rows[index][0]))
    separation = {}
    for label, plan in modes:
        arcs, _, events = encounters(plan)
        xyz = np.array([next(arc for arc in arcs if t <= arc.end_s).trajectory(t)[:3] for t in times])
        trajectories[label] = xyz
        for k, (other, event) in enumerate(zip(other_arcs, events)):
            name = "Primary" if k == 0 else f"Secondary {k}"
            threat_xyz = other.trajectory(times)[:3].T
            trajectories[name] = threat_xyz
            separation[f"{label} / {name}"] = np.linalg.norm(xyz - threat_xyz, axis=1)
            try:
                probability = event.probability()
                probability_error = None
            except ValueError as exc:
                probability, probability_error = None, str(exc)
            comparisons.append({"trajectory": label, "threat": name, "tca_s": event.time_s,
                                "miss_distance_m": event.distance_m, "pc": probability,
                                "pc_unavailable_reason": probability_error})
    return json_data({
        "config": config, "status": "no_feasible_candidate" if index is None else
        ("feasible_no_burn" if index == 0 else "feasible_maneuver"),
        "selected_id": None if index is None else candidate_ids[index],
        "optimizer_runtime_s": runtime, "candidate_count": len(candidates),
        "gravitational_parameter_m3_s2": MU_EARTH_M3_S2,
        "software": {pkg: version(pkg) for pkg in ("numpy", "scipy")},
        "candidates": candidates, "encounters": comparisons,
        "ranked_ids": [row["id"] for row in sorted(
            (row for row in candidates if row["feasible"]), key=lambda row: (row["score"], row["id"]),
        )],
        "times_s": times, "trajectories_m": trajectories, "separation_m": separation,
    })
