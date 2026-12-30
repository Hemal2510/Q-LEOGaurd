"""Check every frozen Hamiltonian basis energy without running QAOA."""

from fractions import Fraction
from itertools import product
import json
from math import isclose
from pathlib import Path


def operator(document):
    """Return the scaled SparsePauliOp, or the energy of a zero-bit instance."""
    from qiskit.quantum_info import SparsePauliOp

    if document["status"] == "infeasible":
        raise ValueError("Certified infeasible artifact has no operator")
    matrix = document["matrix"]
    n = matrix["dimensions"][0]
    ising = document["ising"]
    scale = Fraction(document["energy_scale"])
    if not n:
        return scale * Fraction(ising["offset"])
    terms = [("Z", [i], float(scale * Fraction(c))) for i, c in enumerate(ising["z"]) if Fraction(c)]
    terms += [("ZZ", [i, j], float(scale * Fraction(c))) for i, j, c in ising["zz"]]
    result = SparsePauliOp.from_list([("I" * n, float(scale * Fraction(ising["offset"])))])
    return result + SparsePauliOp.from_sparse_list(terms, num_qubits=n) if terms else result


def main():
    import qiskit
    import qiskit_aer
    from qiskit.quantum_info import Statevector

    print(f"Qiskit {qiskit.__version__}, Aer {qiskit_aer.__version__}")
    root = Path(__file__).resolve().parent
    checked = 0
    for folder in ("examples", "study-results"):
        for path in sorted((root / folder).glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            op = operator(doc)
            matrix = doc["matrix"]
            n = matrix["dimensions"][0]
            for bits in product((0, 1), repeat=n):
                reference = Fraction(doc["energy_scale"]) * (
                    Fraction(matrix["offset"]) + sum(
                        Fraction(c) for i, j, c in matrix["entries"] if bits[i] and bits[j]))
                if n:
                    ket = Statevector.from_label("".join(map(str, reversed(bits))))
                    observed = ket.expectation_value(op)
                    if abs(observed.imag) > 1e-14 or not isclose(
                        observed.real, float(reference), rel_tol=1e-14, abs_tol=1e-14
                    ):
                        raise AssertionError(f"{path.name}, {bits}: {observed} vs {reference}")
                elif op != reference:
                    raise AssertionError(f"{path.name}: incorrect zero-bit constant")
                checked += 1
            print(f"{folder}/{path.name}: {2**n} basis energies")
    print(f"Verified {checked} basis energies")


if __name__ == "__main__":
    main()
