// The agents this account may see and use, the See and Use lists of the agents it manages, and the requests to use
// an agent, as Plaza decides them (prompits/core/agent_access.py), opened from Settings, Connections (Alvin,
// 2026-12-01). The Terminal shows Plaza's answers and keeps none of them; owners stay unnamed.
import {ui as uiHTML,label,setUIText,t,attribute,currentLocale} from './i18n.js';
import {displayDateTime} from './time-display.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const MODES={everyone:'Everyone',owner:'Only me',roles:'Chosen roles'};
const STATUS={open:'Waiting',approved:'Approved',denied:'Denied',withdrawn:'Withdrawn'};
let api=null,waiting=0,told=0,notify=null;

function waitingText(){return waiting>0?label('{0} requests to use your agents are waiting.',waiting):'';}

export function agentAccessHTML(){
 return uiHTML`<section class="agent-access" data-agent-access><div class="points-recent-head"><h3>Agents</h3><button type="button" class="button" data-agent-access-action="open">Agents and requests</button></div><p class="agent-access-waiting" data-agent-access-waiting role="status">${waitingText()}</p></section>`;
}

// Every signed-in answer carries how many requests wait (X-Plaza-Requests); a new one is said once.
export function noteRequestsWaiting(count){
 if(!Number.isFinite(count)||count<0)return;
 const grew=count>told;waiting=count;told=Math.max(told,count);if(!count)told=0;
 document.querySelectorAll('[data-agent-access-waiting]').forEach(node=>{node.innerHTML=waitingText();});
 if(grew&&count>0&&notify)notify(label('{0} requests to use your agents are waiting. Open Settings, Connections, Agents and requests.',count));
}

// A query to Plaza shows that it waits, with the seconds counted, where its answer goes.
function waitIn(node){
 const started=Date.now();
 const draw=()=>{node.innerHTML=label('Loading… {0} s',Math.floor((Date.now()-started)/1000));};
 draw();const timer=setInterval(draw,1000);
 return ()=>clearInterval(timer);
}

// A program on this computer by the name its Retis MAS Manager gives it in the window's language (agent_access_view
// local_matches); every other agent by the name Plaza gives.
const nameOf=row=>row.names?.[currentLocale()]||row.name||t('Agent');

export function rowStatus(row){
 const status=row.mine?t('Yours'):row.requested?t('Asked for'):row.can_use?t('Can use'):t('Can see');
 // An agent that isn't running now says so, so two of the same name can be told apart (Alvin, 2026-12-01).
 return row.online===false?t('Offline')+' · '+status:status;
}

// Where an agent runs (Alvin, 2026-12-01: "also group by location or computers"): this Plaza's own agents first, then
// each location and computer an owner named in its Retis MAS Manager, then agents that say nothing of where they run.
// A Terminal names only its computer; it takes the location your Manager on that computer gives it.
export function placeOf(row,locations={}){
 // This computer's own programs come first: they work at once, with no access list.
 if(row.local)return {order:-1,label:t('This computer')};
 if(row.site)return {order:0,label:t('This Plaza')};
 const computer=row.computer?.name||'';
 if(!computer)return {order:3,label:t('Elsewhere')};
 const location=row.computer?.location||(row.mine?locations[computer]:'')||'';
 return {order:location?1:2,label:[location,computer].filter(Boolean).join(' · ')};
}

export function groupAgents(rows){
 const locations={};
 for(const row of rows)if(row.mine&&row.computer?.name&&row.computer.location)locations[row.computer.name]=row.computer.location;
 return rows.map(row=>({row,place:placeOf(row,locations)}))
  .sort((a,b)=>a.place.order-b.place.order||a.place.label.localeCompare(b.place.label));  // Plaza's order within a place
}

function listHTML(grouped,chosen){
 // A heading over each place, once there is more than one.
 let last=grouped.length&&grouped.every(item=>item.place.label===grouped[0].place.label)?grouped[0].place.label:null;
 return grouped.map(({row,place})=>{
  const head=place.label!==last?`<li role="presentation" class="agent-access-group">${esc(place.label)}</li>`:'';last=place.label;
  return head+`<li role="option" tabindex="-1" data-access-agent="${esc(row.agent_id)}"${row.agent_id===chosen?' aria-selected="true"':''}><span class="agent-access-name">${esc(nameOf(row))}</span><small>${esc(rowStatus(row))}</small></li>`;
 }).join('');
}

function listsEditorHTML(item,roles){
 const right=(key,title)=>{
  const list=item.lists[key]||{mode:'owner',roles:[]},picked=new Set(list.roles.map(r=>r.id));
  return uiHTML`<fieldset class="agent-access-right" data-access-right="${key}"><legend>${title}</legend><select name="mode">${Object.entries(MODES).map(([mode,text])=>`<option value="${mode}"${list.mode===mode?' selected':''}>${esc(t(text))}</option>`).join('')}</select><div class="agent-access-roles"${list.mode==='roles'?'':' hidden'}>${roles.length?roles.map(role=>`<label><input type="checkbox" value="${esc(role.id)}"${picked.has(role.id)?' checked':''}>${esc(role.name)}</label>`).join(''):uiHTML`<small>You have no roles yet. Make one in the Permission Viewer.</small>`}</div></fieldset>`;
 };
 return uiHTML`<form class="agent-access-lists" data-access-lists="${esc(item.agentId)}"><h4>Who may see and use it</h4>${right('see',t('Who may see it'))}${right('use',t('Who may use it'))}<small>Use is never wider than See.</small><div><button type="submit" class="button">Save</button><span role="status" data-access-saved></span></div></form>`;
}

function detailHTML(row,managed,roles,place){
 if(!row)return '';
 // A program on this computer has no Plaza lists to ask or keep: the Terminal uses it at once (AGENTS.md).
 if(row.local)return uiHTML`<h3>${esc(nameOf(row))}</h3><dl class="agent-access-fields"><dt>Type</dt><dd>${esc(row.type||'—')}</dd><dt>Where</dt><dd>${esc(place?.label||t('This computer'))}</dd></dl><p>This program runs on this computer. This Terminal uses it at once, with no access list.</p>`;
 const state=row.mine?uiHTML`<p>Yours.</p>`:row.can_use?(row.granted_by?.length?uiHTML`<p>${label('You may use it through {0}.',row.granted_by.join(', '))}</p>`:uiHTML`<p>You may use it.</p>`)
  :row.requested?uiHTML`<p>You asked to use it. Its owner has not answered yet.</p>`:uiHTML`<p>You may see it. Ask its owner to let you use it.</p>`;
 const ask=!row.mine&&!row.can_use&&!row.requested?uiHTML`<form class="agent-access-ask" data-access-ask="${esc(row.agent_id)}"><label>Note to its owner<textarea name="note" maxlength="300" rows="3"></textarea></label><button type="submit" class="button">Ask to use</button><span role="status" data-access-asked></span></form>`:'';
 const lists=row.manages&&managed?listsEditorHTML(managed,roles):'';
 const offline=row.online===false?uiHTML`<p class="agent-access-offline">Not running now.</p>`:'';
 return uiHTML`<h3>${esc(row.name||t('Agent'))}</h3>${offline}<dl class="agent-access-fields"><dt>Type</dt><dd>${esc(row.type||'—')}</dd>${row.site?uiHTML`<dt>Kept by</dt><dd>This Plaza</dd>`:''}${place&&!row.site?uiHTML`<dt>Where</dt><dd>${esc(place.label)}</dd>`:''}${row.shares?.length?uiHTML`<dt>Shares</dt><dd>${esc(row.shares.map(item=>item.name||item.component).join(', '))}</dd>`:''}${row.description?uiHTML`<dt>About</dt><dd>${esc(row.description)}</dd>`:''}</dl>${state}${ask}${lists}`;
}

function requestHTML(item,roles,incoming){
 const who=incoming?`<p><strong>${esc(item.requester.displayName||item.requester.username)}</strong>${item.requester.username&&item.requester.displayName?` <small>${esc(item.requester.username)}</small>`:''}</p>`:'';
 const note=item.note?`<blockquote>${esc(item.note)}</blockquote>`:'';
 const when=`<small>${esc(displayDateTime(item.created))} · ${esc(t(STATUS[item.status]||item.status))}${item.role?` · ${esc(item.role)}`:''}</small>`;
 let actions='';
 if(item.status==='open'&&incoming)actions=uiHTML`<form class="agent-access-decide" data-access-decide="${esc(item.id)}"><label>Add to role<select name="role">${roles.map(role=>`<option value="${esc(role.id)}">${esc(role.name)}</option>`).join('')}<option value="">${esc(t('A new role…'))}</option></select></label><input name="newRole" maxlength="64" ${attribute('aria-label','Name of the new role')} value="${esc(t('{0} users',item.agentName||t('Agent')))}"${roles.length?' hidden':''}><button type="submit" class="button" name="approve" value="1">Approve</button><button type="submit" class="button" name="approve" value="0">Deny</button><span role="status" data-access-decided></span></form>`;
 if(item.status==='open'&&!incoming)actions=uiHTML`<button type="button" class="button" data-access-withdraw="${esc(item.id)}">Withdraw</button>`;
 return `<li class="agent-access-request"><h4>${esc(item.agentName||t('Agent'))}</h4>${who}${note}${when}${actions}</li>`;
}

// The See and Use lists of an agent this account manages: Mode shows the roles only for Chosen roles, and Save sends
// them to Plaza and draws the detail again from its answer.
function listsValue(form){
 return Object.fromEntries([...form.querySelectorAll('[data-access-right]')].map(set=>[set.dataset.accessRight,{mode:set.querySelector('select').value,roles:[...set.querySelectorAll('input:checked')].map(i=>i.value)}]));
}
function watchModes(dialog){
 dialog.addEventListener('change',event=>{
  const mode=event.target.closest('[data-access-right] select[name="mode"]');
  if(mode)mode.closest('[data-access-right]').querySelector('.agent-access-roles').hidden=mode.value!=='roles';
 });
}
async function saveLists(dialog,form,send,redraw){
 const status=form.querySelector('[data-access-saved]'),stop=waitIn(status);
 try{
  await send('/api/agent-access/agents/'+encodeURIComponent(form.dataset.accessLists)+'/lists','PUT',listsValue(form));stop();await redraw();
  // The detail is drawn again from Plaza's answer; say it was saved in the new one.
  const saved=dialog.querySelector('[data-access-lists] [data-access-saved]');if(saved)saved.innerHTML=label('Saved.');
 }catch(error){stop();status.textContent=error.message;}
}

// Agents and requests (Alvin, 2026-12-02: "The second tab of trust is redundant, don't list all the trusted agent again,
// only show requests and requested"). The agents this account trusts are listed once, in Trusted agents, where a row
// opens its detail and its See and Use lists. Here: the requests to use your agents, your own requests, and Find an
// agent, which lists agents only once a name is typed, to ask to use one you can see but not use.
export function openAgentAccess(request=api){
 const dialog=document.createElement('dialog');dialog.className='points-history agent-access-dialog';
 dialog.innerHTML=uiHTML`<header class="points-history-header"><div><h2>Agents and requests</h2></div><button type="button" data-access-close aria-label="Close">×</button></header><div class="agent-access-body"><section class="agent-access-find"><h3>Find an agent</h3><form class="agent-access-filters" data-access-filters><input type="search" name="q" ${attribute('placeholder','Name, type or computer')} ${attribute('aria-label','Find an agent')}></form><p role="status" data-access-status></p><ul class="agent-access-rows" role="listbox" tabindex="0" data-access-rows></ul><div class="agent-access-detail" data-access-detail></div></section><section class="agent-access-requests"><div data-access-requests></div></section></div>`;
 document.body.append(dialog);dialog.showModal();
 const $=selector=>dialog.querySelector(selector);
 const form=$('[data-access-filters]'),rowsNode=$('[data-access-rows]'),statusNode=$('[data-access-status]'),detail=$('[data-access-detail]');
 let rows=[],chosen=null,managed=null,roles=[],shown=[],asked=0,timer=null;
 const send=(path,method,body)=>request(path,{method,body});
 async function loadManaged(){
  if(managed)return;
  try{const value=await request('/api/agent-access/lists');managed=Object.fromEntries((value.agents||[]).map(a=>[a.agentId,a]));roles=value.roles||[];}
  catch{managed={};roles=[];}
 }
 function draw(){
  const grouped=groupAgents(rows);
  shown=grouped.map(item=>item.row);
  rowsNode.innerHTML=listHTML(grouped,chosen);
  const row=rows.find(r=>r.agent_id===chosen);
  detail.innerHTML=row?detailHTML(row,managed?.[row.agent_id],roles,grouped.find(item=>item.row===row)?.place||placeOf(row)):'';
 }
 async function find(){
  const query=form.q.value.trim(),mine=++asked;
  if(!query){rows=[];chosen=null;statusNode.innerHTML='';draw();return;}
  const stop=waitIn(statusNode);
  try{
   const value=await request('/api/agent-access/agents?show=all&q='+encodeURIComponent(query));
   if(mine!==asked)return;
   stop();rows=value.agents||[];
   if(rows.some(r=>r.manages&&!r.local))await loadManaged();
   if(!rows.some(r=>r.agent_id===chosen))chosen=null;
   statusNode.innerHTML=value.available===false&&!rows.length?label('This Plaza does not keep agent lists yet.'):!rows.length?label('No agents match this filter.'):value.more?label('Showing the first 200; narrow the filter.'):'';
   draw();
  }catch(error){if(mine===asked){stop();statusNode.textContent=error.message;}}
  finally{stop();}
 }
 async function loadRequests(){
  const node=$('[data-access-requests]'),stop=waitIn(node);
  try{
   const value=await request('/api/agent-access/requests');
   if(!roles.length)await loadManaged();
   stop();noteRequestsWaiting(value.waiting||0);
   const incoming=value.incoming||[],outgoing=value.outgoing||[];
   node.innerHTML=uiHTML`<h3>Asked of you</h3>${incoming.length?`<ul class="agent-access-request-list">${incoming.map(item=>requestHTML(item,roles,true)).join('')}</ul>`:uiHTML`<p>Nobody has asked to use your agents.</p>`}<h3>Asked by you</h3>${outgoing.length?`<ul class="agent-access-request-list">${outgoing.map(item=>requestHTML(item,roles,false)).join('')}</ul>`:uiHTML`<p>You have not asked to use any agent.</p>`}`;
  }catch(error){stop();node.textContent=error.message;}
 }
 // A second tap on the chosen agent closes its detail.
 function choose(id){chosen=chosen===id?null:id;draw();rowsNode.querySelector('[aria-selected="true"]')?.scrollIntoView({block:'nearest'});}
 dialog.addEventListener('close',()=>{clearTimeout(timer);dialog.remove();},{once:true});
 form.addEventListener('submit',event=>{event.preventDefault();clearTimeout(timer);find();});
 // Typing clears the old answer at once: it was for other words.
 form.q.addEventListener('input',()=>{clearTimeout(timer);++asked;rows=[];chosen=null;draw();timer=setTimeout(find,300);});
 rowsNode.addEventListener('keydown',event=>{
  if(event.key!=='ArrowDown'&&event.key!=='ArrowUp')return;
  event.preventDefault();
  const at=shown.findIndex(r=>r.agent_id===chosen),next=shown[Math.max(0,Math.min(shown.length-1,at+(event.key==='ArrowDown'?1:-1)))];
  if(next&&next.agent_id!==chosen)choose(next.agent_id);
 });
 watchModes(dialog);
 dialog.addEventListener('change',event=>{
  const role=event.target.closest('[data-access-decide] select[name="role"]');
  if(role)role.form.newRole.hidden=role.value!=='';
 });
 dialog.addEventListener('click',async event=>{
  if(event.target.closest('[data-access-close]'))dialog.close();
  const item=event.target.closest('[data-access-agent]');if(item)choose(item.dataset.accessAgent);
  const withdraw=event.target.closest('[data-access-withdraw]');
  if(withdraw){withdraw.disabled=true;try{await send('/api/agent-access/requests/'+encodeURIComponent(withdraw.dataset.accessWithdraw)+'/withdraw','POST',{});loadRequests();}catch(error){withdraw.disabled=false;withdraw.after(document.createTextNode(' '+error.message));}}
 });
 dialog.addEventListener('submit',async event=>{
  const target=event.target;if(target===form)return;event.preventDefault();
  if(target.matches('[data-access-ask]')){
   const status=target.querySelector('[data-access-asked]'),stop=waitIn(status);
   try{await send('/api/agent-access/agents/'+encodeURIComponent(target.dataset.accessAsk)+'/requests','POST',{note:target.note.value});stop();const row=rows.find(r=>r.agent_id===target.dataset.accessAsk);if(row)row.requested=true;draw();loadRequests();}
   catch(error){stop();status.textContent=error.message;}
  }
  if(target.matches('[data-access-lists]'))await saveLists(dialog,target,send,async()=>{managed=null;await loadManaged();draw();});
  if(target.matches('[data-access-decide]')){
   const status=target.querySelector('[data-access-decided]'),stop=waitIn(status),approve=event.submitter?.value==='1';
   const body=approve?(target.role.value?{approve:true,roleId:target.role.value}:{approve:true,newRole:target.newRole.value}):{approve:false};
   try{await send('/api/agent-access/requests/'+encodeURIComponent(target.dataset.accessDecide)+'/decide','POST',body);stop();managed=null;await loadManaged();loadRequests();}
   catch(error){stop();status.textContent=error.message;}
  }
 });
 loadRequests();
 return dialog;
}

// A trusted agent's detail, opened from a row of Trusted agents (Alvin, 2026-12-02, "Into the trusted list"): what the
// list knows of it and, for an agent this account manages, who may see and use it. `fields` arrive translated. A
// component another computer shares, or one paired with this device, has no Plaza lists: it has no `agentId`.
export function openAgentDetail({name,agentId,mine,fields=[]},request=api){
 const dialog=document.createElement('dialog');dialog.className='points-history agent-access-dialog agent-detail-dialog';
 const rows=fields.map(([key,value])=>uiHTML`<dt>${label(key)}</dt><dd>${esc(value||'—')}</dd>`).join('');
 dialog.innerHTML=uiHTML`<header class="points-history-header"><div><h2>${esc(name||t('Agent'))}</h2></div><button type="button" data-access-close aria-label="Close">×</button></header><div class="agent-access-detail"><dl class="agent-access-fields">${rows}</dl><div data-access-detail-lists></div></div>`;
 document.body.append(dialog);dialog.showModal();
 const node=dialog.querySelector('[data-access-detail-lists]'),send=(path,method,body)=>request(path,{method,body});
 async function draw(){
  if(!agentId){node.replaceChildren();return;}
  const stop=waitIn(node);
  try{
   const value=await request('/api/agent-access/lists');stop();
   const item=(value.agents||[]).find(a=>a.agentId===agentId);
   node.innerHTML=item?listsEditorHTML(item,value.roles||[]):value.available===false?label('This Plaza does not keep agent lists yet.')
    :mine?'':uiHTML`<p>Its owner decides who may see and use it.</p>`;
  }catch(error){stop();node.textContent=error.message;}
 }
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 dialog.addEventListener('click',event=>{if(event.target.closest('[data-access-close]'))dialog.close();});
 watchModes(dialog);
 dialog.addEventListener('submit',async event=>{
  const target=event.target.closest('[data-access-lists]');if(!target)return;event.preventDefault();
  await saveLists(dialog,target,send,draw);
 });
 draw();
 return dialog;
}

export function installAgentAccess(deps){
 api=deps.api;notify=deps.notice||null;
 document.addEventListener('click',event=>{
  if(event.target.closest('[data-agent-access-action="open"]'))openAgentAccess(api);
 });
}
