// src/simulation/ConjunctionForecastWorker.ts

import type { Satellite } from '../models/satellite';
import type { ConjunctionEvent } from '../models/conjunction';
import { propagateRK4 } from '../core/physics/propagator';
import { GravityForce } from '../core/physics/forces/GravityForce';
import { SunGravityForce, MoonGravityForce } from '../core/physics/forces/ThirdBodyForces';
import { AtmosphericDragForce } from '../core/physics/forces/AtmosphericDragForce';
import { SolarRadiationPressure } from '../core/physics/forces/SolarRadiationPressure';
import { J2Force } from '../core/physics/forces/J2Force';
import { ConjunctionDetector } from './ConjunctionDetector';
import { SIM_DEFAULT_CONFIG } from '../config/simConfig';

/**
 * Stage 3 (forecast layer): runs the full conjunction pipeline forward
 * across a multi-day horizon, sampled at fixed coarse windows.
 *
 * Pipeline (agreed spec):
 *   Deep copy live catalog (ONCE)
 *   FOR each window (0 -> horizon, step = windowSizeSeconds):
 *     Propagate the SAME rolling clone forward by one window
 *       (cumulative advance, NOT re-propagated from live state each time —
 *        re-basing from live state each window would silently reintroduce
 *        the "stale initial elements" error this project already fixed
 *        for Stage 1 element derivation)
 *     Stage 1 + Stage 2 (existing ConjunctionDetector, which already
 *       calls the Stage 1 coarse filter internally)
 *     Merge into running event map:
 *       samePair && |ΔTCA| <= windowSizeSeconds / 2
 *         -> keep whichever has smaller missDistanceMeters
 *         -> update TCA, risk, relative velocity from the KEPT event
 *         -> preserve firstDetectedAt from the ORIGINAL entry
 *         -> update lastUpdatedAt to current window's timestamp
 *   Return merged event list. Rolling clone is discarded (goes out of
 *   scope / GC'd — nothing external references it).
 *
 * This module runs inside a dedicated Web Worker (see worker entry point)
 * to avoid blocking the main thread across the full multi-day, multi-window
 * batch. It does NOT touch SimulationEngine's live satellite catalog.
 */

/** Extended event shape with forecast bookkeeping fields. */
export interface ForecastConjunctionEvent extends ConjunctionEvent {
    firstDetectedAt: number; // simulationTimestamp of first detection (seconds)
    lastUpdatedAt: number;   // simulationTimestamp of most recent merge (seconds)
}

export interface ForecastConfig {
    horizonSeconds: number;     // total forecast horizon, e.g. 7 days = 604800
    windowSizeSeconds: number;  // coarse step size, e.g. 6 hours = 21600
    startTimestamp: number;     // simulation timestamp to begin forecasting from (seconds)
}

/**
 * Builds the standard force model set. Mirrors SimulationEngine.reset()'s
 * force list exactly — the forecast must use the same physics as live
 * propagation, or the two will silently diverge.
 */
function buildForceModels() {
    return [
        new GravityForce(),
        new SunGravityForce(),
        new MoonGravityForce(),
        new SolarRadiationPressure(),
        new J2Force(),
        new AtmosphericDragForce(),
    ];
}

/**
 * Deep-clones a satellite catalog. Same pattern as
 * SimulationEngine.reset() — JSON round-trip is sufficient since
 * Satellite state contains only plain numeric fields.
 */
function cloneCatalog(satellites: Satellite[]): Satellite[] {
    return JSON.parse(JSON.stringify(satellites));
}

/**
 * Advances every satellite in the given catalog forward by
 * `durationSeconds`, using `subStepSeconds`-sized RK4 steps.
 *
 * NOTE: this mutates the catalog in place (it's the rolling clone,
 * never the live one — caller is responsible for that guarantee).
 */
function advanceCatalog(
    catalog: Satellite[],
    durationSeconds: number,
    subStepSeconds: number,
    forces: ReturnType<typeof buildForceModels>
): void {
    let remaining = durationSeconds;

    while (remaining > 0) {
        const step = Math.min(subStepSeconds, remaining);

        for (const sat of catalog) {
            sat.state = propagateRK4(
                sat.state,
                sat.properties ?? SIM_DEFAULT_CONFIG.defaultProperties,
                step,
                forces
            );
        }

        remaining -= step;
    }
}

/**
 * Merges a freshly detected event into the running event map per the
 * agreed merge rule. Mutates `eventMap` in place.
 *
 * Merge rule:
 *   samePair && |ΔTCA| <= windowSizeSeconds / 2
 *     -> keep event with smaller missDistanceMeters
 *     -> update TCA, risk, relative velocity from the kept event
 *     -> preserve firstDetectedAt from the existing entry
 *     -> update lastUpdatedAt to the new detection's timestamp
 *
 * If no existing entry matches, the new event is inserted fresh with
 * firstDetectedAt = lastUpdatedAt = its own simulationTimestamp.
 */
function mergeEvent(
    eventMap: Map<string, ForecastConjunctionEvent>,
    newEvent: ConjunctionEvent,
    windowSizeSeconds: number
): void {
    const pairKey = [newEvent.satelliteAId, newEvent.satelliteBId]
        .sort()
        .join('::');

    const existing = eventMap.get(pairKey);

    if (!existing) {
        eventMap.set(pairKey, {
            ...newEvent,
            firstDetectedAt: newEvent.simulationTimestamp,
            lastUpdatedAt: newEvent.simulationTimestamp,
        });
        return;
    }

    const deltaTca = Math.abs(
        newEvent.timeToClosestApproachSeconds -
        existing.timeToClosestApproachSeconds
    );

    // Different real-world encounter (same pair, but far enough apart
    // in TCA to not be the same event) — treat as a new timeline entry.
    // Use a composite key so it doesn't collide with the existing one.
    if (deltaTca > windowSizeSeconds / 2) {
        const distinctKey = `${pairKey}::${newEvent.simulationTimestamp}`;
        eventMap.set(distinctKey, {
            ...newEvent,
            firstDetectedAt: newEvent.simulationTimestamp,
            lastUpdatedAt: newEvent.simulationTimestamp,
        });
        return;
    }

    // Same event, re-detected in an adjacent window — merge per the rule.
    const keepNew = newEvent.missDistanceMeters < existing.missDistanceMeters;

    const kept = keepNew ? newEvent : existing;

    eventMap.set(pairKey, {
        ...kept,
        firstDetectedAt: existing.firstDetectedAt, // always preserved
        lastUpdatedAt: newEvent.simulationTimestamp, // always the latest pass
    });
}

/**
 * Runs the full 7-day (or configurable horizon) conjunction forecast.
 *
 * @param liveCatalog Current live satellite catalog (READ-ONLY — this
 *   function clones it once internally and never mutates the input)
 * @param config Forecast horizon, window size, start timestamp
 * @param subStepSeconds RK4 sub-step size used to advance between
 *   windows (independent of window size — smaller substeps = more
 *   accurate propagation, at proportionally higher cost per window)
 * @returns Merged conjunction timeline across the full horizon
 */
export function runConjunctionForecast(
    liveCatalog: Satellite[],
    config: ForecastConfig,
    subStepSeconds: number = 60
): ForecastConjunctionEvent[] {

    if (config.windowSizeSeconds <= 0) {
        throw new Error('windowSizeSeconds must be positive');
    }
    if (config.horizonSeconds <= 0) {
        throw new Error('horizonSeconds must be positive');
    }

    // Deep copy live catalog ONCE. This is the rolling clone — it gets
    // advanced cumulatively window over window and is never re-based
    // from the live catalog again inside this run.
    let forecastCatalog = cloneCatalog(liveCatalog);
    const forces = buildForceModels();
    const detector = new ConjunctionDetector();

    const eventMap = new Map<string, ForecastConjunctionEvent>();

    const windowCount = Math.ceil(
        config.horizonSeconds / config.windowSizeSeconds
    );

    let currentTimestamp = config.startTimestamp;

    for (let w = 0; w < windowCount; w++) {

        // Advance the SAME rolling clone forward by one window.
        advanceCatalog(
            forecastCatalog,
            config.windowSizeSeconds,
            subStepSeconds,
            forces
        );

        currentTimestamp += config.windowSizeSeconds;

        // Stage 1 (regime + altitude filter) runs internally inside
        // detector.detect() via coarseFilterCandidates(). Stage 2
        // (RK4-state-based TCA + risk) runs on the surviving candidates.
        const windowEvents = detector.detect(forecastCatalog, currentTimestamp);

        for (const event of windowEvents) {
            mergeEvent(eventMap, event, config.windowSizeSeconds);
        }
    }

    // Rolling clone goes out of scope here — nothing external holds a
    // reference to it, so it's eligible for GC. Explicit null for clarity
    // inside a worker, where memory pressure across repeated forecast
    // runs is worth being deliberate about.
    forecastCatalog = null as unknown as Satellite[];

    return Array.from(eventMap.values());
}