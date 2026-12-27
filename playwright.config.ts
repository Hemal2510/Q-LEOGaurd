import { defineConfig } from '@playwright/test';

const baseURL = 'http://127.0.0.1:4173';

export default defineConfig({
    testDir: './tests',
    fullyParallel: true,
    forbidOnly: Boolean(process.env.CI),
    workers: 2,
    use: {
        baseURL,
        trace: 'retain-on-failure',
    },
    projects: [
        { name: 'unit', testMatch: '**/*.unit.spec.ts' },
        {
            name: 'chromium',
            workers: 1,
            testMatch: '**/*.browser.spec.ts',
            use: {
                browserName: 'chromium',
                launchOptions: { args: ['--enable-unsafe-swiftshader'] },
            },
        },
    ],
    webServer: {
        command: 'npm run build && npm run preview -- --host 127.0.0.1 --port 4173 --strictPort',
        url: baseURL,
        timeout: 120_000,
    },
});
