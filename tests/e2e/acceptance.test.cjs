// Additional cross-role and recovery checks on a separate disposable database.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {withPage, navigate, dates, getBase} = require('./portal-fixture.cjs');

test('Pulpit osobisty, oddzielny filtr zespołu i podgląd tylko dla admina', async () => {
  for (const [role, person] of [['employee','Anna'], ['hr','Karolina'], ['manager','Marta']]) {
    await withPage(role,async page => {
      const selector=page.locator('#employeeSelect');
      assert.equal(await selector.isVisible(),false);
      assert.equal(await selector.isDisabled(),true);
      assert.equal(await selector.locator('option').count(),1);
      assert.equal(await page.locator('#dashboardScope').innerText(),person+' Testowa');
      if(role==='manager'){
        await navigate(page,'teamView');
        await page.locator('#teamAvailability').getByText('Anna Testowa').first().waitFor();
        await navigate(page,'calendarView');
        await page.locator('#calendarScope').selectOption({label:'Anna Testowa'});
        await navigate(page,'new');
        assert.equal(await page.locator('#leaveForm [type=submit]').isEnabled(),true);
        assert.equal(await page.locator('#dashboardScope').textContent(),'Marta Testowa');
      }
    });
  }
  await withPage('admin',async page=>{
    const selector=page.getByRole('combobox',{name:'Pulpit pracownika'});
    await selector.selectOption({label:'Marta Testowa'});
    await page.locator('#dashboardScope').getByText('Marta Testowa').waitFor();
    assert.equal(await page.locator('#approvalNav').isVisible(),false);
    assert.equal(await page.locator('#hrNav').isVisible(),false);
  });
});

test('Powolny zapis, powtórzenie, utrata sieci i bezpieczny komunikat błędu',async()=> {
  await withPage('employee',async page=>{
    await navigate(page,'new');
    await dates(page,'2030-07-08','2030-07-09');
    const button=page.locator('#leaveForm [type=submit]');
    let attempts=0,release;
    const pending=new Promise(resolve=>{release=resolve;});
    await page.route(getBase()+'/leaves',async route=>{
      attempts++;
      if(attempts===1){
        await pending;
        return route.fulfill({status:503,json:{detail:'internal-test-diagnostic'}});
      }
      if(attempts===2)return route.abort();
      return route.continue();
    });
    try {
      await button.click();
      await page.locator('#leaveForm[aria-busy=true]').waitFor();
      assert.equal(await button.isDisabled(),true);
      await page.locator('#leaveForm').evaluate(form=>form.requestSubmit());
    } finally {release();}
    const feedback=page.locator('#feedback');
    await feedback.filter({hasText:'chwilowo niedostępna'}).waitFor();
    assert.doesNotMatch(await feedback.innerText(),/internal-test/);
    assert.equal(attempts,1);
    await button.click();
    await feedback.filter({hasText:'Sprawdź połączenie'}).waitFor();
    assert.equal(await page.locator('#leaveForm [name=start_date]').inputValue(),'2030-07-08');
    await button.click();
    await feedback.filter({hasText:'Wniosek został zapisany'}).waitFor();
    assert.equal(attempts,3);
  });
});

test('Profil, niedostępne sesje IAM, powiadomienia i wygaśnięcie sesji', async()=>{
  await withPage('employee',async page=>{
    await page.route('**/iam/accounts/*/sessions',route=>route.fulfill({status:503,json:{detail:'private diagnostic'}}));
    await navigate(page,'profileView');
    await page.locator('#profileSave:enabled').waitFor();
    await page.locator('#profileSessions').press('Enter');
    await page.locator('#iamStatus').filter({hasText:'chwilowo niedostępna'}).waitFor();
    await page.keyboard.press('Escape');
    await page.locator('#notificationOpen').press('Enter');
    await page.locator('#notificationDialog').waitFor();
    await page.keyboard.press('Escape');
    await page.route('**/auth/profile',route=>route.fulfill({status:401,json:{detail:'private diagnostic'}}));
    await navigate(page,'requests');
    await page.locator('#primarySidebar [data-section=profileView]').click();
    await page.locator('#loginError').filter({hasText:'Sesja wygasła'}).waitFor();
    assert.equal(await page.locator('#appShell').isVisible(),false);
    assert.equal(await page.locator('#profileLogin').inputValue(),'');
  });
});

test('Telefon poziomo, duże litery i długie wartości w raporcie HR',async()=>{
  await withPage('hr',async page=>{
    await page.route('**/hr/report?*',async route=>{
      const response=await route.fetch();
      const json=await response.json();
      json.employees=Array.from({length:50},(_,i)=>({...json.employees[0],last_name:'DługieNazwisko'.repeat(6)+i}));
      await route.fulfill({response,json});
    });
    await navigate(page,'hrView');
    await page.locator('#hrRows tbody tr').nth(49).waitFor();
    // Load the test-only stylesheet from the portal origin, preserving the real CSP.
    const largeTextUrl = new URL('/portal/static/qa-large-text.css', page.url()).href;
    await page.route(largeTextUrl, route => route.fulfill({
      status:200,
      contentType:'text/css',
      body:'html {font-size:200%} #hrView th, #hrView td, #hrView button {font-size: 2rem}'
    }));
    await page.addStyleTag({url:largeTextUrl});
    assert.equal(await page.locator('html').evaluate(el=>getComputedStyle(el).fontSize),'32px');
    assert.equal(await page.locator('#hrRows tbody td').first().evaluate(el=>getComputedStyle(el).fontSize),'64px');
    for(const width of [844,390,320]){
      await page.setViewportSize({width,height:390});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'width '+width);
    }
    await page.locator('#hrRows tbody button').last().press('Enter');
    await page.locator('#hrEditDialog').waitFor();
    await page.locator('#hrEditCancel').scrollIntoViewIfNeeded();
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#hrEditDialog').isVisible(),false);
  },{width:844,height:390});
});
