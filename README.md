# Q-LEO Guard

Q-LEO Guard studies coordinated satellite maneuver selection. The research pipeline takes a finite catalog of candidate plans and compares a classical optimizer with exact binary encodings suitable for later quantum optimization experiments.

## Start here

- [QAOA Getting Started](QAOA_GETTING_STARTED.md) gives environment setup, real artifact examples, decoding and acceptance commands.
- [QAOA Research Roadmap](QAOA_RESEARCH_ROADMAP.md) defines the first implementation milestone and follow-up experiments.
- [Research and benchmark index](RESEARCH_INDEX.md) tracks lineage, data and limitations.
- [Orbital platform README](PLATFORM_README.md) documents the inherited visualization and simulation application. Active platform development uses its own checkout.

## Architecture and status

| Layer | Role | Status |
|---|---|---|
| Orbital and event model | Generate plan and conjunction evidence, including multi-event scenarios | Implemented synthetic research baseline |
| Classical selection | Choose one plan per spacecraft subject to local, pairwise and shared fuel constraints. Rank with exact finite choices and the frozen score conventions | Validated reference |
| Q0 | Translate local and pair costs and constraint gates into an exact rational one-hot QUBO and Ising Hamiltonian | Validated reference |
| Adaptive compiler | Presolve, gauge-compress, split independent components, and compare wall, one-hot and mixed layouts | Validated on bounded cases |
| QAOA | Consume the exact artifacts and compare algorithmic behavior | Developer implementation pending |

The frozen examples retain their original spacecraft and plan IDs. Q0 reproduced 136 basis states. Adaptive compilation reduced the shared-fuel example from six bits and 15 ZZ terms to four bits and four ZZ terms. The final campaign ran 142 regression tests. Large dense cases were not certified optimal and larger fuel cases can exceed the tuple budget. These results characterize software and logical resources. [Final validation report](optimization/qubo/FINAL_VALIDATION.md)

## Branch navigation

| Ref | Purpose |
|---|---|
| `main` | Existing upstream integration branch |
| `orbital-platform` | Alias for the committed platform snapshot. Local development keeps its existing `feature/orbital-platform` branch and working changes. |
| `classical-baseline` | Frozen classical commit `912a238` |
| `qubo-baseline` | Scientific Q0 reference `d8b46d7` |
| `qubo-optimized` | Validated adaptive compiler and benchmark snapshot `8d32167` |
| `qaoa-development` | Developer handoff and future algorithm work, built from `8d32167` |

The original local research checkouts retain their historical branch names. The handoff checkout contains the reference aliases and annotated `milestone/*` tags. See the index for exact ancestry.

## Reproduce and contribute

Use the pinned Python 3.12 environment in the onboarding guide. From `optimization/`, run:

```text
python -B -m pytest -q -p no:cacheprovider
python -B -m qubo.qiskit_smoke
python -B -m qubo validate example-shared-fuel-fleet.json --artifact qubo/examples/shared-fuel-fleet.qubo.json
python -B -m qubo.study example-shared-fuel-fleet.json --order --output adaptive.json
```

Develop QAOA in topic branches off `qaoa-development`. Record source artifact digests, package versions, simulator targets, seeds, and budgets with result changes. Treat reference optima as validation-only. Include exact basis-energy, decoding, and feasible-set checks for any change to the artifact contract. Keep credentials, local environments, caches, and generated exploratory output outside commits.
