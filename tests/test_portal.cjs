const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {createHash, webcrypto} = require('node:crypto');
const {pathToFileURL} = require('node:url');

function portal(settings = {}) {
  const elements = new Map();
  const requests = [];
  const revoked = [];
  const timers = [];
  const popups = [];
  const navigations = [];
  const blobs = [];
  const submissions = [];
  let auth;
  let tokenNumber = 0;
  const flags = {};
  class ElementField { constructor(){this.value='';this.classList={toggle() {}};} addEventListener(){} setCustomValidity(){} setAttribute(){} removeAttribute(){} reportValidity(){} }
  class Element {
    constructor(id) {
      this.id = id;
      this.children = [];
      this.listeners = {};
      this.dataset = {};
      this.hidden = false;
      this.textContent = '';
      this.value = '';
      this.files = [];
      this.open = false;
      this.style = {setProperty(name, value) { this[name] = value; }};
      this.classList = {toggle() {},add() {},remove() {}};
      this.elements = {leave_type: {value: 'VACATION', addEventListener() {}},start_date:new ElementField(),end_date:new ElementField()};
    }
    addEventListener(type, fn) { this.listeners[type] = fn; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; }
    querySelector() { return new Element(); }
    setCustomValidity() {} setAttribute() {} removeAttribute() {} reportValidity() {}
    reset() { this.resetCalled = true; }
    showModal() { this.open = true; }
    close() { this.open = false; }
    click() { this.clicked = true; }
    submit() { const target = new URL(this.action); const formParams = Object.fromEntries(this.children.map(child => [child.name, child.value])); submissions.push({url: target.href, method: this.method, params: formParams}); navigations.push(target.href); }
    async trigger(type) { return this.listeners[type]({preventDefault() {}, target: this}); }
  }
  const document = {
    documentElement: {dataset: {}, style: {}},
    body: {append() {}},
    getElementById(id) { if (!elements.has(id)) elements.set(id, new Element(id)); return elements.get(id); },
    createElement() { return new Element(); },
    createTextNode(value) { return value; },
    querySelectorAll() { return []; },
  };
  document.getElementById('detailContent');
  const URLMock = class extends URL {};
  URLMock.createObjectURL = blob => { blobs.push(blob); return 'blob:isolated-pdf'; };
  URLMock.revokeObjectURL = url => revoked.push(url);
  const window = {
    location: {origin: 'https://hr.example.test', assign(url) { if (flags.failNavigation) throw Error('navigation failed'); navigations.push(url); }},
    open() { const popup = {location: {replace(url) { popup.url = url; }}, close() { popup.closed = true; }}; popups.push(popup); return popup; },
    setTimeout(fn) { timers.push(fn); },
    setInterval(fn) { this.notificationPoll=fn; return 1; },
    clearInterval() { this.notificationPoll=null; },
    matchMedia() { return {matches: false, addEventListener() {}}; },
    localStorage: {getItem() {return null;}, setItem() {}},
    confirm() {return true;},
  };
  class FormDataMock {
    constructor(form) { this.form = form; }
    *[Symbol.iterator]() { yield ['leave_type', 'SICK']; yield ['reason', '']; }
    append() {}
  }
  const fakeFetch = async (url, options = {}) => {
    const path = new URL(url, window.location.origin).pathname;
    requests.push({path, options});
    let data = {};
    let status = 200;
    if (flags.redirect && path === flags.redirect && options.redirect === 'error') throw Error('redirect rejected');
    if (path === '/auth/config') data = settings.config || {issuer: 'https://hr.example.test/realms/hr', clientId: 'hr-portal'};
    else if (path === '/auth/me') { status = flags.denyAccount ? 403 : 200; data = flags.denyAccount ? {detail: 'Not linked'} : {id: 1, email: 'alice@example.test', role: 'EMPLOYEE', employee_id: 1}; }
    else if (path === '/employees') data = [{id: 1, first_name: 'Alice', last_name: 'Example'}];
    else if (path === '/leaves') data = options.method === 'POST' ? {id: 42, leave_type: 'SICK'} : [];
    else if (path === '/leaves/search') data = {items: [], total: 0, page: 1, pages: 0, page_size: 20};
    else if (path === '/leaves/42/attachments' && flags.waitUpload) { await flags.waitUpload; status = 500; }
    else if (path === '/attachments/7') { status = flags.denyPdf ? 403 : 200; data = {detail: 'Forbidden'}; }
    if (path === flags.unauthorized) { status = 401; data = {detail: 'Expired'}; }
    if (path === flags.disabled) { status = 403; data = {detail: 'No active HR account is linked to this identity'}; }
    if (path === flags.unavailable) { status = 503; data = {detail: 'Identity verification is temporarily unavailable'}; }
    return {ok: status >= 200 && status < 300, status, headers: new Headers({'Content-Type': flags.badType ? 'text/html' : 'application/pdf'}), json: async () => data, blob: async () => { if (flags.waitBlob) await flags.waitBlob; return new Blob([flags.badPdf ? '<html>' : '%PDF-test']); }};
  };
  window.fetch = fakeFetch;
  class Keycloak {
    constructor(config) { this.config = config; auth = this; }
    async init(options) { this.options = options; if (settings.failInit) throw Error('callback error'); if (settings.authenticated) { this.authenticated = true; this.token = 'initial'; this.refreshToken = 'refresh-secret'; this.idToken = 'id-secret'; } return !!settings.authenticated; }
    async createLoginUrl(options) { this.loginOptions = options; return settings.loginUrl || `https://hr.example.test/realms/hr/protocol/openid-connect/auth?redirect_uri=${encodeURIComponent(options.redirectUri)}&client_id=hr-portal&response_type=code&state=state&code_challenge_method=S256&code_challenge=challenge`; }
    async updateToken(minValidity) { this.lastValidity = minValidity; if (flags.waitRefresh) await flags.waitRefresh; if (flags.failRefresh) throw Error('expired'); this.authenticated = true; this.refreshToken = 'refresh-secret'; this.idToken = 'id-secret'; this.token = `token-${++tokenNumber}`; }
    async clearToken() { if (flags.failClear) throw Error('clear failed'); this.authenticated = false; delete this.token; delete this.refreshToken; delete this.idToken; }
  }
  const context = vm.createContext({
    document, window, URL: URLMock, Headers, Blob, FormData: FormDataMock, Keycloak,
    createLeaveUI: () => ({setScope() {}, async loadLeavePage() {}, async loadApprovalPage() {}, async loadCalendar() {}}),
    createAdminUI: () => ({async refresh() {}}),
    createTeamUI: () => ({async load() {},reset() {}}),
  });
  Object.defineProperty(context, 'fetch', {get: () => window.fetch});
  const source = fs.readFileSync('app/web/app.js', 'utf8').replace(/^import[\s\S]*?;\s*/gm, '');
  vm.runInContext(`${source}\nglobalThis.hooks={identityReady,api,authorizedFetch,openPdf};`, context);
  return {
    elements, requests, revoked, timers, popups, navigations, submissions, blobs, flags, window, hooks: context.hooks,
    get auth() { return auth; },
  };
}

async function login(p) {
  await p.hooks.identityReady;
}

test('login uses authorization code PKCE and the exact portal redirect', async () => {
  const p = portal();
  await login(p);
  assert.equal(p.auth.config.url, 'https://hr.example.test');
  assert.equal(p.auth.config.realm, 'hr');
  assert.equal(p.auth.config.clientId, 'hr-portal');
  assert.equal(p.auth.options.flow, 'standard');
  assert.equal(p.auth.options.pkceMethod, 'S256');
  assert.equal(p.auth.options.checkLoginIframe, false);
  assert.equal(p.auth.options.onLoad, 'check-sso');
  assert.equal(p.elements.get('authLoading').hidden, true);
  assert.equal(p.elements.get('loginScreen').hidden, false);
  assert.equal(p.auth.options.redirectUri, 'https://hr.example.test/portal');
  await p.elements.get('loginForm').trigger('submit');
  assert.equal(p.auth.loginOptions.redirectUri, 'https://hr.example.test/portal');
  assert.equal(new URL(p.navigations[0]).searchParams.get('redirect_uri'), 'https://hr.example.test/portal');
  const html = fs.readFileSync('app/web/index.html', 'utf8');
  assert.doesNotMatch(html, /type="password"|firebase|gstatic|https:\/\//i);
});

test('issuer behind the deployed identity prefix uses the matching token endpoint', async () => {
  const issuer = 'https://hr.example.test/identity/realms/hr';
  const p = portal({config: {issuer, clientId: 'hr-portal'}, loginUrl: `${issuer}/protocol/openid-connect/auth?redirect_uri=https%3A%2F%2Fhr.example.test%2Fportal&client_id=hr-portal&response_type=code&state=state&code_challenge_method=S256&code_challenge=challenge`});
  await login(p);
  assert.equal(p.auth.config.url, 'https://hr.example.test/identity');
  await p.elements.get('loginForm').trigger('submit');
  assert.equal(new URL(p.navigations[0]).pathname, '/identity/realms/hr/protocol/openid-connect/auth');
  await p.window.fetch(`${issuer}/protocol/openid-connect/token`, {method: 'POST'});
  assert.equal(p.requests.at(-1).options.redirect, 'error');
});

test('callback loads account and refreshes access token before every protected call', async () => {
  const p = portal({authenticated: true});
  await login(p);
  assert.equal(p.elements.get('appShell').hidden, false);
  assert.equal(p.elements.get('authLoading').hidden, true);
  assert.equal(p.elements.get('loginScreen').hidden, true);
  const calls = p.requests.filter(r => r.path !== '/auth/config');
  assert.equal(calls.length, 5);
  assert.equal(calls[0].options.headers.get('authorization'),'Bearer token-1');
  assert.ok(calls.every(r => /^Bearer token-[0-9]+$/.test(r.options.headers.get('authorization'))));
  await p.hooks.api('/leaves', {method: 'POST', body: '{}'});
  assert.equal(p.requests.at(-1).options.headers.get('authorization'), 'Bearer token-6');
  assert.equal(p.auth.lastValidity, 30);
  assert.equal(p.requests.at(-1).options.cache, 'no-store');
  assert.equal(p.requests.at(-1).options.redirect, 'error');
  await assert.rejects(p.hooks.api('https://elsewhere.example.test/steal'), /Invalid API origin/);
  p.flags.redirect = '/leaves';
  await assert.rejects(p.hooks.api('/leaves'), error => error.cause.message === 'redirect rejected' && /Sprawdź połączenie/.test(error.message));
  p.flags.redirect = '/realms/hr/protocol/openid-connect/token';
  await assert.rejects(p.window.fetch('https://hr.example.test/realms/hr/protocol/openid-connect/token', {method: 'POST', body: 'secret'}), /redirect rejected/);
});

test('rejects invalid provider and login redirects and handles callback errors', async () => {
  for (const issuer of ['https://evil.test/realms/hr', 'https://hr.example.test/realms/hr?bad=1', 'https://user@hr.example.test/realms/hr']) {
    const p = portal({config: {issuer, clientId: 'hr-portal'}});
    await login(p);
    assert.equal(p.auth, undefined);
    assert.equal(p.elements.get('loginSubmit').disabled, true);
  }
  for (const loginUrl of ['https://evil.test/auth?redirect_uri=https://hr.example.test/portal', 'https://hr.example.test/realms/hr/protocol/openid-connect/auth?redirect_uri=https://evil.test', 'https://hr.example.test/realms/hr/protocol/openid-connect/auth?redirect_uri=https://hr.example.test/portal&id_token=secret']) {
    const p = portal({loginUrl});
    await login(p);
    await p.elements.get('loginForm').trigger('submit');
    assert.equal(p.navigations.length, 0);
  }
  const p = portal({failInit: true});
  await login(p);
  assert.equal(p.elements.get('appShell').hidden, true);
  assert.equal(p.elements.get('loginSubmit').disabled, true);
  assert.equal(p.elements.get('authLoading').hidden, true);
});

test('denied account leaves no HR data or tokens', async () => {
  const p = portal({authenticated: true});
  p.flags.denyAccount = true;
  await login(p);
  assert.equal(p.auth.token, undefined);
  assert.equal(p.elements.get('appShell').hidden, true);
  assert.equal(p.elements.get('loginError').textContent, 'Nie masz uprawnień do tej operacji.');
});

test('PDF requires authorization and safe content and releases object URLs', async () => {
  const p = portal({authenticated: true});
  await login(p);
  await p.hooks.openPdf(7);
  assert.equal(p.requests.at(-1).path, '/attachments/7');
  assert.match(p.requests.at(-1).options.headers.get('authorization'), /^Bearer token-/);
  assert.equal(p.popups[0].opener, null);
  assert.equal(p.popups[0].url, 'blob:isolated-pdf');
  assert.equal(p.blobs[0].type, 'application/pdf');
  p.timers[0]();
  assert.deepEqual(p.revoked, ['blob:isolated-pdf']);
  for (const flag of ['denyPdf', 'badType', 'badPdf']) {
    p.flags[flag] = true;
    await p.hooks.openPdf(7);
    assert.equal(p.popups.at(-1).closed, true);
    p.flags[flag] = false;
  }
  assert.equal(p.blobs.length, 1);
});

test('refresh failure clears tokens and HR data', async () => {
  const p = portal({authenticated: true});
  await login(p);
  p.elements.get('detailContent').append('sensitive HR information');
  p.flags.failRefresh = true;
  await assert.rejects(p.hooks.api('/employees'), /Session refresh failed/);
  assert.equal(p.auth.token, undefined);
  assert.equal(p.auth.refreshToken, undefined);
  assert.equal(p.auth.idToken, undefined);
  assert.equal(p.elements.get('detailContent').children.length, 0);
  assert.equal(p.elements.get('appShell').hidden, true);
});

test('API authentication rejection clears the session', async () => {
  const p = portal({authenticated: true});
  await login(p);
  p.flags.unauthorized = '/leaves';
  await assert.rejects(p.hooks.api('/leaves'), /Sesja wygasła\. Zaloguj się ponownie\./);
  assert.equal(p.auth.token, undefined);
  assert.equal(p.auth.idToken, undefined);
  assert.equal(p.auth.refreshToken, undefined);
  assert.equal(p.elements.get('loginError').textContent, 'Sesja wygasła. Zaloguj się ponownie.');
  assert.equal(p.elements.get('appShell').hidden, true);
});

test('local account disabling or identity verification outage clears HR data and PDFs', async () => {
  for (const flag of ['disabled', 'unavailable']) {
    const p = portal({authenticated: true});
    await login(p);
    await p.hooks.openPdf(7);
    p.elements.get('detailContent').append('sensitive HR information');
    p.flags[flag] = '/leaves';
    await assert.rejects(p.hooks.api('/leaves'));
    assert.equal(p.auth.token, undefined);
    assert.equal(p.elements.get('appShell').hidden, true);
    assert.equal(p.elements.get('detailContent').children.length, 0);
    assert.deepEqual(p.revoked, ['blob:isolated-pdf']);
  }
});

test('logout clears state and posts ID token in request body, never in the URL', async () => {
  const p = portal({authenticated:true});
  await login(p);
  await p.hooks.openPdf(7);
  p.elements.get('detailContent').append('sensitive HR information');
  await p.elements.get('logoutButton').trigger('click');
  assert.equal(p.auth.token, undefined);
  assert.equal(p.auth.idToken, undefined);
  assert.equal(p.auth.refreshToken, undefined);
  assert.equal(p.elements.get('detailContent').children.length, 0);
  assert.equal(p.elements.get('appShell').hidden, true);
  assert.deepEqual(p.revoked, ['blob:isolated-pdf']);
  assert.equal(p.submissions.length,1);
  const post=p.submissions[0];
  assert.equal(new URL(post.url).pathname, '/realms/hr/protocol/openid-connect/logout');
  assert.equal(post.method,'POST');
  assert.deepEqual({...post.params}, {
    client_id:'hr-portal',
    post_logout_redirect_uri:'https://hr.example.test/portal',
    id_token_hint:'id-secret',
  });
  assert.equal(new URL(post.url).search,'');
  assert.doesNotMatch(post.url,/id-secret|refresh-secret|token-/);
  assert.match(p.elements.get('loginError').textContent,/nie zostało potwierdzone/);
});

test('missing ID token uses token-free logout URL fallback', async()=>{
 const p=portal({authenticated:true});await login(p);
 delete p.auth.idToken;
 await p.elements.get('logoutButton').trigger('click');
 assert.equal(p.submissions.length,0);
 const url=new URL(p.navigations[0]);
 assert.equal(url.searchParams.get('client_id'),'hr-portal');
 assert.equal(url.searchParams.get('post_logout_redirect_uri'),'https://hr.example.test/portal');
 assert.equal(url.searchParams.has('id_token_hint'),false);
});

test('late refresh and PDF responses cannot restore a logged-out session', async () => {
  const p = portal({authenticated: true});
  await login(p);
  let releaseRefresh;
  p.flags.waitRefresh = new Promise(resolve => { releaseRefresh = resolve; });
  const pending = p.hooks.api('/employees');
  await p.elements.get('logoutButton').trigger('click');
  releaseRefresh();
  await assert.rejects(pending, /Session ended/);
  assert.equal(p.auth.token, undefined);
  assert.equal(p.auth.refreshToken, undefined);
  assert.equal(p.auth.idToken, undefined);

  const q = portal({authenticated: true});
  await login(q);
  let releaseBlob;
  q.flags.waitBlob = new Promise(resolve => { releaseBlob = resolve; });
  const pdf = q.hooks.openPdf(7);
  while (!q.requests.some(r => r.path === '/attachments/7')) await new Promise(resolve => setImmediate(resolve));
  await q.elements.get('logoutButton').trigger('click');
  releaseBlob();
  await pdf;
  assert.equal(q.blobs.length, 0);
  assert.equal(q.popups[0].closed, true);
});

test('a late PDF upload failure cannot restore cleared leave details', async () => {
  const p = portal({authenticated: true});
  await login(p);
  p.elements.get('newSickPdfFile').files = [{size: 10}];
  let releaseUpload;
  p.flags.waitUpload = new Promise(resolve => { releaseUpload = resolve; });
  const submission = p.elements.get('leaveForm').trigger('submit');
  while (!p.requests.some(r => r.path === '/leaves/42/attachments')) await new Promise(resolve => setImmediate(resolve));
  await p.elements.get('logoutButton').trigger('click');
  releaseUpload();
  await submission;
  assert.equal(p.elements.get('uploadAfter').hidden, true);
  assert.equal(p.elements.get('createdLeaveId').textContent, '');
  assert.equal(p.elements.get('feedback').hidden, true);
  assert.match(p.elements.get('loginError').textContent, /nie zostało potwierdzone/);
});

test('vendored adapter performs PKCE callback and refresh with transient state', async () => {
  const {default: Keycloak} = await import(pathToFileURL(`${process.cwd()}/app/web/keycloak-js-26.2.5/lib/keycloak.js`));
  const keys = ['window', 'location', 'localStorage', 'fetch', 'crypto', 'isSecureContext'];
  const originals = Object.fromEntries(keys.map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  const storage = {
    setItem(key, value) { this[key] = String(value); },
    getItem(key) { return this[key] ?? null; },
    removeItem(key) { delete this[key]; },
  };
  const location = {href: 'https://hr.example.test/portal'};
  const calls = [];
  let nonce;
  const jwt = claims => `e30.${Buffer.from(JSON.stringify(claims)).toString('base64url')}.signature`;
  try {
    Object.defineProperty(globalThis, 'crypto', {value: webcrypto, configurable: true});
    Object.assign(globalThis, {
      isSecureContext: true, location, localStorage: storage,
      window: {location, history: {state: null, replaceState(_state, _title, url) { location.href = url; }}},
      fetch: async (url, options) => {
        calls.push({url, options});
        const now = Math.floor(Date.now() / 1000);
        const access = jwt({sub: 'alice', iat: now, exp: now + 300});
        return {ok: true, json: async () => ({access_token: access, refresh_token: jwt({sub: 'alice'}), id_token: jwt({nonce}), token_type: 'Bearer'})};
      },
    });
    const config = {url: 'https://hr.example.test', realm: 'hr', clientId: 'hr-portal'};
    const options = {flow: 'standard', pkceMethod: 'S256', checkLoginIframe: false, redirectUri: location.href};
    const first = new Keycloak(config);
    assert.equal(await first.init(options), false);
    const authorize = new URL(await first.createLoginUrl({redirectUri: options.redirectUri}));
    assert.equal(authorize.searchParams.get('response_type'), 'code');
    assert.equal(authorize.searchParams.get('code_challenge_method'), 'S256');
    assert.equal(authorize.searchParams.get('redirect_uri'), options.redirectUri);
    const state = authorize.searchParams.get('state');
    const transient = JSON.parse(storage.getItem(`kc-callback-${state}`));
    nonce = transient.nonce;
    assert.equal(authorize.searchParams.get('nonce'), nonce);
    assert.equal(authorize.searchParams.get('code_challenge'), createHash('sha256').update(transient.pkceCodeVerifier).digest('base64url'));
    assert.doesNotMatch(JSON.stringify(storage), /access_token|refresh_token|id_token/);
    location.href = `${options.redirectUri}#code=authorization-code&state=${state}`;
    const callback = new Keycloak(config);
    assert.equal(await callback.init(options), true);
    assert.equal(location.href, options.redirectUri);
    assert.equal(storage.getItem(`kc-callback-${state}`), null);
    assert.equal(calls[0].url, 'https://hr.example.test/realms/hr/protocol/openid-connect/token');
    assert.equal(calls[0].options.body.get('code_verifier'), transient.pkceCodeVerifier);
    assert.equal(calls[0].options.body.get('redirect_uri'), options.redirectUri);
    await callback.updateToken(-1);
    assert.equal(calls[1].options.body.get('grant_type'), 'refresh_token');
    assert.equal(calls[1].options.body.get('refresh_token'), callback.refreshToken);
    await callback.clearToken();
    assert.equal(callback.token, undefined);
    assert.equal(callback.refreshToken, undefined);
    assert.equal(callback.idToken, undefined);
    location.href = `${options.redirectUri}#code=bad&state=unknown`;
    assert.equal(await new Keycloak(config).init(options), false);
    assert.equal(calls.length, 2);
  } finally {
    for (const key of keys) {
      if (originals[key]) Object.defineProperty(globalThis, key, originals[key]);
      else delete globalThis[key];
    }
  }
});