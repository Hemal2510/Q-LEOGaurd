// src/simulation/SimulationState.ts

import type { Satellite } from '../models/satellite';
import type { ConjunctionEvent } from '../models/conjunction';
import type { UnifiedConjunctionEvent } from '../models/conjunctionLifecycle';

/**
 * Lightweight snapshot of force model state for UI consumption.
 * Decoupled from the ForceModel interface so React never
 * imports physics internals directly.
 */
export interface ForceModelState {
    /** Display name of the force model */
    name: string;
    /** Whether this force is currently active in the propagator */
    enabled: boolean;
}

/**
 * Immutable snapshot of simulation state at a given instant.
 * Produced by SimulationEngine.getState() and consumed by
 * React components via the subscribe() observer pattern.
 *
 * All high-frequency satellite position updates bypass this
 * snapshot — Three.js reads directly from SimulationEngine.getSatellites()
 * to avoid triggering React re-renders every frame.
 */
export interface SimulationState {
    /** Current satellite catalog with live orbital states */
    satellites: Satellite[];

    epoch: number;

    simulationTimestamp: number;

    isPaused: boolean;

    timeScale: number;

    forces: ForceModelState[];

    selectedSatelliteId: string | null;

    isForecastRunning: boolean;

    /**
     * Raw live-detector output (last 5s throttled pass). Kept for
     * backward compatibility with anything still reading it directly.
     * New UI should read unifiedConjunctions instead.
     */
    activeConjunctions: ConjunctionEvent[];

    /**
     * Single reconciled conjunction timeline — merges live-detector
     * and forecast-worker events into one list keyed by satellite pair,
     * with status (Predicted/Active/Completed) re-derived fresh against
     * the current simulationTimestamp on every getState() call.
     * This is what ConjunctionDrawer renders from.
     */
    unifiedConjunctions: UnifiedConjunctionEvent[];
}