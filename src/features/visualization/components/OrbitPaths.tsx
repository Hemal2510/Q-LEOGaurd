import { useMemo, useState, useEffect } from 'react';
import { BufferGeometry, Float32BufferAttribute, Line, LineBasicMaterial } from 'three';
import { SimulationEngine } from '../../../simulation/SimulationEngine';
import { propagateOrbit } from '../../../core/physics/propagator';
import { SIM_DEFAULT_CONFIG } from '../../../config/simConfig';
import { EARTH_MU, EARTH_RADIUS } from '../../../config/constants';
import { magnitude, magnitudeSq } from '../../../core/math/vector';

const ORBIT_POINTS = 256;
const FRAME_BUDGET_MS = 4;

export function OrbitPaths() {
    const engine = SimulationEngine.getInstance();
    const [snapshot, setSnapshot] = useState(() => engine.getState());
    useEffect(() => engine.subscribe(setSnapshot), [engine]);

    const revision = engine.getCatalogVersion();
    const refreshBucket = Math.floor(snapshot.epoch / 3600);
    const paths = useMemo(() => engine.getSatellites().map((satellite) => ({
        satellite,
        line: new Line(new BufferGeometry(), new LineBasicMaterial({ transparent: true, depthWrite: false })),
    // Geometry is tied to the external catalog/config revision and simulation-hour refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    })), [engine, revision, refreshBucket]);

    useEffect(() => {
        const forces = engine.getForceModels();
        function* points() {
            for (const { satellite, line } of paths) {
                let state = satellite.state;
                const inverseA = 2 / magnitude(state.position) - magnitudeSq(state.velocity) / EARTH_MU;
                const period = inverseA > 0 ? 2 * Math.PI / Math.sqrt(EARTH_MU * inverseA ** 3) : 5400;
                const duration = Math.min(period, 86400);
                const dt = duration / (ORBIT_POINTS - 1);
                const vertices: number[] = [];
                for (let i = 0; i < ORBIT_POINTS; i++) {
                    if (magnitude(state.position) < EARTH_RADIUS || !state.position.every(Number.isFinite)) break;
                    vertices.push(...state.position.map((coordinate) => coordinate * SIM_DEFAULT_CONFIG.distanceScale));
                    if (i < ORBIT_POINTS - 1) {
                        state = propagateOrbit(state, satellite.properties ?? SIM_DEFAULT_CONFIG.defaultProperties, dt, forces);
                    }
                    yield;
                }
                line.geometry.setAttribute('position', new Float32BufferAttribute(vertices, 3));
                line.geometry.computeBoundingSphere();
            }
        }
        const iterator = points();
        let frame: number;
        const next = () => {
            const deadline = performance.now() + FRAME_BUDGET_MS;
            do {
                if (iterator.next().done) return;
            } while (performance.now() < deadline);
            frame = requestAnimationFrame(next);
        };
        frame = requestAnimationFrame(next);
        return () => {
            cancelAnimationFrame(frame);
            for (const { line } of paths) {
                line.geometry.dispose();
                line.material.dispose();
            }
        };
    }, [engine, paths]);

    const marked = new Set(snapshot.activeConjunctions.flatMap((event) => [event.satelliteAId, event.satelliteBId]));
    return (
        <group>
            {paths.map(({ satellite, line }) => {
                const selected = satellite.id === snapshot.selectedSatelliteId;
                const conjunction = marked.has(satellite.id);
                return <primitive key={satellite.id} object={line}
                    material-color={selected ? '#fbbf24' : conjunction ? '#ff3333' : '#378add'}
                    material-opacity={selected || conjunction ? 1 : 0.15} />;
            })}
        </group>
    );
}
