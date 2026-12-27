import type { Satellite } from '../models/satellite';
import type { ConjunctionEvent } from '../models/conjunction';
import type { UnifiedConjunctionEvent } from '../models/conjunctionLifecycle';
import type { ForecastSettings } from '../config/conjunctionConfig';

export interface ForecastStatus {
    state: 'idle' | 'running' | 'complete' | 'cancelled' | 'failed';
    progress: number;
    message?: string;
    start?: number;
    end?: number;
    rejected?: string[];
}

export interface SimulationState {
    satellites: Satellite[];
    epoch: number;
    simulationTimestamp: number;
    isPaused: boolean;
    timeScale: number;
    forces: { name: string; enabled: boolean }[];
    selectedSatelliteId: string | null;
    selectedConjunctionId: string | null;
    isForecastRunning: boolean;
    forecast: ForecastStatus;
    forecastSettings: ForecastSettings;
    rejectedCatalogIds: string[];
    activeConjunctions: ConjunctionEvent[];
    unifiedConjunctions: UnifiedConjunctionEvent[];
}
