# Finite-plan baseline validation checkpoint

The isolated local branch `classical-baseline` is based on
`bf53026e3412dbc413ad01b191571d2e4c372f7a`, also recorded by the local
`prototype-bf53026` tag. The repository uses the original checkout's object
database as a read-only alternate. All implementation changes are in this
isolated checkout.

## Changes verified

- Valid scenarios continue past candidate definition errors and out-of-horizon
  burn midpoints. Rejected candidate IDs are preserved in diagnostics, and
  unexpected numerical exceptions are propagated. The synthetic reproduction
  that used to raise with a start time of 900 s now selects candidate 2 and
  passes independent geometric replay.
- Each actor can declare a nominal TCA. Its local g11, g22 and f4 use that
  epoch. In regression, changing the second actor's TCA from 600 s to 500 s
  rejects its two-burn plan under g11 while leaving the first actor's plan
  feasible. Multiple deadlines for one actor remain separate work.
- Objective and constraint availability is exported separately from feasibility.
  An explicit required formation constraint without partner evidence raises
  a scenario error. Other legacy synthetic assumptions and provider coverage
  still require the dispositions in the [crosswalk](REFERENCE_CROSSWALK.md).
- The probability check now has an independent polar integral for correlated
  and elongated plane covariances. It agrees on either side of a 0.0001 limit
  in an anisotropic fixture. The separate geometric and probability fixtures
  exhibit a larger miss with greater modeled probability. Analytic encounter
  tests exercise repeated windows, cadence convergence and a narrow minimum
  that coarse sampling misses. Production scanning still requires a declared
  cadence and evaluates Pc at the detected geometric minimum of each window.
- The versioned export records full scenario input, spacecraft and candidate IDs,
  complete plans, objective ledgers, constraint residuals, full pair evidence for
  locally feasible combinations, pair preference costs, shared fuel limit and
  certified classical solutions. If the requested search exhausts its budget,
  export runs an unbudgeted enumeration to obtain the reference. Export can be
  expensive for large grids.
- An independently constructed binary MILP checks the export with HiGHS.
  It enforces exactly one admissible plan per actor, hard pair conflicts,
  pair preference product variables and the optional shared fuel cap.
  It shares the exported orbital inputs and does not independently compute
  physical quantities.

## Measured experiments

All 12 controlled scaling and grid cases completed with certified finite-grid
winners and passing geometric replay. The tables in
`baseline-benchmarks.json`, `orbital-benchmarks.json` and
`search-benchmarks.json` contain the actual single-run measurements.

| Sweep | Levels | Local preparation (s) | Orbital pair preparation (s) | Combinatorial search (ms) | Peak working set (MiB, rounded) |
| --- | --- | --- | --- | --- | --- |
| Controlled spacecraft with fixed catalog | 1 / 2 / 3 | 0.307 / 0.632 / 0.956 | 0 / 0.119 / 0.255 | 0.34 / 0.87 / 0.76 | 77 / 79 / 80 |
| Active plans per actor | 2 / 4 / 8 | 0.457 / 0.521 / 1.189 | 0.066 / 0.214 / 0.653 | 0.41 / 0.46 / 2.24 | 78 / 78 / 78 |
| Maximum burns at fixed option count | 1 / 2 / 3 | 0.357 / 0.384 / 0.533 | 0.064 / 0.062 / 0.077 | 0.50 / 0.56 / 0.58 | 78 / 78 / 78 |
| Nested time/magnitude grids | 3 / 9 / 25 total choices | 0.127 / 0.351 / 0.730 | 0 / 0 / 0 | 0.37 / 0.61 / 1.50 | 76 / 76 / 77 |

Each scaling case runs in a fresh process. Peak working set includes Python
startup and imported libraries. These cases precompute orbital pair checks
before timed combinatorial search. The separate legacy orbital benchmark uses
lazy pair checks, so its search column includes orbital work. The search-only
benchmark uses synthetic pair costs. These single measurements support neither
latency percentiles nor monotonic memory scaling.

The nested grids preserve earlier options and refine timing and scalar magnitude
along the same prograde direction. The winning fuel was 0.115863, 0.057935 and
0.057935 kg. The middle grid reduced fuel by roughly 50% for this synthetic
single-spacecraft case. A fixed-grid optimum alone could not establish that
improvement. The last two results do not establish convergence for other
directions, events or spacecraft.

The rerun orbital benchmark preserved all three ranked comparisons and their
reported costs, including 0.23172683195696198 for the two-actor case. On this
run, three-actor enumeration and branch-and-bound took 2.881 and 2.556 s
respectively before replay and reporting. The search-only run again compared
the exact top alternatives at two and four actors and completed its bounded
search at six and eight actors. These results are consistent with the prototype
and provide no controlled before-and-after performance improvement claim.

## Reproduce

Python 3.12.6, NumPy 2.5.4 and SciPy 1.18.1 on Windows were used for the
recorded runs. The final suite includes 76 inherited and 12 added tests.
The HiGHS binary oracle returned assignment `[2, 2]` for both examples,
with costs 0.23172683195696198 and 0.2417268319573345 respectively.

Run from this checkout's `optimization` directory with Python 3.12, NumPy,
SciPy and pytest. Replace `python` below with the existing virtual environment
interpreter if the system Python is unavailable.

```powershell
python -B -m pytest -q -p no:cacheprovider
python -B benchmark_baseline.py
python -B benchmark_orbital.py
python -B benchmark_fleet.py --seed 20261221 --sizes 2 4 6 8
python -B run_experiment.py --synthetic-fleet --export-instance --output reproduced-fleet.json
python -B -m validation.binary_reference reproduced-fleet.json
python -B run_experiment.py --fleet-config example-shared-fuel-fleet.json --export-instance --output reproduced-shared.json
python -B -m validation.binary_reference reproduced-shared.json
```

## Decisions pending

The BWM comparison vectors and full-precision outputs were unavailable.
The f5 force-model convention, multievent burn assignment semantics and
reference interpretations for g15/g19 were submitted for approval. Phase 2
still requires event windows and event-specific scheduling across a complete
plan, candidate-dependent f5, BWM provider and scoring checks, and agreement on
open reference deviations. Those are prerequisites for a representative
end-to-end coordinated multiburn acceptance case. Additional safety
availability declarations and high-risk encounter screening need validation
under that event contract.

The current checkpoint supports finite-plan encoding experiments against these
specific exported instances. It is premature to freeze it as the requested
validated synthetic baseline or begin QAOA implementation.
