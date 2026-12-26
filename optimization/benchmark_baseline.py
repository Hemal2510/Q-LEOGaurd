"""Run independent synthetic scaling and nested-grid cases in fresh processes."""

import argparse
import ctypes
from ctypes import wintypes
from dataclasses import asdict
import json
import subprocess
import sys

from classical.candidates import burn_grid
from scenarios.fleet_research import run_fleet_experiment, synthetic_fleet
from scenarios.research import json_data


def peak_working_set_bytes():
    if sys.platform != "win32":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024

    class MemoryCounters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            )
        ]

    process = ctypes.windll.kernel32.GetCurrentProcess
    process.restype = wintypes.HANDLE
    counters = MemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(
        wintypes.HANDLE(process()), ctypes.byref(counters), counters.cb,
    ):
        raise ctypes.WinError()
    return counters.PeakWorkingSetSize


SWEEPS = {"satellites": (1, 2, 3), "candidates": (2, 4, 8), "burns": (1, 2, 3), "grid": (1, 2, 3)}


def run_case(sweep, level):
    actors = level if sweep == "satellites" else (1 if sweep == "grid" else 2)
    burns = level if sweep == "burns" else 1
    config = synthetic_fleet(3 if sweep == "satellites" else actors, burns, 1)
    config["actors"] = dict(list(config["actors"].items())[:actors])
    for actor in config["actors"].values():
        if sweep == "candidates":
            actor["plans"] = json_data([asdict(plan) for plan in burn_grid(
                [100.], [0.5 + .1 * i for i in range(level)], [(0, 1, 0)], max_burns=1,
            )])
        elif sweep == "burns":
            split = dict(actor["plans"][-1], dv_total_m_s=.5)
            actor["plans"] = [actor["plans"][0], split]
        elif sweep == "grid":
            magnitudes = [j / (2 ** level) for j in range(1, 2 ** level + 1)]
            times = [100.] if level == 1 else ([100., 150.] if level == 2 else [100., 125., 150.])
            actor["plans"] = json_data([asdict(plan) for plan in burn_grid(
                times, magnitudes, [(0, 1, 0)], max_burns=1,
            )])
    result = run_fleet_experiment(config, precompute_pairs=True)
    return {"sweep": sweep, "level": level, "satellites": actors, "max_burns": burns,
            "fixed_objects": len(config["fixed"]), "grid_size": result["grid_size"],
            "status": result["status"], "replay": result["validation_status"],
            "best_cost": result["alternatives"][0]["score"] if result["alternatives"] else None,
            "peak_working_set_bytes": peak_working_set_bytes(), **result["timing_s"], **result["search"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=SWEEPS)
    parser.add_argument("--level", type=int)
    args = parser.parse_args()
    if args.case:
        print(json.dumps(run_case(args.case, args.level), allow_nan=False))
    else:
        results = [
            json.loads(subprocess.check_output(
                [sys.executable, "-B", __file__, "--case", sweep, "--level", str(level)], text=True,
            ))
            for sweep, levels in SWEEPS.items() for level in levels
        ]
        print(json.dumps(results, indent=2, allow_nan=False))
