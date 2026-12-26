"""Streamlit fleet workspace and research result views."""

from dataclasses import asdict
import json
import logging

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from benchmark_orbital import orbital_benchmarks
from classical.candidates import burn_grid
from evaluation.objectives import BWM_PROFILE, WEIGHT_PROFILES
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet
from scenarios.research import CONSTRAINTS, OBJECTIVES, json_data


def objective_table(row):
    return [{"Term": f"{key} · {OBJECTIVES[int(key[1:]) - 1]}",
             "Raw components": json.dumps(term["raw"]) if term["raw"] is not None else None,
             "Normalized": term["normalized"], "Weight": term["weight"], "Scale": term["scale"],
             "Contribution": term["contribution"], "Unavailable reason": term["unavailable_reason"]}
            for key, term in row["objective_terms"].items()]


def constraint_table(row, *, expanded):
    names = {f"g{i}": name for i, name in enumerate(CONSTRAINTS, 1)}
    names.update({key: key.replace("_", " ") for key in row["residuals"] if key not in names})
    return [{"ID": key, "Constraint": name,
             "Status": ("Fail" if key in row["rejections"] else "Pass" if row["residuals"].get(key)
                        else "Not applicable" if key in row["residuals"]
                        else "Skipped" if expanded or key in ("g1", "g3") else "Unsupported in baseline"),
             "Residuals (≤ 0 passes)": json.dumps(row["residuals"].get(key, []))}
            for key, name in names.items()]


def render_fleet():
    st.title("Fleet maneuver planning")
    st.caption("CLASSICAL RESEARCH  /  SYNTHETIC SCENARIOS  /  GEOMETRIC REPLAY")
    workspace, history, benchmarks = st.tabs(["Experiment", "Run comparison", "Orbital benchmarks"])
    with workspace:
        controls = st.columns(4)
        count = controls[0].number_input("Controlled satellites", min_value=1, value=2, step=1)
        threats = controls[1].number_input("Fixed objects per satellite", min_value=1, value=1, step=1)
        burns = controls[2].number_input("Maximum burns", min_value=1, value=2, step=1)
        profile = controls[3].selectbox("Weight profile", [*WEIGHT_PROFILES, "Custom"])
        template = synthetic_fleet(count, burns, threats, profile=BWM_PROFILE if profile == BWM_PROFILE else None)
        base = template["base"]["objectives"]
        weight_inputs = list(WEIGHT_PROFILES.get(profile, base["weights"]))
        with st.expander("Objective weights and normalization", expanded=True):
            st.caption("Provisional engineering weights. Set the physical normalization scales separately.")
            st.caption("The provisional BWM profile enables two-body mean elements at the scenario end. "
                       "Formation-history and debris-rate observations require scenario data.")
            if profile != BWM_PROFILE:
                cols = st.columns(3)
                for i, name in enumerate(OBJECTIVES):
                    weight_inputs[i] = cols[i % 3].slider(
                        f"f{i+1} · {name}", min_value=0., max_value=5., step=.05,
                        value=float(weight_inputs[i]), key=f"weight:{profile}:{i}",
                    )
            numeric = profile == BWM_PROFILE or st.checkbox("Use exact numerical weights from the table")
            edited = st.data_editor([
                {"Term": f"f{i+1}", "Weight": weight_inputs[i], "Scale": float(scale)}
                for i, scale in enumerate(base["scales"])
            ], disabled=["Term"] if numeric else ["Term", "Weight"], hide_index=True)
            if numeric:
                weight_inputs = [row["Weight"] for row in edited]
            skip_missing = st.checkbox("Explicitly disable f5, f8 and f11 when their inputs are absent", value=True)
        with st.expander("Spacecraft, conjunctions and burn grid"):
            generated = st.checkbox("Replace candidate lists with an explicit Cartesian burn grid")
            if generated:
                times = st.text_input("Burn times, seconds", "85,350")
                magnitudes = st.text_input("Per-burn magnitudes, m/s", "0.5,1.0")
                directions = st.text_input("RTN directions (JSON)", "[[0,1,0]]")
            st.caption("Edit each spacecraft’s state, hardware and plans, the fixed object states, and the search policy. "
                       "Paste a saved scenario to reproduce it.")
            config_text = st.text_area("Fleet scenario JSON", json.dumps(template, indent=2), height=370,
                                       key=f"fleet:{count}:{threats}:{burns}:{profile == BWM_PROFILE}")
            use_config_weights = st.checkbox("Use weights and scales from the scenario JSON")
        if st.button("Run fleet optimizer", type="primary"):
            st.session_state.pop("fleet_result", None)
            try:
                config = json.loads(config_text)
                objective = config["base"]["objectives"]
                if not use_config_weights:
                    objective["weights"] = weight_inputs.copy()
                    objective["scales"] = [row["Scale"] for row in edited]
                    if profile == BWM_PROFILE:
                        config["base"].setdefault("orbit_evaluation_epoch_s", config["base"]["end_s"])
                disabled = []
                if skip_missing:
                    mission = config["base"]["synthetic_mission"]
                    for i, key in ((4, "mean_equinoctial_delta"), (7, "formation_squared_deviation"),
                                   (10, "debris_impact_rate_s")):
                        computed = i == 4 and "orbit_evaluation_epoch_s" in config["base"]
                        if not computed and mission.get(key) is None and objective["weights"][i]:
                            objective["weights"][i] = 0
                            disabled.append(f"f{i+1}")
                config["profile"] = {"name": "Scenario JSON" if use_config_weights else profile,
                                     "explicitly_disabled_missing_terms": disabled,
                                     "requested_weights": (json.loads(config_text)["base"]["objectives"]["weights"]
                                                           if use_config_weights else weight_inputs)}
                if generated:
                    plans = json_data([asdict(plan) for plan in burn_grid(
                        (float(x) for x in times.split(",")), (float(x) for x in magnitudes.split(",")),
                        json.loads(directions), max_burns=config["base"]["max_burns"],
                    )])
                    for actor in config["actors"].values():
                        actor["plans"] = plans
                with st.spinner("Propagating and screening candidate plans…"):
                    result = run_fleet_experiment(config)
                st.session_state["fleet_result"] = result
                st.session_state.setdefault("fleet_history", []).append(result)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                st.error(f"Invalid or unsupported input — {exc}")
            except Exception:
                logging.exception("Fleet experiment failed")
                st.error("Execution failed. See the Python server log.")
        if st.session_state.get("fleet_result") is not None:
            render_result(st.session_state["fleet_result"])
    with history:
        runs = st.session_state.get("fleet_history", [])
        if not runs:
            st.caption("Run two experiments to compare their choices and weight profiles.")
        else:
            st.dataframe([{"Run": i + 1, "Profile": run["config"]["profile"]["name"], "Status": run["status"],
                           "Replay": run["validation_status"], "Score": run["alternatives"][0]["score"] if run["alternatives"] else None,
                           "Commands": str(run["alternatives"][0]["indices"]) if run["alternatives"] else None,
                           "Fuel (kg)": sum(c["fuel_kg"] for c in run["alternatives"][0]["commands"].values()) if run["alternatives"] else None,
                           "Selected minimum separation (m)": min(
                               (event["distance_m"] for event in run["encounters"] if event["trajectory"] == "Selected"),
                               default=None,
                           ),
                           "Weights": str(run["config"]["base"]["objectives"]["weights"]),
                           "Optimization (s)": run["timing_s"]["optimization_total"]}
                          for i, run in enumerate(runs)], hide_index=True)
            st.caption("Scores computed with different weights are in different scoring systems. Compare the choices and raw metrics.")
            st.download_button("Download compared runs", json.dumps(runs, allow_nan=False),
                               "fleet-runs.json", "application/json")
    with benchmarks:
        st.caption("Runs both solvers on the same increasing synthetic orbital workload, including propagation and independent replay.")
        if st.button("Run orbital benchmarks"):
            with st.spinner("Running exact and bounded searches…"):
                st.session_state["orbital_benchmarks"] = orbital_benchmarks()
        report = st.session_state.get("orbital_benchmarks")
        if report:
            metric = st.selectbox("Benchmark metric", ["optimization_total", "with_replay", "complete_evaluations", "pair_evaluations"])
            st.plotly_chart(px.line(report, x="satellites", y=metric, color="method", markers=True))
            st.dataframe(report, hide_index=True)
            st.download_button("Download benchmark measurements", json.dumps(report), "benchmarks.json", "application/json")


def render_result(result):
    statuses = {"feasible_maneuver": "Feasible maneuver selected", "feasible_no_burn": "Feasible no-burn solution",
                "infeasible_grid": "No feasible assignment on the supplied grid", "budget_exhausted": "Search budget exhausted"}
    st.subheader(statuses[result["status"]])
    if result["validation_status"] == "failed":
        st.error("The selected optimizer plan failed the independent replay checks.")
    elif result["validation_status"] == "passed":
        st.success("The selected plan passed the independent geometric replay.")
    disabled = result["config"]["profile"]["explicitly_disabled_missing_terms"]
    if disabled:
        st.info(f"Disabled by request because inputs were absent: {', '.join(disabled)}.")
    search, timing = result["search"], result["timing_s"]
    cols = st.columns(6)
    for col, name, value in zip(cols, ("Grid size", "Local candidates", "Complete checks", "Feasible seen",
                                       "Pruned nodes", "Optimize + replay"), (
            result["grid_size"], result["local_candidate_count"], search["complete_evaluations"],
            search["feasible_seen"], search["pruned_nodes"], f"{timing['with_replay']:.2f} s",
    )):
        col.metric(name, value)
    st.caption(f"Candidate preparation {timing['local_preparation']:.2f} s · Fleet search {timing['search']:.2f} s · "
               f"{search['pair_evaluations']} evaluated pairs · Feasible seen counts checked assignments only.")
    charts, details, exports = st.tabs(["Trajectories and threats", "Plans and constraints", "Export results"])
    with charts:
        st.dataframe(result["encounters"], hide_index=True)
        trajectory = go.Figure()
        for label, xyz in result["trajectories_m"].items():
            x, y, z = [[coord / 1000 for coord in axis] for axis in zip(*xyz)]
            trajectory.add_scatter3d(x=x, y=y, z=z, name=label, mode="lines",
                                    line={"dash": "dash" if label.startswith("Nominal") else "solid"})
        trajectory.update_layout(height=510, scene={"aspectmode": "data", "xaxis_title": "X (km)",
                                                    "yaxis_title": "Y (km)", "zaxis_title": "Z (km)"})
        st.plotly_chart(trajectory, key="fleet_trajectory")
        chosen = st.multiselect("Pairs to plot", list(result["separation_m"]),
                                default=list(result["separation_m"])[:4])
        chart = go.Figure()
        for name in chosen:
            chart.add_scatter(x=result["times_s"], y=result["separation_m"][name], name=name, mode="lines")
        chart.update_layout(xaxis_title="Time (s)", yaxis_title="Separation (m)", yaxis_type="log")
        st.plotly_chart(chart, key="fleet_separation")
        st.dataframe(result["independent_replay"], hide_index=True)
    with details:
        options = result["alternatives"]
        if options:
            st.dataframe([{"Rank": i + 1, "Plan": "Best found" if i == 0 else "Alternative",
                           "Score": row["score"], "Fuel (kg)": sum(c["fuel_kg"] for c in row["commands"].values()),
                           "Selected option IDs": str(row["indices"])} for i, row in enumerate(options)],
                         hide_index=True)
            rank = st.selectbox("Inspect alternative", range(len(options)), format_func=lambda i: f"Rank {i + 1}")
            selected = options[rank]
            st.dataframe(selected["pairs"], hide_index=True)
            st.json({"Shared residuals": selected["shared_residuals"],
                     "Coupled score contributions": selected["coupled_contributions"]}, expanded=False)
        actor = st.selectbox("Inspect spacecraft", list(result["local_candidates"]))
        local = result["local_candidates"][actor]
        preferred = selected["commands"][actor]["id"] if options else 0
        st.dataframe([{"ID": c["id"], "Feasible locally": c["feasible"], "Score": str(c["score"]),
                       "Fuel (kg)": c["fuel_kg"], "Δv (m/s)": c["delta_v_m_s"],
                       "Rejections": ", ".join(c["rejections"])} for c in local], hide_index=True)
        candidate = st.selectbox("Inspect local option", range(len(local)), index=preferred, key=f"candidate:{actor}:{preferred}")
        row = local[candidate]
        st.json({"Command": row["plan"] if row["plan"] else "No burn", "Burn duration (s)": row["burn_durations_s"],
                 "Fuel (kg)": row["fuel_kg"], "Total delta-v (m/s)": row["delta_v_m_s"],
                 "Per-burn delta-v (m/s)": row["per_burn_delta_v_m_s"]})
        st.dataframe(objective_table(row), hide_index=True)
        st.dataframe(constraint_table(row, expanded=True), hide_index=True)
    with exports:
        st.download_button("Download fleet scenario", json.dumps(result["config"], indent=2),
                           "fleet-scenario.json", "application/json")
        st.download_button("Download fleet result", json.dumps(result, allow_nan=False),
                           "fleet-result.json", "application/json")
