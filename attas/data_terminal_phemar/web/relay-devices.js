// Devices on Plaza: the devices that use this account's agents through Plaza's relay, for every agent it owns that
// keeps a device list, as Plaza decides them (prompits/core/pipeline_access.py, docs/spec/pipeline-access.md). Opened
// from Settings, Connections. Every account may allow, block or remove a device and set its agents' limits. The
// Terminal shows Plaza's answers and sends the owner's choices; it keeps none of them, works out no seats itself, and
// no AI action reaches them: deciding about a device is a trust decision. The MAS Manager's Sharing tab draws the same
// list for one computer's link.
import {ui as uiHTML,label,t,currentLocale} from './i18n.js';
import {displayDateTime} from './time-display.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const ORDER={waiting:0,allowed:1,blocked:2},REFRESH=20000;
// null until Plaza's sign-in answer says how many devices wait: a Plaza without device lists says nothing, and then
// Settings shows no Devices on Plaza at all.
let api=null,waiting=null,told=0,notify=null,kitLoad=null;
// The bars' places and the sorts last while this page is open, as Trusted agents' columns do; nothing is stored.
const places=new Map([['list-detail.relay-agents',{list:250}],['list-detail.relay-devices',{list:280}]]);
const kept={read:key=>places.get(key)||null,write:(key,value)=>{places.set(key,value);}};

// One waiting device reads as one, never "1 devices" (Alvin, 2026-12-08, the relay walk's finding 1).
function waitingText(){return waiting===1?label('One device waits for you to allow it.'):waiting>0?label('{0} devices wait for you to allow them.',waiting):'';}

export function relayDevicesHTML(){
 if(waiting===null)return '';
 return uiHTML`<section class="agent-access relay-devices" data-relay-devices><div class="points-recent-head"><h3>Devices on Plaza</h3><button type="button" class="button" data-relay-devices-action="open">Manage devices</button></div><p class="agent-access-waiting" data-relay-devices-waiting role="status">${waitingText()}</p></section>`;
}

// Every signed-in answer carries how many devices wait (X-Plaza-Devices, from Plaza's pipeline_devices_waiting); the
// first answer after sign-in, and each new one, is said once.
export function noteDevicesWaiting(count){
 if(!Number.isFinite(count)||count<0)return;
 const first=waiting===null,grew=count>told;waiting=count;told=Math.max(told,count);if(!count)told=0;
 document.querySelectorAll('[data-relay-devices-waiting]').forEach(node=>{node.innerHTML=waitingText();});
 if(first)document.dispatchEvent(new CustomEvent('connected:settings'));
 if(grew&&count>0&&notify)notify(count===1?t('One device waits for you to allow it on Plaza. Open Settings, Connections, Devices on Plaza.')
  :t('{0} devices wait for you to allow them on Plaza. Open Settings, Connections, Devices on Plaza.',count));
}

// phemacast's list-detail kit (phemacast/agent_view/kit), served by this Terminal at /kit/: loaded when first opened.
function loadKit(){
 if(!kitLoad){
  if(!document.querySelector('link[data-list-detail-kit]')){const link=document.createElement('link');link.rel='stylesheet';link.href='/kit/list-detail.css';link.dataset.listDetailKit='';document.head.prepend(link);}
  kitLoad=import('/kit/list-detail.mjs').catch(error=>{kitLoad=null;throw error;});
 }
 return kitLoad;
}

const stateText=row=>row.state==='waiting'?t('Waiting for you'):row.state==='blocked'?t('Blocked'):t('Allowed');
const deviceName=row=>row.name||t('Unnamed device');
const accountName=who=>!who?'':who.displayName&&who.username&&who.displayName!==who.username?who.displayName+' ('+who.username+')':who.displayName||who.username||'';
const when=value=>value?displayDateTime(value*1000):'';
function el(tag,className,text){const node=document.createElement(tag);if(className)node.className=className;if(text!=null)node.textContent=text;return node;}
function button(text,onClick,className='subtle'){const node=el('button','button '+className,t(text));node.type='button';node.onclick=onClick;return node;}

/** Devices on Plaza: the account's agents beside the chosen one's seats, limit and devices, and the chosen device
 * beside them. Every read shows its waiting seconds where its answer goes. */
export async function openRelayDevices(request=api){
 const dialog=document.createElement('dialog');dialog.className='points-history relay-devices-dialog';
 dialog.innerHTML=uiHTML`<header class="points-history-header"><div><h2>Devices on Plaza</h2><small data-relay-allowance></small></div><button type="button" data-relay-close aria-label="Close">×</button></header><p class="relay-devices-status" role="status" data-relay-status></p><div class="relay-devices-body" data-relay-body></div>`;
 document.body.append(dialog);dialog.showModal();
 const $=selector=>dialog.querySelector(selector);
 const body=$('[data-relay-body]'),status=$('[data-relay-status]'),allowanceNode=$('[data-relay-allowance]');
 const locale=currentLocale(),send=(path,method,value)=>request(path,{method,body:value});
 let kit=null,agents=null,devices=null,view=null,agentId='',timer=null,closed=false,draft=null;
 const say=text=>{status.textContent=text||'';};
 dialog.addEventListener('close',()=>{closed=true;clearTimeout(timer);devices?.dispose();agents?.dispose();dialog.remove();},{once:true});
 dialog.addEventListener('click',event=>{if(event.target.closest('[data-relay-close]'))dialog.close();});
 try{kit=await loadKit();}catch{say(t('This Terminal could not load its list. Reload the page.'));return dialog;}
 if(closed)return dialog;

 function drawAllowance(allowance){
  const seats=allowance&&allowance.seats!=null?t('Your account: {0} of {1} seats across your agents',allowance.used,allowance.seats):'';
  allowanceNode.textContent=seats;
 }
 const access=stateText;
 // The agents this account owns that keep a device list: waiting first.
 agents=kit.mountListDetail(body,{name:'relay-agents',label:t('Your agents'),locale,kept,filter:t('Filter agents'),minList:180,minDetail:520,
  columns:[{key:'name',label:t('Agent'),value:row=>row.name||t('Agent')},
   {key:'devices',label:t('Devices'),align:'end',value:row=>row.counts?.waiting?t('{0} waiting',row.counts.waiting):t('{0} of {1} seats',row.limit?.used??0,row.limit?.seats??0)},
   {key:'waiting',label:t('Waiting first'),hidden:true,sort:'number',value:row=>-(row.counts?.waiting||0)}],
  sort:{key:'waiting',descending:false},key:row=>row.agent,state:row=>row.counts?.waiting?'waiting':'',
  search:row=>[row.name,row.computer].filter(Boolean).join(' '),
  waiting:t('Loading… {0} s'),empty:t('None of your agents has been used through Plaza yet.'),none:t('No agents match.'),
  detail:(row,pane)=>drawAgent(row,pane)});

 async function loadAgents(){
  const stop=agents.wait(t('Loading… {0} s'));
  try{
   const value=await request('/api/relay-devices');if(closed)return;
   if(value.available===false){agents.update([]);agents.note(t('This Plaza keeps no device lists.'));return;}
   drawAllowance(value.allowance);agents.update(value.agents||[]);
   if(value.more)agents.note(t('Showing the first 50 agents.'));
  }catch(error){if(!closed)agents.note(error.message,true);}
  finally{stop();}
 }

 /** The chosen agent: its seats and limit, then its devices beside the chosen device. */
 function drawAgent(row,pane){
  clearTimeout(timer);devices?.dispose();devices=null;view=null;draft=null;agentId=row.agent;
  pane.classList.add('relay-agent');
  const head=el('div','relay-agent-head'),top=el('div','relay-agent-top'),list=el('div','relay-agent-devices');
  head.append(el('h3',null,row.name||t('Agent')));
  if(row.computer)head.append(el('small',null,row.computer));
  pane.append(head,top,list);
  devices=kit.mountListDetail(list,{name:'relay-devices',label:t('Devices'),locale,kept,filter:t('Filter devices'),minList:200,minDetail:280,
   columns:[{key:'name',label:t('Device'),value:deviceName},{key:'access',label:t('Access'),align:'end',value:access},
    {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:item=>ORDER[item.state]??3},
    {key:'used',label:t('Last used'),hidden:true,sort:'time',value:item=>item.used?item.used*1000:null},
    {key:'asked',label:t('Asked'),hidden:true,sort:'time',value:item=>item.asked?item.asked*1000:null}],
   shows:[{id:'',label:t('All'),test:()=>true},{id:'waiting',label:t('Waiting'),test:item=>item.state==='waiting'},
    {id:'allowed',label:t('Allowed'),test:item=>item.state==='allowed'},{id:'blocked',label:t('Blocked'),test:item=>item.state==='blocked'}],
   sort:{key:'order',descending:false},key:item=>item.device,state:item=>({waiting:'waiting',allowed:'paired',blocked:'blocked'})[item.state]||'',
   search:item=>[deviceName(item),item.computer,item.account?.displayName,item.account?.username,access(item),stateText(item)].filter(Boolean).join(' '),
   waiting:t('Loading… {0} s'),empty:t('No device has used this agent through Plaza yet.'),none:t('No devices match.'),
   detail:(item,devicePane)=>drawDevice(item,devicePane)});
  const mine=row.agent;
  async function load(){
   clearTimeout(timer);
   const stop=view?()=>{}:devices.wait(t('Loading… {0} s'));
   try{const value=await request('/api/relay-devices/'+encodeURIComponent(mine));if(!closed&&agentId===mine)show(value);}
   catch(error){if(!closed&&agentId===mine)devices.note(error.message,true);}
   finally{stop();}
   if(!closed&&agentId===mine)timer=setTimeout(load,REFRESH);
  }
  drawTop(top,row);load();
  return ()=>{clearTimeout(timer);};
 }

 /** Plaza's answer for the chosen agent, after a read or a decision: its devices, its seats and the allowance. */
 function show(value){
  view=value;
  drawAllowance(value.allowance);
  const top=body.querySelector('.relay-agent-top');if(top)drawTop(top,null);
  devices?.update(value.devices||[]);
  // The agent's row says what Plaza says now (its waiting devices, its seats).
  const rows=agents.rows().map(item=>item.agent===agentId?{...item,counts:value.counts||item.counts,limit:{...item.limit,...value.limit}}:item);
  agents.update(rows,{detail:false});
 }

 function drawTop(top,row){
  const limit=view?.limit||row?.limit;
  if(!limit){top.replaceChildren();return;}
  const box=el('input');box.type='number';box.min='0';box.step='1';box.className='relay-limit';
  box.setAttribute('aria-label',t('Limit'));box.value=String(draft??limit.seats);box.oninput=()=>{draft=box.value;};
  const save=button('Save',()=>{
   const seats=Number(box.value);
   if(!Number.isInteger(seats)||seats<0){say(t('Choose a whole number of devices.'));return;}
   draft=null;decide('PUT','',{limit:seats});
  });
  box.onkeydown=event=>{if(event.key==='Enter')save.click();};
  top.replaceChildren(el('span',null,t('Seats: {0} of {1} used',limit.used,limit.seats)),el('strong',null,t('Limit')),box,save);
 }

 /** One of the owner's decisions, sent to Plaza: the controls wait, and the list shows Plaza's answer after it. */
 async function decide(method,path,value){
  say('');
  for(const node of body.querySelectorAll('.relay-agent-top button,.relay-agent-top input,.relay-agent .ld-detail button,.relay-agent .ld-detail input,.relay-agent .ld-detail select'))node.disabled=true;
  const stop=devices.wait(t('Saving… {0} s'));
  try{const answer=await send('/api/relay-devices/'+encodeURIComponent(agentId)+path,method,value);if(!closed)show(answer);}
  catch(error){if(!closed)say(error.message);}
  finally{stop();if(!closed){const top=body.querySelector('.relay-agent-top');if(top)drawTop(top,null);devices?.redraw();}}
 }

 /** A device: who and where it is, its state and when it asked and was used; Allow, Block and Remove. */
 function drawDevice(item,pane){
  const device='/devices/'+encodeURIComponent(item.device),allowed=item.state==='allowed';
  const accessFields=[{label:t('State'),value:stateText(item)}],allowing=()=>({state:'allowed'});
  pane.append(el('h3',null,deviceName(item)));
  const fields=el('div','relay-device-fields');
  fields.innerHTML=kit.fieldsMarkup([
   {label:t('Device'),fields:[{label:t('Computer'),value:item.computer||''},{label:t('Account'),value:accountName(item.account)},{label:t('Your own device'),value:item.own?t('Yes'):''}]},
   {label:t('Access'),fields:accessFields},
   {label:t('Times'),fields:[{label:t('Asked'),value:when(item.asked)},{label:t('Allowed on'),value:allowed?when(item.allowed):''},
    {label:t('Last used'),value:item.used?when(item.used):t('Not used yet')},{label:t('Request ends'),value:when(item.ends)},{label:t('Seat frees'),value:when(item.frees)}]}],{locale});
  pane.append(fields);
  const allow=button('Allow',()=>decide('PUT',device,allowing()),'primary');
  const block=button('Block device',()=>decide('PUT',device,{state:'blocked'}),'subtle danger');
  const remove=button('Remove',()=>{
   const sure=el('div','relay-confirm');
   sure.append(el('span',null,t('Remove {0}? It asks again at its next call.',deviceName(item))),
    button('Remove',()=>decide('DELETE',device),'subtle danger'),button('Cancel',()=>sure.remove()));
   line.after(sure);
  },'subtle danger');
  const line=el('div','relay-device-actions');
  line.append(...(allowed?[block]:item.state==='blocked'?[allow]:[allow,block]),remove);
  pane.append(line);
  if(item.state==='waiting'&&item.own)pane.append(el('p','relay-note',t('Your own device waits only when no seat is free: remove a device or raise the limit.')));
 }


 loadAgents();
 return dialog;
}

export function installRelayDevices(deps){
 api=deps.api;notify=deps.notice||null;
 document.addEventListener('click',event=>{
  if(event.target.closest('[data-relay-devices-action="open"]'))openRelayDevices(api);
 });
}
