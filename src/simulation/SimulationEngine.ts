import type { Satellite } from '../models/satellite';
import { SIM_DEFAULT_CONFIG } from '../config/simConfig';
import { DEFAULT_FORECAST, validForecastSettings, type ForecastSettings } from '../config/conjunctionConfig';
import { OFFLINE_CATALOG_V1, OFFLINE_EPOCH } from '../data/fixtures/offlineCatalog';
import { createForceModels } from '../core/physics/forces/forceFactory';
import { propagateOrbit } from '../core/physics/propagator';
import { validateCatalog, validCartesianState, validOrbitalState } from '../core/physics/orbitState';
import { TimeController } from './TimeController';
import type { ForecastStatus, SimulationState } from './SimulationState';
import { ConjunctionStore } from './Conjunctionstore';
import type { ForecastReply, ForecastRequest } from './ConjunctionForecastWorker';
import { ForecastJob } from './ForecastJob';

export type SimListener = (state: SimulationState) => void;

export class SimulationEngine {
    private static instance: SimulationEngine | null = null;
    private satellites: Satellite[] = [];
    private initialSatellites = structuredClone(OFFLINE_CATALOG_V1);
    private selectedSatelliteId: string | null = null;
    private selectedConjunctionId: string | null = null;
    private forces = createForceModels();
    private listeners = new Set<SimListener>();
    private animationFrameId: number | null = null;
    private timeController = new TimeController();
    private conjunctionStore = new ConjunctionStore();
    private forecastJob = new ForecastJob();
    private worker?: Worker;
    private forecast: ForecastStatus = { state: 'idle', progress: 0 };
    private settings = { ...DEFAULT_FORECAST };
    private lastForecastAt = -Infinity;
    private lastNotifyAt = 0;
    private catalogVersion = 0;
    private catalogRejected: string[] = [];
    private propagationRejected: string[] = [];

    private constructor() { this.reset(); }
    public static getInstance(): SimulationEngine {
        return SimulationEngine.instance ??= new SimulationEngine();
    }

    public reset(): void {
        this.stopLoop();
        this.satellites = structuredClone(this.initialSatellites);
        this.timeController.reset(this.initialSatellites[0]?.state.epoch ?? OFFLINE_EPOCH);
        this.forces = createForceModels();
        this.selectedSatelliteId = null;
        this.propagationRejected = [];
        this.invalidateCatalog();
        this.runForecastNow();
        this.startLoop();
    }

    public loadSatellites(satellites: Satellite[]): void {
        const { objects, rejected } = validateCatalog(satellites, satellites[0]?.state.epoch ?? OFFLINE_EPOCH);
        this.catalogRejected = rejected;
        if (objects.length === 0) {
            this.notify();
            return;
        }
        this.initialSatellites = structuredClone(objects);
        this.reset();
    }

    public subscribe(listener: SimListener): () => void {
        this.listeners.add(listener);
        listener(this.getState());
        return () => { this.listeners.delete(listener); };
    }

    private notify(): void {
        const state = this.getState();
        this.listeners.forEach((listener) => listener(state));
    }

    public getState(): SimulationState {
        const now = this.getSimulationTimestamp();
        const events = this.conjunctionStore.getAll(now);
        return {
            satellites: this.satellites,
            epoch: this.getEpoch(),
            simulationTimestamp: now,
            isPaused: this.timeController.isPaused(),
            timeScale: this.timeController.getTimeScale(),
            selectedSatelliteId: this.selectedSatelliteId,
            selectedConjunctionId: this.selectedConjunctionId,
            forces: this.forces.map(({ name, enabled }) => ({ name, enabled })),
            isForecastRunning: this.forecast.state === 'running',
            forecast: this.forecast,
            forecastSettings: { ...this.settings },
            rejectedCatalogIds: [...this.catalogRejected, ...this.propagationRejected],
            activeConjunctions: events.filter((event) => event.status === 'ACTIVE' || event.id === this.selectedConjunctionId),
            unifiedConjunctions: events,
        };
    }

    public getCatalogVersion(): number { return this.catalogVersion; }
    public getSatellites(): Satellite[] { return this.satellites; }
    public getEpoch(): number { return this.timeController.getEpoch(); }
    public getSimulationTimestamp(): number { return this.timeController.getSimulationTimestamp(); }
    public getSelectedSatelliteId(): string | null { return this.selectedSatelliteId; }
    public getForceModels() { return this.forces; }

    public selectSatellite(id: string): void {
        this.selectedSatelliteId = id;
        this.notify();
    }
    public clearSelection(): void {
        this.selectedSatelliteId = null;
        this.notify();
    }
    public selectConjunction(id: string): void {
        this.selectedConjunctionId = this.selectedConjunctionId === id ? null : id;
        this.notify();
    }

    public injectSynthetic(satellite: Satellite): boolean {
        if (this.satellites.filter((object) => object.isSynthetic).length >= 20
            || this.satellites.some((object) => object.id === satellite.id)
            || !validOrbitalState(satellite.state)
            || Math.abs(satellite.state.epoch - this.getSimulationTimestamp()) > 0.001) return false;
        this.satellites = [...this.satellites, satellite];
        this.invalidateCatalog();
        this.notify();
        return true;
    }

    public clearAllSynthetic(): void {
        if (!this.satellites.some((satellite) => satellite.isSynthetic)) return;
        this.satellites = this.satellites.filter((satellite) => !satellite.isSynthetic);
        if (!this.satellites.some((satellite) => satellite.id === this.selectedSatelliteId)) this.selectedSatelliteId = null;
        this.invalidateCatalog();
        this.runForecastNow();
    }

    public forceImmediateCheck(): void { this.runForecastNow(); }

    public togglePause(): void {
        this.timeController.togglePause();
        if (this.timeController.isPaused()) this.stopLoop();
        else this.startLoop();
        this.notify();
    }

    public setTimeScale(scale: number): void {
        this.timeController.setTimeScale(scale);
        this.notify();
    }

    public toggleForce(name: string): void {
        const force = this.forces.find((entry) => entry.name === name);
        if (!force) return;
        force.enabled = !force.enabled;
        this.invalidateCatalog();
        this.runForecastNow();
    }

    public setForecastSettings(settings: ForecastSettings): boolean {
        if (!validForecastSettings(settings)) return false;
        this.settings = { ...settings };
        this.invalidateCatalog();
        this.runForecastNow();
        return true;
    }

    private invalidateCatalog(): void {
        this.catalogVersion++;
        this.conjunctionStore.clear();
        this.selectedConjunctionId = null;
        this.stopForecast();
        this.forecast = { state: 'idle', progress: 0 };
    }

    private stopForecast(): void {
        this.forecastJob.invalidate();
        this.worker?.terminate();
        this.worker = undefined;
    }

    public cancelForecast(): void {
        this.stopForecast();
        this.forecast = { ...this.forecast, state: 'cancelled' };
        this.notify();
    }

    private pruneResolvedSynthetic(): void {
        const handled = new Set<string>();
        const now = this.getSimulationTimestamp();
        const events = this.conjunctionStore.getAll(now);
        for (const event of events) {
            if (!event.boundary && now - event.tcaTimestamp > 60) handled.add(event.pairKey);
        }
        for (const event of events) {
            if (now - event.tcaTimestamp <= 60) handled.delete(event.pairKey);
        }
        const remaining = this.satellites.filter((satellite) =>
            !satellite.isSynthetic || !satellite.scenarioId || !handled.has(satellite.scenarioId));
        if (remaining.length === this.satellites.length) return;
        this.satellites = remaining;
        if (!remaining.some((satellite) => satellite.id === this.selectedSatelliteId)) this.selectedSatelliteId = null;
        this.invalidateCatalog();
    }

    private runForecastNow(): void {
        this.stopForecast();
        const start = this.getSimulationTimestamp();
        this.lastForecastAt = start;
        const request: ForecastRequest = {
            ...this.forecastJob.start(), start, settings: this.settings, satellites: this.satellites,
            enabledForces: this.forces.filter((force) => force.enabled).map((force) => force.name),
        };
        this.forecast = { state: 'running', progress: 0, start, end: start + this.settings.horizonSeconds };
        try {
            const worker = new Worker(new URL('./conjunctionForecast.worker.ts', import.meta.url), { type: 'module' });
            this.worker = worker;
            worker.onmessage = ({ data }: MessageEvent<ForecastReply>) => this.acceptForecast(data);
            const fail = (message: string) => this.acceptForecast({ kind: 'failed', message,
                revision: request.revision, snapshotId: request.snapshotId });
            worker.onerror = (error) => fail(error.message || 'Forecast worker failed');
            worker.onmessageerror = () => fail('Invalid forecast worker response');
            worker.postMessage(request);
        } catch (error) {
            this.acceptForecast({ kind: 'failed', message: String(error), revision: request.revision,
                snapshotId: request.snapshotId });
        }
        this.notify();
    }

    private acceptForecast(reply: ForecastReply): void {
        if (!this.forecastJob.accept(reply)) return;
        if (reply.kind === 'progress') {
            this.forecast = { ...this.forecast, progress: reply.fraction };
        } else {
            this.worker?.terminate();
            this.worker = undefined;
            if (reply.kind === 'complete') {
                this.conjunctionStore.replaceForecastEvents(reply.result.events, this.forecast.start!);
                if (!this.conjunctionStore.getAll(this.getSimulationTimestamp())
                    .some((event) => event.id === this.selectedConjunctionId)) this.selectedConjunctionId = null;
                this.forecast = { ...this.forecast, state: 'complete', progress: 1, rejected: reply.result.rejected };
            } else {
                this.forecast = { ...this.forecast, state: 'failed', message: reply.message };
            }
        }
        this.notify();
    }

    public tick(dt: number): void {
        if (!Number.isFinite(dt) || dt <= 0) return;
        this.timeController.advanceTime(dt);
        const timestamp = this.getSimulationTimestamp();
        const gravityOn = this.forces.some((force) => force.name === 'Central Gravity' && force.enabled);
        const next: Satellite[] = [];
        for (const satellite of this.satellites) {
            const state = propagateOrbit(satellite.state, satellite.properties ?? SIM_DEFAULT_CONFIG.defaultProperties,
                timestamp - satellite.state.epoch, this.forces);
            if (!validCartesianState(state) || (gravityOn && !validOrbitalState(state))) this.propagationRejected.push(satellite.id);
            else next.push({ ...satellite, state: { ...state, epoch: timestamp } });
        }
        if (next.length !== this.satellites.length) this.invalidateCatalog();
        this.satellites = next;
        if (this.forecast.state === 'idle' || (this.forecast.state === 'complete'
            && timestamp - this.lastForecastAt >= Math.min(3600, this.settings.horizonSeconds / 2))) this.runForecastNow();
        const realNow = performance.now();
        if (realNow - this.lastNotifyAt >= 500) {
            this.lastNotifyAt = realNow;
            if (this.forecast.state === 'complete') this.pruneResolvedSynthetic();
            this.notify();
        }
    }

    private startLoop(): void {
        if (this.animationFrameId !== null) return;
        const frame = (now: number) => {
            if (this.timeController.isPaused()) {
                this.animationFrameId = null;
                return;
            }
            this.timeController.computeSteps(now).forEach((step) => this.tick(step));
            this.animationFrameId = requestAnimationFrame(frame);
        };
        this.timeController.syncFrameTime(performance.now());
        this.animationFrameId = requestAnimationFrame(frame);
    }

    private stopLoop(): void {
        if (this.animationFrameId !== null) cancelAnimationFrame(this.animationFrameId);
        this.animationFrameId = null;
    }
}
