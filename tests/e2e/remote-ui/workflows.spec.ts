import { spawnSync } from 'node:child_process';
import { actionResponse, expect, ledger, mutation, navigate, origin, test } from './fixtures';
import type { Session } from './fixtures';
import {
  attachments, balance, calendar, create, dateText, decide, freeDay, labels, leaves, openPdf, pdfAction,
  prepare, samplePdf, showRequest, statusLabel, verifyBalance, year,
} from './portal';
import type { Employee, Kind, Leave } from './portal';

const tag = { tag: '@functional' };
const employee = 'qa.emp.1';
const manager = 'qa.manager.a';

async function dayState(s: Session, leave: Leave, state: keyof typeof statusLabel, css?: string) {
  const tile = await calendar(s, leave.start_date);
  if (css) await expect(tile).toHaveClass(new RegExp(css));
  else await expect(tile).not.toHaveClass(/has-(pending|approved)/);
  await tile.click();
  await expect(s.page.locator('#calendarDayDetails')).toContainText(labels[leave.leave_type] + ' · ' + statusLabel[state]);
}

async function teamStatus(manager: Session, leave: Leave, status: string) {
  const person = (await manager.api('/employees') as Employee[]).find(e => e.id === leave.employee_id)!;
  const { page } = manager;
  await navigate(page, 'teamView');
  const day = page.locator('#teamDay');
  const alreadySelected = await day.inputValue() === leave.start_date;
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.origin === origin && url.pathname === '/team/availability' &&
        r.request().method() === 'GET' && url.searchParams.get('day') === leave.start_date;
    }, { timeout: 20_000 }),
    alreadySelected ? page.locator('#teamRefresh').click() : day.fill(leave.start_date),
  ]);
  expect(response.status()).toBe(200);
  expect(new URL(response.url()).searchParams.get('day')).toBe(leave.start_date);
  await expect(page.locator('#teamAvailability tbody tr')
    .filter({ has: page.getByRole('cell', { name: person.first_name + ' ' + person.last_name, exact: true }) })
    .locator('.' + status)).toBeVisible();
}

test('FE04 vacation submission persists and reserves a working day', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const m = await signIn(manager);
  const day = await freeDay(s, 'VACATION');
  const before = await balance(s, year(day));
  const leave = await create(s, 'VACATION', day, marker, info);
  try {
    const row = await showRequest(s, leave, 'PENDING');
    await expect(row).toContainText(labels.VACATION);
    await expect(row).toContainText(dateText(day));
    await row.getByRole('button', { name: 'Szczegóły', exact: true }).click();
    await expect(s.page.locator('#detailContent')).toContainText(marker);
    await s.page.locator('#closeDetails').click();
    await verifyBalance(s, day, { ...before, pending_days: before.pending_days + 1, available_days: before.available_days - 1 });
  } finally {
    await decide(m, leave, 'REJECTED', info);
  }
});

for (const [id, decision] of [['FE05', 'APPROVED'], ['FE06', 'REJECTED']] as const) {
  test(id + ' manager decision persists and reconciles the vacation balance', tag, async ({ signIn, marker }, info) => {
    const s = await signIn(employee);
    const m = await signIn(manager);
    const day = await freeDay(s, 'VACATION');
    const before = await balance(s, year(day));
    const leave = await create(s, 'VACATION', day, marker, info);
    expect(await balance(s, year(day))).toMatchObject({
      pending_days: before.pending_days + 1,
      available_days: before.available_days - 1,
    });
    await decide(m, leave, decision, info);
    await showRequest(s, leave, decision);
    await verifyBalance(s, day, decision === 'APPROVED'
      ? { ...before, approved_days: before.approved_days + 1, available_days: before.available_days - 1 }
      : before);
    await dayState(s, leave, decision, decision === 'APPROVED' ? 'has-approved-vacation' : undefined);
  });
}

test('FE07 missing, reversed and overlapping dates and final decision controls', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const m = await signIn(manager);
  const day = await freeDay(s, 'OTHER');
  const previous = await leaves(s);
  for (const end of ['', '2000-01-01']) {
    const submit = await prepare(s, 'OTHER', day, end, marker);
    await submit.click();
    expect(await s.page.locator('#leaveForm [name=end_date]').evaluate((el: HTMLInputElement) => el.checkValidity())).toBe(false);
    if (end) await expect(s.page.locator('#leaveDateError')).toBeVisible();
  }
  expect((await leaves(s)).length).toBe(previous.length);
  const leave = await create(s, 'OTHER', day, marker, info);
  const submit = await prepare(s, 'REMOTE_WORK', day, day, marker);
  ledger(info, marker, { action: 'overlap-attempt', owner: s.alias, day });
  const result = await actionResponse(s.page, '/leaves', 'POST', () => submit.click());
  if (result.status() === 201) ledger(info, marker, { action: 'unexpected-create', id: (await result.json()).id });
  expect(result.status()).toBe(409);
  await expect(s.page.locator('#feedback')).toContainText('nakładają');
  expect((await leaves(s)).filter(l => l.reason === marker).map(l => l.id)).toEqual([leave.id]);
  await decide(m, leave, 'REJECTED', info);
  await expect(m.page.locator('#approvalHistory').getByRole('button', { name: 'Odrzuć', exact: true })).toHaveCount(0);
  await m.api('/leaves/' + leave.id + '/status', 'PATCH', 409, { status: 'APPROVED' });
});

test('FE08 remote work and other leave update calendar and team availability', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const m = await signIn(manager);
  for (const [kind, css, availability] of [
    ['REMOTE_WORK', 'has-approved-remote', 'REMOTE_PLANNED'],
    ['OTHER', 'has-approved-other', 'ABSENT_OTHER'],
  ] as const) {
    const day = await freeDay(s, kind);
    const leave = await create(s, kind, day, marker + '-' + kind, info);
    await decide(m, leave, 'APPROVED', info);
    const row = await showRequest(s, leave, 'APPROVED');
    await expect(row).toContainText(labels[kind]);
    await dayState(s, leave, 'APPROVED', css);
    await teamStatus(m, leave, availability);
  }
  const dayOff = await freeDay(s, 'REMOTE_WORK', false);
  const submit = await prepare(s, 'REMOTE_WORK', dayOff, dayOff, marker);
  ledger(info, marker, { action: 'non-working-remote-attempt', owner: s.alias, day: dayOff });
  const result = await actionResponse(s.page, '/leaves', 'POST', () => submit.click());
  if (result.status() === 201) ledger(info, marker, { action: 'unexpected-create', id: (await result.json()).id });
  expect(result.status()).toBe(422);
  await expect(s.page.locator('#feedback')).toContainText('dzień roboczy');
});

test('FE09 sick PDF opening, adding, removing and finalized protection', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const m = await signIn(manager);
  const file = samplePdf(marker + '.pdf');
  const leave = await create(s, 'SICK', await freeDay(s, 'SICK'), marker, info, undefined, file);
  const [initial] = await attachments(s, leave);
  expect(initial?.original_filename).toBe(file.name);
  let row = await showRequest(s, leave, 'PENDING');
  const bytes = await openPdf(s, row, 'Pokaż PDF', '/attachments/' + initial.id);
  expect(bytes.equals(file.buffer)).toBe(true);
  await pdfAction(row, 'Dodaj PDF').click();
  const second = samplePdf(marker + '-second.pdf');
  await s.page.locator('#existingPdfFile').setInputFiles(second);
  const result = await actionResponse(s.page, '/leaves/' + leave.id + '/attachments', 'POST', () =>
    s.page.locator('#existingPdfForm [type=submit]').click());
  const added = await mutation(result, 201);
  ledger(info, marker, { action: 'attachment-created', requestId: leave.id, id: added.id });
  await expect(pdfAction(row, 'Usuń PDF')).toHaveCount(2);
  s.page.once('dialog', dialog => dialog.accept());
  await mutation(await actionResponse(s.page, '/attachments/' + added.id, 'DELETE',
    () => pdfAction(row, 'Usuń PDF').nth(1).click()), 204);
  ledger(info, marker, { action: 'attachment-deleted', id: added.id });
  await expect(pdfAction(row, 'Usuń PDF')).toHaveCount(1);
  await decide(m, leave, 'APPROVED', info);
  row = await showRequest(s, leave, 'APPROVED');
  await expect(pdfAction(row, 'Usuń PDF')).toHaveCount(0);
  await expect(pdfAction(row, 'Dodaj PDF')).toHaveCount(0);
  await s.api('/attachments/' + initial.id, 'DELETE', 409);
  expect((await attachments(s, leave)).map(a => a.id)).toEqual([initial.id]);
  await teamStatus(m, leave, 'ABSENT_SICK');
});

test('FE10 PDF size and content validation', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const day = await freeDay(s, 'SICK');
  const limit = 5 * 1024 * 1024;
  const submit = await prepare(s, 'SICK', day, day, marker, samplePdf(marker + '.pdf', limit + 1));
  ledger(info, marker, { action: 'oversize-attempt', owner: s.alias, day });
  await submit.click();
  await expect(s.page.locator('#feedback')).toContainText('przekracza 5 MiB');
  expect((await leaves(s)).some(l => l.reason === marker)).toBe(false);

  const leave = await create(s, 'SICK', day, marker, info);
  const row = await showRequest(s, leave, 'PENDING');
  const file = samplePdf(marker + '-limit.pdf', limit);
  const unsupported = { ...file, name: marker + '-unsupported.pdf', buffer: Buffer.from('%PDF-1.4\n% /JavaScript\n%%EOF\n') };
  const broken = { ...file, name: marker + '-broken.pdf', buffer: Buffer.from('%PDF-1.4') };
  const renamed = { ...file, name: marker + '-renamed.pdf', buffer: Buffer.from('Fictional plain text') };
  for (const [input, status] of [[broken, 400], [renamed, 400], [unsupported, 400], [file, 201]] as const) {
    await pdfAction(row, 'Dodaj PDF').click();
    await s.page.locator('#existingPdfFile').setInputFiles(input);
    ledger(info, marker, { action: 'attachment-attempt', requestId: leave.id, file: input.name });
    const result = await actionResponse(s.page, '/leaves/' + leave.id + '/attachments', 'POST', () =>
      s.page.locator('#existingPdfForm [type=submit]').click());
    if (result.status() === 201) ledger(info, marker, { action: 'attachment-created', requestId: leave.id, id: (await result.json()).id });
    expect(result.status()).toBe(status);
    await expect(s.page.locator('#feedback')).toContainText(status === 201 ? 'Dodano 1 PDF' : 'Błędy:');
    expect((await attachments(s, leave)).some(a => a.original_filename === input.name)).toBe(status === 201);
  }
  expect((await leaves(s)).some(l => l.id === leave.id)).toBe(true);
});

test('FE11 generated PDFs contain correct Polish request details', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const m = await signIn(manager);
  const [person] = await s.api('/employees') as Employee[];
  for (const kind of ['VACATION', 'SICK', 'REMOTE_WORK'] as const) {
    const leave = await create(s, kind, await freeDay(s, kind), marker + '-' + kind, info);
    try {
      const row = await showRequest(s, leave, 'PENDING');
      const bytes = await openPdf(s, row, 'Pobierz wniosek PDF', '/leaves/' + leave.id + '/document');
      const text = spawnSync('pdftotext', ['-layout', '-', '-'], { input: bytes, encoding: 'utf8' });
      expect(text.status, 'pdftotext must be installed and parse the generated PDF').toBe(0);
      for (const expected of [person.first_name + ' ' + person.last_name, leave.start_date.split('-').reverse().join('.'),
        statusLabel.PENDING, 'demonstracyjnym HR Leave Manager', kind === 'SICK' ? 'e-ZLA' : labels[kind]]) {
        expect(text.stdout.replace(/\s+/g, ' ')).toContain(expected);
      }
    } finally {
      if (kind === 'VACATION') await decide(m, leave, 'REJECTED', info);
    }
  }
});

test('FE13 calendar highlights owned request states', tag, async ({ signIn, marker }, info) => {
  const s = await signIn(employee);
  const m = await signIn(manager);
  for (const [kind, css] of [['VACATION', 'has-approved-vacation'], ['SICK', 'has-approved-sick'],
    ['REMOTE_WORK', 'has-approved-remote']] as [Kind, string][]) {
    const leave = await create(s, kind, await freeDay(s, kind), marker + '-' + kind, info);
    await dayState(s, leave, 'PENDING', 'has-pending');
    await decide(m, leave, kind === 'VACATION' ? 'REJECTED' : 'APPROVED', info);
    await dayState(s, leave, kind === 'VACATION' ? 'REJECTED' : 'APPROVED', kind === 'VACATION' ? undefined : css);
  }
});

test('FE14 request, document and attachment access stays scoped to approved roles', tag, async ({ signIn, marker }, info) => {
  const owner = await signIn(employee);
  const other = await signIn('qa.emp.2');
  const m = await signIn(manager);
  const outsider = await signIn('qa.manager.b');
  const leave = await create(owner, 'SICK', await freeDay(owner, 'SICK'), marker, info, undefined, samplePdf(marker + '.pdf'));
  const [attachment] = await attachments(owner, leave);
  const row = await showRequest(owner, leave, 'PENDING');
  await openPdf(owner, row, 'Pobierz wniosek PDF', '/leaves/' + leave.id + '/document');
  await openPdf(owner, row, 'Pokaż PDF', '/attachments/' + attachment.id);
  for (const session of [other, outsider]) {
    const list = await session.api('/leaves') as Leave[];
    expect(list.some(l => l.id === leave.id)).toBe(false);
    await navigate(session.page, 'requests');
    await expect(session.page.locator('#leavePagination')).toContainText(list.length + ' wyników');
    await expect(session.page.locator('#allRequests').getByRole('cell', { name: new RegExp('^#' + leave.id + '(?:$| ·)') })).toHaveCount(0);
    for (const path of ['/leaves/' + leave.id, '/leaves/' + leave.id + '/document', '/attachments/' + attachment.id]) {
      await session.api(path, 'GET', 404);
    }
  }
  await expect(owner.page.locator('#approvalNav')).toBeHidden();
  await expect(owner.page.locator('#adminNav')).toBeHidden();
  await owner.api('/leaves/' + leave.id + '/status', 'PATCH', 403, { status: 'APPROVED' });
  await outsider.api('/leaves/' + leave.id + '/status', 'PATCH', 404, { status: 'APPROVED' });
  await decide(m, leave, 'REJECTED', info);
});
