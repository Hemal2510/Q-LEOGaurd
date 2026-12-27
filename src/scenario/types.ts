import type { Vector3D } from '../core/math/vector';

export type ApproachGeometry = 'head-on' | 'crossing' | 'retrograde';

export interface ScenarioParams {
    targetId: string;
    tcaOffsetSeconds: number;
    missDistanceMeters: number;
    closingSpeedMps: number;
    approachGeometry: ApproachGeometry;
}

export interface SyntheticStateVector {
    position: Vector3D;
    velocity: Vector3D;
}

export interface BenchmarkScenario {
    id: string;
    name: string;
    description: string;
    satellites: ScenarioParams[];
}

export interface RandomScenarioConfig {
    satelliteCount: number;
    targetSelection: 'fixed' | 'random';
    fixedTargetId?: string;
    tcaRangeSeconds: [number, number];
    missDistanceRangeMeters: [number, number];
    closingSpeedRangeMps: [number, number];
    seed: number;
}

export interface CollisionCountWeight {
    count: number;   // 1, 2, or 3
    weight: number;  // relative weight, doesn't need to sum to 1 — normalized internally
}

export interface WeightedCollisionConfig {
    totalSyntheticCount: number;              // includes colliders + fillers
    collisionCountWeights: CollisionCountWeight[];
    tcaRangeSeconds: [number, number];         // e.g. [3600, 7*24*3600] → 1hr to 7 days
    clusterWindowSeconds: number;              // how close together multiple colliders' TCAs are
    missDistanceRangeMeters: [number, number];
    closingSpeedRangeMps: [number, number];
    seed: number;
}

export interface WeightedOption<T> {
    label: string;
    value: T;
    weight: number;
}