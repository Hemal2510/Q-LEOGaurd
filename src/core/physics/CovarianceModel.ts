// src/physics/CovarianceModel.ts

import type { Satellite } from '../../models/satellite.ts';
import {
    COVARIANCE_SIGMA0_METERS,
    COVARIANCE_GROWTH_RATE_METERS_PER_SECOND,
    DEFAULT_HARD_BODY_RADIUS_METERS
} from '../../config/constants';

/**
 * Isotropic covariance model: σ(t) = σ0 + k·t
 *
 * t is NOT time-to-TCA. It is elapsed simulation time since this specific
 * encounter was first grounded in a fresh detection (UnifiedConjunctionEvent
 * .firstDetectedAt). LIVE-sourced events have t≈0 (tight, trustworthy).
 * FORECAST-sourced events accumulate real elapsed uncertainty as they age
 * through the multi-day lookahead window — this is the whole point of
 * using Pc instead of raw miss distance for far-out predictions.
 *
 * @param elapsedSeconds Seconds since firstDetectedAt (currentSimTimestamp - firstDetectedAt)
 * @returns 1-sigma isotropic position uncertainty for one object (meters)
 */
export function computeSigma(elapsedSeconds: number): number {
    // Zero-guard: negative elapsed time shouldn't happen, but never let
    // uncertainty go below the epoch floor.
    const t = Math.max(elapsedSeconds, 0);
    return COVARIANCE_SIGMA0_METERS + COVARIANCE_GROWTH_RATE_METERS_PER_SECOND * t;
}

/**
 * Combined covariance for a satellite pair, isotropic case.
 * Variances add in quadrature (independent Gaussian sources).
 *
 * @returns combined 1-sigma equivalent (meters) — sqrt(σA² + σB²)
 */
export function computeCombinedSigma(
    elapsedSecondsA: number,
    elapsedSecondsB: number
): number {
    const sigmaA = computeSigma(elapsedSecondsA);
    const sigmaB = computeSigma(elapsedSecondsB);
    return Math.sqrt(sigmaA * sigmaA + sigmaB * sigmaB);
}

/**
 * Effective hard-body radius for one object, derived from cross-sectional
 * area (r = sqrt(area / π), assumes circular cross-section) when available.
 * Falls back to DEFAULT_HARD_BODY_RADIUS_METERS for the ~majority of
 * TLE-sourced catalog objects, which carry no physical size data at all.
 *
 * @returns effective radius (meters)
 */
export function deriveEffectiveRadius(satellite: Satellite): number {
    const area = satellite.properties?.crossSectionArea;

    if (area === undefined || area <= 0) {
        return DEFAULT_HARD_BODY_RADIUS_METERS;
    }

    return Math.sqrt(area / Math.PI);
}

/**
 * Combined hard-body radius for a conjunction pair — the integration
 * bound for the Alfriend-Akella Pc calculation.
 *
 * @returns combined radius (meters)
 */
export function computeCombinedHardBodyRadius(
    satA: Satellite,
    satB: Satellite
): number {
    return deriveEffectiveRadius(satA) + deriveEffectiveRadius(satB);
}