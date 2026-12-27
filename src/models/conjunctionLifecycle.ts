import type { ConjunctionEvent } from './conjunction';

export type ConjunctionStatus = 'PREDICTED' | 'ACTIVE' | 'COMPLETED';
export interface UnifiedConjunctionEvent extends ConjunctionEvent {
    pairKey: string;
    status: ConjunctionStatus;
}

export function buildPairKey(a: string, b: string): string {
    return JSON.stringify([a, b].sort());
}

export function deriveStatus(tca: number, now: number): ConjunctionStatus {
    if (tca - now > 60) return 'PREDICTED';
    if (now - tca > 60) return 'COMPLETED';
    return 'ACTIVE';
}
