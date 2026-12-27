import { EARTH_RADIUS, EARTH_MU } from '../../config/constants';
import type { OrbitalState, Satellite } from '../../models/satellite';
import { magnitude, magnitudeSq } from '../math/vector';

/** All states in a catalog share Earth-centered axes frozen at its reference epoch. */
export const ORBIT_FRAME = 'TEME_AT_CATALOG_EPOCH';

export function validCartesianState(state: OrbitalState): boolean {
    return Number.isFinite(state.epoch)
        && Array.isArray(state.position) && Array.isArray(state.velocity)
        && state.position.length === 3 && state.velocity.length === 3
        && state.position.every(Number.isFinite) && state.velocity.every(Number.isFinite)
        && magnitude(state.position) >= EARTH_RADIUS;
}

export function validOrbitalState(state: OrbitalState): boolean {
    return validCartesianState(state) && magnitudeSq(state.velocity) < 2 * EARTH_MU / magnitude(state.position);
}

export function validateCatalog(satellites: Satellite[], epoch: number): { objects: Satellite[]; rejected: string[] } {
    const ids = new Set<string>();
    const objects: Satellite[] = [];
    const rejected: string[] = [];
    for (const satellite of satellites) {
        if (!satellite.id || ids.has(satellite.id) || !validOrbitalState(satellite.state)
            || Math.abs(satellite.state.epoch - epoch) > 0.001) {
            rejected.push(satellite.id);
            continue;
        }
        ids.add(satellite.id);
        objects.push(satellite);
    }
    return { objects, rejected };
}
