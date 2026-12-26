# Finite-plan synthetic classical baseline

The comparison input is the versioned exported finite instance. Propagation
uses two-body, midpoint-impulse dynamics, and all operational inputs are
declared synthetic assumptions.

## BWM verification

Source: weights.pdf (SHA-256
aa9b61ddd08059bfe076da1a983d3913f92869e468740850906ab2ac04a77fd4).
Table 1 orders f2, f6, f3, f5, f7, f10, f9, with best-to-others ratings
(1, 2, 3, 6, 7, 8, 9) and others-to-worst ratings (9, 8, 6, 3, 2, 1, 1).
The linear model minimizes the maximum absolute difference between the
weighted comparisons, subject to nonnegative weights summing to one.

| Objective | Exact weight | Decimal |
| --- | ---: | ---: |
| f2 | 432/1111 | 0.388838883888 |
| f6 | 252/1111 | 0.226822682268 |
| f3 | 168/1111 | 0.151215121512 |
| f5 | 84/1111 | 0.075607560756 |
| f7 | 72/1111 | 0.064806480648 |
| f10 | 63/1111 | 0.056705670567 |
| f9 | 40/1111 | 0.036003600360 |

The independent LP and rational solution agree at \(\xi^*=72/1111\).
For a direct bound, the f3 comparisons give
\(w_{f3}\le(w_B+\xi)/3\) and \(w_{f3}\ge6w_W-\xi\).
The best-to-worst comparison gives \(w_B\le9w_W+\xi\). Together these imply
\(w_W\le5\xi/9\) and \(w_B\le6\xi\). Each other weight is bounded by
\(7\xi/a_{Bj}\). Summing these bounds gives \(1\le1111\xi/72\), attained
by the listed vector. The PDF does not supply a linear-model consistency
ratio reference table and convention. The verification reports the raw
optimal deviation.

The PDF's prose includes f8 even though both ratings and results tables
exclude it. The reported f10 value 0.05 differs from standard two-decimal
rounding of 63/1111, which is 0.06. The implemented profile follows the
published comparison vectors. f1, f4, f8 and f11 are zero. Existing
profiles remain available. The test grid has feasible competing candidates
with variation in all seven active terms, verifies the full weighted
ledger, and checks exact zero contributions from inactive terms.

## Orbit preservation

The provider uses the same gravitational parameter and inertial frame as
propagation. It computes semimajor axis from Kepler energy and
\(h=e\sin(\Omega+\omega)\), \(k=e\cos(\Omega+\omega)\) by projecting the
eccentricity vector onto the prograde equinoctial basis. Angular momentum
gives \(p=\tan(i/2)\sin\Omega\) and \(q=\tan(i/2)\cos\Omega\).
Mean longitude uses \(\lambda=\Omega+\omega+E-e\sin E\), with the circular
limit handled directly. Candidate and nominal are evaluated at the same
configured epoch after all burns. f5 uses wrapped longitude differences
and the existing component scales. Equal h/k and p/q scales match the
grouped reference terms.

The unperturbed Kepler model has no perturbation-induced short-period
terms. The provider supports finite prograde elliptic orbits. It does not
convert a perturbed osculating ephemeris to mean elements. Validation
reconstructs Cartesian states independently from inclined elliptic and
circular element sets and checks mean-motion advance. Legacy observations
are still accepted when a computed common epoch is not configured.

## Event and screening contract

- Each actor has a designated fixed primary for local scoring and
  background screening. A controlled–controlled conjunction is an explicit
  pair event with pairwise feasibility. Full-horizon background checks and
  the supplied fixed catalog remain active.
- An explicit event declares a unique ID, two object IDs, a screening
  interval, nominal TCA, hard-body radius, distance and Pc gates, and
  optional deadlines per controlled participant. Deadlines can precede the
  nominal TCA. Event-specific lead, verification and correction durations
  can override the synthetic policy defaults.
- A participating actor assigns every active burn to one or more incident
  events by zero-based index. A shared burn remains one physical command.
  For each assignment, g11 checks the last assigned burn end against the
  earlier of the declared deadline and geometric TCA with lead margin.
  g22 finds the first fitting actor-specific telemetry interval after that burn, with
  correction allowance through the deadline. Unassigned and no-burn
  choices still face all event geometry and probability checks.
- Propagate the full candidate plan for all tracks. Assignment metadata
  changes timing checks only. Fixed-event results reduce locally;
  controlled-event results reduce to incompatible plan pairs.
- Sample the distance rate on each overlapping smooth arc, refine
  bracketed minima and include boundaries for geometry. Explicit windows
  also check modeled Pc at detected interior minima and impulse-boundary
  cusps in addition to the window's geometric minimum. Geometric TCA and
  maximum modeled Pc's evaluation epoch are reported separately. Declare
  distinct windows for repeated expected encounters. Broad background
  checks retain one Pc at the detected geometric minimum.
- Finite cadence can miss unbracketed minima. The short-encounter Gaussian
  model assumes independent object uncertainty and applies at the chosen
  encounter epochs. The implementation does not certify continuous-time
  maximum Pc, time-integrated risk, slow encounters, catalog coverage or
  perturbed mission dynamics. Independent replay checks geometric minima
  under the shared physical assumptions.

The [reference decision note](REFERENCE_DECISIONS.md) gives the printed
and implemented g15 and g19 equations with examples, plus recommended
g21 and f7 resolutions. These four conventions remain unchanged.

## Acceptance and reproduction

The multievent fixture has early and late fixed crossings and a
controlled–controlled crossing. Neither single-burn SC-1 option passes
both fixed screens. The two-burn plan clears both, with separate g11 and
g22 deadlines. SC-2's nominal option passes local checks and fails the
controlled event at 376.491 m. With SC-2's burn, the miss is 614.670 m,
above the 440 m floor. Reassigning the second SC-1 burn to the early event
fails g11. Removing the late telemetry opportunity fails g22.

| Instance | Optimal candidate IDs | Cost |
| --- | --- | ---: |
| example-finite-fleet.json | (2, 2) | 0.23172683195696198 |
| example-shared-fuel-fleet.json | (2, 2) | 0.2417268319573345 |
| example-coordinated-multievent.json | (3, 1) | -2.4241493538479957 |

Enumeration, branch-and-bound and the independent binary reference agree
for the examples. The MILP tests the combinatorial model on exported
orbital evidence. It does not independently generate orbital evidence.
The 2 s acceptance cadence and a 1 s rerun gave identical selected IDs
and objective. All eight background and event
geometric checks passed in the selected result. The early and late
event misses were 120.565 and 120.566 m. Their g11 margins were 137.501
and 137.504 s. The final new test suite adds six cases to the 88 inherited
tests.

The exports use schema version 2 to signal event-timing and probability-epoch
evidence. The CLI and binary oracle still accept version 1. The change
prevents older CLI readers from silently rerunning an event-bearing
instance without applying its timing and risk contract.

From the isolated checkout's optimization directory, use Python 3.12 and
the project dependencies:

- python -B -m pytest -q -p no:cacheprovider
- python -B run_experiment.py --coordinated-multievent --export-instance --output reproduced-multievent.json
- python -B run_experiment.py --fleet-config example-finite-fleet.json --export-instance --output reproduced-fleet.json
- python -B run_experiment.py --fleet-config example-shared-fuel-fleet.json --export-instance --output reproduced-shared.json
- python -B -m validation.binary_reference reproduced-multievent.json
- python -B -m validation.binary_reference reproduced-fleet.json
- python -B -m validation.binary_reference reproduced-shared.json

## Baseline freeze and QUBO equivalence

The project can freeze the executable synthetic scope and checked-in
instances. A later adoption of a proposed reference change needs an explicit
model revision and regenerated instances. This freeze does not establish
operational qualification or final utility weight justification.

Exact plan-level equivalence requires exactly-one selection from each
locally admissible group, all exported incompatible pairs, and the
exported local/pair costs. The optional shared fuel limit requires exact
integer/rational units or a quantization proof preserving feasible
classifications. Hard penalties must dominate any gain from an invalid
assignment, including gain from negative cost terms. Preserve objective
ties or define a separate decoding rule. Finite coefficient precision
must preserve feasibility and ordering for the target instance. A new
coupled term or shared resource outside the exported decomposition
changes the equivalence problem.
