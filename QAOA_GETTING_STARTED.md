# QAOA getting started

The classical optimizer assigns each spacecraft one candidate plan. A plan may be a no-burn choice or contain several maneuvers. Local screens remove invalid choices, pair screens reject unsafe combinations, and a shared fuel cap can eliminate otherwise compatible tuples. The classical score is the sum of local scores and pair preferences, with lower values preferred. QUBO writes that constrained choice as a quadratic energy over binary variables. Penalties separate invalid states from the feasible optimum. The Ising conversion uses xᵢ=(1−Zᵢ)/2 and preserves the identity offset.

## Install in an isolated environment

Use CPython 3.12 on 64-bit Windows or Linux. The [pinned SDK and reference-test packages](requirements-qaoa.txt) target [Qiskit 2.2.3](https://pypi.org/project/qiskit/2.2.3/) and [Qiskit Aer 0.17.2](https://pypi.org/project/qiskit-aer/0.17.2/). Run from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-qaoa.txt
python -m pip check
Set-Location optimization
python -B -m qubo.qiskit_smoke
python -B -m pytest -q -p no:cacheprovider
```

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-qaoa.txt
python -m pip check
cd optimization
python -B -m qubo.qiskit_smoke
python -B -m pytest -q -p no:cacheprovider
```

The smoke test imports both SDK packages and uses Qiskit statevectors to compare 169 basis energies against the rational QUBO across the Q0 and adaptive artifacts. The rational compiler acceptance suite is independent of the SDK.

## Read an artifact

The [Q0 exports](optimization/qubo/examples/) use one-hot groups. The [adaptive exports](optimization/qubo/study-results/) support wall, reference-omitted and fixed groups, and separate linked components. Use the [Q0 contract](optimization/qubo/INTERFACE.md) and [adaptive contract](optimization/qubo/ARCHITECTURE_STUDY.md). Parse coefficient strings with `fractions.Fraction`. Add each upper-triangle coefficient once. Preserve both matrix and Ising offsets. Apply the documented energy scale consistently. Cast to double only at the SDK boundary. Track the casting and finite-shot error independently if comparing narrow score differences.

With variable i mapped to qubit i and a single matching classical register, qubit zero is printed at the right of a count string. Reverse the string before using array indices. Check the explicit measurement mapping after transpilation and for multi-register counts.

### Frozen examples

- **Shared fuel, Q0.** Variable-order bits `010010` select SC-1 and SC-2 plan IDs `(2,2)`. From `optimization`, run `python -B -m qubo decode example-shared-fuel-fleet.json --bits 010010`. The exact score is `241726831957334509/1000000000000000000`.
- **Shared fuel, adaptive.** Each two-bit wall has ordered labels `[2,1,3]`. Valid local arrays `00`, `10`, `11` select those labels. Global bits `0000` decode to `(2,2)` at the same score. For an asymmetric example, printed count `0001` reverses to `1000`, meaning `(1,2)`. An invalid wall such as `01` has no label.
- **Finite fleet, adaptive.** The two components have global indices `[0,1]` and `[2,3]`. Put each measured local bit into its listed global index. For optimal local walls `10` and `10`, the global array is `1010`; a single register would print `0101`. The labels are `(2,2)`. Include the global offset once when summing the component energies.
- **Coordinated multievent, adaptive.** The instance is resolved, with zero bits and fixed labels `(3,1)`. Return those plans and the exact constant `-12120746769239979/5000000000000000`; skip circuit construction. A certified infeasible instance has no operator and must return infeasibility.

For omitted-reference groups, all zeros choose the first listed plan and a single set bit chooses its corresponding non-reference label. For one-hot, require exactly one set bit. Check each auxiliary against the product of its two affine inputs in artifact order. Reject an inconsistent measurement and report the rejection rate.

## Independently verify output

Use the source `example-*.json` file to find each selected candidate by spacecraft and original candidate ID. Verify each local feasible flag and each required cross-spacecraft pair record. When a cap is present, apply the frozen Python 3.12 binary64 sum to loads **in original spacecraft order** and check against the cap. Recompute the objective with exact decimal/rational parsing of exported local scores and pair preferences. Compare the result to unscaled artifact energy on the valid state. Never use a reference optimum to initialize or repair samples.

```text
python -B -m qubo validate example-finite-fleet.json --artifact qubo/examples/finite-fleet.qubo.json
python -B -m qubo validate example-shared-fuel-fleet.json --artifact qubo/examples/shared-fuel-fleet.qubo.json
python -B -m qubo validate example-coordinated-multievent.json --artifact qubo/examples/coordinated-multievent.qubo.json
```

These commands reproduce the 136 exact Q0 state checks. Keep the original results as acceptance fixtures and add QAOA tests separately.
