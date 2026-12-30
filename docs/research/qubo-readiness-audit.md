# Q-LEO Guard mathematical audit and QUBO readiness

## Executive summary

**GO for exact QUBO formulation of the frozen synthetic baseline.** The original nested repository and all three tracked schema-v2 exports were recovered. Independent enumeration reproduced each unique optimum, and all 94 frozen tests passed. The three exports require only one-hot selection and pairwise coefficients, including the two-spacecraft fuel limit. QUBO implementation remains subject to approval.

## Repository and evidence

- The top-level orbital-platform worktree remains at 9537200cc22569c8d3e5796bd4ed22c54bccc2e5. Its README and ignore rules identify the nested checkout. The December 28 performance-validation logs also report 94 tests under classical-baseline/optimization.
- The authoritative checkout is D:/Q-LEOGaurd/classical-baseline. Its .git is a directory with a separate object database, absent from the parent worktree registry. The nested branch classical-baseline resolves to 912a2384675d3c0ba8df8c3586b9123d230d3045. The nested status was clean before and after validation, including untracked files visible to Git. The parent-repository lookup in the provisional audit could not reach this separate object database.
- The three tracked exports are optimization/example-finite-fleet.json, optimization/example-shared-fuel-fleet.json and optimization/example-coordinated-multievent.json. FINAL_BASELINE.md, REFERENCE_CROSSWALK.md and REFERENCE_DECISIONS.md supply the historical validation and comparison evidence. Baseline, search and orbital benchmark JSON are also tracked.
- The root Q-LEOGuard_Math_Reference_Final.pdf matches the crosswalk SHA-256 (3c4177b4ae3c0610d8a563873750c1d0c963b100c9e34fc8d8a106c31ba5e3b8). the original local weights.pdf matches FINAL_BASELINE.md (aa9b61ddd08059bfe076da1a983d3913f92869e468740850906ab2ac04a77fd4). The printed comparisons below use the frozen crosswalk and transcription for these matching documents.
- From the nested optimization directory, ../../.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider ran with Python 3.12.6 and returned 94 passed in 18.44 s.

## Objective ledger and encoding

The table records the frozen normalized formulas from evaluation/formulation.py::evaluate and the weights from evaluation/objectives.py. The BWM profile is used by the multievent export. Both other exports use only f3. Each denominator is a fixed, positive scale with compatible units. A pairwise extension is valid only when the required statistic is a function of the two chosen plans and fixed inputs.

| Row | Frozen convention and units | Supplied weight numerator / 1111 | Conditional QUBO mapping |
|---|---|---:|---|
| f1 | Negative capped miss distance, −min(d, cap)/distance scale | 0 | Linear against fixed threat, quadratic for a single controlled pair. A minimum over multiple selected pairs requires separate treatment. |
| f2 | (log10(Pc) − log10(Pc limit))/dimensionless scale | 432 | Linear or quadratic for independent fixed-threat or selected-pair terms. Check floors, zero probability and aggregation order. |
| f3 | Propellant kg divided by kg scale. For sequential burns at constant specific impulse, mass used is m₀[1−exp(−ΣΔv/(g₀Isp))]. Exponent is dimensionless. | 168 | Linear after evaluating the whole plan. |
| f4 | Negative capped action lead in seconds divided by time scale. The no-burn score is neutral. | 0 | Linear if the timing anchor is fixed or plan-local. |
| f5 | Sum of squared componentwise mean-element deviations over their scales, with wrapped longitude and an overall dimensionless scale | 84 | Linear with valid plan-local elements and a fixed reference. The synthetic provider evaluates candidate and nominal at one configured post-burn epoch. |
| f6 | Sum of squared positive secondary buffer deficits in m² divided by squared distance scale | 252 | Linear for fixed threats, quadratic for additive controlled pair terms. Audit encounter windows, aggregation and pair counting. |
| f7 | Integral of demand over the union of preparation, burn and recovery intervals, divided by time scale for dimensionless demand | 72 | Linear for spacecraft-specific downtime. Fleet union or shared demand may require auxiliaries. Verify horizon clipping and overlap handling. |
| f8 | Time-average squared normalized formation deviation | 0 | Quadratic for an independently evaluated pair. Group geometry may require higher-order terms. |
| f9 | Burn count over count scale plus direction change in radians over angle scale | 40 | Linear after evaluating all burns in each plan. |
| f10 | Sum of squared offsets to preferred windows in s² divided by squared time scale. The implementation gives neutral cost without preferences. | 63 | Linear if windows are exogenous. The frozen score uses zero when preferences are absent. |
| f11 | Integrated expected impacts over an expected-impact scale | 0 | Linear for a prescribed environment and plan-dependent exposure. |

For minimization, a benefit must enter with the correct sign or a documented equivalent transformation. Zero-weight terms contribute zero to ranking. Gates using the same physical quantities still apply. Fixed affine normalization commutes with precomputation if its offset and scaling are accounted for at the same aggregation level. A fixed instance-wide normalization may depend on all candidates during preprocessing. A normalizer that varies with the selected assignment generally cannot be absorbed into independent plan costs.

## Constraint ledger and encoding

All populated hard residuals in the frozen expanded evaluator must be nonpositive. An empty row passes. NaN residuals raise an error and positive infinity rejects. The expanded fleet path governs these exports. The legacy single-burn path has a different scope.

| Group | Frozen rule | Conditional encoding |
|---|---|---|
| g1 | Primary separation and hard-body floor | Filter fixed-threat failures or penalize incompatible controlled pairs. |
| g2 | Primary probability limit | Same, with the exact Pc and applicability rules. Legacy probability is diagnostic. |
| g3 | Secondary distance and probability | Same per threat and encounter window. Verify coverage of repeated encounter minima. |
| g4 | Available propellant | Filter using sequential plan fuel. |
| g5 | Remaining reserve | Filter. |
| g6 | Spacecraft total Δv budget | Filter using the sum of burn magnitudes. |
| g7 | Maximum full-thrust burn duration | Filter for each burn. |
| g8 | Direction envelope and slew | Filter across successive burns and fixed attitude events. |
| g9 | Minimum firing duration | Filter active burns. |
| g10 | Duty and cooldown | Filter local interval conflicts. A fleet capacity greater than one generally needs a cumulative encoding. |
| g11 | Completion before earlier nominal/refined primary TCA less lead | Filter when plan-local, otherwise evaluate with both selected trajectories. |
| g12 | Whole burn contained in an allowed window | Filter. Boundary and adjacent-window conventions matter. |
| g13 | Upload pass availability and lead | Filter for fixed passes. Shared pass capacity needs a fleet gate. |
| g14 | Approval and review before upload | Filter under an exogenous approval schedule. |
| g15 | Cumulative burn/slew energy against available battery margin | Filter if spacecraft-local. State-dependent power can still be evaluated over a complete local plan. Shared power needs its own model. |
| g16 | Heating and cooling recurrence | Filter using the complete burn sequence and fixed initial state. |
| g17 | Peak acceleration at minimum remaining mass | Filter. |
| g18 | Post-impulse osculating apsides | Filter with the same altitude convention. |
| g19 | Command cooldown including fixed events | Filter local conflicts. Capacity-one shared interval conflicts can be pairwise. Cumulative or schedule-dependent constraints may require auxiliaries. |
| g20 | Minimum formation distance | Filter for fixed partners, quadratic forbid for controlled pairs. |
| g21 | Orbit-data quality using covariance and age | Filter if local. Frozen code in `optimization/evaluation/formulation.py` returns residuals max(σ)+k_age·age−σ_max and −age. The first has length units and the second time units. |
| g22 | Verification and correction opportunity before nominal TCA | Filter with exogenous telemetry windows. |
| g23 | Disposal flag and fuel estimate | Filter local eligibility. Use a coupled formulation if the frozen rule depends on a shared budget. |

The evaluator also includes burn-count and impulse-approximation checks outside the numbered groups. An empty residual list may represent inapplicability. Missing required data must be distinguished from a genuine empty set before encoding.

## Classical correctness and unresolved conventions

With finite candidate sets, exactly one plan per craft, and deterministic score and feasibility evaluation, enumeration is an exact oracle over the Cartesian product. An explicit no-burn plan occupies an ordinary slot and must pass applicable safety and data gates. A multi-burn plan occupies one slot after all burns have been evaluated together. A restricted or interrupted search must distinguish an empty feasible set from the absence of a discovered incumbent. A tie-breaking rule can order returned plans, while equivalence testing should retain the full optimum set under a declared tie tolerance.

The frozen fleet search sums complete local plan scores and optional controlled-pair costs. A branch-and-bound lower bound given by minimum remaining local scores is admissible because the omitted pair-buffer cost is nonnegative. The fleet cap is additive in plan fuel but feasibility depends on the combined assignment. A truncated search reports its certification state. The exports include reference alternatives, which are top-k records and need not contain the complete optimizer set.

| Issue | Frozen convention and disposition |
|---|---|
| f5 | Resolved and tested for synthetic Kepler motion. Kepler mean equinoctial elements (a,h,k,p,q,lambda) for each candidate and nominal are evaluated at a common post-burn epoch. Longitude difference is wrapped to [-pi, pi). Component scales are applied before the sum of squares. The evaluator also accepts supplied differences. Positive weight with missing data raises an error. Perturbed mean-element determination is a physical-model extension. |
| f7 | Documented approximation. Integrate demand over merged preparation, burn and recovery intervals, truncating each at the scenario epoch on the left and leaving the recovery end intact. The printed geometry horizon starts at the first burn and ends at t_f. The frozen example with an outage from 80 to 140 s and t_f=125 s gives 60 demand-seconds, versus 25 over the printed geometry horizon. Preserve the local cost. |
| g15 | Documented executable correction. The positive consumption term enters with a plus sign in the residual against a no-plan battery forecast. With reserve 100 J, available 110 J and expenditure 30 J, the frozen residual is +20 J while the printed sign gives -40 J. This does not model charging or eclipse. |
| g19 | Documented convention. Same-spacecraft end-to-start cooldown applies to existing and generated commands. The printed start-to-start and duration-plus-separation equations can differ by one burn duration. A shared event burn remains one physical command. Fleet-shared command capacity is outside the baseline. |
| g21 | Documented approximation. Use positive-definite input position covariances and age at first burn, or at scenario epoch for no burn. The reference discusses TCA covariance and age at latest allowed burn. A change would alter candidate eligibility and require new exports. |
| f8 / f10 | BWM prose includes f8 but the comparison and result tables exclude it. f10's printed 0.05 differs from ordinary rounding of 63/1111 to 0.06. The executable follows the comparison vectors. |

The frozen crosswalk also identifies a midpoint RTN orientation versus the reference's start-time label, g10 occupied duration versus start-time membership, g6 per-plan versus per-event limits, g12 single-interval containment versus union, and an apparent squared-speed notation in the f11 impact integrand. Implement the frozen semantics. Altering them is a model revision.

Physical limits include midpoint impulses, two-body propagation, finite encounter bracketing, independent Gaussian encounter uncertainty, supplied catalog coverage and synthetic operational inputs. Explicit windows evaluate modeled Pc at detected minima and impulse-boundary cusps as well as the geometric minimum, while background windows retain the geometric-minimum Pc. None of these findings establishes operational safety.

## BWM verification

The supplied integers sum to 1111, so the vector is nonnegative and sums to one. The reported deviation is about 0.0648065. Weight ordering by decreasing value is f2, f6, f3, f5, f7, f10, f9. Under the **linear BWM** interpretation, for best B, worst W and pairwise comparison inputs a, solve

$$\min_{w,\xi}\ \xi,\quad
|w_B-a_{Bj}w_j|\le\xi,\quad |w_j-a_{jW}w_W|\le\xi,\quad
\sum_jw_j=1,\quad w_j\ge0,\quad \xi\ge0.$$

Use the order (f2,f6,f3,f5,f7,f10,f9), best-to-others (1,2,3,6,7,8,9), and others-to-worst (9,8,6,3,2,1,1). Substitution in units of 1/1111 gives signed comparison residuals (0,-72,-72,-72,-72,-72,72) and (72,-68,-72,-36,-8,23,0). All satisfy the claimed deviation.

The f3 inequalities imply 6w_W - xi <= w_f3 <= (w_B + xi)/3. Combining with w_B <= 9w_W + xi gives w_W <= 5xi/9 and w_B <= 6xi. For the other five weights, w_j <= 7xi/a_Bj. Their upper bounds plus those for best and worst sum to (6+5/9+7(1/2+1/3+1/6+1/7+1/8))xi = (1111/72)xi. Since the weights sum to one, xi >= 72/1111. The supplied feasible vector attains this bound and saturates every individual upper bound, proving uniqueness. An independently assembled SciPy linear program with 28 signed deviations, one equality and nonnegative bounds reproduced all seven rational weights and 72/1111. In implementation order f1 through f11 the numerators are (0,432,168,0,84,252,72,0,40,63,0). No BWM decision blocks encoding the frozen profile.

## Exact representation and penalty derivations

For spacecraft i, let xᵢₚ select plan p, and let nᵢ be its retained plan count. After exact unary feasibility filtering, suppose the score decomposes as

$$F(x)=c+\sum_{ip}a_{ip}x_{ip}+\sum_{i<j,p,q}b_{ip,jq}x_{ip}x_{jq}.$$

Add \(A_i(\sum_p x_{ip}-1)^2\) for one-hot selection and \(B_{ip,jq}x_{ip}x_{jq}\) for forbidden pairs. Each incurs at least its coefficient when violated. One-hot expands to a constant Aᵢ, diagonal terms −Aᵢ and within-group pair coefficients 2Aᵢ.

For a verified exact integer resource lattice with units h, let r be integer usage and R the integer cap. Encode \(C(\sum r_{ip}x_{ip}+s-R)^2\), with integer slack s spanning all required nonnegative differences using bounded binary bits. Minimum nonzero squared residual is one in lattice units. If inputs are real or compared using floating-point tolerances, establish an exact threshold-preserving integer conversion or encode the actual finite forbidden combinations. Arbitrary rounding can flip a feasibility boundary. Pair conflicts alone cannot encode three selected loads of 1 each under a cap of 2 when every pair is allowed.

For arbitrary finite score and feasibility tables, an assignment indicator is the product of the bits for that assignment. On the one-hot domain exactly one such product equals one. Incorporate its score and a hard infeasibility cost, then reduce products with auxiliaries. For binary a,b,z the penalty \(ab-2az-2bz+3z\) is zero exactly when z=ab, and at least one otherwise. This follows by considering a=b=0, exactly one input equal to one, and a=b=1, which yield penalties 3z, z, and 1−z respectively. Successive product reductions establish finite representability and may require exponential table construction. For exact reproduction outside the optimal set, require correct conditional minimum over auxiliaries for **every** valid assignment.

Let L bound the unpenalized polynomial from below over **all** binary strings, including malformed one-hot states and inconsistent auxiliary values. One valid L is the constant plus all negative monomial coefficients. Summing positive coefficients instead yields an upper bound U. With an independently verified feasible incumbent score U_f, nonnegative penalties and a positive minimum violation δⱼ for each gate, coefficients satisfying λⱼδⱼ > U_f−L suffice to exclude all violating strings, provided every invalid string violates some gate. The proof compares its energy lower bound L+λⱼδⱼ to the feasible incumbent. U can replace U_f when feasibility is independently known. Use gate-specific bounds where established, and verify post-serialization precision. A common positive energy rescaling preserves ordering and feasibility dominance in exact arithmetic. Large penalty-to-score ratios can reduce resolvable objective gaps and affect QAOA parameter conditioning. No performance conclusion follows from this bound.

## Encoding, qubit estimates and instances

| Encoding | Decision qubits | Interactions, auxiliaries and mixer |
|---|---:|---|
| One-hot | Σnᵢ | Σnᵢ(nᵢ−1)/2 within-group potential edges, up to Σᵢ<ⱼ nᵢnⱼ cross-group edges. Local and pair tables require no auxiliaries. An XY mixer initialized with one excitation per group preserves selection, while pair and resource gates still require treatment. |
| Compact binary | Σceil(log₂ nᵢ) | Reject unused codes. Arbitrary local and pair lookup functions can require degree above two and auxiliary reductions. An unconstrained bit-flip mixer can visit unused labels. |
| Domain wall | Σ(nᵢ−1) | Use ordered threshold bits and neighbor monotonicity penalties. Label indicators are differences of consecutive bits with fixed endpoints, so generic pair tables are quadratic, possibly dense across groups. Indicator differences can amplify or cancel coefficients. A wall-preserving mixer requires controlled moves. |
| Feasible-assignment one-hot | Number of feasible joint assignments | Encodes energy directly and requires upfront feasible enumeration. Useful as a tiny oracle, with exponential worst-case size. |

Recommend plan one-hot for the first equivalence experiments because each bit has a direct plan meaning and local and pair tables retain their natural degree. Domain wall is a useful follow-up when selection cliques dominate. Compare compiled two-qubit gate counts, routing and depth on the same normalized instances. Each distinct quadratic coupling can generate one logical ZZ interaction per standard cost layer. Realized QAOA performance requires benchmarks.

For N decision and auxiliary bits the matrix is N by N, with 2^N strings. The full classical product has the product of the retained group sizes as its number of choices after unary filtering. The recovered examples are small enough to enumerate every binary string and use as exact statevector checks.

| Schema-v2 export | Craft | Raw to local feasible counts | Raw to filtered combinations | Joint feasible | Unique optimum IDs and exported cost | Bits, auxiliaries, matrix, binary strings |
|---|---:|---|---|---:|---|---|
| example-finite-fleet.json | 2 | (4,4) to (3,3) | 16 to 9 | 9 | (2,2), 0.23172683195696198 | 6, 0, 6 by 6, 64 |
| example-shared-fuel-fleet.json | 2 | (4,4) to (3,3) | 16 to 9 | 5 | (2,2), 0.2417268319573345 | 6, 0, 6 by 6, 64 |
| example-coordinated-multievent.json | 2 | (4,2) to (1,2) | 8 to 2 | 1 | (3,1), -2.4241493538479957 | 3, 0, 3 by 3, 8 |

Independent enumeration used Python's JSON parser with Fraction for decimal coefficients, checked all stored local feasibility flags against residual signs and all pair flags against distance, probability and event timing residuals. It then formed the Cartesian product in spacecraft order, added local scores and the relevant pair costs and applied the cap. The local weighted-contribution sums agreed with exported scores within 1.05e-16. Exact decimal addition yields 0.24172683195733452 for the shared optimum, consistent with executable floating-point summation. This check verifies exported evidence and combinatorics. The frozen tests additionally check orbital evaluation, independent geometric replay, multi-burn behavior, event assignments, repeated minima, near-boundary risk, and combinations that violate feasibility.

For reproduction, load each example as above, filter rows whose residuals are all nonpositive, and index pair rows by (first, first_candidate, second, second_candidate). Require one row for every filtered plan pair across distinct spacecraft. Test all nonpositive residuals including timing values per actor, interpreting serialized "inf" as positive infinity. For each complete tuple, reject if any selected pair fails or summed fuel exceeds the cap. Rank the survivors by sum of local score and selected pair preference_cost, using candidate IDs for deterministic ordering of exact ties.

- Finite fleet has no nonzero pair preferences or forbidden pairs after filtering. Its next cost is 0.3475633992731185. Four assignments tie there. Its six within-group edges are sufficient.
- Shared fleet has nine nonzero pair preferences, independent of the 0.35 kg cap. The exclusions are (1,1), (1,3), (3,1), (3,3). All exceed the cap by at least 0.1133999665891224 kg. Tabulate these failures once. The six within-group and nine cross-group edges form a complete graph on six bits. The optimality gap is about 0.115836567315784, but some nonoptimal costs are separated by about 3.73e-13. Do not collapse such distinctions with coarse rounding.
- Multievent retains SC-1 plan 3 and SC-2 plans 0 and 1. The pair (3,0) fails. There are two quadratic edges with singleton groups kept explicit. The paired hard check preserves the controlled conjunction and event timing. The positive-weight f5 and other BWM terms are all local. The singleton can be fixed in an optional presolve.
- No export contains a higher-order objective. None is an adequate performance benchmark by size alone. Keep regression cases for no-burn optima, infeasibility and ties, and add an exported three-craft fuel fixture before validating a generic capacity transformation.

## Proposed solver interface and acceptance

Use a versioned instance format with source commit and instance identifiers, an ordered bit list, spacecraft and plan IDs including the no-burn mapping, one-hot groups, and explicit auxiliary meanings and domains. Store an upper triangular matrix with energy \(E(x)=e_0+\sum_iQ_{ii}x_i+\sum_{i<j}Q_{ij}x_ix_j\), one coefficient per pair, and declare absent entries zero. Record the coefficient precision, constant offset, positive score scale, objective weights and units, normalization constants, penalty coefficients and certificates, feasibility inputs and tolerances, and reference optimal assignments and scores. Use \(x_i=(1-Z_i)/2\) with explicit endianness for independent Ising verification. Carry canonical infeasible status when feasibility is known.

For each tiny regression, independently enumerate classical assignments and binary strings. Verify encoding and decoding in both directions, equality to the classical score up to declared positive scale and offset for every feasible decoded assignment after minimizing over auxiliaries, complete optimum set equality within the declared comparison convention, and strict separation of infeasible energies when feasible assignments exist. Check exact gate zero sets, sign and tolerance boundaries, matrix reconstruction and the Ising spectrum under the bit mapping. An infeasible instance must report infeasibility even though its unconstrained polynomial has a minimum. Test solver success rate and energy approximation separately from these equivalence gates.

## Frozen residual equations and source trace

For the following ledger, an indexed test applies to every supplied entity or burn. The local source is `optimization/evaluation/formulation.py::evaluate`. The fleet adapter is `optimization/scenarios/fleet_research.py::run_fleet_experiment`. The reference comparison by equation and numbered row is in `optimization/REFERENCE_CROSSWALK.md` in the same nested checkout. All rows are hard at the applicable scope. Soft limits are separate positive-part squared costs. They do not relax any row.

| Group | Executable residuals, each required ≤0 |
|---|---|
| g1 | max(d_safe, HBR) − d_primary. |
| g2 | Pc_primary − Pc_max. |
| g3 | max(d_safe,secondary, HBR_j) − d_j and Pc_j − Pc_max,secondary. |
| g4 | Fuel used − available fuel. |
| g5 | Fuel used + reserve − available fuel. |
| g6 | Total scalar Δv − Δv_max, per complete local plan. |
| g7 | Duration τ_j − τ_max, with τ_j = (m_before − m_after)g₀Isp/T_max. |
| g8 | Supplied direction margin and θ_j/ω_slew + t_settle − slew gap. The first gap follows the earliest approved upload completion including latency. Later gaps start at the preceding burn end. |
| g9 | Minimum firing Δv − Δv_j. |
| g10 | End_j + cooldown − start_(j+1), and max rolling occupied time over window W − allowed duty time. Occupied time is the intersection length with the union of existing and candidate burn intervals. |
| g11 | Epoch − first start, plus last burn end + minimum lead − min(nominal TCA, refined geometric TCA) for legacy timing within the expanded evaluator. With explicit events use last assigned burn end and min(actor deadline, nominal event TCA, event geometric TCA). |
| g12 | min over allowed windows [max(window start − burn start, burn end − window end)]. An empty minimum is +∞. |
| g13 | Latest fitting upload start + upload duration + latency − burn start. No fitting upload rejects. |
| g14 | 1−authorized and max(epoch, submission + review duration) − upload start. |
| g15 | Battery reserve + cumulative modeled burn and slew energy through j − no-plan battery forecast at j. |
| g16 | Temperature after heating − maximum temperature. Before subsequent burns, cool exponentially toward environmental temperature over the preceding gap. Add heating coefficient × burn duration. |
| g17 | Maximum thrust divided by final remaining mass − structural acceleration cap. |
| g18 | Lower-altitude bound minus perigee altitude, apogee altitude minus upper bound, and e−1+10⁻⁹. Unbound trajectories reject. Altitudes use the reference Earth radius. |
| g19 | min(end_i+cooldown−start_j, end_j+cooldown−start_i) for candidate/candidate and candidate/existing same-spacecraft commands. |
| g20 | Minimum required partner distance minus each supplied minimum. Empty for no applicable partners. |
| g21 | max over input position blocks [√λ_max(P_rr)] + k_age·age − σ_max, and −age. Age is first start minus orbit-data epoch, or scenario epoch minus orbit-data epoch for no burn. |
| g22 | First fitting telemetry start + verification + correction − deadline. The legacy deadline is nominal TCA. Explicit events use min(actor deadline, nominal event TCA). No fitting telemetry rejects. |
| g23 | 1−disposal-plan flag, and maneuver fuel + supplied disposal fuel − available fuel. |

Additional local rows enforce burn count and τ_j − ε_imp P_preburn ≤ 0. Explicit events add distance and probability residuals plus g11/g22 timing where burns are assigned. The adapter inserts fixed-event residuals into the local table. Controlled-event residuals go into the pair table from `evaluation/event_schedule.py::ConjunctionEvent.timing` and `evaluation/fleet_encounters.py::screen_pair`. Unburned actors remain subject to geometric and probability checks. The tests exercise every numbered hard gate in `tests/test_formulation.py` and the explicit event contract in `tests/test_final_baseline.py`.

For a local score, use ∑ₖwₖfₖ + soft_cost exactly as exported. Normalized f5 is ∑ⱼ(Δelement_j/component_scale_j)² divided by its overall scale. f6 and f10 divide by the **square** of the configured distance and time scales. f9 uses separate count and angular scales. Formation f8 uses a time mean over the supplied history and f11 integrates impact rate. Both are unavailable without observations. The ledger preserves unavailable f5, f8 and f11 as null when inactive, and the evaluator rejects nonzero weight on an unavailable term. The frozen engine allows nonnegative weight vectors without forcing unit sum. The approved BWM vector sums to one. Neither the instance bounds nor the candidate population are used to normalize these objectives.

## Final one-hot construction

Filter exactly by the frozen local feasibility results, preserve source plan IDs, and return a certified infeasible instance if any group is empty. Use exported spacecraft order and ascending retained candidate ID within each group. Let aᵤ be the local score, bᵤᵥ be the exported pair score, and Iᵤᵥ, Hᵤᵥ be the zero–one flags for frozen pair incompatibility and a two-spacecraft fuel violation. Retain all finite local and pair preferences when computing the energy bound. Absent pair preferences are zero. Set H by the frozen comparison of the two selected fuel values to the exported cap.

For the three exports, use the following upper-triangular convention.

$$
E(x)=e_0+\sum_u Q_{uu}x_u+\sum_{u<v}Q_{uv}x_ux_v,\qquad e_0=\sum_i A_i.
$$

| Entry | Coefficient |
|---|---|
| Diagonal u in group i | aᵤ−Aᵢ |
| Distinct u,v in the same group i | 2Aᵢ |
| Distinct u,v in different groups | bᵤᵥ + BᵤᵥIᵤᵥ + CᵤᵥHᵤᵥ |

In the absence of auxiliary variables, feasibility penalties vanish exactly on valid selections and their energies equal the mathematical exported scores. For all binary strings, L=Σmin(aᵤ,0)+Σmin(bᵤᵥ,0) bounds unpenalized energy from below. Every active gate has unit minimum violation. With the independently verified incumbents, the strict lower bounds for each applicable penalty coefficient are given below. Use the stated approximate thresholds only for reporting. Compute the exact threshold before choosing and serializing a coefficient.

| Export | L | Incumbent minus L |
|---|---:|---:|
| Finite fleet | 0 | ≈0.23172683195696198 |
| Shared fuel | 0 | ≈0.24172683195733452 |
| Coordinated multievent | ≈−3.8337715008706623 | ≈1.4096221470226666 |

For a generic fuel cap, use integer slack only once there is a proven threshold-preserving lattice for the actual frozen comparison. With nonnegative integer usage, slack represents each integer from 0 to R with at most ⌈log₂(R+1)⌉ bits, and no bits when R=0. Alternatively use an enumerated forbidden-tuple table when no compact lattice is available. Use partial forbidden patterns only after certifying that every admissible completion fails. A forbidden pattern of k≥3 selected bits takes at most k−2 product auxiliaries with a chain of quadratic multiplication gates. Patterns of size one or two reduce to filtering or a direct quadratic. This resource bound is per pattern before any shared auxiliary reuse. For auxiliaries, choose consistency penalties using an all-state range bound on the objective and other expanded terms at fixed data bits, so even a nonoptimal feasible selection minimizes at consistent auxiliaries. This is stronger than global optimizer preservation alone.

Preserve source score and fuel numbers through ingestion. Classify cap feasibility with the frozen float comparison before serializing any penalties. For the three two-spacecraft instances, an explicitly specified pair correction can absorb executable summation rounding if bit-for-bit objective reproduction is required. For a given pair, compute its executable score in the source order, then take the exact difference from the mathematical sum of the two local coefficients and the exported pair coefficient. Add that difference to the pair coefficient and recompute bounds. By default use the mathematical sum with a declared score-comparison tolerance and verify the complete reference optimum set and ties. Keep the pair-cost, penalty and any rounding correction separately in the interface metadata. For serialized coefficient errors bounded by ε = |Δe₀|+∑|ΔQᵤᵥ|, any energy difference changes by at most 2ε. Require that this is strictly smaller than the certified invalid–incumbent margin and any strict score separation being claimed. Use exact coefficients or explicit tie checks to preserve degeneracy, since a nonzero error bound alone cannot certify a tie.

## Verdict and next gate

**GO for the exact finite synthetic model.** No mathematical blocker remains for the three recovered exports. The BWM comparisons, score decomposition, feasibility partition and reference optima are established. The generic fleet fuel case needs a certified integer lattice or forbidden-pattern encoding whenever the cap is no longer pairwise. The documented f7, g15, g19 and g21 departures from the printed reference are binding executable conventions for this freeze. Revising them requires a separate model decision.

Carry the equations and interface above into implementation after approval. First verify all binary energies and the Ising mapping on the three recovered exports. Then add the higher-order cap fixture, all-infeasible and degenerate acceptance cases. Defer singleton elimination, domain-wall encoding, constrained mixers, circuit routing and QAOA performance benchmarking until exact equivalence tests are in place.
