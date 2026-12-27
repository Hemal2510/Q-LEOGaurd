import { SimulationEngine } from '../simulation/SimulationEngine';
import { solveInterceptState } from './ScenarioSimulator';
import { buildPairKey } from '../models/conjunctionLifecycle';
import type { Satellite } from '../models/satellite';
import type { ApproachGeometry } from './types';

/**
 * TEMPORARY dev-only batch injector to prove the Scenario Engine's core
 * mechanism works end to end before any benchmark/random UI is built.
 *
 * closingSpeedMps deliberately kept well under what would trigger the
 * escape-velocity guard in solveInterceptState() for any LEO target —
 * 2000 m/s combined in quadrature with a ~7.6 km/s LEO orbital speed
 * gives ~7860 m/s total, safely inside the ~10770 m/s escape velocity
 * at that altitude. See ScenarioSimulator.ts for the actual math.
 *
 * Cycles through real (non-synthetic) catalog satellites as targets so
 * a batch of 10 doesn't just pile all ten onto one target's location.
 *
 * DELETE or replace once BenchmarkRunner.ts exists.
 *
 * @param count How many synthetic satellites to inject in this batch
 */
export function injectDevTestBatch(
    count: number = 10
): { injected: number; failures: string[] } {
    const engine = SimulationEngine.getInstance();
    const satellites = engine.getSatellites();

    const realTargets = satellites.filter((s) => !s.isSynthetic);
    if (realTargets.length === 0) {
        return { injected: 0, failures: ['No real satellites in catalog yet.'] };
    }

    const geometries: ApproachGeometry[] = ['crossing', 'head-on', 'retrograde'];
    const failures: string[] = [];
    let injectedCount = 0;

    for (let i = 0; i < count; i++) {
        const target: Satellite = realTargets[i % realTargets.length];
        const geometry = geometries[i % geometries.length];

        const params = {
            targetId: target.id,
            tcaOffsetSeconds: 300,
            missDistanceMeters: 150,
            closingSpeedMps: 2000,
            approachGeometry: geometry,
        };

        try {
            const solved = solveInterceptState(
                target,
                params,
                engine.getForceModels(),
                engine.getSimulationTimestamp()
            );

            const syntheticId = `synth-${Date.now()}-${i}`;
            const scenarioId = buildPairKey(target.id, syntheticId);

            const syntheticSatellite: Satellite = {
                id: syntheticId,
                name: `SYNTH-${String(i + 1).padStart(2, '0')}`,
                isSynthetic: true,
                scenarioId,
                state: {
                    position: solved.position,
                    velocity: solved.velocity,
                    epoch: engine.getSimulationTimestamp(),
                },
                properties: target.properties ?? { mass: 500 },
            };

            const injected = engine.injectSynthetic(syntheticSatellite);
            if (injected) {
                injectedCount++;
            } else {
                failures.push(`${syntheticId}: synthetic cap reached (20 max).`);
                break; // no point continuing once the cap is hit
            }
        } catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            failures.push(`Target ${target.id} (${geometry}): ${message}`);
        }
    }

    return { injected: injectedCount, failures };
}