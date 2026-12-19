import { defineConfig } from '@playwright/test';

const suite = process.env.QA_SUITE ?? 'smoke';
const browser = process.env.QA_BROWSER ?? 'chromium';
const video = process.env.QA_VIDEO ?? 'failures';
const screenshots = process.env.QA_SCREENSHOTS ?? 'failures';
if (!['smoke', 'functional', 'full'].includes(suite) ||
    !['chromium', 'firefox', 'both'].includes(browser) ||
    !['failures', 'all', 'off'].includes(video) ||
    !['failures', 'all'].includes(screenshots)) {
  throw new Error('Invalid remote UI suite, browser or evidence mode');
}
if (suite !== 'smoke' && process.env.QA_CONFIRM_WRITES !== 'REMOTE_DEMO_ONLY') {
  throw new Error('Functional and full runs require QA_CONFIRM_WRITES=REMOTE_DEMO_ONLY');
}

const browsers = browser === 'both' ? ['chromium', 'firefox'] as const
  : [browser as 'chromium' | 'firefox'];
const smokeProjects = browsers.map(browserName => ({
  name: browserName + '-smoke',
  grep: /@smoke/,
  timeout: 120_000,
  use: { browserName, ...(browserName === 'chromium' ? { channel: 'chromium' } : {}) },
}));
const writeProjects = browsers.map(browserName => ({
  name: browserName + '-functional',
  dependencies: smokeProjects.map(project => project.name),
  grep: /@functional/,
  timeout: 120_000,
  use: { browserName, ...(browserName === 'chromium' ? { channel: 'chromium' } : {}) },
}));

export default defineConfig({
  testDir: './tests/e2e/remote-ui',
  workers: 1,
  use: { trace: 'off', screenshot: 'off', video: 'off' },
  retries: 0,
  forbidOnly: true,
  timeout: 120_000,
  globalTimeout: (suite === 'smoke' ? 10 : suite === 'functional' ? 30 : 45) * browsers.length * 60_000,
  expect: { timeout: 15_000 },
  outputDir: 'test-results/remote-ui',
  reporter: [
    ['line'],
    ['html', { outputFolder: 'playwright-report/remote-ui', open: 'never' }],
    ['junit', { outputFile: 'qa-results/remote-ui/junit.xml' }],
    ['json', { outputFile: 'qa-results/remote-ui/execution-summary.json' }],
  ],
  projects: [
    ...smokeProjects,
    ...(suite === 'smoke' ? [] : writeProjects),
    ...(suite === 'full' ? browsers.map(browserName => ({
      name: browserName + '-extended',
      dependencies: smokeProjects.map(project => project.name),
      grep: /@extended/,
      use: { browserName, ...(browserName === 'chromium' ? { channel: 'chromium' } : {}) },
    })) : []),
  ],
});
