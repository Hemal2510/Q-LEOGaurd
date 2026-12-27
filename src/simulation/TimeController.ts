import { SIM_DEFAULT_CONFIG } from '../config/simConfig';

export class TimeController {
    private origin = 0;
    private elapsed = 0;
    private lastFrameTime = 0;
    private timeScale: number = SIM_DEFAULT_CONFIG.defaultTimeScale;
    private paused = SIM_DEFAULT_CONFIG.startPaused;

    public computeSteps(nowMs: number): number[] {
        if (this.paused) return [];
        const delta = Math.max(0, Math.min((nowMs - this.lastFrameTime) / 1000, 1));
        const duration = delta * this.timeScale;
        if (duration < SIM_DEFAULT_CONFIG.minTimeStep) return [];
        this.lastFrameTime = nowMs;
        const count = Math.ceil(duration / SIM_DEFAULT_CONFIG.maxTimeStep);
        return Array<number>(count).fill(duration / count);
    }

    public advanceTime(dt: number): void { this.elapsed += dt; }
    public syncFrameTime(nowMs: number): void { this.lastFrameTime = nowMs; }
    public togglePause(): void {
        this.paused = !this.paused;
        this.syncFrameTime(performance.now());
    }
    public setTimeScale(scale: number): void {
        if (Number.isFinite(scale)) this.timeScale = Math.max(0.1, Math.min(scale, 3600));
    }
    public reset(epoch = Date.now() / 1000): void {
        this.origin = epoch;
        this.elapsed = 0;
        this.lastFrameTime = 0;
        this.paused = SIM_DEFAULT_CONFIG.startPaused;
        this.timeScale = SIM_DEFAULT_CONFIG.defaultTimeScale;
    }
    public getEpoch(): number { return this.elapsed; }
    public isPaused(): boolean { return this.paused; }
    public getTimeScale(): number { return this.timeScale; }
    public getSimulationTimestamp(): number { return this.origin + this.elapsed; }
}
