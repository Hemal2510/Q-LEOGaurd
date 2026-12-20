"""Reproducible orbital fleet benchmarks including physics and replay time."""

import json

from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet


def orbital_benchmarks():
    report = []
    for satellites, burns, threats in ((1, 1, 1), (2, 2, 1), (3, 2, 2)):
        config = synthetic_fleet(satellites, burns, threats)
        results = {}
        for method in ("enumeration", "branch_and_bound"):
            result = run_fleet_experiment(dict(config, method=method))
            results[method] = result["alternatives"]
            report.append({
                "satellites": satellites, "max_burns": burns, "fixed_objects": len(config["fixed"]),
                "method": method, "grid_size": result["grid_size"], "status": result["status"],
                "replay_status": result["validation_status"],
                "score": result["alternatives"][0]["score"] if result["alternatives"] else None,
                **result["timing_s"], **result["search"],
            })
        if [(x["indices"], x["score"]) for x in results["enumeration"]] != [
            (x["indices"], x["score"]) for x in results["branch_and_bound"]
        ]:
            raise RuntimeError("The ranked orbital benchmark results differ between search methods")
    return report


if __name__ == "__main__":
    print(json.dumps(orbital_benchmarks(), indent=2, allow_nan=False))
