"""Command-line entry point for finite-fleet QUBO generation and inspection."""

import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from .formulation import formulate
from .instance import parse_instance, parse_json, read_json
from .interchange import artifact, dumps, reconstruct
from .validation import validate


def _solve(model, max_bits):
    if model.status == "infeasible":
        return {"status": "infeasible"}
    if model.size > max_bits:
        raise ValueError(f"Exhaustive solve limited to {max_bits} bits")
    minimum, states = None, []
    for bits in product((0, 1), repeat=model.size):
        energy = model.energy(bits)
        if minimum is None or energy < minimum:
            minimum, states = energy, [bits]
        elif minimum == energy:
            states.append(bits)
    minimizers = [{"bits": bits, **model.decode(bits)} for bits in states]
    if not any(row["valid"] for row in minimizers):
        return {"status": "infeasible"}
    return {"status": "solved", "minimum_energy": minimum, "minimizers": minimizers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("generate", "matrix", "decode", "solve", "validate"))
    parser.add_argument("instance", type=Path, help="Finite-fleet JSON input")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--artifact", type=Path, help="Compare a saved export against a fresh build during validate")
    parser.add_argument("--bits", help="Binary string in ascending variable order for decode")
    parser.add_argument("--max-bits", type=int, default=18)
    parser.add_argument("--tuple-limit", type=int, default=100_000)
    parser.add_argument("--auxiliary-limit", type=int, default=10_000)
    args = parser.parse_args()
    try:
        source = args.instance.read_text(encoding="utf-8")
        fleet = parse_instance(parse_json(source))
        model = formulate(fleet, tuple_limit=args.tuple_limit, auxiliary_limit=args.auxiliary_limit)
        document = artifact(model, args.instance.stem, sha256(source.encode("utf-8")).hexdigest())
        serialized = json.loads(dumps(document))
        matrix = reconstruct(serialized) if model.status != "infeasible" else None
        if args.command == "generate":
            result = document
        elif args.command == "matrix":
            result = {"status": model.status, "dense": None, "sparse": document["matrix"]}
            if matrix is not None:
                size, _, coefficients = matrix
                if size > 256:
                    raise ValueError("Dense display limited to 256 variables. Use generate for sparse output.")
                result["dense"] = [[coefficients.get((i, j), 0) for j in range(size)] for i in range(size)]
        elif args.command == "decode":
            if args.bits is None or set(args.bits) - {"0", "1"}:
                raise ValueError("decode requires --bits containing only 0 and 1")
            result = model.decode(tuple(map(int, args.bits)))
        elif args.command == "solve":
            result = _solve(model, args.max_bits)
        else:
            if args.artifact is not None and read_json(args.artifact) != serialized:
                raise ValueError("Saved artifact differs from the exact generated interface")
            result = validate(model, serialized, matrix, max_bits=args.max_bits)
        output = dumps(result)
        if args.output:
            args.output.write_text(output, encoding="utf-8", newline="\n")
        else:
            print(output, end="")
    except (ValueError, OSError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
