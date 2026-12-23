// AI apps that control this Terminal's windows (mcp_access.py). An AI app on this computer asks to sign in; a window
// shows "<app> wants to control this account's Terminal windows" with Allow and Deny. One Allow covers every window of
// that account, on any Plaza; several accounts may each allow the same app (Alvin, 2026-11-27). Terminal settings →
// AI apps holds the points AI apps may spend per day, the apps this account allowed (each with Revoke), and the apps
// only other accounts allowed (each with Allow for this account). An app never adds an account itself. The Terminal
// decides nothing an app does beyond this.
// An app outside this computer signs in at the account's own address on its Plaza (remote_link.py), once the person turns
// that on here. It asks on the same card, which then says so, and has its own list, Revoke and record of use below.
import {ui as html,label,t} from './i18n.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// `asks`: whether this page asks (polls sign-in requests, shows the Allow card). The Terminal's own page does, and a
// Retis Window only while it is the window in front, so the card is where the person looks and no window behind
// polls (Hermes re-test, 2026-12-12: in Separate windows the person was in a Phema window, and the card only on the
// toolbar). Every signed-in page, Settings among them, lists and revokes the apps (O18, 2026-12-09).
let api,signedIn=()=>false,asks=()=>true,preferences=()=>({}),approvals=[],elsewhere=[],loaded=false,available=true,warning='',timer=null,asking=new Set();
// A sign-in opens the AI app's waiting page in a new tab, which hides this one: a hidden window keeps checking, less
// often, and flags its tab title, so the person can find the window that asks.
export const VISIBLE_MS=3000,HIDDEN_MS=15000;
let checked=-Infinity,flagged=null;
const refusedAnswers=new Map();  // a request → why Plaza didn't take the person's Allow; the card asks again with it

const time=value=>value?new Date(value*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):label('Never');
const address=()=>location.origin+'/mcp';
// How to connect: one command per AI app, each opening its own sign-in (Claude Code, Codex CLI, Hermes Agent v1.0.0).
const CONNECT_COMMANDS=[
 url=>`claude mcp add --transport http retis-terminal ${url}`,
 url=>`codex mcp add retis-terminal --url ${url}`,
 url=>`hermes mcp add retis-terminal --url ${url} --auth oauth`];
// This window's name for the How to connect example (session-name.js keeps it); a placeholder when it has none. The name
// goes in a header, and AI apps send a header only in plain ASCII (Node's fetch and Python's httpx refuse other
// letters), so a name in other letters shows a placeholder and a line asking for a new name.
const ownName=()=>String(preferences().sessionName||'').trim();
const sendable=name=>/^[\x20-\x7e]*$/.test(name);
const sessionLabel=()=>{const name=ownName();return !name?t('Terminal window name'):sendable(name)?name:'<'+t('Terminal window name')+'>';};
// Codex keeps its servers in ~/.codex/config.toml, and `codex mcp add` takes no header: its server's table there takes
// `http_headers`. JSON's quoting writes a TOML string.
// One shell word: in double quotes when it holds none of " $ ` \ ! (as typed in POSIX shells, cmd.exe and PowerShell);
// else in single quotes, each ' written as '\'' (POSIX shells).
const shellWord=text=>/["$`\\!]/.test(text)?"'"+String(text).replace(/'/g,"'\\''")+"'":'"'+text+'"';
// A command line keeps its spaces as they are, so a copied "Desk  2" keeps both.
const MONO='<p class="mono" style="white-space:pre-wrap">';
const codexServer=()=>`[mcp_servers.retis-terminal]\nurl = ${JSON.stringify(address())}\nhttp_headers = { "X-Retis-Window" = ${JSON.stringify(sessionLabel())} }`;

function paint(){
 for(const container of document.querySelectorAll('[data-ai-apps]')){
  const body=container.querySelector('[data-ai-app-list]');
  body.innerHTML=!available?html`<tr><td colspan="3">${label('AI apps can’t connect to this Terminal.')}</td></tr>`
   :approvals.length?approvals.map(a=>html`<tr><td><strong>${esc(a.clientName)}</strong></td><td>${time(a.created)} · ${time(a.lastUsed)}</td><td><button type="button" class="text-button" data-revoke-ai-app="${esc(a.id)}">${label('Revoke')}</button></td></tr>`).join('')
   :html`<tr><td colspan="3">${label(loaded?'No AI app is allowed for this account.':'Loading…')}</td></tr>`;
  if(available)body.innerHTML+=elsewhere.map(a=>html`<tr class="ai-app-elsewhere"><td><strong>${esc(a.clientName)}</strong><br><small class="muted">${label('Allowed by another account on this Terminal')}</small></td><td>${time(a.created)} · ${time(a.lastUsed)}</td><td><button type="button" class="text-button" data-add-ai-app-account="${esc(a.id)}">${label('Allow for this account')}</button></td></tr>`).join('');
  // The note is plain text (a saved note or an error), so it never shows markup.
  container.querySelector('[data-ai-app-warning]').textContent=warning;
 }
 paintRemote();
}

async function load(){
 if(!signedIn()){approvals=[];elsewhere=[];loaded=true;paint();return;}
 try{const listed=await api('/api/mcp/approvals');approvals=listed.approvals||[];elsewhere=listed.elsewhere||[];warning='';}
 catch(error){if(error.status===404)available=false;else warning=error.message;}
 finally{loaded=true;paint();}
}

// --- AI apps outside this computer: the switch, this account's address, its apps, and what they used ----------------------------
// `remote`, `apps` and `log` are null until this Terminal answered; `busy` names what the person just asked for.
const fresh=()=>({remote:null,apps:null,log:null,error:'',note:'',busy:'',since:Date.now(),asked:Date.now(),confirming:false,logOpen:false,copied:false});
const OUTCOMES={done:'Done',failed:'Failed',refused:'Refused',stopped:'Stopped',running:'Running'};
let outside=fresh(),remoteTimer=null,remoteTick=null;
const seconds=since=>Math.max(0,Math.floor((Date.now()-since)/1000));
const waitingFor=(key,since)=>html`<p class="muted" role="status">${label(key,seconds(since))}</p>`;
const onScreen=()=>document.querySelectorAll('[data-ai-remote]');

function remoteHTML(){
 const {remote,apps,log,error,busy}=outside,problem=error?html`<p role="alert">${label(error)}</p>`:'';
 if(!remote)return problem||waitingFor('Loading… {0} s',outside.asked);
 const {on,connected,available,address}=remote;
 let out=html`<label><input type="checkbox" data-ai-remote-switch ${on?'checked':''} ${busy||!available&&!on?'disabled':''}><span>${label('AI apps outside this computer can use this account\'s Terminal windows')}</span></label>`;
 out+=html`<p class="muted">${remote.reason?label(remote.reason):label('Each app needs your Allow here. Retis\'s servers carry the apps\' requests and answers.')}</p>`;
 if(busy==='switch')out+=waitingFor(on?'Connecting… {0} s':'Turning off… {0} s',outside.since);
 else if(on&&!connected)out+=waitingFor('Connecting… {0} s',outside.since)+(remote.problem?html`<p role="alert">${label(remote.problem)}</p>`:'');
 if(on&&address){
  out+=html`<div class="ai-remote-address"><input readonly value="${esc(address)}" aria-label="${esc(t('Address for this account'))}" data-ai-remote-address><button type="button" class="button subtle" data-ai-remote="copy">${label(outside.copied?'Copied':'Copy')}</button><button type="button" class="button subtle" data-ai-remote="replace" ${busy||!connected?'disabled':''}>${label('Replace')}</button></div>`;
  out+=busy==='replace'?waitingFor('Replacing… {0} s',outside.since):outside.confirming?html`<div class="ai-remote-confirm" role="alertdialog"><p>${label('The address above stops, and every app below must be allowed again.')}</p><button type="button" class="button subtle" data-ai-remote="keep">${label('Cancel')}</button><button type="button" class="button primary" data-ai-remote="replace-now">${label('Replace address')}</button></div>`
   :html`<p class="muted">${label('Give an app this address as its MCP server. It asks you here when it signs in.')}</p>`;
 }
 out+=problem+(outside.note?html`<p role="status">${label(outside.note)}</p>`:'');
 // list-detail: none, at most 5 apps, each shown whole in its row
 if(on&&connected)out+=apps===null?(error?'':waitingFor('Loading… {0} s',outside.asked)):!apps.length?html`<p class="muted">${label('No app outside this computer is allowed yet.')}</p>`
  :html`<table class="scheduled-runs"><thead><tr><th>${label('AI app')}</th><th>${label('Approved · last used')}</th><th></th></tr></thead><tbody>${apps.map(a=>html`<tr><td><strong>${esc(a.clientName)}</strong><small>${esc(a.redirect)}</small></td><td>${time(a.created)} · ${time(a.lastUsed)}</td><td><button type="button" class="text-button" data-ai-remote="revoke" data-app="${esc(a.id)}" ${busy?'disabled':''}>${label('Revoke')}</button></td></tr>`).join('')}</tbody></table>`;
 if(on||remote.used)out+=html`<details data-ai-remote-log ${outside.logOpen?'open':''}><summary>${label('What they used')}</summary>${outside.logOpen?logHTML(log):''}</details>`;
 return out;
}

function logHTML(log){
 if(!log)return waitingFor('Loading… {0} s',outside.asked);
 const kept=html`<p class="muted">${log.total>log.calls.length?label('The latest {0} of {1} uses.',log.calls.length,log.total)+' ':''}${label('Kept on this computer for 30 days, without what the app asked or got.')}</p>`;
 if(!log.calls.length)return html`<p class="muted">${label('Nothing in the last 30 days.')}</p>`;
 // list-detail: none, a record of times, not items to open
 return kept+html`<table class="scheduled-runs ai-remote-log"><thead><tr><th>${label('Time')}</th><th>${label('AI app')}</th><th>${label('Tool')}</th><th>${label('Window')}</th><th>${label('Result')}</th></tr></thead><tbody>${log.calls.map(c=>html`<tr><td>${time(c.at)}</td><td>${esc(c.app)}</td><td class="mono">${esc(c.tool)}</td><td>${esc(c.window)||'–'}</td><td>${label(OUTCOMES[c.outcome]||'Done')}</td></tr>`).join('')}</tbody></table>`;
}

// Where the person's focus is in the panel, found again after it is drawn anew.
const PLACES=['[data-ai-remote-switch]','[data-ai-remote-address]','[data-ai-remote-log] summary'];
const focusedIn=place=>{const node=document.activeElement;if(!node||!place.contains?.(node))return '';
 return node.dataset.aiRemote?`[data-ai-remote="${node.dataset.aiRemote}"]${node.dataset.app?`[data-app="${node.dataset.app}"]`:''}`:PLACES.find(place=>node.matches(place))||'';};
function paintRemote(){
 const places=onScreen();
 for(const place of places){const next=remoteHTML();
  // Drawn again only when it changed: a selected address, or the person's focus, stays while nothing new is said.
  if(place._drawn===next&&place.innerHTML===place._shown)continue;
  const focused=focusedIn(place);place.innerHTML=place._drawn=next;place._shown=place.innerHTML;if(focused)place.querySelector(focused)?.focus();}
 // The seconds count while something is waited for.
 const waits=places.length&&(!outside.remote||outside.busy||outside.remote.on&&(!outside.remote.connected||outside.apps===null)||outside.logOpen&&!outside.log);
 if(waits&&!remoteTick)remoteTick=setInterval(()=>{if(!onScreen().length){clearInterval(remoteTick);remoteTick=null;return;}paintRemote();},1000);
 if(!waits&&remoteTick){clearInterval(remoteTick);remoteTick=null;}
}

async function loadRemote(){
 clearTimeout(remoteTimer);
 if(!onScreen().length||!signedIn())return;
 const asked=outside;
 if(!outside.busy)try{
  const was=outside.remote,now=await api('/api/mcp/remote',{cache:'no-store'});
  if(asked!==outside)return;  // Settings was opened again meanwhile
  if(!outside.busy){
   if(now.on&&!now.connected&&(!was||was.connected||!was.on))outside.since=Date.now();
   if(was&&was.address!==now.address)outside.apps=outside.log=null;  // another address, or another account's window now
   outside.remote=now;outside.error='';
   if(now.on&&now.connected&&outside.apps===null)loadRemoteApps();
   if(outside.logOpen)loadLog();
  }
 }catch(error){if(asked!==outside)return;if(error.status===404){for(const place of onScreen())place.remove();return;}outside.error=error.message;}
 paintRemote();
 remoteTimer=setTimeout(loadRemote,outside.remote?.on&&!outside.remote.connected?2000:15000);
}
async function loadRemoteApps(){
 const asked=outside;outside.asked=Date.now();paintRemote();
 try{const {apps}=await api('/api/mcp/remote/apps',{cache:'no-store'});if(asked===outside){outside.apps=apps||[];outside.error='';}}
 catch(error){if(asked===outside)outside.error=error.message;}
 paintRemote();
}
async function loadLog(){
 const asked=outside;if(!outside.log){outside.asked=Date.now();setTimeout(paintRemote);}  // after the click has opened it
 try{const log=await api('/api/mcp/remote/log',{cache:'no-store'});if(asked===outside)outside.log=log;}
 catch(error){if(asked===outside)outside.error=error.message;}
 paintRemote();
}
/** One thing the person asked for here: what is shown meanwhile, then this Terminal's answer, or why not. */
async function askRemote(busy,path,options,after){
 const asked=outside;Object.assign(outside,{busy,since:Date.now(),error:'',note:'',confirming:false,copied:false});paintRemote();
 let failed='';
 try{const answer=await api('/api/mcp/remote'+path,options);if(asked===outside)after(answer);}
 catch(error){failed=error.message;}
 if(asked!==outside)return;
 outside.busy='';await loadRemote();
 if(failed){outside.error=failed;paintRemote();}
}
async function copyAddress(){
 const field=[...onScreen()].map(place=>place.querySelector('[data-ai-remote-address]')).find(Boolean);if(!field)return;
 try{await navigator.clipboard.writeText(field.value);}catch{field.select?.();if(!document.execCommand?.('copy'))return;}
 outside.copied=true;paintRemote();
}
function remoteClick(button){
 const act=button.dataset.aiRemote;
 if(act==='copy')return copyAddress();
 if(act==='replace'||act==='keep'){outside.confirming=act==='replace';outside.copied=false;return paintRemote();}
 if(act==='replace-now')return askRemote('replace','/replace',{method:'POST',body:{}},now=>{outside.remote=now;outside.apps=null;});
 if(act==='revoke')return askRemote('revoke','/apps/'+encodeURIComponent(button.dataset.app)+'/revoke',{method:'POST',body:{}},answer=>{outside.apps=(outside.apps||[]).filter(a=>a.id!==button.dataset.app);
  if(answer.plazaTold===false)outside.note='This Terminal refuses that app from now on. Plaza didn\'t answer and is told the next time this list opens.';});
}
function remoteSwitch(box){
 const on=box.checked;if(outside.remote)outside.remote={...outside.remote,on,connected:false};
 return askRemote('switch','',{method:'PUT',body:{on}},now=>{outside.remote=now;outside.apps=null;});
}

export function aiAppsHTML(){
 // Settings draws itself again while it is open: the panel goes on from where it was.
 if(!onScreen().length)outside=fresh();
 queueMicrotask(()=>{load();loadRemote();});
 const budget=Number(preferences().aiPointsPerDay||0);
 return html`<section data-ai-apps><p>${label('AI apps on this computer, such as Claude Code or Codex, can control this account\'s Terminal windows once you allow them here.')}</p>
<form class="ai-app-budget" data-ai-app-budget><label>${label('Points AI apps may spend per day')}<input name="points" type="number" min="0" max="1000000" step="1" value="${budget}" required></label><button class="button subtle" type="submit">${label('Save')}</button></form>
<p class="muted">${label('0 means AI apps can use only free actions.')}</p>
<details><summary>${label('How to connect')}</summary><p>${label('Connect an AI app at {0}. Allowing it in one window allows it for that account\'s windows.',address())}</p>${CONNECT_COMMANDS.map(command=>`${MONO}${esc(command(address()))}</p>`).join('')}<p>${label('It acts in the window each call names, or else in the last used open window. To have it use one window unless a call names another, name that window in the setting:')}</p>${sendable(ownName())?'':html`<p role="note">${label('AI apps can send only a window name in A–Z letters, digits and spaces. To use it this way, rename this window.')}</p>`}${MONO}claude mcp add --transport http --header ${esc(shellWord('X-Retis-Window: '+sessionLabel()))} retis-terminal ${esc(address())}</p><p>${label('Codex: add the last line under its server in ~/.codex/config.toml:')}</p>${MONO}${esc(codexServer())}</p><p>${label('Other MCP apps: send this header with each request:')}</p>${MONO}X-Retis-Window: ${esc(sessionLabel())}</p></details>
<h3>${label('Approved AI apps')}</h3><table class="scheduled-runs"><thead><tr><th>${label('AI app')}</th><th>${label('Approved · last used')}</th><th></th></tr></thead><tbody data-ai-app-list></tbody></table>
<p data-ai-app-warning role="status"></p>
<h3>${label('Outside this computer')}</h3><div class="ai-remote" data-ai-remote>${remoteHTML()}</div></section>`;
}

// --- "<app> wants to control this account's Terminal windows": Allow / Deny ------------------------------------------------------------
// What the card says an Allow gives, only as far as mcp_access.py enforces it: one Allow covers
// every window of this account in this Terminal (this Terminal keeps the approval of an app on this computer, Plaza
// that of an app outside it); some of what an app may do; what no tool does (read keys, approve access, change its
// budget, take an agent view's delete, send or schedule actions, which view_action refuses); the daily AI points the
// window it works in allows (each window sets its own; it may name any window, and spending in all of them counts
// together), and what counts (refresh, ask, use_control and view_action; an agent may use only the last two); and where
// to revoke it. An agent (an `agent-r-` request) reads, and each change it asks for waits for its own Allow.
const MAY=['Read windows, panels, workspaces and Phemas','Open Phemas, set parameters, and arrange or close windows',
 'Click and fill page controls, and take the actions agent views offer AI apps',
 'Change the settings of the windows it works in, such as language and theme','Ask Personas and run steps that cost points'];
function allowing(r,budget){
 const agent=/^agent-r-/.test(r.id),may=agent?html`<p>${label('It reads this account\'s windows; each change it asks for waits for your Allow.')}</p>`
  :html`<div><p>${label('Among other things, it can:')}</p><ul style="margin:2px 0 0;padding-left:18px">${MAY.map(key=>html`<li>${label(key)}</li>`).join('')}</ul></div>`;
 return html`<div style="display:grid;gap:6px;margin-top:8px;font-size:12px"><p>${label('One Allow covers every window of this account in this Terminal.')}</p>${may}<p>${label('It can\'t read keys, approve access, change its points budget, or take an agent view\'s delete, send or schedule actions.')}</p><p class="muted">${label('Each window sets how many points AI apps may spend per day while working there; this window: {0}. It may work in any of this account\'s windows, and spending in all of them counts together.',budget)} ${agent?label('What counts: controls and agent view actions. Going over needs your Allow.'):label('What counts: refreshes, Persona questions, controls and agent view actions. Going over needs your Allow.')}</p><p class="muted">${label('Revoke it any time in Terminal settings › AI apps.')}</p></div>`;
}
function prompt(requests,budget){
 let card=document.querySelector('[data-ai-app-request]');
 const open=requests.filter(r=>!asking.has(r.id));
 if(!open.length){card?.remove();return;}
 if(!card){card=document.createElement('div');card.dataset.aiAppRequest='';card.setAttribute('role','alertdialog');
  // In the middle of the window, where the person looks, not a corner they may miss (Alvin, 2026-11-26).
  card.style.cssText='position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:1000;width:min(24rem,calc(100vw - 32px));box-sizing:border-box;padding:16px;background:var(--raised);color:var(--text);border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35);display:flex;flex-direction:column';
  document.body.append(card);}
 // Never taller than the window: its words scroll, and a refusal and Allow and Deny stay in view. On a toolbar strip
 // app.js places it under the toolbar's row and caps it at what the strip can grow to; out of one (Separate windows
 // turned off while it waits), it comes back to the middle at the next check.
 if(!document.documentElement?.hasAttribute?.('data-toolbar-strip'))Object.assign(card.style,{top:'50%',transform:'translate(-50%,-50%)',maxHeight:'calc(100vh - 16px)'});
 const r=open[0],name=r.clientName;  // label() writes its values as text
 // An app outside this computer: say so, where its sign-in goes back to, and who carries what it asks and gets. Its name
 // is its own word for itself, so the person allows only a sign-in they started.
 const asked=r.remote?html`<p><strong>${label('{0} wants to control this account\'s Terminal windows from outside this computer.',name)}</strong></p><p>${label('Allow it only if you just started this sign-in. It goes back to {0}.',r.redirect)}</p><p class="muted">${label('Retis\'s servers carry this app\'s requests and answers.')}</p>`
  :html`<p><strong>${label('{0} wants to control this account\'s Terminal windows.',name)}</strong></p>`;
 // Why Plaza refused the last Allow sits outside the words that scroll, just above the buttons, so it is always seen.
 const refused=refusedAnswers.has(r.id)?html`<p role="alert" style="flex:none;margin-top:8px">${label(refusedAnswers.get(r.id))}</p>`:'';
 const next=html`<div style="overflow:auto;min-height:0;flex:0 1 auto">${asked}${allowing(r,budget)}</div>${refused}<div style="display:flex;flex:none;gap:8px;justify-content:flex-end;margin-top:10px"><button type="button" class="button subtle" data-ai-app-decision="deny" data-request="${esc(r.id)}">${label('Deny')}</button><button type="button" class="button primary" data-ai-app-decision="allow" data-request="${esc(r.id)}">${label('Allow')}</button></div>`;
 // Drawn again only when it changed: each check every 3 s keeps where the person scrolled to and the focus.
 if(card._drawn!==next)card.innerHTML=card._drawn=next;
}

// "● <app> is waiting for your Allow" in the tab title while this window is hidden and a request waits. The title's own
// translation key steps aside meanwhile (as app.js does for status titles) and comes back unchanged.
function flag(requests){
 const node=document.querySelector('title'),waiting=document.hidden&&requests.find(r=>!asking.has(r.id));
 if(waiting&&!flagged){flagged={title:document.title,key:node?.dataset.uiKey,args:node?.dataset.uiArgs,text:''};if(node){delete node.dataset.uiKey;delete node.dataset.uiArgs;}}
 if(waiting){flagged.text='● '+t('{0} is waiting for your Allow',waiting.clientName||t('An AI app'));if(document.title!==flagged.text)document.title=flagged.text;return;}
 if(!flagged)return;
 const was=flagged;flagged=null;
 if(document.title===was.text)document.title=was.title;
 if(node&&was.key!==undefined){node.dataset.uiKey=was.key;node.dataset.uiArgs=was.args??'[]';}
}

async function watch(now=Date.now()){
 // A window that stops asking (it is no longer in front) takes its card away; the one in front shows it.
 if(!available||!signedIn()||!asks()){flag([]);document.querySelector('[data-ai-app-request]')?.remove();return;}
 if(document.hidden&&now-checked<HIDDEN_MS)return;
 checked=now;
 // Every window polls this one URL: never through the browser's cache, which lets one request per URL out at a time.
 try{const value=await api('/api/mcp/requests',{cache:'no-store'});const requests=value.requests||[];prompt(requests,Number(value.aiPointsPerDay||0));flag(requests);}
 catch(error){if(error.status===404){available=false;flag([]);}}
}

export function installAIApps(deps){
 ({api}=deps);if(deps.signedIn)signedIn=deps.signedIn;if(deps.asks)asks=deps.asks;if(deps.preferences)preferences=deps.preferences;
 document.addEventListener('click',async event=>{
  const revoke=event.target.closest('[data-revoke-ai-app]');
  if(revoke){revoke.disabled=true;
   try{await api('/api/mcp/approvals/'+encodeURIComponent(revoke.dataset.revokeAiApp)+'/revoke',{method:'POST',body:{}});await load();}
   catch(error){warning=error.message;revoke.disabled=false;paint();}
   return;}
  const add=event.target.closest('[data-add-ai-app-account]');
  if(add){add.disabled=true;
   try{await api('/api/mcp/approvals/'+encodeURIComponent(add.dataset.addAiAppAccount)+'/add-account',{method:'POST',body:{}});await load();}
   catch(error){warning=error.message;add.disabled=false;paint();}
   return;}
  const decision=event.target.closest('[data-ai-app-decision]');
  if(decision){const id=decision.dataset.request;asking.add(id);document.querySelector('[data-ai-app-request]')?.remove();flag([]);
   try{await api('/api/mcp/requests/'+encodeURIComponent(id),{method:'POST',body:{decision:decision.dataset.aiAppDecision}});outside.apps=null;await load();await loadRemote();}
   catch(error){asking.delete(id);if(/^ask-/.test(id)&&error.status!==404)refusedAnswers.set(id,error.status===409?'This account already allows as many apps outside its computers as it may. Revoke one in Settings, AI apps.':error.message);}
   return;}
  const act=event.target.closest('[data-ai-remote-log] summary');
  if(act){outside.logOpen=!act.parentElement.open;if(outside.logOpen)loadLog();return;}
  const button=event.target.closest('button[data-ai-remote]');if(button)remoteClick(button);
 });
 document.addEventListener('change',event=>{const box=event.target.closest?.('[data-ai-remote-switch]');if(box)remoteSwitch(box);});
 document.addEventListener('submit',async event=>{
  const form=event.target.closest('[data-ai-app-budget]');if(!form)return;event.preventDefault();
  try{const points=Number(form.elements.points.value);await api('/api/settings',{method:'PUT',body:{aiPointsPerDay:points}});
   const p=preferences();if(p)p.aiPointsPerDay=points;warning=t('Saved.');}
  catch(error){warning=error.message;}
  paint();
 });
 // A sign-in request waits a few minutes: check every 3 s in front, every 15 s hidden, and at once on coming back.
 if(!timer){
  const back=()=>{if(!document.hidden){checked=-Infinity;watch();}};
  document.addEventListener('visibilitychange',back);window.addEventListener('focus',back);
  watch();timer=setInterval(()=>watch(),VISIBLE_MS);
 }
}
