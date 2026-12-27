import type { SimulationState } from '../../../simulation/SimulationState';
import { severity } from '../../../config/conjunctionConfig';
import { SimulationEngine } from '../../../simulation/SimulationEngine';
import type { ConjunctionStatus } from '../../../models/conjunctionLifecycle';


interface ConjunctionDrawerProps {
    isOpen: boolean;
    onClose: () => void;
    simState: SimulationState;
}

/**
 * Formats a simulation timestamp (seconds) as a collision date/time.
 *
 * tcaTimestamp is real Unix SECONDS: TimeController.simulationTimestamp
 * initializes at Date.now()/1000 and advances forward by real simulated
 * seconds (see TimeController.advanceTime — fixed to stay in seconds,
 * previously mixed seconds/milliseconds). Safe to multiply by 1000 and
 * pass directly to Date here.
 */
function formatCollisionTime(tcaTimestamp: number): string {
    const date = new Date(tcaTimestamp * 1000);
    return date.toLocaleString(undefined, {
        timeZone: 'UTC',
        second: '2-digit',
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
    });
}

const STATUS_STYLES: Record<ConjunctionStatus, { label: string; color: string; bg: string }> = {
    PREDICTED: { label: 'PREDICTED', color: '#38bdf8', bg: 'rgba(56,189,248,0.1)' },
    ACTIVE:    { label: 'ACTIVE',    color: '#f87171', bg: 'rgba(248,113,113,0.1)' },
    COMPLETED: { label: 'COMPLETED', color: '#64748b', bg: 'rgba(100,116,139,0.1)' },
};

export function ConjunctionDrawer({
                                      isOpen,
                                      onClose,
                                      simState,
                                  }: ConjunctionDrawerProps) {

    // NOTE: now reads from the unified store output, not activeConjunctions.
    // activeConjunctions is still populated on SimulationState for backward
    // compatibility elsewhere, but this drawer is the unified lifecycle view.
    const engine = SimulationEngine.getInstance();
    const { forecast, forecastSettings } = simState;
    const names = new Map(simState.satellites.map((satellite) => [satellite.id, satellite.name]));
    const sortedEvents = [...simState.unifiedConjunctions]
        .sort((a, b) => a.missDistanceMeters - b.missDistanceMeters);

    return (
        <div
            style={{
                position: 'absolute',
                left: 0,
                top: 0,
                width: '320px',
                height: '100%',
                background: '#0b1220',
                borderRight: '1px solid rgba(56,189,248,0.2)',
                transform: isOpen ? 'translateX(0)' : 'translateX(-100%)',
                transition: 'transform 0.3s ease',
                pointerEvents: 'auto',
                zIndex: 20,
                display: 'flex',
                flexDirection: 'column',
            }}
        >
            {/* Header */}
            <div
                style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '20px',
                    borderBottom: '1px solid rgba(56,189,248,0.2)',
                }}
            >
                <div>
                    <h2
                        style={{
                            margin: 0,
                            color: '#67e8f9',
                            fontSize: '18px',
                            fontWeight: 600,
                            letterSpacing: '1px',
                        }}
                    >
                        CONJUNCTION CENTER
                    </h2>

                    <div
                        style={{
                            marginTop: 4,
                            fontSize: 11,
                            color: '#64748b',
                            fontFamily: 'monospace',
                        }}
                    >
                        Total Events: {sortedEvents.length}
                    </div>
                </div>

                <button
                    onClick={onClose}
                    aria-label="Close conjunctions"
                    style={{
                        background: 'transparent',
                        border: 'none',
                        color: '#67e8f9',
                        fontSize: '20px',
                        cursor: 'pointer',
                    }}
                >
                    ✕
                </button>
            </div>

            {/* Event List */}
            <div
                style={{
                    flex: 1,
                    overflowY: 'auto',
                    padding: '12px',
                }}
            >
                <div style={{ fontSize: 12, color: '#a8d8f0', marginBottom: 12 }}>
                    <div role="status">Forecast {forecast.state} ({Math.round(forecast.progress * 100)}%)</div>
                    {forecast.message && <div>{forecast.message}</div>}
                    {forecast.start !== undefined && forecast.end !== undefined && (
                        <div>{formatCollisionTime(forecast.start)} to {formatCollisionTime(forecast.end)} UTC</div>
                    )}
                    <div>Horizon: {forecastSettings.horizonSeconds / 3600} h, cadence: {forecastSettings.stepSeconds} s, screen: {forecastSettings.distanceMeters} m</div>
                    {(forecast.rejected?.length || simState.rejectedCatalogIds.length) ? (
                        <div>Rejected objects: {[...new Set([...simState.rejectedCatalogIds, ...(forecast.rejected ?? [])])].join(', ')}</div>
                    ) : null}
                    <form key={JSON.stringify(forecastSettings)} onSubmit={(event) => {
                        event.preventDefault();
                        const values = new FormData(event.currentTarget);
                        engine.setForecastSettings({
                            horizonSeconds: Number(values.get('hours')) * 3600,
                            stepSeconds: Number(values.get('cadence')),
                            distanceMeters: Number(values.get('distance')),
                            useAssumedCovariance: values.has('covariance'),
                        });
                    }}>
                        <label>Hours <input name="hours" type="number" min="0.01" max="168" step="any"
                            defaultValue={forecastSettings.horizonSeconds / 3600} required /></label>
                        <label>Step (s) <input name="cadence" type="number" min="1" max="60" step="any"
                            defaultValue={forecastSettings.stepSeconds} required /></label>
                        <label>Distance (m) <input name="distance" type="number" min="1" max="100000" step="any"
                            defaultValue={forecastSettings.distanceMeters} required /></label>
                        <label><input name="covariance" type="checkbox" defaultChecked={forecastSettings.useAssumedCovariance} />
                            Assume synthetic covariance</label>
                        <div><button type="submit">Run forecast</button>
                            {forecast.state === 'running' && <button type="button" onClick={() => engine.cancelForecast()}>Cancel forecast</button>}
                        </div>
                    </form>
                </div>
                {sortedEvents.length === 0 ? (
                    <div
                        style={{
                            color: '#64748b',
                            fontSize: 12,
                            fontFamily: 'monospace',
                        }}
                    >
                        No conjunctions detected.
                    </div>
                ) : (
                    sortedEvents.map((event) => {
                        const statusStyle = STATUS_STYLES[event.status];

                        return (
                            <div
                                key={event.id}
                                style={{
                                    marginBottom: 10,
                                    padding: 12,
                                    borderRadius: 8,
                                    border: `1px solid ${statusStyle.color}33`,
                                    background: statusStyle.bg,
                                }}
                            >
                                {/* Status badge */}
                                <div
                                    style={{
                                        display: 'inline-block',
                                        fontSize: 9,
                                        fontWeight: 700,
                                        letterSpacing: '0.5px',
                                        color: statusStyle.color,
                                        border: `1px solid ${statusStyle.color}55`,
                                        borderRadius: 4,
                                        padding: '2px 6px',
                                        marginBottom: 8,
                                        fontFamily: 'monospace',
                                    }}
                                >
                                    {statusStyle.label}
                                </div>

                                <div
                                    style={{
                                        color: '#e2e8f0',
                                        fontSize: 11,
                                        fontWeight: 600,
                                        fontFamily: 'monospace',
                                    }}
                                >
                                    {names.get(event.satelliteAId) ?? event.satelliteAId}
                                </div>
                                <div style={{ fontSize: 10, color: '#64748b' }}>
                                    A: {event.satelliteAId}
                                </div>

                                <div style={{ color: '#94a3b8', fontSize: 10, margin: '4px 0' }}>
                                    ↕
                                </div>

                                <div
                                    style={{
                                        color: '#e2e8f0',
                                        fontSize: 11,
                                        fontWeight: 600,
                                        fontFamily: 'monospace',
                                    }}
                                >
                                    {names.get(event.satelliteBId) ?? event.satelliteBId}
                                </div>
                                <div style={{ fontSize: 10, color: '#64748b' }}>
                                    B: {event.satelliteBId}
                                </div>

                                {/* Collision date/time + distance — new block */}
                                {/* Collision date/time + distance + Pc */}
                                <div
                                    style={{
                                        marginTop: 8,
                                        paddingTop: 8,
                                        borderTop: '1px solid rgba(148,163,184,0.1)',
                                        fontSize: 10,
                                        color: '#94a3b8',
                                        fontFamily: 'monospace',
                                    }}
                                >
                                    <button type="button" aria-pressed={simState.selectedConjunctionId === event.id}
                                        onClick={() => engine.selectConjunction(event.id)}>Highlight pair</button>
                                    <div>TCA: {formatCollisionTime(event.tcaTimestamp)} UTC{event.boundary ? ' (window boundary)' : ''}</div>
                                    <div>Relative speed: {event.relativeVelocityMps.toFixed(1)} m/s</div>
                                    <div>Severity: {severity(event.missDistanceMeters)}</div>
                                    <div style={{ color: statusStyle.color, marginTop: 2, fontWeight: 600 }}>
                                        Miss Distance: {(event.missDistanceMeters / 1000).toFixed(2)} km
                                    </div>
                                    {event.pc !== undefined && (
                                        <div
                                            style={{
                                                marginTop: 2,
                                                color: '#94a3b8',
                                            }}
                                        >
                                            Modeled Pc: {event.pc.toExponential(2)}
                                        </div>
                                    )}
                                    <div>{event.pcProvenance}</div>
                                </div>
                            </div>
                        );
                    })
                )}
            </div>
        </div>
    );
}