import { test as base, expect } from '@playwright/test';
import type { BrowserContext, Page, TestInfo, Response } from '@playwright/test';
import { appendFileSync, mkdirSync, readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
const { totp }: { totp: (secret: string, time?: number) => string } = require('../../support/totp.cjs');

export const origin = 'https://hr-manager.pn-it-services.eu';
const portal = origin + '/portal';
const realm = '/identity/realms/hr/';
export const roles = {
  'qa.admin': 'ADMIN',
  'qa.manager.a': 'MANAGER',
  'qa.manager.b': 'MANAGER',
  'qa.emp.1': 'EMPLOYEE',
  'qa.emp.2': 'EMPLOYEE',
  'qa.emp.3': 'EMPLOYEE',
} as const;
export type Alias = keyof typeof roles;
export const aliases = Object.keys(roles) as Alias[];

function credentials(alias: Alias) {
  let data;
  try {
    data = JSON.parse(readFileSync(process.env.QA_CREDENTIALS_FILE ?? '', 'utf8'));
  } catch {
    throw new Error('Provide a readable QA_CREDENTIALS_FILE containing the QA JSON');
  }
  const account = data?.accounts?.[alias];
  if (data?.origin !== origin || account?.username !== alias ||
      account.email !== alias + '@example.test' || account.role !== roles[alias] ||
      typeof account.password !== 'string' || !account.password.trim()) {
    throw new Error('Invalid credential configuration for ' + alias);
  }
  return account as { username: string; email: string; password: string };
}

function authenticatorSecret(alias: Alias): string {
  let secret;
  try {
    const data = JSON.parse(readFileSync(process.env.QA_TOTP_SECRETS_FILE ?? '', 'utf8'));
    if (data?.origin === origin) secret = data?.secrets?.[alias];
  } catch {
    throw new Error('Provide a readable QA_TOTP_SECRETS_FILE for the enrolled QA accounts');
  }
  if (typeof secret !== 'string' || !/^[A-Z2-7]{16,}={0,6}$/i.test(secret)) {
    throw new Error('Invalid authenticator configuration for ' + alias);
  }
  return secret;
}

export type Session = {
  alias: Alias;
  page: Page;
  me: { employee_id: number | null; role: string; email: string; id: number };
  api: (path: string, method?: string, status?: number, data?: object) => Promise<any>;
  expiry: () => number | undefined;
};
type SignIn = (alias: Alias) => Promise<Session>;

const browserOptions = {
  locale: 'pl-PL',
  timezoneId: 'Europe/Warsaw',
  viewport: { width: 1366, height: 900 },
  serviceWorkers: 'block' as const,
};

function watchToken(page: Page) {
  let token: string | undefined;
  page.on('request', request => {
    if (new URL(request.url()).origin !== origin) return;
    const authorization = request.headers().authorization;
    if (authorization?.startsWith('Bearer ')) token = authorization;
  });
  return () => token;
}

async function ready(page: Page, alias: Alias) {
  await expect(page.locator('#accountBadge')).toHaveText(alias + '@example.test (' + roles[alias] + ')');
  await expect(page.locator('#leavePagination')).toContainText('Strona');
}

async function saveEvidence(context: BrowserContext, page: Page, alias: Alias, info: TestInfo) {
  const failed = info.status !== info.expectedStatus;
  const retain = process.env.QA_VIDEO === 'all' || (process.env.QA_VIDEO !== 'off' && failed);
  const videos = context.pages().map(tab => tab.video()).filter(video => video !== null);
  const safePage = page.url() === portal && await page.locator('#appShell').isVisible().catch(() => false);
  try {
    if (safePage && (failed || process.env.QA_SCREENSHOTS === 'all')) {
      const path = info.outputPath(alias + '.png');
      await page.screenshot({ path, timeout: 5_000 });
      await info.attach(alias + ' screenshot', { path, contentType: 'image/png' });
    }
  } catch {
    info.annotations.push({ type: 'screenshot-unavailable', description: alias });
  } finally {
    await context.close();
  }
  for (const [index, video] of videos.entries()) {
    if (retain) {
      const path = info.outputPath(alias + '-' + index + '.webm');
      await video.saveAs(path);
      await info.attach(alias + ' video ' + index, { path, contentType: 'video/webm' });
      info.annotations.push({ type: 'video-retained', description: alias + ' page ' + index });
    }
    if (!retain) info.annotations.push({ type: 'video-discarded', description: alias });
    await video.delete();
  }
}

export const test = base.extend<{ signIn: SignIn; marker: string }>({
  marker: async ({}, use, info) => {
    const run = 'QA-' + (process.env.GITHUB_RUN_ID ?? 'local') + '-' + randomUUID();
    info.annotations.push({ type: 'run-marker', description: run });
    await use(run);
  },
  signIn: async ({ browser }, use, info) => {
    info.annotations.push({ type: 'browser-version', description: browser.version() });
    const evidence: { context: BrowserContext; page: Page; alias: Alias }[] = [];
    const contexts: BrowserContext[] = [];
    const sessions = new Map<Alias, Session>();
    try {
      await use(async alias => {
        const previous = sessions.get(alias);
        if (previous) return previous;
        const account = credentials(alias);
        const secret = authenticatorSecret(alias);
        info.annotations.push({ type: 'recording-excluded', description: alias + ' credential entry' });
        info.annotations.push({ type: 'role', description: alias + ' ' + roles[alias] });
        const loginContext = await browser.newContext(browserOptions);
        contexts.push(loginContext);
        let page = await loginContext.newPage();
        let token = watchToken(page);
        try {
          await page.goto(portal);
          await expect(page.locator('#appShell')).toBeHidden();
          await expect(page.locator('#loginSubmit')).toBeEnabled();
          await page.locator('#loginSubmit').click();
          await page.locator('#username').waitFor();
          const url = new URL(page.url());
          if (url.origin !== origin || url.pathname !== realm + 'protocol/openid-connect/auth') {
            throw new Error('Unexpected login location');
          }
          await page.locator('#password').evaluate((input, { username, password }) => {
            const field = input as HTMLInputElement;
            const user = field.form?.querySelector<HTMLInputElement>('#username');
            if (!user || !field.form || new URL(field.form.action).origin !== location.origin) {
              throw new Error('Unexpected credential form');
            }
            user.value = username;
            field.value = password;
          }, { username: account.username, password: account.password });
          await page.locator('#kc-login').click();
          const otp = page.locator('#otp');
          await otp.waitFor();
          const validOtpForm = await otp.evaluate((input, expected) => {
            const form = (input as HTMLInputElement).form;
            if (form?.id !== 'kc-otp-login-form') return false;
            const action = new URL(form.action);
            return action.origin === expected.origin && action.pathname.startsWith(expected.realm + 'login-actions/');
          }, { origin, realm });
          if (!validOtpForm) throw new Error('Unexpected authenticator form');
          const submittedAt = Date.now();
          await otp.fill(totp(secret, submittedAt));
          await page.locator('#kc-otp-login-form #kc-login').click();
          const otpError = page.locator('#otp[aria-invalid=true]');
          await expect(otpError.or(page.locator('#accountBadge'))).toBeVisible();
          if (await otpError.isVisible()) {
            // Separate QA tests can sign in to the same account within one TOTP period.
            const nextPeriod = (Math.floor(submittedAt / 30_000) + 1) * 30_000;
            await delay(Math.max(0, nextPeriod - Date.now()) + 500);
            await otp.fill(totp(secret));
            await page.locator('#kc-otp-login-form #kc-login').click();
          }
          await ready(page, alias);
        } catch {
          await loginContext.close();
          throw new Error('Keycloak login or portal initialization failed for ' + alias);
        }

        let context = loginContext;
        if (process.env.QA_VIDEO !== 'off') {
          const recordedContext = await browser.newContext({
            ...browserOptions,
            // Keycloak cookies are scoped to /identity, so a filter using the portal URL omits them.
            storageState: {
              cookies: await loginContext.cookies(origin + realm + 'protocol/openid-connect/auth'),
              origins: [],
            },
            recordVideo: { dir: info.outputPath('raw-' + alias), size: { width: 1366, height: 900 } },
          });
          contexts.push(recordedContext);
          try {
            const recordedPage = await recordedContext.newPage();
            const recordedToken = watchToken(recordedPage);
            await recordedPage.goto(portal);
            await ready(recordedPage, alias);
            context = recordedContext;
            page = recordedPage;
            token = recordedToken;
            info.annotations.push({ type: 'recording', description: alias + ' SSO handoff verified' });
          } catch {
            // No password is entered in this context. Its files are excluded from artifacts.
            await recordedContext.close();
            info.annotations.push({ type: 'recording-blocked', description: alias + ' SSO handoff failed' });
          }
        }
        if (context !== loginContext) await loginContext.close();
        evidence.push({ context, page, alias });
        const api: Session['api'] = async (path, method = 'GET', status = 200, data) => {
          const target = new URL(path, origin);
          if (target.origin !== origin || !token()) throw new Error('Missing valid portal session');
          let response;
          try {
            response = await context.request.fetch(target.href, {
              method, headers: { Authorization: token()! }, data, maxRedirects: 0,
            });
          } catch {
            throw new Error(method + ' ' + target.pathname + ' failed');
          }
          expect(response.status(), method + ' ' + target.pathname).toBe(status);
          return response.headers()['content-type']?.includes('json') && status < 400
            ? response.json() : undefined;
        };
        const me = await api('/auth/me');
        expect(me.email).toBe(account.email);
        expect(me.role).toBe(roles[alias]);
        if (alias !== 'qa.admin') expect(me.employee_id).toBeGreaterThan(0);
        const session: Session = {
          alias, page, me, api,
          expiry: () => {
            try {
              const value = JSON.parse(Buffer.from(token()!.split('.')[1], 'base64url').toString()).exp;
              return typeof value === 'number' ? value * 1000 : undefined;
            } catch {
              return undefined;
            }
          },
        };
        sessions.set(alias, session);
        return session;
      });
    } finally {
      try {
        for (const item of evidence) await saveEvidence(item.context, item.page, item.alias, info);
      } finally {
        await Promise.allSettled(contexts.map(context => context.close()));
      }
    }
  },
});

export { expect };

export function ledger(info: TestInfo, marker: string, event: object) {
  mkdirSync('qa-results/remote-ui', { recursive: true });
  appendFileSync('qa-results/remote-ui/created-resources.jsonl', JSON.stringify({
    scenario: info.title.split(' ')[0], project: info.project.name, marker,
    time: new Date().toISOString(), ...event,
  }) + '\n');
}

export async function actionResponse(page: Page, path: string, method: string, action: () => Promise<unknown>) {
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.origin === origin && url.pathname === path && r.request().method() === method;
    }, { timeout: 20_000 }),
    action(),
  ]);
  return response;
}

export async function navigate(page: Page, section: string) {
  await page.locator('#primarySidebar [data-section="' + section + '"]').click();
  await expect(page.locator('#' + section)).toBeVisible();
}

export async function mutation(response: Response, status: number) {
  expect(response.status(), new URL(response.url()).pathname).toBe(status);
  return status === 204 ? undefined : response.json();
}
