// AI apps that control this Terminal's windows (mcp_access.py). An AI app on this computer asks to sign in; a window
// shows "<app> wants to control this account's Terminal windows" with Allow and Deny. One Allow covers every window of
// that account, on any Plaza; several accounts may each allow the same app (Alvin, 2026-11-27). Terminal settings →
// AI apps holds the points AI apps may spend per day, the apps this account allowed (each with Revoke), and the apps
// only other accounts allowed (each with Allow for this account). An app never adds an account itself. The Terminal
// decides nothing an app does beyond this.
// An app outside this computer connects through its Plaza (remote_link.py). Connect opens one the site knows, such as
// Claude, with everything filled in; any other app gets the site's one address and a short code to type on Plaza's page.
// The person allows it on that page, and a window here then says so once, with Revoke. Its list, Revoke and record of
// use are below. Release 0.3 doesn't offer it yet (REMOTE_OFFERED).
import {currentLocale,ui as html,label,t} from './i18n.js';
import {displayDateTime} from './time-display.js';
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
const refusedAnswers=new Map();  // an allowed app → why Revoke or OK on its card wasn't taken; the card says it

// In the window's chosen time zone, 24-hour, as every Terminal time is, never in the browser's own language (release 0.3.1
// T4, #1144: an English browser showed "Dec 26, 10:54 AM" in a Chinese window).
const time=value=>value?displayDateTime(value):label('Never');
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

// --- AI apps outside this computer: connecting one, those allowed, and what they used -------------------------------------------
// `remote`, `apps` and `log` are null until this Terminal answered; `busy` names what the person just asked for. `code` is
// the one to type ({code, address, until}), and `page` the page to open when the browser blocked its tab.
const fresh=()=>({remote:null,apps:null,connects:[],log:null,error:'',note:'',busy:'',since:Date.now(),asked:Date.now(),logOpen:false,code:null,copied:false,page:'',expecting:0});
const OUTCOMES={done:'Done',failed:'Failed',refused:'Refused',stopped:'Stopped',running:'Running'};
let outside=fresh(),remoteTimer=null,remoteTick=null;
// Release 0.4 offers it, once it passed its checks with Claude on the web (Alvin, 2026-12-25: "move this to 0.4", then
// "Hide it"). Until then Settings shows this section only to an account that already uses it, to see what its apps used,
// revoke them and turn it off, and connects no new app.
export const REMOTE_OFFERED=false;
let remoteOffered=REMOTE_OFFERED;
const remoteShown=()=>remoteOffered||!!(outside.remote?.on||outside.remote?.used||outside.apps?.length);
const seconds=since=>Math.max(0,Math.floor((Date.now()-since)/1000));
const waitingFor=(key,since)=>html`<p class="muted" role="status">${label(key,seconds(since))}</p>`;
// The panel has a marker of its own: its buttons carry `data-ai-remote`, and a query they match draws the panel into them.
const onScreen=()=>document.querySelectorAll('[data-ai-remote-panel]');
const press=(act,kind,words,more='')=>html`<button type="button" class="${kind}" data-ai-remote="${act}" ${more} ${outside.busy?'disabled':''}>${words}</button>`;

function remoteHTML(){
 const {remote,apps,connects,log,error,busy,page}=outside,problem=error?html`<p role="alert">${label(error)}</p>`:'';
 if(!remote||!remote.reason&&apps===null&&!error)return problem||waitingFor('Loading… {0} s',outside.asked);
 const {on,connected,reason,used}=remote,record=on||used?html`<details data-ai-remote-log ${outside.logOpen?'open':''}><summary>${label('What they used')}</summary>${outside.logOpen?logHTML(log):''}</details>`:'';
 if(reason)return html`<p class="muted">${label(reason)}</p>`+problem+record;
 let out=html`<p class="muted">${label('Each app needs your Allow. Retis\'s servers carry the apps\' requests and answers.')}</p>`;
 if(remoteOffered)out+=html`<div class="ai-remote-row">${connects.map(app=>press('connect','button primary',label('Connect {0}',app.name)+' ↗',`data-app="${esc(app.id)}"`)).join('')}${press('code','button subtle',label('Connect another app'))}</div>`;
 if(busy==='connect'||busy==='code')out+=waitingFor('Connecting… {0} s',outside.since);
 else if(remoteOffered)out+=connects.map(app=>html`<p class="muted">${label('{0} opens with Retis already filled in. There, press Add, then Connect.',app.name)}</p>`).join('');
 if(page)out+=html`<p role="status">${label('Your browser blocked the page.')} <a href="${esc(page)}" target="_blank" rel="noopener noreferrer">${label('Open it here')} ↗</a></p>`;
 if(outside.code)out+=codeHTML(outside.code);
 out+=problem+(outside.note?html`<p role="status">${label(outside.note)}</p>`:'');
 if(busy==='on'||busy==='off')out+=waitingFor(busy==='on'?'Connecting… {0} s':'Turning off… {0} s',outside.since);
 else if(on&&!connected&&!busy)out+=waitingFor('Connecting… {0} s',outside.since)+(remote.problem?html`<p role="alert">${label(remote.problem)}</p>`:'');
 if(!on&&apps?.length)out+=html`<p role="status">${label('Use from outside this computer is off, so these apps can\'t use this Terminal now.')}</p>`;
 // list-detail: none, at most 5 apps, each shown whole in its row
 if(apps)out+=!apps.length?html`<p class="muted">${label('No app outside this computer is allowed yet.')}</p>`
  :html`<table class="scheduled-runs"><thead><tr><th>${label('AI app')}</th><th>${label('Approved · last used')}</th><th></th></tr></thead><tbody>${apps.map(a=>html`<tr><td><strong>${esc(a.clientName)}</strong><small>${esc(a.redirect)}</small></td><td>${time(a.created)} · ${time(a.lastUsed)}</td><td>${press('revoke','text-button',label('Revoke'),`data-app="${esc(a.id)}"`)}</td></tr>`).join('')}</tbody></table>`;
 out+=record;
 if(on)out+=html`<p>${press('off','text-button',label('Turn off use from outside this computer'))}</p>`;
 else if(apps?.length)out+=html`<p>${press('on','text-button',label('Turn it on again'))}</p>`;
 return out;
}

// The site's address, the same for everyone, and a code that works once: what the person gives another app and types on
// the page it opens. The time left counts in place, so an address being selected stays selected.
const left=()=>Math.max(0,Math.ceil((outside.code.until-Date.now())/1000));
const clock=n=>`${Math.floor(n/60)}:${String(n%60).padStart(2,'0')}`;
const leftLine=()=>label('Works once. {0} left.',clock(left()));
const codeHTML=({code,address})=>html`<div class="ai-remote-code"><p class="muted">${label('Retis\'s address, the same for everyone')}</p><div class="ai-remote-row"><input readonly value="${esc(address)}" aria-label="${esc(t('Retis\'s address, the same for everyone'))}" data-ai-remote-address>${press('copy','button subtle',label(outside.copied?'Copied':'Copy'))}</div>
<p class="muted">${label('Code to type on the page')}</p>${left()?html`<div class="ai-remote-row"><strong class="ai-remote-letters">${esc(code)}</strong><span class="muted" data-ai-remote-left role="timer">${leftLine()}</span></div>`:html`<div class="ai-remote-row"><span role="status">${label('This code has ended.')}</span>${press('code','button subtle',label('New code'))}</div>`}</div>`;
const withoutLeft=markup=>markup.replace(/(<span[^>]*data-ai-remote-left[^>]*>).*?(<\/span><\/div>)/s,'$1$2');

function logHTML(log){
 if(!log)return waitingFor('Loading… {0} s',outside.asked);
 const kept=html`<p class="muted">${log.total>log.calls.length?label('The latest {0} of {1} uses.',log.calls.length,log.total)+' ':''}${label('Kept on this computer for 30 days, without what the app asked or got.')}</p>`;
 if(!log.calls.length)return html`<p class="muted">${label('Nothing in the last 30 days.')}</p>`;
 // list-detail: none, a record of times, not items to open
 return kept+html`<table class="scheduled-runs ai-remote-log"><thead><tr><th>${label('Time')}</th><th>${label('AI app')}</th><th>${label('Tool')}</th><th>${label('Window')}</th><th>${label('Result')}</th></tr></thead><tbody>${log.calls.map(c=>html`<tr><td>${time(c.at)}</td><td>${esc(c.app)}</td><td class="mono">${esc(c.tool)}</td><td>${esc(c.window)||'–'}</td><td>${label(OUTCOMES[c.outcome]||'Done')}</td></tr>`).join('')}</tbody></table>`;
}

// Where the person's focus is in the panel, found again after it is drawn anew.
const PLACES=['[data-ai-remote-address]','[data-ai-remote-log] summary'];
const focusedIn=place=>{const node=document.activeElement;if(!node||!place.contains?.(node))return '';
 return node.dataset.aiRemote?`[data-ai-remote="${node.dataset.aiRemote}"]${node.dataset.app?`[data-app="${node.dataset.app}"]`:''}`:PLACES.find(place=>node.matches(place))||'';};
function paintRemote(){
 const places=onScreen();
 for(const place of places){const next=remoteHTML(),section=place.closest?.('[data-ai-remote-section]');
  if(section)section.hidden=!remoteShown();
  // Drawn again only when it changed: a selected address, or the person's focus, stays while nothing new is said.
  if(place._drawn!==undefined&&withoutLeft(place._drawn)===withoutLeft(next)&&place.innerHTML===place._shown){
   const line=place._drawn===next?null:place.querySelector('[data-ai-remote-left]');
   if(line){line.innerHTML=leftLine();place._drawn=next;place._shown=place.innerHTML;}
   if(line||place._drawn===next)continue;}
  const focused=focusedIn(place);place.innerHTML=place._drawn=next;place._shown=place.innerHTML;if(focused)place.querySelector(focused)?.focus();}
 // The seconds count while something is waited for.
 const {remote,apps,busy,code,log,logOpen}=outside;
 const waits=places.length&&(!remote||busy||!remote.reason&&apps===null||remote.on&&!remote.connected||code&&left()||logOpen&&!log);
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
   outside.remote=now;
   // The apps too when they aren't known yet, and while a code given here may bring one.
   if(!now.reason&&(outside.apps===null||outside.expecting>Date.now()))loadRemoteApps();
   if(outside.logOpen)loadLog();
  }
 }catch(error){if(asked!==outside)return;if(error.status===404){for(const place of onScreen())place.remove();return;}outside.error=error.message;}
 paintRemote();
 remoteTimer=setTimeout(loadRemote,outside.remote?.on&&!outside.remote.connected?2000:15000);
}
async function loadRemoteApps(){
 const asked=outside;if(outside.apps===null){outside.asked=Date.now();paintRemote();}
 try{const {apps,connects}=await api('/api/mcp/remote/apps',{cache:'no-store'});
  if(asked===outside){outside.apps=apps||[];outside.connects=connects||[];if(outside.error===outside.unread)outside.error='';}}
 catch(error){if(asked===outside)outside.error=outside.unread=error.message;}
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
 const asked=outside;Object.assign(outside,{busy,since:Date.now(),error:'',note:'',copied:false,page:''});paintRemote();
 let failed='';
 try{const answer=await api('/api/mcp/remote'+path,options);if(asked===outside)after(answer);}
 catch(error){failed=error.message;}
 if(asked!==outside)return;
 outside.busy='';await loadRemote();
 if(failed){outside.error=failed;paintRemote();}
 return failed;
}
async function copyAddress(){
 const field=[...onScreen()].map(place=>place.querySelector('[data-ai-remote-address]')).find(Boolean);if(!field)return;
 try{await navigator.clipboard.writeText(field.value);}catch{field.select?.();if(!document.execCommand?.('copy'))return;}
 outside.copied=true;paintRemote();
}
// The app opens in a tab of its own, made inside the click so a pop-up blocker lets it through (as terminal-connection.js
// does). Plaza's page there speaks the Terminal's language, and takes the code from the part no server is sent.
function connectApp(app){
 let tab=null;try{tab=window.open('about:blank','_blank');if(tab)tab.opener=null;}catch{}
 return askRemote('connect','/connect',{method:'POST',body:{app}},answer=>{
  const page=new URL(answer.open);page.searchParams.set('lang',currentLocale());
  outside.code=null;outside.expecting=Date.now()+answer.expiresIn*1000;
  if(tab&&!tab.closed)tab.location.href=page.href;else outside.page=page.href;
 }).then(failed=>{if(failed&&tab&&!tab.closed)tab.close();});
}
function newCode(){
 return askRemote('code','/connect',{method:'POST',body:{}},answer=>{
  const until=Date.now()+answer.expiresIn*1000;Object.assign(outside,{expecting:until,code:{code:answer.code,address:answer.address,until}});});
}
function revokeRemote(app){
 return askRemote('revoke','/apps/'+encodeURIComponent(app)+'/revoke',{method:'POST',body:{}},answer=>{outside.apps=(outside.apps||[]).filter(a=>a.id!==app);
  if(answer.plazaTold===false)outside.note='This Terminal refuses that app from now on. Plaza didn\'t answer and is told the next time this list opens.';});
}
function remoteClick(button){
 const act=button.dataset.aiRemote,app=button.dataset.app;
 if(act==='copy')return copyAddress();
 if(act==='connect')return connectApp(app);
 if(act==='code')return newCode();
 if(act==='revoke')return revokeRemote(app);
 return askRemote(act,'',{method:'PUT',body:{on:act==='on'}},now=>{outside.remote=now;if(!now.on)outside.code=null;});
}

export function aiAppsHTML(){
 // Settings draws itself again while it is open: the panel goes on from where it was.
 if(!onScreen().length)outside=fresh();
 queueMicrotask(()=>{load();loadRemote();});
 const budget=Number(preferences().aiPointsPerDay||0);
 return html`<section data-ai-apps><p>${label('AI apps such as Claude Code or Codex, and agents working for you, can control this account\'s Terminal windows once you allow them here.')}</p>
<form class="ai-app-budget" data-ai-app-budget><label>${label('Points AI apps may spend per day')}<input name="points" type="number" min="0" max="1000000" step="1" value="${budget}" required></label><button class="button subtle" type="submit">${label('Save')}</button></form>
<p class="muted">${label('0 means AI apps can use only free actions.')}</p>
<details><summary>${label('How to connect')}</summary><p>${label('Connect an AI app at {0}. Allowing it in one window allows it for that account\'s windows.',address())}</p>${CONNECT_COMMANDS.map(command=>`${MONO}${esc(command(address()))}</p>`).join('')}<p>${label('It acts in the window each call names, or else in the last used open window. To have it use one window unless a call names another, name that window in the setting:')}</p>${sendable(ownName())?'':html`<p role="note">${label('AI apps can send only a window name in A–Z letters, digits and spaces. To use it this way, rename this window.')}</p>`}${MONO}claude mcp add --transport http --header ${esc(shellWord('X-Retis-Window: '+sessionLabel()))} retis-terminal ${esc(address())}</p><p>${label('Codex: add the last line under its server in ~/.codex/config.toml:')}</p>${MONO}${esc(codexServer())}</p><p>${label('Other MCP apps: send this header with each request:')}</p>${MONO}X-Retis-Window: ${esc(sessionLabel())}</p></details>
<h3>${label('Approved AI apps')}</h3><table class="scheduled-runs"><thead><tr><th>${label('AI app')}</th><th>${label('Approved · last used')}</th><th></th></tr></thead><tbody data-ai-app-list></tbody></table>
<p data-ai-app-warning role="status"></p>
<div data-ai-remote-section ${remoteShown()?'':'hidden'}><h3>${label('Outside this computer')}</h3><div class="ai-remote" data-ai-remote-panel>${remoteHTML()}</div></div></section>`;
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
// An app outside this computer was allowed on Plaza's page: said once in this account's windows, with Revoke, so an Allow
// that wasn't the person's own doesn't go unseen. A sign-in that waits for an answer here comes first.
const allowedHTML=a=>html`<p>${label('{0} can now use this account\'s Terminal windows from outside this computer.',a.clientName)}</p>${refusedAnswers.has(a.id)?html`<p role="alert" style="margin-top:8px">${label(refusedAnswers.get(a.id))}</p>`:''}<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px"><button type="button" class="button subtle" data-ai-app-allowed="revoke" data-app="${esc(a.id)}">${label('Revoke')}</button><button type="button" class="button primary" data-ai-app-allowed="seen" data-app="${esc(a.id)}">${label('OK')}</button></div>`;
function prompt(requests,budget,allowed=[]){
 let card=document.querySelector('[data-ai-app-request]');
 const open=requests.filter(r=>!asking.has(r.id)),said=allowed.filter(a=>!asking.has(a.id));
 if(!open.length&&!said.length){card?.remove();return;}
 if(!card){card=document.createElement('div');card.dataset.aiAppRequest='';card.setAttribute('role','alertdialog');
  // In the middle of the window, where the person looks, not a corner they may miss (Alvin, 2026-11-26).
  card.style.cssText='position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:1000;width:min(24rem,calc(100vw - 32px));box-sizing:border-box;padding:16px;background:var(--raised);color:var(--text);border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35);display:flex;flex-direction:column';
  document.body.append(card);}
 // Never taller than the window: its words scroll, and a refusal and Allow and Deny stay in view. On a toolbar strip
 // app.js places it under the toolbar's row and caps it at what the strip can grow to; out of one (Separate windows
 // turned off while it waits), it comes back to the middle at the next check.
 if(!document.documentElement?.hasAttribute?.('data-toolbar-strip'))Object.assign(card.style,{top:'50%',transform:'translate(-50%,-50%)',maxHeight:'calc(100vh - 16px)'});
 if(!open.length){const next=allowedHTML(said[0]);if(card._drawn!==next)card.innerHTML=card._drawn=next;return;}
 const r=open[0];  // label() writes its values as text
 // When it was asked, so an old sign-in left waiting can't pass for the new one.
 // An agent reads this account's windows and asks for each change on its own card, so its headline says read (T3).
 const asked=html`<p><strong>${label(/^agent-r-/.test(String(r.id))?'{0} wants to read this account\'s Terminal windows.':'{0} wants to control this account\'s Terminal windows.',r.clientName)}</strong></p>${r.created?html`<p class="muted" data-ai-app-asked>${label('Asked at {0}',displayDateTime(r.created))}</p>`:''}`;
 const next=html`<div style="overflow:auto;min-height:0;flex:0 1 auto">${asked}${allowing(r,budget)}</div><div style="display:flex;flex:none;gap:8px;justify-content:flex-end;margin-top:10px"><button type="button" class="button subtle" data-ai-app-decision="deny" data-request="${esc(r.id)}">${label('Deny')}</button><button type="button" class="button primary" data-ai-app-decision="allow" data-request="${esc(r.id)}">${label('Allow')}</button></div>`;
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
 try{const value=await api('/api/mcp/requests',{cache:'no-store'});const requests=value.requests||[],allowed=value.allowed||[];
  prompt(requests,Number(value.aiPointsPerDay||0),allowed);flag(requests);
  // Just allowed: the list shows it, and the code it used goes away.
  if(allowed.some(a=>!asking.has(a.id)&&outside.apps&&!outside.apps.some(b=>b.id===a.id))){outside.code=null;outside.expecting=0;loadRemoteApps();}}
 catch(error){if(error.status===404){available=false;flag([]);}}
}

export function installAIApps(deps){
 ({api}=deps);if(deps.signedIn)signedIn=deps.signedIn;if(deps.asks)asks=deps.asks;if(deps.preferences)preferences=deps.preferences;
 remoteOffered=deps.remoteOffered??REMOTE_OFFERED;
 document.addEventListener('click',async event=>{
  const revoke=event.target.closest('[data-revoke-ai-app]');
  if(revoke){revoke.disabled=true;revoke.textContent=t('Revoking…');  // at once: the list draws again when it is done
   try{await api('/api/mcp/approvals/'+encodeURIComponent(revoke.dataset.revokeAiApp)+'/revoke',{method:'POST',body:{}});await load();}
   catch(error){warning=error.message;revoke.disabled=false;revoke.textContent=t('Revoke');paint();}
   return;}
  const add=event.target.closest('[data-add-ai-app-account]');
  if(add){add.disabled=true;
   try{await api('/api/mcp/approvals/'+encodeURIComponent(add.dataset.addAiAppAccount)+'/add-account',{method:'POST',body:{}});await load();}
   catch(error){warning=error.message;add.disabled=false;paint();}
   return;}
  const decision=event.target.closest('[data-ai-app-decision]');
  if(decision){const id=decision.dataset.request;asking.add(id);document.querySelector('[data-ai-app-request]')?.remove();flag([]);
   try{await api('/api/mcp/requests/'+encodeURIComponent(id),{method:'POST',body:{decision:decision.dataset.aiAppDecision}});await load();}
   catch{asking.delete(id);}
   return;}
  const read=event.target.closest('[data-ai-app-allowed]');
  if(read){const {app,aiAppAllowed:answer}=read.dataset;asking.add(app);refusedAnswers.delete(app);document.querySelector('[data-ai-app-request]')?.remove();
   try{await api(`/api/mcp/remote/apps/${encodeURIComponent(app)}/${answer}`,{method:'POST',body:{}});
    if(answer==='revoke'&&outside.apps){outside.apps=outside.apps.filter(a=>a.id!==app);paintRemote();}
    setTimeout(()=>asking.delete(app),2*VISIBLE_MS);}  // a check already on its way may still name it; allowed again later, it is said again
   catch(error){refusedAnswers.set(app,error.message);asking.delete(app);}
   return;}
  const act=event.target.closest('[data-ai-remote-log] summary');
  if(act){outside.logOpen=!act.parentElement.open;if(outside.logOpen)loadLog();return;}
  const button=event.target.closest('button[data-ai-remote]');if(button)remoteClick(button);
 });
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
