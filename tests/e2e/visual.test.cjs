// Fixed snapshots are separate from the audit in the application's own fonts.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {withPage}=require('./portal-fixture.cjs');

for(const [role,theme] of [['manager','light'],['admin','dark']]){
  test('Stały obraz pulpitu • '+role, async()=>{
    await withPage(role,async page=>{
      await page.clock.setFixedTime(new Date('2026-12-14T12:00:00Z'));
      await page.emulateMedia({reducedMotion:'reduce',colorScheme:theme});
      await page.reload();
      await page.locator('#balanceDetails').filter({hasText:'Limit 2026'}).waitFor();
      await page.locator('#recentEmpty').waitFor();
      // Keep the production CSP active while normalizing the screenshot font.
      const fontUrl = new URL('/portal/static/qa-reference-font.css', page.url()).href;
      await page.route(fontUrl, route => route.fulfill({
        status:200,
        contentType:'text/css',
        body:'html, body, button, select, input, summary {font-family:"DejaVu Sans" !important}'
      }));
      await page.addStyleTag({url:fontUrl});
      assert.ok(await page.locator('body').evaluate(el=>getComputedStyle(el).fontFamily.includes('DejaVu Sans')));
      await page.evaluate(()=>document.fonts.ready);
      assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
      assert.equal(await page.locator('#dashboardScope').innerText(),role==='manager'?'Marta Testowa':'Anna Testowa');
      await page.screenshot({path:'reports/ui-audit/visual/'+role+'.png',fullPage:true,animations:'disabled'});
    },{width:320,height:640});
  });
}
