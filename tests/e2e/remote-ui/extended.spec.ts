import { setTimeout as wait } from 'node:timers/promises';
import { actionResponse, expect, ledger, navigate, test } from './fixtures';
import { balance, blocked, create, decide, holidays, iso, leaves, prepare, showRequest, today, verifyBalance, workday, year } from './portal';

test('FE19 vacation counts working days across a year boundary and rejects insufficient balance', { tag: '@extended' }, async ({ signIn, marker }, info) => {
  const firefox = info.project.name.startsWith('firefox');
  const s = await signIn(firefox ? 'qa.emp.2' : 'qa.emp.3');
  const m = await signIn(firefox ? 'qa.manager.a' : 'qa.manager.b');
  const firstYear = year(today()) + (today().slice(5) >= '12-20' ? 1 : 0);
  const existing = await leaves(s);
  const active = (status: string) => ['PENDING', 'APPROVED', 'CANCEL_REQUESTED'].includes(status);
  // Prior completed QA runs may already occupy the first year boundary.
  // Search a bounded set of future boundaries while keeping the same assertions.
  async function candidate(fromYear: number) {
    const toYear = fromYear + 1;
    const from = fromYear + '-12-22';
    const to = toYear + '-01-08';
    if (existing.some(l => active(l.status) && l.start_date <= to && l.end_date >= from)) return;
    const [beforeFrom, beforeTo, offFrom, offTo] = await Promise.all([
      balance(s, fromYear), balance(s, toYear), holidays(s, fromYear), holidays(s, toYear),
    ]);
    const closed = new Set([...offFrom, ...offTo].map(day => day.date));
    const counts = { [fromYear]: 0, [toYear]: 0 };
    for (const date = new Date(from); iso(date) <= to; date.setUTCDate(date.getUTCDate() + 1)) {
      const day = iso(date);
      if (workday(day) && !closed.has(day)) counts[year(day)]++;
    }
    if ([beforeFrom, beforeTo].some(b => counts[b.year] < 1 || b.available_days < counts[b.year])) return;
    return { toYear, from, to, beforeFrom, beforeTo, closed, counts };
  }
  let fixture: Awaited<ReturnType<typeof candidate>> = undefined;
  for (let offset = 0; offset < 2 && !fixture; offset++) fixture = await candidate(firstYear + offset);
  if (!fixture) blocked('No conflict-free cross-year fixture with sufficient QA capacity in either candidate year');
  const { toYear, from, to, beforeFrom, beforeTo, closed, counts } = fixture;
  const leave = await create(s, 'VACATION', from, marker, info, to);
  await showRequest(s, leave, 'PENDING');
  for (const [day, before] of [[from, beforeFrom], [to, beforeTo]] as const) {
    await verifyBalance(s, day, { ...before, pending_days: before.pending_days + counts[before.year],
      available_days: before.available_days - counts[before.year] });
  }
  await decide(m, leave, 'APPROVED', info);
  await showRequest(s, leave, 'APPROVED');
  for (const [day, before] of [[from, beforeFrom], [to, beforeTo]] as const) {
    await verifyBalance(s, day, { ...before, approved_days: before.approved_days + counts[before.year],
      available_days: before.available_days - counts[before.year] });
  }

  const remaining = beforeTo.available_days - counts[toYear];
  const occupied = await leaves(s);
  let start = '';
  let working = 0;
  let end = '';
  for (const date = new Date(toYear + '-01-09'); year(iso(date)) === toYear; date.setUTCDate(date.getUTCDate() + 1)) {
    const day = iso(date);
    if (occupied.some(l => active(l.status) && l.start_date <= day && l.end_date >= day)) {
      start = '';
      working = 0;
      continue;
    }
    start ||= day;
    if (workday(day) && !closed.has(day)) working++;
    if (working > remaining) {
      end = day;
      break;
    }
  }
  if (!end) blocked('No conflict-free range exceeds the remaining annual entitlement');
  const submit = await prepare(s, 'VACATION', start, end, marker + '-over-limit');
  ledger(info, marker, { action: 'over-limit-attempt', owner: s.alias, start, end });
  const result = await actionResponse(s.page, '/leaves', 'POST', () => submit.click());
  if (result.status() === 201) ledger(info, marker, { action: 'unexpected-create', id: (await result.json()).id });
  expect(result.status()).toBe(409);
  const detail = 'Za mało dostępnego urlopu w roku ' + toYear + ': pozostało ' + remaining + ' dni, wymagane ' + working + '.';
  expect(await result.json()).toMatchObject({ detail });
  await expect(s.page.locator('#feedback')).toContainText(detail);
  expect((await leaves(s)).some(l => l.reason === marker + '-over-limit')).toBe(false);
});

test('FE21 real token lifetime ends with refresh or safe reauthentication', { tag: '@extended' }, async ({ signIn }, info) => {
  const s = await signIn('qa.emp.2');
  const expires = s.expiry();
  if (!expires) blocked('An authenticated access token expiry was not observable');
  const remaining = expires - Date.now();
  if (remaining > 10 * 60_000) blocked('Token requires ' + Math.ceil(remaining / 60_000) + ' minutes of observation');
  test.setTimeout(info.timeout + Math.max(0, remaining) + 10_000);
  await navigate(s.page, 'requests');
  await wait(Math.max(0, expires + 2_000 - Date.now()));
  await s.page.locator('#leaveSearchForm [type=submit]').click();
  await expect.poll(async () => {
    if (await s.page.locator('#loginScreen').isVisible()) return 'reauthentication';
    return (s.expiry() ?? 0) > expires ? 'refreshed' : 'waiting';
  }).toMatch(/^(refreshed|reauthentication)$/);
  if (await s.page.locator('#loginScreen').isVisible()) {
    await expect(s.page.locator('#appShell')).toBeHidden();
    await expect(s.page.locator('#allRequests tbody tr')).toHaveCount(0);
    info.annotations.push({ type: 'session-outcome', description: 'Safe return to login' });
  } else {
    await expect(s.page.locator('#accountBadge')).toHaveText('qa.emp.2@example.test (EMPLOYEE)');
    expect((await s.api('/auth/me')).email).toBe(s.me.email);
    info.annotations.push({ type: 'session-outcome', description: 'Access token renewed' });
  }
});
