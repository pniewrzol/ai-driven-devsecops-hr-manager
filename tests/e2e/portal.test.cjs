const { test } = require('node:test');
const assert = require('node:assert/strict');
const { withPage, navigate, seedLeave, dates, getBase } = require('./portal-fixture.cjs');

test('E01: ekran logowania i odmowa API bez tokenu', async () => withPage(null, async page => {
  assert.equal(await page.locator('input[type=password]').count(), 0);
  assert.equal((await page.request.get(getBase() + '/auth/me')).status(), 401);
}));
test('E02: dostępne sekcje pracownika i kalendarz', async () => withPage('employee', async page => {
  await page.locator('.account-menu summary').click();
  assert.match(await page.locator('#accountBadge').innerText(), /employee@example.test \(EMPLOYEE\)/);
  assert.equal(await page.locator('#approvalNav').isVisible(), false);
  assert.equal(await page.locator('#adminNav').isVisible(), false);
  await navigate(page, 'calendarView');
  await page.locator('#calendarGrid .calendar-day').first().waitFor();
  assert.ok(await page.locator('#calendarGrid .calendar-day').count() >= 28);
}));
test('E03: błędna kolejność dat blokuje formularz', async () => withPage('employee', async page => {
  await navigate(page, 'new'); await dates(page, '2030-01-05', '2030-01-02');
  assert.match(await page.locator('#leaveDateError').innerText(), /wcześniejsza/);
  const end = page.locator('#leaveForm [name=end_date]');
  assert.equal(await end.evaluate(el => el.checkValidity()), false);
  assert.equal(await end.getAttribute('aria-invalid'), 'true');
  assert.equal(await end.getAttribute('aria-describedby'), 'leaveDateError');
  await end.fill('2030-01-08');
  assert.equal(await page.locator('#leaveForm [name=start_date]').inputValue(), '2030-01-05');
  assert.equal(await end.getAttribute('aria-invalid'), null);
  assert.equal(await end.evaluate(el => el.checkValidity()), true);
  assert.equal(await page.locator('#leaveDateError').isVisible(), false);
}));
test('E04: pracownik składa wniosek urlopowy i widzi go na liście', async () => withPage('employee', async page => {
  await navigate(page, 'new'); await dates(page, '2030-01-02', '2030-01-03');
  const response = page.waitForResponse(r => r.url() === getBase()+'/leaves' && r.request().method() === 'POST');
  await page.locator('#leaveForm button[type=submit]').click();
  assert.equal((await response).status(), 201);
  await page.locator('#feedback').filter({hasText:'Wniosek został zapisany.'}).waitFor();
  await navigate(page, 'requests');
  await page.locator('#allRequests').getByText('Urlop wypoczynkowy').first().waitFor();
  assert.match(await page.locator('#allRequests').innerText(), /Oczekujący/);
}));
test('E05: konflikt terminu jest odrzucony', async () => withPage('employee', async page => {
  await seedLeave(page, '2030-02-04', '2030-02-05');
  await navigate(page, 'new'); await dates(page, '2030-02-04', '2030-02-05');
  const response = page.waitForResponse(r => r.url() === getBase()+'/leaves' && r.request().method() === 'POST');
  await page.locator('#leaveForm button[type=submit]').click();
  assert.equal((await response).status(), 409);
  await page.locator('#feedback').filter({hasText:'nakładają się'}).waitFor();
}));
test('E05a: brak salda wyświetla bezpieczny, szczegółowy komunikat API', async () => withPage('employee', async page => {
  await navigate(page, 'new');
  await dates(page, '2031-02-01', '2031-04-30');
  const pending = page.waitForResponse(r => r.url() === getBase()+'/leaves' && r.request().method() === 'POST');
  await page.locator('#leaveForm button[type=submit]').click();
  const response = await pending;
  assert.equal(response.status(), 409);
  const { detail } = await response.json();
  assert.match(detail, /^Za mało dostępnego urlopu w roku 2031: pozostało [0-9]+ dni, wymagane [0-9]+\.$/);
  await page.locator('#feedback').filter({hasText:detail}).waitFor();
}));
test('E06: manager zatwierdza wniosek pracownika', async () => withPage('manager', async page => {
  const leave = await seedLeave(page, '2030-03-04', '2030-03-05');
  await navigate(page, 'approvals');
  const row = page.locator('#approvalRequests tr').filter({hasText:'Anna Testowa'}).filter({hasText: /4\.0?3\.2030/});
  await row.waitFor();
  const response = page.waitForResponse(r => r.url() === getBase()+'/leaves/'+leave.id+'/status' && r.request().method() === 'PATCH');
  await row.getByRole('button', {name:'Zatwierdź'}).click();
  const decided=await response; assert.equal(decided.status(), 200); assert.equal((await decided.json()).id,leave.id);
  await page.locator('#feedback').filter({hasText:'Zmieniono status'}).waitFor();
  await page.locator('#approvalHistory tr').filter({hasText:'Anna Testowa'}).filter({hasText:/4\.0?3\.2030/}).getByText('Zaakceptowany',{exact:true}).waitFor();
}));
test('E07: pracownik nie może zmienić statusu wniosku', async () => withPage('employee', async page => {
  const leave = await seedLeave(page, '2030-04-04', '2030-04-04');
  const response = await page.request.patch(getBase()+'/leaves/'+leave.id+'/status', {headers:{Authorization:'Bearer employee'}, data:{status:'REJECTED'}});
  assert.equal(response.status(), 403);
}));
test('E08: administrator dodaje pracownika', async () => withPage('admin', async page => {
  await navigate(page, 'administration'); await page.locator('#adminAddEmployee').click();
  await page.locator('#employeeForm [name=first_name]').fill('Jan');
  await page.locator('#employeeForm [name=last_name]').fill('Fikcyjny');
  await page.locator('#employeeForm [name=email]').fill('jan@example.test');
  const response = page.waitForResponse(r => r.url() === getBase()+'/employees' && r.request().method() === 'POST');
  await page.locator('#employeeForm button[type=submit]').click();
  assert.equal((await response).status(), 201);
  await page.locator('#feedback').filter({hasText:'Dodano pracownika'}).waitFor();
  await page.locator('#adminEmployees').getByText('jan@example.test', {exact:true}).waitFor();
}));
test('E09: mobilne menu i zamknięcie klawiszem Escape', async () => withPage('employee', async page => {
  const menu = page.locator('#mobileNavToggle'); await menu.click();
  assert.equal(await menu.getAttribute('aria-expanded'), 'true');
  await page.keyboard.press('Escape');
  assert.equal(await menu.getAttribute('aria-expanded'), 'false');
}, {width:390,height:844}));
test('E10: motyw utrzymuje się po odświeżeniu', async () => withPage('employee', async page => {
  const initial = await page.locator('html').getAttribute('data-theme');
  await page.locator('#appShell [data-theme-toggle]').click();
  const next = await page.locator('html').getAttribute('data-theme'); assert.notEqual(initial, next);
  await page.reload(); await page.locator('#appShell').waitFor({state:'visible'});
  assert.equal(await page.locator('html').getAttribute('data-theme'), next);
}));
test('E11: zwolnienie z PDF i odczyt tego samego załącznika', async () => withPage('employee', async page => {
  const content = 'BT /F1 18 Tf 72 720 Td (Fictional document) Tj ET\n';
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', `<< /Length ${Buffer.byteLength(content)} >>\nstream\n${content}endstream`];
  let document = '%PDF-1.4\n'; const offsets = [0];
  objects.forEach((value, i) => { offsets.push(Buffer.byteLength(document)); document += `${i+1} 0 obj\n${value}\nendobj\n`; });
  const xref = Buffer.byteLength(document); document += `xref\n0 ${offsets.length}\n0000000000 65535 f \n`;
  for (const offset of offsets.slice(1)) document += `${String(offset).padStart(10,'0')} 00000 n \n`;
  document += `trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  const bytes = Buffer.from(document);
  await navigate(page, 'new'); await page.locator('#leaveForm [name=leave_type]').selectOption('SICK');
  await dates(page, '2030-01-07', '2030-01-08');
  await page.locator('#newSickPdfFile').setInputFiles({name:'fictional.pdf', mimeType:'application/pdf', buffer:bytes});
  const upload = page.waitForResponse(r => /\/leaves\/\d+\/attachments$/.test(r.url()) && r.request().method()==='POST');
  await page.locator('#leaveForm button[type=submit]').click();
  const uploaded = await upload; assert.equal(uploaded.status(), 201); const attachment = await uploaded.json();
  await page.locator('#feedback').filter({hasText:'Zapisano zwolnienie. Dodano 1 PDF.'}).waitFor();
  await navigate(page, 'requests');
  const download = page.waitForResponse(r => r.url() === getBase()+'/attachments/'+attachment.id);
  const popupPromise = page.waitForEvent('popup');
  await page.locator('#allRequests').getByRole('button', {name:'Pokaż PDF'}).click();
  const result = await download; assert.equal(result.status(), 200);
  assert.match(result.headers()['content-type'], /^application\/pdf/);
  const popup = await popupPromise;
  await page.waitForFunction(() => window.__qaDisplayedPdf instanceof Blob);
  const expectedUrl = await page.evaluate(() => window.__qaDisplayedPdfUrl);
  // PDF viewer navigation need not dispatch a normal document load event.
  await popup.waitForURL(url => url.href === expectedUrl, {waitUntil:'commit'});
  const displayed = Buffer.from(await page.evaluate(async () =>
    Array.from(new Uint8Array(await window.__qaDisplayedPdf.arrayBuffer()))));
  assert.deepEqual(displayed, bytes, 'PDF displayed by portal must match uploaded fixture');
  const direct = await page.request.get(getBase()+'/attachments/'+attachment.id,{headers:{Authorization:'Bearer employee'}});
  assert.equal(direct.status(),200);
  assert.deepEqual(await direct.body(),bytes,'Authenticated API must return the original PDF');
  await popup.close();
}));
test('E12: SVG navigation icons and accessible toolbar in both themes', async () => withPage('manager', async page => {
  const toolbar = page.locator('.topbar');
  const theme = toolbar.locator('[data-theme-toggle]');
  const check = async () => {
    const current = await page.locator('html').getAttribute('data-theme');
    assert.equal(await theme.locator('use').getAttribute('href'), current === 'dark' ? '#ico-sun' : '#ico-moon');
    for (const selector of ['#notificationOpen','.account-menu summary','[data-theme-toggle]','#mobileNavToggle']) {
      const control = toolbar.locator(selector);
      assert.ok(await control.getAttribute('aria-label'));
      const box = await control.boundingBox();
      assert.ok(box && box.width >= 44 && box.height >= 44);
      assert.ok(box.x >= 0 && box.x + box.width <= 320);
    }
    const symbols = await page.locator('.navigation .nav use').evaluateAll(nodes =>
      nodes.every(node => document.getElementById(node.getAttribute('href').slice(1))));
    assert.ok(symbols);
  };
  await check();
  await theme.click();
  await check();
  await toolbar.locator('.account-menu summary').click();
  assert.ok(await page.locator('#logoutButton').isVisible());
}, {width:320,height:640}));
