import { expect, test } from '@playwright/test';

test('production startup uses the offline catalog and supports simulation controls', async ({ page }) => {
    const errors: string[] = [];
    const liveRequests: string[] = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.route('**/celestrak/**', async (route) => {
        liveRequests.push(route.request().url());
        await route.abort();
    });

    const workerReady = page.waitForEvent('worker', {
        predicate: (worker) => worker.url().includes('conjunctionForecast.worker'),
    });
    await page.goto('/');
    await workerReady;
    await expect(page.locator('canvas')).toBeVisible();
    await page.getByTitle('Satellites', { exact: true }).click();
    await expect(page.getByText('Tracked Objects', { exact: true })).toBeVisible();
    for (const name of ['Fixture LEO', 'Fixture MEO', 'Fixture GEO']) {
        await expect(page.getByText(name, { exact: true })).toBeVisible();
    }
    await page.getByText('Fixture LEO', { exact: true }).click();
    await expect(page.getByText('SELECTED', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Clear satellite selection' }).click();
    await expect(page.getByText('SELECTED', { exact: true })).toHaveCount(0);

    await page.getByTitle('Pause', { exact: true }).click();
    await expect(page.getByTitle('Play', { exact: true })).toBeVisible();
    await page.getByTitle('300× speed', { exact: true }).click();
    await expect(page.getByText('300×', { exact: true }).first()).toBeVisible();

    await page.getByRole('button', { name: 'View conjunctions' }).click();
    await expect(page.getByRole('heading', { name: 'CONJUNCTION CENTER' })).toBeVisible();
    await page.getByRole('button', { name: 'Close conjunctions' }).click();

    await page.getByTitle('Force Models', { exact: true }).click();
    await expect(page.getByText('Central Gravity', { exact: true })).toBeVisible();
    const toggle = page.getByTitle('Disable', { exact: true }).first();
    await toggle.click();
    await expect(page.getByTitle('Enable', { exact: true })).toHaveCount(1);

    await page.getByTitle('Scenario Engine', { exact: true }).click();
    await page.getByRole('button', { name: 'Random', exact: true }).click();
    await page.getByRole('button', { name: 'Manual', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Generate Scenario' })).toBeVisible();

    await page.getByTitle('Reset simulation', { exact: true }).click();
    await expect(page.getByTitle('Pause', { exact: true })).toBeVisible();
    await expect(page.getByText('60×', { exact: true }).first()).toBeVisible();
    expect(liveRequests).toEqual([]);
    expect(errors).toEqual([]);
});

test('an unavailable live feed falls back to the offline catalog', async ({ page }) => {
    const requests: string[] = [];
    await page.route('**/celestrak/**', async (route) => {
        requests.push(route.request().url());
        await route.fulfill({ status: 503, body: 'Feed unavailable' });
    });

    await page.goto('/?catalog=live');
    await page.getByTitle('Satellites', { exact: true }).click();
    await expect(page.getByText('Fixture LEO', { exact: true })).toBeVisible();
    expect(requests.length).toBeGreaterThan(0);
});

test('a pinned TLE response loads through the live catalog path', async ({ page }) => {
    // Keep this sample close to its TLE epoch.
    await page.clock.setFixedTime(new Date('2000-06-27T19:00:00Z'));
    const tle = [
        'TLE test object',
        '1 00005U 58002B   00179.78495062  .00000023  00000-0  28098-4 0  4753',
        '2 00005  34.2682 348.7242 1859667 331.7664  19.3264 10.82419157413667',
    ].join('\n');
    await page.route('**/celestrak/**', (route) =>
        route.fulfill({ status: 200, contentType: 'text/plain', body: tle })
    );

    await page.goto('/?catalog=live');
    await page.getByTitle('Satellites', { exact: true }).click();
    await expect(page.getByText('TLE test object', { exact: true })).toHaveCount(1);
    await expect(page.getByText('Fixture LEO', { exact: true })).toHaveCount(0);
});

test('manual scenario generation injects and clears synthetic catalog objects', async ({ page }) => {
    // The existing generator seeds from Date.now(). Fix it on a LEO crossing case.
    await page.clock.setFixedTime(new Date('2025-01-01T00:00:00.004Z'));
    await page.goto('/');
    await page.getByTitle('Pause', { exact: true }).click();
    await page.getByTitle('Scenario Engine', { exact: true }).click();
    await page.getByRole('button', { name: 'Generate Scenario' }).click();
    await expect(page.getByText(/1 collision\(s\): Fixture LEO/)).toBeVisible();
    await page.getByTitle('Satellites', { exact: true }).click();
    await expect(page.getByText('SYNTH-COLLIDER-1SYN', { exact: true })).toBeVisible();
    await expect(page.getByText('tracked 8', { exact: true })).toBeVisible();
    await page.getByTitle('Scenario Engine', { exact: true }).click();
    await page.getByRole('button', { name: 'Clear', exact: true }).click();
    await page.getByTitle('Satellites', { exact: true }).click();
    await expect(page.getByText('SYNTH-COLLIDER-1SYN', { exact: true })).toHaveCount(0);
    await expect(page.getByText('tracked 3', { exact: true })).toBeVisible();
});

test('forecast revisions reject late replies after cancel, force toggle and reset', async ({ page }) => {
    interface RecordedWorker {
        revision: number;
        snapshotId: number;
        start: number;
        enabledForces: string[];
        satellites: unknown[];
        terminated: boolean;
        reply: (kind: 'complete' | 'failed') => void;
    }
    type TestWindow = Window & { forecastWorkers: RecordedWorker[] };
    await page.addInitScript(() => {
        const workers: RecordedWorker[] = [];
        (window as unknown as TestWindow).forecastWorkers = workers;
        window.Worker = class {
            private record?: RecordedWorker;
            onmessage?: (event: MessageEvent) => void;
            postMessage(request: Omit<RecordedWorker, 'terminated' | 'reply'>) {
                this.record = { ...request, terminated: false, reply: (kind) => {
                    const encounter = {
                        id: 'first-' + request.snapshotId, satelliteAId: 'iss-leo', satelliteBId: 'gps-meo',
                        tcaTimestamp: request.start + 90, missDistanceMeters: 120, relativeVelocityMps: 9000,
                        riskScore: 50, boundary: false, pcProvenance: 'Covariance unavailable',
                    };
                    this.onmessage?.(new MessageEvent('message', { data: { ...request, kind,
                        result: { events: [encounter, { ...encounter, id: 'second-' + request.snapshotId,
                            tcaTimestamp: request.start + 3600 }], rejected: [], candidateChecks: 2, segments: 50 },
                        message: 'Controlled worker failure',
                    } }));
                } };
                workers.push(this.record);
            }
            terminate() {
                if (this.record) this.record.terminated = true;
            }
        } as unknown as typeof Worker;
    });
    await page.goto('/');
    const openForecast = () => page.getByRole('button', { name: 'View conjunctions' }).click();
    const reply = (index: number, kind: 'complete' | 'failed' = 'complete') =>
        page.evaluate(({ index, kind }) => (window as unknown as TestWindow).forecastWorkers[index].reply(kind), { index, kind });

    await openForecast();
    await expect(page.getByRole('status')).toHaveText(/Forecast running/);
    await page.getByRole('button', { name: 'Cancel forecast' }).click();
    await reply(0);
    await expect(page.getByRole('status')).toHaveText(/Forecast cancelled/);
    await expect(page.getByText('Total Events: 0')).toBeVisible();

    await page.getByLabel('Hours').fill('2');
    await page.getByRole('button', { name: 'Run forecast' }).click();
    await expect(page.getByText(/Horizon: 2 h/)).toBeVisible();
    await page.getByRole('button', { name: 'Close conjunctions' }).click();
    await page.getByTitle('Force Models', { exact: true }).click();
    await page.getByTitle('Disable', { exact: true }).first().click();
    expect(await page.evaluate(() => (window as unknown as TestWindow).forecastWorkers[2].enabledForces))
        .not.toContain('Central Gravity');

    await openForecast();
    await reply(1);
    await expect(page.getByText('Total Events: 0')).toBeVisible();
    await reply(2);
    await expect(page.getByRole('status')).toHaveText(/Forecast complete/);
    await expect(page.getByText('Total Events: 2')).toBeVisible();
    await page.getByRole('button', { name: 'Highlight pair' }).first().click();
    await expect(page.getByRole('button', { name: 'Highlight pair' }).first()).toHaveAttribute('aria-pressed', 'true');
    await page.getByRole('button', { name: 'Run forecast' }).click();
    await page.getByTitle('Reset simulation', { exact: true }).click();
    expect(await page.evaluate(() => (window as unknown as TestWindow).forecastWorkers[3].terminated)).toBe(true);
    await reply(3);
    await expect(page.getByText('Total Events: 0')).toBeVisible();
    await reply(4, 'failed');
    await expect(page.getByRole('status')).toHaveText(/Forecast failed/);
    await expect(page.getByText('Controlled worker failure')).toBeVisible();

    await page.getByRole('button', { name: 'Run forecast' }).click();
    await page.getByRole('button', { name: 'Close conjunctions' }).click();
    await page.getByTitle('Pause', { exact: true }).click();
    await page.clock.setFixedTime(new Date('2025-01-01T00:00:00.004Z'));
    await page.getByTitle('Scenario Engine', { exact: true }).click();
    await page.getByRole('button', { name: 'Generate Scenario' }).click();
    await expect(page.getByText('tracked 8', { exact: true })).toBeVisible();
    const snapshots = await page.evaluate(() => (window as unknown as TestWindow).forecastWorkers.map(
        ({ terminated, satellites }) => ({ terminated, count: satellites.length })
    ));
    expect(snapshots.slice(-2)).toEqual([{ terminated: true, count: 3 }, { terminated: false, count: 8 }]);
    await reply(snapshots.length - 2);
    await openForecast();
    await expect(page.getByText('Total Events: 0')).toBeVisible();
});
