"""Run the dashboard's optimizer adapter without Streamlit."""

import argparse
import json
from pathlib import Path

from scenarios.acceptance import EXPECTED
from scenarios.research import preset, run_experiment
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--preset", choices=EXPECTED)
    selection.add_argument("--config", type=Path)
    selection.add_argument("--fleet-config", type=Path, help="Replay fleet scenario JSON or a finite fleet instance")
    selection.add_argument("--synthetic-fleet", action="store_true", help="Run the default synthetic fleet")
    parser.add_argument("--export-instance", action="store_true", help="Export the complete finite fleet problem")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.fleet_config is not None or args.synthetic_fleet:
        source = synthetic_fleet() if args.synthetic_fleet else json.loads(args.fleet_config.read_text(encoding="utf-8"))
        if source.get("schema") == "q-leoguard.finite-fleet":
            if source["schema_version"] != 1:
                parser.error("unsupported finite fleet instance version")
            source = source["scenario"]
        result = run_fleet_experiment(source, export_instance=args.export_instance)
        if args.export_instance:
            result = result["optimization_instance"]
    else:
        if args.export_instance:
            parser.error("--export-instance requires a fleet scenario")
        config = preset(args.preset) if args.preset else json.loads(args.config.read_text(encoding="utf-8"))
        result = run_experiment(config)
    serialized = json.dumps(result, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(serialized + "\n", encoding="utf-8")
    else:
        print(serialized)


if __name__ == "__main__":
    main()
