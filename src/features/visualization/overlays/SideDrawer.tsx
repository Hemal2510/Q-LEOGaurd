// src/features/visualization/overlays/SideDrawer.tsx

import { useCallback, useState } from 'react';
import { SimulationEngine } from '../../../simulation/SimulationEngine';
import type { SimulationState } from '../../../simulation/SimulationState';
import type { DrawerType } from './types';
import { injectDevTestBatch } from '../../../scenario/devTestInjection';
import {
    generateManualScenario,
    generateWeightedCollisionScenario,
    TCA_WINDOW_OPTIONS,
    MISS_DISTANCE_OPTIONS,
    COLLISION_COUNT_OPTIONS,
} from '../../../scenario/RandomScenarioGenerator';

const TIME_SCALES = [1, 10, 60, 300, 600, 3600];

interface SideDrawerProps {
    activeDrawer: DrawerType;
    simState: SimulationState;
}

/**
 * SideDrawer — slide-in panel triggered by SideRail buttons.
 * Slides in from the right, sits just left of the rail.
 * Never covers more than 260px of horizontal canvas space.
 *
 * Panels:
 *  - satellites  → tracked object list with altitude + regime
 *  - forces      → force model toggles
 *  - scenario    → Scenario Engine batch inject/remove (dev)
 *  - settings    → time scale presets
 */
export function SideDrawer({ activeDrawer, simState }: SideDrawerProps) {
    const engine = SimulationEngine.getInstance();


    const sideDrawerOpen =
        activeDrawer === 'satellites' ||
        activeDrawer === 'forces' ||
        activeDrawer === 'scenario' ||
        activeDrawer === 'settings';


    const handleToggleForce = useCallback((name: string) => {
        engine.toggleForce(name);
    }, []);

    const handleTimeScale = useCallback((scale: number) => {
        engine.setTimeScale(scale);
    }, []);

    return (
        <div style={{
            position: 'absolute',
            right: sideDrawerOpen ? 58 : -300,
            top: '50%',
            transform: 'translateY(-50%)',
            width: 260,
            maxHeight: '70vh',
            background: 'rgba(6, 13, 26, 0.92)',
            border: '0.5px solid #1a3a5c',
            borderRadius: 12,
            padding: '14px 16px',
            backdropFilter: 'blur(12px)',
            pointerEvents: sideDrawerOpen ? 'auto' : 'none',
            transition: 'right 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
            overflowY: 'auto',
            zIndex: 19,
        }}>

            {/* Satellites panel */}
            {activeDrawer === 'satellites' && (
                <SatellitesPanel simState={simState} />
            )}

            {/* Forces panel */}
            {activeDrawer === 'forces' && (
                <ForcesPanel
                    simState={simState}
                    onToggleForce={handleToggleForce}
                />
            )}

            {/* Scenario Engine panel */}
            {activeDrawer === 'scenario' && (
                <ScenarioPanel simState={simState} />
            )}

            {/* Settings panel */}
            {activeDrawer === 'settings' && (
                <SettingsPanel
                    simState={simState}
                    onTimeScale={handleTimeScale}
                />
            )}

        </div>
    );
}

// ─── Drawer panels ────────────────────────────────────────────────────────────

function SatellitesPanel({ simState }: { simState: SimulationState }) {
    const engine = SimulationEngine.getInstance();
    return (
        <div>
            <DrawerTitle>Tracked Objects</DrawerTitle>
            {simState.satellites.map((sat) => {
                const altM =
                    Math.sqrt(
                        sat.state.position[0] ** 2 +
                        sat.state.position[1] ** 2 +
                        sat.state.position[2] ** 2
                    ) - 6_371_000;

                const altKm = (altM / 1000).toFixed(0);
                const regime =
                    altM < 2_000_000 ? 'LEO' :
                        altM < 35_000_000 ? 'MEO' : 'GEO';
                const color =
                    altM < 2_000_000 ? '#7dd3fc' :
                        altM < 35_000_000 ? '#86efac' : '#fcd34d';
                const isSelected =
                    sat.id === simState.selectedSatelliteId;

                return (
                    <div
                        key={sat.id}
                        onClick={() => engine.selectSatellite(sat.id)}
                        style={{
                            padding: '8px',
                            borderBottom: '0.5px solid #1a3a5c',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',

                            cursor: 'pointer',

                            background: isSelected
                                ? 'rgba(55,138,221,0.15)'
                                : 'transparent',

                            borderRadius: 6,

                            transition: 'all 0.15s',
                        }}
                    >
                        <div>
                            <div style={{
                                fontSize: 11,
                                color: '#a8d8f0',
                                fontWeight: 500,
                                fontFamily: 'monospace',
                            }}>
                                {sat.name}
                                {sat.isSynthetic && (
                                    <span style={{ color: '#f472b6', marginLeft: 6 }}>
                                        SYN
                                    </span>
                                )}
                            </div>
                            <div style={{
                                fontSize: 10,
                                color: '#3d6a8a',
                                marginTop: 2,
                                fontFamily: 'monospace',
                            }}>
                                {altKm} km
                            </div>
                        </div>
                        <div style={{
                            fontSize: 10,
                            color,
                            border: `0.5px solid ${color}44`,
                            padding: '2px 7px',
                            borderRadius: 4,
                            fontFamily: 'monospace',
                        }}>
                            {regime}
                        </div>
                    </div>
                );
            })}
        </div>
    );
}

function ForcesPanel({
                         simState,
                         onToggleForce,
                     }: {
    simState: SimulationState;
    onToggleForce: (name: string) => void;
}) {
    return (
        <div>
            <DrawerTitle>Force Models</DrawerTitle>
            {simState.forces.map((force) => (
                <div
                    key={force.name}
                    style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '10px 0',
                        borderBottom: '0.5px solid #1a3a5c',
                    }}
                >
                    <div style={{
                        fontSize: 11,
                        color: '#a8d8f0',
                        fontFamily: 'monospace',
                    }}>
                        {force.name}
                    </div>

                    {/* Toggle switch */}
                    <button
                        onClick={() => onToggleForce(force.name)}
                        title={force.enabled ? 'Disable' : 'Enable'}
                        style={{
                            width: 36,
                            height: 20,
                            borderRadius: 10,
                            border: 'none',
                            background: force.enabled ? '#1d9e75' : '#1a3a5c',
                            cursor: 'pointer',
                            position: 'relative',
                            transition: 'background 0.2s',
                            flexShrink: 0,
                        }}
                    >
                        <div style={{
                            position: 'absolute',
                            top: 2,
                            left: force.enabled ? 18 : 2,
                            width: 16,
                            height: 16,
                            borderRadius: '50%',
                            background: '#fff',
                            transition: 'left 0.2s',
                        }} />
                    </button>
                </div>
            ))}
        </div>
    );
}

/**
 * ScenarioPanel — dedicated panel for the Scenario Engine, split out of
 * Settings per request. Currently a single dev-mode batch inject/remove
 * toggle (up to 10 synthetic satellites). Will grow into full
 * Benchmark/Random tabs with parameter controls once this core mechanism
 * is fully verified — see ScenarioSimulator.ts / devTestInjection.ts.
 */
function ScenarioPanel({ simState }: { simState: SimulationState }) {
    const [mode, setMode] = useState<'manual' | 'random'>('manual');
    const [collisionCount, setCollisionCount] = useState(1);
    const [tcaIndex, setTcaIndex] = useState(0);
    const [missIndex, setMissIndex] = useState(0);
    const [lastResult, setLastResult] = useState<string | null>(null);
    const engine = SimulationEngine.getInstance();

    const syntheticCount = simState.satellites.filter((s) => s.isSynthetic).length;
    const hasSynthetic = syntheticCount > 0;

    const formatResult = (result: ReturnType<typeof generateManualScenario>) => {
        if (result.success && result.colliders) {
            const summary = result.colliders
                .map((c) => `${c.targetName} @ ${(c.tcaOffsetSeconds / 3600).toFixed(1)}h, ${c.missDistanceMeters.toFixed(0)}m`)
                .join(' | ');
            setLastResult(`${result.colliders.length} collision(s): ${summary} (+${result.fillerCount} filler)`);
        } else {
            setLastResult(`Failed: ${result.reason}`);
        }
    };

    const handleGenerate = () => {
        try {
            const result =
                mode === 'manual'
                    ? generateManualScenario(
                        collisionCount,
                        TCA_WINDOW_OPTIONS[tcaIndex].value,
                        MISS_DISTANCE_OPTIONS[missIndex].value,
                        5
                    )
                    : generateWeightedCollisionScenario(
                        5,
                        COLLISION_COUNT_OPTIONS,
                        TCA_WINDOW_OPTIONS,
                        MISS_DISTANCE_OPTIONS,
                        1800,
                        [500, 3000],
                        Date.now()
                    );
            formatResult(result);
        } catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            console.error('Scenario generation crashed:', err);
            setLastResult(`Error: ${message}`);
        }
    };

    const handleClear = () => { engine.clearAllSynthetic(); setLastResult(null); };

    const btnStyle = (active: boolean) => ({
        padding: '5px 10px',
        borderRadius: 5,
        border: `0.5px solid ${active ? '#f472b6' : '#1a3a5c'}`,
        background: active ? 'rgba(244, 114, 182, 0.15)' : 'transparent',
        color: active ? '#f472b6' : '#3d6a8a',
        fontSize: 10,
        cursor: 'pointer',
        fontFamily: 'monospace',
    });

    return (
        <div>
            <DrawerTitle>Scenario Engine</DrawerTitle>

            <div style={{ display: 'flex', gap: 6, marginBottom: 14 }}>
                <button onClick={() => setMode('manual')} style={{ ...btnStyle(mode === 'manual'), flex: 1 }}>Manual</button>
                <button onClick={() => setMode('random')} style={{ ...btnStyle(mode === 'random'), flex: 1 }}>Random</button>
            </div>

            <div style={{ fontSize: 11, color: '#a8d8f0', marginBottom: 12, fontFamily: 'monospace' }}>
                Active synthetic: <span style={{ color: '#f472b6' }}>{syntheticCount}</span> / 20
            </div>

            {mode === 'manual' && (
                <>
                    <div style={{ fontSize: 9, color: '#3d6a8a', textTransform: 'uppercase', marginBottom: 6, fontFamily: 'monospace' }}>
                        Collision Count
                    </div>
                    <div style={{ display: 'flex', gap: 6, marginBottom: 14 }}>
                        {[1, 2, 3].map((n) => (
                            <button key={n} onClick={() => setCollisionCount(n)} style={{ ...btnStyle(collisionCount === n), flex: 1 }}>{n}</button>
                        ))}
                    </div>

                    <div style={{ fontSize: 9, color: '#3d6a8a', textTransform: 'uppercase', marginBottom: 6, fontFamily: 'monospace' }}>
                        Time Before Collision
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginBottom: 14 }}>
                        {TCA_WINDOW_OPTIONS.map((opt, i) => (
                            <button key={opt.label} onClick={() => setTcaIndex(i)} style={btnStyle(tcaIndex === i)}>{opt.label}</button>
                        ))}
                    </div>

                    <div style={{ fontSize: 9, color: '#3d6a8a', textTransform: 'uppercase', marginBottom: 6, fontFamily: 'monospace' }}>
                        Miss Distance
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 14 }}>
                        {MISS_DISTANCE_OPTIONS.map((opt, i) => (
                            <button key={opt.label} onClick={() => setMissIndex(i)} style={btnStyle(missIndex === i)}>{opt.label}</button>
                        ))}
                    </div>
                </>
            )}

            {mode === 'random' && (
                <div style={{ fontSize: 10, color: '#3d6a8a', marginBottom: 14, fontFamily: 'monospace', lineHeight: 1.5 }}>
                    Count, timing, and miss distance all rolled from weighted tables (70/20/10 collision-count split, even split across time/distance bands).
                </div>
            )}

            <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
                <button onClick={handleGenerate} style={{ flex: 1, padding: '8px 10px', borderRadius: 6, border: '0.5px solid #f472b6', background: 'rgba(244, 114, 182, 0.12)', color: '#f472b6', fontSize: 11, cursor: 'pointer', fontFamily: 'monospace' }}>
                    Generate Scenario
                </button>
                {hasSynthetic && (
                    <button onClick={handleClear} style={{ padding: '8px 10px', borderRadius: 6, border: '0.5px solid #3d6a8a', background: 'rgba(61, 106, 138, 0.12)', color: '#a8d8f0', fontSize: 11, cursor: 'pointer', fontFamily: 'monospace' }}>
                        Clear
                    </button>
                )}
            </div>

            {lastResult && (
                <div style={{ fontSize: 10, color: '#3d6a8a', marginTop: 4, fontFamily: 'monospace', lineHeight: 1.5 }}>
                    {lastResult}
                </div>
            )}
        </div>
    );
}

function SettingsPanel({
                           simState,
                           onTimeScale,
                       }: {
    simState: SimulationState;
    onTimeScale: (scale: number) => void;
}) {
    return (
        <div>
            <DrawerTitle>Settings</DrawerTitle>

            <div style={{
                fontSize: 10,
                color: '#3d6a8a',
                marginBottom: 8,
                fontFamily: 'monospace',
                textTransform: 'uppercase',
                letterSpacing: '0.06em',
            }}>
                Time Scale
            </div>

            <div style={{
                display: 'flex',
                flexWrap: 'wrap',
                gap: 6,
            }}>
                {TIME_SCALES.map((scale) => (
                    <button
                        key={scale}
                        onClick={() => onTimeScale(scale)}
                        style={{
                            padding: '4px 10px',
                            borderRadius: 6,
                            border: `0.5px solid ${
                                simState.timeScale === scale ? '#378add' : '#1a3a5c'
                            }`,
                            background: simState.timeScale === scale
                                ? 'rgba(22, 61, 106, 0.9)'
                                : 'transparent',
                            color: simState.timeScale === scale ? '#7dd3fc' : '#3d6a8a',
                            fontSize: 11,
                            cursor: 'pointer',
                            fontFamily: 'monospace',
                            transition: 'all 0.15s',
                        }}
                    >
                        {scale}×
                    </button>
                ))}
            </div>
        </div>
    );
}

// ─── Shared internal component ────────────────────────────────────────────────

function DrawerTitle({ children }: { children: React.ReactNode }) {
    return (
        <div style={{
            fontSize: 10,
            color: '#4a8ab0',
            letterSpacing: '0.08em',
            textTransform: 'uppercase',
            marginBottom: 10,
            paddingBottom: 8,
            borderBottom: '0.5px solid #1a3a5c',
            fontFamily: 'monospace',
        }}>
            {children}
        </div>
    );
}