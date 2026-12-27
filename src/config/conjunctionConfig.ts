export const DEFAULT_FORECAST = {
    horizonSeconds: 7 * 86400,
    stepSeconds: 20,
    distanceMeters: 5000,
    useAssumedCovariance: false,
};

export type ForecastSettings = typeof DEFAULT_FORECAST;

export function validForecastSettings(settings: ForecastSettings): boolean {
    return Number.isFinite(settings.horizonSeconds) && settings.horizonSeconds > 0 && settings.horizonSeconds <= 7 * 86400
        && Number.isFinite(settings.stepSeconds) && settings.stepSeconds >= 1 && settings.stepSeconds <= 60
        && Number.isFinite(settings.distanceMeters) && settings.distanceMeters >= 1 && settings.distanceMeters <= 100_000;
}

export function severity(distance: number): 'Critical' | 'Warning' | 'Watch' {
    return distance < 200 ? 'Critical' : distance < 1000 ? 'Warning' : 'Watch';
}
