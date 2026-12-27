import type { ForceModel } from './ForceModel';
import { GravityForce } from './GravityForce';
import { AtmosphericDragForce } from './AtmosphericDragForce';
import { J2Force } from './J2Force';
import { SolarRadiationPressure } from './SolarRadiationPressure';
import { SunGravityForce, MoonGravityForce } from './ThirdBodyForces';

export function createForceModels(enabledNames?: readonly string[]): ForceModel[] {
    const forces = [new GravityForce(), new SunGravityForce(), new MoonGravityForce(),
        new SolarRadiationPressure(), new J2Force(), new AtmosphericDragForce()];
    for (const force of forces) force.enabled = enabledNames?.includes(force.name) ?? true;
    return forces;
}
