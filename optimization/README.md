# Classical optimizer and research dashboard

The optimizer enumerates a caller-supplied finite candidate set plus no burn.
Each feasible winner is optimal for that candidate set, model and score.
The TypeScript simulator has a separate entry point.

## Run locally

From the repository root in PowerShell, using Python 3.12:

```powershell
py -3.12 -m venv optimization/.venv
$python = (Resolve-Path optimization/.venv/Scripts/python.exe).Path
& $python -m pip install -r optimization/requirements-dashboard.txt
Set-Location optimization
& $python -m pytest
& $python run_experiment.py --preset "One feasible avoidance burn" --output results/acceptance.json
& $python -m streamlit run dashboard.py
```

The optimizer and tests alone require only `requirements.txt`. Re-run a
dashboard export with `python run_experiment.py --config scenario.json`.
Result exports include the full configuration, software versions, candidate
plans and residuals, measured optimizer runtime, encounter metrics and the
plotted samples. Runtime excludes plotting and reporting after the solve.

The dashboard starts with the six original acceptance scenarios in one-burn
mode. Its JSON editor exposes all numerical inputs, including state vectors,
hardware, policy, regularization scales, synthetic mission observations,
explicit burn plans and the maximum burn count. Change `solver` to
`expanded` to use all objective terms and gates. The optional weight table
overrides the JSON weights and scales only when enabled. Expectation labels
refer to the original, unedited baseline fixtures.

## Walkthrough and file inventory

| File | Responsibility |
| --- | --- |
| `classical/single_burn.py` | Enumerates no burn and single-burn plans, applies deterministic separation and hardware gates, and ranks feasible candidates by capped separation and fuel. |
| `classical/grid.py` | Enumerates no burn and supplied multi-burn candidates with an injected observation provider. |
| `mathematics/trajectory.py` | Shared two-body propagation, RTN impulses, TCA refinement and linearized covariance transport. |
| `evaluation/formulation.py` | Encounter-plane Gaussian disk integral, f1–f11, g1–g23, configurable scales and weights, and optional soft penalties. |
| `scenarios/acceptance.py` | Six deterministic fixtures and expected outcomes. |
| `scenarios/research.py` | Validates experiment input, calls the selected solver, assembles diagnostics and exports numerical data. |
| `dashboard.py` | Streamlit controls, Plotly trajectories and separation, candidate inspection and JSON downloads. |
| `run_experiment.py` | Headless CLI using the same experiment adapter as the dashboard. |
| `requirements-dashboard.txt` | Dashboard-only dependency entry point. |
| `tests/test_single_burn.py` | Original six baseline checks and independent trajectory replay. |
| `tests/test_formulation.py` | Original expanded tests for objectives, rejection by every numbered constraint, seeded grids and covariance. |
| `tests/test_research.py` | Adapter tests for preset outcomes, expanded mode, JSON export and invalid input. |
| `README.md` | Setup, review map and model assumptions. |

Both solvers reuse `models.py`, `config.py` and `mathematics/derived.py`.
Start review with the signed residuals in the formulation, then inspect the
trajectory adapter and the observer in `scenarios/research.py`.
Feasibility requires every applicable residual to be at most zero.
The baseline uses a subset of the expanded constraints, and displays the
remaining groups as inactive or skipped. Its diagnostic Pc does not gate its
solution. Expanded mode uses probability in the primary and secondary gates.
Missing residuals and empty residual arrays have separate meanings in the UI.

## Scientific scope

- Inputs are geocentric Cartesian states in one declared common inertial
  frame, SI units and one common epoch. Gravity is point-mass Earth. RTN burns
  are midpoint impulses with a duration-validity gate. Finite thrust and
  operational ephemeris integration are open.
- The TCA search brackets stationary points at a configurable sample cadence
  and checks arc boundaries. Refine the cadence for new regimes and verify
  encounters independently. The probability integral assumes a short
  rectilinear encounter, Gaussian errors and independent objects. Covariance
  propagation holds commanded inertial thrust axes fixed at the impulse and
  adds independent execution noise at each burn epoch.
- The dashboard exposes synthetic initial covariances, hard-body radii,
  availability windows, thrust-direction margins, mission energy and
  downtime assumptions, formation and debris data, and disposal propellant.
  The default research profile supplies zero orbit deviation and debris rate
  and no formation partners. These inputs exercise the evaluator and require
  representative models and data for scientific conclusions.
- Rolling duty uses interval overlap including existing activity. Command
  spacing uses an end-to-start cooldown. The maneuver deadline takes the
  earlier of nominal and recomputed primary TCA. Altitude checks use
  osculating apsides and a spherical Earth.
