// src/features/visualization/scene/OrbitalCanvas.tsx

import { useEffect, useState } from 'react';
import { Canvas } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import { SpaceBackground } from '../components/SpaceBackground';
import { SimulationEngine } from '../../../simulation/SimulationEngine';
import { Earth } from '../components/Earth';
import { Satellites } from '../components/Satellites';
import { OrbitPaths } from '../components/OrbitPaths';
import { PlatformUI } from '../overlays/PlatformUI';
import { LoadingScreen } from '../overlays/LoadingScreen';

export function OrbitalCanvas() {
    const engine = SimulationEngine.getInstance();

    const liveCatalog = new URLSearchParams(window.location.search).get('catalog') === 'live';
    const [isLoading, setIsLoading] = useState(liveCatalog);
    const [progress, setProgress] = useState(0);

    useEffect(() => {
        if (engine.getState().isPaused) {
            engine.togglePause();
        }

        const controller = new AbortController();
        if (liveCatalog) {
            import('../../../data/tle/tleLoader').then(({ loadTLESatellites }) =>
                loadTLESatellites((loaded, total) => {
                    setProgress(loaded / total * 100);
                }, controller.signal)
            ).then((catalog) => {
                if (controller.signal.aborted) return;
                if (catalog.length > 0) engine.loadSatellites(catalog);
                setIsLoading(false);
            }).catch((error: unknown) => {
                if (controller.signal.aborted) return;
                console.error('Could not load live catalog; retaining the offline catalog.', error);
                setIsLoading(false);
            });
        }

        return () => {
            controller.abort();
            if (!engine.getState().isPaused) engine.togglePause();
        };
    }, [engine, liveCatalog]);

    return (
        <div style={{ width: '100%', height: '100%', background: '#060d1a', position: 'relative' }}>
            <Canvas
                camera={{
                    position: [0, 20, 80],
                    fov: 50,
                    near: 0.1,
                    far: 5000,
                }}
                gl={{
                    antialias: true,
                    alpha: false,
                }}
                dpr={Math.min(window.devicePixelRatio, 2)}
            >
                {/* Deep space background */}
                <SpaceBackground />

                {/* Lighting rig — sun from upper right, dim fill opposite */}
                <ambientLight intensity={0.25} color="#334455" />
                <directionalLight
                    position={[5, 3, 5]}
                    intensity={2.8}
                    color="#ffeedd"
                />
                <directionalLight
                    position={[-4, -2, -3]}
                    intensity={0.3}
                    color="#1a4a8a"
                />

                {/* Scene */}
                <Earth />
                <Satellites />
                <OrbitPaths />

                {/* Mouse controls */}
                <OrbitControls
                    enablePan={true}
                    panSpeed={0.5}
                    screenSpacePanning={true}
                    minDistance={10}
                    maxDistance={500}
                    zoomSpeed={0.6}
                    rotateSpeed={0.4}
                    dampingFactor={0.08}
                    enableDamping
                />
            </Canvas>

            {isLoading && (
                <LoadingScreen
                    progress={progress}
                    message="Loading orbital catalogs..."
                />
            )}

            {/* HTML overlay — outside Canvas so pointer events work cleanly */}
            <PlatformUI />
        </div>
    );
}