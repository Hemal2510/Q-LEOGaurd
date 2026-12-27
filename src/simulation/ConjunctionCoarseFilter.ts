import type { Satellite } from '../models/satellite';
import type { Vector3D } from '../core/math/vector';
import { dot, magnitude, magnitudeSq, scale, subtract } from '../core/math/vector';
import { EARTH_RADIUS, GEO_MIN_ALTITUDE_METERS, LEO_MAX_ALTITUDE_METERS } from '../config/constants';
import { DOCKED_OBJECT_GROUPS, isDockedPair } from '../config/dockedObjectGroups';

export type OrbitalRegime = 'LEO' | 'MEO' | 'GEO';

// Regime boundaries — altitude above Earth's surface, meters.
// Sourced from standard NORAD/CelesTrak regime conventions.


export interface OrbitalElementsSnapshot {
    satelliteId: string;
    semiMajorAxisMeters: number;   // a
    eccentricity: number;          // e
    perigeeAltitudeMeters: number; // derived: a(1-e) - R_earth
    apogeeAltitudeMeters: number;  // derived: a(1+e) - R_earth
    regime: OrbitalRegime;
}

export interface CandidatePair {
    satelliteAId: string;
    satelliteBId: string;
}

/**
 * Derives (a, e) and altitude bounds for a single satellite from its
 * current RK4 state (position + velocity), NOT from cached SGP4
 * elements — consistent with the project's existing principle that
 * cached initial elements go stale under J2 drift.
 *
 * Uses vis-viva + eccentricity vector formulation.
 *
 * @param satellite Satellite with live state.position (m) and state.velocity (m/s)
 * @param mu Earth's standard gravitational parameter (m^3/s^2)
 */
export function deriveOrbitalElements(
    satellite: Satellite,
    mu: number
): OrbitalElementsSnapshot {

    const r = satellite.state.position;
    const v = satellite.state.velocity;

    const rMag = magnitude(r);
    const vMagSq = magnitudeSq(v);

    // Zero-guard: degenerate state should never reach this, but don't
    // let a NaN silently propagate into the regime classification.
    if (!Number.isFinite(rMag) || !Number.isFinite(vMagSq) || rMag === 0) {
        throw new Error(
            `deriveOrbitalElements: satellite ${satellite.id} has zero position magnitude`
        );
    }

    // Vis-viva: specific orbital energy -> semi-major axis
    // a = 1 / (2/r - v^2/mu)
    const energyTerm = 2 / rMag - vMagSq / mu;

    if (energyTerm <= 0) {
        // Non-elliptical (parabolic/hyperbolic) — shouldn't occur for
        // bound catalog satellites. Fail loud rather than produce a
        // garbage negative semi-major axis.
        throw new Error(
            `deriveOrbitalElements: satellite ${satellite.id} is not on a bound elliptical orbit`
        );
    }

    const semiMajorAxisMeters = 1 / energyTerm;

    // Eccentricity vector: e_vec = ((v^2 - mu/r) * r_vec - (r_vec . v_vec) * v_vec) / mu
    const rDotV = dot(r, v);
    const factor = vMagSq - mu / rMag;
    const eVec = scale(subtract(scale(r, factor), scale(v, rDotV)), 1 / mu);
    const eccentricity = magnitude(eVec);

    const perigeeRadius = semiMajorAxisMeters * (1 - eccentricity);
    const apogeeRadius = semiMajorAxisMeters * (1 + eccentricity);

    const perigeeAltitudeMeters = perigeeRadius - EARTH_RADIUS;
    const apogeeAltitudeMeters = apogeeRadius - EARTH_RADIUS;

    return {
        satelliteId: satellite.id,
        semiMajorAxisMeters,
        eccentricity,
        perigeeAltitudeMeters,
        apogeeAltitudeMeters,
        regime: classifyRegime(perigeeAltitudeMeters, apogeeAltitudeMeters),
    };
}

/**
 * Classifies a satellite's orbital regime from its altitude band.
 * Uses apogee to decide the upper edge — a highly elliptical orbit
 * with LEO perigee but GEO-range apogee should NOT be bucketed as
 * pure LEO, since it can still conjunct with MEO/GEO traffic near apogee.
 * Simple approach: regime = based on where the FULL band sits.
 */
function classifyRegime(
    perigeeAltitudeMeters: number,
    apogeeAltitudeMeters: number
): OrbitalRegime {
    if (apogeeAltitudeMeters <= LEO_MAX_ALTITUDE_METERS) {
        return 'LEO';
    }
    if (perigeeAltitudeMeters >= GEO_MIN_ALTITUDE_METERS) {
        return 'GEO';
    }
    return 'MEO';
}

export interface TrajectoryHull {
    satelliteId: string;
    points: readonly Vector3D[];
}

/** Control-point hulls contain the entire cubic segment. Sweep X, then test Y/Z. */
export function screenHulls(hulls: readonly TrajectoryHull[], margin: number, start = -Infinity, end = Infinity): CandidatePair[] {
    const bounds = hulls.map(({ satelliteId, points }) => {
        const min: Vector3D = [Infinity, Infinity, Infinity];
        const max: Vector3D = [-Infinity, -Infinity, -Infinity];
        for (const point of points) {
            for (let axis = 0; axis < 3; axis++) {
                min[axis] = Math.min(min[axis], point[axis]);
                max[axis] = Math.max(max[axis], point[axis]);
            }
        }
        return { satelliteId, min, max };
    }).sort((a, b) => a.min[0] - b.min[0]);

    const pairs: CandidatePair[] = [];
    for (let i = 0; i < bounds.length; i++) {
        const a = bounds[i];
        for (let j = i + 1; j < bounds.length; j++) {
            const b = bounds[j];
            if (b.min[0] - a.max[0] > margin) break;
            if (b.min[1] - a.max[1] > margin || a.min[1] - b.max[1] > margin
                || b.min[2] - a.max[2] > margin || a.min[2] - b.max[2] > margin
                || (DOCKED_OBJECT_GROUPS.length > 0 && isDockedPair(a.satelliteId, b.satelliteId, start, end))) continue;
            pairs.push({ satelliteAId: a.satelliteId, satelliteBId: b.satelliteId });
        }
    }
    return pairs;
}
