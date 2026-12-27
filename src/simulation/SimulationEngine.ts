// src/simulation/SimulationEngine.ts

import type { Satellite } from '../models/satellite';
import type { ForceModel } from '../core/physics/forces/ForceModel';
import { GravityForce } from '../core/physics/forces/GravityForce';
import {SunGravityForce} from '../core/physics/forces/ThirdBodyForces';
import {MoonGravityForce} from '../core/physics/forces/ThirdBodyForces';
import {AtmosphericDragForce} from "../core/physics/forces/AtmosphericDragForce.ts";
import { propagateRK4 } from '../core/physics/propagator';
import { SIM_DEFAULT_CONFIG } from '../config/simConfig';
import { OFFLINE_CATALOG_V1 } from '../data/fixtures/offlineCatalog';
import { TimeController } from './TimeController';
import type { SimulationState } from './SimulationState';
import { ConjunctionDetector } from './ConjunctionDetector';
import type { ConjunctionEvent } from '../models/conjunction';
import { SolarRadiationPressure } from '../core/physics/forces/SolarRadiationPressure';
import { J2Force } from '../core/physics/forces/J2Force.ts';
import { ConjunctionStore } from './Conjunctionstore';
import type { ForecastConjunctionEvent } from './ConjunctionForecastWorker';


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

    /**
     * Simulation timestamp (seconds) as of the last live detector check.
     * Used alongside lastConjunctionUpdate to bound the gap between
     * checks in SIMULATION time, not just real time — see
     * LIVE_CHECK_MAX_SIM_GAP_SECONDS doc below for why both are needed.
     */
    private lastConjunctionUpdateSimTimestamp = 0;

    private activeConjunctions: ConjunctionEvent[] = [];

    // Unified live+forecast conjunction store — single source of truth
    // for the ConjunctionDrawer's Predicted/Active/Completed timeline.
    private conjunctionStore: ConjunctionStore = new ConjunctionStore();

    /**
     * Real dedicated Web Worker running the 7-day forecast computation
     * off the main thread. Constructed once per SimulationEngine
     * instance (singleton, so once per app lifetime) and reused across
     * every forecast run — spinning up a fresh Worker per run would add
     * unnecessary startup latency for no benefit.
     *
     * This REPLACES the old `Promise.resolve().then()` fake-async call
     * in runForecastNow() — that pattern queued a microtask, which still
     * executes on the main thread and still blocked paint/input for the
     * full duration of the 7-day/5,040-pass computation. This Worker
     * runs on a genuinely separate thread; postMessage/onmessage is the
     * only communication channel, so main thread stays free for the
     * entire computation.
     */
    private forecastWorker: Worker = new Worker(
        new URL('./conjunctionForecast.worker.ts', import.meta.url),
        { type: 'module' }
    );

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

    /**
     * Maximum SIMULATION time (seconds) allowed to pass between live
     * detector checks, independent of the 5000ms real-time gate below.
     *
     * WHY THIS EXISTS: the real-time gate alone is blind to playback
     * speed. At 1x, 5 real seconds is ~5 sim-seconds — fine, nothing
     * meaningful happens in that gap. At 3600x, 5 real seconds is 5
     * HOURS of sim-time — an entire conjunction encounter (rise, TCA,
     * fall) can happen entirely inside that gap, between two
     * instantaneous snapshot checks, and never get evaluated at all,
     * since the detector only linearly extrapolates from whatever the
     * satellites' state happens to be AT the moment it looks, with no
     * memory of what happened in between checks.
     *
     * Set equal to TimeController's maxStep (60s) — the same
     * granularity the physics integrator itself already guarantees per
     * sub-step, so detection resolution is never coarser than the
     * propagation it's supposed to be checking.
     */
    private readonly LIVE_CHECK_MAX_SIM_GAP_SECONDS = 60;

    // Prevents overlapping forecast runs if a refresh interval elapses
    // before the previous run has finished.
    private forecastInFlight = false;

    private catalogVersion = 0;

    // Hard cap on concurrently-live synthetic satellites. Prevents
    // repeated Scenario Engine injections (demo clicks, test-harness
    // loops) from silently growing the catalog — and with it, Stage 1
    // coarse-filter sort cost — without bound.
    private static readonly MAX_SYNTHETIC_SATELLITES = 20;

    // How long (sim seconds) a synthetic satellite stays in the catalog
    // after its conjunction resolves to COMPLETED, before auto-removal.
    // Kept nonzero so a demo audience / test assertion can still observe
    // the resolved state before the object disappears.
    private static readonly SYNTHETIC_CLEANUP_GRACE_SECONDS = 60;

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
                JSON.stringify(OFFLINE_CATALOG_V1)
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
        this.selectedSatelliteId = null;
        this.catalogVersion++;

        this.activeConjunctions = [];
        this.lastConjunctionUpdate = 0;
        this.lastConjunctionUpdateSimTimestamp = 0;

        // Clear unified store on reset — a fresh sim run should not carry
        // over conjunction history/predictions from a previous run.
        this.conjunctionStore.clear();
        this.lastForecastRealMs = 0;

        this.notify();

        // Eagerly kick off the first forecast pass immediately on load,
        // rather than waiting for the first live-check gate to pass
        // inside tick() (5s real-time OR 60 sim-seconds elapsed). Without
        // this, the Conjunction panel legitimately shows "0" for that
        // entire gap — not because nothing is there, but because nothing
        // has been computed yet. Safe to call this early: runForecastNow()
        // now dispatches to a real Worker, so this does not block the UI
        // even though it fires before the animation loop has started.
        this.runForecastNow();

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
            isForecastRunning: this.forecastInFlight,

            // Re-derived fresh against current sim time AND current
            // satellite state on every call — status and Pc can never
            // be stale, regardless of when the underlying event data
            // was last written by the live detector or forecast.
            unifiedConjunctions: this.conjunctionStore.getAll(
                this.timeController.getSimulationTimestamp(),
                this.satellites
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

    // ─── Scenario Engine integration ──────────────────────────────────────────

    /**
     * Injects a single synthetic satellite into the live catalog.
     *
     * Expected to already be fully formed by the Scenario Engine:
     *   - state.position / state.velocity solved via
     *     ScenarioSimulator.solveInterceptState()
     *   - isSynthetic: true
     *   - scenarioId set to buildPairKey(targetId, syntheticId) — this
     *     is what lets pruneSyntheticSatellites() later match this
     *     satellite against its resolved ConjunctionStore event without
     *     needing a separate lookup table.
     *
     * Enforces a hard cap on concurrent synthetic satellites so repeated
     * injection during a demo or test run can't silently grow the
     * catalog — and with it, Stage 1 coarse-filter sort cost — without
     * bound. Pushed into the SAME array getSatellites() returns, so
     * Stage 1 filter, ConjunctionDetector, and the forecast worker all
     * see it as an ordinary satellite with zero code changes on their
     * end — that's the entire point of not building a parallel system.
     *
     * @param satellite Fully-formed synthetic Satellite object
     * @returns true if injected, false if the concurrency cap was hit
     */
    public injectSynthetic(satellite: Satellite): boolean {
        const activeSyntheticCount = this.satellites.filter(
            (s) => s.isSynthetic
        ).length;

        if (activeSyntheticCount >= SimulationEngine.MAX_SYNTHETIC_SATELLITES) {
            return false;
        }

        this.satellites.push(satellite);
        this.catalogVersion++;
        this.notify();
        return true;

    }

    /**
     * Removes ALL synthetic satellites immediately, regardless of their
     * conjunction status. Used by the dev toggle to reset state on demand,
     * separate from the automatic grace-period cleanup in
     * pruneSyntheticSatellites() (which only removes ones that have
     * actually resolved to COMPLETED).
     */
    public clearAllSynthetic(): void {
        const before = this.satellites.length;
        this.satellites = this.satellites.filter((s) => !s.isSynthetic);

        if (this.satellites.length !== before) {
            this.catalogVersion++;
            this.notify();
        }
    }

    /**
     * Returns true if at least one synthetic satellite is currently in
     * the catalog — drives the Inject/Remove toggle in dev UI.
     */
    public hasSynthetic(): boolean {
        return this.satellites.some((s) => s.isSynthetic);
    }

    /**
     * Removes synthetic satellites whose conjunction has been COMPLETED
     * for longer than SYNTHETIC_CLEANUP_GRACE_SECONDS. Matches purely by
     * pairKey (satellite.scenarioId), which requires the injector to
     * have set scenarioId = buildPairKey(targetId, syntheticId) at
     * injection time — see injectSynthetic() doc.
     *
     * Called from the forecast worker's onmessage handler, riding the
     * same cadence as forecast regeneration and
     * ConjunctionStore.pruneCompleted() — no separate timer needed.
     *
     * @param currentSimTimestamp Current simulation time
     */
    private pruneSyntheticSatellites(currentSimTimestamp: number): void {
        const resolvedPairKeys = new Set(
            this.conjunctionStore
                .getAll(currentSimTimestamp, this.satellites)
                .filter(
                    (event) =>
                        event.status === 'COMPLETED' &&
                        currentSimTimestamp - event.tcaTimestamp >
                        SimulationEngine.SYNTHETIC_CLEANUP_GRACE_SECONDS
                )
                .map((event) => event.pairKey)
        );

        if (resolvedPairKeys.size === 0) return;

        const before = this.satellites.length;

        this.satellites = this.satellites.filter(
            (s) =>
                !(
                    s.isSynthetic &&
                    s.scenarioId &&
                    resolvedPairKeys.has(s.scenarioId)
                )
        );

        if (this.satellites.length !== before) {
            this.catalogVersion++;
        }
    }

    /**
     * Forces an immediate live-detector pass AND forecast regeneration,
     * bypassing both normal timers (5s real / 60s sim live-check gates,
     * 1-real-hour forecast interval).
     *
     * WHY THIS EXISTS: a scenario injection can otherwise sit invisible
     * to both detection systems for a while — the live detector might
     * not tick again for a few seconds, and the forecast won't know
     * synthetic satellites exist at all until its next real-hour
     * refresh. Calling this once, right after an injection batch
     * completes, closes that gap deterministically instead of leaving
     * it to chance.
     *
     * NOT called from the regular tick loop or per-satellite during a
     * batch injection — only once, after a batch finishes. Calling it
     * per-frame or per-satellite would defeat the point of the gating
     * on the forecast and reintroduce the CPU-cost problem that gating
     * exists to prevent.
     */
    public forceImmediateCheck(): void {
        const currentSimTimestamp = this.timeController.getSimulationTimestamp();

        this.activeConjunctions = this.conjunctionDetector.detect(
            this.satellites,
            currentSimTimestamp
        );

        this.conjunctionStore.ingestLiveEvents(
            this.activeConjunctions,
            currentSimTimestamp
        );

        this.lastConjunctionUpdate = performance.now();
        this.lastConjunctionUpdateSimTimestamp = currentSimTimestamp;

        this.runForecastNow();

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
        const currentSimTimestamp = this.timeController.getSimulationTimestamp();

        // Two independent gates, either one triggers a check — see
        // LIVE_CHECK_MAX_SIM_GAP_SECONDS doc for why the sim-time gate
        // is necessary alongside the real-time one.
        const realGapExceeded = now - this.lastConjunctionUpdate > 5000;
        const simGapExceeded =
            currentSimTimestamp - this.lastConjunctionUpdateSimTimestamp >
            this.LIVE_CHECK_MAX_SIM_GAP_SECONDS;

        if (realGapExceeded || simGapExceeded) {

            this.activeConjunctions =
                this.conjunctionDetector.detect(
                    this.satellites,
                    currentSimTimestamp
                );

            // Reconcile live detections into the unified store — matches
            // by pair key, preserves firstDetectedAt, updates the rest.
            this.conjunctionStore.ingestLiveEvents(
                this.activeConjunctions,
                currentSimTimestamp
            );

            this.lastConjunctionUpdate = now;
            this.lastConjunctionUpdateSimTimestamp = currentSimTimestamp;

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
     * Delegates the actual work to runForecastNow() once the timer gate
     * passes — see that method for what the forecast run itself does.
     */
    private maybeRunForecast(): void {
        const nowRealMs = performance.now();

        if (this.forecastInFlight) return;
        if (nowRealMs - this.lastForecastRealMs < this.FORECAST_REFRESH_REAL_MS) return;

        this.runForecastNow();
    }

    /**
     * Actual forecast execution — regenerates the 7-day forecast from
     * current catalog state. Invoked from three places with identical
     * logic:
     *   1. reset() — eager first run on load, so the panel is never
     *      showing a false "0 conjunctions" cold-start gap
     *   2. maybeRunForecast() — the normal once-per-real-hour timer gate
     *   3. forceImmediateCheck() — forced once, right after a scenario
     *      injection batch, bypassing the timer entirely
     *
     * The CONTENT still covers 7 sim-days forward from the current
     * simulationTimestamp at the moment it runs — only the trigger
     * CADENCE differs between call sites. Always runs against a FRESH
     * CLONE of the current live catalog — a full regeneration from
     * current state, never an incremental extension of a prior forecast
     * — so it automatically reflects any scenario edits or injected
     * satellites since the last run.
     *
     * Guarded by forecastInFlight to prevent overlapping runs.
     *
     * REAL WEB WORKER — the actual computation runs inside
     * conjunctionForecast.worker.ts, on a genuinely separate thread.
     * This method's job is only to postMessage the request and wire up
     * onmessage to receive the result; it does NOT do any of the RK4
     * propagation or detection work itself, so it never blocks main
     * thread regardless of how long the computation takes.
     *
     * This REPLACES the previous `Promise.resolve().then()` version,
     * which was fake-async: a microtask still runs on the main thread
     * and still blocks paint/input for the full duration of the
     * computation. That was the actual, confirmed root cause of the
     * "Generate Scenario" freeze — the button synchronously triggered
     * the very first forecast run of the session, which had never fired
     * before and therefore froze the tab for the full 5,040-pass
     * computation.
     */
    private runForecastNow(): void {
        if (this.forecastInFlight) return;

        this.forecastInFlight = true;
        this.lastForecastRealMs = performance.now();

        const currentSimTimestamp = this.timeController.getSimulationTimestamp();

        this.forecastWorker.onmessage = (
            event: MessageEvent<ForecastConjunctionEvent[]>
        ) => {
            const forecastEvents = event.data;

            this.conjunctionStore.replaceForecastEvents(forecastEvents);
            this.conjunctionStore.pruneCompleted(currentSimTimestamp);
            this.pruneSyntheticSatellites(currentSimTimestamp);

            this.forecastInFlight = false;

            this.notify();
        };

        this.forecastWorker.onerror = (err: ErrorEvent) => {
            // Surface the failure loudly rather than leaving
            // forecastInFlight stuck true forever, which would silently
            // stop all future forecast runs.
            console.error('Conjunction forecast worker error:', err);
            this.forecastInFlight = false;
        };

        this.forecastWorker.postMessage({
            satellites: this.satellites, // structured-cloned to the worker — never mutated here
            config: {
                horizonSeconds: 7 * 24 * 3600,
                windowSizeSeconds: 6 * 3600,
                startTimestamp: currentSimTimestamp,
            },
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