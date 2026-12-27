// src/simulation/ConjunctionStore.ts

import type { ConjunctionEvent } from '../models/conjunction';
import type { ForecastConjunctionEvent } from './ConjunctionForecastWorker';
import type { Satellite } from '../models/satellite';
import { computeCollisionProbability } from '../core/physics/CollisionProbability';
import {
    type UnifiedConjunctionEvent,
    buildPairKey,
    deriveStatus,
    fromLiveEvent,
    fromForecastEvent,
} from '../models/conjunctionLifecycle';

/**
 * Single shared source of truth for conjunction events, fed by BOTH the
 * live detector (SimulationEngine.tick(), every 5s) and the forecast
 * worker (full 7-day regeneration, every simulated hour).
 *
 * Why this exists: without it, the same real-world encounter would be
 * represented as two disconnected records — one from whichever system
 * detects it first, and a second, seemingly-unrelated one when the
 * other system independently detects it later. This store reconciles
 * both into ONE record per pair, keyed by buildPairKey(), so the UI
 * sees a single event whose status transitions over time rather than
 * duplicate cards appearing and disappearing.
 *
 * Status (Predicted/Active/Completed) and Pc (collision probability) are
 * NEVER stored as static values — both are re-derived from simulation
 * time (and, for Pc, current satellite state) on every read via
 * getAll(currentSimTimestamp, satellites). This guarantees neither can
 * drift out of sync with the clock or with catalog changes, regardless
 * of how stale the underlying event data is between updates.
 */
export class ConjunctionStore {

    private events: Map<string, UnifiedConjunctionEvent> = new Map();

    /**
     * Reconciles a batch of live-detector events into the store.
     * Called every time SimulationEngine's live detector produces new
     * results (currently every 5s, per its existing throttle).
     */
    public ingestLiveEvents(
        liveEvents: ConjunctionEvent[],
        currentSimTimestamp: number
    ): void {
        for (const raw of liveEvents) {
            const incoming = fromLiveEvent(raw, currentSimTimestamp);
            this.merge(incoming);
        }
    }

    /**
     * Replaces forecast-sourced events with a freshly regenerated batch.
     * Per the agreed design, the forecast worker regenerates its FULL
     * 7-day horizon from live state every simulated hour — it does not
     * incrementally extend. So on each forecast completion, we:
     *   1. Drop old PREDICTED entries that are no longer represented
     *      in the new forecast (they've been superseded by a fresh run
     *      that reflects any scenario edits, injected satellites, etc.)
     *   2. Merge in the new forecast's events
     * ACTIVE and COMPLETED entries (sourced from the live detector, or
     * already promoted from an earlier forecast) are left untouched —
     * only PREDICTED, forecast-sourced entries are subject to full
     * replacement, since those are exactly what "regenerate from
     * current state" is meant to keep fresh.
     */
    public replaceForecastEvents(
        forecastEvents: ForecastConjunctionEvent[]
    ): void {
        const newPairKeys = new Set(
            forecastEvents.map((e) => buildPairKey(e.satelliteAId, e.satelliteBId))
        );

        for (const [key, existing] of this.events) {
            if (
                existing.source === 'FORECAST' &&
                existing.status === 'PREDICTED' &&
                !newPairKeys.has(key)
            ) {
                this.events.delete(key);
            }
        }

        for (const raw of forecastEvents) {
            const incoming = fromForecastEvent(raw);
            this.merge(incoming);
        }
    }

    /**
     * Merges one incoming event into the store. If a record already
     * exists for this pair, its firstDetectedAt is preserved (the pair's
     * lifecycle "began" whenever it was FIRST seen, by either system)
     * and everything else is updated to the incoming values — this
     * mirrors the same "preserve firstDetectedAt, update the rest" rule
     * already locked for the forecast worker's own internal merge.
     *
     * One exception: a LIVE update should never be overwritten by a
     * lower-fidelity FORECAST update for the same pair at roughly the
     * same time — live detection (full RK4 state, short lookahead) is
     * strictly more accurate than a forecast sample. So forecast data
     * only overwrites an existing LIVE record if the existing record's
     * TCA has already fully passed relative to the new one (i.e. this
     * is actually a distinct, later encounter, not the same one).
     */
    private merge(incoming: UnifiedConjunctionEvent): void {
        const existing = this.events.get(incoming.pairKey);

        if (!existing) {
            this.events.set(incoming.pairKey, incoming);
            return;
        }

        const sameEncounter =
            Math.abs(existing.tcaTimestamp - incoming.tcaTimestamp) < 3600; // within 1hr = same encounter

        if (existing.source === 'LIVE' && incoming.source === 'FORECAST' && sameEncounter) {
            // Live data already covers this exact encounter more accurately — ignore the forecast update.
            return;
        }

        this.events.set(incoming.pairKey, {
            ...incoming,
            firstDetectedAt: Math.min(existing.firstDetectedAt, incoming.firstDetectedAt),
        });
    }

    /**
     * Returns all events with status AND Pc freshly re-derived against
     * the given simulation timestamp and current satellite catalog.
     * This is the ONLY way status or Pc should ever be read — never
     * trust a stored .status or .pc field directly, since time may have
     * advanced and satellite state may have changed since the event was
     * last written.
     *
     * @param satellites Current live catalog — used to look up physical
     *   properties (hard-body radius) for the Pc calculation. Pc comes
     *   back undefined for a pair if either satellite is missing from
     *   this list (e.g. a pruned synthetic object).
     */
    public getAll(
        currentSimTimestamp: number,
        satellites: Satellite[]
    ): UnifiedConjunctionEvent[] {
        const satMap = new Map(satellites.map((s) => [s.id, s]));

        return Array.from(this.events.values()).map((event) => {
            const satA = satMap.get(event.satelliteAId);
            const satB = satMap.get(event.satelliteBId);

            const pc = satA && satB
                ? computeCollisionProbability(event, satA, satB, currentSimTimestamp)
                : undefined;

            return {
                ...event,
                status: deriveStatus(event.tcaTimestamp, currentSimTimestamp),
                pc,
            };
        });
    }

    /** Removes COMPLETED events older than the given retention window, to bound memory over long sessions. */
    public pruneCompleted(
        currentSimTimestamp: number,
        retentionSeconds: number = 86_400 // keep completed events for 1 sim day by default
    ): void {
        for (const [key, event] of this.events) {
            const status = deriveStatus(event.tcaTimestamp, currentSimTimestamp);
            if (status === 'COMPLETED' && currentSimTimestamp - event.tcaTimestamp > retentionSeconds) {
                this.events.delete(key);
            }
        }
    }

    public clear(): void {
        this.events.clear();
    }
}