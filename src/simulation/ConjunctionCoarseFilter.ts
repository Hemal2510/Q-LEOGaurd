// src/simulation/ConjunctionCoarseFilter.ts

import type { Satellite } from '../models/satellite';

import {
    EARTH_RADIUS,
    LEO_MAX_ALTITUDE_METERS,
    GEO_MIN_ALTITUDE_METERS,
} from '../config/constants';

import { isDockedPair } from '../config/dockedObjectGroups';

/**
 * Stage 1 coarse conjunction screen.
 *
 * Purpose:efficiently reject satellite pairs that cannot physically produce
 * a conjunction within the current prediction window.
 * any RK4 propagation or TCA math runs (that's Stage 2, in
 * ConjunctionDetector.ts). This file does NOT propagate anything —
 * it operates purely on Keplerian elements (a, e) derived from the
 * satellite's current state.
 *
 * Three filters now, cheapest/most-rejecting first:
 *  1. Orbital regime bucket (LEO/MEO/GEO) — O(n), single pass
 *  2. Perigee/apogee altitude-band overlap within each bucket —
 *     O(n log n) via sort + sweep, NOT O(n^2) pairwise
 *  3. Known docked/permanently-co-located pair exclusion — O(1) per
 *     pair via precomputed lookup (see dockedObjectGroups.ts)
 *
 * WHY FILTER 3 EXISTS: objects like ISS modules (Zarya, Nauka, Poisk)
 * each carry independent NORAD IDs but are physically bolted together
 * — permanently a few meters apart. Their TLEs are correct; RK4
 * propagation is correct; the "conjunction" isn't real, it's a catalog
 * semantics artifact. No amount of propagation accuracy removes it,
 * since the true physical separation really is that small, forever.
 * Rejecting these pairs here (Stage 1) is strictly better than
 * rejecting them in ConjunctionDetector.ts (Stage 2) — they never reach
 * RK4/TCA evaluation at all. This is a GENERAL mechanism, not ISS-
 * specific: dockedObjectGroups.ts holds an arbitrary list of clusters,
 * and this filter treats every cluster identically regardless of what
 * it's called or how many members it has.
 *
 * Output: candidate pairs to hand to ConjunctionDetector.evaluatePair()
 * for full RK4 + linearized TCA refinement (Stage 2).
 *
 * IMPORTANT: perigee/apogee are computed from (a, e), which are only
 * weakly perturbed by J2 over short-to-medium windows (J2 primarily
 * drifts RAAN and argument of periapsis, not semi-major axis or
 * eccentricity, to first order). Whether this filter is re-run per
 * coarse timestep or once for the full 7-day window is a call the
 * caller makes via `refreshElements` — NOT decided in this file.
 */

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

    const rMag = Math.sqrt(r.x * r.x + r.y * r.y + r.z * r.z);
    const vMagSq = v.x * v.x + v.y * v.y + v.z * v.z;

    // Zero-guard: degenerate state should never reach this, but don't
    // let a NaN silently propagate into the regime classification.
    if (rMag === 0) {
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
    const rDotV = r.x * v.x + r.y * v.y + r.z * v.z;
    const factor = vMagSq - mu / rMag;

    const eVec = {
        x: (factor * r.x - rDotV * v.x) / mu,
        y: (factor * r.y - rDotV * v.y) / mu,
        z: (factor * r.z - rDotV * v.z) / mu,
    };

    const eccentricity = Math.sqrt(
        eVec.x * eVec.x + eVec.y * eVec.y + eVec.z * eVec.z
    );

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

/**
 * Stage 1 entry point.
 *
 * @param satellites Full catalog with live RK4 state
 * @param mu Earth's gravitational parameter (m^3/s^2)
 * @returns Candidate pairs surviving regime + altitude-band + docked-pair filtering
 */
export function coarseFilterCandidates(
    satellites: Satellite[],
    mu: number
): CandidatePair[] {

    // Step 1: derive elements + regime for every satellite (O(n))
    const elements = satellites.map((s) => deriveOrbitalElements(s, mu));

    // Step 2: bucket by regime (O(n))
    const buckets: Record<OrbitalRegime, OrbitalElementsSnapshot[]> = {
        LEO: [],
        MEO: [],
        GEO: [],
    };
    for (const el of elements) {
        buckets[el.regime].push(el);
    }

    const candidates: CandidatePair[] = [];

    // Step 3: within each bucket, sort by perigee and sweep for
    // altitude-band overlap (O(n log n) per bucket, not O(n^2) globally)
    for (const regime of Object.keys(buckets) as OrbitalRegime[]) {
        const bucket = buckets[regime];
        bucket.sort(
            (a, b) => a.perigeeAltitudeMeters - b.perigeeAltitudeMeters
        );

        for (let i = 0; i < bucket.length; i++) {
            for (let j = i + 1; j < bucket.length; j++) {

                const satA = bucket[i];
                const satB = bucket[j];

                // Sorted by perigee ascending: once satB's perigee
                // exceeds satA's apogee, no later satellite in this
                // bucket can overlap satA either (they're all sorted
                // after satB by perigee). Safe to break the inner loop.
                if (satB.perigeeAltitudeMeters > satA.apogeeAltitudeMeters) {
                    break;
                }

                // Step 4: reject known permanently co-located pairs
                // (e.g. ISS modules) — GENERAL mechanism, works for any
                // cluster listed in dockedObjectGroups.ts, not just ISS.
                // `continue`, not `break` — this pair being excluded
                // says nothing about whether later pairs in the sweep
                // overlap, so the altitude-sweep's early-exit logic
                // above must stay untouched.
                if (isDockedPair(satA.satelliteId, satB.satelliteId)) {
                    continue;
                }

                candidates.push({
                    satelliteAId: satA.satelliteId,
                    satelliteBId: satB.satelliteId,
                });
            }
        }
    }

    // Step 5: candidates are ready to be handed to
    // ConjunctionDetector.evaluatePair() for Stage 2 refinement.
    return candidates;
}