# Fleet research workspace and validation

## Reproduce

From this checkout's `optimization/` directory, install
`requirements-dashboard.txt` into a Python 3.12 environment and run:

```powershell
python -m pytest -q
python benchmark_orbital.py
python -m streamlit run dashboard.py
python run_experiment.py --fleet-config fleet-scenario.json --output results/fleet.json
```

The dashboard opens on Fleet research. The workspace selector in the sidebar
switches to the six original Acceptance presets. The Fleet workspace accepts
per-spacecraft states, spacecraft properties, explicit plans or a generated
burn grid, fixed threats, pair floors, a search budget, top-k and optional fleet
fuel cap. JSON is the canonical experiment input and includes the applied weights.

## Objective ledger and profiles

Profiles are engineering sensitivity settings. Fuel only reproduces the scoring
baseline. Balanced spreads the ranking influence, Safety priority emphasizes
primary separation, lower probability and secondary buffer, and Fuel priority
puts more weight on propellant while retaining other terms. Custom accepts
sliders, numerical table entries or values in scenario JSON. The magnitudes
are provisional and do not encode a validated utility or change any hard gate.
The dashboard records the requested profile and any explicitly disabled
unsupported terms. An active unavailable objective in a headless experiment
raises an error. Zero-weight terms contribute exactly zero.

| Term | Raw ledger units | Normalization |
| --- | --- | --- |
| f1 | Refined and capped separation, m | Negative capped distance divided by distance scale. |
| f2 | Pc and log10 excess over limit | Divide the log10 difference by its dimensionless scale. |
| f3 | Fuel, kg | Divide by the kilogram scale. |
| f4 | Lead and capped lead, s | Negative capped lead divided by time scale. |
| f5 | Element differences, m, rad and dimensionless | Sum squared component-wise ratios after wrapping longitude, divided by overall scale. |
| f6 | Sum of squared secondary buffer deficits, m² | Divide by the squared distance scale. |
| f7 | Demand-weighted downtime, s | Divide by time scale. |
| f8 | Time-average squared dimensionless relative deviation | Divide by the overall scale. The caller supplies physically scaled position and velocity deviations. |
| f9 | Count and direction change, rad | Count divided by count scale plus angle divided by angle scale. |
| f10 | Sum of squared offsets to preferred windows, s² | Divide by squared time scale. |
| f11 | Integrated expected impact count | Divide by expected impact count scale. |

The user-supplied model inputs themselves remain in the exported configuration.
The ledger separates any additional soft-constraint cost. Mission profiles
generated here have no mean-element differences, formation histories, or
debris rate. They declare no formation partners, so g20 has no applicable
entities. See [the audit](CLASSICAL_DEVELOPMENT.md) for all 23 numbered rows.
Attitude margin, operational windows, battery demand, and disposal in the
generator are explicit synthetic inputs, not mission estimates. The original
acceptance presets retain their historical synthetic constants and constraint
subset. Their collision probability is a diagnostic.

## Fleet search and validation

Local candidates retain the original expanded evaluator and are checked
against every supplied fixed object over the declared interval. Fleet search
then propagates pairs of selected controlled tracks across the same interval.
It checks geometric separation and the short-encounter Gaussian Pc at the
refined geometric minimum. The result includes local diagnostics, controlled
pair evidence, ranking, search counts and optimizer runtime including candidate
preparation and screening.

A shared fleet propellant cap, when supplied, is a hard residual on the full
assignment. An optional controlled-pair distance buffer adds a dimensionless,
nonnegative squared-deficit cost with explicit distance scale and weight. The
existing sum of minimum remaining local costs is still a valid optimistic
bound. Other shared resources need explicit constraints. A signed coupled
cost needs its own admissible lower bound and is outside this implementation.

The winning combination is replayed with an independent RK45 implementation
and a separate bracket-and-minimize distance search, including arc boundaries.
The replay checks every controlled/controlled and controlled/fixed pair from
the common epoch through the declared horizon. The status records whether the
distance floor, cross-integrator agreement tolerance and optimizer screening
all pass. The Pc integral is evaluated by the optimizer; the replay is an
independent **geometric** check. Search rank and replay status are reported
separately. Alternatives retain their solver evidence and only the top
assignment is independently replayed.

Reproducible orbital benchmarks compare the top three assignments from exact
enumeration and branch-and-bound at 1, 2 and 3 controlled spacecraft with 1,
2 and 6 fixed threats. They measure local preparation time, search time,
complete optimization time and elapsed time including replay. The benchmark
varies maximum burn count and candidate count; the winning burn count is a
computed outcome. See the older research tests for a separate fixture where
two burns are necessary to protect two encounters at distinct times.

## Scientific limits

- Both implementations replay the same two-body, impulsive physics. Agreement
  checks implementation and numerical consistency. It does not validate
  finite thrust or the omission of perturbations against physical ephemerides.
- Full-horizon distance screening checks the supplied catalog, which is small
  and synthetic. Screening and replay sample brackets at a configurable
  cadence. Pc is evaluated at one geometric minimum per pair and cannot
  exclude risk at a different epoch or certify a slow encounter.
- Covariances are independent, and the impulse model uses small pointing and
  magnitude errors. No correlation, time-integrated Pc, or representative
  mission covariance has been validated.
- The local problem still has one designated nominal deadline. Burn-to-event
  assignments and separate operational deadlines for maneuvers between
  distinct events need a mission model. Scenarios using no formation partners
  or disaggregated scores are appropriate for the current demonstrations.
- Representative spacecraft operations, real catalogs, validated mean
  elements, formation models, debris rates and disposal estimates are required
  before claiming scientific or operational acceptance.
