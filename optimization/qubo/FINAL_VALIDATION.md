# Final QUBO validation campaign

**CONDITIONAL GO for simulator-side QAOA development with exact exports.** The frozen examples and bounded synthetic cases pass the exact small-state checks. Retain Q0 as the scientific reference, and keep reduced-precision and large dense resource results separately labeled. Physical execution and transpiled circuit costs remain unverified.

The isolated branch starts at architecture commit `9f95700`. The classical commit is `912a2384675d3c0ba8df8c3586b9123d230d3045`, and Q0 is `d8b46d7`. The benchmark and faster gauge core were committed at `9020e42`. The original 140 tests plus two independent regression tests passed. The three saved Q0 artifacts reproduced all 136 state comparisons.

## How the comparison works

Each candidate represents a complete maneuver choice. One-hot uses a bit per choice. A wall uses the position of a boundary in a shorter bit string. Presolve removes choices that cannot work, a gauge moves the purely local portion of the pair table into local terms, and connected components can be solved separately. Fuel gates always classify the original ordered binary64 sum. Experiments use the same candidate tables for each variant, with separate frozen orbital-derived inputs and seeded algebraic inputs.

The runner includes Q0 and independent presolve, gauge, decomposition, and plain wall ablations. Ordered wall, omitted reference, mixed, the fuel variant, and adaptive are separately labeled configurations. Compare the first group against Q0 for direction and overhead, and use the combined rows to measure the tested configurations. They are not a full factorial interaction study.

Exact validation independently enumerates the original legal plan products through the frozen float comparison under Python 3.12. It then checks all represented binary strings in the bounded cases, global feasible-set and score preservation, auxiliary consistency, and exact Ising equality. The larger uncapped sparse cases use independent exact min-sum variable elimination on the original factors and on the compiled matrix restricted to legal label states. Elimination refuses a bucket with more than 30,000 entries. This sparse check compares certified optimal values and does not enumerate all optimal assignments.

The extended run recorded 250 case–variant rows. Of those, 136 passed exhaustive verification and 36 passed exact min-sum optimal-value comparison. There were 44 explicit unsupported cases, 14 elimination-budget refusals, 14 binary-enumeration-budget refusals, and six rows where the original enumeration budget prevented an optimality comparison. No executed exact check failed. Run conditions were Windows 11, Python 3.12.6, and 22 available logical processors. Seeds were 17 and 41.

The dense 16 × 9 cases exceeded the exact elimination budget. [HiGHS probes](validation-results/dense-milp.json) ran for three seconds per seed, with product linearization and no fuel cap substitution. They timed out with feasible witnesses scored exactly at 65 and 55 for seeds 17 and 41. Exact independent factor lower bounds were −474 and −473. Neither witness is an optimum certificate.

## Measured resources and bottleneck

| Frozen case | Q0 bits / ZZ | Adaptive bits / ZZ | Optimal original candidate IDs |
|---|---|---|---|
| Finite fleet | 6 / 6 | 4 / 2 across two blocks | (2,2) |
| Shared fuel | 6 / 15 | 4 / 4 | (2,2) |
| Coordinated multievent | 3 / 2 | 0 / 0 | (3,1) |

The gauge can choose the same reference more cheaply by scaling a rational table to exact integers and counting equal row differences. Two differences being equal is exactly the condition for a zero residual in the chosen column. The revised code counts those matches for every reference row, keeps the first best reference as before, and constructs only the winning rational transform. Random rational tables were checked against exhaustive reference selection.

The [dense profile](validation-results/dense-profile.txt) records four warm-started measurements per checkout, plus cumulative profiling. In that local run the dense 16 × 9 wall median fell from about 4.19 s to 0.40 s, roughly a 90% decrease. Gauge transform calls in the profiled run fell from 19,440 to 240. These were local measurements with campaign activity on the same host. Treat the factor as indicative rather than as an isolated host latency guarantee. Before and after checkpoints preserve raw repeat timings and Python-tracked peak allocation. Python allocation excludes native solver and SDK memory.

The initial before campaign was interrupted when dense ordering exceeded a practical run budget. Its checkpoint remains available, with 115 completed rows. The resumed after campaign records explicit unsupported rows for ordered and adaptive searches above 60 retained candidates. Compiler measurements include presolve and construction. Profiling separates named functions through cumulative output, but the campaign does not isolate every requested stage in its own timing column. The measured pre- and post-change dense gauge ablation uses identical candidate tables and settings.

## Coefficient precision

The shared-fuel objective contains an exact 372529/10^18 score contrast. The adaptive wall gauge exposes a coupling of that magnitude next to O(1) validity and fuel terms, producing about 9.34e12 dynamic range. Q0 embeds the same small difference within larger entries and has a displayed range near 48.6. A small reported range alone therefore cannot certify ordering precision.

The [precision sweep](validation-results/shared-precision.json) rounds each exact QUBO coefficient to the nearest signed integer multiple of max |Q| divided by (2^(b−1)−1), with ties to even. The constant is irrelevant to this comparison. In both architectures the optimum set remained the same and no invalid state tied the minimum at the tested widths of 8, 12, 16, 24, 32, 40, 48, and 53 bits. Full strict ordering of feasible scores first held at the tested 48-bit setting. At narrower settings some distinct low-priority scores collapsed. This is software quantization evidence for that instance, with no hardware execution or guarantee for other rounding rules. Exact artifacts retain rational entries; apply a common positive scale only when the consumer can also scale the offset and compare in the same units.

## Solvers and circuit resources

Annealing and tabu use identical 250-step budgets per reported run and seed, with random initial bit strings and no optimum-derived seeds. At each step the benchmark checks original feasibility and scores samples by the original objective. For shared fuel, sampled feasibility for annealing was 46.8% and 44.0% under Q0, versus 75.2% and 66.0% under adaptive. Optimum sample rates were 10.4% and 18.4% versus 16.8% and 18.0%. Both runs of both variants reached the optimum. Tabu evaluates more neighbors per step, so compare times as well as steps. Two seeds on tiny problems do not establish solver superiority.

The standard-X circuit resource counter reports logical rotations for depths 1, 2 and 3. Shared fuel has respectively 15/30/45 logical ZZ rotations in Q0 and 4/8/12 in adaptive. The runner includes a deterministic optional Qiskit transpilation path for all-to-all and line connectivity with RX/RZ/CX basis, optimization level 1, seed 17, and a 16-qubit budget. Qiskit was unavailable in the active environment. The dataset marks those measurements unsupported. No physical latency or cost is inferred.

## Reproduce and hand off

From the final checkout's `optimization` directory with Python 3.12:

```text
python -B -m pytest -q -p no:cacheprovider
python -B -m qubo validate example-shared-fuel-fleet.json --artifact qubo/examples/shared-fuel-fleet.qubo.json
python -B -m qubo.benchmark --mode extended --seeds 17 41 --repeats 2 --output qubo/validation-results/reproduction
python -B -m qubo.benchmark_figures qubo/validation-results/reproduction
python -B -m qubo.study example-shared-fuel-fleet.json --order --output adaptive.json
```

Each checkpoint key includes the revision, sampling settings and instance ID. Resume into the same folder with the same run settings. Use separate folders when comparing compiler revisions. The final machine-readable environment, raw rows, CSV and vector plots are under [after](validation-results/after/). Dense profile and precision probes are separate from the ablation dataset. Raw timing includes samples, mean, median, standard deviation and interpolated p90. The two-repeat campaign is intended for comparison and debugging; the p90 is not a stable tail estimate.

Use the versioned [study artifacts](study-results/) and [architecture handoff](ARCHITECTURE_STUDY.md). For Qiskit construct `SparsePauliOp` from the exported single-index Z terms and pairs of indices for ZZ, adding the exported Ising constant times identity. The [Q0 import example](INTERFACE.md) uses the same operator field conventions. Decode sampled bit zero from the right of a single-register count string. Recover fixed plans and combine component samples using the exported bit mappings, then check product consistency and original feasibility. For a zero-bit result return the fixed plans and offset directly. Use the benchmark optimum records solely to validate experiments.

## Freeze conditions and limits

The bounded exact fuel compiler remains the supported route. Fuel cases beyond its tuple budget return diagnostics. A certified integer lattice would need a threshold-equivalence proof for the original floating-point accumulation and a resource comparison including slack and added edges; counters, frontiers and separator-conditioned compilation remain research work. The campaign imposed enumeration and ordering budgets and a MILP timeout. It did not impose per-process operating-system memory limits or collect native allocation peaks. Coefficient sweeps did not optimize penalty scaling or exercise physical Ising hardware.

Freeze the rational interface for simulator-side work with bounded inputs, continue using the Q0 artifacts as the reference, and defer hardware claims until transpilation, energy casting and noise checks can run in a configured target environment. Dense large-instance optimality and broader classical heuristic replication remain open.
