"""Run the dashboard's optimizer adapter without Streamlit."""

import argparse
import json
from pathlib import Path

from scenarios.acceptance import EXPECTED
from scenarios.research import preset, run_experiment
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet
from scenarios.multievent_acceptance import coordinated_multievent
from evaluation.objectives import WEIGHT_PROFILES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--preset", choices=EXPECTED)
    selection.add_argument("--config", type=Path)
    selection.add_argument("--fleet-config", type=Path, help="Replay fleet scenario JSON or a finite fleet instance")
    selection.add_argument("--synthetic-fleet", action="store_true", help="Run the default synthetic fleet")
    selection.add_argument("--coordinated-multievent", action="store_true", help="Run the multievent acceptance case")
    parser.add_argument("--weight-profile", choices=WEIGHT_PROFILES, help="Weight profile for --synthetic-fleet")
    parser.add_argument("--export-instance", action="store_true", help="Export the complete finite fleet problem")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.weight_profile is not None and not args.synthetic_fleet:
        parser.error("--weight-profile requires --synthetic-fleet")
    if args.fleet_config is not None or args.synthetic_fleet or args.coordinated_multievent:
        if args.coordinated_multievent:
            source = coordinated_multievent()
        elif args.synthetic_fleet:
            source = synthetic_fleet(profile=args.weight_profile)
        else:
            source = json.loads(args.fleet_config.read_text(encoding="utf-8"))
        if source.get("schema") == "q-leoguard.finite-fleet":
            if source["schema_version"] not in (1, 2):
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
