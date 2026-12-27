/**
 * Default simulation settings.
 */
export const SIM_DEFAULT_CONFIG = {
    maxTimeStep: 12,
    minTimeStep: 0.001,
    startPaused: false,
    defaultTimeScale: 60,
    distanceScale: 1e-6,

    defaultProperties: {
        mass: 100,
        dragCoefficient: 2.2,
        crossSectionArea: 1.0,
        radiationPressureCoefficient: 1.2,
    },
};
