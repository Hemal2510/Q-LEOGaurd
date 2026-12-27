// src/simulation/conjunctionForecast.worker.ts

import { runConjunctionForecast } from './ConjunctionForecastWorker';
import type { ForecastConfig, ForecastConjunctionEvent } from './ConjunctionForecastWorker';
import type { Satellite } from '../models/satellite';

/**
 * Actual dedicated Web Worker entry point for the 7-day conjunction
 * forecast. This file is what SimulationEngine constructs via
 * `new Worker(new URL('./conjunctionForecast.worker.ts', import.meta.url), { type: 'module' })`.
 *
 * WHY THIS FILE EXISTS SEPARATELY FROM ConjunctionForecastWorker.ts:
 * that file (despite its name) is just a regular module exporting a
 * pure function — it was never actually a Worker, and calling it via
 * `Promise.resolve().then()` on main thread was a fake-async pattern:
 * a microtask still runs on the main thread and still blocks paint and
 * input, which is exactly the freeze this file fixes. THIS file is the
 * real worker boundary — code in here runs on a genuinely separate
 * thread, communicating with SimulationEngine only via postMessage.
 *
 * Message contract:
 *   IN  (main -> worker): { satellites: Satellite[], config: ForecastConfig }
 *   OUT (worker -> main): ForecastConjunctionEvent[]
 *
 * NOTE: `satellites` is structured-cloned across the postMessage
 * boundary automatically — it must contain only plain data (no class
 * instances, no functions, no circular references). If Satellite ever
 * grows a field holding something non-plain, this call will throw at
 * postMessage time, not silently misbehave.
 */

export interface ForecastWorkerRequest {
    satellites: Satellite[];
    config: ForecastConfig;
}

self.onmessage = (event: MessageEvent<ForecastWorkerRequest>) => {
    const { satellites, config } = event.data;

    const result: ForecastConjunctionEvent[] = runConjunctionForecast(
        satellites,
        config
    );

    (self as unknown as Worker).postMessage(result);
};
