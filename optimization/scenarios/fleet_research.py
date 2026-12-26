"""End-to-end synthetic fleet experiments for CLI and Streamlit."""

from dataclasses import asdict
from importlib.metadata import version
from itertools import combinations, product
from math import cos, prod, sin
from time import perf_counter

import numpy as np

from classical.fleet import Option, optimize_fleet
from evaluation.event_schedule import assigned_burns_valid, read_events
from evaluation.fleet_encounters import ScreenWindow, Track, screen_pair
from evaluation.objectives import WEIGHT_PROFILES
from mathematics.trajectory import build_arcs
from models import BurnPlan, EvaluationResult, SpacecraftParams, StateVector
from scenarios.research import json_data, preset, run_experiment
from validation.replay import replay, replay_minimum


def synthetic_fleet(satellites=2, max_burns=2, conjunctions=1, *, profile=None):
    """Explicit synthetic data with a primary crossing for each spacecraft."""
    if min(satellites, max_burns, conjunctions) < 1:
        raise ValueError("Synthetic fleet counts must be positive")
    base = preset("Several feasible burns")
    control, threat = base.pop("states")
    covariance = base.pop("initial_covariance_diagonals")[0]
    plans = base.pop("plans")
    base.pop("hard_body_radii_m")
    base.update(solver="expanded", expected=None, max_burns=max_burns, name="Synthetic fleet")
    base["policy"].update(h_min_m=300000, h_max_m=800000, k_age_m_s=0, tau_up_s=2,
                          tau_lat_s=2, tau_review_s=2, tau_verify_s=4, t_corr_s=10)
    base["spacecraft"].update(t_cool_s=20, t_settle_s=1, omega_slew_rad_s=.1)
    for item in ("mean_equinoctial_delta", "formation_squared_deviation", "debris_impact_rate_s"):
        base["synthetic_mission"].pop(item)
    if profile is not None:
        base["objectives"]["weights"] = WEIGHT_PROFILES[profile]
        base["orbit_evaluation_epoch_s"] = base["end_s"]
        base["synthetic_mission"]["preferred_windows"] = [[90., 110.]]

    def rotated(state, angle):
        rotation = np.array([[cos(angle), -sin(angle), 0.], [sin(angle), cos(angle), 0.], [0., 0., 1.]])
        return {"r_m": rotation @ state["r_m"], "v_m_s": rotation @ state["v_m_s"], "t_s": state["t_s"]}

    actors, fixed = {}, {}
    for i in range(satellites):
        name, primary = f"SC-{i + 1}", f"T-{i + 1}"
        angle = 2 * np.pi * i / satellites
        candidates = list(plans)
        for n in range(2, max_burns + 1):
            candidates.append({"dv_total_m_s": .5 * n, "t_b_s": np.linspace(85, 450, n),
                               "u_rtn": [[0, 1, 0]] * n, "alpha": [1 / n] * n})
        actors[name] = {"state": rotated(control, angle), "primary": primary,
                        "covariance_diagonal": covariance, "plans": candidates,
                        "spacecraft": base["spacecraft"].copy()}
        fixed[primary] = {"state": rotated(threat, angle), "covariance_diagonal": covariance,
                          "combined_radius_m": 2.}
        for j in range(1, conjunctions):
            # Rotated crossing clones add nearby screening targets; their actual
            # encounter times and separations are solved from propagation.
            fixed[f"{primary}.{j}"] = {"state": rotated(threat, angle + j * .00015),
                                        "covariance_diagonal": covariance, "combined_radius_m": 2.}
    return json_data({"base": base, "actors": actors, "fixed": fixed, "top_k": 3,
                      "method": "branch_and_bound", "node_budget": None, "fleet_fuel_limit_kg": None,
                      "pair_distance_m": 100., "pair_radius_m": 2., "pair_pc_max": 1e-4,
                      "pair_preference": None,
                      "validation_step_s": 1., "validation_agreement_m": .5})


def run_fleet_experiment(config, *, export_instance=False, precompute_pairs=False):
    started = perf_counter()
    base, actors, fixed = (config[key] for key in ("base", "actors", "fixed"))
    if not actors or not fixed or set(actors) & set(fixed):
        raise ValueError("Supply distinct controlled and fixed object IDs and at least one of each")
    for key in ("validation_step_s", "validation_agreement_m"):
        if not np.isfinite(config[key]) or config[key] <= 0:
            raise ValueError(f"{key} must be finite and positive")
    limit = config["fleet_fuel_limit_kg"]
    if limit is not None and (not np.isfinite(limit) or limit < 0):
        raise ValueError("Fleet fuel limit must be finite and nonnegative")
    preference = config.get("pair_preference")
    if preference is not None:
        preferred, preference_scale, preference_weight = (
            preference[key] for key in ("distance_m", "scale_m", "weight")
        )
        if (not np.isfinite([preferred, preference_scale, preference_weight]).all()
                or preferred < config["pair_distance_m"] or preference_scale <= 0 or preference_weight < 0):
            raise ValueError("A pair preference needs a distance above the hard floor, positive scale and nonnegative weight")
    local, choices, metadata, tracks = {}, {}, {}, {}
    end, step = base["end_s"], base["screening_step_s"]
    states = {name: StateVector(**entry["state"]) for name, entry in (actors | fixed).items()}
    ships = {name: SpacecraftParams(**entry["spacecraft"]) for name, entry in actors.items()}
    epoch = next(iter(states.values())).t_s
    policy = base["policy"]
    telemetry = {name: actor.get("telemetry_windows", base["synthetic_mission"]["telemetry_windows"])
                 for name, actor in actors.items()}
    if any(not np.isfinite([lo, hi]).all() or lo > hi for windows in telemetry.values() for lo, hi in windows):
        raise ValueError("Telemetry windows must have finite, ordered endpoints")
    events = read_events(config, actors, fixed, epoch, policy)
    window = ScreenWindow("Full validation horizon", epoch, end, config["pair_distance_m"],
                          config["pair_radius_m"], config["pair_pc_max"])
    fixed_ships = SpacecraftParams(**base["spacecraft"])
    fixed_arcs = {name: Track(build_arcs(states[name], end, fixed_ships)[0], (),
                             np.diag(entry["covariance_diagonal"])) for name, entry in fixed.items()}

    def make_track(name, plan):
        arcs, applied = build_arcs(states[name], end, ships[name], plan)
        return Track(arcs, applied, np.diag(actors[name]["covariance_diagonal"]),
                     policy["sigma_mag"], policy["sigma_ang_rad"])

    def track(name, option):
        key = (name, id(option))
        if key not in tracks:
            tracks[key] = make_track(name, option.plan)
        return tracks[key]

    def event_checks(a, b, first, second, rows):
        for event in events.get(frozenset((a, b)), ()):
            check, = screen_pair(first, second, (event.window,), step_s=step)
            yield event.with_timing(check, rows, telemetry)

    for name, actor in actors.items():
        primary = actor["primary"]
        if primary not in fixed:
            raise ValueError(f"Unknown fixed primary {primary!r} for {name}")
        ordered = [fixed[primary], *(value for key, value in fixed.items() if key != primary)]
        allowed_events = {event.window.label for pair, group in events.items() if name in pair for event in group}
        definitions = [{k: v for k, v in plan.items() if k != "event_burns"} if isinstance(plan, dict) else plan
                       for plan in actor["plans"]]
        case = dict(base, name=name, solver="expanded", states=[actor["state"], *(x["state"] for x in ordered)],
                    plans=definitions, spacecraft=actor["spacecraft"],
                    synthetic_mission=dict(base["synthetic_mission"], telemetry_windows=telemetry[name]),
                    event_scheduling=bool(allowed_events),
                    nominal_tca_s=actor.get("nominal_tca_s", base["nominal_tca_s"]),
                    hard_body_radii_m=[x["combined_radius_m"] for x in ordered],
                    initial_covariance_diagonals=[actor["covariance_diagonal"], *(x["covariance_diagonal"] for x in ordered)])
        result = run_experiment(case)
        local[name] = result["candidates"]
        options = []
        for row in local[name]:
            if "invalid_definition" in row:
                continue
            plan = None if row["plan"] is None else BurnPlan(**row["plan"])
            assignments = {} if plan is None else actor["plans"][row["id"] - 1].get("event_burns", {})
            if allowed_events or assignments:
                row["event_burns"] = assignments
                additions = {}
                assigned = assigned_burns_valid(assignments, allowed_events, 0 if plan is None else plan.n)
                if not assigned:
                    additions["event_assignment"] = [1.]
                if assigned and row["feasible"]:
                    first = make_track(name, plan)
                    checks = [check for other, fixed_track in fixed_arcs.items()
                              for check in event_checks(name, other, first, fixed_track, {name: row})]
                    row["event_checks"] = [asdict(check) for check in checks]
                    for check in checks:
                        additions.setdefault("event_distance", []).append(check.distance_residual_m)
                        additions.setdefault("event_probability", []).append(check.probability_residual)
                        for key, residual in check.timing_residuals.get(name, {}).items():
                            additions.setdefault(key, []).append(residual)
                for key, residuals in additions.items():
                    row["residuals"].setdefault(key, []).extend(residuals)
                    row["classes"].setdefault(key, "D" if key.startswith("event_") else "C")
                    if key in row["constraint_status"]:
                        row["constraint_status"][key] = "available"
                    failures = [value for value in residuals if value > 0]
                    if failures:
                        row["rejections"].setdefault(key, []).extend(failures)
                        row["feasible"] = False
            evaluation = EvaluationResult(float(row["score"]), row["objectives"],
                                          {k: np.asarray(value, dtype=float) for k, value in row["residuals"].items()},
                                          row["classes"], row["feasible"])
            option = Option(plan, evaluation)
            options.append(option)
            metadata[name, id(option)] = row
        choices[name] = tuple(options)

    pair_cache = {}

    def pair_evidence(a, option_a, b, option_b):
        first, second = track(a, option_a), track(b, option_b)
        rows = {a: metadata[a, id(option_a)], b: metadata[b, id(option_b)]}
        return (*screen_pair(first, second, (window,), step_s=step), *event_checks(a, b, first, second, rows))

    def pair(a, option_a, b, option_b):
        key = (a, id(option_a), b, id(option_b))
        if not (precompute_pairs or export_instance):
            return pair_evidence(a, option_a, b, option_b)
        if key not in pair_cache:
            pair_cache[key] = pair_evidence(a, option_a, b, option_b)
        return pair_cache[key]

    def fuel(name, option):
        return metadata[name, id(option)]["fuel_kg"]

    def shared(selected):
        return {} if limit is None else {"fleet_fuel_kg": sum(fuel(name, option) for name, option in selected.items()) - limit}

    def coupled(evidence):
        if preference is None or preference_weight == 0:
            return {}
        return {"controlled_pair_buffer": preference_weight * sum(
            (max(0., preferred - check.distance_m) / preference_scale)**2
            for _, _, check in evidence if check.label == window.label
        )}

    prepared_s = perf_counter() - started
    pair_preparation_s = 0.
    if precompute_pairs:
        for a, b in combinations(choices, 2):
            for option_a, option_b in product(choices[a], choices[b]):
                if option_a.evaluation.feasible and option_b.evaluation.feasible:
                    pair(a, option_a, b, option_b)
        pair_preparation_s = perf_counter() - started - prepared_s
    precomputed_pair_count = len(pair_cache)
    result = optimize_fleet(choices, pair, method=config["method"], top_k=config["top_k"],
                            node_budget=config["node_budget"], fuel_kg=fuel, shared_constraints=shared,
                            coupled_cost=coupled)
    optimization_s = perf_counter() - started
    alternatives = [{
        "indices": [metadata[name, id(option)]["id"]
                    for name, option in zip(result.spacecraft, item.selected_options)],
        "score": item.score, "objective_components": item.objective_components,
        "commands": {name: metadata[name, id(option)] for name, option in zip(result.spacecraft, item.selected_options)},
        "pairs": [{"first": a, "second": b, **asdict(check)} for a, b, check in item.pairs],
        "shared_residuals": item.shared_residuals,
        "coupled_contributions": item.coupled_contributions,
    } for item in result.alternatives]

    samples = np.linspace(epoch, end, 361)
    trajectories, separation, encounter_rows, validation = {}, {}, [], []
    no_burn = {name: options[0] for name, options in choices.items()}
    modes = {"Nominal": no_burn}
    if result.alternatives:
        modes["Selected"] = dict(zip(result.spacecraft, result.alternatives[0].selected_options))
    for label, selected in modes.items():
        by_name = {name: track(name, option) for name, option in selected.items()} | fixed_arcs
        relevant_pairs = [*combinations(actors, 2), *((name, other) for name in actors for other in fixed)]
        xyz = {name: np.array([next(a for a in value.arcs if t <= a.end_s).trajectory(t)[:3] for t in samples])
               for name, value in by_name.items()}
        trajectories.update({f"{label} / {name}" if name in actors else name: positions for name, positions in xyz.items()})
        independent = {}
        if label == "Selected":
            for name in by_name:
                option = selected.get(name)
                independent[name] = replay(states[name], ships.get(name, fixed_ships),
                                           option.plan if option else None, end, config["validation_step_s"])
        for a, b in relevant_pairs:
            pair_window = window
            if b in fixed:
                primary = b == actors[a]["primary"]
                pair_window = ScreenWindow(window.label, epoch, end,
                                           policy["d_safe_m" if primary else "d_safe_secondary_m"],
                                           fixed[b]["combined_radius_m"],
                                           policy["pc_max" if primary else "pc_max_secondary"])
            separation[f"{label} / {a} × {b}"] = np.linalg.norm(xyz[a] - xyz[b], axis=1)
            pair_windows = (pair_window, *(event.window for event in events.get(frozenset((a, b)), ())))
            checks = screen_pair(by_name[a], by_name[b], pair_windows, step_s=step)
            rows = {name: metadata[name, id(selected[name])] for name in (a, b) if name in selected}
            for bounds, check in zip(pair_windows, checks, strict=True):
                if bounds is not pair_window:
                    event = next(event for event in events[frozenset((a, b))] if event.window is bounds)
                    check = event.with_timing(check, rows, telemetry)
                encounter_rows.append({"trajectory": label, "first": a, "second": b, **asdict(check)})
                if independent:
                    tca, distance = replay_minimum(independent[a], independent[b], config["validation_step_s"],
                                                   window=(bounds.start_s, bounds.end_s))
                    floor = max(bounds.min_distance_m, bounds.hard_body_radius_m)
                    discrepancy = abs(distance - check.distance_m)
                    validation.append({"first": a, "second": b, "label": bounds.label, "tca_s": tca,
                                       "distance_m": distance, "distance_error_m": discrepancy,
                                       "pass": distance >= floor and discrepancy <= config["validation_agreement_m"]
                                       and check.feasible})
    with_replay_s = perf_counter() - started
    instance = None
    if export_instance:
        pair_rows = []
        for first, second in combinations(choices, 2):
            for a, b in product(choices[first], choices[second]):
                if not a.evaluation.feasible or not b.evaluation.feasible:
                    continue
                evidence = tuple((first, second, check) for check in pair(first, a, second, b))
                pair_rows.append({
                    "first": first, "first_candidate": metadata[first, id(a)]["id"],
                    "second": second, "second_candidate": metadata[second, id(b)]["id"],
                    "incompatible": any(not check.feasible for _, _, check in evidence),
                    "checks": [asdict(check) for _, _, check in evidence],
                    "preference_cost": sum(coupled(evidence).values()),
                })
        exact = result if result.certified else optimize_fleet(
            choices, pair, method="enumeration", top_k=config["top_k"],
            fuel_kg=fuel, shared_constraints=shared, coupled_cost=coupled,
        )
        instance = {
            "schema": "q-leoguard.finite-fleet", "schema_version": 2,
            "scenario": config, "software": {package: version(package) for package in ("numpy", "scipy")},
            "spacecraft_order": list(choices), "spacecraft_candidates": local,
            "objective_configuration": base["objectives"], "pair_table": pair_rows,
            "shared_limits": {"fuel_kg": limit},
            "classical_reference": {
                "status": exact.status, "method": config["method"] if exact is result else "enumeration",
                "lower_bound": exact.lower_bound, "solutions": [
                    {"candidate_ids": [metadata[name, id(option)]["id"]
                                       for name, option in zip(exact.spacecraft, plan.selected_options)],
                     "cost": plan.score} for plan in exact.alternatives
                ],
            },
        }
    return json_data({"config": config, "status": result.status,
                      "validation_status": "passed" if validation and all(row["pass"] for row in validation) else
                      ("failed" if validation else "no_selected_plan"),
                      "grid_size": prod(len(group) for group in local.values()),
                      "local_candidate_count": sum(map(len, local.values())),
                      "alternatives": alternatives, "local_candidates": local, "times_s": samples,
                      "trajectories_m": trajectories, "separation_m": separation,
                      "encounters": encounter_rows, "independent_replay": validation,
                      "timing_s": {"local_preparation": prepared_s, "pair_preparation": pair_preparation_s,
                                   "search": result.elapsed_s,
                                   "optimization_total": optimization_s, "with_replay": with_replay_s},
                      "search": {"certified": result.certified, "lower_bound": result.lower_bound,
                                 "nodes": result.nodes_visited, "complete_evaluations": result.assignments_screened,
                                 "pair_evaluations": result.pair_evaluations,
                                 "precomputed_pairs": precomputed_pair_count,
                                 "feasible_seen": result.feasible_assignments_seen, "pruned_nodes": result.pruned_nodes},
                      **({"optimization_instance": instance} if export_instance else {})})
