import { actionResponse, aliases, expect, navigate, origin, roles, test } from './fixtures';
import { blocked, calendar, dateText, employeeName, holidays, statusLabel, today, workday, year } from './portal';
import type { Employee, Leave } from './portal';

test('FE01 HTTPS login, role navigation and QA team assignments', { tag: '@smoke' }, async ({ signIn }) => {
  const identities = new Map();
  for (const alias of aliases) {
    const s = await signIn(alias);
    identities.set(alias, s);
    for (const [selector, visible] of [
      ['#adminNav', roles[alias] === 'ADMIN'],
      ['#approvalNav', roles[alias] === 'MANAGER'],
      ['#teamNav', roles[alias] !== 'EMPLOYEE'],
    ] as const) {
      await expect(s.page.locator(selector)).toBeVisible({ visible });
    }
  }
  for (const [manager, expected] of [['qa.manager.a', ['qa.emp.1', 'qa.emp.2']], ['qa.manager.b', ['qa.emp.3']]] as const) {
    const s = identities.get(manager);
    const members = await s.api('/employees') as Employee[];
    const assigned = members.filter(e => e.id !== s.me.employee_id);
    expect(assigned.map(e => e.id).sort()).toEqual(expected.map(alias => identities.get(alias).me.employee_id).sort());
    expect(assigned.every(e => e.manager_account_id === s.me.id)).toBe(true);
  }
});

test('FE02 reload, logout, Back and anonymous enforcement', { tag: '@smoke' }, async ({ signIn, request }) => {
  const employee = await signIn('qa.emp.1');
  const { page } = employee;
  await page.reload();
  await expect(page.locator('#accountBadge')).toHaveText('qa.emp.1@example.test (EMPLOYEE)');
  await employee.api('/management/accounts', 'GET', 403);
  const logout = await actionResponse(page, '/identity/realms/hr/protocol/openid-connect/logout', 'POST',
    async () => { await page.locator('.account-menu summary').click(); await page.locator('#logoutButton').click(); });
  expect(logout.status()).toBeLessThan(400);
  await page.waitForURL(origin + '/portal');
  await expect(page.locator('#loginSubmit')).toBeEnabled();
  await expect(page.locator('#loginScreen')).toBeVisible();
  await page.reload();
  await expect(page.locator('#loginScreen')).toBeVisible();
  await page.goBack();
  await expect(page.locator('#appShell')).toBeHidden();
  await page.goto(origin + '/portal');
  await expect(page.locator('#loginScreen')).toBeVisible();
  expect((await request.get(origin + '/auth/me', { maxRedirects: 0 })).status()).toBe(401);
});

test('FE03 dashboard counts for each role', { tag: '@smoke' }, async ({ signIn }) => {
  for (const alias of ['qa.emp.1', 'qa.manager.a', 'qa.admin'] as const) {
    const s = await signIn(alias);
    const preview = s.page.locator('#employeeSelect');
    if (s.me.role === 'ADMIN') await expect(preview).toBeVisible();
    else await expect(preview).toBeHidden();
    const selected = s.me.role === 'ADMIN' ? await preview.inputValue() : s.me.employee_id;
    const records = await s.api('/leaves' + (selected ? '?employee_id=' + selected : '')) as Leave[];
    for (const [selector, count] of [
      ['#countTotal', records.length],
      ['#countPending', records.filter(l => l.status === 'PENDING').length],
      ['#countApproved', records.filter(l => l.status === 'APPROVED').length],
    ] as const) await expect(s.page.locator(selector)).toHaveText(String(count));
    await navigate(s.page, 'requests');
    const all = await s.api('/leaves') as Leave[];
    await expect(s.page.locator('#leavePagination')).toContainText(all.length + ' wyników');
  }
});

test('FE12 filtering, sorting, page sizes, pagination and reset', { tag: '@smoke' }, async ({ signIn, marker }) => {
  const s = await signIn('qa.admin');
  const records = await s.api('/leaves') as Leave[];
  const people = await s.api('/employees') as Employee[];
  await navigate(s.page, 'requests');
  const form = s.page.locator('#leaveSearchForm');
  await form.locator('.filter-disclosure summary').click();
  const ids = s.page.locator('#allRequests tbody tr td:first-child');
  const caption = s.page.locator('#leavePagination span');
  const checkPage = async (rows: Leave[], page: number, size: number) => {
    await expect(caption).toHaveText('Strona ' + page + ' z ' + Math.max(1, Math.ceil(rows.length / size)) + ' · ' + rows.length + ' wyników');
    const expected = rows.slice((page - 1) * size, page * size).map(leave =>
      '#' + leave.id + ' · ' + employeeName(people.find(p => p.id === leave.employee_id)!));
    if (expected.length) await expect(ids).toHaveText(expected);
    else await expect(ids).toHaveCount(0);
  };
  if (!records.length) blocked('An existing request is required for filter coverage');
  const sample = records[0];
  const person = people.find(p => p.id === sample.employee_id)!;
  await form.locator('[name=sort_by]').selectOption('id');
  await form.locator('[name=direction]').selectOption('asc');
  await form.locator('[name=status]').selectOption(sample.status);
  await form.locator('[name=leave_type]').selectOption(sample.leave_type);
  await form.locator('[name=name]').fill(person.email ?? person.last_name);
  const name = await form.locator('[name=name]').inputValue();
  await form.locator('[name=date_from]').fill(sample.start_date);
  await form.locator('[name=date_to]').fill(sample.end_date);
  await form.locator('[type=submit]').click();
  const subset = records.filter(l => l.status === sample.status && l.leave_type === sample.leave_type &&
    l.start_date <= sample.end_date && l.end_date >= sample.start_date &&
    [people.find(p => p.id === l.employee_id)!.last_name, people.find(p => p.id === l.employee_id)!.first_name,
      people.find(p => p.id === l.employee_id)!.email].some(value => value.toLowerCase().includes(name.toLowerCase())))
    .sort((a, b) => a.id - b.id);
  await checkPage(subset, 1, 20);
  await expect(s.page.locator('#allRequests')).toContainText(statusLabel[sample.status]);
  await form.locator('[name=name]').fill(marker);
  await form.locator('[type=submit]').click();
  await checkPage([], 1, 20);
  await expect(s.page.locator('#allRequests')).toContainText('Brak wniosków.');
  await form.locator('[type=reset]').click();
  await expect(form.locator('[name=status]')).toHaveValue('');
  await expect(caption).toContainText(records.length + ' wyników');
  await form.locator('[name=sort_by]').selectOption('id');
  const ordered = [...records].sort((a, b) => b.id - a.id);
  await form.locator('[type=submit]').click();
  await checkPage(ordered, 1, 20);
  const next = s.page.locator('#leavePagination').getByRole('button', { name: /Następna/ });
  if (ordered.length > 20) {
    await next.click();
    await checkPage(ordered, 2, 20);
    await s.page.locator('#leavePagination').getByRole('button', { name: /Poprzednia/ }).click();
    await checkPage(ordered, 1, 20);
  } else {
    await expect(next).toBeDisabled();
  }
  await form.locator('[name=direction]').selectOption('asc');
  await form.locator('[name=page_size]').selectOption('50');
  await form.locator('[type=submit]').click();
  await checkPage(ordered.reverse(), 1, 50);
  if (records.length <= 20) blocked('Pagination requires more than 20 existing scoped requests');
});

test('FE13 calendar navigation, dates and holidays', { tag: '@smoke' }, async ({ signIn }) => {
  const s = await signIn('qa.emp.1');
  const currentYear = year(today());
  const weekend = Array.from({ length: 7 }, (_, index) => currentYear + '-01-0' + (index + 1)).find(d => !workday(d))!;
  await expect(await calendar(s, weekend)).toHaveClass(/is-weekend/);
  const nextYear = currentYear + 1;
  const days = await holidays(s, nextYear);
  const holiday = days.find(h => h.type === 'STATUTORY')!;
  const tile = await calendar(s, holiday.date);
  await expect(tile).toHaveClass(/is-dayoff/);
  await tile.click();
  await expect(tile).toHaveAttribute('aria-pressed', 'true');
  await expect(s.page.locator('#calendarDayDetails h3')).toHaveText(dateText(holiday.date));
  await expect(s.page.locator('#calendarDayDetails')).toContainText(holiday.name);
  const extra = days.find(h => h.type === 'ORGANIZATION') ?? (await holidays(s, currentYear)).find(h => h.type === 'ORGANIZATION');
  if (extra) {
    const extraTile = await calendar(s, extra.date);
    await expect(extraTile).toHaveClass(/is-dayoff/);
    await extraTile.click();
    await expect(extraTile).toHaveAttribute('aria-pressed', 'true');
    await expect(s.page.locator('#calendarDayDetails h3')).toHaveText(dateText(extra.date));
    await expect(s.page.locator('#calendarDayDetails')).toContainText(extra.name);
  } else {
    test.info().annotations.push({ type: 'BLOCKED', description: 'No existing extra day off in either coverage year' });
  }
});
