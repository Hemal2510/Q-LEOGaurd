"""Run the dashboard's optimizer adapter without Streamlit."""

import argparse
import json
from pathlib import Path

from scenarios.acceptance import EXPECTED
from scenarios.research import preset, run_experiment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--preset", choices=EXPECTED)
    selection.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = preset(args.preset) if args.preset else json.loads(args.config.read_text(encoding="utf-8"))
    result = run_experiment(config)
    serialized = json.dumps(result, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(serialized + "\n", encoding="utf-8")
    else:
        print(serialized)


if __name__ == "__main__":
    main()
