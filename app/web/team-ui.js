/* Kierownik widzi wyłącznie swój zespół: dane pochodzą z chronionego API. */
export function createTeamUI({api,notice}){
 const el=id=>document.getElementById(id);
 function node(tag,text,className){
  const element=document.createElement(tag);
  if(text!==undefined)element.textContent=String(text);
  if(className)element.className=className;
  return element;
 }
 function todayLocal(){
  const today=new Date();
  const y=today.getFullYear(),m=String(today.getMonth()+1).padStart(2,'0'),d=String(today.getDate()).padStart(2,'0');
  return y+'-'+m+'-'+d;
 }
 async function load(){
  const day=el('teamDay');
  if(!day.value)day.value=todayLocal();
  const generation=day.value;
  const data=await api('/team/availability?'+new URLSearchParams({day:generation}).toString());
  if(day.value!==generation)return;
  const host=el('teamAvailability');
  host.replaceChildren();
  const summary=node('div',undefined,'team-summary');
  for(const [key,title] of [
   ['ON_SITE_PLANNED','Planowo w pracy'],
   ['REMOTE_PLANNED','Praca zdalna'],
   ['ABSENT_VACATION','Urlop'],
   ['ABSENT_SICK','Chorobowe'],
   ['ABSENT_OTHER','Inna nieobecność'],
   ['DAY_OFF','Dzień wolny'],
  ]){
   const item=node('div',undefined,'team-summary-item');
   const count=node('strong',data.summary[key]||0);
   item.append(count,node('span',title));summary.append(item);
  }
  host.append(summary);
  const note=node('p',data.note,'team-availability-note');host.append(note);
  if(!data.employees.length){
   host.append(node('p','Brak aktywnych pracowników przypisanych do tego zespołu.','empty'));
   return;
  }
  const table=node('table',undefined,'table team-table');
  const thead=node('thead'),header=node('tr');
  for(const title of ['Pracownik','Planowana dostępność'])header.append(node('th',title));
  thead.append(header);table.append(thead);
  const body=node('tbody');
  for(const employee of data.employees){
   const row=node('tr'),name=node('td',employee.name),status=node('td');
   const badge=node('span',employee.status_label,'team-status '+employee.status);
   status.append(badge);row.append(name,status);body.append(row);
  }
  table.append(body);host.append(table);
 }
 el('teamDay').addEventListener('change',()=>load().catch(e=>notice(e.message,true)));
 el('teamRefresh').addEventListener('click',()=>load().catch(e=>notice(e.message,true)));
 return {load,reset(){el('teamAvailability').replaceChildren();}};
}
