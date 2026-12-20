// Separate disposable database so the baseline screenshots stay empty.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { withPage, seedLeave, navigate } = require('./portal-fixture.cjs');
const output = path.resolve('reports/ui-audit',process.env.E2E_BROWSER || 'chromium');
fs.mkdirSync(output, {recursive:true});

async function checkView(page, name) {
  await page.screenshot({path:path.join(output, name + '.png'), fullPage:true, animations:'disabled'});
  const metrics = await page.evaluate(() => ({
    width:document.documentElement.clientWidth, content:document.documentElement.scrollWidth
  }));
  assert.ok(metrics.content <= metrics.width + 1, name + ' ' + JSON.stringify(metrics));
}

test('Menu mobilne utrzymuje fokus i zamyka się po zmianie szerokości', async () => {
  await withPage('employee', async page => {
    await page.emulateMedia({reducedMotion:'reduce'});
    // Exercise the widest badge without relying on the 30-second polling timer.
    await page.locator('#notificationCount').evaluate(el=>{el.textContent='99+';el.hidden=false;});
    const notifications=page.locator('#notificationOpen');
    assert.ok(await notifications.evaluate(el=>el.scrollWidth<=el.clientWidth+1),'clipped notification count');
    const badge=await page.locator('#notificationCount').boundingBox();
    const account=await page.locator('.account-menu summary').boundingBox();
    assert.ok(badge.x+badge.width<=account.x,'badge overlaps account menu');
    const toggle = page.locator('#mobileNavToggle');
    await toggle.press('Enter');
    await page.waitForSelector('#primarySidebar [aria-current=page]:focus');
    const brand = page.locator('#primarySidebar .brand');
    await brand.press('Shift+Tab');
    assert.ok(await page.locator('#primarySidebar :focus').count(), 'focus left the drawer');
    await page.keyboard.press('Tab');
    assert.ok(await brand.evaluate(el => el === document.activeElement));
    await page.keyboard.press('Escape');
    assert.ok(await toggle.evaluate(el => el === document.activeElement));
    await toggle.press('Enter');
    await page.locator('#primarySidebar [data-section=new]').press('Enter');
    assert.ok(await page.locator('#new h1:focus').count());
    await toggle.press('Enter');
    await page.setViewportSize({width:900,height:640});
    await page.waitForSelector('#mobileNavToggle[aria-expanded=false]', {state:'attached'});
    await page.setViewportSize({width:320,height:640});
    await page.waitForSelector('#mobileNavToggle:focus');
    assert.equal(await page.locator('#navBackdrop').isVisible(), false);
  }, {width:320,height:640});
});

test('Administracja mieści się między progami i pozwala edytować z klawiatury', async () => {
  await withPage('admin', async page => {
    await navigate(page,'administration');
    await page.locator('#adminAccounts tbody tr').first().waitFor();
    await checkView(page,'admin-900');
    const add=page.locator('#addEmployee');
    for(const width of [1366,900,320]){
      await page.setViewportSize({width,height:720});
      const box=await add.boundingBox();
      assert.ok(box.width>=24 && box.height>=44,'employee action size at '+width);
    }
    for (const width of [801, 850, 1024, 561, 390, 320]) {
      await page.setViewportSize({width,height:720});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'width ' + width);
    }
    await checkView(page,'admin-320');
    for (const id of ['adminEmployees','adminAccounts']) {
      const area = page.locator('#'+id);
      assert.ok(await area.evaluate(el => el.scrollWidth <= el.clientWidth + 1), id);
    }
    const edit = page.locator('#adminEmployees tbody tr').first().getByRole('button',{name:/Edytuj pracownika/});
    await edit.press('Enter');
    const dialog = page.getByRole('dialog',{name:'Edytuj pracownika'});
    await dialog.waitFor();
    await page.keyboard.press('Escape');
    assert.ok(await edit.evaluate(el => el === document.activeElement));
  }, {width:900,height:720});
});

test('Status oczekującego wniosku i licznik decyzji mają wymagany kontrast', async () => {
  await withPage('employee', async page => {
    await seedLeave(page,'2030-06-03','2030-06-05');
  });
  for (const role of ['employee','manager']) {
    await withPage(role, async page => {
      await page.evaluate(fs.readFileSync(require.resolve('axe-core/axe.min.js'),'utf8'));
      const manager = role === 'manager';
      if (manager) await navigate(page,'approvals');
      const badge = page.locator((manager ? '#approvalRequests' : '#recentRequests') + ' .pill.PENDING');
      await badge.waitFor();
      const targets = [badge];
      if (manager) targets.push(page.locator('#approvalCount'));
      for (const theme of ['light','dark']) {
        if (await page.locator('html').getAttribute('data-theme') !== theme) {
          await page.locator('#appShell [data-theme-toggle]').click();
        }
        await checkView(page, role+'-pending-'+theme);
        for (const item of targets) {
          await item.waitFor();
          const result = await item.evaluate(async el => {
            const audit = await window.axe.run(el,{runOnly:['color-contrast']});
            return {pass:audit.passes.some(rule=>rule.id==='color-contrast'),
                    failures:audit.violations.flatMap(rule=>rule.nodes.map(n=>n.failureSummary))};
          });
          assert.ok(result.pass, role+' '+theme+' '+JSON.stringify(result));
        }
      }
      if (!manager) {
        const details = page.locator('#recentRequests').getByRole('button',{name:/Szczegóły/});
        await details.press('Enter');
        await page.getByRole('dialog',{name:'Szczegóły wniosku'}).waitFor();
        await page.keyboard.press('Escape');
        assert.ok(await details.evaluate(el => el === document.activeElement));
        await page.locator('#showRequests').press('Enter');
        const form=page.locator('#leaveSearchForm');
        await form.locator('[name=status]').selectOption('REJECTED');
        await form.locator('[type=submit]').press('Enter');
        await page.locator('#allRequests .empty').filter({hasText:'wyczyść filtry'}).waitFor();
        await form.locator('[type=reset]').press('Enter');
        await page.locator('#allRequests .pill.PENDING').waitFor();
        assert.equal(await form.locator('[name=status]').inputValue(),'');
      }
    }, role==='employee' ? {width:320,height:640} : {width:1024,height:768});
  }
});

test('Pusty pulpit pokazuje saldo i prowadzi do kalendarza obsługiwanego klawiaturą', async () => {
  await withPage('hr', async page => {
    await page.clock.setFixedTime(new Date('2026-12-01T12:00:00Z'));
    await page.reload();
    await page.locator('#recentEmpty').waitFor();
    await page.locator('#balanceAvailable').filter({hasText:'26'}).waitFor();
    assert.equal(await page.locator('#balanceRing').evaluate(el =>
      getComputedStyle(el).getPropertyValue('--balance-progress')), '100%');
    await page.locator('#recentEmpty button').press('Enter');
    await page.locator('#calendarView h1:focus').waitFor();
    const grid = page.locator('#calendarGrid');
    const days = grid.locator('.calendar-day');
    await days.first().waitFor();
    assert.equal(await days.count(),31);
    assert.equal(await days.first().getAttribute('data-date'),'2026-12-01');
    assert.match(await days.first().getAttribute('aria-label'),/^1[, ]/);
    await days.nth(23).press('ArrowRight');
    assert.ok(await days.nth(24).evaluate(el => el === document.activeElement));
    await page.keyboard.press('Enter');
    await page.locator('#calendarDayDetails').getByText(/Boże Narodzenie/).waitFor();
    assert.equal(await days.nth(24).getAttribute('aria-pressed'),'true');
    await page.evaluate(fs.readFileSync(require.resolve('axe-core/axe.min.js'),'utf8'));
    for (const width of [320,900]) {
      await page.setViewportSize({width,height:760});
      await checkView(page,'calendar-'+width);
      assert.ok(await days.evaluateAll(items => items.every(el => el.scrollWidth <= el.clientWidth + 1)));
      const violations = await grid.evaluate(async el => {
        const audit = await window.axe.run(el,{runOnly:['aria-required-children','aria-allowed-attr','button-name','color-contrast','label-content-name-mismatch']});
        return audit.violations.map(v=>v.id);
      });
      assert.deepEqual(violations,[]);
    }
  }, {width:320,height:640});
});
