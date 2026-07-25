// src/simulation/SimulationEngine.ts

import type { Satellite } from '../models/satellite';
import type { ForceModel } from '../core/physics/forces/ForceModel';
import { GravityForce } from '../core/physics/forces/GravityForce';
import {SunGravityForce} from '../core/physics/forces/ThirdBodyForces';
import {MoonGravityForce} from '../core/physics/forces/ThirdBodyForces';
import {AtmosphericDragForce} from "../core/physics/forces/AtmosphericDragForce.ts";
import { propagateRK4 } from '../core/physics/propagator';
import { DEFAULT_SATELLITES, SIM_DEFAULT_CONFIG } from '../config/simConfig';
import { TimeController } from './TimeController';
import type { SimulationState } from './SimulationState';
import { ConjunctionDetector } from './ConjunctionDetector';
import type { ConjunctionEvent } from '../models/conjunction';
import { SolarRadiationPressure } from '../core/physics/forces/SolarRadiationPressure';
import { J2Force } from '../core/physics/forces/J2Force.ts';
import { ConjunctionStore } from './ConjunctionStore';
import { runConjunctionForecast } from './ConjunctionForecastWorker';


export type SimListener = (state: SimulationState) => void;

/**
 * SimulationEngine — singleton coordinator for the orbital simulation.
 * Owns the satellite catalog, force model registry, and animation loop.
 * Delegates all time management to TimeController.
 *
 * High-frequency satellite positions are read directly via getSatellites()
 * by Three.js components — bypassing React state to prevent render storms.
 * Low-frequency UI state (pause, timescale, forces) is broadcast via
 * the observer pattern to React subscribers.
 */
export class SimulationEngine {
    private static instance: SimulationEngine | null = null;

    private satellites: Satellite[]         = [];
    private selectedSatelliteId: string | null = null;
    private initialSatellites: Satellite[] = [];
    private forces: ForceModel[]            = [];
    private listeners: Set<SimListener>     = new Set();
    private animationFrameId: number | null = null;
    private timeController: TimeController  = new TimeController();
    private conjunctionDetector: ConjunctionDetector =
        new ConjunctionDetector();
    private lastConjunctionUpdate = 0;

    private activeConjunctions: ConjunctionEvent[] = [];

    // Unified live+forecast conjunction store — single source of truth
    // for the ConjunctionDrawer's Predicted/Active/Completed timeline.
    private conjunctionStore: ConjunctionStore = new ConjunctionStore();

    /**
     * Real wall-clock timestamp (performance.now(), milliseconds) of the
     * last forecast run. Deliberately NOT simulation-time-based — the
     * intent is "regenerate the 7-day forecast once per real hour of
     * actual usage," full stop, regardless of playback speed. Tying this
     * to simulationTimestamp would mean cranking speed to 300x/600x/3600x
     * silently multiplies background CPU load, which nobody actually
     * wants — speed is a visualization control, not a forecast-cadence
     * control.
     */
    private lastForecastRealMs = 0;

    private readonly FORECAST_REFRESH_REAL_MS = 60 * 60 * 1000; // exactly 1 real hour

    // Prevents overlapping forecast runs if a refresh interval elapses
    // before the previous run has finished.
    private forecastInFlight = false;

    private catalogVersion = 0;

    public getCatalogVersion(): number {
        return this.catalogVersion;
    }

    private constructor() {
        this.reset();
    }

    public static getInstance(): SimulationEngine {
        if (!SimulationEngine.instance) {
            SimulationEngine.instance = new SimulationEngine();
        }
        return SimulationEngine.instance;
    }

    // ─── Lifecycle ─────────────────────────────────────────────────────────────

    /**
     * Resets simulation to initial configuration.
     * Stops the loop, reloads default satellites, resets time.
     */
    public reset(): void {
        this.stopLoop();

        if (this.initialSatellites.length > 0) {
            this.satellites = JSON.parse(
                JSON.stringify(this.initialSatellites)
            );
        } else {
            this.satellites = JSON.parse(
                JSON.stringify(DEFAULT_SATELLITES)
            );
        }

        this.forces = [
            new GravityForce(),
            new SunGravityForce(),
            new MoonGravityForce(),
            new SolarRadiationPressure(),
            new J2Force(),
            new AtmosphericDragForce(),

        ];

        this.timeController.reset();

        this.activeConjunctions = [];

        // Clear unified store on reset — a fresh sim run should not carry
        // over conjunction history/predictions from a previous run.
        this.conjunctionStore.clear();
        this.lastForecastRealMs = 0; // forces an immediate forecast on next tick cycle

        this.notify();

        this.startLoop();
    }

    // ─── Observer ──────────────────────────────────────────────────────────────

    /**
     * Subscribes to low-frequency simulation state changes.
     * Fires immediately with current state on subscription.
     * Returns unsubscribe function for React useEffect cleanup.
     *
     * @param listener Callback receiving SimulationState snapshots
     */
    public subscribe(listener: SimListener): () => void {
        this.listeners.add(listener);
        listener(this.getState());
        return () => {
            this.listeners.delete(listener);
        };
    }

    /**
     * Broadcasts current state to all React subscribers.
     * Only called on low-frequency events — never per frame.
     */
    private notify(): void {
        const state = this.getState();
        this.listeners.forEach((l) => l(state));
    }

    // ─── State ─────────────────────────────────────────────────────────────────

    /**
     * Returns full simulation state snapshot for React UI consumption.
     */
    public getState(): SimulationState {
        return {
            satellites: this.satellites,
            epoch:      this.timeController.getEpoch(),
            simulationTimestamp:
                this.timeController.getSimulationTimestamp(),
            isPaused:   this.timeController.isPaused(),
            timeScale:  this.timeController.getTimeScale(),

            selectedSatelliteId: this.selectedSatelliteId,

            forces:     this.forces.map((f) => ({
                name:    f.name,
                enabled: f.enabled,
            })),
            activeConjunctions: this.activeConjunctions,

            // Re-derived fresh against current sim time on every call —
            // status can never be stale, regardless of when the underlying
            // event data was last written by the live detector or forecast.
            unifiedConjunctions: this.conjunctionStore.getAll(
                this.timeController.getSimulationTimestamp()
            ),
        };
    }

    /**
     * Direct satellite position getter for Three.js render loop.
     * Bypasses React state entirely — no re-renders triggered.
     */
    public getSatellites(): Satellite[] {
        return this.satellites;
    }

    /**
     * Current simulation epoch in seconds from t=0.
     * Read by Earth.tsx every frame for rotation calculation.
     */
    public getEpoch(): number {
        return this.timeController.getEpoch();
    }

    public getSimulationTimestamp(): number {
        return this.timeController.getSimulationTimestamp();
    }

    public selectSatellite(id: string): void {
        this.selectedSatelliteId = id;
        this.notify();
    }

    public clearSelection(): void {
        this.selectedSatelliteId = null;
        this.notify();
    }

    public getSelectedSatelliteId(): string | null {
        return this.selectedSatelliteId;
    }

    /**
     * Returns active force model instances.
     * Used by OrbitPaths and research panels.
     */
    public getForceModels(): ForceModel[] {
        return this.forces;
    }

    /**
     * Replaces the satellite catalog with live TLE data.
     * Called once on app startup after TLE fetch completes.
     *
     * @param satellites Array of satellites from loadTLESatellites()
     */
    public loadSatellites(satellites: Satellite[]): void {

        console.log(
            "Total satellites loaded:",
            satellites.length
        );

        console.log(
            "Unique IDs:",
            new Set(
                satellites.map(s => s.id)
            ).size
        );

        this.initialSatellites = JSON.parse(
            JSON.stringify(satellites)
        );

        this.satellites = JSON.parse(
            JSON.stringify(satellites)
        );

        this.catalogVersion++;


        this.notify();
    }

    // ─── Controls ──────────────────────────────────────────────────────────────

    /**
     * Toggles play/pause. Starts or stops the animation loop.
     * Guards against StrictMode double-mount by checking state first.
     */
    public togglePause(): void {
        this.timeController.togglePause();
        if (!this.timeController.isPaused()) {
            this.startLoop();
        } else {
            this.stopLoop();
        }
        this.notify();
    }

    /**
     * Updates simulation time scale multiplier.
     * Clamped to [0.1, 100000] inside TimeController.
     *
     * @param scale Multiplier — 60 means 1 real second = 60 sim seconds
     */
    public setTimeScale(scale: number): void {
        this.timeController.setTimeScale(scale);
        this.notify();
    }

    /**
     * Toggles a force model on or off by name.
     * Allows runtime physics experimentation without restart.
     *
     * @param name Force model name as defined by ForceModel.name
     */
    public toggleForce(name: string): void {
        const force = this.forces.find((f) => f.name === name);
        if (force) {
            force.enabled = !force.enabled;
            this.notify();
        }
    }

    // ─── Propagation ───────────────────────────────────────────────────────────

    /**
     * Advances all satellites by one RK4 time step.
     * Called by the animation loop with sub-step sizes from TimeController.
     * Epoch advancement is handled separately via timeController.advanceEpoch()
     * to keep time management fully owned by TimeController.
     *
     * @param dt Simulation delta time in seconds — must be positive
     */
    public tick(dt: number): void {
        if (dt <= 0) return;

        for (const sat of this.satellites) {
            sat.state = propagateRK4(
                sat.state,
                sat.properties ?? SIM_DEFAULT_CONFIG.defaultProperties,
                dt,
                this.forces
            );
        }

        const now = performance.now();

        if (now - this.lastConjunctionUpdate > 5000) {

            this.activeConjunctions =
                this.conjunctionDetector.detect(
                    this.satellites,
                    this.timeController.getSimulationTimestamp()
                );

            // Reconcile live detections into the unified store — matches
            // by pair key, preserves firstDetectedAt, updates the rest.
            this.conjunctionStore.ingestLiveEvents(
                this.activeConjunctions,
                this.timeController.getSimulationTimestamp()
            );

            this.lastConjunctionUpdate = now;

            this.maybeRunForecast();

            this.notify();
        }

    }

    /**
     * Checks whether it's time to regenerate the 7-day conjunction
     * forecast, and fires it if so.
     *
     * Gated PURELY on real wall-clock elapsed time (performance.now()),
     * NOT simulation time — intentional. Playback speed (60x, 300x,
     * 3600x...) is a visualization control; it should not multiply how
     * often this expensive background job runs. "Once per real hour of
     * actual usage" is the contract, regardless of how fast sim-time is
     * moving underneath it.
     *
     * The forecast's CONTENT still covers 7 sim-days forward from the
     * current simulationTimestamp at the moment it runs — only the
     * trigger CADENCE is real-time-based. At very high speeds, this
     * means the forecast can go a while without covering time the user
     * has already sim-passed (it "catches up" on the next real-hour
     * refresh) — an accepted tradeoff for a dev/demo tool, not suitable
     * as-is for live operational use without revisiting this gate.
     *
     * Always runs against a FRESH CLONE of the current live catalog —
     * a full regeneration from current state, never an incremental
     * extension of a prior forecast — so it automatically reflects any
     * scenario edits or injected satellites since the last run.
     *
     * Guarded by forecastInFlight to prevent overlapping runs.
     *
     * NOTE: this should eventually dispatch to a dedicated Web Worker
     * (postMessage/onmessage) rather than running inline on the main
     * thread via a microtask — inline here so data flow stays explicit
     * until that wiring is done. This IS the current source of
     * intermittent freezing during a forecast run; the real-time gate
     * fixes the FREQUENCY of freezes, not their existence. Do not treat
     * this as a substitute for the worker migration.
     */
    private maybeRunForecast(): void {
        const nowRealMs = performance.now();

        if (this.forecastInFlight) return;
        if (nowRealMs - this.lastForecastRealMs < this.FORECAST_REFRESH_REAL_MS) return;

        this.forecastInFlight = true;
        this.lastForecastRealMs = nowRealMs;

        const currentSimTimestamp = this.timeController.getSimulationTimestamp();

        Promise.resolve().then(() => {
            try {
                const forecastEvents = runConjunctionForecast(
                    this.satellites, // read-only — cloned internally, never mutated
                    {
                        horizonSeconds: 7 * 24 * 3600,
                        windowSizeSeconds: 6 * 3600,
                        startTimestamp: currentSimTimestamp,
                    }
                );

                this.conjunctionStore.replaceForecastEvents(forecastEvents);
                this.conjunctionStore.pruneCompleted(currentSimTimestamp);

                this.notify();
            } finally {
                this.forecastInFlight = false;
            }
        });
    }

    // ─── Animation Loop ────────────────────────────────────────────────────────

    /**
     * Starts the requestAnimationFrame loop.
     * Guard prevents duplicate loops if called while already running.
     *
     * Each frame:
     *  1. TimeController computes RK4-stable sub-steps for this frame
     *  2. Each sub-step propagates all satellites via RK4
     *  3. Each sub-step advances the epoch in TimeController
     *  4. Loop schedules next frame
     */
    private startLoop(): void {
        if (this.animationFrameId !== null) return;

        const run = (now: number) => {
            if (this.timeController.isPaused()) {
                this.stopLoop();
                return;
            }

            // Get RK4-stable sub-steps for this frame from TimeController
            const steps = this.timeController.computeSteps(now);

            for (const step of steps) {
                this.tick(step);

                this.timeController.advanceTime(step);
            }

            this.animationFrameId = requestAnimationFrame(run);
        };

        this.timeController.syncFrameTime(performance.now());
        this.animationFrameId = requestAnimationFrame(run);
    }

    /**
     * Cancels the active animation frame and clears the reference.
     */
    private stopLoop(): void {
        if (this.animationFrameId !== null) {
            cancelAnimationFrame(this.animationFrameId);
            this.animationFrameId = null;
        }
    }
}