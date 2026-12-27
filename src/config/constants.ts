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




/**
 * Initial (t=0) isotropic 1-sigma position uncertainty, per object, at
 * epoch — i.e. immediately after a fresh SGP4/RK4 ground-truth reset.
 * Source: Vallado & Cefola, SGP4-vs-truth RSS position accuracy studies,
 * LEO regime. Literature range ~1-3km; using conservative mid-range value.
 * Units: meters
 * NOTE: simplification — real covariance is anisotropic (radial/in-track/
 * cross-track components differ by ~10x). Disclosed in paper as isotropic
 * approximation due to absence of sensor tracking / OD covariance data.
 */
export const COVARIANCE_SIGMA0_METERS = 2_000;

/**
 * Isotropic covariance growth rate — how fast 1-sigma position uncertainty
 * grows per second of elapsed time since last ground-truth reset.
 * Source: SGP4 error-growth-over-time studies, LEO regime, dominated by
 * atmospheric density mismodeling. Literature range ~1-3km/day; using
 * conservative mid-range value, converted to per-second.
 * Units: meters/second
 */
export const COVARIANCE_GROWTH_RATE_METERS_PER_SECOND = 2_000 / 86_400;

/**
 * Fallback combined hard-body radius used when one or both satellites lack
 * PhysicalProperties.crossSectionArea (true for most Celestrak/TLE-sourced
 * catalog objects — TLEs carry no physical size data).
 * Represents a typical operational LEO satellite radius order-of-magnitude.
 * Source: CSpOC / operational CA screening conventions use ~20m combined
 * HBR as a generic default absent specific object data (Vallado, Fundamentals
 * of Astrodynamics and Applications, conjunction screening chapter).
 * Units: meters (this is the PER-OBJECT fallback; combined HBR = sum of two)
 */
export const DEFAULT_HARD_BODY_RADIUS_METERS = 10;

/**
 * CSpOC operational convention: Pc above this threshold triggers a
 * maneuver recommendation.
 * Dimensionless (probability, 0-1)
 */
export const PC_MANEUVER_THRESHOLD = 1e-4;