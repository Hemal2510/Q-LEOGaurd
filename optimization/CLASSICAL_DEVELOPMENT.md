# Classical optimization audit and development plan

Baseline: classical-optimizer at 75c7539, 63 tests passing. The six dashboard
presets use the deterministic single-burn evaluator. The expanded evaluator
is a separate entry point. This review uses the 13-page Final Math Reference
as the numbered specification. QC.pdf supports the objective formulation;
Variables.pdf and Satellite Maneuver Optimization Constraints.pdf supply
context. The editable Word reference has older notation, including mixed
units and a priority variable absent from the implemented decision vector.
The older scanned Math Reference Sheet exposes only its heading in extraction.

## Objectives

Status describes the expanded solver with its bundled research data path.
“Supplied” means an equation is evaluated from caller-observed quantities.

| Row | Objective | Implementation and gap |
|---|---|---|
| f1 | Capped primary separation | Implemented using refined propagated miss distance. The baseline also supports it. |
| f2 | Log collision probability | Partial scientific coverage. Encounter-plane Gaussian disk integral and covariance propagation are implemented for independent, short encounters. Correlated uncertainty, slow encounters and applicability assessment need separate validation. |
| f3 | Propellant | Implemented using constant specific impulse and sequential mass changes. The baseline also supports it. |
| f4 | Action lead time | Implemented in the action-lead mode using nominal TCA, capped lead and a neutral no-burn score. |
| f5 | Orbit preservation | Supplied mean equinoctial differences are wrapped and scored. The bundled observer does not derive mean elements. |
| f6 | Secondary margins | Implemented on supplied objects using the single returned closest approach per pair. Repeated minima and catalog completeness are unresolved. |
| f7 | Downtime | Partial. Integrates supplied demand over merged preparation, burn and recovery intervals. The dashboard uses constant demand. Confirm the intended mission-horizon clipping. |
| f8 | Formation geometry | Partial. Integrates supplied normalized deviations. The bundled observer has no partner trajectory model. |
| f9 | Maneuver complexity | Implemented as burn count plus inertial direction change. |
| f10 | Preferred windows | Implemented with squared distance to supplied windows, using neutral cost when no preferences are supplied. |
| f11 | Debris exposure | Partial. Integrates supplied impact rate. Environment density, relative flux and effective area models are absent. |

All formula slots exist. Defaults are f3=1 and all other weights zero. Expanded
mode accepts all 11 weights and scales; the deterministic baseline accepts only
f1 and f3. Normalization values in the research profile are engineering
settings, not calibrated mission trade-offs. Keep experiment settings explicit
and versioned. The final reference's older alternatives and the active term
scales should be reconciled with the team before comparing scores.

## Hard constraints

“Expanded” means the group contributes signed residuals, conditional on
relevant entities and data. Positive residuals reject a candidate. Rows
marked “distance” use deterministic geometric screening in the baseline.

| Row | Rule | Baseline | Expanded enforcement and caveat |
|---|---|---|---|
| g1 | Primary miss distance | Yes | Refined separation and hard-body floor. |
| g2 | Primary probability | Diagnostic | Hard limit using the supported probability model. |
| g3 | Secondary safety | Distance | Distance and probability for each supplied secondary. |
| g4 | Available fuel | Through g5 | Rocket-equation propellant availability. |
| g5 | Reserve | Yes | Remaining usable propellant. |
| g6 | Total delta-v | Yes | Per-spacecraft budget. |
| g7 | Burn duration | Yes | Full-thrust duration limit. |
| g8 | Direction and slew | Unit direction in BurnPlan | Uses supplied direction margin and axis slew. Attitude envelope model is external. |
| g9 | Minimum firing | Yes | Per active burn. |
| g10 | Duty and cooldown | Isolated burn | Elapsed overlap of candidate and existing burn intervals. |
| g11 | Encounter deadline | Yes | Completion before earlier of nominal and refined primary TCA with lead allowance. |
| g12 | Allowed interval | No | Whole-burn containment in supplied windows. Adjacent windows need a declared merging convention. |
| g13 | Upload | No | Availability and lead from supplied passes. |
| g14 | Authorization | No | Approval and review before upload. |
| g15 | Power | No | Conservative cumulative supplied burn/slew energy versus battery margin. |
| g16 | Thermal | No | Simplified heating and cooling recurrence with supplied initial temperature. |
| g17 | Peak acceleration | No | Full-thrust acceleration at minimum remaining mass. |
| g18 | Orbital bounds | No | Post-impulse osculating apsides using a spherical altitude convention. |
| g19 | Command conflicts | No | Same-spacecraft end-to-start cooldown, including existing events. No fleet-shared command resource. |
| g20 | Formation safety | No | Supplied minimum distances and configured limit. Empty if no partner data is supplied. |
| g21 | Orbit-data quality | No | Position covariance and age gate. Observer supplies epoch covariance, whereas the reference calls for a declared conservative age/evaluation point. |
| g22 | Verification/correction | No | Supplied telemetry and time before nominal TCA. This is a schedule check, separate from physical replay. |
| g23 | Disposal | No | Supplied disposal-plan flag and propellant estimate. No disposal model. |

The expanded evaluator requires every populated residual to pass. An empty row
can legitimately mean no burn, no partner or no secondary. An empty threat list
cannot certify catalog completeness. Input availability and applicability need
distinct statuses before mission use. The impulse approximation and burn-count
limits are additional checks outside the 23 numbered groups.

## Search and physics

A candidate consists of burn count, ordered start times, total scalar delta-v,
RTN unit directions, and nonnegative per-burn fractions that sum to one. The
solver evaluates caller-supplied plans and includes no burn. Current APIs
enumerate that finite list and select one winner. There is no candidate-space
generator, continuous search, fleet planning, or scalable search. Expanded mode
propagates several burns for one controlled spacecraft. It checks a single
primary and supplied secondary objects, each as an independently coasting
object. Two maneuvering trajectories cannot yet interact in a shared search.

Two-body DOP853 propagation, midpoint impulses, a duration gate, and linearized
covariance transport are useful research tools. Current TCA refinement uses
sampled sign-change brackets and arc boundaries and returns the global geometric
minimum per pair. It can omit repeated local encounters and higher probability
at a different epoch. Independent replay exists for a single synthetic burn,
with tests for isotropic probability and burn covariance sensitivity. This is
insufficient for mission validation, which needs archived ephemerides/covariances,
force-model and burn-execution validation, an independent encounter tool and
broader post-maneuver screening. See [NASA CARA Step 3](https://www.nasa.gov/cara/step-3-close-approach-risk-mitigation/)
and the [NASA CA Handbook](https://www.nasa.gov/cara/).

## Architecture and staged acceptance

1. Keep current single-burn and expanded APIs as compatibility entry points.
   Add a ranked exact-grid result, evaluation counts, explicit grid infeasibility
   and candidate diagnostics. Preserve the baseline scoring and tie order.
2. Add named spacecraft candidate sets and candidate-specific encounter
   trajectories. Generate explicit finite plan grids across burn counts, timing,
   magnitude and RTN direction. Keep every modeled operation dependent on
   supplied data. Screen joint selected trajectories against other controlled
   and fixed objects, preserving per-pair residuals.
3. For additive local scores and hard cross-spacecraft pair constraints, implement
   enumeration as an oracle and branch-and-bound with a valid remaining-cost
   bound and cached pair checks. Validate ordering, top-k and budget status
   against the oracle. Add explicit providers before representing coupled
   fleet-wide score terms or shared resources.
4. Add distinct encounter windows and repeat-encounter checks, plus a harder
   two-threat and two-burn fixture, an infeasible fleet fixture and a probability
   gate near its boundary. Compare candidate counts, ranking, time, objective
   gap/bound, fuel and risk and replay the winning trajectories independently.
5. Add representative mission scenarios only when mean elements, attitude,
   covariance, force models, formation, debris and disposal sources are
   available. Publish assumptions, units, validation tolerances and versioned
   configuration. Do not equate extrapolation of synthetic fixtures with
   operational acceptance.

## Implemented research stage

- `classical.candidates.burn_grid` generates active plans from explicit time,
  per-burn magnitude, RTN direction and burn-count options.
- `classical.grid.rank_grid` returns top-k feasible alternatives and every
  evaluation with its residuals. `optimize_grid` keeps its original return shape.
- `evaluation.fleet_encounters.screen_pair` screens overlapping trajectory
  arcs over explicit windows and returns labelled distance and optional Pc
  residuals. Fixed propagation and covariance models are reused. For multiple
  conjunctions of one pair, pass a window per event. Declare catalog coverage
  and use a broader window to check for unanticipated events.
- `classical.fleet.optimize_fleet` chooses one local option per spacecraft,
  with a required no-burn option for each. Local (f,g) rows and selected commands
  are returned with pair evidence. Branch-and-bound prunes partial assignments
  by checked infeasibility or by a lower bound on additive cost. It returns an
  incumbent, if present, and an optimistic root bound under a node budget.
  An interrupted search produces `budget_exhausted`, even with no incumbent.
  Use a fuel-report callback to include actual kilograms from the mass model.

Per-spacecraft choices must already include local spacecraft checks and
screening against all supplied fixed objects. The pair callback must use both
selected trajectories. The fleet score sums the local scores as provided; use
compatible objective semantics and scales across spacecraft. Additive score
decomposition is appropriate only when cross-spacecraft effects appear as the
declared pair constraints. The fleet interface does not yet jointly model
shared command slots or nonadditive formation and risk preferences.

Run from `optimization/` with the existing Python dependencies:

```powershell
python -m pytest -q
python benchmark_fleet.py --seed 20261221 --sizes 2 4 6 8
```

In the default search-only benchmark, branch-and-bound screened 5, 39, 55 and
40 complete assignments for grids of 25, 625, 15,625 and 390,625 respectively.
The first two matched the top three alternatives from enumeration. All four
bounded runs finished without hitting the node budget. These synthetic
conflicts and costs measure search behavior, with no physics in the timed
loop. The separate physics regressions check a two-spacecraft maneuver, a
two-burn/two-threat case and explicit repeat encounter windows. A mission
benchmark would time local preparation and pair propagation as well as search.
