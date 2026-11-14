'use strict';
const $ = (id) => document.getElementById(id);
const names = {VACATION:'Urlop wypoczynkowy',SICK:'Zwolnienie lekarskie',OTHER:'Inne'};
const statusNames = {PENDING:'Oczekujący',APPROVED:'Zaakceptowany',REJECTED:'Odrzucony'};
let employees = [], leaves = [], currentEmployee = '', latestLeaveId = null;
let csrfToken = null;
const mutatingMethods = new Set(['POST','PUT','PATCH','DELETE']);

const message = (text, error=false) => {const box=$('feedback');box.hidden=false;box.textContent=text;box.classList.toggle('error',error);};
async function api(path, options={}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});
  if (mutatingMethods.has(method) && csrfToken) headers.set('X-CSRF-Token', csrfToken);
  const res=await fetch(path,{...options,credentials:'same-origin',headers}); if(!res.ok){let detail;try{detail=(await res.json()).detail;}catch{};throw new Error(typeof detail==='string'?detail:`Błąd żądania: ${res.status}`);} if (res.status === 204 || res.status === 205) return null; return res.json(); }
function showSection(section){document.querySelectorAll('.section').forEach(n=>n.classList.toggle('active',n.id===section));document.querySelectorAll('.nav').forEach(n=>n.classList.toggle('active',n.dataset.section===section));$('feedback').hidden=true;}
document.querySelectorAll('[data-section]').forEach(n=>n.addEventListener('click',()=>showSection(n.dataset.section)));
document.querySelectorAll('[data-goto]').forEach(n=>n.addEventListener('click',()=>showSection(n.dataset.goto)));
const dateText = v => v ? new Date(`${v}T12:00:00`).toLocaleDateString('pl-PL') : '—';
function makeCell(row, text){const cell=document.createElement('td');cell.textContent=text;row.append(cell);return cell;}
function drawList(target, items){
 const holder=$(target);holder.replaceChildren();
 if(!currentEmployee){const empty=document.createElement('div');empty.className='empty';empty.innerHTML='<strong>Wybierz pracownika testowego</strong>Wybierz osobę w prawym górnym rogu, aby wyświetlić wnioski.';holder.append(empty);return;}
 if(!items.length){const empty=document.createElement('div');empty.className='empty';empty.innerHTML='<strong>Brak wniosków</strong>Utwórz pierwszy wniosek, aby rozpocząć.';holder.append(empty);return;}
 const table=document.createElement('table');table.className='table';const head=document.createElement('thead');const hr=document.createElement('tr');['Numer','Rodzaj','Termin','Status','Dokument'].forEach(x=>{const th=document.createElement('th');th.textContent=x;hr.append(th);});head.append(hr);table.append(head);
 const body=document.createElement('tbody');items.forEach(item=>{
  const row=document.createElement('tr');makeCell(row,`#${item.id}`);makeCell(row,names[item.leave_type]||item.leave_type);makeCell(row,`${dateText(item.start_date)} – ${dateText(item.end_date)}`);
  const state=makeCell(row,'');const pill=document.createElement('span');pill.className=`pill ${item.status}`;pill.textContent=statusNames[item.status]||item.status;state.append(pill);
  const file=makeCell(row,'');
  (item.attachments||[]).forEach((attachment,index)=>{
   const link=document.createElement('a');link.className='linkbtn';link.href=`/attachments/${encodeURIComponent(attachment.id)}`;link.target='_blank';link.rel='noopener noreferrer';link.textContent=index===0?'Pokaż PDF':`Pokaż PDF ${index+1}`;link.title=attachment.original_filename;file.append(link);
  });
  const button=document.createElement('button');button.className='linkbtn';button.textContent='Dodaj PDF';button.addEventListener('click',()=>{showSection('new');$('uploadAfter').hidden=false;latestLeaveId=item.id;$('createdLeaveId').textContent=`#${item.id}`;});file.append(button);body.append(row);
 });table.append(body);holder.append(table);
}
async function refreshLeaves(){
 if(!currentEmployee){leaves=[];}else{
  const items=await api(`/leaves?employee_id=${encodeURIComponent(currentEmployee)}`);
  leaves=await Promise.all(items.map(async leave=>({...leave,attachments:await api(`/leaves/${leave.id}/attachments`)})));
 }
 $('countTotal').textContent=leaves.length;$('countPending').textContent=leaves.filter(x=>x.status==='PENDING').length;$('countApproved').textContent=leaves.filter(x=>x.status==='APPROVED').length;drawList('recentRequests',leaves.slice(-5).reverse());drawList('allRequests',leaves.slice().reverse());
}
async function refreshEmployees(selectId){employees=await api('/employees');const el=$('employeeSelect');el.replaceChildren();const placeholder=document.createElement('option');placeholder.value='';placeholder.textContent='Wybierz pracownika';el.append(placeholder);employees.forEach(e=>{const opt=document.createElement('option');opt.value=String(e.id);opt.textContent=`${e.first_name} ${e.last_name}`;el.append(opt);});const prior=selectId||currentEmployee;currentEmployee=employees.some(e=>String(e.id)===prior)?prior:'';el.value=currentEmployee;await refreshLeaves();}
$('employeeSelect').addEventListener('change',async e=>{currentEmployee=e.target.value;try{await refreshLeaves();}catch(err){message(err.message,true);}});
$('addEmployee').addEventListener('click',()=>$('employeeDialog').showModal());$('cancelEmployee').addEventListener('click',()=>$('employeeDialog').close());
$('employeeForm').addEventListener('submit',async e=>{e.preventDefault();const form=e.target;const payload=Object.fromEntries(new FormData(form));try{const employee=await api('/employees',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});$('employeeDialog').close();form.reset();await refreshEmployees(String(employee.id));message('Dodano pracownika testowego.');}catch(err){message(err.message,true);$('employeeDialog').close();}});
$('leaveForm').addEventListener('submit',async e=>{e.preventDefault();if(!currentEmployee){message('Najpierw wybierz lub dodaj pracownika testowego.',true);return;}const form=e.target;const payload=Object.fromEntries(new FormData(form));payload.employee_id=Number(currentEmployee);if(!payload.reason)payload.reason=null;if(payload.end_date<payload.start_date){message('Data zakończenia nie może poprzedzać daty rozpoczęcia.',true);return;}try{const leave=await api('/leaves',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});latestLeaveId=leave.id;$('createdLeaveId').textContent=`#${leave.id}`;$('uploadAfter').hidden=false;form.reset();await refreshLeaves();message(`Zapisano wniosek #${leave.id}. Możesz teraz dodać PDF.`);}catch(err){message(err.message,true);}});
$('uploadForm').addEventListener('submit',async e=>{e.preventDefault();if(!latestLeaveId)return;const file=$('uploadFile').files[0];if(!file){message('Wybierz plik PDF.',true);return;}const body=new FormData();body.append('file',file);try{await api(`/leaves/${latestLeaveId}/attachments`,{method:'POST',body});e.target.reset();await refreshLeaves();message('Załącznik dodany do wniosku. W zakładce Moje wnioski możesz kliknąć Pokaż PDF.');}catch(err){message(err.message,true);}});
async function enterPortal(auth) {
  csrfToken=auth.csrf_token;
  $('loginScreen').hidden=true;
  $('appShell').hidden=false;
  await refreshEmployees();
  if (auth.employee_id && employees.some(e=>e.id===auth.employee_id)) {
    currentEmployee=String(auth.employee_id);
    $('employeeSelect').value=currentEmployee;
    await refreshLeaves();
  }
}
$('loginForm').addEventListener('submit',async e=>{
  e.preventDefault();
  const payload=Object.fromEntries(new FormData(e.target));
  try {
    const auth=await api('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    e.target.reset(); $('loginError').textContent='';
    await enterPortal(auth);
  } catch(err) { $('loginError').textContent=err.message; }
});
$('logoutButton').addEventListener('click',async ()=>{
  try { await api('/auth/logout',{method:'POST'}); }
  catch(err) { message(err.message,true); return; }
  csrfToken=null; employees=[];leaves=[];currentEmployee='';
  $('appShell').hidden=true; $('loginScreen').hidden=false;
});
api('/auth/me').then(enterPortal).catch(()=>{
  $('appShell').hidden=true; $('loginScreen').hidden=false;
});
