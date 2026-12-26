"""Timing evidence for explicit conjunction events on complete selected plans."""

from dataclasses import dataclass, replace
from math import isfinite

from evaluation.fleet_encounters import ScreenWindow


@dataclass(frozen=True)
class ConjunctionEvent:
    first: str
    second: str
    window: ScreenWindow
    nominal_tca_s: float
    deadlines_s: dict[str, float]
    minimum_lead_s: float
    verification_s: float
    correction_s: float

    def timing(self, check, actor, row, telemetry_windows):
        burns = row["event_burns"].get(self.window.label, ())
        if not burns:
            return {}
        plan = row["plan"]
        burn_end = max(plan["t_b_s"][i] + row["burn_durations_s"][i] for i in burns)
        deadline = min(self.nominal_tca_s, self.deadlines_s.get(actor, self.nominal_tca_s))
        telemetry = min((max(lo, burn_end) for lo, hi in telemetry_windows
                         if max(lo, burn_end) + self.verification_s <= hi), default=float("inf"))
        return {
            "g11": burn_end + self.minimum_lead_s - min(deadline, check.tca_s),
            "g22": telemetry + self.verification_s + self.correction_s - deadline,
        }

    def with_timing(self, check, rows, telemetry_windows):
        return replace(check, timing_residuals={
            actor: self.timing(check, actor, row, telemetry_windows[actor])
            for actor, row in rows.items() if row["event_burns"].get(self.window.label)
        })


def read_events(config, actors, fixed, epoch, policy):
    events = {}
    labels = set()
    for entry in config.get("events", ()):
        first, second = entry["first"], entry["second"]
        label = entry["id"]
        nominal = entry["nominal_tca_s"]
        start, end = entry["start_s"], entry["end_s"]
        deadlines = entry.get("deadlines_s", {})
        lead = entry.get("minimum_lead_s", policy["t_min_lead_s"])
        verification = entry.get("verification_s", policy["tau_verify_s"])
        correction = entry.get("correction_s", policy["t_corr_s"])
        distance, radius, pc = entry["min_distance_m"], entry["hard_body_radius_m"], entry["max_probability"]
        participants = {first, second} & actors.keys()
        if (not isinstance(label, str) or not label.strip() or label in labels
                or label == "Full validation horizon" or first == second or not participants
                or not {first, second} <= (actors.keys() | fixed.keys())
                or not deadlines.keys() <= participants
                or not all(map(isfinite, [nominal, start, end, lead, verification, correction, distance,
                                         radius, pc, *deadlines.values()]))
                or not epoch <= start < end <= config["base"]["end_s"]
                or not start <= nominal <= end or min(lead, verification, correction, distance) < 0
                or radius <= 0 or not 0 < pc <= 1
                or not all(epoch <= value <= nominal for value in deadlines.values())):
            raise ValueError(f"Invalid conjunction event {label!r}")
        labels.add(label)
        pair = frozenset((first, second))
        events.setdefault(pair, []).append(ConjunctionEvent(
            first, second, ScreenWindow(label, start, end, distance, radius, pc, check_repeated_probability=True),
            nominal, deadlines, lead, verification, correction,
        ))
    return events


def assigned_burns_valid(assignments, allowed_events, number_of_burns):
    if not isinstance(assignments, dict) or not assignments.keys() <= allowed_events:
        return False
    if any(not isinstance(indices, list) or
           any(type(index) is not int or not 0 <= index < number_of_burns for index in indices)
           or len(set(indices)) != len(indices) for indices in assignments.values()):
        return False
    return {index for indices in assignments.values() for index in indices} == set(range(number_of_burns))
