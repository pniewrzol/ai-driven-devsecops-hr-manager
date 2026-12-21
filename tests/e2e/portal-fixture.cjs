// Real portal + API + disposable SQLite; the identity provider is intentionally simulated.
const { before, after } = require('node:test');
const assert = require('node:assert/strict');
const { chromium, firefox, webkit } = require('playwright');
const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const net = require('node:net');

let server, browser, base, temporary;
const adapter = `export default class Keycloak {
  constructor(){this.token=sessionStorage.getItem('e2e-role');this.authenticated=!!this.token;}
  async init(){return !!this.token;} async updateToken(){return false;}
  clearToken(){this.token=null;}
}`;

before(async () => {
  const socket = net.createServer();
  await new Promise(resolve => socket.listen(0, '127.0.0.1', resolve));
  const port = socket.address().port;
  await new Promise(resolve => socket.close(resolve));
  base = `http://127.0.0.1:${port}`;
  temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'hr-e2e-'));
  server = spawn(process.env.E2E_PYTHON || 'python', [path.join(__dirname, 'server.py')], {
    env: { ...process.env, HR_E2E_DISPOSABLE: '1', E2E_TMP: temporary, E2E_PORT: String(port) }, stdio: ['ignore', 'ignore', 'pipe']
  });
  let errors = ''; server.stderr.on('data', data => { errors += data; });
  let ready = false;
  for (let i=0; i<100; i++) {
    if (server.exitCode !== null) throw Error(`Test server exited: ${errors}`);
    try { if ((await fetch(base + '/health')).ok) { ready = true; break; } } catch {}
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  if (!ready) throw Error(`Test server did not start: ${errors}`);
  const engine = process.env.E2E_BROWSER || 'chromium';
  if (engine === 'firefox' || engine === 'webkit') {
    browser = await (engine === 'webkit' ? webkit : firefox).launch({
      headless:true,
      // Exercise the same native PDF viewer as the remote Firefox QA project.
      ...(engine === 'firefox' ? {firefoxUserPrefs:{'pdfjs.disabled':false}} : {}),
    });
  } else if (engine === 'chromium') {
    browser = await chromium.launch({headless:true, ...(process.env.E2E_BROWSER_PATH ? {executablePath: process.env.E2E_BROWSER_PATH} : {channel:'chromium'})});
  } else {
    throw Error('Unsupported E2E_BROWSER');
  }
  console.log('Browser:', engine, browser.version());
});
after(async () => {
  if (browser) await browser.close();
  if (server && server.exitCode === null) {
    const exited = new Promise(resolve => server.once('exit', resolve));
    if (process.platform === 'win32') spawnSync('taskkill', ['/pid', String(server.pid), '/T', '/F']);
    else server.kill();
    await exited;
  }
  if (temporary) await fs.promises.rm(temporary, {recursive:true, force:true, maxRetries:10, retryDelay:200});
});

async function open(role, viewport = {width:1280, height:900}) {
  const context = await browser.newContext({ viewport, locale: 'pl-PL', timezoneId:'Europe/Warsaw', colorScheme:'light' });
  await context.route('**/portal/static/keycloak-js-26.2.5/lib/keycloak.js', route => route.fulfill({status:200, contentType:'text/javascript', body:adapter}));
  if (role) await context.addInitScript(role => sessionStorage.setItem('e2e-role', role), role);
  await context.addInitScript(() => {
    const original = URL.createObjectURL.bind(URL);
    URL.createObjectURL = blob => {
      const url = original(blob);
      if (blob instanceof Blob && blob.type === 'application/pdf') {
        window.__qaDisplayedPdf = blob;
        window.__qaDisplayedPdfUrl = url;
      }
      return url;
    };
  });
  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  await page.goto(base + '/portal');
  await page.locator(role ? '#appShell' : '#loginScreen').waitFor({state:'visible'});
  if (role) await page.waitForFunction(() => document.querySelector('#employeeSelect').options.length > 0);
  return {context, page};
}
async function withPage(role, action, viewport) {
  const {context, page} = await open(role, viewport);
  try { await action(page); } finally { await context.close(); }
}
async function navigate(page, section) { await page.locator(`#primarySidebar [data-section="${section}"]`).click(); await page.locator('#'+section).waitFor({state:'visible'}); }
async function seedLeave(page, start_date, end_date) {
  const headers={Authorization:'Bearer employee'};
  const me=await page.request.get(base+'/auth/me',{headers}); assert.equal(me.status(),200);
  const response=await page.request.post(base+'/leaves',{headers,data:{employee_id:(await me.json()).employee_id,leave_type:'VACATION',start_date,end_date}});
  assert.equal(response.status(),201); return response.json();
}
async function dates(page, from, to) { await page.locator('#leaveForm [name=start_date]').fill(from); await page.locator('#leaveForm [name=end_date]').fill(to); }

function getBase() {
  if (!base) throw new Error('Disposable test server is not initialized');
  return base;
}

module.exports = { open, withPage, navigate, seedLeave, dates, getBase };
