const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness(){
 const elements=new Map(),calls=[];
 class El {
   constructor(tag='div'){this.tag=tag;this.children=[];this.events={};this.textContent='';this.value='';this.dataset={};this.disabled=false;this.required=false;this.open=false;}
   addEventListener(type,listener){this.events[type]=listener;}
   replaceChildren(...children){this.children=children;}
   append(...children){this.children.push(...children);}
   reset(){this.resetCalled=true;}
   showModal(){this.open=true;}
   close(){this.open=false;}
 }
 const document={
   getElementById(id){if(!elements.has(id))elements.set(id,new El(id));return elements.get(id);},
   createElement(tag){return new El(tag);}
 };
 const fakeAccounts=[
  {id:1,email:'admin@example.test',role:'ADMIN',employee_id:null,is_active:true,identity_subject:'one'},
  {id:2,email:'manager@example.test',role:'MANAGER',employee_id:1,is_active:true,identity_subject:'two'},
 ];
 const fakeEmployees=[
  {id:1,first_name:'Marta',last_name:'Test',email:'manager@example.test',manager_account_id:null},
  {id:3,first_name:'Anna',last_name:'Test',email:'new@example.test',manager_account_id:2}
 ];
 const api=async(url,options)=>{
   calls.push({url,options});
   if(url==='/management/accounts')return fakeAccounts;
   if(url==='/management/employees/3/manager')return {employee_id:3,manager_account_id:2};
   if(url==='/management/accounts'&&options?.method==='POST')return {id:4};
   return {};
 };
 class FormDataMock{constructor(form){this.entries=form.entries||[];}*[Symbol.iterator](){yield*this.entries;}}
 const notices=[];
 const source=fs.readFileSync('app/web/admin-ui.js','utf8').replace('export function createAdminUI','function createAdminUI');
 const context=vm.createContext({document,FormData:FormDataMock});
 const factory=vm.runInContext(source+'\ncreateAdminUI;',context);
 const admin=factory({api,notice:(...args)=>notices.push(args),employeeName:id=>'Pracownik #'+id,getEmployees:()=>fakeEmployees,onChange:async()=>{}});
 // Statyczny formularz managera istnieje w HTML zanim użytkownik otworzy dialog.
 document.getElementById('managerSelect');
 return {elements,calls,notices,admin};
}
test('administrator directory renders employees and accounts from protected API',async()=>{
 const h=harness();await h.admin.refresh();
 assert.equal(h.calls[0].url,'/management/accounts');
 const employeePanel=h.elements.get('adminEmployees');
 const accountPanel=h.elements.get('adminAccounts');
 assert.equal(employeePanel.children[0].tag,'table');
 assert.equal(accountPanel.children[0].tag,'table');
 assert.equal(h.elements.get('accountEmployee').children.length,2);
});
test('HR account creation links Keycloak subject without sending passwords',async()=>{
 const h=harness();
 const role=h.elements.get('accountRole');role.value='EMPLOYEE';
 const form=h.elements.get('accountForm');
 form.entries=[['email','new@example.test'],['identity_subject','keycloak-uuid'],['role','EMPLOYEE'],['employee_id','3']];
 await form.events.submit({preventDefault(){},target:form});
 const send=h.calls.find(x=>x.url==='/management/accounts'&&x.options?.method==='POST');
 assert.ok(send);
 assert.deepEqual(JSON.parse(send.options.body),{email:'new@example.test',identity_subject:'keycloak-uuid',role:'EMPLOYEE',employee_id:3});
 assert.equal(form.resetCalled,true);
});
test('manager assignment uses protected PATCH endpoint',async()=>{
 const h=harness();await h.admin.refresh();const form=h.elements.get('managerForm');
 form.dataset.employeeId='3';
 h.elements.get('managerSelect').value='2';
 await form.events.submit({preventDefault(){},target:form});
 const send=h.calls.find(x=>x.url==='/management/employees/3/manager');
 assert.equal(send.options.method,'PATCH');
 assert.equal(JSON.parse(send.options.body).manager_account_id,2);
});
