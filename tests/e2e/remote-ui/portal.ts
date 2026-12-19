import type { Locator, Page, TestInfo } from '@playwright/test';
import { actionResponse, expect, ledger, mutation, navigate, origin, test } from './fixtures';
import type { Session } from './fixtures';

export type Kind = 'VACATION' | 'SICK' | 'REMOTE_WORK' | 'OTHER';
export const labels = {
  VACATION: 'Urlop wypoczynkowy', SICK: 'Zwolnienie lekarskie', REMOTE_WORK: 'Praca zdalna', OTHER: 'Inne',
};
export const statusLabel = { PENDING: 'Oczekujący', APPROVED: 'Zaakceptowany', REJECTED: 'Odrzucony', CANCELLED: 'Anulowany', CANCEL_REQUESTED: 'Prośba o cofnięcie' };
type Status = keyof typeof statusLabel;
export type Leave = { id: number; employee_id: number; leave_type: Kind; status: Status; start_date: string; end_date: string; reason: string };
export type Balance = { year: number; limit_days: number; approved_days: number; pending_days: number; available_days: number };
export type Employee = { id: number; first_name: string; last_name: string; email: string; manager_account_id: number | null };
export type Attachment = { id: number; original_filename: string };
export type Holiday = { date: string; type: string; name: string };
export const iso = (date: Date) => date.toISOString().slice(0, 10);
export const year = (day: string) => Number(day.slice(0, 4));
export const dateText = (day: string) => new Date(day + 'T12:00:00Z').toLocaleDateString('pl-PL', { timeZone: 'Europe/Warsaw' });
export const today = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Warsaw' });
export const workday = (day: string) => ![0, 6].includes(new Date(day).getUTCDay());
export const employeeName = (person: Employee) => person.first_name + ' ' + person.last_name;
export const balance = (s: Session, y: number): Promise<Balance> => s.api('/calendar/balance?' + new URLSearchParams({
  employee_id: String(s.me.employee_id), year: String(y),
}));
export const holidays = (s: Session, y: number): Promise<Holiday[]> => s.api('/calendar/days-off?year=' + y);
export const leaves = (s: Session): Promise<Leave[]> => s.api('/leaves?employee_id=' + s.me.employee_id);
export const attachments = (s: Session, leave: Leave): Promise<Attachment[]> => s.api('/leaves/' + leave.id + '/attachments');
export const pdfAction = (row: Locator, name: string) => row.getByRole('button', { name, exact: true });

export function blocked(reason: string): never {
  test.info().annotations.push({ type: 'BLOCKED', description: reason });
  test.skip(true, reason);
  throw new Error(reason);
}

export async function freeDay(s: Session, kind: Kind, working = true) {
  const used = await leaves(s);
  const closed = new Map<number, Set<string>>();
  const available = new Map<number, number>();
  const day = new Date(today());
  for (let offset = 0; offset < 365; offset++) {
    day.setUTCDate(day.getUTCDate() + 1);
    const value = iso(day);
    const y = year(value);
    if (!closed.has(y)) closed.set(y, new Set((await holidays(s, y)).map(h => h.date)));
    if ((workday(value) && !closed.get(y)!.has(value)) !== working) continue;
    if (used.some(l => l.start_date <= value && l.end_date >= value)) continue;
    if (kind === 'VACATION') {
      if (!available.has(y)) available.set(y, (await balance(s, y)).available_days);
      if (available.get(y)! < 1) continue;
    }
    return value;
  }
  return blocked('No unused dates or available balance for ' + s.alias);
}

type FileInput = { name: string; mimeType: string; buffer: Buffer };
export async function prepare(s: Session, kind: Kind, from: string, to: string, reason: string, file?: FileInput) {
  await navigate(s.page, 'new');
  const form = s.page.locator('#leaveForm');
  await form.locator('[name=leave_type]').selectOption(kind);
  await form.locator('[name=start_date]').fill(from);
  await form.locator('[name=end_date]').fill(to);
  await form.locator('[name=reason]').fill(reason);
  // A prior rejected SICK submission can leave its file selected.
  await form.locator('#newSickPdfFile').setInputFiles(file ?? []);
  return form.locator('button[type=submit]');
}

export async function create(
  s: Session, kind: Kind, from: string, marker: string, info: TestInfo, to = from, file?: FileInput,
): Promise<Leave> {
  const submit = await prepare(s, kind, from, to, marker, file);
  const record = { owner: s.alias, kind, from, to };
  ledger(info, marker, { action: 'submit-intent', ...record });
  const uploadResponse = file && s.page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.origin === origin && /^\/leaves\/\d+\/attachments$/.test(url.pathname) &&
      response.request().method() === 'POST';
  }, { timeout: 20_000 }).catch(() => undefined);
  const result = await actionResponse(s.page, '/leaves', 'POST', () => submit.click());
  const leave = await mutation(result, 201);
  ledger(info, marker, { action: 'created', id: leave.id, ...record });
  expect(leave).toMatchObject({
    employee_id: s.me.employee_id, start_date: from, end_date: to, status: 'PENDING', leave_type: kind, reason: marker,
  });
  if (file) {
    const upload = await uploadResponse;
    expect(upload, 'Initial PDF upload response').toBeDefined();
    const saved = await mutation(upload!, 201);
    ledger(info, marker, { action: 'attachment-created', requestId: leave.id, id: saved.id });
    expect(saved).toMatchObject({ leave_id: leave.id, original_filename: file.name });
    await expect(s.page.locator('#feedback')).toContainText('Zapisano zwolnienie. Dodano 1 PDF.');
  }
  await expect(s.page.locator('#feedback')).toContainText(kind === 'SICK' ? 'Zapisano zwolnienie' : 'Wniosek został zapisany.');
  return leave;
}

export async function filterDates(s: Session, form: string, from: string, to = from) {
  const panel = s.page.locator('#' + form);
  if (form === 'leaveSearchForm' && !(await panel.locator('.filter-disclosure').evaluate(el => (el as HTMLDetailsElement).open))) {
    await panel.locator('.filter-disclosure summary').click();
  }
  await panel.locator('[name=date_from]').fill(from);
  await panel.locator('[name=date_to]').fill(to);
  const name = await panel.locator('[name=name]').inputValue();
  const [response] = await Promise.all([
    s.page.waitForResponse(r => {
      const url = new URL(r.url());
      const query = url.searchParams;
      return url.origin === origin && url.pathname === '/leaves/search' && r.request().method() === 'GET' &&
        query.get('date_from') === from && query.get('date_to') === to &&
        (query.get('name') ?? '') === name &&
        (form !== 'approvalSearchForm' || query.get('status') === 'QUEUE');
    }, { timeout: 20_000 }),
    panel.locator('[type=submit]').click(),
  ]);
  return mutation(response, 200);
}

export function requestRow(s: Session, id: number, container = 'allRequests') {
  return s.page.locator('#' + container + ' tbody tr').filter({
    has: s.page.getByRole('cell', { name: new RegExp('^#' + id + '(?:$| ·)') }),
  });
}

export async function showRequest(s: Session, leave: Leave, status: Status, reload = true) {
  if (reload) await s.page.reload();
  await navigate(s.page, 'requests');
  await filterDates(s, 'leaveSearchForm', leave.start_date);
  const row = requestRow(s, leave.id);
  await expect(row.locator('.pill')).toHaveText(statusLabel[status]);
  return row;
}

export async function decide(manager: Session, leave: Leave, status: 'APPROVED' | 'REJECTED', info: TestInfo) {
  const page = manager.page;
  await navigate(page, 'approvals');
  const person = (await manager.api('/employees') as Employee[]).find(e => e.id === leave.employee_id);
  expect(person?.manager_account_id).toBe(manager.me.id);
  // The API matches first name, last name or email separately, not full name.
  await page.locator('#approvalSearchForm [name=name]').fill(person!.email);
  const queue = await filterDates(manager, 'approvalSearchForm', leave.start_date, leave.end_date);
  expect(queue.items.some((item: Leave) => item.id === leave.id), 'Target request in filtered manager queue').toBe(true);
  const row = page.locator('#approvalRequests tbody tr')
    .filter({ has: page.getByRole('cell', { name: employeeName(person!), exact: true }) })
    .filter({ has: page.getByRole('cell', { name: dateText(leave.start_date) + ' – ' + dateText(leave.end_date), exact: true }) });
  await row.getByRole('button', { name: 'Szczegóły', exact: true }).click();
  await expect(page.locator('#detailContent')).toContainText(leave.reason);
  await page.locator('#closeDetails').click();
  if (status === 'REJECTED') page.once('dialog', dialog => dialog.accept('Fikcyjne uzasadnienie QA'));
  const response = await actionResponse(page, '/leaves/' + leave.id + '/status', 'PATCH', () =>
    row.getByRole('button', { name: status === 'APPROVED' ? 'Zatwierdź' : 'Odrzuć', exact: true }).click());
  const decided = await mutation(response, 200);
  ledger(info, leave.reason, { action: 'decision', id: leave.id, status: decided.status, actor: manager.alias });
  expect(decided.status).toBe(status);
  await expect(row).toHaveCount(0);
  await expect(requestRow(manager, leave.id, 'approvalHistory').locator('.pill')).toHaveText(statusLabel[status]);
}

export async function calendar(s: Session, day: string) {
  const tile = s.page.locator('#calendarGrid .calendar-day');
  // Opening the calendar (even when already visible) refreshes it asynchronously.
  // Wait for the previous grid to be replaced before interacting with its tiles.
  const previousFirst = await tile.count() ? await tile.first().elementHandle() : null;
  try {
    await navigate(s.page, 'calendarView');
    if (previousFirst) {
      await s.page.waitForFunction(element => !element.isConnected, previousFirst);
    }
    await expect(tile.first()).toBeVisible();
  } finally {
    await previousFirst?.dispose();
  }
  const monthNumber = (date: string) => year(date) * 12 + Number(date.slice(5, 7));
  const month = monthNumber(day);
  for (let i = 0; i < 38; i++) {
    const current = (await tile.first().getAttribute('aria-label'))!.slice(0, 10);
    if (monthNumber(current) === month) return tile.and(s.page.locator('[aria-label^="' + day + '"]'));
    const direction = monthNumber(current) < month ? '#calendarNext' : '#calendarPrev';
    await s.page.locator(direction).click();
    await expect(tile.first()).not.toHaveAttribute('aria-label', new RegExp('^' + current));
  }
  throw new Error('Calendar target out of navigation range: ' + day);
}

export async function verifyBalance(s: Session, day: string, expected: Balance) {
  await calendar(s, day);
  await expect(s.page.locator('#calendarBalance')).toHaveText(
    'Limit ' + expected.year + ': ' + expected.limit_days + ' dni | Zatwierdzone: ' + expected.approved_days +
    ' | Oczekujące: ' + expected.pending_days + ' | Dostępne: ' + expected.available_days);
}

export function samplePdf(name: string, size?: number): FileInput {
  const content = 'BT /F1 14 Tf 50 700 Td (Fictional QA document) Tj ET\n';
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    '<< /Length ' + content.length + ' >>\nstream\n' + content + 'endstream',
  ];
  let pdf = '%PDF-1.4\n';
  const offsets = objects.map((object, index) => {
    const offset = pdf.length;
    pdf += (index + 1) + ' 0 obj\n' + object + '\nendobj\n';
    return offset;
  });
  const xref = pdf.length;
  pdf += 'xref\n0 6\n0000000000 65535 f \n' +
    offsets.map(offset => String(offset).padStart(10, '0') + ' 00000 n \n').join('') +
    'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n' + xref + '\n';
  if (size) pdf += ' '.repeat(size - pdf.length - 6);
  return { name, mimeType: 'application/pdf', buffer: Buffer.from(pdf + '%%EOF\n') };
}

export async function openPdf(s: Session, row: Locator, label: string, path: string) {
  // Capture the exact Blob handed to the native viewer. Chromium may expose
  // an empty response.body() for a PDF even when the browser received its bytes.
  // Delegate to the original API unchanged; do not mock requests or documents.
  const capture = await s.page.evaluateHandle(() => {
    const original = URL.createObjectURL;
    const blobs = new Map<string, Blob>();
    URL.createObjectURL = (object) => {
      const url = original.call(URL, object);
      if (object instanceof Blob && object.type === 'application/pdf') blobs.set(url, object);
      return url;
    };
    return { blobs, restore: () => { URL.createObjectURL = original; } };
  });
  let popup: Page | undefined;
  try {
    const [opened, response] = await Promise.all([
      s.page.waitForEvent('popup', { timeout: 20_000 }),
      actionResponse(s.page, path, 'GET', () => pdfAction(row, label).click()),
    ]);
    popup = opened;
    expect(response.status()).toBe(200);
    expect(response.headers()['content-type']).toContain('application/pdf');
    // Match the exact Blob URL, as in the local portal PDF regression test.
    // PDF viewers do not necessarily dispatch a normal document load event.
    await expect.poll(() => capture.evaluate(state => state.blobs.size)).toBe(1);
    const expectedUrl = await capture.evaluate(state => [...state.blobs.keys()][0]);
    expect(expectedUrl).toMatch(/^blob:/);
    await popup.waitForURL(url => url.href === expectedUrl, { timeout: 20_000, waitUntil: 'commit' });
    const data = await capture.evaluate(async (state, url) => {
      const blob = state.blobs.get(url);
      if (!blob) throw new Error('Opened PDF Blob was not captured');
      return { type: blob.type, bytes: Array.from(new Uint8Array(await blob.arrayBuffer())) };
    }, expectedUrl);
    expect(data.type).toBe('application/pdf');
    const bytes = Buffer.from(data.bytes);
    expect(bytes.subarray(0, 5).toString()).toBe('%PDF-');
    return bytes;
  } finally {
    try {
      await popup?.close();
    } finally {
      try { await capture.evaluate(state => state.restore()); }
      finally { await capture.dispose(); }
    }
  }
}
