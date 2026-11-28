import Keycloak from '/portal/static/keycloak-js-26.2.5/lib/keycloak.js';
import {createLeaveUI} from './leave-ui.js';
import {createAdminUI} from './admin-ui.js';

const $=id=>document.getElementById(id);
const themeStorageKey='hr-leave-manager-theme';
const systemDark=window.matchMedia('(prefers-color-scheme: dark)');
let savedTheme=null;
try{const preferred=window.localStorage.getItem(themeStorageKey);if(preferred==='dark'||preferred==='light')savedTheme=preferred;}catch{}
function applyTheme(){
 const effective=savedTheme||(systemDark.matches?'dark':'light');
 document.documentElement.dataset.theme=effective;
 document.documentElement.style.colorScheme=effective;
 const next=effective==='dark'?'light':'dark';
 document.querySelectorAll('[data-theme-toggle]').forEach(button=>{
   button.setAttribute('aria-label',next==='dark'?'Zmień motyw na ciemny':'Zmień motyw na jasny');
   button.setAttribute('aria-pressed',String(effective==='dark'));
   button.querySelector('[data-theme-icon]').textContent=next==='dark'?'☾':'☀';
   button.querySelector('[data-theme-label]').textContent=next==='dark'?'Tryb ciemny':'Tryb jasny';
 });
}
function toggleTheme(){
 savedTheme=document.documentElement.dataset.theme==='dark'?'light':'dark';
 try{window.localStorage.setItem(themeStorageKey,savedTheme);}catch{}
 applyTheme();
}
document.querySelectorAll('[data-theme-toggle]').forEach(button=>button.addEventListener('click',toggleTheme));
if(systemDark.addEventListener)systemDark.addEventListener('change',()=>{if(!savedTheme)applyTheme();});
applyTheme();

const names={VACATION:'Urlop wypoczynkowy',SICK:'Zwolnienie lekarskie',OTHER:'Inne'};
const states={PENDING:'Oczekujący',APPROVED:'Zaakceptowany',REJECTED:'Odrzucony'};
let account=null,employees=[],leaves=[],currentEmployee='',latestLeaveId=null,identityAuth=null,identityReady=null,sessionGeneration=0,issuer='',clientId='';
const documentUrls=new Set();
function notice(s,error=false){if(!account)return;const el=$('feedback');el.hidden=false;el.textContent=s;el.classList.toggle('error',error);}
function clearPortal(message=''){
 sessionGeneration++;
 account=null;employees=[];leaves=[];currentEmployee='';latestLeaveId=null;
 $('appShell').hidden=true;$('loginScreen').hidden=false;$('loginError').textContent=message;
 $('recentRequests').replaceChildren();$('allRequests').replaceChildren();$('approvalRequests').replaceChildren();$('detailContent').replaceChildren();$('adminEmployees').replaceChildren();$('adminAccounts').replaceChildren();
 for(const id of ['leavePagination','approvalPagination','calendarGrid','calendarDayDetails','calendarBalance','dayOffList','calendarScope','entitlementEmployee'])$(id).replaceChildren();
 $('employeeSelect').replaceChildren();$('countTotal').textContent='0';$('countPending').textContent='0';$('countApproved').textContent='0';
 $('accountBadge').textContent='';$('feedback').textContent='';$('feedback').hidden=true;$('uploadAfter').hidden=true;$('createdLeaveId').textContent='';$('existingPdfLeaveId').textContent='';
 for(const id of ['employeeForm','leaveForm','uploadForm','existingPdfForm','accountForm','managerForm'])$(id).reset();
 for(const id of ['employeeDialog','existingPdfDialog','detailDialog','accountDialog','managerDialog'])if($(id).open)$(id).close();
 for(const url of documentUrls)URL.revokeObjectURL(url);documentUrls.clear();
}
async function clearIdentityTokens(){
 if(!identityAuth)return;
 try{await identityAuth.clearToken();}catch{}finally{
  for(const key of ['token','tokenParsed','refreshToken','refreshTokenParsed','idToken','idTokenParsed','subject','realmAccess','resourceAccess','sessionId'])delete identityAuth[key];
  identityAuth.authenticated=false;
 }
}
async function signOutLocally(message=''){
 clearPortal(message);
 await clearIdentityTokens();
}
async function authorizedFetch(url,options={}){
 const target=new URL(url,window.location.origin);
 if(target.origin!==window.location.origin||target.protocol!==new URL(window.location.origin).protocol||target.username||target.password)throw Error('Invalid API origin');
 if(!identityAuth?.authenticated||!identityAuth.token){if(account)await signOutLocally('Zaloguj się, aby kontynuować.');throw Error('Authentication required');}
 const generation=sessionGeneration;
 try{await identityAuth.updateToken(30);}
 catch{if(generation===sessionGeneration)await signOutLocally('Sesja wygasła. Zaloguj się ponownie.');else await clearIdentityTokens();throw Error('Session refresh failed');}
 if(generation!==sessionGeneration){await clearIdentityTokens();throw Error('Session ended');}
 if(!identityAuth.authenticated||!identityAuth.token){await signOutLocally('Sesja wygasła. Zaloguj się ponownie.');throw Error('Session refresh failed');}
 const headers=new Headers(options.headers||{});headers.set('Authorization',`Bearer ${identityAuth.token}`);
 const response=await fetch(target.href,{...options,headers,credentials:'same-origin',cache:'no-store',redirect:'error'});
 if(generation!==sessionGeneration)throw Error('Session ended');
 if(!response.ok){let data={};try{data=await response.json();}catch{}if(generation!==sessionGeneration)throw Error('Session ended');const message=typeof data.detail==='string'?data.detail:`Błąd HTTP ${response.status}`;if(response.status===401){await signOutLocally('Sesja wygasła. Zaloguj się ponownie.');throw Error('Authentication expired');}if((response.status===403&&message==='No active HR account is linked to this identity')||(response.status===503&&message==='Identity verification is temporarily unavailable'))await signOutLocally(message);throw Error(message);}
 return response;
}
async function api(url,options={}){
 const generation=sessionGeneration;
 const response=await authorizedFetch(url,options);
 if(response.status===204||response.status===205)return null;
 const data=await response.json();
 if(generation!==sessionGeneration)throw Error('Session ended');
 return data;
}
async function openPdf(attachmentId){
 const popup=window.open('about:blank','_blank');
 if(popup)popup.opener=null;
 const generation=sessionGeneration;
 let objectUrl;
 try{
  const response=await authorizedFetch(`/attachments/${attachmentId}`);
  if((response.headers.get('content-type')||'').split(';')[0].trim().toLowerCase()!=='application/pdf')throw Error('Nieprawidłowy dokument PDF.');
  const blob=await response.blob();
  if(await blob.slice(0,5).text()!=='%PDF-')throw Error('Nieprawidłowy dokument PDF.');
  if(generation!==sessionGeneration)throw Error('Session ended');
  objectUrl=URL.createObjectURL(new Blob([blob],{type:'application/pdf'}));documentUrls.add(objectUrl);
  if(popup){popup.location.replace(objectUrl);}
  else{const link=document.createElement('a');link.href=objectUrl;link.download=`leave-${attachmentId}.pdf`;link.click();}
  window.setTimeout(()=>{if(documentUrls.delete(objectUrl))URL.revokeObjectURL(objectUrl);},60_000);
 }catch(error){if(objectUrl&&documentUrls.delete(objectUrl))URL.revokeObjectURL(objectUrl);popup?.close();if(generation===sessionGeneration)notice(error.message,true);}
}
function section(id){document.querySelectorAll('.section').forEach(n=>n.classList.toggle('active',n.id===id));document.querySelectorAll('.nav').forEach(n=>n.classList.toggle('active',n.dataset.section===id));$('feedback').hidden=true;if(id==='calendarView')leaveUI.loadCalendar().catch(e=>notice(e.message,true));if(id==='requests')leaveUI.loadLeavePage().catch(e=>notice(e.message,true));if(id==='approvals')leaveUI.loadApprovalPage().catch(e=>notice(e.message,true));if(id==='administration'&&account?.role==='ADMIN')adminUI.refresh().catch(e=>notice(e.message,true));}
document.querySelectorAll('[data-section]').forEach(n=>n.addEventListener('click',()=>section(n.dataset.section)));
document.querySelectorAll('[data-goto]').forEach(n=>n.addEventListener('click',()=>section(n.dataset.goto)));
const dateText=v=>new Date(`${v}T12:00:00`).toLocaleDateString('pl-PL');
function cell(tr,value){const td=document.createElement('td');td.textContent=value;tr.append(td);return td;}
function button(label,action){const b=document.createElement('button');b.className='linkbtn';b.textContent=label;b.addEventListener('click',action);return b;}
function empty(message){const el=document.createElement('p');el.className='empty';el.textContent=message;return el;}
function employeeName(id){const e=employees.find(x=>x.id===id);return e?`${e.first_name} ${e.last_name}`:`Pracownik #${id}`;}
function detail(leave){const box=$('detailContent');box.replaceChildren();for(const [key,value] of Object.entries({'Numer':`#${leave.id}`,'Pracownik':employeeName(leave.employee_id),'Rodzaj':names[leave.leave_type], 'Okres':`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`,'Liczba dni kalendarzowych':Math.round((new Date(leave.end_date)-new Date(leave.start_date))/86400000)+1,'Status':states[leave.status],'Uwagi':leave.reason||'—'})){const line=document.createElement('p');const bold=document.createElement('strong');bold.textContent=`${key}: `;line.append(bold,document.createTextNode(String(value)));box.append(line);} $('detailDialog').showModal();}
$('closeDetails').addEventListener('click',()=>$('detailDialog').close());
function render(target,rows,approvals=false){const host=$(target);host.replaceChildren();if(!rows.length){host.append(empty(approvals?'Brak wniosków do zatwierdzenia.':'Brak wniosków.'));return;}
 const table=document.createElement('table');table.className='table';const h=document.createElement('tr');(approvals?['Pracownik','Rodzaj','Termin','Status','Decyzja']:['Numer / Pracownik','Rodzaj','Termin','Status','Akcje']).forEach(v=>{const th=document.createElement('th');th.textContent=v;h.append(th);});const thead=document.createElement('thead');thead.append(h);table.append(thead);const body=document.createElement('tbody');
 for(const leave of rows){const tr=document.createElement('tr');cell(tr,approvals?employeeName(leave.employee_id):(account?.role==='EMPLOYEE'?`#${leave.id}`:`#${leave.id} · ${employeeName(leave.employee_id)}`));cell(tr,names[leave.leave_type]||leave.leave_type);cell(tr,`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`);const state=cell(tr,'');const badge=document.createElement('span');badge.className=`pill ${leave.status}`;badge.textContent=states[leave.status];state.append(badge);const actions=cell(tr,'');actions.append(button('Szczegóły',()=>detail(leave)));
 if(approvals){if(leave.status==='PENDING'){actions.append(button('Zatwierdź',()=>decide(leave,'APPROVED')));actions.append(button('Odrzuć',()=>decide(leave,'REJECTED')));}}
 else if(leave.leave_type==='SICK'){for(const a of leave.attachments||[])actions.append(button('Pokaż PDF',()=>openPdf(a.id)));if(leave.status==='PENDING'&&(account.role==='ADMIN'||account.employee_id===leave.employee_id)){actions.append(button('Dodaj PDF',()=>{$('existingPdfLeaveId').textContent=`#${leave.id}`;$('existingPdfForm').dataset.leaveId=String(leave.id);$('existingPdfDialog').showModal();}));}}
 body.append(tr);}table.append(body);host.append(table);
}
const adminUI=createAdminUI({api,notice,employeeName,getEmployees:()=>employees,onChange:()=>refresh()});
const leaveUI=createLeaveUI({
  api,notice,render,
  getAccount:()=>account,
  getEmployees:()=>employees,
  getCurrentEmployee:()=>currentEmployee,
  dateText,
});
async function refresh(){
  employees=await api('/employees');
  const sel=$('employeeSelect'),prior=currentEmployee;
  sel.replaceChildren();
  for(const employee of employees){
    const option=document.createElement('option');option.value=employee.id;
    option.textContent=employeeName(employee.id);sel.append(option);
  }
  currentEmployee=employees.some(e=>String(e.id)===prior)
    ?prior:String(account.employee_id||employees[0]?.id||'');
  sel.value=currentEmployee;
  sel.disabled=account.role==='EMPLOYEE';
  document.querySelectorAll('.team-only').forEach(x=>x.hidden=account.role==='EMPLOYEE');
  leaveUI.setScope();
  const canSubmit=account.role==='ADMIN'||Number(currentEmployee)===account.employee_id;
  $('leaveForm').querySelector('button[type=submit]').disabled=!canSubmit;
  const scope=currentEmployee?'&employee_id='+encodeURIComponent(currentEmployee):'';
  const recent=await api('/leaves/search?page=1&page_size=5&sort_by=id&direction=desc'+scope);
  leaves=recent.items;
  $('countTotal').textContent=recent.total;
  const [pending,approved]=await Promise.all([
     api('/leaves/search?page_size=1&status=PENDING'+scope),
     api('/leaves/search?page_size=1&status=APPROVED'+scope)
  ]);
  $('countPending').textContent=pending.total;
  $('countApproved').textContent=approved.total;
  render('recentRequests',leaves);
  await leaveUI.loadLeavePage();
  if(account.role!=='EMPLOYEE')await leaveUI.loadApprovalPage();
}
async function decide(leave,status){try{await api(`/leaves/${leave.id}/status`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status})});await refresh();notice(`Zmieniono status wniosku #${leave.id}.`);}catch(e){notice(e.message,true);}}
$('employeeSelect').addEventListener('change',async e=>{currentEmployee=e.target.value;try{await refresh();}catch(err){notice(err.message,true);}});
$('addEmployee').addEventListener('click',()=>$('employeeDialog').showModal());$('cancelEmployee').addEventListener('click',()=>$('employeeDialog').close());
$('employeeForm').addEventListener('submit',async e=>{e.preventDefault();try{const employee=await api('/employees',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});$('employeeDialog').close();e.target.reset();currentEmployee=String(employee.id);await refresh();notice('Dodano pracownika. Konto logowania utwórz przez API administratora.');}catch(err){notice(err.message,true);}});
function updateSickPdfField(){const sick=$('leaveForm').elements.leave_type.value==='SICK';$('newSickPdf').hidden=!sick;if(!sick)$('newSickPdfFile').value='';}
$('leaveForm').elements.leave_type.addEventListener('change',updateSickPdfField);
updateSickPdfField();
async function uploadPdf(leaveId,file){if(file.size>5*1024*1024)throw Error('PDF przekracza 5 MiB.');const body=new FormData();body.append('file',file);return api(`/leaves/${leaveId}/attachments`,{method:'POST',body});}
$('cancelExistingPdf').addEventListener('click',()=>$('existingPdfDialog').close());
$('existingPdfForm').addEventListener('submit',async e=>{e.preventDefault();const file=$('existingPdfFile').files[0];const leaveId=Number(e.target.dataset.leaveId);if(!file||!leaveId)return;try{await uploadPdf(leaveId,file);$('existingPdfDialog').close();e.target.reset();await refresh();notice(`Dodano PDF do istniejącego zwolnienia #${leaveId}.`);}catch(err){notice(err.message,true);$('existingPdfDialog').close();}});
$('leaveForm').addEventListener('submit',async e=>{e.preventDefault();const generation=sessionGeneration,form=e.target;const payload=Object.fromEntries(new FormData(form));delete payload.newSickPdfFile;const chosenFile=$('newSickPdfFile').files[0];payload.employee_id=Number(currentEmployee);payload.reason=payload.reason||null;if(!currentEmployee){notice('Brak przypisanego pracownika.',true);return;}if(chosenFile&&chosenFile.size>5*1024*1024){notice('PDF przekracza 5 MiB.',true);return;}try{const result=await api('/leaves',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(generation!==sessionGeneration)return;latestLeaveId=result.id;const sick=result.leave_type==='SICK';let uploadError=null;if(sick&&chosenFile){try{await uploadPdf(result.id,chosenFile);}catch(err){uploadError=err;}}if(generation!==sessionGeneration)return;$('uploadAfter').hidden=!sick||(!uploadError&&Boolean(chosenFile));$('createdLeaveId').textContent=`#${result.id}`;form.reset();updateSickPdfField();await refresh();notice(uploadError?`Wniosek #${result.id} zapisano, ale nie udało się dodać PDF: ${uploadError.message}. Możesz spróbować ponownie poniżej.`:sick?(chosenFile?'Zapisano zwolnienie i PDF.':'Zapisano zwolnienie. PDF można dodać teraz lub później.'):'Wniosek został zapisany.',Boolean(uploadError));}catch(err){notice(err.message,true);}});
$('uploadForm').addEventListener('submit',async e=>{e.preventDefault();if(!latestLeaveId)return;const file=$('uploadFile').files[0];if(!file){notice('Wybierz PDF.',true);return;}try{await uploadPdf(latestLeaveId,file);e.target.reset();await refresh();notice('Zapisano załącznik PDF.');}catch(err){notice(err.message,true);}});
async function loggedIn(data){account=data;$('loginScreen').hidden=true;$('appShell').hidden=false;$('accountBadge').textContent=`${data.email} (${data.role})`;$('approvalNav').hidden=data.role==='EMPLOYEE';$('adminNav').hidden=data.role!=='ADMIN';$('addEmployee').hidden=data.role!=='ADMIN';await refresh();}
async function setupIdentity(){
 const response=await fetch('/auth/config',{credentials:'same-origin',cache:'no-store',redirect:'error'});
 if(!response.ok)throw Error('Nie można pobrać konfiguracji logowania.');
 const config=await response.json();
 let parsed;
 try{parsed=new URL(config.issuer);}catch{throw Error('Nieprawidłowa konfiguracja logowania.');}
 const match=parsed.pathname.match(/^((?:\/[A-Za-z0-9._~-]+)*)\/realms\/([A-Za-z0-9._~-]+)$/);
 if(parsed.origin!==window.location.origin||parsed.username||parsed.password||parsed.search||parsed.hash||parsed.href!==config.issuer||!match||!config.clientId||typeof config.clientId!=='string')throw Error('Nieprawidłowa konfiguracja logowania.');
 issuer=parsed.href;clientId=config.clientId;
 const tokenEndpoint=`${issuer}/protocol/openid-connect/token`;
 const nativeFetch=window.fetch.bind(window);
 window.fetch=(input,options={})=>{
  const target=new URL(typeof input==='string'||input instanceof URL?input:input.url,window.location.origin);
  return nativeFetch(input,target.href===tokenEndpoint?{...options,redirect:'error'}:options);
 };
 identityAuth=new Keycloak({url:`${parsed.origin}${match[1]}`,realm:match[2],clientId});
 const authenticated=await identityAuth.init({flow:'standard',pkceMethod:'S256',checkLoginIframe:false,redirectUri:`${window.location.origin}/portal`});
 $('loginSubmit').disabled=false;
 if(authenticated){try{await loggedIn(await api('/auth/me'));}catch(error){await signOutLocally(error.message);}}
}
identityReady=setupIdentity().catch(async()=>{$('loginSubmit').disabled=true;await signOutLocally('Nie można rozpocząć logowania. Spróbuj ponownie później.');});
$('loginForm').addEventListener('submit',async e=>{
 e.preventDefault();
 try{
  await identityReady;
  if(!identityAuth)throw Error('Nie można rozpocząć logowania.');
  const redirectUri=`${window.location.origin}/portal`,generation=sessionGeneration;
  const url=new URL(await identityAuth.createLoginUrl({redirectUri}));
  if(generation!==sessionGeneration)throw Error('Session ended');
  if(url.origin!==window.location.origin||url.username||url.password||url.hash||`${url.origin}${url.pathname}`!==`${issuer}/protocol/openid-connect/auth`||url.searchParams.getAll('redirect_uri').length!==1||url.searchParams.get('redirect_uri')!==redirectUri||url.searchParams.get('client_id')!==clientId||url.searchParams.get('response_type')!=='code'||url.searchParams.get('code_challenge_method')!=='S256'||!url.searchParams.get('code_challenge')||!url.searchParams.get('state')||['id_token_hint','access_token','refresh_token','id_token'].some(key=>url.searchParams.has(key)))throw Error('Nieprawidłowy adres logowania.');
  window.location.assign(url.href);
 }catch(error){$('loginError').textContent=error.message;}
});
$('logoutButton').addEventListener('click',async()=>{
 const message='Wylogowano lokalnie; wylogowanie z Keycloak nie zostało potwierdzone.';
 let url;
 try{
  url=new URL(`${issuer}/protocol/openid-connect/logout`);
  if(url.origin!==window.location.origin||!clientId)throw Error('Invalid logout endpoint');
  url.searchParams.set('client_id',clientId);
  url.searchParams.set('post_logout_redirect_uri',`${window.location.origin}/portal`);
 }catch{url=null;}
 await signOutLocally(message);
 if(url)try{window.location.assign(url.href);}catch{}
});
