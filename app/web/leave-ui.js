/* Wyszukiwanie i kalendarz. Wszystkie dane pochodzą z API chronionego RBAC. */
// Polish plural form, including 12-14 (not 2-4).
function requestCountLabel(count){
 const word=count===1?'wniosek':(count%10>=2&&count%10<=4&&(count%100<12||count%100>14))?'wnioski':'wniosków';
 return count+' '+word;
}
function calendarEventClass(events){
 const active=events.filter(x=>x.status==='APPROVED'||x.status==='PENDING'||x.status==='CANCEL_REQUESTED');
 if(!active.length)return '';
 // Keep status and request type independent: two different PENDING types
 // must render as mixed, not as one generic pending event.
 const types=new Set(active.map(x=>x.leave_type));
 const statuses=new Set(active.map(x=>x.status));
 if(types.size>1||statuses.size>1)return 'has-mixed';
 if(active[0].status==='PENDING')return 'has-pending';
 const kind=active[0].leave_type;
 return kind==='VACATION'?'has-approved-vacation':kind==='SICK'?'has-approved-sick':kind==='REMOTE_WORK'?'has-approved-remote':'has-approved-other';
}
function holidayTileLabel(name){
 if(name==='Wigilia Bożego Narodzenia')return 'Wigilia';
 if(name==='Drugi dzień Bożego Narodzenia')return 'Drugi dzień świąt';
 return name;
}
// WCAG 2.5.3: start with the tile's visible label, then add context.
function calendarAccessibleLabel(day,dateString,holiday,eventCount,eventNames){
 const visible=[String(day)];
 if(holiday)visible.push(holidayTileLabel(holiday));
 if(eventCount)visible.push(requestCountLabel(eventCount));
 const context=[dateString];
 if(holiday){
   context.push('Wolne');
   if(holiday!==holidayTileLabel(holiday))context.push(holiday);
 }
 if(!eventCount)context.push('0 wniosków');
 if(eventNames.length)context.push(eventNames.join('; '));
 return visible.join(' ')+', '+context.join(', ');
}
export function createLeaveUI(deps) {
 const el = id => document.getElementById(id);
 const {api, notice, render, getAccount, getEmployees, getCurrentEmployee, dateText} = deps;
 const statuses={PENDING:'Oczekujący',APPROVED:'Zaakceptowany',REJECTED:'Odrzucony',CANCELLED:'Anulowany',CANCEL_REQUESTED:'Prośba o cofnięcie'};
 const types={VACATION:'Urlop wypoczynkowy',SICK:'Zwolnienie lekarskie',OTHER:'Inne',REMOTE_WORK:'Praca zdalna'};
 const labels=['Styczeń','Luty','Marzec','Kwiecień','Maj','Czerwiec','Lipiec','Sierpień','Wrzesień','Październik','Listopad','Grudzień'];
 const weekdays=['Pn','Wt','Śr','Cz','Pt','So','Nd'];
 let leavePage=1,approvalPage=1,historyPage=1;
 let leaveRequest=0;
 let monthYear=new Date().getFullYear(),monthNumber=new Date().getMonth()+1;
 let selectedDay=null;
 let dayRequest=0;
 const calendar=el('calendarGrid');
 calendar.addEventListener('keydown',event=>{
   if(event.altKey || event.ctrlKey || event.metaKey || event.shiftKey)return;
   const days=Array.from(calendar.querySelectorAll('.calendar-day'));
   const current=days.indexOf(event.target);
   if(current<0)return;
   const next={ArrowLeft:current-1, ArrowRight:current+1, ArrowUp:current-7,
               ArrowDown:current+7, Home:0, End:days.length-1}[event.key];
   if(next===undefined)return;
   event.preventDefault();
   days[next]?.focus();
 });
 function node(tag,text,className){
   const item=document.createElement(tag);
   if(text!==undefined)item.textContent=String(text);
   if(className)item.className=className;
   return item;
 }
 function paramsFromForm(formId){
   const params=new URLSearchParams();
   for(const [key,value] of new FormData(el(formId)))if(String(value).trim())params.set(key,String(value).trim());
   return params;
 }
 function addPager(target,data,onChange){
   const host=el(target);
   host.replaceChildren();
   const previous=node('button','‹ Poprzednia');
   previous.type='button';previous.disabled=data.page<=1;
   previous.addEventListener('click',()=>onChange(data.page-1));
   const caption=node('span','Strona '+data.page+' z '+Math.max(1,data.pages)+' · '+data.total+' wyników');
   const next=node('button','Następna ›');
   next.type='button';next.disabled=data.page>=data.pages;
   next.addEventListener('click',()=>onChange(data.page+1));
   host.append(previous,caption,next);
 }
 async function loadLeavePage(){
   const request=++leaveRequest;
   const params=paramsFromForm('leaveSearchForm');
   params.set('page',String(leavePage));
   let result;
   try{result=await api('/leaves/search?'+params.toString());}
   catch(error){if(request!==leaveRequest)return;throw error;}
   // An older navigation/refresh request must not overwrite newer filters.
   if(request!==leaveRequest)return;
   render('allRequests',result.items);
   addPager('leavePagination',result,async next=>{
     leavePage=next;
     try{await loadLeavePage();}catch(e){notice(e.message,true);}
   });
 }
 async function loadApprovalPage(){
   if(getAccount()?.role!=='MANAGER')return;
   const params=paramsFromForm('approvalSearchForm');
   params.set('page',String(approvalPage));
   params.set('page_size','20');
   params.set('status','QUEUE');
   params.set('approval_only','true');
   const [result,queue]=await Promise.all([api('/leaves/search?'+params.toString()),api('/leaves/search?approval_only=true&status=QUEUE&page_size=1')]);
   if(getAccount()?.role!=='MANAGER')return;
   el('approvalCount').textContent=String(queue.total);
   el('approvalCount').hidden=false;
   render('approvalRequests',result.items,true);
   addPager('approvalPagination',result,async next=>{
     approvalPage=next;
     try{await loadApprovalPage();}catch(e){notice(e.message,true);}
   });
   await loadApprovalHistoryPage();
 }
 async function loadApprovalHistoryPage(){
   if(getAccount()?.role!=='MANAGER')return;
   const params=paramsFromForm('approvalSearchForm');
   params.set('page',String(historyPage));
   params.set('page_size','20');
   params.set('status','FINAL');
   params.set('approval_only','true');
   const result=await api('/leaves/search?'+params.toString());
   render('approvalHistory',result.items);
   addPager('approvalHistoryPagination',result,async next=>{
     historyPage=next;
     try{await loadApprovalHistoryPage();}catch(e){notice(e.message,true);}
   });
 }
 function scopeEmployee(){
   const value=el('calendarScope').value;
   return value ? Number(value) : null;
 }
 function setScope(){
   const scope=el('calendarScope'),prior=scope.value;
   scope.replaceChildren();
   const all=node('option','Cały zespół / dostępne osoby');
   all.value='';
   if(getAccount()?.role!=='EMPLOYEE')scope.append(all);
   for(const emp of getEmployees()){
     const option=node('option',emp.first_name+' '+emp.last_name);
     option.value=String(emp.id);
     scope.append(option);
   }
   const available=Array.from(scope.options).map(x=>x.value);
   const defaultValue=getAccount()?.role==='EMPLOYEE'
     ?String(getAccount().employee_id)
     :prior||'';
   scope.value=available.includes(defaultValue)?defaultValue:available[0]||'';
   const entitlementEmployee=el('entitlementEmployee');
   const previous=entitlementEmployee.value;
   entitlementEmployee.replaceChildren();
   const placeholder=node('option','Wybierz pracownika');placeholder.value='';
   entitlementEmployee.append(placeholder);
   for(const emp of getEmployees()){
     const option=node('option',emp.first_name+' '+emp.last_name);
     option.value=String(emp.id);entitlementEmployee.append(option);
   }
   entitlementEmployee.value=getEmployees().some(e=>String(e.id)===previous)?previous:'';
 }
 function monthBounds(){
   const first=String(monthYear)+'-'+String(monthNumber).padStart(2,'0')+'-01';
   const lastDay=new Date(monthYear,monthNumber,0).getDate();
   const last=String(monthYear)+'-'+String(monthNumber).padStart(2,'0')+'-'+String(lastDay).padStart(2,'0');
   return {first,last,lastDay};
 }
 function eventName(leave){
   const employee=getEmployees().find(x=>x.id===leave.employee_id);
   return (employee?employee.first_name+' '+employee.last_name:'Pracownik #'+leave.employee_id)
      +' · '+(types[leave.leave_type]||leave.leave_type)+' · '+(statuses[leave.status]||leave.status);
 }
 async function showDay(dateString,daysOff,embeddedRows){
   const host=el('calendarDayDetails');
   host.replaceChildren(node('h3',dateText(dateString)));
   const holidays=daysOff.filter(x=>x.date===dateString);
   for(const day of holidays)host.append(node('p',day.name+' ('+(day.type==='STATUTORY'?'święto ustawowe':'dzień dodatkowy')+')'));
   const rows=embeddedRows||[];
   if(!rows.length)host.append(node('p','Brak wniosków w tym dniu.'));
   for(const leave of rows)host.append(node('p',eventName(leave)));
   selectedDay=dateString;
 }
 async function loadCalendar(){
   if(!getAccount())return;
   const {first,last,lastDay}=monthBounds();
   const scope=scopeEmployee();
   const monthParams=new URLSearchParams({year:String(monthYear),month:String(monthNumber)});
   const leaveParams=new URLSearchParams({date_from:first,date_to:last,page_size:'100',sort_by:'start_date',direction:'asc'});
   if(scope!==null){monthParams.set('employee_id',String(scope));leaveParams.set('employee_id',String(scope));}
   const [meta,listing]=await Promise.all([
      api('/calendar/month?'+monthParams.toString()),
      api('/leaves/search?'+leaveParams.toString())
   ]);
   el('calendarLabel').textContent=labels[monthNumber-1]+' '+monthYear;
   const grid=el('calendarGrid');grid.replaceChildren();dayRequest++;
   for(const label of weekdays)grid.append(node('div',label,'calendar-weekday'));
   const leading=(new Date(monthYear,monthNumber-1,1).getDay()+6)%7;
   for(let index=0;index<leading;index++)grid.append(node('div','','calendar-empty'));
   const daysOff=meta.days_off||[];
   for(let day=1;day<=lastDay;day++){
     const dateString=String(monthYear)+'-'+String(monthNumber).padStart(2,'0')+'-'+String(day).padStart(2,'0');
     const dayOff=daysOff.find(x=>x.date===dateString);
     const events=listing.items.filter(x=>x.start_date<=dateString&&x.end_date>=dateString);
     const button=node('button',String(day),'calendar-day');
     button.type='button';
     button.dataset.date=dateString;
     if(new Date(monthYear,monthNumber-1,day).getDay()%6===0)button.classList.add('is-weekend');
     if(dayOff)button.classList.add('is-dayoff');
     const eventClass=calendarEventClass(events);
     if(eventClass)button.classList.add(eventClass);
     button.setAttribute('aria-pressed',String(selectedDay===dateString));
     if(selectedDay===dateString)button.classList.add('is-selected');
     if(dayOff){
       const holiday=node('span',holidayTileLabel(dayOff.name),'calendar-indicator calendar-holiday-name');
       holiday.title=dayOff.name;
       button.append(' ',holiday);
     }
     if(events.length){
       const count=node('span',requestCountLabel(events.length),'calendar-indicator calendar-count');
       count.dataset.count=String(events.length);
       button.append(' ',count);
     }
     button.setAttribute('aria-label',calendarAccessibleLabel(day,dateString,dayOff?.name,events.length,events.map(eventName)));
     button.addEventListener('click',async()=>{
       const request=++dayRequest;
       const params=new URLSearchParams({date_from:dateString,date_to:dateString,page_size:'100'});
       if(scope!==null)params.set('employee_id',String(scope));
       try{
         const exact=await api('/leaves/search?'+params.toString());
         if(request!==dayRequest || !button.isConnected)return;
         for(const old of grid.querySelectorAll('.is-selected')){
           old.classList.remove('is-selected');
           old.setAttribute('aria-pressed','false');
         }
         button.classList.add('is-selected');
         button.setAttribute('aria-pressed','true');
         await showDay(dateString,daysOff,exact.items);
         if(exact.pages>1)el('calendarDayDetails').append(node('p','Wyświetlono pierwsze 100 wniosków. Pozostałe znajdziesz w filtrowanej liście.')); 
       }catch(e){if(request===dayRequest)notice(e.message,true);}
     });
     grid.append(button);
   }
   for(const old of grid.parentNode.querySelectorAll('.calendar-limited'))old.remove();
   if(listing.pages>1)grid.after(node('p','Wyświetlono oznaczenia pierwszych 100 wniosków. Użyj filtrów dla pełnej listy.','calendar-limited'));
   const info=el('calendarBalance');info.replaceChildren();
   if(meta.balance){
     const x=meta.balance;
     info.append(node('strong','Limit '+x.year+': '+x.limit_days+' dni | Zatwierdzone: '+x.approved_days+' | Oczekujące: '+x.pending_days+' | Dostępne: '+x.available_days));
   }else{
     info.append(node('span','Wybierz pracownika, aby sprawdzić jego limit urlopowy.'));
   }
   if(selectedDay&&selectedDay>=first&&selectedDay<=last)await showDay(selectedDay,daysOff,listing.items.filter(x=>x.start_date<=selectedDay&&x.end_date>=selectedDay));
   else{selectedDay=null;el('calendarDayDetails').replaceChildren(node('p','Wybierz dzień, aby zobaczyć szczegóły.'));}
   el('calendarAdmin').hidden=getAccount().role!=='ADMIN';
   if(getAccount().role==='ADMIN')renderExtraDays(daysOff);
 }
 function renderExtraDays(days){
   const host=el('dayOffList');host.replaceChildren(node('h3','Dodatkowe dni wolne w tym miesiącu'));
   const extra=days.filter(x=>x.type==='ORGANIZATION');
   if(!extra.length)host.append(node('p','Brak dodatkowych dni wolnych.'));
   for(const day of extra){
     const row=node('div',undefined,'day-off-row');
     row.append(node('span',dateText(day.date)+' — '+day.name));
     const remove=node('button','Usuń');remove.type='button';
     remove.addEventListener('click',async()=>{
       if(!window.confirm('Usunąć dodatkowy dzień wolny '+day.date+'?'))return;
       try{await api('/calendar/days-off/'+day.id,{method:'DELETE'});await loadCalendar();notice('Usunięto dzień wolny.');}
       catch(e){notice(e.message,true);}
     });
     row.append(remove);host.append(row);
   }
 }
 el('leaveSearchForm').addEventListener('submit',async e=>{
   e.preventDefault();leavePage=1;try{await loadLeavePage();}catch(err){notice(err.message,true);}
 });
 el('leaveSearchForm').addEventListener('reset',()=>{leavePage=1;leaveRequest++;window.setTimeout(()=>loadLeavePage().catch(e=>notice(e.message,true)),0);});
 el('approvalSearchForm').addEventListener('submit',async e=>{
   e.preventDefault();approvalPage=1;historyPage=1;try{await loadApprovalPage();}catch(err){notice(err.message,true);}
 });
 el('approvalSearchForm').addEventListener('reset',()=>{approvalPage=1;historyPage=1;window.setTimeout(()=>loadApprovalPage().catch(e=>notice(e.message,true)),0);});
 el('calendarScope').addEventListener('change',()=>loadCalendar().catch(e=>notice(e.message,true)));
 el('calendarPrev').addEventListener('click',()=>{
   monthNumber--;if(monthNumber===0){monthNumber=12;monthYear--;}
   if(monthYear<2000){monthYear=2000;monthNumber=1;}
   selectedDay=null;loadCalendar().catch(e=>notice(e.message,true));
 });
 el('calendarNext').addEventListener('click',()=>{
   monthNumber++;if(monthNumber===13){monthNumber=1;monthYear++;}
   if(monthYear>2100){monthYear=2100;monthNumber=12;}
   selectedDay=null;loadCalendar().catch(e=>notice(e.message,true));
 });
 el('dayOffForm').addEventListener('submit',async e=>{
   e.preventDefault();
   const payload=Object.fromEntries(new FormData(e.target));
   try{
     await api('/calendar/days-off',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
     e.target.reset();await loadCalendar();notice('Dodano dodatkowy dzień wolny.');
   }catch(error){notice(error.message,true);}
 });
 el('entitlementForm').elements.year.value=String(new Date().getFullYear());
 el('entitlementForm').addEventListener('submit',async e=>{
   e.preventDefault();
   const employeeId=Number(new FormData(e.target).get('employee_id'));
   if(!employeeId){notice('Wybierz pracownika dla limitu.',true);return;}
   const form=new FormData(e.target);
   try{
     await api('/calendar/entitlements/'+employeeId+'/'+form.get('year'),{
       method:'PUT',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({days:Number(form.get('days'))})
     });
     await loadCalendar();notice('Zapisano limit urlopowy.');
   }catch(error){notice(error.message,true);}
 });
 return {loadLeavePage,loadApprovalPage,loadCalendar,setScope};
}
