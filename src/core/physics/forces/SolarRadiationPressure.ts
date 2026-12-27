import type { OrbitalState, PhysicalProperties } from '../../../models/satellite';
import { cross, dot, magnitude, scale, subtract, type Vector3D } from '../../math/vector';
import type { ForceModel } from './ForceModel';
import { ASTRONOMICAL_UNIT, EARTH_RADIUS, SOLAR_RADIATION_PRESSURE_1_AU, SUN_RADIUS } from '../../../config/constants';
import { getSunPosition } from '../../ephemeris/sunEphemeris';

/** Angular-disc overlap approximation with a uniformly bright solar disc. */
export function sunlightFraction(position: Vector3D, sun: Vector3D): number {
    const toEarth = scale(position, -1);
    const toSun = subtract(sun, position);
    const earth = Math.asin(Math.min(1, EARTH_RADIUS / magnitude(toEarth)));
    const solar = Math.asin(Math.min(1, SUN_RADIUS / magnitude(toSun)));
    const separation = Math.atan2(magnitude(cross(toEarth, toSun)), dot(toEarth, toSun));
    if (separation >= earth + solar) return 1;
    if (separation <= Math.abs(earth - solar)) return Math.max(0, 1 - (earth / solar) ** 2);
    const x = (separation ** 2 + solar ** 2 - earth ** 2) / (2 * separation);
    const y = separation - x;
    const overlap = solar ** 2 * Math.acos(Math.max(-1, Math.min(1, x / solar)))
        + earth ** 2 * Math.acos(Math.max(-1, Math.min(1, y / earth)))
        - separation * Math.sqrt(Math.max(0, solar ** 2 - x ** 2));
    return Math.max(0, Math.min(1, 1 - overlap / (Math.PI * solar ** 2)));
}

export class SolarRadiationPressure implements ForceModel {
    readonly name = 'Solar Radiation Pressure';
    public enabled = true;

    calculateAcceleration(state: OrbitalState, properties: PhysicalProperties, epoch: number): Vector3D {
        const { mass = 100, crossSectionArea = 1, radiationPressureCoefficient = 1.2 } = properties;
        if (![mass, crossSectionArea, radiationPressureCoefficient].every(Number.isFinite)
            || mass <= 0 || crossSectionArea <= 0 || radiationPressureCoefficient < 0) return [0, 0, 0];
        const sun = getSunPosition(epoch);
        const displaced = subtract(state.position, sun);
        const distance = magnitude(displaced);
        const pressure = SOLAR_RADIATION_PRESSURE_1_AU * (ASTRONOMICAL_UNIT / distance) ** 2;
        return scale(displaced, sunlightFraction(state.position, sun) * pressure
            * radiationPressureCoefficient * crossSectionArea / (mass * distance));
    }
}
