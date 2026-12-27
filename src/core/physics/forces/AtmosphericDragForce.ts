import type { OrbitalState, PhysicalProperties } from '../../../models/satellite';
import type { Vector3D } from '../../math/vector';
import { magnitude, scale, subtract } from '../../math/vector';
import type { ForceModel } from './ForceModel';
import {
    EARTH_RADIUS,
    EARTH_ROTATION_RATE,
} from '../../../config/constants';

// Nominal geometric-altitude density anchors (kg/m^3), interpolated in log-density.
const DENSITY_ANCHORS = [
    [200, 2.789e-10], [250, 7.248e-11], [300, 2.418e-11], [350, 9.518e-12],
    [400, 3.725e-12], [450, 1.585e-12], [500, 6.967e-13], [600, 1.454e-13],
    [700, 3.614e-14], [800, 1.170e-14], [900, 5.245e-15], [1000, 3.019e-15],
] as const;

export function nominalDensity(altitudeKm: number): number {
    if (altitudeKm >= 1100) return 0;
    const upper = DENSITY_ANCHORS.findIndex(([height]) => height > altitudeKm);
    const i = upper < 0 ? DENSITY_ANCHORS.length - 2 : Math.max(0, upper - 1);
    const [base, density] = DENSITY_ANCHORS[i];
    const [next, nextDensity] = DENSITY_ANCHORS[i + 1];
    const fraction = (Math.max(120, altitudeKm) - base) / (next - base);
    return density * (nextDensity / density) ** fraction * Math.min(1, (1100 - altitudeKm) / 100);
}

export class AtmosphericDragForce implements ForceModel {
    readonly name = 'Atmospheric Drag';
    public enabled = true;

    calculateAcceleration(
        state: OrbitalState,
        properties: PhysicalProperties
    ): Vector3D {
        const mass = properties.mass ?? 100;
        const dragCoefficient = properties.dragCoefficient ?? 2.2;
        const crossSectionArea = properties.crossSectionArea ?? 1.0;

        if (
            ![mass, dragCoefficient, crossSectionArea].every(Number.isFinite) ||
            mass <= 0 ||
            dragCoefficient < 0 ||
            crossSectionArea < 0
        ) {
            return [0, 0, 0];
        }

        const altitudeKm =
            (magnitude(state.position) - EARTH_RADIUS) / 1000;

        const rho = nominalDensity(altitudeKm);
        if (rho === 0) return [0, 0, 0];
        const atmosphereVelocity: Vector3D = [
            -EARTH_ROTATION_RATE * state.position[1],
             EARTH_ROTATION_RATE * state.position[0],
             0,
        ];

        const relativeVelocity = subtract(
            state.velocity,
            atmosphereVelocity
        );
        const relativeSpeed = magnitude(relativeVelocity);

        if (relativeSpeed === 0) {
            return [0, 0, 0];
        }

        const dragScale =
            -0.5 *
            rho *
            (dragCoefficient * crossSectionArea / mass) *
            relativeSpeed;

        return scale(relativeVelocity, dragScale);
    }
}
