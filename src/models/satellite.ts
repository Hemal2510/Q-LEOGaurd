import type { Vector3D } from '../core/math/vector';

/**
 * Classical Keplerian orbital elements.
 * Extremely useful for analytical descriptions of orbits.
 */
export interface KeplerianElements {
    semiMajorAxis: number;        // a (meters)
    eccentricity: number;         // e (dimensionless)
    inclination: number;          // i (radians)
    rightAscension: number;       // Ω - Right Ascension of Ascending Node (radians)
    argumentOfPeriapsis: number;  // ω - Argument of Periapsis (radians)
    trueAnomaly: number;          // ν - True anomaly (radians)
}

/**
 * State vector representing dynamic orbital telemetry.
 * Earth-centered axes frozen at the catalog SGP4/TEME reference epoch.
 */
export interface OrbitalState {
    position: Vector3D;           // Position vector [x, y, z] in meters
    velocity: Vector3D;           // Velocity vector [vx, vy, vz] in m/s
    epoch: number;                // Absolute Unix UTC seconds (frame axes stay fixed)
    elements?: KeplerianElements; // Optional calculated Keplerian elements
}

/**
 * Physical attributes of the space object.
 * Optional properties, allowing the simulator to run with or without details.
 */
export interface PhysicalProperties {
    mass?: number;                // Mass of the satellite in kg
    dragCoefficient?: number;     // Cd, coefficient of atmospheric drag (dimensionless)
    crossSectionArea?: number;    // Area facing relative wind or radiation in m^2
    radiationPressureCoefficient?: number;  //Coefficient of solar-radiation interaction
}

export type ObjectCategory = 'satellite' | 'debris' | 'rocket-body';


/**
 * Core data structure for a satellite or space object.
 */
export interface Satellite {
    id: string;                   // Unique UUID or designator
    name: string;                 // Readable name (e.g., ISS, Sentinel-1)
    noradId?: number;             // Catalog ID if parsed from TLE
    category?: ObjectCategory;    // satellite / debris / rocket-body classification
    isSynthetic?: boolean;        // true if created by the Scenario Engine, not real telemetry
    scenarioId?: string;          // set to buildPairKey(targetId, syntheticId) at injection time —
    // links this satellite to its ConjunctionStore event for cleanup
    state: OrbitalState;          // Dynamic orbital coordinates
    properties?: PhysicalProperties; // Aerodynamic, mass, and propulsion properties
}