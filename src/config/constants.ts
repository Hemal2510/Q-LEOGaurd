// src/config/constants.ts

/**
 * Earth gravitational parameter (WGS-84 standard).
 * Units: m³/s²
 */
export const EARTH_MU = 3.986004418e14;

/**
 * Earth mean radius.
 * Units: meters
 */
export const EARTH_RADIUS = 6_371_000;
export const EARTH_EQUATORIAL_RADIUS = 6_378_137;
export const SUN_RADIUS = 695_700_000;

/**
 * Earth sidereal rotation rate.
 * Units: radians/second
 */
export const EARTH_ROTATION_RATE = (2 * Math.PI) / 86_164.1;

/**
 * J2 zonal harmonic coefficient (Earth oblateness perturbation).
 * Dimensionless. Reserved for J2Force — do not use in Phase 1.
 */
export const EARTH_J2 = 1.08262668e-3;

/**
 * Mean astronomical unit.
 * Average Earth-Sun distance.
 * Units: meters
 */
export const ASTRONOMICAL_UNIT = 149_597_870_700;

/**
 * Mean solar radiation pressure at 1 astronomical unit.
 * Units: N/m²
 */
export const SOLAR_RADIATION_PRESSURE_1_AU = 4.56e-6;

/** 
 * Moon gravitational parameter (JPL Planetary Ephemeris).
 * Units : m³/s²
 */ 
export const MOON_MU = 4902800118000 ;

/**
 * Sun gravitational parameter (JPL Planetary Ephemeris).
 *  Units : m³/s²
 */
export const SUN_MU = 1.3271244e20;

/**
 * Upper altitude bound for LEO classification.
 * Standard convention (below this = LEO).
 * Units: meters
 */
export const LEO_MAX_ALTITUDE_METERS = 2_000_000;

/**
 * Lower altitude bound for GEO classification.
 * Standard convention (above this = GEO).
 * Units: meters
 */
export const GEO_MIN_ALTITUDE_METERS = 35_000_000;




/** Synthetic uncertainty profile for demonstrations only, not inferred from TLEs. */
export const COVARIANCE_SIGMA0_METERS = 2_000;
export const COVARIANCE_GROWTH_RATE_METERS_PER_SECOND = 2_000 / 86_400;
export const DEFAULT_HARD_BODY_RADIUS_METERS = 10;
