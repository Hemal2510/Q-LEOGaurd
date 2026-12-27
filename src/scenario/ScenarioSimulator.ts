import type { Satellite, OrbitalState } from '../models/satellite';
import type { ForceModel } from '../core/physics/forces/ForceModel';
import type { Vector3D } from '../core/math/vector';
import { add, scale, cross, normalize, magnitude } from '../core/math/vector';
import { propagateRK4 } from '../core/physics/propagator';
import { SIM_DEFAULT_CONFIG } from '../config/simConfig';
import { EARTH_MU } from '../config/constants';
import type { ScenarioParams, SyntheticStateVector, ApproachGeometry } from './types';

/**
 * Maximum single RK4 step, seconds. MUST match (or be no larger than)
 * TimeController's maxStep — this is the same numerical-stability limit
 * the main sim loop already respects for every real satellite, every
 * frame. Duplicated here rather than imported because ScenarioSimulator
 * is a pure standalone module with no dependency on TimeController.
 */
const MAX_PROPAGATION_SUBSTEP_SECONDS = 60;

/**
 * Propagates a state by totalDt seconds, subdividing into steps no
 * larger than MAX_PROPAGATION_SUBSTEP_SECONDS.
 *
 * WHY THIS EXISTS: a single RK4 call with a large dt (e.g. propagating
 * 7 days = 604,800s in ONE step) is numerically unstable — RK4's
 * accuracy guarantee assumes small steps relative to the system's
 * dynamics. TimeController already enforces this discipline for the
 * main simulation loop (see its maxStep field); this function gives
 * ScenarioSimulator the same guarantee for its forward-to-TCA and
 * backward-to-now propagations, which can span up to 7 sim-days in a
 * single solveInterceptState() call — something the main loop, which
 * always advances in small real-time-driven increments, never actually
 * needs to do in one shot.
 *
 * Works for negative totalDt (backward propagation) — each sub-step
 * just carries the same sign as the total.
 *
 * @param state Starting orbital state
 * @param properties Physical properties for force calculation
 * @param totalDt Total time to propagate, seconds (can be negative)
 * @param forces Active force models
 */
function propagateStable(
    state: OrbitalState,
    properties: NonNullable<Satellite['properties']>,
    totalDt: number,
    forces: ForceModel[]
): OrbitalState {
    if (totalDt === 0) return state;

    const direction = Math.sign(totalDt);
    const totalAbs = Math.abs(totalDt);

    let current = state;
    let remaining = totalAbs;

    while (remaining > 0) {
        const stepAbs = Math.min(remaining, MAX_PROPAGATION_SUBSTEP_SECONDS);
        const step = stepAbs * direction;
        current = propagateRK4(current, properties, step, forces);
        remaining -= stepAbs;
    }

    return current;
}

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
 * Both the forward-to-TCA and backward-to-now propagations use
 * propagateStable() rather than a single raw propagateRK4() call —
 * required for correctness once tcaOffsetSeconds can span hours to
 * days, not just a few minutes. See propagateStable()'s doc for why.
 */
export function solveInterceptState(
    target: Satellite,
    params: ScenarioParams,
    forces: ForceModel[],
    currentEpoch: number
): SyntheticStateVector {
    const { tcaOffsetSeconds, missDistanceMeters, closingSpeedMps, approachGeometry } = params;

    if (tcaOffsetSeconds <= 0) {
        throw new Error(
            `solveInterceptState: tcaOffsetSeconds must be positive, got ${tcaOffsetSeconds}`
        );
    }

    const targetProperties = target.properties ?? SIM_DEFAULT_CONFIG.defaultProperties;

    const targetStateAtTCA: OrbitalState = propagateStable(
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

    const intruderStateNow: OrbitalState = propagateStable(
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