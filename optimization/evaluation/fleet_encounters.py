"""Screen two independently maneuvering trajectories on explicit encounter windows."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from classical.fleet import PairCheck
from mathematics.trajectory import Arc, AppliedBurn, approach_candidates, position_covariance_at
from evaluation.formulation import Encounter


@dataclass(frozen=True)
class Track:
    arcs: tuple[Arc, ...]
    burns: tuple[AppliedBurn, ...]
    covariance_at_epoch: np.ndarray | None
    sigma_magnitude: float = 0.0
    sigma_pointing_rad: float = 0.0

    def __post_init__(self):
        if (not self.arcs
                or any(not isfinite(arc.start_s) or not isfinite(arc.end_s)
                       or arc.start_s > arc.end_s for arc in self.arcs)
                or any(a.end_s != b.start_s for a, b in zip(self.arcs, self.arcs[1:]))
                or any(burn.state.t_s != arc.end_s for arc, burn in zip(self.arcs, self.burns))
                or len(self.burns) != len(self.arcs) - 1):
            raise ValueError("A track must provide contiguous arcs with matching burn transitions")


@dataclass(frozen=True)
class ScreenWindow:
    label: str
    start_s: float
    end_s: float
    min_distance_m: float
    hard_body_radius_m: float
    max_probability: float | None = None
    check_repeated_probability: bool = False


def screen_pair(
    first: Track,
    second: Track,
    windows: tuple[ScreenWindow, ...],
    *,
    step_s: float,
) -> tuple[PairCheck, ...]:
    """Return geometric and modeled probability extrema per declared window.

    Use separate windows for distinct planned encounters. A screening
    cadence is still required and a probability check uses the geometric
    TCA under the existing short-encounter, independent-object model.
    """
    if (not first.arcs or not second.arcs or not windows or not isfinite(step_s) or step_s <= 0
            or first.arcs[0].start_s != second.arcs[0].start_s):
        raise ValueError("Screening requires tracks with one common epoch, windows and a positive cadence")
    evidence = []
    for window in windows:
        values = (window.start_s, window.end_s, window.min_distance_m, window.hard_body_radius_m)
        if (not all(map(isfinite, values)) or window.min_distance_m < 0 or window.hard_body_radius_m <= 0
                or not first.arcs[0].start_s <= window.start_s < window.end_s
                <= min(first.arcs[-1].end_s, second.arcs[-1].end_s)):
            raise ValueError(f"Invalid or uncovered screening window {window.label}")
        candidates, stationary = [], []
        edges = {}
        for a in first.arcs:
            for b in second.arcs:
                start = max(a.start_s, b.start_s, window.start_s)
                end = min(a.end_s, b.end_s, window.end_s)
                if start <= end:
                    for minimum in approach_candidates(a.trajectory, b.trajectory, start, end, step_s):
                        item = (minimum, a, b)
                        candidates.append(item)
                        if start < minimum.tca_s < end:
                            stationary.append(item)
                        elif start < end and window.start_s < minimum.tca_s < window.end_s:
                            relative = a.trajectory(minimum.tca_s) - b.trajectory(minimum.tca_s)
                            rate = float(relative[:3] @ relative[3:])
                            edges.setdefault(minimum.tca_s, {})[minimum.tca_s == start] = (rate, item)
        closest = min(candidates, key=lambda item: (item[0].miss_distance_m, item[0].tca_s))
        minimum = closest[0]
        probability = residual = probability_time = None
        if window.max_probability is not None:
            if not 0 < window.max_probability <= 1 or any(
                track.covariance_at_epoch is None for track in (first, second)
            ):
                raise ValueError(f"Probability gate needs a valid limit and both covariances for {window.label}")
            def risk(item):
                encounter, a, b = item
                time = encounter.tca_s
                relative = a.trajectory(time) - b.trajectory(time)
                covariance = sum(position_covariance_at(
                    track.arcs, track.burns, track.covariance_at_epoch, time,
                    track.sigma_magnitude, track.sigma_pointing_rad,
                ) for track in (first, second))
                pc = Encounter(time, relative[:3], relative[3:], covariance, window.hard_body_radius_m).probability()
                return pc, -time

            points = [closest]
            if window.check_repeated_probability:
                points.extend(item for item in stationary if item is not closest)
                for sides in edges.values():
                    if len(sides) == 2 and sides[False][0] <= 0 <= sides[True][0]:
                        points.extend(item for _, item in sides.values() if item is not closest)
            probability, negative_time = max(map(risk, points))
            probability_time = -negative_time
            residual = probability - window.max_probability
        distance_residual = max(window.min_distance_m, window.hard_body_radius_m) - minimum.miss_distance_m
        evidence.append(PairCheck(window.label, minimum.tca_s, minimum.miss_distance_m,
                                  probability, distance_residual, residual, probability_tca_s=probability_time))
    return tuple(evidence)
