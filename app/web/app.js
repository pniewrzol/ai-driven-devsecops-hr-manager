"use strict";
const $=id=>document.getElementById(id);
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
 'PDF attachments are allowed only for sick leaves':'Załączniki PDF są dozwolone tylko do zwolnień lekarskich.'
};
function translateError(message){if(translations[message])return translations[message];if(message.startsWith('Value error,'))return 'Nieprawidłowe dane formularza.';return message;}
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
  field.addEventListener('invalid',()=>field.setCustomValidity(getMessage()));
  const reset=()=>field.setCustomValidity('');
  field.addEventListener('input',reset);
  field.addEventListener('change',reset);
}
document.querySelectorAll('input, select, textarea').forEach(polishFieldValidation);

function notice(s,error=false){const el=$('feedback');el.hidden=false;el.textContent=s;el.classList.toggle('error',error);}
async function api(url,options={}){
 const method=(options.method||'GET').toUpperCase(),headers=new Headers(options.headers||{});
 if(mutating.has(method)&&csrfToken)headers.set('X-CSRF-Token',csrfToken);
 const response=await fetch(url,{...options,headers,credentials:'same-origin'});
 if(!response.ok){let data={};try{data=await response.json();}catch{}throw Error(typeof data.detail==='string'?translateError(data.detail):`Błąd HTTP ${response.status}`);}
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
 for(const leave of rows){const tr=document.createElement('tr');cell(tr,approvals?employeeName(leave.employee_id):`#${leave.id}`);cell(tr,names[leave.leave_type]||leave.leave_type);cell(tr,`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`);const state=cell(tr,'');const badge=document.createElement('span');badge.className=`pill ${leave.status}`;badge.textContent=states[leave.status];state.append(badge);const actions=cell(tr,'');actions.append(button('Szczegóły',()=>detail(leave)));
 if(approvals){if(leave.status==='PENDING'){actions.append(button('Zatwierdź',()=>decide(leave,'APPROVED')));actions.append(button('Odrzuć',()=>decide(leave,'REJECTED')));}}
 else if(leave.leave_type==='SICK'){for(const a of leave.attachments||[]){const link=document.createElement('a');link.className='linkbtn';link.textContent='Pokaż PDF';link.href=`/attachments/${a.id}`;link.target='_blank';link.rel='noopener noreferrer';actions.append(link);}if(leave.status==='PENDING'&&(account.role==='ADMIN'||account.employee_id===leave.employee_id)){actions.append(button('Dodaj PDF',()=>{$('existingPdfLeaveId').textContent=`#${leave.id}`;$('existingPdfForm').dataset.leaveId=String(leave.id);$('existingPdfDialog').showModal();}));}}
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
$('existingPdfForm').addEventListener('submit',async e=>{e.preventDefault();const file=$('existingPdfFile').files[0];const leaveId=Number(e.target.dataset.leaveId);if(!file||!leaveId)return;try{await uploadPdf(leaveId,file);$('existingPdfDialog').close();e.target.reset();await refresh();notice(`Dodano PDF do istniejącego zwolnienia #${leaveId}.`);}catch(err){notice(err.message,true);$('existingPdfDialog').close();}});
$('leaveForm').addEventListener('submit',async e=>{e.preventDefault();const form=e.target;const payload=Object.fromEntries(new FormData(form));delete payload.newSickPdfFile;const chosenFile=$('newSickPdfFile').files[0];payload.employee_id=Number(currentEmployee);payload.reason=payload.reason||null;if(!currentEmployee){notice('Brak przypisanego pracownika.',true);return;}if(chosenFile&&chosenFile.size>5*1024*1024){notice('PDF przekracza 5 MiB.',true);return;}try{const result=await api('/leaves',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});latestLeaveId=result.id;const sick=result.leave_type==='SICK';let uploadError=null;if(sick&&chosenFile){try{await uploadPdf(result.id,chosenFile);}catch(err){uploadError=err;}}$('uploadAfter').hidden=!sick||(!uploadError&&Boolean(chosenFile));$('createdLeaveId').textContent=`#${result.id}`;form.reset();updateSickPdfField();await refresh();notice(uploadError?`Wniosek #${result.id} zapisano, ale nie udało się dodać PDF: ${uploadError.message}. Możesz spróbować ponownie poniżej.`:sick?(chosenFile?'Zapisano zwolnienie i PDF.':'Zapisano zwolnienie. PDF można dodać teraz lub później.'):'Wniosek został zapisany.',Boolean(uploadError));}catch(err){notice(err.message,true);}});
$('uploadForm').addEventListener('submit',async e=>{e.preventDefault();if(!latestLeaveId)return;const file=$('uploadFile').files[0];if(!file){notice('Wybierz PDF.',true);return;}try{await uploadPdf(latestLeaveId,file);e.target.reset();await refresh();notice('Zapisano załącznik PDF.');}catch(err){notice(err.message,true);}});
async function loggedIn(data){account=data;csrfToken=data.csrf_token;$('loginScreen').hidden=true;$('appShell').hidden=false;$('accountBadge').textContent=`${data.email} (${data.role})`;$('approvalNav').hidden=data.role==='EMPLOYEE';$('adminNav').hidden=data.role!=='ADMIN';$('addEmployee').hidden=data.role!=='ADMIN';await refresh();}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();try{const result=await api('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});e.target.reset();$('loginError').textContent='';await loggedIn(result);}catch(err){$('loginError').textContent=err.message;}});
$('logoutButton').addEventListener('click',async()=>{try{await api('/auth/logout',{method:'POST'});}catch(err){notice(err.message,true);return;}csrfToken=null;account=null;employees=[];leaves=[];$('appShell').hidden=true;$('loginScreen').hidden=false;});
api('/auth/me').then(loggedIn).catch(()=>{$('appShell').hidden=true;$('loginScreen').hidden=false;});
