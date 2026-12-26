"""Mean equinoctial elements of the unperturbed Kepler model."""

import numpy as np

from config import MU_EARTH_M3_S2


class OrbitEvaluationError(ValueError):
    """The selected orbit or evaluation epoch is outside the f5 model."""


def mean_equinoctial(state):
    """Return (a, h, k, p, q, mean longitude) in the prograde chart."""
    r, v = np.asarray(state[:3]), np.asarray(state[3:])
    radius = np.linalg.norm(r)
    momentum = np.cross(r, v)
    momentum_norm = np.linalg.norm(momentum)
    if not np.isfinite(np.r_[r, v]).all() or radius <= 0 or momentum_norm <= 0:
        raise OrbitEvaluationError("f5 requires a finite state with nonzero radius and angular momentum")
    normal = momentum / momentum_norm
    mu = MU_EARTH_M3_S2
    energy = v @ v / 2 - mu / radius
    eccentricity_vector = np.cross(v, momentum) / mu - r / radius
    e = np.linalg.norm(eccentricity_vector)
    if not np.isfinite([energy, e, *normal]).all() or energy >= 0 or e >= 1 or normal[2] < 0:
        raise OrbitEvaluationError("The synthetic f5 model requires a prograde elliptic orbit")
    p, q = normal[0] / (1 + normal[2]), -normal[1] / (1 + normal[2])
    denominator = 1 + p*p + q*q
    first = np.array([1 - p*p + q*q, 2*p*q, -2*p]) / denominator
    second = np.array([2*p*q, 1 + p*p - q*q, 2*q]) / denominator
    h, k = eccentricity_vector @ second, eccentricity_vector @ first
    true_longitude = np.arctan2(r @ second, r @ first)
    longitude = true_longitude
    if e > np.finfo(float).eps:
        periapsis = np.arctan2(h, k)
        anomaly = true_longitude - periapsis
        eccentric = np.arctan2(np.sqrt(1 - e*e) * np.sin(anomaly), e + np.cos(anomaly))
        longitude = periapsis + eccentric - e * np.sin(eccentric)
    return np.array([-mu / (2*energy), h, k, p, q, longitude])
