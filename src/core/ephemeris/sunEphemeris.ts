import type { Vector3D } from '../math/vector';
import { ASTRONOMICAL_UNIT } from '../../config/constants';

export const DEG = Math.PI / 180;

export function daysSinceJ2000(epoch: number): number {
    return (epoch - 946728000) / 86400;
}

/** Mean-of-date equatorial coordinates, approximating the frozen TEME axes. */
export function eclipticToEquatorial(vector: Vector3D, days: number): Vector3D {
    const epsilon = (23.439 - 0.00000036 * days) * DEG;
    const [x, y, z] = vector;
    return [x, y * Math.cos(epsilon) - z * Math.sin(epsilon),
        y * Math.sin(epsilon) + z * Math.cos(epsilon)];
}

/** USNO low-precision solar coordinates using UTC as the dynamical time approximation. */
function computeSunPosition(epoch: number): Vector3D {
    const days = daysSinceJ2000(epoch);
    const g = ((357.529 + 0.98560028 * days) % 360) * DEG;
    const longitude = ((280.459 + 0.98564736 * days) % 360
        + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * DEG;
    const distance = ASTRONOMICAL_UNIT * (1.00014 - 0.01671 * Math.cos(g) - 0.00014 * Math.cos(2 * g));
    return eclipticToEquatorial([distance * Math.cos(longitude), distance * Math.sin(longitude), 0], days);
}

const cache = new Map<number, Vector3D>();
export function getSunPosition(epoch: number): Vector3D {
    const cached = cache.get(epoch);
    if (cached) return cached;
    const result = computeSunPosition(epoch);
    if (cache.size >= 24) cache.delete(cache.keys().next().value!);
    cache.set(epoch, result);
    return result;
}
