import { expect, test } from '@playwright/test';
import { EARTH_MU, EARTH_EQUATORIAL_RADIUS, EARTH_J2, EARTH_RADIUS, EARTH_ROTATION_RATE, MOON_MU } from '../src/config/constants';
import { dot, cross, magnitude, subtract } from '../src/core/math/vector';
import { GravityForce } from '../src/core/physics/forces/GravityForce';
import { J2Force } from '../src/core/physics/forces/J2Force';
import { AtmosphericDragForce } from '../src/core/physics/forces/AtmosphericDragForce';
import { SolarRadiationPressure, sunlightFraction } from '../src/core/physics/forces/SolarRadiationPressure';
import { MoonGravityForce, SunGravityForce } from '../src/core/physics/forces/ThirdBodyForces';
import { getSunPosition } from '../src/core/ephemeris/sunEphemeris';
import { getMoonPosition } from '../src/core/ephemeris/moonEphemeris';
import { propagateOrbit, propagateRK4 } from '../src/core/physics/propagator';
import { validOrbitalState } from '../src/core/physics/orbitState';
import { TimeController } from '../src/simulation/TimeController';
import type { OrbitalState } from '../src/models/satellite';

const epoch = 946728000;
function kepler(a: number, e: number, dt: number): OrbitalState {
    const n = Math.sqrt(EARTH_MU / a ** 3);
    const mean = (n * dt) % (2 * Math.PI);
    let anomaly = mean;
    for (let i = 0; i < 10; i++) anomaly -= (anomaly - e * Math.sin(anomaly) - mean) / (1 - e * Math.cos(anomaly));
    const beta = Math.sqrt(1 - e ** 2);
    const edot = n / (1 - e * Math.cos(anomaly));
    return { epoch: epoch + dt, position: [a * (Math.cos(anomaly) - e), a * beta * Math.sin(anomaly), 0],
        velocity: [-a * edot * Math.sin(anomaly), a * beta * edot * Math.cos(anomaly), 0] };
}

function energy(s: OrbitalState): number { return dot(s.velocity, s.velocity) / 2 - EARTH_MU / magnitude(s.position); }

for (const [label, a, e] of [['LEO circular', 6_900_000, 0], ['LEO eccentric', 8_200_000, 0.16],
    ['MEO eccentric', 26_560_000, 0.10], ['GEO circular', 42_164_000, 0]] as const) {
    test(`${label}: seven-day propagation agrees with analytic Kepler motion`, () => {
        const initial = kepler(a, e, 0);
        const duration = 7 * 86400;
        const expected = kepler(a, e, duration);
        const result = propagateOrbit(initial, {}, duration, [new GravityForce()]);
        const positionError = magnitude(subtract(result.position, expected.position));
        const speedError = magnitude(subtract(result.velocity, expected.velocity));
        const angularError = magnitude(subtract(cross(initial.position, initial.velocity), cross(result.position, result.velocity)))
            / magnitude(cross(initial.position, initial.velocity));
        const energyError = Math.abs((energy(result) - energy(initial)) / energy(initial));
        console.log(label, { positionError, speedError, angularError, energyError });
        expect(positionError).toBeLessThan(2);
        expect(speedError).toBeLessThan(0.003);
        expect(angularError).toBeLessThan(1e-8);
        expect(energyError).toBeLessThan(1e-8);
    });
}

test('step convergence improves on the previous 60 s RK4 propagation', () => {
    const state = kepler(8_200_000, 0.16, 0);
    const expected = kepler(8_200_000, 0.16, 86400);
    const forces = [new GravityForce()];
    let plain = state;
    for (let i = 0; i < 1440; i++) plain = propagateRK4(plain, {}, 60, forces);
    const error = (s: OrbitalState) => magnitude(subtract(s.position, expected.position));
    const coarse = error(propagateOrbit(state, {}, 86400, forces, 60));
    const fine = error(propagateOrbit(state, {}, 86400, forces, 30));
    console.log('step convergence (m)', { plain: error(plain), coarse, fine });
    expect(fine).toBeLessThan(coarse / 10);
    expect(fine).toBeLessThan(error(plain) / 100);
});

test('gravity and J2 follow independent equatorial and polar analytical values', () => {
    const r = 7_000_000;
    const equator = kepler(r, 0, 0);
    const pole = { ...equator, position: [0, 0, r] } satisfies OrbitalState;
    const gravity = new GravityForce().calculateAcceleration(equator);
    const factor = 1.5 * EARTH_J2 * EARTH_MU * EARTH_EQUATORIAL_RADIUS ** 2 / r ** 4;
    expect(gravity[0]).toBeCloseTo(-EARTH_MU / r ** 2, 13);
    expect(new J2Force().calculateAcceleration(equator)[0]).toBeCloseTo(-factor, 13);
    expect(new J2Force().calculateAcceleration(pole)[2]).toBeCloseTo(2 * factor, 13);
});

test('drag uses the co-rotating velocity, and SRP points away from the Sun', () => {
    const state = kepler(EARTH_RADIUS + 410_000, 0, 0);
    const drag = new AtmosphericDragForce();
    const stationary = { ...state, velocity: [0, state.position[0] * EARTH_ROTATION_RATE, 0] } satisfies OrbitalState;
    expect(magnitude(drag.calculateAcceleration(stationary, {}))).toBe(0);
    expect(drag.calculateAcceleration(state, {})[1]).toBeLessThan(0);
    expect(drag.calculateAcceleration({ ...stationary, velocity: [0, 0, 0] }, {})[1]).toBeGreaterThan(0);
    const sun = getSunPosition(epoch);
    const position = sun.map((x) => x * 7e6 / magnitude(sun)) as OrbitalState['position'];
    expect(sunlightFraction(position, sun)).toBe(1);
    const night = position.map((x) => -x) as OrbitalState['position'];
    expect(sunlightFraction(night, sun)).toBe(0);
    expect(dot(new SolarRadiationPressure().calculateAcceleration({ ...state, position }, {}, epoch), sun)).toBeLessThan(0);
    const partial = sunlightFraction([-42_000_000, EARTH_RADIUS, 0], [149_597_870_700, 0, 0]);
    expect(partial).toBeGreaterThan(0);
    expect(partial).toBeLessThan(1);
});

test('third-body tide agrees with the direct-minus-indirect acceleration and changes with epoch', () => {
    const state = kepler(7_000_000, 0, 0);
    const moon = getMoonPosition(epoch);
    const delta = subtract(moon, state.position);
    const expected = delta.map((value, i) => MOON_MU * (value / magnitude(delta) ** 3 - moon[i] / magnitude(moon) ** 3));
    const actual = new MoonGravityForce().calculateAcceleration(state, {}, epoch);
    actual.forEach((value, i) => expect(value).toBeCloseTo(expected[i], 16));
    expect(magnitude(subtract(getMoonPosition(epoch + 86400), moon))).toBeGreaterThan(10_000_000);
    const solar = new SunGravityForce().calculateAcceleration(state, {}, epoch);
    expect(magnitude(solar)).toBeGreaterThan(1e-8);
    expect(magnitude(solar)).toBeLessThan(1e-5);
});

test('clock keeps a fixed origin and retains sub-millisecond frame remainder', () => {
    const clock = new TimeController();
    clock.reset(epoch);
    clock.setTimeScale(1);
    clock.syncFrameTime(100);
    expect(clock.computeSteps(100.5)).toEqual([]);
    const steps = clock.computeSteps(101.5);
    expect(steps[0]).toBeCloseTo(0.0015);
    steps.forEach((step) => clock.advanceTime(step));
    expect(clock.getEpoch()).toBeCloseTo(0.0015);
    expect(clock.getSimulationTimestamp() - epoch).toBeCloseTo(0.0015, 6);
    expect(validOrbitalState({ ...kepler(7e6, 0, 0), epoch: NaN })).toBe(false);
});

test('inclined J2 conserves the axisymmetric energy and axial angular momentum', () => {
    const initial = kepler(7_500_000, 0.04, 0);
    const inclination = 63 * Math.PI / 180;
    initial.velocity = [0, initial.velocity[1] * Math.cos(inclination), initial.velocity[1] * Math.sin(inclination)];
    const effectiveEnergy = (s: OrbitalState) => {
        const radius = magnitude(s.position);
        return energy(s) + EARTH_MU * EARTH_J2 * EARTH_EQUATORIAL_RADIUS ** 2 / (2 * radius ** 3)
            * (3 * (s.position[2] / radius) ** 2 - 1);
    };
    const forces = [new GravityForce(), new J2Force()];
    const final = propagateOrbit(initial, {}, 86400, forces);
    const reference = propagateOrbit(initial, {}, 86400, forces, 6);
    const h0 = cross(initial.position, initial.velocity)[2];
    const h1 = cross(final.position, final.velocity)[2];
    const e0 = effectiveEnergy(initial);
    expect(Math.abs((e0 - effectiveEnergy(final)) / e0)).toBeLessThan(1e-9);
    expect(Math.abs((h1 - h0) / h0)).toBeLessThan(1e-9);
    expect(magnitude(subtract(final.position, reference.position))).toBeLessThan(0.2);
});
