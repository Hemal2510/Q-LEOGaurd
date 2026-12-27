import { COVARIANCE_GROWTH_RATE_METERS_PER_SECOND, COVARIANCE_SIGMA0_METERS,
    DEFAULT_HARD_BODY_RADIUS_METERS } from '../../config/constants';
import type { Satellite } from '../../models/satellite';

/** Integrate an isotropic Gaussian over the hard-body disc in the encounter plane. */
export function isotropicDiscProbability(miss: number, sigma: number, radius: number): number {
    if (radius <= 0) return 0;
    if (miss === 0) return -Math.expm1(-0.5 * (radius / sigma) ** 2);
    const variance = sigma ** 2;
    const radialSteps = 32;
    const angularSteps = 48;
    let sum = 0;
    for (let i = 0; i < radialSteps; i++) {
        const r = radius * (i + 0.5) / radialSteps;
        for (let j = 0; j < angularSteps; j++) {
            const angle = 2 * Math.PI * j / angularSteps;
            const d2 = (miss - r) ** 2 + 4 * miss * r * Math.sin(angle / 2) ** 2;
            sum += r * Math.exp(-d2 / (2 * variance));
        }
    }
    return Math.min(1, sum * radius / (variance * radialSteps * angularSteps));
}

export function assumedCollisionProbability(
    miss: number, speed: number, boundary: boolean, elapsed: number, a: Satellite, b: Satellite
): { pc?: number; pcProvenance: string } {
    const sigma = Math.SQRT2 * (COVARIANCE_SIGMA0_METERS
        + COVARIANCE_GROWTH_RATE_METERS_PER_SECOND * elapsed);
    // A short, near-linear passage is required for a 2D screening estimate.
    if (boundary || speed * 60 < 4 * sigma) return { pcProvenance: 'Unavailable for boundary or slow encounter' };
    const radius = (satellite: Satellite) => {
        const area = satellite.properties?.crossSectionArea;
        return area !== undefined && Number.isFinite(area) && area > 0
            ? Math.sqrt(area / Math.PI) : DEFAULT_HARD_BODY_RADIUS_METERS;
    };
    return { pc: isotropicDiscProbability(miss, sigma, radius(a) + radius(b)),
        pcProvenance: 'Assumed isotropic covariance and area-derived or default radii' };
}
