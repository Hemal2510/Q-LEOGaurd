# Research and experiment index

| Milestone | Commit | Annotated tag | Evidence |
|---|---|---|---|
| Classical frozen | `912a2384675d3c0ba8df8c3586b9123d230d3045` | `milestone/classical-baseline` | [Classical baseline](optimization/FINAL_BASELINE.md), [reference crosswalk](optimization/REFERENCE_CROSSWALK.md) |
| Q0 | `d8b46d72fdee57469b414a1692bd9ec1dfc272e6` | `milestone/qubo-baseline` | [Implementation and exact checks](optimization/qubo/IMPLEMENTATION_REPORT.md), [Q0 artifacts](optimization/qubo/examples/) |
| Adaptive | `9f95700d24f33dc9bbdfb1a66d888b6dcbfe34d6` | `milestone/qubo-architecture` | [Architecture study](optimization/qubo/ARCHITECTURE_STUDY.md), [adaptive artifacts](optimization/qubo/study-results/) |
| Compiler validation | `8d32167564e5c250e3187806225356f811ce5f41` | `milestone/qubo-final-validation` | [Final validation](optimization/qubo/FINAL_VALIDATION.md), [results and figures](optimization/qubo/validation-results/) |

The [after campaign](optimization/qubo/validation-results/after/) contains the resume log, scalar CSV, environment and generated SVGs. The earlier checkpoint is partial and is retained for comparison. The final records distinguish exhaustive verification, exact min-sum comparison, and budget refusals. The bounded HiGHS runs returned witnesses without proving optimality. The circuit figures are logical rotation counts. The original campaign did not have Qiskit available for transpilation.

Use 142 regression tests and all 136 frozen Q0 binary-state checks as the reference acceptance criteria. The [final report](optimization/qubo/FINAL_VALIDATION.md) gives benchmark runner commands and test budgets, and the [onboarding guide](QAOA_GETTING_STARTED.md) gives SDK and artifact checks.

Earlier design records are available in the [readiness audit](docs/research/qubo-readiness-audit.md) and [advanced architecture review](docs/research/advanced-qubo-architecture-review.md).
