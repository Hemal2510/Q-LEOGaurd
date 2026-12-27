import type { ConjunctionEvent } from '../models/conjunction';
import { buildPairKey, deriveStatus, type UnifiedConjunctionEvent } from '../models/conjunctionLifecycle';

export class ConjunctionStore {
    private events: ConjunctionEvent[] = [];

    public replaceForecastEvents(incoming: ConjunctionEvent[], start: number): void {
        const prior = new Map<string, ConjunctionEvent[]>();
        for (const event of this.events) {
            const pair = buildPairKey(event.satelliteAId, event.satelliteBId);
            const group = prior.get(pair) ?? [];
            group.push(event);
            prior.set(pair, group);
        }
        const used = new Set<string>();
        const updated = incoming.map((event) => {
            const list = prior.get(buildPairKey(event.satelliteAId, event.satelliteBId)) ?? [];
            const matched = list.reduce<ConjunctionEvent | undefined>((best, candidate) => {
                const delta = Math.abs(candidate.tcaTimestamp - event.tcaTimestamp);
                if (candidate.boundary !== event.boundary || used.has(candidate.id) || delta > 10) return best;
                return !best || delta < Math.abs(best.tcaTimestamp - event.tcaTimestamp) ? candidate : best;
            }, undefined);
            if (!matched) return event;
            used.add(matched.id);
            return { ...event, id: matched.id };
        });
        this.events = [...this.events.filter((event) => !used.has(event.id) && !event.boundary
            && event.tcaTimestamp < start && event.tcaTimestamp >= start - 86400), ...updated];
    }

    public getAll(now: number): UnifiedConjunctionEvent[] {
        return this.events.map((event) => ({ ...event, pairKey: buildPairKey(event.satelliteAId, event.satelliteBId),
            status: deriveStatus(event.tcaTimestamp, now) }));
    }

    public clear(): void { this.events = []; }
}
