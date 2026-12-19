import Keycloak from '/portal/static/keycloak-js-26.2.5/lib/keycloak.js';
import {createLeaveUI} from './leave-ui.js';
import {createAdminUI} from './admin-ui.js';
import {createTeamUI} from './team-ui.js';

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
   button.querySelector('[data-theme-icon] use').setAttribute('href',next==='dark'?'#ico-moon':'#ico-sun');
   button.title=button.getAttribute('aria-label');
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

const names={VACATION:'Urlop wypoczynkowy',SICK:'Zwolnienie lekarskie',OTHER:'Inne',REMOTE_WORK:'Praca zdalna'};
const states={PENDING:'Oczekujący',APPROVED:'Zaakceptowany',REJECTED:'Odrzucony',CANCELLED:'Anulowany',CANCEL_REQUESTED:'Prośba o cofnięcie'};
let notificationTimer=null,notificationEpoch=0,notificationCursor=null,notificationThrough=null,notificationBusy=false;
let iamTarget=null,iamRequest=0,iamBusy=false;
let account=null,employees=[],leaves=[],currentEmployee='',latestLeaveId=null,identityAuth=null,identityReady=null,sessionGeneration=0,issuer='',clientId='';
let requireFreshLogin = false;
const documentUrls=new Set();
const translations={
 'Attachment count limit reached':'Osiągnięto limit liczby plików dla tego wniosku.',
 'Attachment size limit reached':'Łączny rozmiar załączników przekracza limit dla tego wniosku.',
 'Attachment request exceeds 6 MiB':'Przesyłane dane przekraczają limit 6 MiB.',
 'Identity verification is temporarily unavailable':'Usługa logowania jest chwilowo niedostępna. Spróbuj ponownie później.',
 'No active HR account is linked to this identity':'Brak aktywnego konta w portalu. Skontaktuj się z administratorem.',
 'Invalid credentials':'Nieprawidłowy adres e-mail lub hasło.',
 'Authentication required':'Zaloguj się, aby kontynuować.',
 'Session missing or expired':'Sesja wygasła. Zaloguj się ponownie.',
 'Invalid request origin':'Niedozwolone pochodzenie żądania.',
 'Administrator permission required':'Operacja dostępna tylko administratorowi.',
 'Manager permission required':'Operacja dostępna tylko właściwemu managerowi.',
 'Employee not found':'Nie znaleziono pracownika lub nie masz do niego dostępu.',
 'Leave request not found':'Nie znaleziono wniosku lub nie masz do niego dostępu.',
 'Attachment not found':'Nie znaleziono załącznika lub nie masz do niego dostępu.',
 'Account already exists':'Konto o tym adresie e-mail już istnieje.',
 'Employee already linked to account':'Ten pracownik ma już konto logowania.',
 'Employee record required':'Wybierz istniejącego pracownika dla tego konta.',
 'Manager account required':'Wybierz aktywne konto o roli manager.',
 'Status already final':'Decyzja została już zakończona i nie można jej zmienić.',
 'Overlapping leave dates':'Terminy wniosku nakładają się na istniejący wniosek (także o pracę zdalną).',
 'Employee email already exists':'Pracownik o tym adresie e-mail już istnieje.',
 'Only PDF files accepted':'Można przesyłać wyłącznie pliki PDF.',
 'PDF exceeds 5 MiB':'Plik PDF przekracza 5 MiB.',
 'Invalid or unsupported PDF content':'Nieprawidłowa lub niedozwolona zawartość PDF.',
 'Cannot submit requests on behalf of another employee':'Nie możesz składać wniosku za innego pracownika.',
 'Cannot upload for another employee':'Nie możesz dodawać załącznika dla innego pracownika.',
 'Cannot modify finalized leave':'Nie można modyfikować zakończonego wniosku.',
 'PDF attachments are allowed only for sick leaves':'Załączniki PDF są dozwolone tylko do zwolnień lekarskich.',
 'Cannot remove another employee\'s attachment':'Nie możesz usuwać załączników innego pracownika.',
 'Attachment file unavailable':'Plik załącznika jest niedostępny.',
 'Invalid role':'Nieprawidłowa rola konta.',
 'Endpoint removed':'Ten adres nie jest już dostępny.'
};
// Display only known business messages. Proxy and validation errors can include internal details.
const businessMessages=new Set([
  "Brak oczekującej prośby o cofnięcie.",
  "Data poza obsługiwanym zakresem.",
  "Dodatkowy dzień wolny już istnieje.",
  "Dokument nie jest dostępny dla tego typu wniosku.",
  "Konto nie ma prawidłowego powiązania Keycloak.",
  "Najpierw przekaż podwładnych innemu aktywnemu managerowi.",
  "Nie można cofnąć rozpoczętego wniosku.",
  "Nie można odebrać sobie roli administratora ani zablokować własnego konta.",
  "Nie można przypisać pracownika jako własnego managera.",
  "Nie można wycofać wniosku w tym stanie.",
  "Nieprawidłowy zakres dat.",
  "Nowy limit jest niższy niż wykorzystane i oczekujące dni.",
  "Ostatni aktywny administrator musi pozostać dostępny.",
  "Praca zdalna musi obejmować przynajmniej jeden dzień roboczy.",
  "Rok poza obsługiwanym zakresem.",
  "To już jest dzień ustawowo wolny.",
  "Tylko manager może przeglądać kolejkę zatwierdzeń.",
  "Tylko właściciel może wycofać wniosek.",
  "W obecnym grafiku soboty i niedziele są już wolne.",
  "Widok dostępny tylko dla managera i administratora.",
  "Wniosek nie może obejmować więcej niż 367 dni kalendarzowych.",
  "Wpisz nazwę dnia wolnego."
]);
function translateError(message,status){
 if(Object.hasOwn(translations,message))return translations[message];
 if(status>=500)return 'Usługa jest chwilowo niedostępna. Spróbuj ponownie później.';
 if(businessMessages.has(message)||/^Przekroczony limit urlopu w roku [0-9]{4}\.$/.test(message))return message;
 if(status===409&&/^Za mało dostępnego urlopu w roku [0-9]{4}: pozostało -?[0-9]+ dni, wymagane [0-9]+\.$/.test(message))return message;
 if(message.includes('end_date must be on or after start_date'))return 'Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.';
 if(status===403)return 'Nie masz uprawnień do tej operacji.';
 if(status===404)return 'Nie znaleziono danych lub nie masz do nich dostępu.';
 if(status===422||status===400)return 'Sprawdź dane formularza i spróbuj ponownie.';
 return 'Nie udało się wykonać operacji. Odśwież dane i spróbuj ponownie.';
}
const mutating=new Set(['POST','PUT','PATCH','DELETE']);
// Browser-native constraint-validation messages follow the browser locale,
// which may be English even when the portal uses Polish.
function polishFieldValidation(field){
  const getMessage=()=>{
    if(field.validity.valueMissing)return 'To pole jest wymagane.';
    if(field.validity.typeMismatch && field.type==='email')return 'Wpisz poprawny adres e-mail (np. anna@example.test).';
    if(field.validity.tooShort)return `Wpisz co najmniej ${field.minLength} znaków.`;
    if(field.validity.tooLong)return `Maksymalna długość to ${field.maxLength} znaków.`;
    if(field.validity.patternMismatch)return 'Wpisana wartość ma nieprawidłowy format.';
    if(field.validity.rangeUnderflow)return 'Wartość jest zbyt mała.';
    if(field.validity.rangeOverflow)return 'Wartość jest zbyt duża.';
    if(field.validity.stepMismatch)return 'Wpisz dozwoloną wartość.';
    if(field.validity.badInput)return 'Wpisz poprawną wartość.';
    return '';
  };
  field.addEventListener('invalid',()=>{
    // Preserve a custom cross-field error (e.g. end date before start).
    if(!field.validity.customError){
      const message=getMessage();if(message)field.setCustomValidity(message);
    }
    field.classList.add('field-invalid');
    field.setAttribute('aria-invalid','true');
  });
  const reset=()=>{
    // Date-range validity is recalculated by validateDates after this handler.
    field.setCustomValidity('');
    field.classList.remove('field-invalid');
    field.removeAttribute('aria-invalid');
  };
  field.addEventListener('input',reset);
  field.addEventListener('change',reset);
}
document.querySelectorAll('input, select, textarea').forEach(polishFieldValidation);


function notice(s,error=false){if(!account)return;const el=$('feedback');el.hidden=false;el.textContent=s;el.classList.toggle('error',error);}
function clearPortal(message=''){
 $('authLoading').hidden=true;
 sessionGeneration++;
 resetNotifications();
 iamRequest++;iamTarget=null;$('iamSessions').replaceChildren();$('iamTarget').textContent='';$('iamStatus').textContent='';if($('iamDialog').open)$('iamDialog').close();
 setMobileNav(false);
 $('dashboardScope').textContent='';
 $('recentEmpty').hidden=true;
 $('showRequests').hidden=true;
 account=null;employees=[];leaves=[];currentEmployee='';latestLeaveId=null;
 $('appShell').hidden=true;$('loginScreen').hidden=false;$('loginError').textContent=message;
 $('teamAvailability').replaceChildren();$('recentRequests').replaceChildren();$('allRequests').replaceChildren();$('approvalRequests').replaceChildren();$('detailContent').replaceChildren();$('adminEmployees').replaceChildren();$('adminAccounts').replaceChildren();$('adminAudit').replaceChildren();$('hrRows').replaceChildren();$('hrTotals').textContent='';$('hrEmployee').replaceChildren();$('hrManager').replaceChildren();$('hrForm').reset();$('hrEditForm').reset();adminUI.reset?.();
 for(const id of ['leavePagination','approvalPagination','calendarGrid','calendarDayDetails','calendarBalance','dayOffList','calendarScope','entitlementEmployee'])$(id).replaceChildren();
 balanceRequest++; $('balanceAvailable').textContent='—'; $('balanceDetails').textContent=''; $('balanceRing').style.setProperty('--balance-progress','0%'); $('balanceRetry').hidden=true; $('employeeSelect').replaceChildren();$('countTotal').textContent='0';$('countPending').textContent='0';$('countApproved').textContent='0';$('approvalCount').textContent='';$('approvalCount').hidden=true;$('approvalHistory').replaceChildren();$('approvalHistoryPagination').replaceChildren();
 $('profileForm').reset();$('profileSave').disabled=true;$('accountBadge').textContent='';$('feedback').textContent='';$('feedback').hidden=true;$('uploadAfter').hidden=true;$('createdLeaveId').textContent='';$('existingPdfLeaveId').textContent='';
 for(const id of ['employeeForm','leaveForm','uploadForm','existingPdfForm','accountForm','managerForm','editAccountForm','editEmployeeForm'])$(id).reset();
 for(const id of ['employeeDialog','existingPdfDialog','detailDialog','accountDialog','managerDialog','editAccountDialog','editEmployeeDialog','hrEditDialog'])if($(id).open)$(id).close();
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
 let response;
 try{response=await fetch(target.href,{...options,headers,credentials:'same-origin',cache:'no-store',redirect:'error'});}
 catch(cause){throw new Error('Nie udało się połączyć z serwerem. Sprawdź połączenie i odśwież dane.',{cause});}
 if(generation!==sessionGeneration)throw Error('Session ended');
 if (!response.ok) {
  let data = {};
  try { data = await response.json(); } catch {}
  if (generation !== sessionGeneration) throw Error('Session ended');
  const detail = Array.isArray(data.detail) ? data.detail.map(x => String(x.msg || '')).join('; ') : data.detail;
  if (response.status === 401) {
   const mfaRequired = detail === 'MFA authentication required';
   requireFreshLogin ||= mfaRequired;
   const message = mfaRequired
    ? 'Zaloguj się ponownie i podaj kod z aplikacji uwierzytelniającej.'
    : 'Sesja wygasła. Zaloguj się ponownie.';
   await signOutLocally(message);
   throw Error(message);
  }
  const message = translateError(typeof detail === 'string' ? detail : '',response.status);
  if ((response.status === 403 && detail === 'No active HR account is linked to this identity')
      || (response.status === 503 && detail === 'Identity verification is temporarily unavailable')) {
   await signOutLocally(message);
  }
  throw Error(message);
 }
 return response;
}
async function api(url,options={}){
 const generation=sessionGeneration;
 const response=await authorizedFetch(url,options);
 if(response.status===204||response.status===205)return null;
 let data;
 try{data=await response.json();}
 catch{throw Error('Nie udało się odczytać odpowiedzi serwera. Odśwież dane.');}
 if(generation!==sessionGeneration)throw Error('Session ended');
 return data;
}
async function openPdf(documentPath){
 const pdfPath=typeof documentPath==='number'?`/attachments/${documentPath}`:documentPath;
 if(!/^\/(?:attachments\/\d+|leaves\/\d+\/document)$/.test(pdfPath))throw Error('Nieprawidłowy adres dokumentu.');
 const popup=window.open('about:blank','_blank');
 if(popup)popup.opener=null;
 const generation=sessionGeneration;
 let objectUrl;
 try{
  const response=await authorizedFetch(pdfPath);
  if((response.headers.get('content-type')||'').split(';')[0].trim().toLowerCase()!=='application/pdf')throw Error('Nieprawidłowy dokument PDF.');
  const blob=await response.blob();
  if(await blob.slice(0,5).text()!=='%PDF-')throw Error('Nieprawidłowy dokument PDF.');
  if(generation!==sessionGeneration)throw Error('Session ended');
  objectUrl=URL.createObjectURL(new Blob([blob],{type:'application/pdf'}));documentUrls.add(objectUrl);
  if(popup){popup.location.replace(objectUrl);}
  else{const link=document.createElement('a');link.href=objectUrl;link.download=`wniosek-${pdfPath.split('/').filter(Boolean).join('-')}.pdf`;link.click();}
  window.setTimeout(()=>{if(documentUrls.delete(objectUrl))URL.revokeObjectURL(objectUrl);},60_000);
 }catch(error){if(objectUrl&&documentUrls.delete(objectUrl))URL.revokeObjectURL(objectUrl);popup?.close();if(generation===sessionGeneration)notice(error.message,true);}
}
const mobileLayout = window.matchMedia('(max-width: 800px)');
const sidebar = $('primarySidebar');
function setMobileNav(open){
 const toggle=$('mobileNavToggle');
 $('appShell').classList.toggle('nav-open',open);
 $('navBackdrop').hidden=!open;
 $('portalMain').inert=open;
 toggle.setAttribute('aria-expanded',String(open));
 if(open) sidebar.querySelector('.nav[aria-current=page]').focus();
 else if(mobileLayout.matches) toggle.focus();
}
$('mobileNavToggle').addEventListener('click',()=>setMobileNav(true));
$('mobileNavClose').addEventListener('click',()=>setMobileNav(false));
$('navBackdrop').addEventListener('click',()=>setMobileNav(false));
mobileLayout.addEventListener('change',event=>{
 if(!event.matches){
  const wasOpen=$('appShell').classList.contains('nav-open');
  setMobileNav(false);
  if(wasOpen) sidebar.querySelector('.nav[aria-current=page]').focus();
 }else if(sidebar.contains(document.activeElement)){
  $('mobileNavToggle').focus();
 }
});
sidebar.addEventListener('keydown',event=>{
 if(!$('appShell').classList.contains('nav-open')) return;
 if(event.key==='Escape'){setMobileNav(false);return;}
 if(event.key==='Tab'){
  const items=Array.from(sidebar.querySelectorAll('a[href], button:not([disabled])')).filter(item=>item.getClientRects().length);
  const first=items[0],last=items[items.length-1];
  if(event.shiftKey && document.activeElement===first){event.preventDefault();last.focus();}
  else if(!event.shiftKey && document.activeElement===last){event.preventDefault();first.focus();}
 }
});
function section(id){
 if(id==='hrView'&&account?.role!=='HR')return;
 if(id==='approvals'&&account?.role!=='MANAGER')return;
 if(id==='new'&&!account?.employee_id)return;
 document.querySelectorAll('.section').forEach(n=>n.classList.toggle('active',n.id===id));
 document.querySelectorAll('.nav').forEach(n=>{
   const active=n.dataset.section===id;
   n.classList.toggle('active',active);
   if(active)n.setAttribute('aria-current','page');
   else n.removeAttribute('aria-current');
 });
 if($('appShell').classList.contains('nav-open')) setMobileNav(false);
 const heading=$(id).querySelector('h1');
 heading.tabIndex=-1;
 heading.focus();
 $('feedback').hidden=true;if(id==='hrView')loadHR().catch(e=>notice(e.message,true));if(id==='profileView')loadProfile().catch(e=>notice(e.message,true));if(id==='calendarView')leaveUI.loadCalendar().catch(e=>notice(e.message,true));if(id==='requests')leaveUI.loadLeavePage().catch(e=>notice(e.message,true));if(id==='approvals')leaveUI.loadApprovalPage().catch(e=>notice(e.message,true));if(id==='administration'&&account?.role==='ADMIN')adminUI.refresh().catch(e=>notice(e.message,true));if(id==='teamView'&&account?.role!=='EMPLOYEE')teamUI.load().catch(e=>notice(e.message,true));}
const leaveFilters = $('leaveSearchForm');
function updateFilterCount() {
 const fields = ['name', 'status', 'leave_type', 'date_from', 'date_to'];
 const count = fields.filter(name => leaveFilters.elements[name]?.value?.trim()).length;
 $('filterCount').textContent = count ? `(${count})` : '';
}
leaveFilters.addEventListener('input', updateFilterCount);
leaveFilters.addEventListener('change', updateFilterCount);
leaveFilters.addEventListener('reset', () => setTimeout(updateFilterCount, 0));
document.querySelectorAll('[data-section]').forEach(n=>n.addEventListener('click',()=>section(n.dataset.section)));
document.querySelectorAll('[data-goto]').forEach(n=>n.addEventListener('click',()=>section(n.dataset.goto)));
const dateText=v=>new Date(`${v}T12:00:00`).toLocaleDateString('pl-PL');
function cell(tr,value){const td=document.createElement('td');td.textContent=value;tr.append(td);return td;}
function button(label,action){const b=document.createElement('button');b.className='linkbtn';b.textContent=label;b.addEventListener('click',action);return b;}

const actionIconPaths={
 'Szczegóły':['M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12','M14.5 12a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0'],
 'Pobierz wniosek PDF':['M12 3v12','m7 10 5 5 5-5','M5 18v3h14v-3'],
 'Pokaż PDF':['M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z','M14 2v6h6','M8 13h8','M8 17h8'],
 'Usuń PDF':['M3 6h18','M8 6V4h8v2','M5 6l1 15h12l1-15','M10 10v7','M14 10v7'],
 'Dodaj PDF':['M12 5v14','M5 12h14'],
 'Zatwierdź':['M20 6 9 17l-5-5'],
 'Odrzuć':['M18 6 6 18','M6 6l12 12'],
 'Wycofaj wniosek':['M18 6 6 18','M6 6l12 12'],
 'Poproś o cofnięcie':['M9 10 4 15l5 5','M4 15h11a5 5 0 0 0 0-10'],
 'Akceptuj cofnięcie':['M20 6 9 17l-5-5'],
 'Odmów cofnięcia':['M18 6 6 18','M6 6l12 12']
};
function actionButton(label,action){
 const b=document.createElement('button');b.type='button';b.className='action-icon';
 b.setAttribute('aria-label',label);b.setAttribute('title',label);
 b.dataset.action=label;
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 for(const [name,value] of Object.entries({'viewBox':'0 0 24 24','width':'18','height':'18','fill':'none','stroke':'currentColor','stroke-width':'1.8','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'}))svg.setAttribute(name,value);
 for(const d of actionIconPaths[label]||[]){const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d',d);svg.append(path);}
 b.append(svg);b.addEventListener('click',action);
 return b;
}

function empty(message){const el=document.createElement('p');el.className='empty';el.textContent=message;return el;}
function employeeName(id){const e=employees.find(x=>x.id===id);return e?`${e.first_name} ${e.last_name}`:`Pracownik #${id}`;}
async function detail(leave){const box=$('detailContent');box.replaceChildren();for(const [key,value] of Object.entries({'Numer':`#${leave.id}`,'Pracownik':employeeName(leave.employee_id),'Rodzaj':names[leave.leave_type], 'Okres':`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`,'Liczba dni kalendarzowych':Math.round((new Date(leave.end_date)-new Date(leave.start_date))/86400000)+1,'Status':states[leave.status],'Uwagi':leave.reason||'—'})){const line=document.createElement('p');const bold=document.createElement('strong');bold.textContent=`${key}: `;line.append(bold,document.createTextNode(String(value)));box.append(line);} $('detailDialog').showModal();const generation=sessionGeneration;try{const history=await api('/leaves/'+leave.id+'/history');if(generation!==sessionGeneration||!$('detailDialog').open)return;for(const event of history){const line=document.createElement('p');line.textContent=(states[event.previous_status]||event.previous_status)+' → '+(states[event.new_status]||event.new_status)+' · konto #'+event.actor_id+' · '+event.created_at+(event.reason?' · '+event.reason:'');box.append(line);}}catch(e){notice(e.message,true);}}
$('closeDetails').addEventListener('click',()=>$('detailDialog').close());
function render(target,rows,approvals=false){
 const host=$(target);
 host.replaceChildren();
 if(target==='recentRequests'){
   $('recentEmpty').hidden=rows.length>0;
   $('showRequests').hidden=!rows.length;
   if(!rows.length)return;
 }
 if(!rows.length){
   const filters=target==='allRequests' ? leaveFilters : $('approvalSearchForm');
   const filtered=['name','date_from','date_to','leave_type','status'].some(name=>filters.elements[name]?.value?.trim());
   const message=approvals?'Brak wniosków do zatwierdzenia.':'Brak wniosków.';
   host.append(empty(filtered ? message+' Zmień lub wyczyść filtry, aby zobaczyć inne wyniki.' : message));
   return;
 }
 const table=document.createElement('table');table.className='table';const h=document.createElement('tr');(approvals?['Pracownik','Rodzaj','Termin','Status','Decyzja']:['Numer / Pracownik','Rodzaj','Termin','Status','Akcje']).forEach(v=>{const th=document.createElement('th');th.textContent=v;h.append(th);});const thead=document.createElement('thead');thead.append(h);table.append(thead);const body=document.createElement('tbody');
 for(const leave of rows){const tr=document.createElement('tr');cell(tr,approvals?employeeName(leave.employee_id):(account?.role==='EMPLOYEE'?`#${leave.id}`:`#${leave.id} · ${employeeName(leave.employee_id)}`));cell(tr,names[leave.leave_type]||leave.leave_type);cell(tr,`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`);const state=cell(tr,'');const badge=document.createElement('span');badge.className=`pill ${leave.status}`;badge.textContent=states[leave.status];state.append(badge);const actions=cell(tr,'');const group=document.createElement('div');group.className='table-actions';actions.append(group);group.append(actionButton('Szczegóły',()=>detail(leave)));if(['VACATION','SICK','REMOTE_WORK'].includes(leave.leave_type))group.append(actionButton('Pobierz wniosek PDF',()=>openPdf(`/leaves/${leave.id}/document`)));
 if(account?.employee_id===leave.employee_id&&leave.status==='PENDING')group.append(actionButton('Wycofaj wniosek',()=>cancelLeave(leave,false)));
 if(account?.employee_id===leave.employee_id&&leave.status==='APPROVED')group.append(actionButton('Poproś o cofnięcie',()=>cancelLeave(leave,true)));
 if(approvals&&account?.role==='MANAGER'){if(leave.status==='PENDING'){group.append(actionButton('Zatwierdź',()=>decide(leave,'APPROVED')));group.append(actionButton('Odrzuć',()=>decide(leave,'REJECTED')));}else if(leave.status==='CANCEL_REQUESTED'){group.append(actionButton('Akceptuj cofnięcie',()=>cancelDecision(leave,true)));group.append(actionButton('Odmów cofnięcia',()=>cancelDecision(leave,false)));}}
 else if(leave.leave_type==='SICK'){for(const a of leave.attachments||[]){group.append(actionButton('Pokaż PDF',()=>openPdf(a.id)));if(leave.status==='PENDING'&&(account.role==='ADMIN'||account.employee_id===leave.employee_id)){group.append(actionButton('Usuń PDF',async()=>{if(!window.confirm('Usunąć fikcyjny PDF '+a.original_filename+'?'))return;try{await api('/attachments/'+a.id,{method:'DELETE'});await refresh();notice('Usunięto PDF.');}catch(e){notice(e.message,true);}}));}}if(leave.status==='PENDING'&&(account.role==='ADMIN'||account.employee_id===leave.employee_id)){group.append(actionButton('Dodaj PDF',()=>{$('existingPdfLeaveId').textContent=`#${leave.id}`;$('existingPdfForm').dataset.leaveId=String(leave.id);$('existingPdfDialog').showModal();}));}}
 Array.from(tr.children).forEach((td,index)=>td.setAttribute('data-label',(approvals?['Pracownik','Rodzaj','Termin','Status','Decyzja']:['Numer / Pracownik','Rodzaj','Termin','Status','Akcje'])[index]));body.append(tr);}table.append(body);host.append(table);
}
const adminUI=createAdminUI({api,notice,employeeName,getEmployees:()=>employees,onChange:()=>refresh(),openSecurity:openIAM});
const teamUI=createTeamUI({api,notice});
const leaveUI=createLeaveUI({
  api,notice,render,
  getAccount:()=>account,
  getEmployees:()=>employees,
  getCurrentEmployee:()=>currentEmployee,
  dateText,
});
let balanceRequest = 0;
async function loadDashboardBalance() {
  const request = ++balanceRequest, employee = currentEmployee, generation = sessionGeneration;
  const available = $('balanceAvailable'), details = $('balanceDetails'), ring = $('balanceRing');
  available.textContent = '—';
  details.textContent = employee ? 'Ładowanie salda…' : 'Wybierz pracownika, aby sprawdzić saldo.';
  $('balanceRetry').hidden = true;
  ring.style.setProperty('--balance-progress','0%');
  if (!employee) return;
  const year = new Date().getFullYear();
  try {
    const balance = await api('/calendar/balance?' + new URLSearchParams({employee_id: employee, year: String(year)}));
    if (request !== balanceRequest || generation !== sessionGeneration || employee !== currentEmployee) return;
    available.textContent = balance.available_days;
    details.textContent = `Limit ${balance.year}: ${balance.limit_days} dni · Zatwierdzone: ${balance.approved_days} · Oczekujące: ${balance.pending_days}`;
    const percentage = balance.limit_days > 0 ? 100 * balance.available_days / balance.limit_days : 0;
    ring.style.setProperty('--balance-progress', Math.max(0, Math.min(100, percentage)) + '%');
  } catch (error) {
    if (request !== balanceRequest || generation !== sessionGeneration || employee !== currentEmployee) return;
    details.textContent = 'Nie udało się pobrać salda.';
    $('balanceRetry').hidden = false;
  }
}
$('balanceRetry').addEventListener('click', loadDashboardBalance);
async function refresh(){
  employees=await api('/employees');
  const sel=$('employeeSelect'),prior=currentEmployee,admin=account.role==='ADMIN';
  sel.hidden=!admin;
  $('employeeScopeLabel').hidden=!admin;
  sel.replaceChildren();
  for(const employee of employees){
    if(!admin&&employee.id!==account.employee_id)continue;
    const option=document.createElement('option');option.value=employee.id;
    option.textContent=employeeName(employee.id);sel.append(option);
  }
  currentEmployee=admin&&employees.some(e=>String(e.id)===prior)
    ?prior:String(account.employee_id||(admin?employees[0]?.id:null)||'');
  sel.value=currentEmployee;
  const scopeAtStart=currentEmployee;
  $('dashboardScope').textContent=currentEmployee ? employeeName(Number(currentEmployee)) : 'Wszystkie dostępne wnioski';
  void loadDashboardBalance();
  sel.disabled=!admin;
  document.querySelectorAll('.team-only').forEach(x=>x.hidden=account.role==='EMPLOYEE');
  leaveUI.setScope();
  const canSubmit=Boolean(account.employee_id)&&Number(currentEmployee)===account.employee_id;
  $('submitScopeHint').hidden=canSubmit;
  $('leaveForm').querySelector('button[type=submit]').disabled=!canSubmit||leaveSubmitting;
  const scope=currentEmployee?'&employee_id='+encodeURIComponent(currentEmployee):'';
  const recent=await api('/leaves/search?page=1&page_size=5&sort_by=id&direction=desc'+scope);
  if(scopeAtStart!==currentEmployee)return;
  leaves=recent.items;
  $('countTotal').textContent=recent.total;
  const [pending,approved]=await Promise.all([
     api('/leaves/search?page_size=1&status=PENDING'+scope),
     api('/leaves/search?page_size=1&status=APPROVED'+scope)
  ]);
  if(scopeAtStart!==currentEmployee)return;
  $('countPending').textContent=pending.total;
  $('countApproved').textContent=approved.total;
  render('recentRequests',leaves);
  await leaveUI.loadLeavePage();
  if(account.role==='MANAGER')await leaveUI.loadApprovalPage();
}
async function decide(leave,status){
 const reason=status==='REJECTED'?window.prompt('Podaj uzasadnienie odrzucenia:'):null;
 if(status==='REJECTED'&&!reason?.trim())return;
 await leaveMutation(leave,'status','PATCH',{status,reason});
}
async function leaveMutation(leave,endpoint,method,payload){
 try{await api('/leaves/'+leave.id+'/'+endpoint,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});await refresh();notice('Zmieniono status wniosku #'+leave.id+'.');}catch(e){notice(e.message,true);}
}
async function cancelLeave(leave,approved){
 if(!window.confirm(approved?'Wysłać prośbę o cofnięcie?':'Wycofać oczekujący wniosek?'))return;
 const reason=approved?window.prompt('Podaj uzasadnienie cofnięcia:'):null;
 if(approved&&!reason?.trim())return;
 await leaveMutation(leave,'cancel','POST',{reason});
}
async function cancelDecision(leave,accept){
 const reason=window.prompt('Podaj uzasadnienie decyzji:');
 if(!reason?.trim())return;
 await leaveMutation(leave,'cancel-decision','POST',{accept,reason});
}
$('employeeSelect').addEventListener('change',async e=>{if(account?.role==='ADMIN')currentEmployee=e.target.value;try{await refresh();}catch(err){notice(err.message,true);}});
$('addEmployee').addEventListener('click',()=>$('employeeDialog').showModal());$('cancelEmployee').addEventListener('click',()=>$('employeeDialog').close());
$('employeeForm').addEventListener('submit',async e=>{e.preventDefault();try{const employee=await api('/employees',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});$('employeeDialog').close();e.target.reset();currentEmployee=String(employee.id);await refresh();if(account?.role==='ADMIN')await adminUI.refresh();notice('Dodano pracownika. Aby nadać mu dostęp, utwórz użytkownika w Keycloak i powiąż konto w panelu Administracja.');}catch(err){notice(err.message,true);}});
const dateForm=$('leaveForm'),dateFrom=dateForm.elements.start_date,dateTo=dateForm.elements.end_date;
function validateDates(){
 const wrong=Boolean(dateFrom.value&&dateTo.value&&dateTo.value<dateFrom.value);
 const message='Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.';
 dateTo.setCustomValidity(wrong?message:'');
 $('leaveDateError').hidden=!wrong;$('leaveDateError').textContent=wrong?message:'';
 dateTo.classList.toggle('field-invalid',wrong);
 if(wrong)dateTo.setAttribute('aria-invalid','true');else dateTo.removeAttribute('aria-invalid');
 return !wrong;
}
[dateFrom,dateTo].forEach(field=>{field.addEventListener('input',validateDates);field.addEventListener('change',validateDates);});
function updateSickPdfField(){const sick=$('leaveForm').elements.leave_type.value==='SICK';$('newSickPdf').hidden=!sick;if(!sick)$('newSickPdfFile').value='';}
$('leaveForm').elements.leave_type.addEventListener('change',updateSickPdfField);
updateSickPdfField();
async function uploadPdf(leaveId,file){if(file.size>5*1024*1024)throw Error('PDF przekracza 5 MiB.');const body=new FormData();body.append('file',file);return api(`/leaves/${leaveId}/attachments`,{method:'POST',body});}
async function uploadMany(leaveId,files){let count=0;const errors=[];for(const file of Array.from(files)){try{await uploadPdf(leaveId,file);count++;}catch(e){if(!account)throw e;errors.push(`${file.name}: ${e.message}`);}}return {count,errors};}
$('cancelExistingPdf').addEventListener('click',()=>$('existingPdfDialog').close());
$('existingPdfForm').addEventListener('submit',async e=>{e.preventDefault();const files=Array.from($('existingPdfFile').files),leaveId=Number(e.target.dataset.leaveId);if(!files.length||!leaveId)return;try{const result=await uploadMany(leaveId,files);if(!account)return;$('existingPdfDialog').close();e.target.reset();await refresh();notice(result.errors.length?'Dodano '+result.count+' PDF. Błędy: '+result.errors.join('; '):'Dodano '+result.count+' PDF.',Boolean(result.errors.length));}catch(err){if(account)notice(err.message,true);}});
let leaveSubmitting = false;
$('leaveForm').addEventListener('submit',async e=>{
 if(leaveSubmitting){e.preventDefault();return;}
 e.preventDefault();if(!validateDates()){dateTo.reportValidity();return;}
 const generation=sessionGeneration,form=e.target;
 const payload=Object.fromEntries(new FormData(form));delete payload.newSickPdfFile;
 const files=Array.from($('newSickPdfFile').files);
 payload.employee_id=account?.employee_id;payload.reason=payload.reason||null;
 if(payload.employee_id!==Number(currentEmployee)){notice('Wybierz własnego pracownika przed złożeniem wniosku.',true);return;}
 if(!payload.employee_id){notice('Brak przypisanego pracownika.',true);return;}
 if(files.some(f=>f.size>5*1024*1024)){notice('Jeden z PDF-ów przekracza 5 MiB.',true);return;}
 const submit=form.querySelector('button[type=submit]');
 leaveSubmitting=true;
 submit.disabled=true;
 form.setAttribute('aria-busy','true');
 notice('Trwa zapisywanie wniosku…');
 try{
  const result=await api('/leaves',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if(generation!==sessionGeneration)return;
  latestLeaveId=result.id;
  const sick=result.leave_type==='SICK';
  let outcome={count:0,errors:[]};
  if(sick&&files.length)outcome=await uploadMany(result.id,files);
  if(generation!==sessionGeneration)return;
  $('uploadAfter').hidden=!sick||(files.length>0&&outcome.errors.length===0);
  $('createdLeaveId').textContent='#'+result.id;
  form.reset();updateSickPdfField();validateDates();
  try{await refresh();}
  catch{notice('Wniosek #'+result.id+' zapisano. Odśwież listę i sprawdź załączniki.',true);return;}
  notice(outcome.errors.length?'Wniosek #'+result.id+' zapisano, dodano '+outcome.count+' PDF. Błędy: '+outcome.errors.join('; '):
    sick?'Zapisano zwolnienie. Dodano '+outcome.count+' PDF.':'Wniosek został zapisany.',outcome.errors.length>0);
 }catch(err){if(generation===sessionGeneration)notice(err.message,true);}
 finally{
  leaveSubmitting=false;
  form.removeAttribute('aria-busy');
  submit.disabled=!account?.employee_id||Number(currentEmployee)!==account.employee_id;
 }
});
$('uploadForm').addEventListener('submit',async e=>{e.preventDefault();if(!latestLeaveId)return;const files=Array.from($('uploadFile').files);if(!files.length){notice('Wybierz PDF.',true);return;}try{const r=await uploadMany(latestLeaveId,files);if(!account)return;e.target.reset();await refresh();notice(r.errors.length?'Dodano '+r.count+' PDF. Błędy: '+r.errors.join('; '):'Zapisano '+r.count+' PDF.',r.errors.length>0);}catch(err){if(account)notice(err.message,true);}});
async function loadProfile(){
 const generation=sessionGeneration;
 $('profileSave').disabled=true;
 const p=await api('/auth/profile');
 if(generation!==sessionGeneration||!account)return;
 $('profileName').value=[p.first_name,p.last_name].filter(Boolean).join(' ');
 $('profileLogin').value=p.email;
 $('profilePhone').value=p.contact_phone||'';
 $('profileEmail').value=p.contact_email||'';
 $('profileSave').disabled=false;
}
$('profileForm').addEventListener('submit',async e=>{
 e.preventDefault();if(!account||$('profileSave').disabled)return;
 $('profileSave').disabled=true;
 const generation=sessionGeneration;
 try{
  await api('/auth/profile',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({contact_phone:$('profilePhone').value||null,contact_email:$('profileEmail').value||null})});
  await loadProfile();notice('Zapisano dane kontaktowe.');
 }catch(error){if(generation===sessionGeneration&&account){$('profileSave').disabled=false;notice(error.message,true);}}
});
$('profilePassword').addEventListener('click',async()=>{
 if(!account||!identityAuth)return;
 const generation=sessionGeneration,redirectUri=window.location.origin+'/portal';
 try{
  const url=new URL(await identityAuth.createLoginUrl({redirectUri,action:'UPDATE_PASSWORD',maxAge:0}));
  if(generation!==sessionGeneration||!account)return;
  if(url.origin!==window.location.origin||url.username||url.password||url.hash||url.origin+url.pathname!==issuer+'/protocol/openid-connect/auth'||url.searchParams.getAll('redirect_uri').length!==1||url.searchParams.get('redirect_uri')!==redirectUri||url.searchParams.get('client_id')!==clientId||url.searchParams.get('response_type')!=='code'||url.searchParams.get('code_challenge_method')!=='S256'||!url.searchParams.get('code_challenge')||!url.searchParams.get('state')||url.searchParams.get('kc_action')!=='UPDATE_PASSWORD'||url.searchParams.get('max_age')!=='0'||['id_token_hint','access_token','refresh_token','id_token'].some(key=>url.searchParams.has(key)))throw Error('Nieprawidłowy adres zmiany hasła.');
  window.location.assign(url.href);
 }catch(error){notice(error.message,true);}
});
function hrParams(){
 const params=new URLSearchParams();
 for(const [key,value] of new FormData($('hrForm')))if(String(value).trim())params.set(key,String(value));
 return params;
}
function hrOptions(id,items){
 const select=$(id),prior=select.value;
 select.replaceChildren();
 const all=document.createElement('option');all.value='';all.textContent='Wszyscy';select.append(all);
 for(const item of items){const option=document.createElement('option');option.value=String(item.id);option.textContent=item.name;select.append(option);}
 select.value=items.some(x=>String(x.id)===prior)?prior:'';
}
async function loadHR(){
 if(account?.role!=='HR')return;
 const generation=sessionGeneration;
 const directory=await api('/hr/directory');
 if(generation!==sessionGeneration||account?.role!=='HR')return;
 hrOptions('hrEmployee',directory.employees);hrOptions('hrManager',directory.managers);
 if(!$('hrYear').value)$('hrYear').value=String(new Date().getFullYear());
 if(!$('hrMonth').value)$('hrMonth').value=String(new Date().getMonth()+1);
 await hrReport();
}
async function hrReport(){
 const generation=sessionGeneration;
 const result=await api('/hr/report?'+hrParams());
 if(generation!==sessionGeneration||account?.role!=='HR')return;
 const x=result.totals;
 $('hrTotals').textContent='Urlop: '+x.vacation_days+' · Chorobowe: '+x.sick_days+' · Inne: '+x.other_days+' · Zdalna: '+x.remote_days+' dni roboczych';
 const host=$('hrRows');host.replaceChildren();
 const table=document.createElement('table');table.className='table';
 const head=document.createElement('thead'),header=document.createElement('tr');
 for(const label of ['Pracownik','Urlop','Chorobowe','Inne','Zdalna','Limit roczny','Wykorzystane','Oczekujące','Dostępne','Działania']){const th=document.createElement('th');th.textContent=label;header.append(th);}
 head.append(header);table.append(head);const body=document.createElement('tbody');
 for(const r of result.employees){
  const row=document.createElement('tr');cell(row,r.first_name+' '+r.last_name);
  for(const key of ['vacation_days','sick_days','other_days','remote_days','limit_days','approved_days','pending_days','available_days'])cell(row,String(r[key]));
  const actions=cell(row,'');
  actions.append(button('Edytuj',()=>{
   $('hrEditForm').dataset.employeeId=String(r.employee_id);
   $('hrFirstName').value=r.first_name;$('hrLastName').value=r.last_name;
   $('hrLimit').value=String(r.limit_days);$('hrEditYear').textContent=String(result.year);
   $('hrEditForm').dataset.year=String(result.year);$('hrEditDialog').showModal();
  }));body.append(row);
 }
 table.append(body);host.append(table);
}
$('hrForm').addEventListener('submit',async e=>{e.preventDefault();try{await hrReport();}catch(err){notice(err.message,true);}});
$('hrExport').addEventListener('click',async()=>{
 if(account?.role!=='HR')return;
 const generation=sessionGeneration;let url;
 try{
  const response=await authorizedFetch('/hr/report.csv?'+hrParams());
  const blob=await response.blob();
  if(generation!==sessionGeneration)return;
  url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='hr-raport.csv';a.click();
 }catch(e){notice(e.message,true);}finally{if(url)URL.revokeObjectURL(url);}
});
$('hrEditCancel').addEventListener('click',()=>$('hrEditDialog').close());
$('hrEditForm').addEventListener('submit',async e=>{
 e.preventDefault();const id=e.target.dataset.employeeId,year=e.target.dataset.year;
 try{
  await api('/hr/employees/'+id+'/year/'+year,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({first_name:$('hrFirstName').value,last_name:$('hrLastName').value,days:Number($('hrLimit').value)})});
  $('hrEditDialog').close();await loadHR();notice('Zapisano dane i limit.');
 }catch(err){notice(err.message,true);}
});
async function loggedIn(data){$('authLoading').hidden=true;account=data;$('loginScreen').hidden=true;$('appShell').hidden=false;$('accountBadge').textContent=`${data.email} (${data.role})`;$('approvalNav').hidden=data.role!=='MANAGER';$('hrNav').hidden=data.role!=='HR';document.querySelectorAll('[data-section="new"],[data-goto="new"]').forEach(n=>n.hidden=!data.employee_id);$('teamNav').hidden=!['ADMIN','MANAGER'].includes(data.role);$('adminNav').hidden=data.role!=='ADMIN';$('addEmployee').hidden=data.role!=='ADMIN';await refresh();startNotifications();}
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
 const authenticated=await identityAuth.init({flow:'standard',pkceMethod:'S256',onLoad:'check-sso',checkLoginIframe:false,redirectUri:`${window.location.origin}/portal`});
 // The Keycloak adapter checks its SSO session through OIDC on every page load.
 // Tokens remain in memory; no token or password is placed in localStorage.
 $('authLoading').hidden=true;
 $('loginSubmit').disabled=false;
 if(authenticated){try{await loggedIn(await api('/auth/me'));}catch(error){await signOutLocally(error.message);}}
 else $('loginScreen').hidden=false;
}
identityReady=setupIdentity().catch(async()=>{$('loginSubmit').disabled=true;await signOutLocally('Nie można rozpocząć logowania. Spróbuj ponownie później.');});
$('loginForm').addEventListener('submit',async e=>{
 e.preventDefault();
 try{
  await identityReady;
  if(!identityAuth)throw Error('Nie można rozpocząć logowania.');
  const redirectUri=`${window.location.origin}/portal`,generation=sessionGeneration;
  const url=new URL(await identityAuth.createLoginUrl({redirectUri, prompt: requireFreshLogin ? 'login' : undefined}));
  if(generation!==sessionGeneration)throw Error('Session ended');
  if(url.origin!==window.location.origin||url.username||url.password||url.hash||`${url.origin}${url.pathname}`!==`${issuer}/protocol/openid-connect/auth`||url.searchParams.getAll('redirect_uri').length!==1||url.searchParams.get('redirect_uri')!==redirectUri||url.searchParams.get('client_id')!==clientId||url.searchParams.get('response_type')!=='code'||url.searchParams.get('code_challenge_method')!=='S256'||!url.searchParams.get('code_challenge')||!url.searchParams.get('state')||['id_token_hint','access_token','refresh_token','id_token'].some(key=>url.searchParams.has(key)))throw Error('Nieprawidłowy adres logowania.');
  window.location.assign(url.href);
 }catch{$('loginError').textContent='Nie można rozpocząć logowania. Spróbuj ponownie później.';}
});
$('logoutButton').addEventListener('click',async()=>{
 // OIDC RP-Initiated Logout via POST: id_token_hint stays in the request BODY,
 // never in a URL, query string, navigation history or access logs.
 const idToken=identityAuth?.idToken;
 const message='Wylogowano lokalnie; wylogowanie z Keycloak nie zostało potwierdzone.';
 const redirectUri=`${window.location.origin}/portal`;
 let url;
 try{
  url=new URL(`${issuer}/protocol/openid-connect/logout`);
  if(url.origin!==window.location.origin||url.username||url.password||url.search||url.hash||!clientId)throw Error('Invalid logout endpoint');
 }catch{url=null;}
 await signOutLocally(message);
 if(!url)return;
 try{
  if(idToken){
   const form=document.createElement('form');
   form.method='POST';
   form.action=url.href;
   form.style.display='none';
   for(const [name,value] of [
    ['client_id',clientId],
    ['post_logout_redirect_uri',redirectUri],
    ['id_token_hint',idToken],
   ]){
    const field=document.createElement('input');
    field.type='hidden';field.name=name;field.value=value;
    form.append(field);
   }
   document.body.append(form);
   form.submit();
  }else{
   // When the ID token is unavailable Keycloak may require confirmation.
   window.location.assign(url.href+'?client_id='+encodeURIComponent(clientId)+'&post_logout_redirect_uri='+encodeURIComponent(redirectUri));
  }
 }catch{
  $('loginError').textContent=message;
 }
});


function openIAM(target){
 if(!account||!target||!(target.id===account.id||account.role==='ADMIN'))return;
 iamTarget={id:target.id,email:target.email};$('iamTarget').textContent=target.email;
 $('iamPassword').hidden=account.role!=='ADMIN'||target.id===account.id;
 $('iamSessions').replaceChildren();$('iamStatus').textContent='';
 if(!$('iamDialog').open)$('iamDialog').showModal();void loadIAM();
}
async function loadIAM(){
 if(!iamTarget||!account)return;
 const target=iamTarget.id,generation=sessionGeneration,request=++iamRequest;
 $('iamSessions').replaceChildren();$('iamStatus').textContent='Ładowanie sesji…';
 try{
  const rows=await api('/iam/accounts/'+target+'/sessions');
  if(generation!==sessionGeneration||request!==iamRequest||!$('iamDialog').open)return;
  $('iamStatus').textContent=rows.length?'Aktywne sesje: '+rows.length:'Brak aktywnych sesji.';
  for(const session of rows){
   const line=document.createElement('p');
   const format=value=>typeof value==='number'?new Date(value).toLocaleString('pl-PL'):'—';
   line.textContent='Rozpoczęcie: '+format(session.start)+' · Ostatnia aktywność: '+format(session.last_access)+' ';
   const end=document.createElement('button');end.type='button';end.className='secondary';end.textContent='Zakończ sesję';
   end.addEventListener('click',()=>iamAction('end-session',session.id));line.append(end);$('iamSessions').append(line);
  }
 }catch(error){if(generation===sessionGeneration&&request===iamRequest)$('iamStatus').textContent=error.message;}
}
async function iamAction(action,sessionId){
 if(!account||!iamTarget||iamBusy)return;
 const target=iamTarget.id,generation=sessionGeneration;
 const question=action==='password-change'?'Wymusić zmianę hasła przy następnym logowaniu?':'Zakończyć wybrane sesje?';
 if(!window.confirm(question))return;
 iamBusy=true;
 try{
  await api('/iam/accounts/'+target+'/'+action,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(sessionId?{confirm:true,session_id:sessionId}:{confirm:true})});
  if(generation!==sessionGeneration)return;
  if(action==='logout'&&target===account.id){await signOutLocally('Sesje zostały zakończone.');return;}
  if(iamTarget?.id===target&&$('iamDialog').open){await loadIAM();notice('Operacja bezpieczeństwa wykonana.');}
 }catch(error){if(generation===sessionGeneration)$('iamStatus').textContent=error.message;}
 finally{iamBusy=false;}
}
$('profileSessions').addEventListener('click',()=>openIAM(account));
$('iamReload').addEventListener('click',loadIAM);
$('iamPassword').addEventListener('click',()=>iamAction('password-change'));
$('iamLogout').addEventListener('click',()=>iamAction('logout'));
$('iamClose').addEventListener('click',()=>{$('iamDialog').close();iamRequest++;iamTarget=null;$('iamSessions').replaceChildren();});


function resetNotifications(){
 if(notificationTimer!==null){window.clearInterval(notificationTimer);notificationTimer=null;}
 notificationEpoch++;notificationCursor=null;notificationThrough=null;notificationBusy=false;
 $('notificationCount').hidden=true;$('notificationCount').textContent='';
 $('notificationItems').replaceChildren();$('notificationStatus').textContent='';
 $('notificationReadAll').disabled=true;$('notificationMore').hidden=true;
 if($('notificationDialog').open)$('notificationDialog').close();
}
function showUnread(count){
 $('notificationCount').textContent=count>99?'99+':String(count);
 $('notificationCount').hidden=count===0;
 $('notificationOpen').setAttribute('aria-label','Powiadomienia, nieprzeczytane: '+count);
}
async function pollNotifications(){
 if(!account||document.hidden)return;
 const generation=sessionGeneration;
 try{
  const result=await api('/notifications/unread');
  if(generation===sessionGeneration&&account)showUnread(result.unread);
 }catch(error){if(generation===sessionGeneration)$('notificationCount').hidden=true;}
}
function startNotifications(){
 if(!account||notificationTimer!==null)return;
 notificationTimer=window.setInterval(pollNotifications,30000);
}
async function loadNotifications(older=false){
 if(!account||notificationBusy)return;
 const generation=sessionGeneration,epoch=++notificationEpoch;
 notificationBusy=true;$('notificationMore').disabled=true;$('notificationReadAll').disabled=true;
 $('notificationStatus').textContent='Ładowanie…';
 try{
  const query=older&&notificationCursor?'?before_id='+encodeURIComponent(notificationCursor):'';
  const data=await api('/notifications'+query);
  if(generation!==sessionGeneration||epoch!==notificationEpoch||!$('notificationDialog').open)return;
  if(!older){$('notificationItems').replaceChildren();notificationThrough=data.items[0]?.id??null;}
  notificationCursor=data.next_before_id;showUnread(data.unread);
  for(const item of data.items){
   const row=document.createElement('div');row.className='notification-row';
   const message=document.createElement('p');message.textContent=item.message;
   const time=document.createElement('small');time.textContent=new Date(item.created_at).toLocaleString('pl-PL');
   row.append(message,time);
   if(!item.read_at){
    const read=document.createElement('button');read.type='button';read.className='secondary';read.textContent='Oznacz jako przeczytane';
    read.addEventListener('click',()=>markNotification(item.id,read));row.append(read);
   }
   $('notificationItems').append(row);
  }
  $('notificationStatus').textContent=data.unread?'Nieprzeczytane: '+data.unread:'Brak nieprzeczytanych powiadomień.';
  $('notificationMore').hidden=!notificationCursor;$('notificationReadAll').disabled=!notificationThrough||!data.unread;
 }catch(error){if(generation===sessionGeneration&&epoch===notificationEpoch)$('notificationStatus').textContent=error.message;}
 finally{if(generation===sessionGeneration&&epoch===notificationEpoch){notificationBusy=false;$('notificationMore').disabled=false;}}
}
async function markNotification(id,button){
 if(!account||notificationBusy)return;
 const generation=sessionGeneration,epoch=notificationEpoch;
 notificationBusy=true;if(button)button.disabled=true;
 try{
  await api(id?'/notifications/'+id+'/read':'/notifications/read-all?through_id='+notificationThrough,{method:'POST'});
  if(generation!==sessionGeneration||epoch!==notificationEpoch)return;
  notificationBusy=false;await loadNotifications();
 }catch(error){if(generation===sessionGeneration&&epoch===notificationEpoch)$('notificationStatus').textContent=error.message;}
 finally{if(generation===sessionGeneration&&epoch===notificationEpoch){notificationBusy=false;if(button)button.disabled=false;}}
}
$('notificationOpen').addEventListener('click',()=>{
 if(!account)return;
 if(!$('notificationDialog').open)$('notificationDialog').showModal();void loadNotifications();
});
$('notificationMore').addEventListener('click',()=>loadNotifications(true));
$('notificationReadAll').addEventListener('click',()=>{if(notificationThrough)void markNotification(null);});
$('notificationClose').addEventListener('click',()=>$('notificationDialog').close());
$('notificationDialog').addEventListener('close',()=>{notificationEpoch++;notificationBusy=false;$('notificationItems').replaceChildren();});
