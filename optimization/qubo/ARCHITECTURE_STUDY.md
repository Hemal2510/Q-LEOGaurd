# Exact QUBO architecture study

The isolated branch starts at Q0 commit `d8b46d7`. The study compiler is introduced in `ae9f30a`. Q0 and the classical baseline remain the scientific references.

## What changed

| Variant | Explanation and preservation |
|---|---|
| Q1 | Repeatedly remove plans that have no compatible plan on another spacecraft. A singleton becomes an implied constant. For bounded fuel products, enumerate completions to certify support using the original summation order. Optional strict dominance compares an alternative against all neighbor scores and compatibility. It preserves every optimum and can remove feasible nonoptimal plans. It runs only without a fuel cap. |
| Q2 | Subtract a reference row and column from each pair table, then put those costs into the local terms and offset. Choose the reference that leaves the fewest exact nonzero residuals. Hard tables receive the same transformation after assigning their penalty. Invalid-code bounds are computed after that transformation. |
| Q3 | Build connected components from objective and hard residual scopes and retained higher-order fuel scopes. Export separately indexed sparse blocks. Add the single global offset once when combining every block. Fixed groups have no bits and retain their original plan IDs. |
| Q4–Q6 | A wall encodes a plan by a prefix of ones. Affine differences select one plan at its boundary. An omitted-reference group encodes the reference with all zeros and penalizes multiple ones. Both use one bit for two plans. The mixed preset uses omitted reference for at most two plans and walls elsewhere. Exhaustive ordering is bounded to 128 candidates by default and falls back to bounded adjacent swaps. |
| Q7 | Classify complete fuel tuples with the frozen predicate, then greedily remove a plan from a violating tuple only if no passing completion contains the shorter pattern. Remove covered supersets. A cap with no failure generates no factor. Share prefix products in a DAG when enabled. Empty passing sets are certified infeasible. |
| Q8 | Compile the enabled encoding alternatives and rank by a configurable lexicographic resource criterion. The default minimizes total bits, then quadratic terms. Override the encoding at the CLI. The report records every alternative's score. This is a resource comparison across the enumerated candidates. |

On legal label codes the hard penalty P is one plus the sum of absolute original local and pair scores, which bounds their full legal-code score range. A consistent auxiliary evaluates the indicated fuel product. Restoring **all** inconsistent products can increase fuel-indicator energy by at most P times the number of higher-order patterns. Their common consistency weight exceeds that bound. Illegal code states may have negative transformed gates, so compute a sign-sum interval [L,U] over the entire transformed polynomial before validity terms. The validity weight U−L+1 makes any illegal code strictly worse than every feasible consistent state. All computations use rational coefficients. The exports include separate QUBO and Ising binary64 casting error bounds. Arithmetic, shot and hardware errors are outside those bounds.

## Frozen comparison

| Case | Raw plans → retained | Q0 bits / ZZ | Adaptive bits / aux / Z / ZZ | Independent blocks (largest bits) | Reduction in bits / ZZ |
|---|---|---|---|---|---|
| [Finite](study-results/finite-fleet.json) | 8 → 6 | 6 / 6 | 4 / 0 / 4 / 2 | 2 (2) | 33.3% / 66.7% |
| [Shared fuel](study-results/shared-fuel-fleet.json) | 8 → 6 | 6 / 15 | 4 / 0 / 4 / 4 | 1 (4) | 33.3% / 73.3% |
| [Multievent](study-results/coordinated-multievent.json) | 6 → 2 | 3 / 2 | 0 / 0 / 0 / 0 | 0 (0) | 100% / 100% |

The shared-fuel ID-ordered wall had six ZZ terms before ordering. The ordered matrix retains the exact 372529/10^18 contrast. The smaller interaction graph exposes a wide dynamic range, about 9.34e12, compared with about 48.6 in Q0. The finite and shared adaptive upper-triangle matrix densities are 60% and 80%. Their resource fields also record coefficient range ratios and casting bounds. Multievent reduces to plans (3,1) through forced feasibility. Finite decomposes into two independent choices. None of these reductions relies on a stored optimum.

The 117 inherited tests and 23 study tests passed in a combined run. Q0 separately reproduced the saved certificates and all 136 binary-state comparisons. Study tests enumerate original plan tuples and all encoded states on small cases, comparing exact feasible energies, original IDs, Ising energies, serialized coefficients, auxiliary consistency, ties, rejection at the binary64 cap boundary, and infeasibility. The adaptive compiler reports a resource choice. No circuit or approximate quantum solver was run.

## Synthetic measurements

These algebraic compiler cases use seed 17 and signed integer interaction tables. They are separate from orbit-generated examples. Times are illustrative single local runs in milliseconds and include presolve and construction, excluding export. Q0 uses its certified global objective bound to avoid exhaustive enumeration in this timing comparison.

| Spacecraft × plans / graph | Q0 bits / ZZ | Wall bits / ZZ | Blocks | Q0 ms | Wall ms |
|---|---|---|---:|---:|---:|
| 2 × 2 independent | 4 / 2 | 2 / 0 | 2 | 0.11 | 0.20 |
| 4 × 3 chain | 12 / 37 | 8 / 15 | 1 | 0.33 | 1.94 |
| 8 × 5 clusters | 40 / 344 | 32 / 200 | 2 | 2.56 | 63.54 |
| 8 × 5 bridged | 40 / 369 | 32 / 215 | 1 | 2.80 | 73.80 |
| 16 × 9 dense | 144 / 9222 | 128 / 7226 | 1 | 44.47 | 2616.15 |

The dense case saves 11.1% of logical bits and 21.6% of ZZ terms. Reference search over all row/column choices increases compile time. Synthetic large-case evidence is a certified penalty construction and measured compilation result. Independent large optimality oracle runs, repeated timing, separate presolve timings and peak-memory profiling remain outstanding.

## Solver interface and reproduction

Run from `optimization`.

```text
python -B -m pytest -q -p no:cacheprovider
python -B -m qubo validate example-shared-fuel-fleet.json --artifact qubo/examples/shared-fuel-fleet.qubo.json
python -B -m qubo.study example-shared-fuel-fleet.json --encoding wall --no-reduce
python -B -m qubo.study example-shared-fuel-fleet.json --order --output adaptive.json
python -B -m qubo.study --synthetic 8 5 bridged --encoding wall
```

Schema `q-leoguard.architecture` version 1 is separate from the Q0 format. It includes an exact upper-triangular matrix, rational Z/ZZ coefficients and offsets, ordered original plan IDs and bit indices, group encodings, affine product definitions, reductions, resource measures and certificates. Component matrices use local bit indices mapped by `global_bits`. The global constant is carried only by the full matrix. Use each component independently and reconstruct by writing its sample into the global indices. Recover plans by reading the unique one for one-hot, the prefix length for wall, or the explicit selection with all-zero reference for omitted-reference. Fixed groups always contribute their sole listed plan. Auxiliaries must equal the product of the exported affine terms. First reject invalid encodings and inconsistent products, then verify original feasibility. In standard Qiskit single-register counts bit zero is rightmost. A resolved artifact has no bits, and its offset is the certified fixed-plan objective. An infeasible artifact has no operator.

The X mixer can consume the full penalized matrix. XY mixing requires a one-excitation initial state for each one-hot group and uses exchanges along a connected graph. A wall mixer must move the wall within the monotone space. Mixed mixers may compose these group-preserving operations with single-bit rotations. Keep hard and product penalties unless a downstream invariance proof covers them. This study always exports the full penalties. Q0 handoff instructions describe the operator import convention.

## Remaining work

Fuel improvements still require the bounded original tuple scan, with an explicit diagnostic beyond its budget. The study does not implement certified lattice slack, counters or fuel frontiers. Separator-conditioned compilation, arbitrary per-group encoding overrides, independent direct minimization of nontrivial unary blocks, reusable large-instance oracle integrations, and compiled circuit comparisons also remain open. Component detection alone does not certify individual solution feasibility on larger instances. Generic compact binary and a QAOA solver are outside this implementation. The study establishes exact small-instance equivalence and resource trade-offs, without a quantum performance finding.
