import { expect, test } from '@playwright/test';
import { EARTH_MU } from '../src/config/constants';
import { OFFLINE_CATALOG_V1 } from '../src/data/fixtures/offlineCatalog';
import { GravityForce } from '../src/core/physics/forces/GravityForce';
import { propagateRK4 } from '../src/core/physics/propagator';
import { coarseFilterCandidates, deriveOrbitalElements } from '../src/simulation/ConjunctionCoarseFilter';
import { ConjunctionDetector } from '../src/simulation/ConjunctionDetector';
import type { Satellite } from '../src/models/satellite';

test('tuple states yield finite orbital elements in three distinct regimes', () => {
    const elements = OFFLINE_CATALOG_V1.map((sat) => deriveOrbitalElements(sat, EARTH_MU));
    expect(elements.map(({ regime }) => regime)).toEqual(['LEO', 'MEO', 'GEO']);
    for (const orbit of elements) {
        expect(Number.isFinite(orbit.semiMajorAxisMeters)).toBe(true);
        expect(orbit.apogeeAltitudeMeters).toBeGreaterThanOrEqual(orbit.perigeeAltitudeMeters);
    }
    expect(coarseFilterCandidates(OFFLINE_CATALOG_V1, EARTH_MU)).toEqual([]);
});

test('gravity propagation advances a state without mutating its input', () => {
    const initial = structuredClone(OFFLINE_CATALOG_V1[0].state);
    const result = propagateRK4(initial, {}, 60, [new GravityForce()]);

    expect(initial).toEqual(OFFLINE_CATALOG_V1[0].state);
    expect(result.epoch).toBe(60);
    expect(result.position[0]).toBeLessThan(initial.position[0]);
    expect(result.position.every(Number.isFinite)).toBe(true);
});

test('a same-regime pair reports the expected linear closest approach', () => {
    const first: Satellite = {
        id: 'a', name: 'A',
        state: { position: [6_800_000, 0, 0], velocity: [0, 7_600, 0], epoch: 0 },
    };
    const second: Satellite = {
        id: 'b', name: 'B',
        state: { position: [6_800_000, 1_000, 100], velocity: [0, 7_590, 0], epoch: 0 },
    };

    const events = new ConjunctionDetector().detect([first, second], 50);
    expect(events).toHaveLength(1);
    expect(events[0].timeToClosestApproachSeconds).toBeCloseTo(100);
    expect(events[0].missDistanceMeters).toBeCloseTo(100);
    expect(events[0].simulationTimestamp).toBe(50);

    second.state.velocity[1] = 7_610;
    expect(new ConjunctionDetector().detect([first, second], 50)).toEqual([]);
});
