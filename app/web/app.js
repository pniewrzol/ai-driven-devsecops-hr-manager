"use strict";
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
let account=null,csrfToken=null,employees=[],leaves=[],allAccounts=[],currentEmployee='',latestLeaveId=null;
const translations={
 'Invalid credentials':'Nieprawidłowy adres e-mail lub hasło.',
 'Authentication required':'Zaloguj się, aby kontynuować.',
 'Session missing or expired':'Sesja wygasła. Zaloguj się ponownie.',
 'CSRF verification failed':'Nieprawidłowy token sesji. Odśwież stronę.',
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
 'Overlapping leave dates':'Terminy wniosku nakładają się na istniejący wniosek.',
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
function translateError(message){if(translations[message])return translations[message];if(message.includes('end_date must be on or after start_date'))return 'Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.';if(message.startsWith('Value error,'))return 'Nieprawidłowe dane formularza.';return message;}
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

function notice(s,error=false){const el=$('feedback');el.hidden=false;el.textContent=s;el.classList.toggle('error',error);}
async function api(url,options={}){
 const method=(options.method||'GET').toUpperCase(),headers=new Headers(options.headers||{});
 if(mutating.has(method)&&csrfToken)headers.set('X-CSRF-Token',csrfToken);
 const response=await fetch(url,{...options,headers,credentials:'same-origin'});
 if(!response.ok){let data={};try{data=await response.json();}catch{}const details=Array.isArray(data.detail)?data.detail.map(x=>String(x.msg||'')).join('; '):data.detail;const error=new Error(typeof details==='string'?translateError(details):`Błąd HTTP ${response.status}`);error.status=response.status;throw error;}
 if(response.status===204||response.status===205)return null;
 return response.json();
}
function section(id){document.querySelectorAll('.section').forEach(n=>n.classList.toggle('active',n.id===id));document.querySelectorAll('.nav').forEach(n=>n.classList.toggle('active',n.dataset.section===id));$('feedback').hidden=true;}
document.querySelectorAll('[data-section]').forEach(n=>n.addEventListener('click',()=>section(n.dataset.section)));
document.querySelectorAll('[data-goto]').forEach(n=>n.addEventListener('click',()=>section(n.dataset.goto)));
const dateText=v=>new Date(`${v}T12:00:00`).toLocaleDateString('pl-PL');
function cell(tr,value){const td=document.createElement('td');td.textContent=value;tr.append(td);return td;}
function button(label,action){const b=document.createElement('button');b.className='linkbtn';b.textContent=label;b.addEventListener('click',action);return b;}
function empty(message){const el=document.createElement('p');el.className='empty';el.textContent=message;return el;}
function employeeName(id){const e=employees.find(x=>x.id===id);return e?`${e.first_name} ${e.last_name}`:`Pracownik #${id}`;}
function accountName(a){return a?`${employeeName(a.employee_id)} — ${a.email} (#${a.id})`:'Brak przypisania';}
function makeTable(hostId,headings,items,rowBuilder){const host=$(hostId);host.replaceChildren();if(!items.length){host.append(empty('Brak danych.'));return;}const table=document.createElement('table');table.className='table';const thead=document.createElement('thead');const header=document.createElement('tr');headings.forEach(t=>{const th=document.createElement('th');th.textContent=t;header.append(th);});thead.append(header);table.append(thead);const tbody=document.createElement('tbody');items.forEach(item=>{const tr=document.createElement('tr');rowBuilder(tr,item);tbody.append(tr);});table.append(tbody);host.append(table);}
function populateSelect(select,items,placeholder){select.replaceChildren();if(placeholder!==undefined){const option=document.createElement('option');option.value='';option.textContent=placeholder;select.append(option);}items.forEach(({value,label})=>{const o=document.createElement('option');o.value=value;o.textContent=label;select.append(o);});}
function detail(leave){const box=$('detailContent');box.replaceChildren();for(const [key,value] of Object.entries({'Numer':`#${leave.id}`,'Pracownik':employeeName(leave.employee_id),'Rodzaj':names[leave.leave_type], 'Okres':`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`,'Liczba dni kalendarzowych':Math.round((new Date(leave.end_date)-new Date(leave.start_date))/86400000)+1,'Status':states[leave.status],'Uwagi':leave.reason||'—'})){const line=document.createElement('p');const bold=document.createElement('strong');bold.textContent=`${key}: `;line.append(bold,document.createTextNode(String(value)));box.append(line);} $('detailDialog').showModal();}
$('closeDetails').addEventListener('click',()=>$('detailDialog').close());
function render(target,rows,approvals=false){const host=$(target);host.replaceChildren();if(!rows.length){host.append(empty(target==='approvalHistory'?'Brak rozpatrzonych wniosków.':approvals?'Brak wniosków do zatwierdzenia.':'Brak wniosków.'));return;}
 const table=document.createElement('table');table.className='table';const h=document.createElement('tr');(approvals?['Pracownik','Rodzaj','Termin','Status','Decyzja']:['Numer','Rodzaj','Termin','Status','Akcje']).forEach(v=>{const th=document.createElement('th');th.textContent=v;h.append(th);});const thead=document.createElement('thead');thead.append(h);table.append(thead);const body=document.createElement('tbody');
 for(const leave of rows){const tr=document.createElement('tr');cell(tr,approvals?employeeName(leave.employee_id):`#${leave.id}`);cell(tr,names[leave.leave_type]||leave.leave_type);cell(tr,`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`);const state=cell(tr,'');const badge=document.createElement('span');badge.className=`pill ${leave.status}`;badge.textContent=states[leave.status];state.append(badge);const actions=cell(tr,'');actions.classList.add('actions-cell');actions.append(button('Szczegóły',()=>detail(leave)));
 if(approvals){if(leave.status==='PENDING'){actions.append(button('Zatwierdź',()=>decide(leave,'APPROVED')));actions.append(button('Odrzuć',()=>decide(leave,'REJECTED')));}}
 else if(leave.leave_type==='SICK'){for(const a of leave.attachments||[]){const group=document.createElement('span');group.className='attachment-item';const link=document.createElement('a');link.className='linkbtn';link.textContent=a.original_filename||`PDF #${a.id}`;link.href=`/attachments/${a.id}`;link.target='_blank';link.rel='noopener noreferrer';group.append(link);if(leave.status==='PENDING'&&(account.role==='ADMIN'||account.employee_id===leave.employee_id)){group.append(button('Usuń PDF',async()=>{if(!confirm(`Usunąć dokument „${a.original_filename}” z wniosku #${leave.id}?`))return;try{await api(`/attachments/${a.id}`,{method:'DELETE'});await refresh();notice('Usunięto wybrany PDF.');}catch(err){notice(err.message,true);}}));}actions.append(group);}if(leave.status==='PENDING'&&(account.role==='ADMIN'||account.employee_id===leave.employee_id)){actions.append(button('Dodaj PDF',()=>{$('existingPdfLeaveId').textContent=`#${leave.id}`;$('existingPdfForm').dataset.leaveId=String(leave.id);$('existingPdfDialog').showModal();}));}}
 body.append(tr);}table.append(body);host.append(table);
}
async function refresh(){employees=await api('/employees');const sel=$('employeeSelect');const prior=currentEmployee;sel.replaceChildren();for(const employee of employees){const option=document.createElement('option');option.value=employee.id;option.textContent=employeeName(employee.id);sel.append(option);} currentEmployee=employees.some(e=>String(e.id)===prior)?prior:String(account.employee_id||employees[0]?.id||'');sel.value=currentEmployee;sel.disabled=account.role==='EMPLOYEE';
 const canSubmit=account.role==='ADMIN'||Number(currentEmployee)===account.employee_id;
 $('leaveForm').querySelector('button[type=submit]').disabled=!canSubmit;
 leaves=currentEmployee?await api(`/leaves?employee_id=${currentEmployee}`):[];
 leaves=await Promise.all(leaves.map(async x=>({...x,attachments:await api(`/leaves/${x.id}/attachments`)})));
 $('countTotal').textContent=leaves.length;$('countPending').textContent=leaves.filter(x=>x.status==='PENDING').length;$('countApproved').textContent=leaves.filter(x=>x.status==='APPROVED').length;
 render('recentRequests',leaves.slice(-5).reverse());render('allRequests',leaves.slice().reverse());
 if(account.role!=='EMPLOYEE'){const all=await api('/leaves');const allowed=all.filter(x=>x.status==='PENDING' && (account.role==='ADMIN'||x.employee_id!==account.employee_id));render('approvalRequests',allowed,true);const history=all.filter(x=>x.status!=='PENDING' && (account.role==='ADMIN'||x.employee_id!==account.employee_id));render('approvalHistory',history.slice().reverse(),true);}
 if(account.role==='ADMIN')await refreshAdmin();
}
async function refreshAdmin(){allAccounts=await api('/management/accounts');const everyone=await api('/leaves');const managers=allAccounts.filter(a=>a.role==='MANAGER'&&a.is_active);const byId=new Map(allAccounts.map(a=>[a.id,a]));
 makeTable('adminEmployees',['ID','Pracownik','E-mail','Manager','Działania'],employees,(tr,e)=>{cell(tr,`#${e.id}`);cell(tr,`${e.first_name} ${e.last_name}`);cell(tr,e.email);cell(tr,byId.get(e.manager_account_id)?.email||'Nieprzypisany');const td=cell(tr,'');td.append(button('Przypisz managera',()=>openManager(e,managers)));});
 makeTable('adminAccounts',['ID','E-mail','Rola','Pracownik','Stan'],allAccounts,(tr,a)=>{cell(tr,`#${a.id}`);cell(tr,a.email);cell(tr,({ADMIN:'Administrator',MANAGER:'Manager',EMPLOYEE:'Pracownik'})[a.role]||a.role);cell(tr,a.employee_id?employeeName(a.employee_id):'—');cell(tr,a.is_active?'Aktywne':'Nieaktywne');});
 makeTable('adminLeaves',['Numer','Pracownik','Rodzaj','Termin','Status','Działania'],everyone.slice().reverse(),(tr,l)=>{cell(tr,`#${l.id}`);cell(tr,employeeName(l.employee_id));cell(tr,names[l.leave_type]||l.leave_type);cell(tr,`${dateText(l.start_date)} – ${dateText(l.end_date)}`);cell(tr,states[l.status]||l.status);const td=cell(tr,'');td.append(button('Szczegóły',()=>detail(l)));if(l.status==='PENDING'){td.append(button('Zatwierdź',()=>decide(l,'APPROVED')));td.append(button('Odrzuć',()=>decide(l,'REJECTED')));}});
 const linked=new Set(allAccounts.map(a=>a.employee_id).filter(Boolean));populateSelect($('accountEmployee'),employees.filter(e=>!linked.has(e.id)).map(e=>({value:e.id,label:`${e.first_name} ${e.last_name} — ${e.email} (#${e.id})`})),'Wybierz pracownika');
}
async function decide(leave,status){try{await api(`/leaves/${leave.id}/status`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status})});await refresh();notice(`Zmieniono status wniosku #${leave.id}.`);}catch(e){notice(e.message,true);}}
$('employeeSelect').addEventListener('change',async e=>{currentEmployee=e.target.value;try{await refresh();}catch(err){notice(err.message,true);}});
$('addEmployee').addEventListener('click',()=>$('employeeDialog').showModal());
$('adminAddEmployee').addEventListener('click',()=>$('employeeDialog').showModal());
$('adminAddAccount').addEventListener('click',()=>$('accountDialog').showModal());
$('cancelAccount').addEventListener('click',()=>$('accountDialog').close());
$('cancelManager').addEventListener('click',()=>$('managerDialog').close());
$('accountRole').addEventListener('change',()=>{const admin=$('accountRole').value==='ADMIN';$('accountEmployee').disabled=admin;$('accountEmployee').required=!admin;if(admin)$('accountEmployee').value='';});
$('accountRole').dispatchEvent(new Event('change'));
$('accountForm').addEventListener('submit',async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(event.target));data.employee_id=data.role==='ADMIN'?null:Number(data.employee_id);try{await api('/management/accounts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});$('accountDialog').close();event.target.reset();$('accountRole').dispatchEvent(new Event('change'));await refresh();notice('Utworzono konto logowania.');}catch(err){notice(err.message,true);$('accountDialog').close();}});
function openManager(employee,managers){$('managerForm').dataset.employeeId=String(employee.id);$('managerEmployeeLabel').textContent=`Pracownik: ${employee.first_name} ${employee.last_name}`;populateSelect($('managerSelect'),managers.map(a=>({value:a.id,label:accountName(a)})),'Bez managera');$('managerSelect').value=employee.manager_account_id===null?'':String(employee.manager_account_id);$('managerDialog').showModal();}
$('managerForm').addEventListener('submit',async e=>{e.preventDefault();const id=Number(e.target.dataset.employeeId);const val=$('managerSelect').value;try{await api(`/management/employees/${id}/manager`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({manager_account_id:val?Number(val):null})});$('managerDialog').close();await refresh();notice('Zapisano przypisanie managera.');}catch(err){$('managerDialog').close();notice(err.message,true);}});$('cancelEmployee').addEventListener('click',()=>$('employeeDialog').close());
$('employeeForm').addEventListener('submit',async e=>{e.preventDefault();try{const employee=await api('/employees',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});$('employeeDialog').close();e.target.reset();currentEmployee=String(employee.id);await refresh();notice('Dodano pracownika. Konto logowania utwórz przez API administratora.');}catch(err){notice(err.message,true);}});
function updateSickPdfField(){const sick=$('leaveForm').elements.leave_type.value==='SICK';$('newSickPdf').hidden=!sick;if(!sick)$('newSickPdfFile').value='';}
$('leaveForm').elements.leave_type.addEventListener('change',updateSickPdfField);
updateSickPdfField();
async function uploadPdf(leaveId,file){if(file.size>5*1024*1024)throw Error('PDF przekracza 5 MiB.');const body=new FormData();body.append('file',file);return api(`/leaves/${leaveId}/attachments`,{method:'POST',body});}
$('cancelExistingPdf').addEventListener('click',()=>$('existingPdfDialog').close());

async function uploadMany(leaveId,files){
 const list=Array.from(files);
 if(!list.length) return {count:0,errors:[]};
 const errors=[];let count=0;
 for(const file of list){try{await uploadPdf(leaveId,file);count++;}catch(err){errors.push(`${file.name}: ${err.message}`);}}
 return {count,errors};
}
function fileCaption(input){
 const label=document.querySelector(`[data-for="${input.id}"]`);
 if(!label)return;
 const files=Array.from(input.files);
 label.textContent=files.length?files.map(x=>x.name).join(', '):'Nie wybrano plików.';
}
document.querySelectorAll('input[type="file"]').forEach(input=>{
 input.addEventListener('change',()=>fileCaption(input));fileCaption(input);
});
const dateForm=$('leaveForm');
const dateFrom=dateForm.elements.start_date,dateTo=dateForm.elements.end_date;
function validateDates(){
  const wrong=Boolean(dateFrom.value&&dateTo.value&&dateTo.value<dateFrom.value);
  const message='Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.';
  dateTo.setCustomValidity(wrong?message:'');
  $('leaveDateError').hidden=!wrong;
  $('leaveDateError').textContent=wrong?message:'';
  dateTo.classList.toggle('field-invalid',wrong);
  if(wrong)dateTo.setAttribute('aria-invalid','true');
  else dateTo.removeAttribute('aria-invalid');
  return !wrong;
}
[dateFrom,dateTo].forEach(field=>{
  field.addEventListener('input',validateDates);
  field.addEventListener('change',validateDates);
});

$('existingPdfForm').addEventListener('submit',async e=>{
 e.preventDefault();
 const files=$('existingPdfFile').files,leaveId=Number(e.target.dataset.leaveId);
 if(!files.length||!leaveId)return;
 const r=await uploadMany(leaveId,files);
 $('existingPdfDialog').close();e.target.reset();fileCaption($('existingPdfFile'));
 await refresh();
 notice(r.errors.length?`Dodano ${r.count} plików. Błędy: ${r.errors.join('; ')}`:`Dodano ${r.count} plików PDF.`,Boolean(r.errors.length));
});
$('leaveForm').addEventListener('submit',async e=>{
 e.preventDefault();const form=e.target;
 if(!validateDates()){dateTo.reportValidity();return;}
 const payload=Object.fromEntries(new FormData(form));
 delete payload.newSickPdfFile;
 const selected=Array.from($('newSickPdfFile').files);
 payload.employee_id=Number(currentEmployee);payload.reason=payload.reason||null;
 if(!currentEmployee){notice('Brak przypisanego pracownika.',true);return;}
 if(selected.some(file=>file.size>5*1024*1024)){notice('PDF przekracza 5 MiB.',true);return;}
 try{
  const result=await api('/leaves',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  latestLeaveId=result.id;
  const sick=result.leave_type==='SICK';
  const uploadResult=sick?await uploadMany(result.id,selected):{count:0,errors:[]};
  $('uploadAfter').hidden=!sick||(!uploadResult.errors.length&&selected.length>0);
  $('createdLeaveId').textContent=`#${result.id}`;
  form.reset();form.querySelectorAll('.field-invalid').forEach(field=>{field.classList.remove('field-invalid');field.removeAttribute('aria-invalid');});updateSickPdfField();fileCaption($('newSickPdfFile'));validateDates();
  await refresh();
  notice(uploadResult.errors.length?`Zapisano wniosek #${result.id} i ${uploadResult.count} plików. Błędy: ${uploadResult.errors.join('; ')}`:sick?`Zapisano zwolnienie i ${uploadResult.count} plików PDF. Kolejne możesz dodać później.`:'Wniosek został zapisany.',Boolean(uploadResult.errors.length));
 }catch(err){notice(err.message,true);}
});
$('uploadForm').addEventListener('submit',async e=>{
 e.preventDefault();if(!latestLeaveId)return;
 const files=$('uploadFile').files;if(!files.length){notice('Wybierz PDF.',true);return;}
 const r=await uploadMany(latestLeaveId,files);
 e.target.reset();fileCaption($('uploadFile'));await refresh();
 notice(r.errors.length?`Dodano ${r.count} plików. Błędy: ${r.errors.join('; ')}`:`Dodano ${r.count} plików PDF.`,Boolean(r.errors.length));
});
async function loggedIn(data){account=data;csrfToken=data.csrf_token;$('loginScreen').hidden=true;$('appShell').hidden=false;$('accountBadge').textContent=`${data.email} (${data.role})`;$('approvalNav').hidden=data.role==='EMPLOYEE';$('adminNav').hidden=data.role!=='ADMIN';$('addEmployee').hidden=data.role!=='ADMIN';await refresh();}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();try{const result=await api('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});e.target.reset();$('loginError').textContent='';await loggedIn(result);}catch(err){$('loginError').textContent=err.message;}});
$('logoutButton').addEventListener('click',async()=>{
 $('logoutButton').disabled=true;
 try{
  try{await api('/auth/logout',{method:'POST'});}
  catch(err){
   if(err.status===403){
    // A stale CSRF token may remain after switching sessions in another tab.
    const me=await api('/auth/me');
    csrfToken=me.csrf_token;
    await api('/auth/logout',{method:'POST'});
   }else if(err.status!==401){throw err;}
  }
  csrfToken=null;account=null;employees=[];leaves=[];
  $('appShell').hidden=true;$('loginScreen').hidden=false;
 }catch(err){notice(err.message,true);}
 finally{$('logoutButton').disabled=false;}
});
api('/auth/me').then(loggedIn).catch(()=>{$('appShell').hidden=true;$('loginScreen').hidden=false;});
