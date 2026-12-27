// src/features/visualization/overlays/Topbar.tsx

import { useState, useEffect, useRef } from 'react';
import type { SimulationState } from '../../../simulation/SimulationState';
import { SimulationEngine } from '../../../simulation/SimulationEngine';

function formatUTC(timestamp: number): string {
    return new Date(timestamp*1000).toLocaleString('en-GB', {
        timeZone: 'UTC',
        year: 'numeric',
        month: 'short',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
    });
}

function formatIST(timestamp: number): string {
    return new Date(timestamp*1000).toLocaleString('en-GB', {
        timeZone: 'Asia/Kolkata',
        year: 'numeric',
        month: 'short',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
    });
}

interface TopbarProps {
    simState: SimulationState;
    onOpenConjunctions: () => void;
}

export function Topbar({
                           simState,
                           onOpenConjunctions,
                       }: TopbarProps) {
    const engine = SimulationEngine.getInstance();

    const selectedSatellite = simState.satellites.find(
        sat => sat.id === simState.selectedSatelliteId
    );
    const [liveTimestamp, setLiveTimestamp] = useState(
        engine.getSimulationTimestamp()
    );
    const rafRef = useRef<number>(0);

    useEffect(() => {
        const tick = () => {
            setLiveTimestamp(
                engine.getSimulationTimestamp()
            );

            rafRef.current = requestAnimationFrame(tick);
        };

        rafRef.current = requestAnimationFrame(tick);

        return () => {
            cancelAnimationFrame(rafRef.current);
        };
    }, [engine]);

    return (
        <div style={{
            position: 'absolute',
            top: 0, left: 0, right: 0,
            height: 44,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0 20px',
            background: 'linear-gradient(to bottom, rgba(6,13,26,0.95), transparent)',
            pointerEvents: 'auto',
            zIndex: 20,
        }}>

            {/* Logo */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>

                <div style={{
                    width: 7,
                    height: 7,
                    borderRadius: '50%',
                    background: simState.isPaused ? '#f87171' : '#1d9e75',
                    boxShadow: simState.isPaused
                        ? '0 0 6px #f87171'
                        : '0 0 6px #1d9e75',
                    transition: 'all 0.3s',
                }} />

                <span style={{
                    fontSize: 13,
                    fontWeight: 600,
                    color: '#7dd3fc',
                    letterSpacing: '0.12em',
                    fontFamily: 'monospace',
                }}>
        Q-LEOGUARD
    </span>

                {selectedSatellite && (
                    <div
                        style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: 8,
                            marginLeft: 16,
                            padding: '3px 8px',
                            borderRadius: 4,
                            border: '1px solid #f8717133',
                            background: 'rgba(248,113,113,0.08)',
                            fontFamily: 'monospace',
                            fontSize: 11,
                        }}
                    >
            <span style={{
                color: '#f87171',
                fontWeight: 600,
            }}>
                SELECTED
            </span>

                        <span style={{
                            color: '#e2e8f0',
                        }}>
                {selectedSatellite.name}
            </span>

                        <button
                            onClick={() => engine.clearSelection()}
                            aria-label="Clear satellite selection"
                            style={{
                                background: 'transparent',
                                border: 'none',
                                color: '#f87171',
                                cursor: 'pointer',
                                fontSize: 12,
                                padding: 0,
                            }}
                        >
                            ✕
                        </button>
                    </div>
                )}

            </div>

            {/* Stats */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 24 }}>
                <Stat label="tracked" value={String(simState.satellites.length)} />

                <div
                    style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 8,
                        fontSize: 11,
                        color: '#4a8ab0',
                        fontFamily: 'monospace',
                    }}
                >
                    conjunctions

                    <span
                        style={{
                            color: '#f87171',
                            fontWeight: 600,
                        }}
                    >
        {simState.activeConjunctions.length}
    </span>

                    <button
                        onClick={onOpenConjunctions}
                        aria-label="View conjunctions"
                        style={{
                            background: 'rgba(248,113,113,0.08)',
                            border: '1px solid #f8717133',
                            color: '#f87171',
                            borderRadius: 4,
                            padding: '2px 8px',
                            fontSize: 10,
                            fontFamily: 'monospace',
                            cursor: 'pointer',
                        }}
                    >
                        VIEW
                    </button>
                </div>

                <Stat
                    label="utc"
                    value={formatUTC(liveTimestamp)}
                    highlight
                />

                <Stat
                    label="ist"
                    value={formatIST(liveTimestamp)}
                />
                <Stat label="speed" value={`${simState.timeScale}×`} />
                <div style={{
                    display: 'flex', alignItems: 'center', gap: 5,
                    fontSize: 10,
                    color: simState.isPaused ? '#f87171' : '#1d9e75',
                    border: `0.5px solid ${simState.isPaused ? '#f8717144' : '#1d9e7544'}`,
                    padding: '2px 8px', borderRadius: 4,
                    fontFamily: 'monospace', letterSpacing: '0.06em',
                    transition: 'all 0.3s',
                }}>
                    <div style={{
                        width: 5, height: 5, borderRadius: '50%',
                        background: simState.isPaused ? '#f87171' : '#1d9e75',
                    }} />
                    {simState.isPaused ? 'PAUSED' : 'LIVE'}
                </div>
            </div>
        </div>
    );
}

function Stat({ label, value, highlight = false }: {
    label: string;
    value: string;
    highlight?: boolean;
}) {
    return (
        <div style={{ fontSize: 11, color: '#4a8ab0', fontFamily: 'monospace' }}>
            {label}{' '}
            <span style={{ color: highlight ? '#7dd3fc' : '#a8d8f0', fontWeight: 500 }}>
        {value}
      </span>
        </div>
    );
}