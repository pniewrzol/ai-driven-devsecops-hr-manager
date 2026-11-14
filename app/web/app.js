"use strict";
const $=id=>document.getElementById(id);
const names={VACATION:'Urlop wypoczynkowy',SICK:'Zwolnienie lekarskie',OTHER:'Inne'};
const states={PENDING:'Oczekujący',APPROVED:'Zaakceptowany',REJECTED:'Odrzucony'};
let account=null,csrfToken=null,employees=[],leaves=[],currentEmployee='',latestLeaveId=null;
const mutating=new Set(['POST','PUT','PATCH','DELETE']);
function notice(s,error=false){const el=$('feedback');el.hidden=false;el.textContent=s;el.classList.toggle('error',error);}
async function api(url,options={}){
 const method=(options.method||'GET').toUpperCase(),headers=new Headers(options.headers||{});
 if(mutating.has(method)&&csrfToken)headers.set('X-CSRF-Token',csrfToken);
 const response=await fetch(url,{...options,headers,credentials:'same-origin'});
 if(!response.ok){let data={};try{data=await response.json();}catch{}throw Error(typeof data.detail==='string'?data.detail:`Błąd HTTP ${response.status}`);}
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
function detail(leave){const box=$('detailContent');box.replaceChildren();for(const [key,value] of Object.entries({'Numer':`#${leave.id}`,'Pracownik':employeeName(leave.employee_id),'Rodzaj':names[leave.leave_type], 'Okres':`${dateText(leave.start_date)} – ${dateText(leave.end_date)}`,'Liczba dni kalendarzowych':Math.round((new Date(leave.end_date)-new Date(leave.start_date))/86400000)+1,'Status':states[leave.status],'Uwagi':leave.reason||'—'})){const line=document.createElement('p');const bold=document.createElement('strong');bold.textContent=`${key}: `;line.append(bold,document.createTextNode(String(value)));box.append(line);} $('detailDialog').showModal();}
$('closeDetails').addEventListener('click',()=>$('detailDialog').close());
function render(target,rows,approvals=false){const host=$(target);host.replaceChildren();if(!rows.length){host.append(empty(approvals?'Brak wniosków do zatwierdzenia.':'Brak wniosków.'));return;}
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
 if(account.role!=='EMPLOYEE'){const all=await api('/leaves');const allowed=all.filter(x=>x.status==='PENDING' && (account.role==='ADMIN'||x.employee_id!==account.employee_id));render('approvalRequests',allowed,true);}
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
$('leaveForm').addEventListener('submit',async e=>{e.preventDefault();const form=e.target;const payload=Object.fromEntries(new FormData(form));delete payload.newSickPdfFile;const chosenFile=$('newSickPdfFile').files[0];payload.employee_id=Number(currentEmployee);payload.reason=payload.reason||null;if(!currentEmployee){notice('Brak przypisanego pracownika.',true);return;}if(chosenFile&&chosenFile.size>5*1024*1024){notice('PDF przekracza 5 MiB.',true);return;}try{const result=await api('/leaves',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});latestLeaveId=result.id;const sick=result.leave_type==='SICK';let uploadError=null;if(sick&&chosenFile){try{await uploadPdf(result.id,chosenFile);}catch(err){uploadError=err;}}$('uploadAfter').hidden=!sick||(!uploadError&&Boolean(chosenFile));$('createdLeaveId').textContent=`#${result.id}`;form.reset();updateSickPdfField();await refresh();notice(uploadError?`Wniosek #${result.id} zapisano, ale nie udało się dodać PDF: ${uploadError.message}. Możesz spróbować ponownie poniżej.`:sick?(chosenFile?'Zapisano zwolnienie i PDF.':'Zapisano zwolnienie. PDF można dodać teraz lub później.'):'Wniosek został zapisany.',Boolean(uploadError));}catch(err){notice(err.message,true);}});
$('uploadForm').addEventListener('submit',async e=>{e.preventDefault();if(!latestLeaveId)return;const file=$('uploadFile').files[0];if(!file){notice('Wybierz PDF.',true);return;}try{await uploadPdf(latestLeaveId,file);e.target.reset();await refresh();notice('Zapisano załącznik PDF.');}catch(err){notice(err.message,true);}});
async function loggedIn(data){account=data;csrfToken=data.csrf_token;$('loginScreen').hidden=true;$('appShell').hidden=false;$('accountBadge').textContent=`${data.email} (${data.role})`;$('approvalNav').hidden=data.role==='EMPLOYEE';$('addEmployee').hidden=data.role!=='ADMIN';await refresh();}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();try{const result=await api('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});e.target.reset();$('loginError').textContent='';await loggedIn(result);}catch(err){$('loginError').textContent=err.message;}});
$('logoutButton').addEventListener('click',async()=>{try{await api('/auth/logout',{method:'POST'});}catch(err){notice(err.message,true);return;}csrfToken=null;account=null;employees=[];leaves=[];$('appShell').hidden=true;$('loginScreen').hidden=false;});
api('/auth/me').then(loggedIn).catch(()=>{$('appShell').hidden=true;$('loginScreen').hidden=false;});
