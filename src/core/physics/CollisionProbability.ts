// src/core/physics/CollisionProbability.ts

import type { Satellite } from '../../models/satellite.ts';
import type { UnifiedConjunctionEvent } from '../../models/conjunctionLifecycle';
import { computeCombinedSigma, computeCombinedHardBodyRadius } from './CovarianceModel';

/**
 * Alfriend-Akella collision probability — small-HBR approximation to the
 * 2D Gaussian-over-disk integral, isotropic covariance case:
 *
 *   Pc ≈ (HBR² / 2σ²) · exp( -d² / 2σ² )
 *
 * where:
 *   d = missDistanceMeters (distance from the Gaussian mean to the disk
 *       center, i.e. how far apart the objects actually pass at TCA)
 *   σ = σ_combined (combined isotropic 1-sigma position uncertainty)
 *   HBR = combined hard-body radius (integration disk radius)
 *
 * This approximation holds when HBR << σ (true here: ~10-20m combined HBR
 * vs ~2-3km σ) — the disk is small enough relative to the covariance
 * ellipse that the Gaussian density is treated as roughly constant across
 * the disk, evaluated at its center (distance d from the mean). This is
 * NOT the degenerate d=0 case (Pc = 1 - exp(-HBR²/2σ²)) — that formula
 * ignores predicted miss distance entirely and was a bug in an earlier
 * version of this function; it produced an identical Pc for every pair
 * regardless of how close the encounter actually was.
 *
 * Correct behavior: Pc INCREASES as d (miss distance) DECREASES — a
 * closer predicted approach means higher collision probability. Pc also
 * decreases as σ grows (aging forecast, less trustworthy prediction),
 * naturally de-weighting far-out low-confidence events — this is the
 * whole architectural reason Pc replaced raw miss-distance thresholds.
 *
 * Valid here because missDistanceMeters is measured AT the linearized TCA,
 * where by construction the miss-distance vector is perpendicular to
 * relative velocity — i.e. it already lies in the encounter (b-)plane,
 * which is the plane this formula integrates over. This is NOT a full
 * anisotropic Alfriend-Akella implementation (no radial/in-track/
 * cross-track split, no correlation terms) — documented simplification,
 * consistent with the isotropic covariance model chosen for this project.
 *
 * @param event Unified conjunction event (needs missDistanceMeters, firstDetectedAt, source )
 * @param satA, satB Satellite objects (needed for hard-body radius)
 * @param currentSimTimestamp Current simulation time (seconds) — used to
 *   compute elapsed time since detection for the covariance growth term
 * @returns Pc, dimensionless probability, approximately in [0, 1)
 */
export function computeCollisionProbability(
    event: UnifiedConjunctionEvent,
    satA: Satellite,
    satB: Satellite,
    currentSimTimestamp: number
): number {

    // LIVE events are freshly RK4-propagated every tick — no staleness to
    // model, so elapsed time is pinned to 0 regardless of when this pair
    // was first detected. Only FORECAST-sourced events (untouched between
    // hourly regenerations) accumulate real covariance growth over time.
    // Without this branch, a pair that was first seen while still a
    // far-out FORECAST prediction keeps inheriting that stale elapsed
    // time even after the live detector picks it up — inflating σ and
    // silently suppressing Pc for exactly the events that should be
    // sounding the loudest alarm.
    const elapsedSeconds = event.source === 'LIVE'
        ? 0
        : currentSimTimestamp - event.firstDetectedAt;

    const sigmaCombined = computeCombinedSigma(elapsedSeconds, elapsedSeconds);

    if (sigmaCombined <= 0) {
        return 0;
    }

    const hbr = computeCombinedHardBodyRadius(satA, satB);
    const d = event.missDistanceMeters;

    const sigmaSq = sigmaCombined * sigmaCombined;

    const densityTerm = Math.exp(-(d * d) / (2 * sigmaSq));
    const areaTerm = (hbr * hbr) / (2 * sigmaSq);

    return areaTerm * densityTerm;
}