// The agents this account may see and use, the See and Use lists of the agents it manages, and the requests to use
// an agent, as Plaza decides them (prompits/core/agent_access.py), opened from Settings, Connections (Alvin,
// 2026-12-01). The Terminal shows Plaza's answers and keeps none of them; owners stay unnamed.
import {ui as uiHTML,label,setUIText,t,attribute} from './i18n.js';
import {displayDateTime} from './time-display.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const SHOWS={all:'Agents I can see',mine:'My agents',use:'Agents I can use',granted:'Granted to me',requested:'Asked for'};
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

export function rowStatus(row){
 const status=row.mine?t('Yours'):row.requested?t('Asked for'):row.can_use?t('Can use'):t('Can see');
 // An agent that isn't running now says so, so two of the same name can be told apart (Alvin, 2026-12-01).
 return row.online===false?t('Offline')+' · '+status:status;
}

export function filterAgents(rows,query){
 const needle=String(query||'').trim().toLowerCase();
 return needle?rows.filter(row=>[row.name,row.type,row.computer?.name,row.computer?.location].join(' ').toLowerCase().includes(needle)):rows;
}

// Where an agent runs (Alvin, 2026-12-01: "also group by location or computers"): this Plaza's own agents first, then
// each location and computer an owner named in its Retis MAS Manager, then agents that say nothing of where they run.
// A Terminal names only its computer; it takes the location your Manager on that computer gives it.
export function placeOf(row,locations={}){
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
  return head+`<li role="option" tabindex="-1" data-access-agent="${esc(row.agent_id)}"${row.agent_id===chosen?' aria-selected="true"':''}><span class="agent-access-name">${esc(row.name||t('Agent'))}</span><small>${esc(rowStatus(row))}</small></li>`;
 }).join('');
}

function listsEditorHTML(item,roles){
 const right=(key,title)=>{
  const list=item.lists[key]||{mode:'owner',roles:[]},picked=new Set(list.roles.map(r=>r.id));
  return uiHTML`<fieldset class="agent-access-right" data-access-right="${key}"><legend>${title}</legend><select name="mode">${Object.entries(MODES).map(([mode,text])=>`<option value="${mode}"${list.mode===mode?' selected':''}>${esc(t(text))}</option>`).join('')}</select><div class="agent-access-roles"${list.mode==='roles'?'':' hidden'}>${roles.length?roles.map(role=>`<label><input type="checkbox" value="${esc(role.id)}"${picked.has(role.id)?' checked':''}>${esc(role.name)}</label>`).join(''):uiHTML`<small>You have no roles yet. Make one in the Permission Viewer.</small>`}</div></fieldset>`;
 };
 return uiHTML`<form class="agent-access-lists" data-access-lists="${esc(item.agentId)}"><h4>Who may see and use it</h4>${right('see',t('Who may see it'))}${right('use',t('Who may use it'))}<small>Use is never wider than See.</small><div><button type="submit" class="button">Save</button><span role="status" data-access-saved></span></div></form>`;
}

// A phone shows one pane at a time (connected.css): the list, or the chosen agent's detail with Back to the list.
const narrow=()=>typeof matchMedia==='function'&&matchMedia('(max-width:720px)').matches;

function detailHTML(row,managed,roles,place){
 if(!row)return '';
 const state=row.mine?uiHTML`<p>Yours.</p>`:row.can_use?(row.granted_by?.length?uiHTML`<p>${label('You may use it through {0}.',row.granted_by.join(', '))}</p>`:uiHTML`<p>You may use it.</p>`)
  :row.requested?uiHTML`<p>You asked to use it. Its owner has not answered yet.</p>`:uiHTML`<p>You may see it. Ask its owner to let you use it.</p>`;
 const ask=!row.mine&&!row.can_use&&!row.requested?uiHTML`<form class="agent-access-ask" data-access-ask="${esc(row.agent_id)}"><label>Note to its owner<textarea name="note" maxlength="300" rows="3"></textarea></label><button type="submit" class="button">Ask to use</button><span role="status" data-access-asked></span></form>`:'';
 const lists=row.manages&&managed?listsEditorHTML(managed,roles):'';
 const offline=row.online===false?uiHTML`<p class="agent-access-offline">Not running now.</p>`:'';
 return uiHTML`<button type="button" class="button agent-access-back" data-access-back>‹ ${esc(t('Back to agents'))}</button><h3>${esc(row.name||t('Agent'))}</h3>${offline}<dl class="agent-access-fields"><dt>Type</dt><dd>${esc(row.type||'—')}</dd>${row.site?uiHTML`<dt>Kept by</dt><dd>This Plaza</dd>`:''}${place&&!row.site?uiHTML`<dt>Where</dt><dd>${esc(place.label)}</dd>`:''}${row.shares?.length?uiHTML`<dt>Shares</dt><dd>${esc(row.shares.map(item=>item.name||item.component).join(', '))}</dd>`:''}${row.description?uiHTML`<dt>About</dt><dd>${esc(row.description)}</dd>`:''}</dl>${state}${ask}${lists}`;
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

export function openAgentAccess(request=api,{tab='agents'}={}){
 const dialog=document.createElement('dialog');dialog.className='points-history agent-access-dialog';
 dialog.innerHTML=uiHTML`<header class="points-history-header"><div><h2>Agents and requests</h2><small data-access-count></small></div><button type="button" data-access-close aria-label="Close">×</button></header><nav class="agent-access-tabs" role="tablist"><button type="button" role="tab" data-access-tab="agents">Agents</button><button type="button" role="tab" data-access-tab="requests">Requests</button></nav><section class="agent-access-split" data-access-pane="agents"><div class="agent-access-list"><form class="agent-access-filters" data-access-filters><input type="search" name="q" ${attribute('placeholder','Name, type or computer')} ${attribute('aria-label','Filter agents')}><select name="show" ${attribute('aria-label','Show')}>${Object.entries(SHOWS).map(([key,text])=>`<option value="${key}">${esc(t(text))}</option>`).join('')}</select></form><ul class="agent-access-rows" role="listbox" tabindex="0" data-access-rows></ul><p role="status" data-access-status></p></div><div class="agent-access-bar" role="separator" aria-orientation="vertical" tabindex="0"></div><div class="agent-access-detail" data-access-detail></div></section><section class="agent-access-requests" data-access-pane="requests" hidden><div data-access-requests></div></section>`;
 document.body.append(dialog);dialog.showModal();
 const $=selector=>dialog.querySelector(selector);
 const form=$('[data-access-filters]'),rowsNode=$('[data-access-rows]'),statusNode=$('[data-access-status]'),detail=$('[data-access-detail]');
 let rows=[],chosen=null,managed=null,roles=[],shown=[];
 const send=(path,method,body)=>request(path,{method,body});
 async function loadManaged(){
  if(managed)return;
  try{const value=await request('/api/agent-access/lists');managed=Object.fromEntries((value.agents||[]).map(a=>[a.agentId,a]));roles=value.roles||[];}
  catch{managed={};roles=[];}
 }
 function draw(){
  const grouped=groupAgents(filterAgents(rows,form.q.value));
  shown=grouped.map(item=>item.row);
  rowsNode.innerHTML=listHTML(grouped,chosen);
  setUIText($('[data-access-count]'),'{0} agents',shown.length);
  if(!shown.length)statusNode.innerHTML=rows.length?label('No agents match this filter.'):label('No agents to show.');
  const row=rows.find(r=>r.agent_id===chosen);
  detail.innerHTML=row?detailHTML(row,managed?.[row.agent_id],roles,grouped.find(item=>item.row===row)?.place||placeOf(row)):'';
  dialog.querySelector('.agent-access-split').classList.toggle('without-detail',!row);
 }
 async function loadAgents(){
  const stop=waitIn(statusNode);rowsNode.innerHTML='';
  try{
   const value=await request('/api/agent-access/agents?show='+encodeURIComponent(form.show.value));
   stop();statusNode.innerHTML=value.available===false?label('This Plaza does not keep agent lists yet.'):value.more?label('Showing the first 200; narrow the filter.'):'';
   rows=value.agents||[];
   if(rows.some(r=>r.manages))await loadManaged();
   // On a phone nothing is chosen at first, so the list shows; elsewhere the first agent's detail opens beside it.
   if(!rows.some(r=>r.agent_id===chosen))chosen=narrow()?null:rows[0]?.agent_id||null;
   draw();
  }catch(error){stop();statusNode.textContent=error.message;}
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
 function showTab(name){
  dialog.querySelectorAll('[data-access-tab]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.accessTab===name)));
  dialog.querySelectorAll('[data-access-pane]').forEach(p=>{p.hidden=p.dataset.accessPane!==name;});
  if(name==='requests')loadRequests();
 }
 function choose(id){chosen=id;draw();rowsNode.querySelector('[aria-selected="true"]')?.scrollIntoView({block:'nearest'});}
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 form.addEventListener('submit',event=>event.preventDefault());
 form.q.addEventListener('input',draw);
 form.show.addEventListener('change',loadAgents);
 rowsNode.addEventListener('keydown',event=>{
  if(event.key!=='ArrowDown'&&event.key!=='ArrowUp')return;
  event.preventDefault();
  const at=shown.findIndex(r=>r.agent_id===chosen),next=shown[Math.max(0,Math.min(shown.length-1,at+(event.key==='ArrowDown'?1:-1)))];
  if(next)choose(next.agent_id);
 });
 // The bar between the list and the detail moves with the pointer, and with Left and Right.
 const split=$('.agent-access-split'),bar=$('.agent-access-bar');
 const place=px=>split.style.setProperty('--agent-access-list',Math.max(200,Math.min(split.clientWidth-260,px))+'px');
 bar.addEventListener('pointerdown',event=>{
  bar.setPointerCapture(event.pointerId);const left=split.getBoundingClientRect().left;
  const move=e=>place(e.clientX-left);
  bar.addEventListener('pointermove',move);bar.addEventListener('pointerup',()=>bar.removeEventListener('pointermove',move),{once:true});
 });
 bar.addEventListener('keydown',event=>{
  if(event.key!=='ArrowLeft'&&event.key!=='ArrowRight')return;
  event.preventDefault();place($('.agent-access-list').getBoundingClientRect().width+(event.key==='ArrowRight'?24:-24));
 });
 dialog.addEventListener('change',event=>{
  const mode=event.target.closest('[data-access-right] select[name="mode"]');
  if(mode)mode.closest('[data-access-right]').querySelector('.agent-access-roles').hidden=mode.value!=='roles';
  const role=event.target.closest('[data-access-decide] select[name="role"]');
  if(role)role.form.newRole.hidden=role.value!=='';
 });
 dialog.addEventListener('click',async event=>{
  if(event.target.closest('[data-access-close]'))dialog.close();
  const tabButton=event.target.closest('[data-access-tab]');if(tabButton)showTab(tabButton.dataset.accessTab);
  const item=event.target.closest('[data-access-agent]');if(item)choose(item.dataset.accessAgent);
  if(event.target.closest('[data-access-back]')){const was=chosen;chosen=null;draw();rowsNode.querySelector(`[data-access-agent="${CSS.escape(was||'')}"]`)?.scrollIntoView({block:'nearest'});}
  const withdraw=event.target.closest('[data-access-withdraw]');
  if(withdraw){withdraw.disabled=true;try{await send('/api/agent-access/requests/'+encodeURIComponent(withdraw.dataset.accessWithdraw)+'/withdraw','POST',{});loadRequests();}catch(error){withdraw.disabled=false;withdraw.after(document.createTextNode(' '+error.message));}}
 });
 dialog.addEventListener('submit',async event=>{
  const target=event.target;event.preventDefault();
  if(target.matches('[data-access-ask]')){
   const status=target.querySelector('[data-access-asked]'),stop=waitIn(status);
   try{await send('/api/agent-access/agents/'+encodeURIComponent(target.dataset.accessAsk)+'/requests','POST',{note:target.note.value});stop();const row=rows.find(r=>r.agent_id===target.dataset.accessAsk);if(row)row.requested=true;draw();}
   catch(error){stop();status.textContent=error.message;}
  }
  if(target.matches('[data-access-lists]')){
   const status=target.querySelector('[data-access-saved]'),stop=waitIn(status);
   const value=Object.fromEntries([...target.querySelectorAll('[data-access-right]')].map(set=>[set.dataset.accessRight,{mode:set.querySelector('select').value,roles:[...set.querySelectorAll('input:checked')].map(i=>i.value)}]));
   try{
    await send('/api/agent-access/agents/'+encodeURIComponent(target.dataset.accessLists)+'/lists','PUT',value);stop();managed=null;await loadManaged();draw();
    // The detail is drawn again from Plaza's answer; say it was saved in the new one.
    const saved=dialog.querySelector('[data-access-lists] [data-access-saved]');if(saved)saved.innerHTML=label('Saved.');
   }
   catch(error){stop();status.textContent=error.message;}
  }
  if(target.matches('[data-access-decide]')){
   const status=target.querySelector('[data-access-decided]'),stop=waitIn(status),approve=event.submitter?.value==='1';
   const body=approve?(target.role.value?{approve:true,roleId:target.role.value}:{approve:true,newRole:target.newRole.value}):{approve:false};
   try{await send('/api/agent-access/requests/'+encodeURIComponent(target.dataset.accessDecide)+'/decide','POST',body);stop();managed=null;await loadManaged();loadRequests();}
   catch(error){stop();status.textContent=error.message;}
  }
 });
 showTab(tab);
 loadAgents();
 return dialog;
}

export function installAgentAccess(deps){
 api=deps.api;notify=deps.notice||null;
 document.addEventListener('click',event=>{
  if(event.target.closest('[data-agent-access-action="open"]'))openAgentAccess(api,{tab:waiting>0?'requests':'agents'});
 });
}
