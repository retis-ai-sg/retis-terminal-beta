// Which agents this account trusts now, and the connections it made, as Plaza decides and records them:
// the latest few in settings, the whole history in a dialog that filters and saves to CSV.
// Agents and accounts show by name, never by ID; the Terminal keeps none of it.
import {ui as uiHTML,label,setUIText,t,attribute} from './i18n.js';
import {displayDateTime,displayTimezone} from './time-display.js';
import {csvCell} from './transactions-model.js';
import {openAgentDetail} from './agent-access.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const REASONS={own:'Your own agent','plaza-owner':'Approved by the Plaza owner','trusted-account':'From an account you trust',
 paired:'Paired with this device'};
const BASES={registered_owner:'Your own agent',same_owner:'Same owner',owner_approved_agent:'Approved by the Plaza owner',
 viewer_trusted_account:'From an account you trust',published_practice:'Published practice'};
const OUTCOMES={used:'Used',issued:'Not used',revoked:'Revoked'};
let api=null;

export function agentTrustHTML(){
 queueMicrotask(()=>load());
 return uiHTML`<section class="agent-trust" data-agent-trust><h3>Trusted agents</h3><p data-agent-trust-status role="status">Loading…</p></section>`;
}

// The trusted agents table filters by any column, sorts by any column's header and resizes a column by dragging its
// header's edge, or with Left and Right on it (Alvin, 2026-12-01). The choices last while this page is open.
const COLUMNS=[['name','Agent'],['owner','Owner'],['reason','Trusted because'],['status','Status']];
// Plaza's order (the reason, then the name) until a header is chosen.
const tableView={sort:null,descending:false,filter:'',widths:null};
let shownOverview={agents:[]};
function cellText(a,key){
 if(key==='reason')return t(REASONS[a.reason]||REASONS['plaza-owner']);
 if(key==='status')return t(a.online?'Online':'Offline');
 if(key==='owner')return a.ownerIsYou?t('{0} (you)',a.owner||''):String(a.owner||'');
 return String(a.name||'');
}
export function shownAgents(agents,view=tableView){
 const needle=String(view.filter||'').trim().toLowerCase();
 const rows=needle?agents.filter(a=>COLUMNS.some(([key])=>cellText(a,key).toLowerCase().includes(needle))):agents.slice();
 if(!view.sort)return rows;
 const order=view.descending?-1:1;
 return rows.sort((x,y)=>cellText(x,view.sort).localeCompare(cellText(y,view.sort),undefined,{numeric:true,sensitivity:'base'})*order);
}
// A row opens that agent's detail, with who may see and use it for an agent this account manages (Alvin, 2026-12-02:
// Agents and requests no longer lists the trusted agents again). The rows drawn last are what a click names.
let drawnRows=[];
function agentRowsHTML(agents){
 drawnRows=agents;
 return agents.map((a,index)=>`<tr data-agent-trust-row="${index}" tabindex="0"><td class="wrap">${esc(a.name)}${a.current?uiHTML`<small class="current-terminal">(this Terminal)</small>`:''}</td><td${a.ownerUnnamed?' class="owner-unnamed" '+attribute('title','This account hasn’t published a name on Plaza.'):''}>${a.ownerIsYou?label('{0} (you)',a.owner||''):esc(a.owner)||'—'}</td><td class="nowrap">${label(REASONS[a.reason]||REASONS['plaza-owner'])}</td><td class="nowrap">${label(a.online?'Online':'Offline')}</td></tr>`).join('');
}
function sortState(key){return tableView.sort===key?(tableView.descending?'descending':'ascending'):'none';}
export function trustedHTML(overview){
 shownOverview=overview;
 const agents=overview.agents||[],accounts=overview.accounts||[],shown=shownAgents(agents);
 const cols=COLUMNS.map(([key])=>`<col data-agent-trust-col="${key}"${tableView.widths?.[key]?` style="width:${tableView.widths[key]}px"`:''}>`).join('');
 const heads=COLUMNS.map(([key,text])=>`<th aria-sort="${sortState(key)}"><button type="button" class="agent-trust-sort" data-agent-trust-sort="${key}">${label(text)}</button><span class="agent-trust-resize" role="separator" aria-orientation="vertical" tabindex="0" data-agent-trust-resize="${key}" ${attribute('aria-label','Resize the {0} column',t(text))}></span></th>`).join('');
 const table=`<div class="agent-trust-tools"><input type="search" data-agent-trust-filter value="${esc(tableView.filter)}" ${attribute('placeholder','Filter agents')} ${attribute('aria-label','Filter agents')}><small data-agent-trust-count>${label('{0} of {1} agents',shown.length,agents.length)}</small></div>`
  +`<div class="agent-trust-scroll"><table class="agent-trust-table${tableView.widths?' resized':''}"${tableView.widths?` style="width:${tableWidth()}px"`:''} data-agent-trust-table><colgroup>${cols}</colgroup><thead><tr>${heads}</tr></thead><tbody data-agent-trust-rows>${agentRowsHTML(shown)}</tbody></table></div>`;
 const trusted=accounts.map(a=>uiHTML`<li>${esc(a.name)} · ${label('{0} agents',a.agentCount)}</li>`).join('');
 return uiHTML`<h3>Trusted agents</h3>${agents.length?table:uiHTML`<p>Plaza trusts no agents for this account yet.</p>`}
  <h4>Accounts you trust</h4>${accounts.length?`<ul class="agent-trust-accounts">${trusted}</ul>`:uiHTML`<p>You trust no other accounts.</p>`}
  <p><a href="${esc(overview.trustPage)}" target="_blank" rel="noopener">${label('Manage trusted accounts on Plaza')}</a></p>`;
}

export function connectionRowsHTML(rows){
 return uiHTML`<div class="agent-trust-scroll"><table class="agent-trust-table"><thead><tr><th>Date / time</th><th>Agent</th><th>Operation</th><th>Allowed because</th><th>Outcome</th></tr></thead><tbody>${rows.map(row=>`<tr><td class="nowrap">${esc(displayDateTime(row.issuedAt))}</td><td class="wrap">${esc(row.agent)}${row.onward?uiHTML` <small>(onward)</small>`:''}</td><td>${esc(row.operation||'—')}</td><td class="nowrap">${label(BASES[row.basis]||'—')}</td><td class="nowrap">${label(OUTCOMES[row.outcome]||OUTCOMES.issued)}</td></tr>`).join('')}</tbody></table></div>`;
}

export function filterConnections(rows,{query='',outcome='',from='',to=''}={}){
 const needle=query.trim().toLowerCase();
 return rows.filter(row=>{
  const day=displayDateTime(row.issuedAt).slice(0,10);
  return (!outcome||row.outcome===outcome)&&(!from||day>=from)&&(!to||day<=to)
   &&(!needle||[row.agent,row.operation,row.caller].join(' ').toLowerCase().includes(needle));
 });
}

export function connectionsCSV(rows){
 const zone=displayTimezone();
 const lines=[['Date/time','Time zone','Agent','Operation','Called from','Allowed because','Outcome','Onward call'].map(csvCell).join(',')];
 for(const row of rows)lines.push([displayDateTime(row.issuedAt),zone,row.agent,row.operation,row.caller,row.basis,row.outcome,row.onward?'yes':'no'].map(csvCell).join(','));
 return '﻿'+lines.join('\r\n');
}

async function content(){
 const [overview,recent]=await Promise.all([api('/api/agent-trust/overview'),api('/api/agent-trust/history?limit=10')]);
 return trustedHTML(overview)+uiHTML`<div class="points-recent-head"><h3>Connection history</h3><button type="button" class="button" data-agent-trust-action="history">Open history</button></div>`
  +(recent.entries.length?connectionRowsHTML(recent.entries):uiHTML`<p>No connections yet.</p>`)
  +uiHTML`<small>${label('Plaza keeps {0} days of connections.',recent.keptDays||90)}</small>`;
}

async function load(){
 const nodes=[...document.querySelectorAll('[data-agent-trust]:not([data-loading])')];
 if(!nodes.length||!api)return;
 nodes.forEach(node=>node.dataset.loading='1');
 try{
  const html=await content();
  nodes.forEach(node=>{node.innerHTML=html;});
 }catch(error){nodes.forEach(node=>{delete node.dataset.loading;const status=node.querySelector('[data-agent-trust-status]');if(status)status.textContent=error.message;});}
}

// A computer paired with this device that approved it, was forgotten, came back or went away changes the agents this
// account uses (local-resources.js tells): the list loads again at once (Alvin, 2026-12-03: "when paired, the agent
// list not refresh"). The list shown stays, under a line counting the seconds, until the new one comes.
let reloading=null;
async function reload(){
 if(reloading){reloading.again=true;return;}
 const nodes=[...document.querySelectorAll('[data-agent-trust][data-loading]')];
 if(!nodes.length||!api)return;
 reloading={again:false};
 const started=Date.now(),lines=nodes.map(node=>{
  const line=document.createElement('p');line.dataset.agentTrustWaiting='';line.setAttribute('role','status');
  const heading=node.querySelector('h3');if(heading)heading.after(line);else node.prepend(line);return line;
 });
 const tick=()=>lines.forEach(line=>setUIText(line,'Loading… {0} s',Math.floor((Date.now()-started)/1000)));
 tick();const counter=setInterval(tick,1000);
 try{
  const html=await content();
  for(const node of nodes){
   if(!node.isConnected)continue;
   // Someone typing in the filter keeps typing there.
   const typing=document.activeElement?.matches?.('[data-agent-trust-filter]')&&node.contains(document.activeElement);
   node.innerHTML=html;
   if(typing){const filter=node.querySelector('[data-agent-trust-filter]');if(filter){filter.focus();filter.setSelectionRange?.(filter.value.length,filter.value.length);}}
  }
 }catch(error){lines.forEach(line=>{line.textContent=error.message;});}
 finally{clearInterval(counter);const again=reloading.again;reloading=null;if(again)reload();}
}

export function openConnectionHistory(request=api){
 const dialog=document.createElement('dialog');dialog.className='points-history agent-trust-history';
 dialog.innerHTML=uiHTML`<header class="points-history-header"><div><h2>Connection history</h2><small data-connections-count></small></div><button type="button" data-connections-close aria-label="Close">×</button></header><form class="points-history-filters" data-connections-filters><label>Search<input type="search" name="query" placeholder="Agent or operation"></label><label>Outcome<select name="outcome"><option value="">All outcomes</option>${Object.entries(OUTCOMES).map(([key,text])=>`<option value="${key}">${esc(t(text))}</option>`).join('')}</select></label><label>From<input type="date" name="from"></label><label>To<input type="date" name="to"></label><button type="reset" class="button">Clear</button><button type="button" class="button" data-connections-csv disabled>Save as CSV</button></form><div class="points-history-body"><div data-connections-table></div><p data-connections-status role="status"></p><button type="button" class="button" data-connections-more hidden>Load older</button></div>`;
 document.body.append(dialog);dialog.showModal();
 const form=dialog.querySelector('[data-connections-filters]'),more=dialog.querySelector('[data-connections-more]');let rows=[],next=null;
 const selected=()=>filterConnections(rows,Object.fromEntries(new FormData(form)));
 function render(){
  const shown=selected();
  setUIText(dialog.querySelector('[data-connections-count]'),'{0} of {1} connections',shown.length,rows.length);
  dialog.querySelector('[data-connections-table]').innerHTML=shown.length?connectionRowsHTML(shown):'';
  dialog.querySelector('[data-connections-status]').innerHTML=!rows.length?label('No connections yet.'):!shown.length?label('No connections match these filters.'):'';
  dialog.querySelector('[data-connections-csv]').disabled=!shown.length;
  more.hidden=!next;
 }
 async function page(){
  try{
   const value=await request('/api/agent-trust/history?limit=200'+(next?'&before='+encodeURIComponent(next):''));
   rows=rows.concat(value.entries||[]);next=value.next||null;render();
  }catch(error){dialog.querySelector('[data-connections-status]').textContent=error.message;}
 }
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 form.addEventListener('submit',event=>event.preventDefault());
 form.addEventListener('input',render);
 form.addEventListener('reset',()=>setTimeout(render,0));
 dialog.addEventListener('click',event=>{
  if(event.target.closest('[data-connections-close]'))dialog.close();
  if(event.target.closest('[data-connections-more]'))page();
  if(!event.target.closest('[data-connections-csv]'))return;
  const url=URL.createObjectURL(new Blob([connectionsCSV(selected())],{type:'text/csv;charset=utf-8'})),link=document.createElement('a');
  link.href=url;link.download='connection-history-'+new Date().toISOString().slice(0,10)+'.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
 page();
 return dialog;
}

function redrawAgents(){
 const agents=shownOverview.agents||[],shown=shownAgents(agents);
 document.querySelectorAll('[data-agent-trust-table]').forEach(table=>{
  table.querySelector('[data-agent-trust-rows]').innerHTML=agentRowsHTML(shown);
  table.querySelectorAll('[data-agent-trust-sort]').forEach(button=>button.closest('th').setAttribute('aria-sort',sortState(button.dataset.agentTrustSort)));
  const count=table.closest('[data-agent-trust]')?.querySelector('[data-agent-trust-count]');
  if(count)count.innerHTML=label('{0} of {1} agents',shown.length,agents.length);
 });
}
/** Fixed column widths from what each column shows now, so dragging one edge moves that column only. */
function fixWidths(table){
 if(!tableView.widths){
  tableView.widths={};
  table.querySelectorAll('thead th').forEach((th,index)=>{tableView.widths[COLUMNS[index][0]]=Math.round(th.getBoundingClientRect().width);});
 }
 table.classList.add('resized');
 table.querySelectorAll('[data-agent-trust-col]').forEach(col=>{col.style.width=tableView.widths[col.dataset.agentTrustCol]+'px';});
}
const tableWidth=()=>Object.values(tableView.widths||{}).reduce((sum,width)=>sum+width,0);
function resize(table,key,width){
 fixWidths(table);
 tableView.widths[key]=Math.max(60,Math.min(800,Math.round(width)));
 table.querySelector(`[data-agent-trust-col="${key}"]`).style.width=tableView.widths[key]+'px';
 // A fixed layout needs the table's own width: the columns' sum, so one column grows without squeezing the others.
 table.style.width=tableWidth()+'px';
}
export function agentDetail(a){
 return {name:a.name,agentId:a.agentId||'',mine:!!a.ownerIsYou,fields:[['Owner',cellText(a,'owner')],['Trusted because',cellText(a,'reason')],['Status',cellText(a,'status')]]};
}
function openRow(row){const a=drawnRows[Number(row.dataset.agentTrustRow)];if(a)openAgentDetail(agentDetail(a),api);}
export function installAgentTrust(deps){
 api=deps.api;
 document.addEventListener('phemacast:agents-changed',()=>reload());
 document.addEventListener('click',event=>{
  if(event.target.closest('[data-agent-trust-action="history"]'))openConnectionHistory();
  const row=event.target.closest?.('[data-agent-trust-row]');if(row)openRow(row);
  const sort=event.target.closest('[data-agent-trust-sort]');
  if(sort){
   const key=sort.dataset.agentTrustSort;
   tableView.descending=tableView.sort===key?!tableView.descending:false;tableView.sort=key;redrawAgents();
  }
 });
 document.addEventListener('input',event=>{
  const filter=event.target.closest?.('[data-agent-trust-filter]');
  if(filter){tableView.filter=filter.value;redrawAgents();}
 });
 document.addEventListener('pointerdown',event=>{
  const handle=event.target.closest?.('[data-agent-trust-resize]');if(!handle)return;
  event.preventDefault();
  const table=handle.closest('table'),key=handle.dataset.agentTrustResize,th=handle.closest('th');
  const startX=event.clientX,startWidth=th.getBoundingClientRect().width;
  handle.setPointerCapture?.(event.pointerId);
  const move=e=>resize(table,key,startWidth+e.clientX-startX);
  const stop=()=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',stop);handle.removeEventListener('pointercancel',stop);};
  handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',stop);handle.addEventListener('pointercancel',stop);
 });
 document.addEventListener('keydown',event=>{
  const row=event.target.closest?.('[data-agent-trust-row]');
  if(row&&(event.key==='Enter'||event.key===' ')){event.preventDefault();openRow(row);return;}
  const handle=event.target.closest?.('[data-agent-trust-resize]');
  if(!handle||(event.key!=='ArrowLeft'&&event.key!=='ArrowRight'))return;
  event.preventDefault();
  const th=handle.closest('th');
  resize(handle.closest('table'),handle.dataset.agentTrustResize,th.getBoundingClientRect().width+(event.key==='ArrowRight'?16:-16));
 });
}
