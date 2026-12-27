import type { ForecastSettings } from '../config/conjunctionConfig';
import { validForecastSettings } from '../config/conjunctionConfig';
import { SIM_DEFAULT_CONFIG } from '../config/simConfig';
import { assumedCollisionProbability } from '../core/physics/CollisionProbability';
import { createForceModels } from '../core/physics/forces/forceFactory';
import { validCartesianState, validOrbitalState, validateCatalog } from '../core/physics/orbitState';
import { propagateOrbit } from '../core/physics/propagator';
import type { ConjunctionEvent } from '../models/conjunction';
import { buildPairKey } from '../models/conjunctionLifecycle';
import type { Satellite } from '../models/satellite';
import { screenHulls } from './ConjunctionCoarseFilter';
import { bezierControls, separationMinima } from './ConjunctionDetector';

export interface ForecastRequest {
    revision: number;
    snapshotId: number;
    satellites: Satellite[];
    start: number;
    settings: ForecastSettings;
    enabledForces: string[];
}

export interface ForecastResult {
    events: ConjunctionEvent[];
    rejected: string[];
    candidateChecks: number;
    segments: number;
}

export type ForecastReply = Pick<ForecastRequest, 'revision' | 'snapshotId'> & (
    { kind: 'progress'; fraction: number }
    | { kind: 'complete'; result: ForecastResult }
    | { kind: 'failed'; message: string }
);

export function runConjunctionForecast(
    request: ForecastRequest, progress: (fraction: number) => void = () => {}
): ForecastResult {
    const { start, settings, enabledForces } = request;
    if (!Number.isFinite(start) || !validForecastSettings(settings)) throw new RangeError('Invalid forecast settings');
    const { objects, rejected } = validateCatalog(request.satellites, start);
    let current = objects;
    const forces = createForceModels(enabledForces);
    const events: ConjunctionEvent[] = [];
    let candidateChecks = 0;
    const segments = Math.ceil(settings.horizonSeconds / settings.stepSeconds);
    const progressInterval = Math.max(1, Math.ceil(segments / 50));
    for (let i = 0; i < segments && current.length > 1; i++) {
        const t0 = i * settings.stepSeconds;
        const t1 = Math.min(settings.horizonSeconds, (i + 1) * settings.stepSeconds);
        const dt = t1 - t0;
        const next: Satellite[] = [];
        const tracks = new Map<string, { satellite: Satellite; controls: ReturnType<typeof bezierControls> }>();
        for (const satellite of current) {
            const state = propagateOrbit(satellite.state, satellite.properties ?? SIM_DEFAULT_CONFIG.defaultProperties, dt, forces);
            if (!validCartesianState(state) || (enabledForces.includes('Central Gravity') && !validOrbitalState(state))) {
                rejected.push(satellite.id);
                continue;
            }
            next.push({ ...satellite, state: { ...state, epoch: start + t1 } });
            tracks.set(satellite.id, { satellite, controls: bezierControls(satellite.state, state, dt) });
        }
        const hulls = Array.from(tracks, ([satelliteId, { controls }]) => ({ satelliteId, points: controls }));
        const candidates = screenHulls(hulls, settings.distanceMeters + 0.01, start + t0, start + t1);
        candidateChecks += candidates.length;
        for (const { satelliteAId, satelliteBId } of candidates) {
            const a = tracks.get(satelliteAId)!;
            const b = tracks.get(satelliteBId)!;
            for (const minimum of separationMinima(a.controls, b.controls, dt, i === 0, i === segments - 1)) {
                if (minimum.separation > settings.distanceMeters) continue;
                const elapsed = Math.min(settings.horizonSeconds, t0 + minimum.fraction * dt);
                const tcaTimestamp = start + elapsed;
                const pc = settings.useAssumedCovariance
                    ? assumedCollisionProbability(minimum.separation, minimum.speed, minimum.boundary, elapsed, a.satellite, b.satellite)
                    : { pcProvenance: 'Covariance unavailable' };
                events.push({
                    id: JSON.stringify([buildPairKey(satelliteAId, satelliteBId), tcaTimestamp]),
                    satelliteAId, satelliteBId, tcaTimestamp,
                    missDistanceMeters: minimum.separation, relativeVelocityMps: minimum.speed,
                    riskScore: Math.round(100 * (1 - minimum.separation / settings.distanceMeters) ** 2),
                    boundary: minimum.boundary, ...pc,
                });
            }
        }
        current = next;
        if ((i + 1) % progressInterval === 0) progress((i + 1) / segments);
    }
    return { events: events.sort((a, b) => a.tcaTimestamp - b.tcaTimestamp),
        rejected, candidateChecks, segments };
}
