"""Contracts the optimizer expects from the physics layer."""
from __future__ import annotations

from typing import Protocol, Tuple

import numpy as np

from models import StateVector


class Trajectory(Protocol):
    def position_m(self, t_s: float) -> np.ndarray: ...
    def velocity_m_s(self, t_s: float) -> np.ndarray: ...


class Propagator(Protocol):
    """Numerical propagator starting from an arbitrary state (NOT SGP4)."""
    def propagate(self, state: StateVector, t_end_s: float) -> Trajectory: ...


class EncounterModel(Protocol):
    def closest_approach(self, own: Trajectory, other: Trajectory,
                         window_s: Tuple[float, float]) -> Tuple[float, float]:
        """Return (t_tca_s, d_miss_m) on the given window."""
        ...

    def collision_probability(self, own: Trajectory, other: Trajectory,
                              t_tca_s: float) -> float: ...
