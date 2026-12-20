"""Streamlit entry point for repeatable classical optimizer experiments."""

import json
import logging

import plotly.graph_objects as go
import streamlit as st

from scenarios.acceptance import EXPECTED
from scenarios.research import CONSTRAINTS, OBJECTIVES, preset, run_experiment
from mission_dashboard import objective_table, render_fleet


st.set_page_config(page_title="Q-LEO Guard | Optimizer Lab", layout="wide")
if st.sidebar.radio("Workspace", ["Fleet research", "Acceptance presets"]) == "Fleet research":
    render_fleet()
    st.stop()
st.title("Q-LEO Guard Optimizer Lab")
selection = st.selectbox("Scenario", [*EXPECTED, "Custom synthetic"])
base = preset(selection if selection in EXPECTED else "One feasible avoidance burn")
if selection in EXPECTED:
    st.info(f"Expected with preset inputs and fuel-only scoring: {base['expected']}.")
else:
    base["name"] = selection
    base["expected"] = None
    base["solver"] = "expanded"
    base["policy"].update(tau_up_s=2, tau_lat_s=2, tau_review_s=2, tau_verify_s=4, t_corr_s=10)
    base["policy"].update(h_max_m=800000, h_min_m=300000, k_age_m_s=0)
st.caption("The acceptance solver uses distance gates. In expanded mode, collision probability also gates feasibility. "
           "Operations, formation, debris and disposal inputs are synthetic and editable.")

with st.form("experiment"):
    config_text = st.text_area(
        "Numerical inputs and candidate burn plans (JSON)", json.dumps(base, indent=2), height=390,
        key=f"config:{selection}",
        help="Edit state vectors, time, directions, delta-v, maximum burn count, solver and mission inputs. "
             "Paste an exported configuration to reproduce it.",
    )
    override = st.checkbox("Override the objective weights and scales in JSON")
    edited = st.data_editor([
        {"Objective": f"f{i + 1} · {name}", "Weight": float(base["objectives"]["weights"][i]),
         "Scale": float(base["objectives"]["scales"][i])}
        for i, name in enumerate(OBJECTIVES)
    ], disabled=["Objective"], hide_index=True, key=f"weights:{selection}")
    submitted = st.form_submit_button("Run optimizer", type="primary")

if submitted:
    st.session_state.pop("experiment_result", None)
    try:
        config = json.loads(config_text)
        if override:
            config["objectives"]["weights"] = [row["Weight"] for row in edited]
            config["objectives"]["scales"] = [row["Scale"] for row in edited]
        with st.spinner("Evaluating candidates…"):
            st.session_state["experiment_result"] = (selection, run_experiment(config))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        st.error(f"Invalid inputs — {exc}")
    except Exception:
        logging.exception("Optimizer execution failed")
        st.error("Execution failed. The Python server log contains the traceback.")

saved = st.session_state.get("experiment_result")
if saved is None or saved[0] != selection:
    st.stop()
result = saved[1]
state = {
    "feasible_no_burn": "Feasible no-burn solution",
    "feasible_maneuver": "Feasible maneuver selected",
    "no_feasible_candidate": "No feasible candidate on the supplied grid",
}[result["status"]]
st.header(state)
stats = st.columns(3)
stats[0].metric("Candidates evaluated", result["candidate_count"])
stats[1].metric("Optimizer runtime", f"{result['optimizer_runtime_s']:.3f} s")
stats[2].metric("Selected candidate", "None" if result["selected_id"] is None else result["selected_id"])

overview, plans, export = st.tabs(["Orbit and encounters", "Candidate diagnostics", "Export"])
with overview:
    st.dataframe(result["encounters"], hide_index=True)
    if result["status"] == "feasible_no_burn":
        st.caption("The optimized orbit and encounter metrics are identical to nominal because no burn was selected.")
    chart = go.Figure()
    for name, xyz in result["trajectories_m"].items():
        x, y, z = [[coord / 1000 for coord in values] for values in zip(*xyz)]
        chart.add_trace(go.Scatter3d(x=x, y=y, z=z, mode="lines", name=name))
    chart.update_layout(scene={"aspectmode": "data", "xaxis_title": "X (km)",
                               "yaxis_title": "Y (km)", "zaxis_title": "Z (km)"}, height=530)
    st.plotly_chart(chart, key="trajectory")
    chart = go.Figure()
    for name, series in result["separation_m"].items():
        chart.add_trace(go.Scatter(x=result["times_s"], y=series, name=name, mode="lines"))
    chart.update_layout(xaxis_title="Scenario time (s)", yaxis_title="Separation (m)")
    st.plotly_chart(chart, key="separation")
with plans:
    candidates = result["candidates"]
    st.dataframe([
        {"ID": row["id"], "Feasible": row["feasible"], "Score": str(row["score"]),
         "Fuel (kg)": row["fuel_kg"], "Δv (m/s)": row["delta_v_m_s"],
         "Rejected by": ", ".join(row["rejections"]), **row["objectives"]}
        for row in candidates
    ], hide_index=True)
    index = st.selectbox("Inspect candidate", range(len(candidates)), index=result["selected_id"] or 0)
    row = candidates[index]
    st.write("Command and burn durations")
    st.json({"plan": row["plan"] if row["plan"] is not None else "No burn",
             "duration_s": row["burn_durations_s"], "fuel_kg": row["fuel_kg"], "delta_v_m_s": row["delta_v_m_s"]})
    st.dataframe(objective_table(row), hide_index=True)
    keys = {f"g{i}": name for i, name in enumerate(CONSTRAINTS, 1)}
    keys.update({key: key.replace("_", " ") for key in row["residuals"] if key not in keys})
    st.dataframe([
        {"Group": key, "Check": name, "Class": row["classes"].get(key, ""),
         "Applicability": ("Inactive or skipped" if key not in row["residuals"] else
                           ("Applicable" if row["residuals"][key] else "No applicable entities")),
         "Residuals (≤ 0 passes)": json.dumps(row["residuals"].get(key, [])),
         "Violation": json.dumps(row["rejections"][key]) if key in row["rejections"] else ""}
        for key, name in keys.items()
    ], hide_index=True)
with export:
    st.download_button("Download scenario JSON", json.dumps(result["config"], indent=2),
                       "scenario.json", "application/json")
    st.download_button("Download results JSON", json.dumps(result, indent=2),
                       "optimizer-results.json", "application/json")
    st.json(result["config"], expanded=False)
