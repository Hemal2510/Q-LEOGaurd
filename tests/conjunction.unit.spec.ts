import { expect, test } from '@playwright/test';
import { EARTH_MU } from '../src/config/constants';
import { isDockedPair } from '../src/config/dockedObjectGroups';
import { DEFAULT_FORECAST } from '../src/config/conjunctionConfig';
import type { Satellite } from '../src/models/satellite';
import type { Vector3D } from '../src/core/math/vector';
import { runConjunctionForecast, type ForecastRequest } from '../src/simulation/ConjunctionForecastWorker';
import { screenHulls } from '../src/simulation/ConjunctionCoarseFilter';
import { separationMinima, type Cubic } from '../src/simulation/ConjunctionDetector';
import { ForecastJob } from '../src/simulation/ForecastJob';
import { ConjunctionStore } from '../src/simulation/Conjunctionstore';
import { isotropicDiscProbability } from '../src/core/physics/CollisionProbability';

const start = 1_735_689_600;
function object(id: string, position: Vector3D, velocity: Vector3D): Satellite {
    return { id, name: id, state: { position, velocity, epoch: start } };
}
function request(satellites: Satellite[], horizonSeconds = 60, distanceMeters = 150,
    enabledForces: string[] = [], stepSeconds = 30): ForecastRequest {
    return { satellites, start, revision: 0, snapshotId: 1, enabledForces,
        settings: { ...DEFAULT_FORECAST, horizonSeconds, distanceMeters, stepSeconds } };
}

test('head-on and simultaneous conjunctions have analytical TCA, miss and relative velocity', () => {
    const objects = [
        object('A', [7e6, -180_000, 0], [0, 7500, 0]),
        object('B', [7e6, 180_000, 100], [0, -7500, 0]),
        object('C', [7e6, -180_000, 10_000], [0, 7500, 0]),
        object('D', [7e6, 180_000, 10_120], [0, -7500, 0]),
        object('far', [8e6, 0, 0], [0, 0, 0]),
    ];
    const { events, candidateChecks } = runConjunctionForecast(request(objects));
    expect(events).toHaveLength(2);
    expect(candidateChecks).toBe(2);
    expect(events[0].tcaTimestamp - start).toBeCloseTo(24, 6);
    expect(events.map((event) => event.missDistanceMeters)).toEqual([100, 120]);
    expect(events[0].relativeVelocityMps).toBeCloseTo(15_000, 6);
    expect(events[0].pc).toBeUndefined();
});

test('slow, co-moving, already-close and diverging objects and fractional forecast endpoints', () => {
    const a = object('A', [7e6, 0, 0], [0, 0, 0]);
    const b = (y: number, speed: number) => object('B', [7e6, y, 10], [0, speed, 0]);
    const pass = (y: number, speed: number) => runConjunctionForecast(request([a, b(y, speed)], 30.25, 20)).events;
    expect(pass(5, 0.2)[0].tcaTimestamp).toBe(start);
    expect(pass(5, 0)[0].tcaTimestamp).toBe(start);
    expect(pass(5, -0.2)[0].tcaTimestamp - start).toBeCloseTo(25, 6);
    expect(pass(10, -0.2)[0].tcaTimestamp - start).toBeCloseTo(30.25, 6);
    expect(pass(10, -0.2)[0].boundary).toBe(true);
    expect(pass(1000, -0.2)).toEqual([]);
    expect(pass(6, -0.2)).toHaveLength(1);
});

test('repeated counter-rotating cross-regime encounters match circular Kepler reference', () => {
    const r1 = 8_370_500;
    const r2 = r1 + 1000;
    const angle = 0.2;
    const s1 = Math.sqrt(EARTH_MU / r1), s2 = Math.sqrt(EARTH_MU / r2);
    const a = object('P', [r1, 0, 0], [0, s1, 0]);
    const b = object('R', [r2 * Math.cos(angle), r2 * Math.sin(angle), 0],
        [s2 * Math.sin(angle), -s2 * Math.cos(angle), 0]);
    const forecast = request([a, b], 15_000, 1500, ['Central Gravity']);
    const { events } = runConjunctionForecast(forecast);
    const omega = s1 / r1 + s2 / r2;
    expect(events).toHaveLength(1 + Math.floor((forecast.settings.horizonSeconds * omega - angle) / (2 * Math.PI)));
    expect(new Set(events.map((event) => event.id)).size).toBe(events.length);
    events.forEach((event, i) => {
        const expectedTca = (angle + 2 * Math.PI * i) / omega;
        console.log('circular paired reference', { expectedTca, detected: event.tcaTimestamp - start, miss: event.missDistanceMeters });
        expect(Math.abs(event.tcaTimestamp - start - expectedTca)).toBeLessThan(0.01);
        expect(Math.abs(event.missDistanceMeters - 1000)).toBeLessThan(0.2);
        expect(event.relativeVelocityMps).toBeCloseTo(s1 + s2, 0);
    });
    const store = new ConjunctionStore();
    store.replaceForecastEvents(events, start);
    store.replaceForecastEvents(events.map((event) => ({ ...event, id: 'new-' + event.id, tcaTimestamp: event.tcaTimestamp + 1 })), start);
    expect(store.getAll(start).map((event) => event.id)).toEqual(events.map((event) => event.id));
});

test('an eccentric perigee passage matches an analytically seeded conjunction', () => {
    const r = 7e6;
    const a = 9e6;
    const e = 1 - r / a;
    const n = Math.sqrt(EARTH_MU / a ** 3);
    const expectedTca = 73;
    const mean = -n * expectedTca;
    let E = mean;
    for (let i = 0; i < 8; i++) E -= (E - e * Math.sin(E) - mean) / (1 - e * Math.cos(E));
    const beta = Math.sqrt(1 - e * e);
    const speed = Math.sqrt(EARTH_MU / r);
    const angle = speed * expectedTca / r;
    const elliptic = object('eccentric', [a * (Math.cos(E) - e), a * beta * Math.sin(E), 0],
        [-a * n * Math.sin(E) / (1 - e * Math.cos(E)), a * n * beta * Math.cos(E) / (1 - e * Math.cos(E)), 0]);
    const circular = object('circular', [r * Math.cos(angle), r * Math.sin(angle), 0],
        [speed * Math.sin(angle), -speed * Math.cos(angle), 0]);
    const { events } = runConjunctionForecast(request([elliptic, circular], 200, 100, ['Central Gravity']));
    expect(events).toHaveLength(1);
    expect(Math.abs(events[0].tcaTimestamp - start - expectedTca)).toBeLessThan(0.01);
    expect(events[0].missDistanceMeters).toBeLessThan(0.2);
});

test('fine search retains multiple local minima in one cubic and broad phase keeps every sampled pair', () => {
    // x(u) = (u - 0.2)(u - 0.5)(u - 0.8); y(u) = 0.1.
    const line: Cubic = [[-0.08, 0.1, 0], [0.14, 0.1, 0], [-0.14, 0.1, 0], [0.08, 0.1, 0]];
    const origin: Cubic = Array.from({ length: 4 }, () => [0, 0, 0]) as Cubic;
    const minima = separationMinima(line, origin, 1, false, false);
    expect(minima).toHaveLength(3);
    [0.2, 0.5, 0.8].forEach((fraction, i) => {
        expect(minima[i].fraction).toBeCloseTo(fraction, 7);
        expect(minima[i].separation).toBeCloseTo(0.1, 7);
    });
    const hulls = Array.from({ length: 33 }, (_, i) => ({
        satelliteId: String(i),
        points: Array.from({ length: 4 }, (_, j) =>
            [80 * Math.sin(i + j), 60 * Math.cos(2 * i + j), 11 * (i % 7) - j] as Vector3D),
    }));
    const pairs = new Set(screenHulls(hulls, 8).map(({ satelliteAId, satelliteBId }) =>
        [satelliteAId, satelliteBId].sort().join(':')));
    for (let sample = 0; sample <= 100; sample++) {
        const t = sample / 100;
        const point = hulls.map(({ points }) => points[0].map((_, axis) =>
            (1-t)**3 * points[0][axis] + 3*t*(1-t)**2 * points[1][axis] + 3*t*t*(1-t) * points[2][axis] + t**3 * points[3][axis]));
        for (let i = 0; i < point.length; i++) {
            for (let j = i + 1; j < point.length; j++) {
                if (Math.hypot(...point[i].map((x, k) => x - point[j][k])) <= 8) {
                    expect(pairs.has([String(i), String(j)].sort().join(':'))).toBe(true);
                }
            }
        }
    }
});

test('invalid or wrong-epoch objects are reported; stale replies cannot overwrite a replacement', () => {
    const invalid = object('invalid', [7e6, NaN, 0], [0, 0, 0]);
    const wrongEpoch = object('wrong epoch', [7e6, 500, 0], [0, 0, 0]);
    wrongEpoch.state.epoch -= 1;
    const result = runConjunctionForecast(request([invalid, wrongEpoch]));
    expect(result.rejected).toEqual(['invalid', 'wrong epoch']);
    const jobs = new ForecastJob();
    const first = jobs.start();
    const reply = { ...first, kind: 'complete', result } as const;
    jobs.invalidate();
    expect(jobs.accept(reply)).toBe(false);
    const second = jobs.start();
    expect(jobs.accept(reply)).toBe(false);
    expect(jobs.accept({ ...second, kind: 'progress', fraction: 0.5 })).toBe(true);
    expect(jobs.accept({ ...second, kind: 'failed', message: 'fixture' })).toBe(true);
    expect(jobs.accept({ ...second, kind: 'complete', result })).toBe(false);
});

test('isotropic Gaussian disc agrees with the centered analytic limit and Cartesian integration', () => {
    expect(isotropicDiscProbability(0, 50, 10)).toBeCloseTo(1 - Math.exp(-0.02), 13);
    let expected = 0;
    for (let x = -9.98; x < 10; x += 0.04) {
        for (let y = -9.98; y < 10; y += 0.04) {
            if (x*x + y*y <= 100) expected += Math.exp(-((x - 25)**2 + y*y) / 5000) * 0.04**2 / (2*Math.PI*2500);
        }
    }
    expect(isotropicDiscProbability(25, 50, 10)).toBeCloseTo(expected, 5);
});

test('docking exclusions apply only to documented intervals that cover the entire segment', () => {
    const group = { label: 'test', source: 'fixture manifest', satelliteIds: ['A', 'B'],
        startEpoch: start + 10, endEpoch: start + 30 };
    expect(isDockedPair('A', 'B', start + 10, start + 30, [group])).toBe(true);
    expect(isDockedPair('A', 'B', start, start + 30, [group])).toBe(false);
    expect(isDockedPair('A', 'C', start + 10, start + 30, [group])).toBe(false);
    expect(isDockedPair('A', 'B', start + 10, start + 30, [{ ...group, source: '' }])).toBe(false);
});
