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
    await page.clock.setFixedTime(new Date('2025-01-01T00:00:00.085Z'));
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
