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
 * across a multi-day horizon.
 *
 * REVISED DESIGN — detection cadence decoupled from window size:
 *
 * The PREVIOUS version advanced by a full windowSizeSeconds (e.g. 6
 * hours) and only ran detector.detect() ONCE, at each window's end. This
 * was a real bug, not a minor imprecision: ConjunctionDetector predicts
 * TCA via linear straight-line extrapolation, explicitly valid only for
 * SHORT lookaheads (see ConjunctionDetector.ts header). A LEO satellite
 * completes a full orbit roughly every 90-100 minutes, so a 6-hour gap
 * between snapshot checks spans 4-6 full orbits — any conjunction whose
 * TCA fell between two snapshots was invisible to the forecast entirely,
 * regardless of how real or severe it was. This affected injected
 * scenario satellites most visibly (random TCA, almost never aligned to
 * a 6-hour boundary) but affects real-satellite forecasting too.
 *
 * FIX: detect() is now called every DETECTION_INTERVAL_SECONDS (much
 * finer-grained than the old window size), continuously across the full
 * horizon, using the SAME propagation substeps that were already being
 * computed — this does NOT increase propagation cost (total substep
 * count is fixed by horizonSeconds / subStepSeconds regardless of how
 * often we pause to check), it just stops wasting the intermediate
 * states we were already computing.
 *
 * windowSizeSeconds is now used ONLY for merge tolerance (deciding
 * whether two nearby detections represent the same physical encounter
 * re-detected on a later pass, vs. a genuinely distinct event) — it no
 * longer controls detection cadence at all.
 *
 * EXECUTION: this module's runConjunctionForecast() is a pure function
 * with no side effects and no dependency on the main thread — it is
 * invoked from src/simulation/conjunctionForecast.worker.ts, which runs
 * it inside an actual dedicated Web Worker via postMessage/onmessage.
 * SimulationEngine.runForecastNow() talks to that worker; it no longer
 * calls this function directly on the main thread. Keeping the pure
 * computation here (rather than inline in the .worker.ts file) means
 * this function can also be unit-tested directly, without spinning up a
 * real Worker in the test environment.
 */

/** Extended event shape with forecast bookkeeping fields. */
export interface ForecastConjunctionEvent extends ConjunctionEvent {
    firstDetectedAt: number;
    lastUpdatedAt: number;
}

export interface ForecastConfig {
    horizonSeconds: number;
    windowSizeSeconds: number;  // now used ONLY as merge tolerance, not detection cadence
    startTimestamp: number;
}

/**
 * How often (sim seconds) detection actually runs across the horizon.
 * MUST be small enough that ConjunctionDetector's own trusted linear
 * extrapolation lookahead (MAX_TCA_LOOKAHEAD_SECONDS, in
 * conjunctionConfig.ts) comfortably covers the gap between two
 * consecutive detection passes — otherwise the same blind-spot bug just
 * reappears at a smaller scale. 300s is a conservative default; if
 * MAX_TCA_LOOKAHEAD_SECONDS turns out to be smaller than this, tighten
 * this constant to match (same principle already applied to
 * LIVE_CHECK_MAX_SIM_GAP_SECONDS in SimulationEngine.ts).
 */
const DETECTION_INTERVAL_SECONDS = 120;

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

function cloneCatalog(satellites: Satellite[]): Satellite[] {
    return JSON.parse(JSON.stringify(satellites));
}

/**
 * Advances every satellite in the catalog forward by durationSeconds,
 * using subStepSeconds-sized RK4 steps. Mutates the catalog in place —
 * caller guarantees this is always the rolling clone, never live state.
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
 * Merges a freshly detected event into the running event map.
 *
 * windowSizeSeconds here is the MERGE TOLERANCE — how close two TCA
 * predictions from different detection passes need to be to count as
 * "the same physical encounter, re-detected," vs. genuinely distinct
 * events. This is now fully independent of how often detect() runs.
 */
function mergeEvent(
    eventMap: Map<string, ForecastConjunctionEvent>,
    newEvent: ConjunctionEvent,
    mergeToleranceSeconds: number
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

    if (deltaTca > mergeToleranceSeconds) {
        const distinctKey = `${pairKey}::${newEvent.simulationTimestamp}`;
        eventMap.set(distinctKey, {
            ...newEvent,
            firstDetectedAt: newEvent.simulationTimestamp,
            lastUpdatedAt: newEvent.simulationTimestamp,
        });
        return;
    }

    const keepNew = newEvent.missDistanceMeters < existing.missDistanceMeters;
    const kept = keepNew ? newEvent : existing;

    eventMap.set(pairKey, {
        ...kept,
        firstDetectedAt: existing.firstDetectedAt,
        lastUpdatedAt: newEvent.simulationTimestamp,
    });
}

/**
 * Runs the full 7-day (or configurable horizon) conjunction forecast.
 * Detection now runs continuously at DETECTION_INTERVAL_SECONDS cadence
 * across the whole horizon — see file header for why this replaced the
 * old once-per-6-hour-window approach.
 *
 * PURE FUNCTION — no side effects, no reference to `self`/`window`/main
 * thread state. This is what makes it safe to call both directly (e.g.
 * from a unit test) and from inside conjunctionForecast.worker.ts.
 *
 * @param liveCatalog Current live satellite catalog (READ-ONLY)
 * @param config Forecast horizon, merge tolerance (windowSizeSeconds), start timestamp
 * @param subStepSeconds RK4 sub-step size for propagation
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

    let forecastCatalog = cloneCatalog(liveCatalog);
    const forces = buildForceModels();
    const detector = new ConjunctionDetector();

    const eventMap = new Map<string, ForecastConjunctionEvent>();

    const passCount = Math.ceil(config.horizonSeconds / DETECTION_INTERVAL_SECONDS);
    let currentTimestamp = config.startTimestamp;

    for (let p = 0; p < passCount; p++) {

        advanceCatalog(
            forecastCatalog,
            DETECTION_INTERVAL_SECONDS,
            subStepSeconds,
            forces
        );

        currentTimestamp += DETECTION_INTERVAL_SECONDS;

        const passEvents = detector.detect(forecastCatalog, currentTimestamp);

        for (const event of passEvents) {
            mergeEvent(eventMap, event, config.windowSizeSeconds);
        }
    }

    forecastCatalog = null as unknown as Satellite[];

    return Array.from(eventMap.values());
}