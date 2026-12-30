# QAOA research roadmap

## Required baseline

1. Load the three Q0 and three adaptive artifacts, verify basis energies and offsets, and implement an independent decoder with tests for non-palindromic count strings, invalid encodings, decomposition, infeasible and resolved outputs.
2. Implement standard X-mixer QAOA at p=1 on the shared-fuel Q0 artifact. Use a diagonal cost layer and statevector reference, then compare an independent small numerical grid over the two angles. Verify gate sign and half-angle conventions against exact basis phases.
3. Add parameter optimization and shot sampling with explicit seeds, budgets and repeat counts. Keep optimizing expected penalized energy separate from reporting the best independently feasible original score.
4. Compare Q0 and adaptive on identical original problems, matching budgets and including preprocessing and decoding. Report raw feasibility, exact optimum-hit rate, best feasible score gap, confidence intervals, and transpiled depth, coupler count and two-qubit depth for named connectivity targets.
5. Compare against the provided exact and heuristic classical references with matched data and documented effort. Treat all reference optima as held-out validation labels.

## Optional research tracks

- Test one-hot XY and wall-preserving moves as separate variants. Establish invariance and connectivity of the legal encoding subspace before removing any encoding penalty. Global fuel, pair constraints and product consistency need separate proofs.
- Compare random initialization, feasible basis or W-state preparation, and classical warm starts. Track preparation, optimizer and circuit overhead. Reserve multi-angle and layerwise transfer for separately recorded experiments.
- Sweep p, shots, instance size, topology, precision and normalization with reproducible seeds. Include the shared-fuel narrow score gap and measure finite-shot distinguishability independently from coefficient casting.
- For a future physical Ising machine, first record coefficient resolution, connectivity, scaling and calibration. Re-check valid-state separation after mapping and compare measured outcomes with the same quantized software model.

Start with the [onboarding acceptance checks](QAOA_GETTING_STARTED.md) and [frozen benchmark evidence](RESEARCH_INDEX.md). Treat scaling and mixer performance as hypotheses for the junior to test.
