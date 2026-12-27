import type { Satellite } from '../../models/satellite';

// Version 1 pins the original illustrative Cartesian starting states.
// Positions and velocities use metres and metres per second at the fixture epoch.
export const OFFLINE_EPOCH = Date.UTC(2025, 0, 1) / 1000;
export const OFFLINE_CATALOG_V1: Satellite[] = [
    {
        id: 'iss-leo',
        name: 'Fixture LEO',
        state: {
            // Altitude ~420km, Inclination 51.6 degrees
            position: [6798137.0, 0.0, 0.0],
            velocity: [0.0, 4768.0, 6003.0],
            epoch: OFFLINE_EPOCH,
        },
        properties: {
            mass: 420000, // kg
            dragCoefficient: 2.2,
            crossSectionArea: 2000, // m^2
            radiationPressureCoefficient: 1.3,
        }
    },
    {
        id: 'gps-meo',
        name: 'Fixture MEO',
        state: {
            // Distance ~26,560km, Inclination 55 degrees
            position: [26560000.0, 0.0, 0.0],
            velocity: [0.0, 2220.0, 3170.0],
            epoch: OFFLINE_EPOCH,
        },
        properties: {
            mass: 1630,
            dragCoefficient: 2.0,
            crossSectionArea: 15,
            radiationPressureCoefficient: 1.3,
        }
    },
    {
        id: 'geo-sat',
        name: 'Fixture GEO',
        state: {
            // Distance ~42,164km, 0 degrees inclination (synchronous)
            position: [42164000.0, 0.0, 0.0],
            velocity: [0.0, 3075.0, 0.0],
            epoch: OFFLINE_EPOCH,
        },
        properties: {
            mass: 5960,
            dragCoefficient: 2.0,
            crossSectionArea: 45,
            radiationPressureCoefficient: 1.3,
        }
    }
];