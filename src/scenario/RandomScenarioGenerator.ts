import { SimulationEngine } from '../simulation/SimulationEngine';
import { solveInterceptState } from './ScenarioSimulator';
import { buildPairKey } from '../models/conjunctionLifecycle';
import type { Satellite } from '../models/satellite';
import type { ApproachGeometry, WeightedOption } from './types';
import { add, scale, cross, normalize, type Vector3D } from '../core/math/vector';

const GEOMETRIES: ApproachGeometry[] = ['crossing', 'head-on', 'retrograde'];

function mulberry32(seed: number): () => number {
    let state = seed;
    return () => {
        state |= 0;
        state = (state + 0x6D2B79F5) | 0;
        let t = Math.imul(state ^ (state >>> 15), 1 | state);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

function randomInRange(rng: () => number, [min, max]: [number, number]): number {
    return min + rng() * (max - min);
}

function pickWeighted<T>(rng: () => number, options: WeightedOption<T>[]): WeightedOption<T> {
    const total = options.reduce((sum, o) => sum + o.weight, 0);
    let roll = rng() * total;
    for (const o of options) {
        roll -= o.weight;
        if (roll <= 0) return o;
    }
    return options[options.length - 1];
}

/** Named TCA windows — shared by both Manual (pick one directly) and Random (weighted roll) modes. */
export const TCA_WINDOW_OPTIONS: WeightedOption<[number, number]>[] = [
    { label: '1–5 hrs',   value: [1 * 3600, 5 * 3600],   weight: 25 },
    { label: '10–24 hrs', value: [10 * 3600, 24 * 3600], weight: 25 },
    { label: '1–3 days',  value: [1 * 86400, 3 * 86400], weight: 25 },
    { label: '4–7 days',  value: [4 * 86400, 7 * 86400], weight: 25 },
];

/** Named miss-distance bands, matching the project's own Watch/Warning/Critical thresholds. */
export const MISS_DISTANCE_OPTIONS: WeightedOption<[number, number]>[] = [
    { label: 'Critical (<200m)',   value: [50, 200],    weight: 34 },
    { label: 'Warning (200m–1km)', value: [200, 1000],  weight: 33 },
    { label: 'Watch (1km–5km)',    value: [1000, 5000], weight: 33 },
];

export const COLLISION_COUNT_OPTIONS: WeightedOption<number>[] = [
    { label: '1', value: 1, weight: 70 },
    { label: '2', value: 2, weight: 20 },
    { label: '3', value: 3, weight: 10 },
];

function generateFillerSatellite(
    target: Satellite,
    offsetMeters: number,
    rng: () => number
): { position: Vector3D; velocity: Vector3D } {
    const velUnit = normalize(target.state.velocity);
    const arbitraryRef: Vector3D = rng() > 0.5 ? [0, 1, 0] : [1, 0, 0];
    const perpendicular = normalize(cross(velUnit, arbitraryRef));
    const offsetPosition = add(target.state.position, scale(perpendicular, offsetMeters));
    return { position: offsetPosition, velocity: target.state.velocity };
}

interface ColliderResult {
    targetId: string; targetName: string; tcaOffsetSeconds: number;
    missDistanceMeters: number; closingSpeedMps: number; approachGeometry: ApproachGeometry;
}

interface ScenarioResult {
    success: boolean;
    reason?: string;
    colliders?: ColliderResult[];
    fillerCount?: number;
}

/**
 * Shared execution core — given a resolved list of (count, tcaRange,
 * missDistanceRange) already decided (either picked directly by Manual
 * mode, or rolled by Random mode's weighted sampler), builds and
 * injects the actual satellites. Neither mode duplicates this logic.
 */
function executeScenario(
    collisionCount: number,
    tcaRange: [number, number],
    missDistanceRange: [number, number],
    clusterWindowSeconds: number,
    closingSpeedRangeMps: [number, number],
    totalSyntheticCount: number,
    rng: () => number
): ScenarioResult {
    const engine = SimulationEngine.getInstance();
    const realTargets = engine.getSatellites().filter((s) => !s.isSynthetic);

    if (realTargets.length === 0) {
        return { success: false, reason: 'No real satellites in catalog yet.' };
    }

    const baseTca = randomInRange(rng, tcaRange);
    const usedTargetIds = new Set<string>();
    const colliderResults: ColliderResult[] = [];

    for (let i = 0; i < collisionCount; i++) {
        const tcaOffsetSeconds =
            i === 0 ? baseTca : Math.max(60, baseTca + (rng() * 2 - 1) * clusterWindowSeconds);

        let target: Satellite | undefined;
        for (let attempt = 0; attempt < realTargets.length; attempt++) {
            const candidate = realTargets[Math.floor(rng() * realTargets.length)];
            if (!usedTargetIds.has(candidate.id)) { target = candidate; break; }
        }
        if (!target) target = realTargets[Math.floor(rng() * realTargets.length)];
        usedTargetIds.add(target.id);

        const missDistanceMeters = randomInRange(rng, missDistanceRange);
        const closingSpeedMps = randomInRange(rng, closingSpeedRangeMps);
        const approachGeometry = GEOMETRIES[Math.floor(rng() * GEOMETRIES.length)];

        const params = { targetId: target.id, tcaOffsetSeconds, missDistanceMeters, closingSpeedMps, approachGeometry };

        try {
            const solved = solveInterceptState(target, params, engine.getForceModels(), engine.getSimulationTimestamp());
            const colliderId = `synth-collider-${Date.now()}-${i}`;
            const scenarioId = buildPairKey(target.id, colliderId);

            const colliderSatellite: Satellite = {
                id: colliderId,
                name: `SYNTH-COLLIDER-${i + 1}`,
                isSynthetic: true,
                scenarioId,
                state: { position: solved.position, velocity: solved.velocity, epoch: engine.getSimulationTimestamp() },
                properties: target.properties ?? { mass: 500 },
            };

            if (engine.injectSynthetic(colliderSatellite)) {
                colliderResults.push({ targetId: target.id, targetName: target.name, tcaOffsetSeconds, missDistanceMeters, closingSpeedMps, approachGeometry });
            } else {
                return { success: colliderResults.length > 0, reason: 'Synthetic cap reached mid-batch.', colliders: colliderResults };
            }
        } catch (err) {
            console.warn(`Collider ${i + 1} skipped: ${err instanceof Error ? err.message : String(err)}`);
        }
    }

    if (colliderResults.length === 0) {
        return { success: false, reason: 'All sampled collider parameters produced invalid trajectories — try again.' };
    }

    const fillerTarget = Math.max(0, totalSyntheticCount - colliderResults.length);
    let fillersInjected = 0;

    for (let i = 0; i < fillerTarget; i++) {
        const target = realTargets[Math.floor(rng() * realTargets.length)];
        const offsetMeters = randomInRange(rng, [5000, 20000]);
        const fillerState = generateFillerSatellite(target, offsetMeters, rng);
        const fillerId = `synth-filler-${Date.now()}-${i}`;

        const fillerSatellite: Satellite = {
            id: fillerId,
            name: `SYNTH-FILLER-${String(i + 1).padStart(2, '0')}`,
            isSynthetic: true,
            scenarioId: `filler::${fillerId}`,
            state: { position: fillerState.position, velocity: fillerState.velocity, epoch: engine.getSimulationTimestamp() },
            properties: target.properties ?? { mass: 500 },
        };

        if (engine.injectSynthetic(fillerSatellite)) fillersInjected++;
        else break;
    }

    engine.forceImmediateCheck();
    return { success: true, colliders: colliderResults, fillerCount: fillersInjected };
}

/**
 * MANUAL mode — you pick collision count, TCA window, and miss-distance
 * band directly. No weighting, no chance involved in those three
 * choices. The only randomness left is WHICH real satellite gets
 * targeted and the exact geometry/value within your chosen band —
 * unavoidable, since you're not naming specific satellites by ID.
 */
export function generateManualScenario(
    collisionCount: number,
    tcaRange: [number, number],
    missDistanceRange: [number, number],
    totalSyntheticCount: number = 5
): ScenarioResult {
    const rng = mulberry32(Date.now());
    return executeScenario(collisionCount, tcaRange, missDistanceRange, 1800, [500, 3000], totalSyntheticCount, rng);
}

/**
 * RANDOM mode — collision count, TCA window, and miss-distance band are
 * ALL rolled from weighted tables, not chosen. Existing weighted
 * behavior, unchanged in spirit from before.
 */
export function generateWeightedCollisionScenario(
    totalSyntheticCount: number,
    collisionCountOptions: WeightedOption<number>[],
    tcaWindowOptions: WeightedOption<[number, number]>[],
    missDistanceOptions: WeightedOption<[number, number]>[],
    clusterWindowSeconds: number,
    closingSpeedRangeMps: [number, number],
    seed: number
): ScenarioResult {
    const rng = mulberry32(seed);
    const collisionCount = pickWeighted(rng, collisionCountOptions).value;
    const tcaRange = pickWeighted(rng, tcaWindowOptions).value;
    const missDistanceRange = pickWeighted(rng, missDistanceOptions).value;
    return executeScenario(collisionCount, tcaRange, missDistanceRange, clusterWindowSeconds, closingSpeedRangeMps, totalSyntheticCount, rng);
}