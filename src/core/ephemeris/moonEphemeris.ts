import type { Vector3D } from '../math/vector';
import { daysSinceJ2000, DEG, eclipticToEquatorial } from './sunEphemeris';

/** Leading lunar ecliptic terms. Omits smaller periodic and planetary terms. */
function computeMoonPosition(epoch: number): Vector3D {
    const days = daysSinceJ2000(epoch);
    const meanLongitude = (218.316 + 13.176396 * days) % 360;
    const anomaly = ((134.963 + 13.064993 * days) % 360) * DEG;
    const latitudeArgument = ((93.272 + 13.229350 * days) % 360) * DEG;
    const longitude = (meanLongitude + 6.289 * Math.sin(anomaly)) * DEG;
    const latitude = 5.128 * DEG * Math.sin(latitudeArgument);
    const distance = 385_001_000 - 20_905_000 * Math.cos(anomaly);
    const projected = distance * Math.cos(latitude);
    return eclipticToEquatorial([projected * Math.cos(longitude), projected * Math.sin(longitude),
        distance * Math.sin(latitude)], days);
}

const cache = new Map<number, Vector3D>();
export function getMoonPosition(epoch: number): Vector3D {
    const cached = cache.get(epoch);
    if (cached) return cached;
    const result = computeMoonPosition(epoch);
    if (cache.size >= 24) cache.delete(cache.keys().next().value!);
    cache.set(epoch, result);
    return result;
}
