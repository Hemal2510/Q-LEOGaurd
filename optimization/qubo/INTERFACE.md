# QUBO interchange, version 1

The input is a frozen `q-leoguard.finite-fleet` export (version 1 or 2), with local scores and signed residuals, complete retained cross-spacecraft pair evidence, objective configuration, and a nullable fuel limit. The output is `q-leoguard.qubo`, version 1. The three checked-in examples are under [examples](examples/).

| Field | Contract |
|---|---|
| `instance_id`, `source` | Input file stem, source schema version, SHA-256 of the UTF-8 source text with LF line endings, and frozen evaluator commit. Normalizing line endings gives the same digest across Git checkouts. |
| `status` | `feasible` means a feasible assignment was certified. `infeasible` means the finite classical problem is certified infeasible. `uncertified` means the compiler used a global score bound and did not exhaust the classical product. A certified infeasible artifact has no matrix or Hamiltonian. |
| `variable_order`, `one_hot_groups` | Contiguous zero-based bit indices. Plan bits follow spacecraft order and ascending retained candidate ID. Each entry identifies the spacecraft, original candidate ID, and whether it is a no-burn plan. Product auxiliaries follow plan bits and identify their two earlier input bits. |
| `matrix` | Dimensions, constant offset, and sparse triples `[i,j,coefficient]` with `i<=j`. Add each triple once as `coefficient * x[i] * x[j]`. Missing entries are zero. `contributions` records signed contributions before aggregation, including entries canceled to zero. |
| `energy_scale`, `precision` | The producer uses positive scale 1 and exact rational strings for coefficients and the constant. Parse with `Fraction` before any cast. The binary64 entries report coefficient-cast bounds for QUBO and Ising separately. These bounds exclude subsequent arithmetic and simulator errors. |
| `ising` | Constant, dense per-variable Z coefficients and sparse ZZ triples, all exact. The computational basis bit 0 has Z eigenvalue +1. |
| `objective_configuration` | Original objective weights, per-term and element scales, turn normalization, and lead cap. The local score is already normalized and includes the frozen soft cost. |
| `comparison` | Mathematical score and tie rules, binary64 fuel convention, fuel limit, incompatible pairs, and forbidden fuel tuples. The pairs and tuples use plan bit indices. |
| `penalty_certificate` | Objective bounds, verification target, common selection/conflict/fuel penalty, strict margin, and product consistency certificate when used. |
| `reference` | Original executable reference and the complete mathematical optimum set when certified. These fields are for validation. Build the Hamiltonian entirely from the matrix or Ising fields. |
| `resources` | Candidate counts, bit counts, graph edges, coefficient magnitudes, density over the upper triangle, penalty ratio, and Z and ZZ counts. |

Values written as strings like `"9/16"` or `"0"` are exact. Other score metadata copied from the source may include decimal strings as well as integral JSON numbers. The exact objective is the sum of finite decimal local and pair coefficients from the export. It can differ from an executable's intermediate floating-point summations by a few ulps. Objective ties are exact under the mathematical contract. Fuel comparison reproduces the frozen CPython 3.12 double summation in spacecraft order and rejects strictly above the cap.

## Qiskit handoff

Map variable i to qubit i. When measurements map qubit i to classical bit i in a single register, the printed count key is most-significant bit first. Reverse its characters to decode in the JSON variable order. Check the register mapping if a consumer uses a different measurement layout. [IBM Quantum bit ordering](https://quantum.cloud.ibm.com/docs/en/guides/bit-ordering)

This example imports the Hamiltonian, including its constant identity term. It assumes the artifact has a matrix and N≥1. The coefficient cast is explicit. [IBM Quantum SparsePauliOp API](https://quantum.cloud.ibm.com/docs/en/api/qiskit/qiskit.quantum_info.SparsePauliOp)

```python
import json
from fractions import Fraction
from pathlib import Path

from qiskit.quantum_info import SparsePauliOp

document = json.loads(Path("qubo/examples/shared-fuel-fleet.qubo.json").read_text())
if document["matrix"] is None:
    raise ValueError(document["status"])
n = document["matrix"]["dimensions"][0]
ising = document["ising"]
scale = Fraction(document["energy_scale"])

def scaled(coefficient):
    return float(Fraction(coefficient) * scale)

terms = [("Z", [i], scaled(value)) for i, value in enumerate(ising["z"])
         if Fraction(value)]
terms += [("ZZ", [i, j], scaled(value)) for i, j, value in ising["zz"]]
hamiltonian = SparsePauliOp.from_list([("I" * n, scaled(ising["offset"]))])
if terms:
    hamiltonian += SparsePauliOp.from_sparse_list(terms, num_qubits=n)
```

Version 1 emits unit scale. A downstream conditioning experiment can apply one positive factor to the entire Hamiltonian, including the identity term, while keeping that factor separate for recovering source energies. QUBO validation and tie classification should use the original rational data. For the benchmark that has a 3.72529e-13 score gap, retain binary64 or better in the simulator. Keep combined conversion, energy evaluation and estimation error below half the smallest strict gap being resolved.

## CLI

Run from the isolated checkout's `optimization` directory with Python 3.12 or a compatible Python environment.

```text
python -B -m qubo generate example-shared-fuel-fleet.json --output fleet.qubo.json
python -B -m qubo matrix example-shared-fuel-fleet.json
python -B -m qubo decode example-shared-fuel-fleet.json --bits 010010
python -B -m qubo solve example-shared-fuel-fleet.json
python -B -m qubo validate example-shared-fuel-fleet.json --artifact fleet.qubo.json
```

`matrix` shows the dense upper triangle and the sparse coefficient ledger. `decode` returns the original IDs, mathematical objective, exact energy, and feasibility indicators. `solve` enumerates binary states. `validate` performs exact reference checks and compares an optional saved artifact to the fresh build. Its `--max-bits` default is 18. `generate` exposes `--tuple-limit` and `--auxiliary-limit`, defaulting to 100,000 complete classical selections and 10,000 product bits.
