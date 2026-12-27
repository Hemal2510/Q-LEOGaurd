import type { Satellite, OrbitalState } from '../models/satellite';
import type { ForceModel } from '../core/physics/forces/ForceModel';
import type { Vector3D } from '../core/math/vector';
import { add, scale, cross, normalize, magnitude } from '../core/math/vector';
import { propagateOrbit } from '../core/physics/propagator';
import { SIM_DEFAULT_CONFIG } from '../config/simConfig';
import { EARTH_MU } from '../config/constants';
import type { ScenarioParams, SyntheticStateVector, ApproachGeometry } from './types';

function computeApproachDirection(
    targetVelTCA: Vector3D,
    geometry: ApproachGeometry
): Vector3D {
    const targetVelUnit = normalize(targetVelTCA);

    switch (geometry) {
        case 'head-on':
            return scale(targetVelUnit, -1);

        case 'retrograde':
            return normalize(cross(targetVelUnit, [0, 0, 1]));

        case 'crossing':
        default: {
            const reference: Vector3D = [0, 1, 0];
            const perpendicular = cross(targetVelUnit, reference);
            if (normalize(perpendicular).every((c) => c === 0)) {
                return normalize(cross(targetVelUnit, [1, 0, 0]));
            }
            return normalize(perpendicular);
        }
    }
}

function escapeVelocity(radiusMeters: number): number {
    return Math.sqrt((2 * EARTH_MU) / radiusMeters);
}

/**
 * Solves for a synthetic satellite's state vector AT CURRENT SIM TIME
 * such that forward-propagating it under the same physics reproduces
 * the requested TCA, miss distance, closing speed, and approach
 * geometry against a real target satellite.
 *
 * Both directions use the shared bounded-step propagator.
 */
export function solveInterceptState(
    target: Satellite,
    params: ScenarioParams,
    forces: ForceModel[]
): SyntheticStateVector {
    const { tcaOffsetSeconds, missDistanceMeters, closingSpeedMps, approachGeometry } = params;

    if (tcaOffsetSeconds <= 0) {
        throw new Error(
            `solveInterceptState: tcaOffsetSeconds must be positive, got ${tcaOffsetSeconds}`
        );
    }

    const targetProperties = target.properties ?? SIM_DEFAULT_CONFIG.defaultProperties;

    const targetStateAtTCA: OrbitalState = propagateOrbit(
        target.state,
        targetProperties,
        tcaOffsetSeconds,
        forces
    );

    const approachDirection = computeApproachDirection(
        targetStateAtTCA.velocity,
        approachGeometry
    );

    const missDirection = normalize(
        cross(approachDirection, targetStateAtTCA.velocity)
    );

    const intruderPositionAtTCA: Vector3D = add(
        targetStateAtTCA.position,
        scale(missDirection, missDistanceMeters)
    );

    const intruderVelocityAtTCA: Vector3D = add(
        targetStateAtTCA.velocity,
        scale(approachDirection, closingSpeedMps)
    );

    const intruderSpeed = magnitude(intruderVelocityAtTCA);
    const intruderRadius = magnitude(intruderPositionAtTCA);
    const vEscape = escapeVelocity(intruderRadius);

    if (intruderSpeed >= vEscape) {
        throw new Error(
            `solveInterceptState: requested parameters produce a hyperbolic ` +
            `trajectory. Intruder speed at TCA would be ${intruderSpeed.toFixed(1)} m/s, ` +
            `meeting or exceeding local escape velocity (${vEscape.toFixed(1)} m/s). ` +
            `Reduce closingSpeedMps, or try a different approachGeometry.`
        );
    }

    const intruderStateAtTCA: OrbitalState = {
        position: intruderPositionAtTCA,
        velocity: intruderVelocityAtTCA,
        epoch: targetStateAtTCA.epoch,
    };

    const intruderStateNow: OrbitalState = propagateOrbit(
        intruderStateAtTCA,
        targetProperties,
        -tcaOffsetSeconds,
        forces
    );

    return {
        position: intruderStateNow.position,
        velocity: intruderStateNow.velocity,
    };
}