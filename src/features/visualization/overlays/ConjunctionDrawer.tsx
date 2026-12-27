import type { SimulationState } from '../../../simulation/SimulationState';
import type { ConjunctionStatus } from '../../../models/conjunctionLifecycle';
import { PC_MANEUVER_THRESHOLD } from '../../../config/constants';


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
                        const satA = simState.satellites.find(
                            (sat) => sat.id === event.satelliteAId
                        );
                        const satB = simState.satellites.find(
                            (sat) => sat.id === event.satelliteBId
                        );
                        const statusStyle = STATUS_STYLES[event.status];

                        return (
                            <div
                                key={event.pairKey}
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
                                    {satA?.name ?? event.satelliteAId}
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
                                    {satB?.name ?? event.satelliteBId}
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
                                    <div>Collision: {formatCollisionTime(event.tcaTimestamp)}</div>
                                    <div style={{ color: statusStyle.color, marginTop: 2, fontWeight: 600 }}>
                                        Miss Distance: {(event.missDistanceMeters / 1000).toFixed(2)} km
                                    </div>
                                    {event.pc !== undefined && (
                                        <div
                                            style={{
                                                marginTop: 2,
                                                color: event.pc > 1e-4 ? '#f87171' : '#94a3b8',
                                                fontWeight: event.pc > 1e-4 ? 600 : 400,
                                            }}
                                        >
                                            Pc: {event.pc.toExponential(2)}
                                        </div>
                                    )}
                                </div>
                            </div>
                        );
                    })
                )}
            </div>
        </div>
    );
}