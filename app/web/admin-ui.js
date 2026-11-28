// Administrator HR: zarządzanie pracownikami i powiązaniami Keycloak, bez haseł.
export function createAdminUI({api, notice, employeeName, getEmployees, onChange}) {
 const $=id=>document.getElementById(id);
 let accounts=[];
 const roles={ADMIN:'Administrator',MANAGER:'Manager',EMPLOYEE:'Pracownik'};
 function field(row,value){const td=document.createElement('td');td.textContent=String(value??'—');row.append(td);return td;}
 function action(row,label,fn){const td=document.createElement('td');const button=document.createElement('button');button.type='button';button.className='linkbtn';button.textContent=label;button.addEventListener('click',fn);td.append(button);row.append(td);}
 function renderTable(host,headings,items,renderRow){
   const el=$(host);el.replaceChildren();if(!items.length){const p=document.createElement('p');p.className='empty';p.textContent='Brak danych.';el.append(p);return;}
   const table=document.createElement('table');table.className='table';const head=document.createElement('thead');const tr=document.createElement('tr');
   for(const name of headings){const th=document.createElement('th');th.textContent=name;tr.append(th);}
   head.append(tr);table.append(head);const body=document.createElement('tbody');
   for(const item of items){const row=document.createElement('tr');renderRow(row,item);body.append(row);}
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
   const staff=getEmployees(),byId=new Map(accounts.map(a=>[a.id,a]));
   renderTable('adminEmployees',['ID','Pracownik','E-mail','Manager','Działania'],staff,(row,e)=>{
     field(row,e.id);field(row,e.first_name+' '+e.last_name);field(row,e.email);
     field(row,byId.get(e.manager_account_id)?.email||'Nieprzypisany');
     action(row,'Przypisz managera',()=>openManager(e));
   });
   renderTable('adminAccounts',['ID','E-mail','Rola','Pracownik','Keycloak','Stan'],accounts,(row,a)=>{
     field(row,a.id);field(row,a.email);field(row,roles[a.role]||a.role);
     field(row,a.employee_id?employeeName(a.employee_id):'—');
     field(row,a.identity_subject?'Powiązane':'Brak powiązania');
     field(row,a.is_active?'Aktywne':'Nieaktywne');
   });
   const linked=new Set(accounts.map(a=>a.employee_id).filter(Boolean));
   selectOptions($('accountEmployee'),staff.filter(e=>!linked.has(e.id)).map(e=>[e.id,e.first_name+' '+e.last_name+' — '+e.email]),'Wybierz pracownika');
   roleChanged();
 }
 function attach(){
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
 return {refresh};
}
