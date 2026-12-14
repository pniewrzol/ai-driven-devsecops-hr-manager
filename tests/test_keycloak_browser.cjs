const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { totp } = require('./support/totp.cjs');

const origin = 'https://hr-test.invalid';
const password = fs.readFileSync('/run/secrets/browser_user_password', 'utf8').trim();

async function enterPassword(page) {
  await page.locator('#username').fill('browser-fictional');
  await page.locator('#password').fill(password);
  await page.locator('#kc-login').click();
}

async function submitOtp(page, code) {
  await page.locator('#otp').fill(code);
  await page.locator('#kc-otp-login-form button[type=submit], #kc-otp-login-form input[type=submit]').click();
}
function makePdf() {
  const content = 'BT /F1 18 Tf 72 720 Td (Fictional document) Tj ET\n';
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    `<< /Length ${Buffer.byteLength(content)} >>\nstream\n${content}endstream`,
  ];
  let result = '%PDF-1.4\n';
  const offsets = [0];
  objects.forEach((object, index) => {
    offsets.push(Buffer.byteLength(result));
    result += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xref = Buffer.byteLength(result);
  result += `xref\n0 ${offsets.length}\n0000000000 65535 f \n`;
  for (const offset of offsets.slice(1)) result += `${String(offset).padStart(10, '0')} 00000 n \n`;
  result += `trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(result);
}
const pdf = makePdf();
let stage = 'starting Chromium';
let browser;
let page;
const responses = [];

async function main() {
  browser = await chromium.launch({ channel: 'chromium', headless: true });
  const context = await browser.newContext();
  const visitedUrls = [];
  context.on('page', target => target.on('framenavigated', frame => visitedUrls.push(frame.url())));
  await context.addInitScript(() => {
    const createObjectURL = URL.createObjectURL.bind(URL);
    URL.createObjectURL = blob => {
      if (blob.type === 'application/pdf') window.__browserSmokePdf = blob;
      return createObjectURL(blob);
    };
  });
  page = await context.newPage();
  const requests = [];
  const tokenResults = [];
  context.on('request', request => requests.push(request));
  context.on('response', response => {
    responses.push(response);
    if (response.status() === 200 && new URL(response.url()).pathname.endsWith('/protocol/openid-connect/token')) tokenResults.push(response.json());
  });

  stage = 'TLS verification';
  if (process.env.BROWSER_CA_PROBE) {
    let rejected = false;
    try { await page.goto(`${origin}/portal`, { timeout: 15000 }); }
    catch (error) {
      rejected = /ERR_CERT_AUTHORITY_INVALID/.test(error.message);
      if (!rejected) console.error(`TLS probe error: ${(error.message.match(/ERR_[A-Z_]+/) || ['unknown'])[0]}`);
    }
    assert(rejected, 'Chromium must reject the untrusted test CA');
    console.log('Chromium rejected the untrusted test CA.');
    return;
  }
  let ready = false;
  for (let attempt = 0; attempt < 60; attempt++) {
    try {
      const response = await page.goto(`${origin}/health`, { timeout: 5000 });
      if (response.status() === 200) { ready = true; break; }
    } catch (error) {
      if (/ERR_CERT_/.test(error.message)) throw new Error('Trusted CA failed TLS verification');
    }
    await page.waitForTimeout(1000);
  }
  assert(ready, 'Application did not become ready');

  stage = 'portal and PKCE redirect';
  await page.goto(`${origin}/portal`);
  await page.locator('#loginSubmit').waitFor({ state: 'visible' });
  await page.waitForFunction(() => !document.querySelector('#loginSubmit').disabled);
  assert.equal(await page.locator('input[type=password]').count(), 0, 'Portal must not collect passwords');
  await page.locator('#loginSubmit').click();
  await page.locator('#username').waitFor();
  const authRequest = requests.find(request => new URL(request.url()).pathname.endsWith('/protocol/openid-connect/auth'));
  assert(authRequest, 'Missing authorization request');
  const auth = new URL(authRequest.url());
  assert.equal(auth.origin, origin);
  assert.equal(auth.searchParams.get('response_type'), 'code');
  assert.equal(auth.searchParams.get('code_challenge_method'), 'S256');
  assert.match(auth.searchParams.get('code_challenge') || '', /^[A-Za-z0-9_-]{43}$/);
  assert.equal(auth.searchParams.get('redirect_uri'), `${origin}/portal`);
  assert.equal(auth.searchParams.get('client_id'), 'hr-portal');
  assert(auth.searchParams.get('state'));
  assert.equal(new URL(page.url()).pathname.startsWith('/identity/'), true);
  await enterPassword(page);

  stage = 'required authenticator enrollment';
  await page.locator('#kc-totp-secret-qr-code').waitFor();
  assert.equal(tokenResults.length, 0, 'Password alone must not issue a portal token');
  await page.goto(`${origin}/portal`);
  await page.locator('#loginSubmit').waitFor();
  assert.equal(await page.locator('#appShell').isVisible(), false, 'Abandoned enrollment must not grant access');
  // The client's minimum ACR also applies when the authorization request asks for a lower level.
  await page.route('**/protocol/openid-connect/auth?**', async route => {
    const url = new URL(route.request().url());
    url.searchParams.set('acr_values', '1');
    await route.continue({ url: url.href });
  }, { times: 1 });
  await page.locator('#loginSubmit').click();
  await enterPassword(page);
  await page.locator('#mode-manual').click();
  const totpSecret = await page.locator('#kc-totp-secret-key').textContent();
  await page.locator('#userLabel').fill('Browser test authenticator');
  const enrolledAt = Date.now();
  await page.locator('#totp').fill(totp(totpSecret, enrolledAt));
  await page.locator('#saveTOTPBtn').click();

  stage = 'authenticated portal and API';
  await page.locator('#appShell').waitFor({ state: 'visible', timeout: 60000 });
  await page.waitForFunction(() => document.querySelector('#employeeSelect').options.length > 0);
  assert.match(await page.locator('#accountBadge').textContent(), /browser@example\.test \(EMPLOYEE\)/);
  const me = responses.find(response => new URL(response.url()).pathname === '/auth/me' && response.status() === 200);
  assert(me && me.status() === 200 && /^Bearer /.test(me.request().headers().authorization || ''), 'Authenticated /auth/me failed');
  const unauth = await page.evaluate(async () => (await fetch('/auth/me')).status);
  assert.equal(unauth, 401, 'API must reject a request without bearer credentials');

  stage = 'responsive portal navigation and UI design';
  assert.equal(await page.locator('#primarySidebar .nav').count(), 9);
  assert.equal(await page.locator('#primarySidebar [data-section=profileView]').isVisible(), true);
  assert.equal(await page.locator('#dashboard').isVisible(), true);
  assert(await page.locator('link[href="/portal/static/redesign.css"]').count() === 1);
  await page.setViewportSize({width: 390, height: 844});
  await page.locator('#mobileNavToggle').waitFor({state: 'visible'});
  assert.equal(await page.locator('#mobileNavToggle').getAttribute('aria-expanded'), 'false');
  await page.locator('#mobileNavToggle').click();
  assert.equal(await page.locator('#mobileNavToggle').getAttribute('aria-expanded'), 'true');
  await page.locator('#primarySidebar [data-section=requests]').click();
  await page.locator('#requests').waitFor({state:'visible'});
  assert.equal(await page.locator('#mobileNavToggle').getAttribute('aria-expanded'), 'false');
  await page.locator('#mobileNavToggle').click();
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('#mobileNavToggle').getAttribute('aria-expanded'), 'false');
  await page.setViewportSize({width: 1280, height: 900});
  await page.locator('#primarySidebar [data-section=dashboard]').click();
  await page.locator('#dashboard').waitFor({state:'visible'});
  assert.equal(await page.locator('#primarySidebar [data-section=dashboard]').getAttribute('aria-current'),'page');

  stage = 'self-service profile with real IAM';
  await page.locator('#primarySidebar [data-section=profileView]').click();
  await page.locator('#profileSave').waitFor({state:'visible'});
  await page.waitForFunction(() => !document.querySelector('#profileSave').disabled);
  assert.equal(await page.locator('#profileLogin').inputValue(), 'browser@example.test');
  assert.equal(await page.locator('#profileLogin').getAttribute('readonly'), '');
  await page.locator('#profilePhone').fill('+48 123 456 789');
  await page.locator('#profileEmail').fill('browser-contact@example.test');
  await page.locator('#profileSave').click();
  await page.locator('#feedback').filter({hasText:'Zapisano dane kontaktowe.'}).waitFor({state:'visible'});
  await page.reload();
  await page.locator('#appShell').waitFor({state:'visible'});
  await page.locator('#primarySidebar [data-section=profileView]').click();
  await page.waitForFunction(() => !document.querySelector('#profileSave').disabled);
  assert.equal(await page.locator('#profilePhone').inputValue(), '+48 123 456 789');
  assert.equal(await page.locator('#profileEmail').inputValue(), 'browser-contact@example.test');
  await page.locator('#profilePhone').fill('');
  await page.locator('#profileEmail').fill('');
  await page.locator('#profileSave').click();
  await page.locator('#feedback').filter({hasText:'Zapisano dane kontaktowe.'}).waitFor({state:'visible'});

  stage = 'SSO continuity after full page reload';
  await page.reload();
  await page.locator('#appShell').waitFor({ state: 'visible', timeout: 45000 });
  await page.waitForFunction(() => document.querySelector('#employeeSelect').options.length > 0);
  assert.equal(await page.locator('#loginScreen').isVisible(), false, 'Reload must not show a new login action');
  assert.match(await page.locator('#accountBadge').textContent(), /browser@example\.test \(EMPLOYEE\)/);
  const meAfterReload = responses.filter(response => new URL(response.url()).pathname === '/auth/me').at(-1);
  assert(meAfterReload && meAfterReload.status() === 200, 'Reload must restore the authenticated HR account');
  assert(/^Bearer /.test(meAfterReload.request().headers().authorization || ''), 'Reloaded API request needs a bearer token');


  stage = 'sick leave and PDF upload';
  await page.locator('[data-section=new]').click();
  await page.locator('#leaveForm [name=leave_type]').selectOption('SICK');
  await page.locator('#leaveForm [name=start_date]').fill('2030-01-02');
  await page.locator('#leaveForm [name=end_date]').fill('2030-01-03');
  await page.locator('#newSickPdfFile').setInputFiles({ name: 'fictional.pdf', mimeType: 'application/pdf', buffer: pdf });
  await page.locator('#leaveForm button[type=submit]').click();
  await page.locator('#feedback').filter({ hasText: 'Zapisano zwolnienie. Dodano 1 PDF.' }).waitFor({ state: 'visible', timeout: 30000 });
  assert(responses.some(response => response.request().method() === 'POST' && /\/leaves\/\d+\/attachments$/.test(new URL(response.url()).pathname) && response.status() === 201 && /^Bearer /.test(response.request().headers().authorization || '')), 'Authenticated PDF upload failed');

  stage = 'authenticated PDF viewing';
  await page.locator('[data-section=requests]').click();
  const popupPromise = page.waitForEvent('popup');
  const pdfResponsePromise = page.waitForResponse(response => /\/attachments\/\d+$/.test(new URL(response.url()).pathname) && response.request().method() === 'GET');
  await page.locator('#allRequests').getByRole('button', { name: 'Pokaż PDF' }).click();
  const popup = await popupPromise;
  const pdfResponse = await pdfResponsePromise;
  assert.equal(pdfResponse.status(), 200);
  assert(/^Bearer /.test(pdfResponse.request().headers().authorization || ''));
  assert.match(pdfResponse.headers()['content-type'], /^application\/pdf/);
  stage = 'PDF popup navigation';
  try { await popup.waitForURL(/^blob:/); }
  catch (error) {
    console.error(`PDF popup closed: ${popup.isClosed()}; PDF blob captured: ${await page.evaluate(() => Boolean(window.__browserSmokePdf))}`);
    console.error(`PDF popup URL scheme: ${new URL(popup.url()).protocol}`);
    console.error(`PDF content length header: ${pdfResponse.headers()['content-length'] || 'absent'}`);
    const feedback = await page.locator('#feedback').textContent();
    if (feedback.includes('Nieprawidłowy dokument PDF')) console.error('Portal rejected the downloaded PDF as invalid.');
    throw error;
  }
  stage = 'PDF blob content';
  const downloadedPdf = Buffer.from(await page.evaluate(async () => Array.from(new Uint8Array(await window.__browserSmokePdf.arrayBuffer()))));
  assert(downloadedPdf.equals(pdf), `Displayed PDF differs from uploaded fixture (received ${downloadedPdf.length} bytes, expected ${pdf.length})`);
  await popup.close();

  stage = 'server-generated request PDF';
  const generatedPopupPromise = page.waitForEvent('popup');
  const generatedResponsePromise = page.waitForResponse(response =>
    /\/leaves\/\d+\/document$/.test(new URL(response.url()).pathname)
    && response.request().method() === 'GET'
  );
  await page.locator('#allRequests').getByRole('button', { name: 'Pobierz wniosek PDF' }).first().click();
  const generatedPopup = await generatedPopupPromise;
  const generatedResponse = await generatedResponsePromise;
  console.log('Generated PDF response:', generatedResponse.status(), generatedResponse.headers()['content-type'] || 'no content type');
  assert.equal(generatedResponse.status(), 200, 'Generated PDF endpoint returned a non-success status');
  assert.match(generatedResponse.headers()['content-type'] || '', /^application\/pdf/, 'Generated document must be PDF');
  assert.equal(generatedResponse.headers()['cache-control'], 'private, no-store');
  assert(/^Bearer /.test(generatedResponse.request().headers().authorization || ''));
  await generatedPopup.waitForURL(/^blob:/);
  const generatedBytes = Buffer.from(await page.evaluate(async () =>
    Array.from(new Uint8Array(await window.__browserSmokePdf.arrayBuffer()))
  ));
  assert.equal(generatedBytes.subarray(0, 5).toString('ascii'), '%PDF-');
  assert(generatedBytes.includes(Buffer.from('%%EOF')));
  await generatedPopup.close();

  stage = 'token refresh';
  await page.waitForTimeout(20000);
  const refreshed = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/protocol/openid-connect/token') && new URLSearchParams(response.request().postData() || '').get('grant_type') === 'refresh_token');
  // The employee dashboard has no user switcher. Refresh via a real protected navigation.
  assert.equal(await page.locator('#employeeSelect').isVisible(), false);
  const profile = page.waitForResponse(response => new URL(response.url()).pathname === '/auth/profile' && response.request().method() === 'GET');
  await page.locator('#primarySidebar [data-section=profileView]').click();
  assert.equal((await refreshed).status(), 200, 'Refresh token exchange failed');
  const profileResponse = await profile;
  assert.equal(profileResponse.status(), 200, 'API request after refresh failed');
  assert(/^Bearer /.test(profileResponse.request().headers().authorization || ''));

  stage = 'Keycloak logout without confirmation, token-free navigation';
  const logoutPost = page.waitForRequest(request =>
    new URL(request.url()).pathname.endsWith('/protocol/openid-connect/logout')
    && request.method() === 'POST'
  );
  await page.locator('.account-menu summary').click();
  await page.locator('#logoutButton').click();
  const logoutRequest = await logoutPost;
  const logoutBody = new URLSearchParams(logoutRequest.postData() || '');
  assert(logoutBody.get('id_token_hint'), 'Logout POST must include ID token in request body');
  assert.equal(logoutBody.get('client_id'), 'hr-portal');
  assert.equal(logoutBody.get('post_logout_redirect_uri'), origin + '/portal');
  assert(!new URL(logoutRequest.url()).search, 'Logout URL must not contain tokens');
  await page.locator('#loginSubmit').waitFor({ state: 'visible', timeout: 30000 });
  assert.equal(await page.locator('#appShell').isVisible(), false);
  assert(!visitedUrls.some(url => new URL(url).pathname.endsWith('/logout-confirm')),
      'Logout must not require a separate confirmation screen');
  stage = 'logout persists across full reload';
  await page.reload();
  await page.locator('#loginSubmit').waitFor({ state: 'visible', timeout: 30000 });
  assert.equal(await page.locator('#appShell').isVisible(), false);

  stage = 'enrolled authenticator challenge';
  await page.locator('#loginSubmit').click();
  await enterPassword(page);
  await page.locator('#otp').waitFor();
  stage = 'incorrect authenticator code rejection';
  await submitOtp(page, '0000000');
  await page.locator('#otp[aria-invalid=true]').waitFor();
  // Keep the rejection cases outside Keycloak's rapid failure interval.
  await page.waitForTimeout(1100);
  stage = 'expired authenticator code rejection';
  await submitOtp(page, totp(totpSecret, Date.now() - 150000));
  await page.locator('#otp[aria-invalid=true]').waitFor();
  stage = 'valid authenticator code acceptance';
  const nextEnrollmentPeriod = (Math.floor(enrolledAt / 30000) + 1) * 30000;
  if (Date.now() < nextEnrollmentPeriod) await page.waitForTimeout(nextEnrollmentPeriod - Date.now() + 500);
  const acceptedCode = totp(totpSecret);
  await submitOtp(page, acceptedCode);
  await page.locator('#appShell').waitFor({ state: 'visible' });

  stage = 'authenticator code replay prevention';
  const replayContext = await browser.newContext();
  try {
    const replayPage = await replayContext.newPage();
    await replayPage.goto(`${origin}/portal`);
    await replayPage.locator('#loginSubmit').click();
    await enterPassword(replayPage);
    await submitOtp(replayPage, acceptedCode);
    await replayPage.locator('#otp[aria-invalid=true]').waitFor();
  } finally {
    await replayContext.close();
  }

  for (const [username, role] of [['browser-manager', 'MANAGER'], ['browser-admin', 'ADMIN']]) {
    stage = role + ' login and MFA enrollment';
    const roleContext = await browser.newContext();
    try {
      const rolePage = await roleContext.newPage();
      await rolePage.goto(`${origin}/portal`);
      await rolePage.locator('#loginSubmit').waitFor({state:'visible'});
      await rolePage.waitForFunction(() => !document.querySelector('#loginSubmit').disabled);
      await rolePage.locator('#loginSubmit').click();
      await rolePage.locator('#username').fill(username);
      await rolePage.locator('#password').fill(password);
      await rolePage.locator('#kc-login').click();
      await rolePage.locator('#mode-manual').click();
      const secret = await rolePage.locator('#kc-totp-secret-key').textContent();
      await rolePage.locator('#userLabel').fill('Role test authenticator');
      await rolePage.locator('#totp').fill(totp(secret));
      await rolePage.locator('#saveTOTPBtn').click();
      await rolePage.locator('#appShell').waitFor({state:'visible', timeout:60000});
      assert.match(await rolePage.locator('#accountBadge').textContent(), new RegExp(role));
      assert.equal(await rolePage.locator('#approvalNav').isVisible(), role === 'MANAGER');
      assert.equal(await rolePage.locator('#teamNav').isVisible(), true);
      assert.equal(await rolePage.locator('#adminNav').isVisible(), role === 'ADMIN');
      await rolePage.locator('[data-section=teamView]').click();
      await rolePage.locator('#teamAvailability').waitFor({state:'visible'});
      if (role === 'MANAGER') {
        await rolePage.locator('[data-section=approvals]').click();
        await rolePage.locator('#approvalRequests').waitFor({state:'visible'});
        stage = 'manager approval';
        const approval = rolePage.locator('#approvalRequests').getByRole('button', {name:'Zatwierdź'}).first();
        await approval.waitFor({state:'visible'});
        const decision = rolePage.waitForResponse(response => /\/leaves\/\d+\/status$/.test(new URL(response.url()).pathname) && response.request().method()==='PATCH');
        await approval.click();
        assert.equal((await decision).status(),200);
      } else {
        stage = 'administrator management';
        await rolePage.locator('[data-section=administration]').click();
        await rolePage.locator('#adminAccounts').waitFor({state:'visible'});
        assert.match(await rolePage.locator('#adminEmployees').textContent(), /Browser/);
      }
      stage = role + ' logout';
      await rolePage.locator('.account-menu summary').click();
      await rolePage.locator('#logoutButton').click();
      await rolePage.locator('#loginSubmit').waitFor({state:'visible',timeout:30000});
      console.log(role + ' passed real Keycloak MFA enrollment, role navigation, workflow, and logout.');
    } finally { await roleContext.close(); }
  }
  stage = 'request security checks';
  let credentialSubmission = false;
  const tokenPayloads = await Promise.all(tokenResults);
  for (const payload of tokenPayloads) {
    const claims = JSON.parse(Buffer.from(payload.access_token.split('.')[1], 'base64url'));
    assert.equal(claims.acr === '2' && claims.azp === 'hr-portal', true, 'Portal access token lacks MFA assurance');
  }
  const tokens = tokenPayloads.flatMap(data => [data.access_token, data.refresh_token, data.id_token].filter(value => typeof value === 'string' && value.length > 0));
  assert(tokens.length >= 3, 'Expected issued tokens for URL leak checks');
  for (const rawUrl of [...visitedUrls, ...requests.map(request => request.url())]) {
    const url = new URL(rawUrl);
    assert(!/(^|\.)(google|googleapis|gstatic|googleusercontent|google-analytics|googleadservices|doubleclick)\./i.test(url.hostname), 'Unexpected Google request');
    const parameters = new URLSearchParams(`${url.search.slice(1)}&${url.hash.slice(1)}`);
    for (const name of ['access_token', 'refresh_token', 'id_token', 'id_token_hint']) assert(!parameters.has(name), 'Token appeared in a URL');
    assert(!rawUrl.includes(password) && !rawUrl.includes(encodeURIComponent(password)), 'Password appeared in a URL');
    for (const token of tokens) assert(!rawUrl.includes(token) && !rawUrl.includes(encodeURIComponent(token)), 'Token appeared in a URL');
  }
  for (const request of requests) {
    const url = new URL(request.url());
    if (new URLSearchParams(request.postData() || '').get('password') === password) {
      credentialSubmission = true;
      assert.equal(url.origin, origin);
      assert(url.pathname.startsWith('/identity/'), 'Credentials sent outside Keycloak');
    }
  }
  assert(credentialSubmission, 'Keycloak credential submission was not observed');
  console.log('Chromium passed TLS, PKCE, MFA enrollment and challenges, API auth, PDF, refresh, logout, and URL checks.');
}

main().catch(async error => {
  console.error(`Browser smoke failed during ${stage}: ${error.name}`);
  if (page && !process.env.BROWSER_CA_PROBE) {
    for (const response of responses) {
      const path = new URL(response.url()).pathname;
      const route = path === '/auth/me' ? 'auth/me' : path.endsWith('/protocol/openid-connect/token') ? 'token endpoint' : null;
      if (route) console.error(`HTTP ${response.status()} ${route}`);
    }
    const message = await page.locator('#loginError:visible, #input-error:visible, #input-error-otp:visible, .alert-error:visible').first().textContent({ timeout: 1000 }).catch(() => '');
    if (message.includes('No active HR account is linked to this identity')) console.error('No active HR account is linked to this identity.');
  }
  process.exitCode = 1;
}).finally(async () => { if (browser) await browser.close(); });
