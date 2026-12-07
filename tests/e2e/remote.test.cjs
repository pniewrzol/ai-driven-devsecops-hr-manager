// Manual Remote Demo acceptance. No mocked identity, no TLS bypass.
const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');
const origin='https://hr-manager.pn-it-services.eu';
const full=process.env.QA_MODE==='full';
const run='QA-'+Date.now();
let browser, creds;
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

const sessions=new Map();
const roles={'qa.admin':'ADMIN','qa.manager.a':'MANAGER','qa.manager.b':'MANAGER','qa.emp.1':'EMPLOYEE','qa.emp.2':'EMPLOYEE','qa.emp.3':'EMPLOYEE'};
before(async()=>{
  if(process.env.QA_MODE&&!['smoke','full'].includes(process.env.QA_MODE))throw Error('QA_MODE must be smoke or full');
  if(full&&process.env.QA_CONFIRM_WRITES!=='REMOTE_DEMO_ONLY')throw Error('Explicit write confirmation required');
  if(!process.env.QA_CREDENTIALS_FILE)throw Error('QA_CREDENTIALS_FILE required');
  creds=JSON.parse(fs.readFileSync(process.env.QA_CREDENTIALS_FILE,'utf8'));
  if(creds.origin!==origin)throw Error('Unexpected credential origin');
  browser=await chromium.launch({headless:true});
});
after(async()=>{if(browser)await browser.close();});
async function login(name){
  if(sessions.has(name))return sessions.get(name);
  const c=creds.accounts[name];
  assert(c&&c.username===name&&c.email===name+'@example.test'&&c.role===roles[name],'Invalid QA identity');
  const context=await browser.newContext({locale:'pl-PL'});
  const page=await context.newPage();
  page.setDefaultTimeout(30000);
  const session={context,page,token:null,me:null};
  // Keep current bearer only in memory. Never print it or collect traces.
  page.on('request',r=>{if(new URL(r.url()).origin===origin&&r.headers().authorization?.startsWith('Bearer '))session.token=r.headers().authorization;});
  try{
    await page.goto(origin+'/portal');
    await page.locator('#loginSubmit').waitFor();
    await page.waitForFunction(()=>!document.querySelector('#loginSubmit').disabled);
    await page.locator('#loginSubmit').click();
    await page.locator('#username').waitFor();
    const url=new URL(page.url());
    assert(url.origin===origin&&url.pathname.startsWith('/identity/realms/hr/'),'Unexpected login location');
    await page.locator('#username').fill(c.username);
    await page.locator('#password').fill(c.password);
    await page.locator('#kc-login').click();
    await page.locator('#appShell').waitFor({state:'visible'});
    await page.waitForFunction(()=>document.querySelector('#employeeSelect').options.length>0);
    const me=await api(session,'GET','/auth/me',undefined,200);
    assert(me.email===c.email&&me.role===roles[name],'Unexpected HR account');
    session.me=me; sessions.set(name,session);return session;
  }catch{await context.close();throw Error('Login failed for '+name);}
}
async function api(s,method,path,data,status){
  assert(s.token,'No authenticated API session');
  const r=await s.context.request.fetch(origin+path,{method,headers:{Authorization:s.token},...(data===undefined?{}:{data}),maxRedirects:0});
  assert.equal(r.status(),status,method+' '+path+' returned unexpected status');
  return (r.headers()['content-type']||'').includes('json')?r.json():r.body();
}
async function publicStatus(path,status){
  const r=await fetch(origin+path,{redirect:'manual',signal:AbortSignal.timeout(15000)});
  assert.equal(r.status,status,path);return r;
}
test('R01-R07 public TLS, DNS path, portal, favicon and IAM restrictions',async()=>{
  assert.equal((await (await publicStatus('/health',200)).json()).status,'ok');
  await publicStatus('/portal',200);
  await publicStatus('/portal/static/favicon.svg',200);
  await publicStatus('/identity/admin/',403);
  await publicStatus('/identity/realms/master/.well-known/openid-configuration',403);
  const discovery=await (await publicStatus('/identity/realms/hr/.well-known/openid-configuration',200)).json();
  assert.equal(discovery.issuer,origin+'/identity/realms/hr');
  await publicStatus('/auth/me',401);
});
test('R08-R10 all six real QA identities and role navigation',async()=>{
  for(const name of Object.keys(roles)){
    const s=await login(name);
    assert.equal(await s.page.locator('#adminNav').isVisible(),roles[name]==='ADMIN');
    assert.equal(await s.page.locator('#approvalNav').isVisible(),roles[name]!=='EMPLOYEE');
  }
});
test('R12 SSO reload and employee administrative access denial',async()=>{
  const s=await login('qa.emp.1');
  await s.page.reload();
  await s.page.locator('#appShell').waitFor({state:'visible'});
  await s.page.waitForFunction(()=>document.querySelector('#employeeSelect').options.length>0);
  assert.equal((await api(s,'GET','/auth/me',undefined,200)).role,'EMPLOYEE');
  await api(s,'GET','/management/accounts',undefined,403);
});
test('QA team isolation',async()=>{
  const a=await login('qa.manager.a'), b=await login('qa.manager.b');
  const one=await login('qa.emp.1'), two=await login('qa.emp.2'), three=await login('qa.emp.3');
  const x=await api(a,'GET','/employees',undefined,200), y=await api(b,'GET','/employees',undefined,200);
  assert(x.some(e=>e.id===one.me.employee_id)&&x.some(e=>e.id===two.me.employee_id)&&!x.some(e=>e.id===three.me.employee_id));
  assert(y.some(e=>e.id===three.me.employee_id)&&!y.some(e=>e.id===one.me.employee_id));
});
async function freeDays(s,count){
  const used=await api(s,'GET','/leaves?employee_id='+s.me.employee_id,undefined,200);
  const year=new Date().getUTCFullYear()+1;
  const off=await api(s,'GET','/calendar/days-off?year='+year,undefined,200);
  const blocked=new Set(off.map(d=>d.date));const days=[];
  for(let d=new Date(Date.UTC(year,0,1));d.getUTCFullYear()===year;d.setUTCDate(d.getUTCDate()+1)){
    const iso=d.toISOString().slice(0,10);
    if(d.getUTCDay()===0||d.getUTCDay()===6||blocked.has(iso)||used.some(l=>l.status!=='REJECTED'&&l.start_date<=iso&&l.end_date>=iso))continue;
    days.push(iso);if(days.length===count)return days;
  }
  throw Error('No unused QA dates; review QA data before rerun');
}
test('Full: actual UI vacation, conflict, manager decision and cross-team denials',{skip:!full},async()=>{
  const s=await login('qa.emp.1'), other=await login('qa.emp.2'), manager=await login('qa.manager.a'), outsider=await login('qa.manager.b');
  const [day]=await freeDays(s,1);
  const balance=await api(s,'GET','/calendar/balance?employee_id='+s.me.employee_id+'&year='+day.slice(0,4),undefined,200);
  assert(balance.available_days>0,'QA vacation balance exhausted');
  await s.page.locator('[data-section=new]').click();
  await s.page.locator('#leaveForm [name=leave_type]').selectOption('VACATION');
  await s.page.locator('#leaveForm [name=start_date]').fill(day);
  await s.page.locator('#leaveForm [name=end_date]').fill(day);
  await s.page.locator('#leaveForm [name=reason]').fill(run);
  const created=s.page.waitForResponse(r=>r.url()===origin+'/leaves'&&r.request().method()==='POST');
  await s.page.locator('#leaveForm button[type=submit]').click();
  const response=await created;assert.equal(response.status(),201);
  const leave=await response.json();
  assert.equal(leave.employee_id,s.me.employee_id);
  await s.page.locator('#feedback').filter({hasText:'Wniosek został zapisany.'}).waitFor();
  const body={employee_id:s.me.employee_id,leave_type:'VACATION',start_date:day,end_date:day,reason:run};
  await api(s,'POST','/leaves',body,409);
  await api(other,'GET','/leaves/'+leave.id,undefined,404);
  await api(s,'PATCH','/leaves/'+leave.id+'/status',{status:'APPROVED'},403);
  await api(outsider,'PATCH','/leaves/'+leave.id+'/status',{status:'APPROVED'},404);
  const approved=await api(manager,'PATCH','/leaves/'+leave.id+'/status',{status:'APPROVED'},200);
  assert.equal(approved.status,'APPROVED');
  const afterBalance=await api(s,'GET','/calendar/balance?employee_id='+s.me.employee_id+'&year='+day.slice(0,4),undefined,200);
  assert.equal(afterBalance.available_days,balance.available_days-1);
  const pdf=await api(s,'GET','/leaves/'+leave.id+'/document',undefined,200);
  assert.equal(pdf.subarray(0,5).toString(),'%PDF-');
  console.log(run+' leave ID '+leave.id);
});
test('Full: remote work, sick leave, PDF and access denial',{skip:!full},async()=>{
  const s=await login('qa.emp.1'), other=await login('qa.emp.2'), manager=await login('qa.manager.a');
  const [remoteDay,sickDay]=await freeDays(s,2);
  const create=(type,day)=>api(s,'POST','/leaves',{employee_id:s.me.employee_id,leave_type:type,start_date:day,end_date:day,reason:run},201);
  const remote=await create('REMOTE_WORK',remoteDay);
  assert.equal((await api(manager,'PATCH','/leaves/'+remote.id+'/status',{status:'REJECTED'},200)).status,'REJECTED');
  const sick=await create('SICK',sickDay);
  // Minimal fictional PDF fixture, never a real medical document.
  const content=makePdf();
  const upload=await s.context.request.post(origin+'/leaves/'+sick.id+'/attachments',{headers:{Authorization:s.token},multipart:{file:{name:run+'.pdf',mimeType:'application/pdf',buffer:content}},maxRedirects:0});
  assert.equal(upload.status(),201);
  const attachment=await upload.json();
  const got=await api(s,'GET','/attachments/'+attachment.id,undefined,200);
  assert(got.equals(content),'PDF bytes differ');
  await api(other,'GET','/attachments/'+attachment.id,undefined,404);
  await api(manager,'PATCH','/leaves/'+sick.id+'/status',{status:'APPROVED'},200);
  const team=await api(manager,'GET','/team/availability?day='+sickDay,undefined,200);
  assert(team.employees.some(e=>e.employee_id===s.me.employee_id&&e.status==='ABSENT_SICK'));
  console.log(run+' leave IDs '+remote.id+', '+sick.id+' attachment '+attachment.id);
});
test('Full: E08 admin UI regression',{skip:!full},async()=>{
  const s=await login('qa.admin');
  const email=run.toLowerCase()+'@example.test';
  await s.page.locator('[data-section=administration]').click();
  await s.page.locator('#adminAddEmployee').click();
  await s.page.locator('#employeeForm [name=first_name]').fill('QA');
  await s.page.locator('#employeeForm [name=last_name]').fill(run);
  await s.page.locator('#employeeForm [name=email]').fill(email);
  const created=s.page.waitForResponse(r=>r.url()===origin+'/employees'&&r.request().method()==='POST');
  await s.page.locator('#employeeForm button[type=submit]').click();
  const response=await created;assert.equal(response.status(),201);
  await s.page.locator('#feedback').filter({hasText:'Dodano pracownika'}).waitFor();
  await s.page.locator('#adminEmployees').getByText(email,{exact:true}).waitFor();
  console.log(run+' employee ID '+(await response.json()).id);
});
test('R13-R14 actual logout and fresh anonymous API',async()=>{
  const s=await login('qa.emp.1');
  await s.page.locator('#logoutButton').click();
  await s.page.locator('#loginScreen').waitFor({state:'visible'});
  await s.page.reload();
  await s.page.locator('#loginScreen').waitFor({state:'visible'});
  assert.equal((await s.context.request.get(origin+'/auth/me')).status(),401);
});
