// src/models/conjunctionLifecycle.ts

import type { ConjunctionEvent } from './conjunction';
import type { ForecastConjunctionEvent } from '../simulation/ConjunctionForecastWorker';

/**
 * Lifecycle status of a conjunction event, derived from simulation time
 * relative to the event's TCA — never set manually. See deriveStatus().
 */
export type ConjunctionStatus = 'PREDICTED' | 'ACTIVE' | 'COMPLETED';

/**
 * Single canonical conjunction event shape, used for BOTH the live
 * detector and the 7-day forecast worker. Both feed into one shared
 * store (ConjunctionStore) keyed by pairKey, so the same real-world
 * encounter is represented as ONE record that transitions status over
 * time rather than two separate records from two separate systems.
 */
export interface UnifiedConjunctionEvent {
    /** Canonical, order-independent pair identity: [idA, idB].sort().join('::') */
    pairKey: string;

    satelliteAId: string;
    satelliteBId: string;

    status: ConjunctionStatus;

    distanceMeters: number;
    missDistanceMeters: number;
    relativeVelocityMps: number;
    riskScore: number;

    /**
     * Alfriend-Akella collision probability [0,1), isotropic closed form.
     * Re-derived live in ConjunctionStore.getAll() alongside status —
     * NEVER trust a stored value, same rule as status. Only undefined if
     * one or both satellites couldn't be found in the current live
     * catalog at read time (e.g. mid-prune, injected object just removed).
     */
    pc?: number;

    /**
     * Absolute simulation timestamp (seconds) of closest approach.
     * This is the field date/time formatting will be built on top of
     * once the TimeController epoch accessor is confirmed — NOT stored
     * as a relative countdown, so no rework is needed later.
     */
    tcaTimestamp: number;

    /** Simulation timestamp (seconds) this event was first detected, by either system. */
    firstDetectedAt: number;

    /** Simulation timestamp (seconds) this event was last updated/reconciled. */
    lastUpdatedAt: number;

    /** Which system produced the most recent update — useful for debugging/paper data. */
    source: 'LIVE' | 'FORECAST';
}

/** Builds the canonical, order-independent pair key for two satellite IDs. */
export function buildPairKey(satelliteAId: string, satelliteBId: string): string {
    return [satelliteAId, satelliteBId].sort().join('::');
}

/**
 * Derives status purely from simulation time vs. tcaTimestamp — status
 * is never stored as an independent flag that could drift out of sync.
 * Calling this repeatedly as time advances is what makes events
 * transition Predicted -> Active -> Completed automatically.
 *
 * @param activeWindowSeconds How far on either side of TCA counts as
 *   "Active" rather than Predicted/Completed. Defaults to 60s.
 */
export function deriveStatus(
    tcaTimestamp: number,
    currentSimTimestamp: number,
    activeWindowSeconds: number = 60
): ConjunctionStatus {
    const delta = currentSimTimestamp - tcaTimestamp;

    if (delta < -activeWindowSeconds) return 'PREDICTED';
    if (delta > activeWindowSeconds) return 'COMPLETED';
    return 'ACTIVE';
}

/**
 * Converts a raw live-detector ConjunctionEvent into the unified shape.
 * `currentSimTimestamp` is required because ConjunctionEvent's
 * timeToClosestApproachSeconds is RELATIVE (seconds from now until TCA) —
 * we need to convert it to an ABSOLUTE tcaTimestamp to match the
 * forecast worker's convention and to let deriveStatus() compare
 * apples to apples.
 */
export function fromLiveEvent(
    event: ConjunctionEvent,
    currentSimTimestamp: number
): UnifiedConjunctionEvent {
    return {
        pairKey: buildPairKey(event.satelliteAId, event.satelliteBId),
        satelliteAId: event.satelliteAId,
        satelliteBId: event.satelliteBId,
        status: 'ACTIVE', // live detector's own lookahead window is short (300s) — a hit here is inherently current
        distanceMeters: event.distanceMeters,
        missDistanceMeters: event.missDistanceMeters,
        relativeVelocityMps: event.relativeVelocityMps,
        riskScore: event.riskScore,
        tcaTimestamp: currentSimTimestamp + event.timeToClosestApproachSeconds,
        firstDetectedAt: currentSimTimestamp,
        lastUpdatedAt: currentSimTimestamp,
        source: 'LIVE',
    };
}

/**
 * Converts a forecast worker event into the unified shape. The forecast
 * worker already tracks firstDetectedAt/lastUpdatedAt and an absolute
 * TCA-relative timestamp per its own merge rule, so this is a straight
 * field mapping — no time-basis conversion needed here.
 */
export function fromForecastEvent(
    event: ForecastConjunctionEvent
): UnifiedConjunctionEvent {
    return {
        pairKey: buildPairKey(event.satelliteAId, event.satelliteBId),
        satelliteAId: event.satelliteAId,
        satelliteBId: event.satelliteBId,
        status: 'PREDICTED', // corrected by deriveStatus() on next tick if it's actually imminent
        distanceMeters: event.distanceMeters,
        missDistanceMeters: event.missDistanceMeters,
        relativeVelocityMps: event.relativeVelocityMps,
        riskScore: event.riskScore,
        tcaTimestamp: event.simulationTimestamp + event.timeToClosestApproachSeconds,
        firstDetectedAt: event.firstDetectedAt,
        lastUpdatedAt: event.lastUpdatedAt,
        source: 'FORECAST',
    };
}