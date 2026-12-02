import {terminalHeaders} from './terminal-session.js';
import {setUIText} from './i18n.js';
import {announced} from './manager-entry.js';
// Programs on this computer (Retis MAS Manager and the components it runs): found by Bonjour, used at once, no pairing.
const REFRESH_MS=15000;
const el=(tag,text,translate=false)=>{const node=document.createElement(tag);if(text!==undefined){if(translate)setUIText(node,text);else node.textContent=text;}return node;};
async function api(path,body){const response=await fetch('/api/local-resources'+path,{method:body===undefined?'GET':'POST',credentials:'same-origin',headers:terminalHeaders({'Content-Type':'application/json'}),body:body===undefined?undefined:JSON.stringify(body)});const value=await response.json().catch(()=>({}));if(!response.ok)throw Error(value.detail||'Local resource unavailable.');return value;}
async function refresh(root,scan=false){
 const status=root.querySelector('[data-local-status]');
 // Discovery can take a few seconds: the section says it is loading rather than stay blank.
 const first=!root.dataset.loaded;if(first)setUIText(status,'Loading…');
 try{
  const value=await api(scan?'/scan':'',scan?{}:undefined);const list=root.querySelector('[data-local-list]');list.replaceChildren();
  if(first){root.dataset.loaded='true';}
  status.replaceChildren();
  // Only what runs on this device. Another computer's components, paired with this device or reached through Plaza,
  // are listed with the agents, named for where they run (LLM@AlvinMini1) (Alvin, 2026-12-01).
  value.resources=value.resources.filter(row=>!row.relay&&!row.paired);
  for(const row of value.resources){
   const state=el('small');state.dataset.localState='running';state.append(row.kind,' · ',el('span','Running',true));
   if(row.computer)state.append(' · ',row.computer);
   const line=el('div');line.className='setting-row';const label=el('span');label.append(el('strong',row.name),state);line.append(label);list.append(line);
  }
  if(!value.resources.length)setUIText(status,value.status==='unavailable'?'Bonjour is unavailable on this computer.':'Nothing runs on this computer yet. Start components in Retis MAS Manager.');
 }catch(error){root.dataset.loaded='true';setUIText(status,error.message);}
}
// Other computers this device paired with (paired_computers.py): found on this network, asked to pair, approved there.
async function paired(path='',method='GET'){
 const response=await fetch('/api/paired-computers'+path,{method,credentials:'same-origin',headers:terminalHeaders({'Content-Type':'application/json'}),body:method==='POST'?'{}':undefined});
 const value=await response.json().catch(()=>({}));
 if(!response.ok)throw Object.assign(Error(value.detail||'Unavailable.'),{status:response.status});
 return value;
}
/** One request to a computer: its line says it is asking and for how long, in seconds, until the computer answers. */
async function asking(status,name,work){
 const started=Date.now(),tick=()=>setUIText(status,'Asking {0}… {1} s',name,Math.floor((Date.now()-started)/1000));
 tick();const counter=setInterval(tick,1000);
 try{return await work();}finally{clearInterval(counter);}
}
async function refreshPaired(root){
 const box=root.querySelector('[data-paired-computers]');if(!box)return;
 const list=box.querySelector('[data-paired-list]'),status=box.querySelector('[data-paired-status]');
 let value;
 try{value=await paired();}catch(error){box.hidden=error.status===404;if(!box.hidden)setUIText(status,error.message);return;}
 box.hidden=false;
 const act=async(computer,path,method)=>{
  try{await asking(status,computer.name,()=>paired(path,method));status.replaceChildren();}
  catch(error){setUIText(status,error.message);}
  await refreshPaired(root);await refresh(root);
 };
 const rows=[],byId=new Map((value.computers||[]).map(computer=>[computer.id,computer]));
 for(const computer of value.computers||[]){
  const line=el('div');line.className='setting-row';const label=el('span'),state=el('small');
  if(computer.state==='approved')state.append(el('span',computer.online===false?'Not answering':'Paired as {0}',true));
  else if(computer.state==='pending')state.append(el('span','Waiting for approval',true));
  else state.append(el('span',computer.state==='denied'?'Denied':computer.state==='revoked'?'Revoked':computer.state,true));
  if(computer.state==='approved'&&computer.online!==false)setUIText(state.lastChild,'Paired as {0}',computer.role||'');
  label.append(el('strong',computer.name),state);
  if(computer.code){const code=el('small');setUIText(code,'Code {0}: check that {1} shows the same code, then approve this device there.',computer.code.slice(0,3)+' '+computer.code.slice(3),computer.name);label.append(code);}
  const buttons=el('span');
  if(computer.state==='pending'){const check=el('button','Check',true);check.type='button';check.onclick=()=>act(computer,'/'+computer.id+'/check','POST');buttons.append(check);}
  if(['denied','revoked'].includes(computer.state)){const again=el('button','Pair',true);again.type='button';again.onclick=()=>act(computer,'/'+computer.id+'/ask','POST');buttons.append(again);}
  const forget=el('button','Forget',true);forget.type='button';forget.onclick=()=>act(computer,'/'+computer.id,'DELETE');buttons.append(forget);
  line.append(label,buttons);rows.push(line);
 }
 for(const found of value.found||[]){
  if(byId.has(found.id))continue;
  const line=el('div');line.className='setting-row';const label=el('span');label.append(el('strong',found.name));
  const pair=el('button','Pair',true);pair.type='button';pair.onclick=()=>act(found,'/'+found.id+'/ask','POST');
  line.append(label,pair);rows.push(line);
 }
 list.replaceChildren(...rows);
 if(!rows.length)setUIText(status,'No other computer is sharing on this network.');else if(status.dataset.uiKey==='No other computer is sharing on this network.')status.replaceChildren();
}
const observer=new MutationObserver(()=>{
 for(const root of document.querySelectorAll('[data-local-resources]:not([data-ready])')){
  root.dataset.ready='true';root.querySelector('[data-local-scan]').addEventListener('click',()=>{refresh(root,true);refreshPaired(root);});refresh(root);refreshPaired(root);
  // Open Retis MAS Manager: its page opens only while this computer announces one; else a line says so.
  const manager=root.querySelector('[data-open-manager]');
  if(manager)manager.addEventListener('click',async()=>{
   const status=root.querySelector('[data-local-status]');manager.disabled=true;setUIText(status,'Loading…');
   try{
    const value=await api('');
    if(!announced(value.resources)){setUIText(status,'Retis MAS Manager is not running on this computer.');return;}
    status.replaceChildren();document.dispatchEvent(new CustomEvent('phemacast:open-manager'));
   }catch(error){status.textContent=error.message;}
   finally{manager.disabled=false;}
  });
  // Keep the list current while the settings stay open.
  const timer=setInterval(()=>{if(!root.isConnected){clearInterval(timer);return;}if(!document.hidden){refresh(root);refreshPaired(root);}},REFRESH_MS);
 }
});
observer.observe(document.documentElement,{subtree:true,childList:true});
