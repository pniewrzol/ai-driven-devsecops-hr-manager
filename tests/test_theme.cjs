const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const js=fs.readFileSync(path.resolve(__dirname,'../app/web/app.js'),'utf8');
const start=js.indexOf("const themeStorageKey=");
const stop=js.indexOf("\nconst names=",start);
assert.ok(start>=0 && stop>start,'Theme implementation is present');

function setup({dark=false,stored=null}={}){
 const buttons=[0,1].map(()=>{
   const attrs={},parts={'[data-theme-icon] use':{attrs:{},setAttribute(key,value){this.attrs[key]=value}},'[data-theme-label]':{textContent:''}};
   return {attrs,parts,events:{},setAttribute:(key,value)=>attrs[key]=value,getAttribute:key=>attrs[key]??null,
     querySelector:selector=>parts[selector],addEventListener(name,handler){this.events[name]=handler}};
 });
 const storage=new Map();if(stored)storage.set('hr-leave-manager-theme',stored);
 let mediaChange;const root={dataset:{},style:{}};
 const ctx={document:{documentElement:root,querySelectorAll:()=>buttons},
   window:{localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)},
      matchMedia:()=>({matches:dark,addEventListener:(event,fn)=>mediaChange=fn})}};
 const fn=vm.runInNewContext(js.slice(start,stop)+'\n({toggleTheme,applyTheme})',ctx);
 return {root,buttons,storage,mediaChange,fn};
}
test('OS dark preference is used by default',()=>{
 const x=setup({dark:true});assert.equal(x.root.dataset.theme,'dark');
 assert.equal(x.buttons[0].attrs['aria-label'],'Zmień motyw na jasny');
 assert.equal(x.buttons[1].attrs['aria-pressed'],'true');
 for(const button of x.buttons) assert.equal(button.parts['[data-theme-icon] use'].attrs.href,'#ico-sun');
});
test('explicit light preference wins and persists across controls',()=>{
 const x=setup({dark:true,stored:'light'});
 assert.equal(x.root.dataset.theme,'light');
 x.buttons[1].events.click();
 assert.equal(x.root.dataset.theme,'dark');
 assert.equal(x.storage.get('hr-leave-manager-theme'),'dark');
 assert.equal(x.buttons[0].attrs['aria-pressed'],'true');
 assert.equal(x.buttons[1].attrs['aria-pressed'],'true');
});
test('system light changes via toggle on login',()=>{
 const x=setup();assert.equal(x.root.dataset.theme,'light');
 x.buttons[0].events.click();assert.equal(x.root.dataset.theme,'dark');
 x.buttons[0].events.click();assert.equal(x.root.dataset.theme,'light');
 for(const button of x.buttons) assert.equal(button.parts['[data-theme-icon] use'].attrs.href,'#ico-moon');
});
