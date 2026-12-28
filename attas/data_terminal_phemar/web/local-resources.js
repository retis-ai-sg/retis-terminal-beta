import {terminalHeaders} from './terminal-session.js';
import {setUIAttribute,setUIText,ui as uiHTML,attribute,currentLocale} from './i18n.js';
import {announced} from './manager-entry.js';
// Programs on this computer (Retis MAS Manager and the components it runs): found from their records, used at once, no
// pairing (phemacast/network/records.py).

// Settings, Connections: This device, then Local computers (Alvin, 2026-12-02: "Change 這台電腦 to 這台設備 … 其他電腦
// should be 本地電腦, add an info icon to each to describe what it is and how to connect"). Open Retis MAS Manager
// shows only while this device announces one ("if MAS Manager is not available, don't show it").
const INFO_ICON='<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/></svg>';
const info=key=>`<button type="button" class="connected-info" data-local-info="${key}" aria-expanded="false" ${attribute('aria-label','What it is and how to connect')}>${INFO_ICON}</button>`;
export function localResourcesHTML(){
 return uiHTML`<section data-local-resources><div class="connected-heading"><h3>This device</h3>${info('device')}</div><div class="connected-guide" data-local-guide="device" hidden><p>Retis components running on this device are found automatically and work at once: no sign-in or pairing.</p><ol><li>On a computer, install and start them in Retis MAS Manager.</li><li>If one doesn't appear within a few seconds, choose Discover.</li><li>Another device can use them only after you approve it in Retis MAS Manager and share them with it.</li></ol></div><div class="connected-actions"><button type="button" data-local-scan>Discover</button><button type="button" data-open-manager hidden>Open Retis MAS Manager</button></div><div data-local-list></div><p data-local-status role="status"></p><div data-paired-computers hidden><div class="connected-heading"><h3>Local computers</h3>${info('computers')}</div><div class="connected-guide" data-local-guide="computers" hidden><p>Computers on this network whose Retis MAS Manager shares its components with this device. Their components join your agents, named for where they run.</p><ol><li>On that computer, keep Retis MAS Manager running.</li><li>Here, choose Pair beside that computer and give this device a name.</li><li>Check that the code matches the one its Retis MAS Manager shows.</li><li>Its owner approves this device there, gives it a role and switches on the components it may use.</li></ol><p>Away from this network, it is reached through Plaza instead, when its Retis MAS Manager is linked to your Plaza.</p></div><div data-paired-list></div><p data-paired-status role="status"></p></div></section>`;
}
const REFRESH_MS=15000;
// A program's state as its Retis MAS Manager gives it (local_resources.named), in the words its page uses; Running for
// one no MAS Manager names (prompits/components/manager.py states).
const STATES={running:'Running',stopped:'Stopped',starting:'Starting',needs_settings:'Needs settings',unhealthy:'Unhealthy',restarting:'Restarting'};
const stateOf=row=>Object.hasOwn(STATES,row.state)?row.state:'running';
// A program by the name its Retis MAS Manager gives it in the window's language, else the one it announces.
const nameOf=row=>row.names?.[currentLocale()]||row.name;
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
  const manager=root.querySelector('[data-open-manager]');if(manager)manager.hidden=!announced(value.resources);
  // By the name shown, so the list keeps its order from one look to the next.
  const collator=new Intl.Collator(currentLocale(),{numeric:true,sensitivity:'base'});
  for(const row of [...value.resources].sort((a,b)=>collator.compare(nameOf(a),nameOf(b)))){
   const shown=stateOf(row),state=el('small');state.dataset.localState=shown;state.append(row.kind,' · ',el('span',STATES[shown],true));
   if(row.computer)state.append(' · ',row.computer);
   const line=el('div');line.className='setting-row';const label=el('span');label.append(el('strong',nameOf(row)),state);line.append(label);list.append(line);
  }
  if(!value.resources.length)setUIText(status,value.status==='unavailable'?'Bonjour is unavailable on this computer.':'Nothing runs on this computer yet. Start components in Retis MAS Manager.');
 }catch(error){root.dataset.loaded='true';setUIText(status,error.message);const manager=root.querySelector('[data-open-manager]');if(manager)manager.hidden=true;}
}
const CONNECTIONS={lan:'Connected on this network',plaza:'Connected through Plaza',offline:'Offline',checking:'Checking…'};
// A Terminal from before the connection was listed says only whether the computer answered on this network.
const connectionOf=computer=>CONNECTIONS[computer.connection]?computer.connection:computer.online===true?'lan':computer.online===false?'offline':'checking';
// Other computers this device paired with (paired_computers.py): found on this network, asked to pair, approved there.
async function paired(path='',method='GET',body={}){
 const response=await fetch('/api/paired-computers'+path,{method,credentials:'same-origin',headers:terminalHeaders({'Content-Type':'application/json'}),body:method==='POST'?JSON.stringify(body):undefined});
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
// What a system calls a device without a name of its own (iOS gives every app "localhost"): never this device's name.
const PLACEHOLDER_NAMES=new Set(['localhost','localhost.localdomain','unknown']);
/** Pairing starts by naming this device (Alvin, 2026-12-02): the computer's owner sees the name, and without one there
 * is no pairing. The row's buttons give way to the name field and Pair until the person pairs or cancels. */
function nameThenPair(slot,saved,pair){
 const before=[...slot.childNodes];
 const form=el('form');form.className='paired-name';
 const field=el('label');const input=el('input');
 input.type='text';input.required=true;input.maxLength=80;input.autocomplete='off';input.spellcheck=false;input.value=saved||'';
 setUIAttribute(input,'placeholder','For example, Office iPad');
 field.append(el('span',"This device's name",true),input);
 const go=el('button','Pair',true);go.type='submit';
 const cancel=el('button','Cancel',true);cancel.type='button';cancel.onclick=()=>slot.replaceChildren(...before);
 const named=()=>{const text=input.value.trim().replace(/\s+/g,' ');return text&&!PLACEHOLDER_NAMES.has(text.toLowerCase())?text:'';};
 const update=()=>{go.disabled=!named();};
 input.addEventListener('input',update);update();
 form.onsubmit=event=>{event.preventDefault();const name=named();if(name)pair(name);else input.focus();};
 form.append(field,go,cancel);slot.replaceChildren(form);input.focus();
}
// While a computer's owner decides, this device asks it every few seconds, then less often (Alvin, 2026-12-03: "when
// paired, the agent list not refresh. it should refresh once the device paired local computer").
const DECIDING_MS=3000,DECIDING_FOR_MS=120000,STILL_DECIDING_MS=10000;
function watchPending(root,pending){
 if(!pending.length){clearTimeout(root._pendingTimer);root._pendingTimer=0;delete root._pendingSince;return;}
 if(root._pendingTimer)return;
 root._pendingSince??=Date.now();
 root._pendingTimer=setTimeout(async()=>{
  root._pendingTimer=0;
  if(!root.isConnected)return;
  // A hidden page waits; so does one where the person is naming this device (a redraw would take the field away).
  if(document.hidden||root.querySelector('form.paired-name')){watchPending(root,pending);return;}
  for(const computer of pending){try{await paired('/'+computer.id+'/check','POST');}catch{}}
  await refreshPaired(root);
 },Date.now()-root._pendingSince<DECIDING_FOR_MS?DECIDING_MS:STILL_DECIDING_MS);
}
// Which paired computers share with this device now, and how it reaches each. When that changes (one approved this
// device, was forgotten, came back or went away), the agents lists elsewhere in the Terminal load again at once.
const AGENTS_CHANGED='phemacast:agents-changed';
const sharing=computers=>JSON.stringify(computers.filter(c=>c.state==='approved').map(c=>[c.id,connectionOf(c)]).sort());
async function refreshPaired(root){
 const box=root.querySelector('[data-paired-computers]');if(!box)return;
 const list=box.querySelector('[data-paired-list]'),status=box.querySelector('[data-paired-status]');
 let value;
 try{value=await paired();}catch(error){box.hidden=error.status===404;if(!box.hidden)setUIText(status,error.message);return;}
 box.hidden=false;
 const now=sharing(value.computers||[]);
 if(root.dataset.pairedSharing!==undefined&&root.dataset.pairedSharing!==now)document.dispatchEvent(new CustomEvent(AGENTS_CHANGED));
 root.dataset.pairedSharing=now;
 watchPending(root,(value.computers||[]).filter(c=>c.state==='pending'));
 const act=async(computer,path,method,body)=>{
  try{await asking(status,computer.name,()=>paired(path,method,body));status.replaceChildren();}
  catch(error){setUIText(status,error.message);}
  await refreshPaired(root);await refresh(root);
 };
 const rows=[],byId=new Map((value.computers||[]).map(computer=>[computer.id,computer]));
 for(const computer of value.computers||[]){
  const line=el('div');line.className='setting-row';const label=el('span'),state=el('small');
  if(computer.state==='approved'){
   // How this device reaches it now: on this network, through Plaza, or not at all (Alvin, 2026-12-02).
   const how=connectionOf(computer),dot=el('span'),role=el('span');
   dot.className='paired-dot';dot.dataset.connection=how;dot.setAttribute('aria-hidden','true');
   setUIText(role,'Paired as {0}',computer.role||'');
   state.dataset.connection=how;state.append(dot,el('span',CONNECTIONS[how],true),' · ',role);
  }
  else if(computer.state==='pending')state.append(el('span','Waiting for approval',true));
  else state.append(el('span',computer.state==='denied'?'Denied':computer.state==='revoked'?'Revoked':computer.state,true));
  label.append(el('strong',computer.name),state);
  if(computer.code){const code=el('small');setUIText(code,'Code {0}: check that {1} shows the same code, then approve this device there.',computer.code.slice(0,3)+' '+computer.code.slice(3),computer.name);label.append(code);}
  const buttons=el('span');
  if(computer.state==='pending'){const check=el('button','Check',true);check.type='button';check.onclick=()=>act(computer,'/'+computer.id+'/check','POST');buttons.append(check);}
  if(['denied','revoked'].includes(computer.state)){const again=el('button','Pair',true);again.type='button';again.onclick=()=>nameThenPair(buttons,value.name,name=>act(computer,'/'+computer.id+'/ask','POST',{name}));buttons.append(again);}
  const forget=el('button','Forget',true);forget.type='button';forget.onclick=()=>act(computer,'/'+computer.id,'DELETE');buttons.append(forget);
  line.append(label,buttons);rows.push(line);
 }
 for(const found of value.found||[]){
  if(byId.has(found.id))continue;
  const line=el('div');line.className='setting-row';const label=el('span');label.append(el('strong',found.name));
  const slot=el('span'),pair=el('button','Pair',true);pair.type='button';
  pair.onclick=()=>nameThenPair(slot,value.name,name=>act(found,'/'+found.id+'/ask','POST',{name}));slot.append(pair);
  line.append(label,slot);rows.push(line);
 }
 list.replaceChildren(...rows);
 // It looks on this network only after Discover, or while it has a computer: until then it says how.
 const empty=value.looking===false?'Choose Discover to look for other computers on this network.':'No other computer is sharing on this network.';
 if(!rows.length)setUIText(status,empty);else if(['No other computer is sharing on this network.','Choose Discover to look for other computers on this network.'].includes(status.dataset.uiKey))status.replaceChildren();
}
const observer=new MutationObserver(()=>{
 for(const root of document.querySelectorAll('[data-local-resources]:not([data-ready])')){
  root.dataset.ready='true';root.querySelector('[data-local-scan]').addEventListener('click',()=>{refresh(root,true);refreshPaired(root);});refresh(root);refreshPaired(root);
  // Each heading's info icon shows what the section is and how to connect, and hides it again.
  root.addEventListener('click',event=>{
   const button=event.target.closest('[data-local-info]');if(!button)return;
   const guide=root.querySelector(`[data-local-guide="${button.dataset.localInfo}"]`);if(!guide)return;
   guide.hidden=!guide.hidden;button.setAttribute('aria-expanded',String(!guide.hidden));
  });
  // Open Retis MAS Manager: shown only while this device announces one; its page opens only then, else a line says so.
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
  // While the person types this device's name to pair, the list waits: a redraw would take the field away.
  const timer=setInterval(()=>{if(!root.isConnected){clearInterval(timer);return;}if(!document.hidden){refresh(root);if(!root.querySelector('form.paired-name'))refreshPaired(root);}},REFRESH_MS);
 }
});
observer.observe(document.documentElement,{subtree:true,childList:true});
