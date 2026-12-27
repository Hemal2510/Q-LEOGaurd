import { expect, test } from '@playwright/test';
import { EARTH_MU } from '../src/config/constants';
import { OFFLINE_CATALOG_V1 } from '../src/data/fixtures/offlineCatalog';
import { GravityForce } from '../src/core/physics/forces/GravityForce';
import { propagateRK4 } from '../src/core/physics/propagator';
import { deriveOrbitalElements, screenHulls } from '../src/simulation/ConjunctionCoarseFilter';

test('tuple states yield finite orbital elements in three distinct regimes', () => {
    const elements = OFFLINE_CATALOG_V1.map((sat) => deriveOrbitalElements(sat, EARTH_MU));
    expect(elements.map(({ regime }) => regime)).toEqual(['LEO', 'MEO', 'GEO']);
    for (const orbit of elements) {
        expect(Number.isFinite(orbit.semiMajorAxisMeters)).toBe(true);
        expect(orbit.apogeeAltitudeMeters).toBeGreaterThanOrEqual(orbit.perigeeAltitudeMeters);
    }
    expect(screenHulls(OFFLINE_CATALOG_V1.map((s) => ({ satelliteId: s.id, points: [s.state.position] })), 5000)).toEqual([]);
});

test('gravity propagation advances a state without mutating its input', () => {
    const initial = structuredClone(OFFLINE_CATALOG_V1[0].state);
    const result = propagateRK4(initial, {}, 60, [new GravityForce()]);

    expect(initial).toEqual(OFFLINE_CATALOG_V1[0].state);
    expect(result.epoch).toBe(initial.epoch + 60);
    expect(result.position[0]).toBeLessThan(initial.position[0]);
    expect(result.position.every(Number.isFinite)).toBe(true);
});
