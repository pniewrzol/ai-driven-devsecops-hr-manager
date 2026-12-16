// Audit evidence only: findings are not a WCAG certification.
const { test, after } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { withPage } = require('./portal-fixture.cjs');
const output = path.resolve('reports/ui-audit');
fs.mkdirSync(output, {recursive:true});
const results = [];
const measureContrast = require('./contrast.cjs');
const roles = ['employee','manager','admin','hr'];
const sizes = [[1920,1080],[1366,768],[1024,768],[768,1024],[390,844],[320,640]];
const themes = ['light','dark'];
const axe = require.resolve('axe-core/axe.min.js');
for (const role of roles) for (const [width,height] of sizes) for (const theme of themes) {
  const id = role+'-'+width+'x'+height+'-'+theme;
  test(id, {timeout: 180000}, async () => {
    const row = {id,role,width,height,theme,status:'blocked',views:[],errors:[]};
    results.push(row);
    try {
      await withPage(role, async page => {
        page.on('pageerror', err => row.errors.push(String(err)));
        if (await page.locator('html').getAttribute('data-theme') !== theme) {
          await page.locator('#appShell [data-theme-toggle]').click();
        }
        assert.equal(await page.locator('html').getAttribute('data-theme'), theme);
        await page.evaluate(fs.readFileSync(axe,'utf8'));
        const target = role==='manager'?'approvals':role==='admin'?'administration':role==='hr'?'hrView':'new';
        const nav = page.locator('#primarySidebar [data-section]');
        const views = await nav.evaluateAll(items => items.filter(item => !item.hidden).map(item => item.dataset.section));
        assert.ok(views.includes('dashboard') && views.includes(target), 'required role views missing');
        for (const required of ['requests','calendarView','profileView']) assert.ok(views.includes(required), 'missing '+required);
        if (role==='manager'||role==='admin') assert.ok(views.includes('teamView'), 'missing team view');
        for (const view of views) {
          if (view!=='dashboard') {
            const toggle=page.locator('#mobileNavToggle');
            if (await toggle.isVisible() && await toggle.getAttribute('aria-expanded')!=='true') await toggle.click();
            await page.locator('#primarySidebar [data-section="'+view+'"]').click();
            await page.locator('#'+view).waitFor({state:'visible'});
          }
          if(view==='administration')await page.locator('#adminAccounts tbody tr').first().waitFor();
          if(view==='hrView')await page.locator('#hrRows tbody tr').first().waitFor();
          await page.waitForLoadState('networkidle');
          await page.evaluate(async () => { await document.fonts.ready; });
          if (width <= 390 && view === 'dashboard') {
            const header = page.locator('.topbar');
            row.headerHeight = (await header.boundingBox()).height;
            assert.ok(row.headerHeight <= 120, 'mobile controls should fit in two rows');
            const account = header.locator('.account-menu summary');
            await account.press('Enter');
            const logout = header.locator('#logoutButton');
            await logout.waitFor({state:'visible'});
            const box = await logout.boundingBox();
            assert.ok(box.x >= 0 && box.x + box.width <= width, 'logout must stay on screen');
            await account.press('Enter');
          }
          if (id === 'hr-768x1024-dark' && view === 'hrView') {
            const submit = page.locator('#hrForm > .primary[type=submit]');
            await submit.hover();
            await submit.evaluate(el => Promise.all(el.getAnimations().map(a => a.finished)));
            const contrast = await submit.evaluate(async el => {
              const result = await window.axe.run(el, {runOnly:['color-contrast']});
              return el.matches(':hover') && result.passes.some(rule => rule.id === 'color-contrast');
            });
            assert.ok(contrast, 'UX-01: axe must confirm HR submit contrast on hover');
          }
          const screenshot=id+'-'+view+'.png';
          await page.screenshot({path:path.join(output,screenshot),fullPage:true,animations:'disabled'});
          const metrics=await page.evaluate(() => ({
            viewport:document.documentElement.clientWidth,
            scrollWidth:document.documentElement.scrollWidth
          }));
          const a11y=await page.evaluate(async () => {
            const r=await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
            return {violations:r.violations,incomplete:r.incomplete,passes:r.passes.length};
          });
          const selectors=a11y.incomplete.filter(rule=>rule.id==='color-contrast')
            .flatMap(rule=>rule.nodes.map(node=>node.target[0]));
          const contrast=await page.evaluate(measureContrast,selectors);
          row.views.push({view,screenshot,metrics,contrast,overflow:metrics.scrollWidth>metrics.viewport+1,...a11y});
        }
      }, {width,height});
      row.status=row.errors.length||row.views.some(v=>v.overflow||v.violations.length||
        v.contrast.some(item=>item.ratio<4.5))?'findings':'pass';
      assert.equal(row.status,'pass',id+' — sprawdź results.json i zrzuty widoków');
    } catch (error) {
      if(row.status!=='findings')row.errors.push(String(error));
      throw error;
    } finally { fs.writeFileSync(path.join(output,'results.json'),JSON.stringify(results,null,2)); }
  });
}
after(() => {
  const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  fs.writeFileSync(path.join(output,'results.json'),JSON.stringify(results,null,2));
  fs.writeFileSync(path.join(output,'index.html'),'<!doctype html><html lang="en"><meta charset="utf-8"><title>UI audit</title><h1>UI audit evidence</h1><p>Violations, overflow and blocked scenarios fail the job. Review incomplete results in JSON. Coverage: '+results.length+'/48.</p><table border="1"><tr><th>Scenario</th><th>Status</th><th>Evidence</th></tr>'+results.map(r=>'<tr><td>'+esc(r.id)+'</td><td>'+esc(r.status)+'</td><td>'+r.views.map(v=>'<a href="'+esc(v.screenshot)+'">'+esc(v.view)+'</a> ('+v.violations.length+' violations; overflow '+v.overflow+')').join('<br>')+'</td></tr>').join('')+'</table></html>');
});
