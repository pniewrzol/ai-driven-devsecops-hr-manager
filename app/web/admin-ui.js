// Administrator HR: zarządzanie pracownikami i powiązaniami Keycloak, bez haseł.
export function createAdminUI({api, notice, employeeName, getEmployees, onChange, openSecurity}) {
 const $=id=>document.getElementById(id);
 let accounts=[];
 const roles={ADMIN:'Administrator',MANAGER:'Manager',HR:'Kadry i płace',EMPLOYEE:'Pracownik'};
 function field(row,value){const td=document.createElement('td');td.textContent=String(value??'—');row.append(td);return td;}
 function action(row,label,fn){const td=document.createElement('td');const button=document.createElement('button');button.type='button';button.className='linkbtn';button.textContent=label;button.addEventListener('click',fn);td.append(button);row.append(td);}
 function renderTable(host,headings,items,renderRow){
   const el=$(host);
   el.replaceChildren();
   el.tabIndex=items.length ? 0 : -1;
   if(!items.length){const p=document.createElement('p');p.className='empty';p.textContent='Brak danych.';el.append(p);return;}
   const table=document.createElement('table');table.className='table';const head=document.createElement('thead');const tr=document.createElement('tr');
   for(const name of headings){const th=document.createElement('th');th.scope='col';th.textContent=name;tr.append(th);}
   head.append(tr);table.append(head);const body=document.createElement('tbody');
   for(const item of items){
     const row=document.createElement('tr');
     renderRow(row,item);
     Array.from(row.children).forEach((cell,index)=>{cell.dataset.label=headings[index];});
     body.append(row);
   }
   table.append(body);el.append(table);
 }
 function selectOptions(el,items,placeholder){
   el.replaceChildren();const blank=document.createElement('option');blank.value='';blank.textContent=placeholder;el.append(blank);
   for(const [value,name] of items){const option=document.createElement('option');option.value=String(value);option.textContent=name;el.append(option);}
 }
 function roleChanged(){
   const admin=$('accountRole').value==='ADMIN',employee=$('accountEmployee');
   employee.disabled=admin;employee.required=!admin;if(admin)employee.value='';
 }
 function openManager(person){
   const managers=accounts.filter(a=>a.role==='MANAGER'&&a.is_active);
   $('managerForm').dataset.employeeId=String(person.id);
   $('managerEmployeeLabel').textContent=person.first_name+' '+person.last_name;
   selectOptions($('managerSelect'),managers.map(a=>[a.id,a.email]),'Nieprzypisany');
   $('managerSelect').value=person.manager_account_id===null?'':String(person.manager_account_id);
   $('managerDialog').showModal();
 }
 async function refresh(){
   accounts=await api('/management/accounts');
   const audit=await api('/management/audit');
   renderTable('adminAudit',['Czas UTC','Wykonawca ID','Cel','Operacja','Pola'],Array.isArray(audit)?audit:[],(row,a)=>{
     field(row,a.created_at);field(row,a.actor_id);field(row,a.target_type+' #'+a.target_id);field(row,a.action);field(row,a.changed_fields.join(', '));
   });
   const staff=getEmployees(),byId=new Map(accounts.map(a=>[a.id,a]));
   renderTable('adminEmployees',['ID','Pracownik','E-mail','Manager','Działania','Edycja'],staff,(row,e)=>{
     field(row,e.id);field(row,e.first_name+' '+e.last_name);field(row,e.email);
     field(row,byId.get(e.manager_account_id)?.email||'Nieprzypisany');
     action(row,'Przypisz managera',()=>openManager(e));
     action(row,'Edytuj pracownika',()=>openEmployeeEdit(e));
   });
   renderTable('adminAccounts',['ID','E-mail','Rola','Pracownik','Keycloak','Stan','Działania','IAM'],accounts,(row,a)=>{
     field(row,a.id);field(row,a.email);field(row,roles[a.role]||a.role);
     field(row,a.employee_id?employeeName(a.employee_id):'—');
     field(row,a.identity_subject?'Powiązane':'Brak powiązania');
     field(row,a.is_active?'Aktywne':'Nieaktywne');
     action(row,'Edytuj konto',()=>openAccountEdit(a));
     if(a.identity_subject)action(row,'Bezpieczeństwo',()=>openSecurity(a));else field(row,'—');
   });
   const linked=new Set(accounts.map(a=>a.employee_id).filter(Boolean));
   selectOptions($('accountEmployee'),staff.filter(e=>!linked.has(e.id)).map(e=>[e.id,e.first_name+' '+e.last_name+' — '+e.email]),'Wybierz pracownika');
   roleChanged();
 }
 function openAccountEdit(a){
   $('editAccountForm').dataset.accountId=String(a.id);
   $('editAccountEmail').value=a.email;
   $('editAccountRole').value=a.role;
   $('editAccountPhone').value=a.contact_phone||'';
   $('editAccountContact').value=a.contact_email||'';
   $('editAccountActive').checked=a.is_active;
   $('editAccountDialog').showModal();
 }
 function openEmployeeEdit(e){
   $('editEmployeeForm').dataset.employeeId=String(e.id);
   $('editFirstName').value=e.first_name;$('editLastName').value=e.last_name;
   $('editEmployeeEmail').value=e.email;
   $('editEmployeeDialog').showModal();
 }
 function attach(){
   $('cancelEditAccount').addEventListener('click',()=>$('editAccountDialog').close());
   $('cancelEditEmployee').addEventListener('click',()=>$('editEmployeeDialog').close());
   $('editAccountForm').addEventListener('submit',async e=>{
     e.preventDefault();
     const id=Number(e.target.dataset.accountId);
     try{
       await api('/management/accounts/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},
         body:JSON.stringify({role:$('editAccountRole').value,is_active:$('editAccountActive').checked,
           contact_phone:$('editAccountPhone').value||null,contact_email:$('editAccountContact').value||null})});
       $('editAccountDialog').close();await onChange();await refresh();notice('Zapisano konto HR.');
     }catch(error){notice(error.message,true);}
   });
   $('editEmployeeForm').addEventListener('submit',async e=>{
     e.preventDefault();
     const id=Number(e.target.dataset.employeeId);
     try{
       await api('/management/employees/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},
         body:JSON.stringify({first_name:$('editFirstName').value,last_name:$('editLastName').value})});
       $('editEmployeeDialog').close();await onChange();await refresh();notice('Zapisano dane pracownika.');
     }catch(error){notice(error.message,true);}
   });
   $('adminAddEmployee').addEventListener('click',()=>$('employeeDialog').showModal());
   $('adminAddAccount').addEventListener('click',()=>$('accountDialog').showModal());
   $('cancelAccount').addEventListener('click',()=>$('accountDialog').close());
   $('cancelManager').addEventListener('click',()=>$('managerDialog').close());
   $('accountRole').addEventListener('change',roleChanged);
   roleChanged();
   $('accountForm').addEventListener('submit',async e=>{
     e.preventDefault();
     const form=e.target,data=Object.fromEntries(new FormData(form));
     data.employee_id=data.role==='ADMIN'?null:Number(data.employee_id);
     if(data.role!=='ADMIN'&&!data.employee_id){notice('Wybierz pracownika.',true);return;}
     try{
       await api('/management/accounts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
       $('accountDialog').close();form.reset();await onChange();await refresh();
       notice('Utworzono konto HR powiązane z istniejącą tożsamością Keycloak.');
     }catch(error){notice(error.message,true);}
   });
   $('managerForm').addEventListener('submit',async e=>{
     e.preventDefault();
     const id=Number(e.target.dataset.employeeId),value=$('managerSelect').value;
     try{
       await api('/management/employees/'+id+'/manager',{method:'PATCH',
         headers:{'Content-Type':'application/json'},
         body:JSON.stringify({manager_account_id:value?Number(value):null})});
       $('managerDialog').close();await onChange();await refresh();
       notice('Zapisano przypisanie managera.');
     }catch(error){notice(error.message,true);}
   });
 }
 attach();
 return {refresh,reset(){accounts=[];}};
}
