/** Non-secret window identity; actual login stays in a scoped HttpOnly cookie, which counts only with this
browser's key (browser-key.js). */
import {BROWSER_KEY_HEADER,browserKey} from './browser-key.js';
const WINDOW_KEY='phemacast.terminal-window.v1';
const valid=value=>/^[a-f0-9]{32}$/.test(value||'');
let activeWindow='';
const fresh=()=>crypto.randomUUID().replaceAll('-','');
// A tab holds its window's lock until it closes, also after its Terminal stopped (it says so at the top). After a
// restart the Terminal opens a new tab, which would otherwise find its last window held and start a new one, with
// the starter workspace instead of the user's own. So a new tab asks the holder over HANDOVER, and a holder whose
// Terminal stopped or was replaced by a new process gives the window over; one still served by its Terminal keeps it.
// The two agree before the window moves: the holder says at once that it is checking, offers the window once it has
// decided, and lets it go only when the asking tab takes it. A holder that decided after the asker stopped waiting used
// to let the window go to no tab, which left an empty new window and an old tab saying the window had moved.
const LOCK='phemacast-terminal-window:',HANDOVER='phemacast-terminal-handover';
// How long a new tab waits for the holder's first answer, and for its decision once it said it is checking; how long
// a holder keeps an offer open for the asker to take; how long a tab waits for a released window's lock.
const HANDOVER_WAIT_MS=1500,DECIDE_WAIT_MS=10000,TAKE_WAIT_MS=3000,LOCK_WAIT_MS=3000;
// A holder that answers only later (a background tab the browser paused) still gets its window to the new tab for this
// long, while nobody has clicked or typed there: the new tab takes it and reloads into it (adoptLate).
const LATE_MS=120000,TOUCH=['pointerdown','keydown'];
let releaseWindow=null,handedOver=false,mayHandOver=async()=>false,handOverNext=false;
const handoverListeners=new Set();
/** How this tab decides it may give its window to a new tab (connected.js: its Terminal stopped or restarted). */
export function allowWindowHandover(check){mayHandOver=check;}
/** The next tab that asks for this window gets it, also while this tab's Terminal runs: the Terminal window's page is
 * moving into its small Retis Terminal toolbar (app.js). `false` takes that back, when the toolbar didn't open. */
export function handOverNextRequest(on=true){handOverNext=!!on;}
/** Called once this tab gave its window to a new tab; it must send nothing more for that window. */
export function onWindowHandedOver(listener){handoverListeners.add(listener);}
/** Whether this tab gave its window to a new tab. */
export function windowHandedOver(){return handedOver;}
function hold(){return new Promise(release=>{releaseWindow=release;window.addEventListener('pagehide',release,{once:true});});}
export function terminalContext(page = globalThis.location) {
  const params = new URLSearchParams(page?.search || '');
  if(params.get('consultantSession')==='own')return '';
  return params.get('terminalOrigin') || params.get('returnOrigin') || '';
}

export function terminalWindow(page=globalThis.location){
  const value=new URLSearchParams(page?.search||'').get('terminalWindow');
  return valid(value)?value:page===globalThis.location?activeWindow:'';
}

async function initializeWindow(){
  if(typeof document==='undefined')return;
  // A Retis Window (phema-window.html, window-bus.js) shows one Phema of a Terminal window that another page holds.
  const companion=/\/(?:app-consultant|producer-browser|strategy-consultant|phema-window)\.html$/.test(location.pathname)
    ||document.body?.classList.contains('agent-page')||!!document.querySelector('[data-consultant-login]');
  const requested=terminalWindow();
  if(companion){activeWindow=requested;return;}
  let saved;try{saved=sessionStorage.getItem(WINDOW_KEY);}catch{}
  const own=requested||(valid(saved)?saved:''),newWindow=new URLSearchParams(location.search).has('new-window');
  // The small Retis Terminal toolbar this window's page opened for itself (app.js): it takes the window over.
  const toolbar=!!requested&&new URLSearchParams(location.search).get('toolbar')==='small';
  activeWindow=own||fresh();
  const terminal=/\/(?:index\.html)?$/.test(location.pathname);
  if(terminal&&navigator.locks){
    // Duplicating a tab copies sessionStorage. A document-held lock makes the
    // duplicate independent without changing the original window's identity.
    async function claim(id){
      return new Promise(resolve=>{
        navigator.locks.request(LOCK+id,{ifAvailable:true},lock=>{
          resolve(!!lock);
          if(lock)return hold();
        }).catch(()=>resolve(false));
      });
    }
    if(!own||!await claim(own)){
      // A new tab, or a duplicate whose window is open elsewhere, takes up the most recently used window this browser
      // is signed in to that no open tab holds, or whose tab's Terminal stopped or restarted (takeOver).
      // "New Terminal window" and a link to a named window start their own.
      let resumed='';const late=[];
      if(toolbar&&await takeOver(requested))resumed=requested;
      else if(!requested&&!newWindow)for(const id of await idleWindows())if(await claim(id)||await takeOver(id,late)){resumed=id;break;}
      activeWindow=resumed||fresh();
      if(!resumed){await claim(activeWindow);adoptLate(late);}
    }
    listenForHandover();
  }else if(terminal&&typeof BroadcastChannel!=='undefined'){
    const channel=new BroadcastChannel('phemacast-terminal-windows');let collision=false;
    channel.onmessage=event=>{
      if(event.data?.id!==activeWindow)return;
      if(event.data.type==='probe')channel.postMessage({id:activeWindow,type:'occupied'});
      else if(event.data.type==='occupied')collision=true;
    };
    channel.postMessage({id:activeWindow,type:'probe'});
    await new Promise(resolve=>setTimeout(resolve,100));
    if(collision)activeWindow=fresh();
    window.addEventListener('pagehide',()=>channel.close(),{once:true});
  }
  try{sessionStorage.setItem(WINDOW_KEY,activeWindow);}catch{}
  if((requested&&requested!==activeWindow)||newWindow){const url=new URL(location.href);url.searchParams.delete('terminalWindow');url.searchParams.delete('new-window');history.replaceState({},'',url);}
}
async function idleWindows(){
  try{const response=await fetch('/api/auth/resumable-windows',{credentials:'same-origin',cache:'no-store',headers:{[BROWSER_KEY_HEADER]:browserKey()}});
    return response.ok?((await response.json()).windows||[]).filter(valid):[];}
  catch{return [];}
}
/** Ask the tab holding window `id` for it; true once this tab holds it. The holder says 'checking', then 'offer' (this
 * tab answers 'take') or 'kept'; a holder from before the handshake answers 'kept' or 'released'. A holder that didn't
 * decide in time is noted in `late`, for adoptLate. */
async function takeOver(id,late){
  if(typeof BroadcastChannel==='undefined')return false;
  const channel=new BroadcastChannel(HANDOVER),ask=crypto.randomUUID();
  try{
    const answer=await new Promise(resolve=>{
      let timer=setTimeout(()=>resolve('none'),HANDOVER_WAIT_MS);
      const settle=value=>{clearTimeout(timer);resolve(value);};
      channel.onmessage=event=>{
        const {type,id:of,request}=event.data||{};
        if(of!==id||(request!==undefined&&request!==ask))return;
        if(type==='checking'){clearTimeout(timer);timer=setTimeout(()=>resolve('none'),DECIDE_WAIT_MS);}
        else if(type==='offer'){channel.postMessage({type:'take',id,request:ask});settle('released');}
        else if(type==='kept'||(type==='released'&&request===undefined))settle(type);
      };
      channel.postMessage({type:'handover',id,request:ask});
    });
    if(answer==='none')late?.push({id,request:ask});
    return answer==='released'&&await lockOnceReleased(id,hold);
  }finally{channel.close();}
}
/** Wait for window `id`'s lock, which its holder is letting go; `keep` holds it as long as this page needs it. */
function lockOnceReleased(id,keep){
  return new Promise(resolve=>{
    const signal=typeof AbortSignal.timeout==='function'?AbortSignal.timeout(LOCK_WAIT_MS):undefined;
    navigator.locks.request(LOCK+id,signal?{signal}:{},lock=>{resolve(true);return keep();}).catch(()=>resolve(false));
  });
}
/** A holder that answered after this tab stopped waiting, such as a background tab the browser paused, may still offer
 * its window (or, from before the handshake, release it). For LATE_MS, and while nobody has clicked or typed in this
 * tab, this tab takes it and reloads into it, so the person's own window shows here instead of a new, empty one. */
function adoptLate(late){
  if(!late.length||typeof BroadcastChannel==='undefined')return;
  const channel=new BroadcastChannel(HANDOVER);let done=false,timer=0;
  const stop=()=>{
    if(done)return;done=true;clearTimeout(timer);channel.close();
    for(const type of TOUCH)window.removeEventListener(type,stop,true);
  };
  timer=setTimeout(stop,LATE_MS);
  for(const type of TOUCH)window.addEventListener(type,stop,true);
  window.addEventListener('pagehide',stop,{once:true});
  channel.onmessage=async event=>{
    const {type,id,request}=event.data||{};
    // An offer to one of this tab's requests, or a holder from before the handshake that has let the window go.
    const asked=type==='offer'?late.some(item=>item.id===id&&item.request===request)
      :type==='released'&&request===undefined&&late.some(item=>item.id===id);
    if(done||!asked)return;
    if(type==='offer')channel.postMessage({type:'take',id,request});
    stop();
    if(await lockOnceReleased(id,()=>new Promise(release=>window.addEventListener('pagehide',release,{once:true})))){
      try{sessionStorage.setItem(WINDOW_KEY,id);}catch{}
      location.reload();
    }
  };
}
/** Give this tab's window to a new tab that asks for it, once this tab's Terminal stopped or restarted. It says at once
 * that it is checking, offers the window once that is decided, and lets it go only when the asking tab takes it; an
 * offer nobody takes lapses, and this tab keeps its window. */
function listenForHandover(){
  if(typeof BroadcastChannel==='undefined')return;
  const channel=new BroadcastChannel(HANDOVER),offers=new Map();
  const giveAway=()=>{
    handedOver=true;const release=releaseWindow;releaseWindow=null;release();
    for(const listener of handoverListeners){try{listener();}catch{}}
  };
  channel.onmessage=async event=>{
    const {type,id,request}=event.data||{};
    if(id!==activeWindow||handedOver||!releaseWindow)return;
    if(type==='take'){
      if(!offers.has(request))return;
      for(const lapse of offers.values())clearTimeout(lapse);offers.clear();
      giveAway();channel.postMessage({type:'released',id,request});
      return;
    }
    if(type!=='handover')return;
    // A tab from before the handshake sends no request; it takes 'released' as the window, and stops waiting after
    // HANDOVER_WAIT_MS, so a later decision keeps the window here.
    const legacy=request===undefined,asked=Date.now();
    if(!legacy)channel.postMessage({type:'checking',id,request});
    let give=handOverNext;if(!give)try{give=await mayHandOver();}catch{}
    handOverNext=false;
    if(give&&legacy&&Date.now()-asked>=HANDOVER_WAIT_MS)give=false;
    if(!give||handedOver||!releaseWindow){channel.postMessage(legacy?{type:'kept',id}:{type:'kept',id,request});return;}
    if(legacy){giveAway();channel.postMessage({type:'released',id});return;}
    offers.set(request,setTimeout(()=>offers.delete(request),TAKE_WAIT_MS));
    channel.postMessage({type:'offer',id,request});
  };
  window.addEventListener('pagehide',()=>channel.close(),{once:true});
}
await initializeWindow();

// `terminal.py up` prints this Terminal's address with a secret for this launch in the fragment, which never
// reaches a server or its log. Exchanging it gives this browser the HttpOnly cookie that sign-in requires.
async function claimLocalAccess(){
  if(typeof location==='undefined'||typeof fetch==='undefined')return;
  const match=/(?:^#|&)local-access=([A-Za-z0-9_-]{32,128})(?:&|$)/.exec(location.hash||'');
  if(!match)return false;
  history.replaceState(history.state,'',location.pathname+location.search);
  try{await fetch('/api/local-access',{method:'POST',credentials:'same-origin',cache:'no-store',
    headers:{'Content-Type':'application/json',[BROWSER_KEY_HEADER]:browserKey()},body:JSON.stringify({token:match[1]})});}catch{}
  return true;
}
await claimLocalAccess();
// The address pasted into a tab that already shows this Terminal only changes the fragment; claim, then reload.
if(typeof addEventListener!=='undefined')addEventListener('hashchange',async()=>{if(await claimLocalAccess())location.reload();});

export function terminalHeaders(headers = {}, page = globalThis.location) {
  // The window now belongs to another tab: nothing from this one may act for it (connected.js says so in the tab).
  if (handedOver && page === globalThis.location) throw new Error('This window is now open in another tab.');
  const result = new Headers(headers), origin = terminalContext(page), window=terminalWindow(page);
  if (origin) result.set('X-Terminal-Origin', origin);
  if (window) result.set('X-Terminal-Window',window);
  // Only for this page's own requests, which go to its own origin; never for another page's context.
  if (page && page === globalThis.location) result.set(BROWSER_KEY_HEADER,browserKey());
  return result;
}

export function terminalURL(path, page = globalThis.location) {
  const url = new URL(path, page.href), origin = terminalContext(page), window=terminalWindow(page);
  if (url.origin === page.origin){
    if(origin)url.searchParams.set('terminalOrigin', origin);
    if(window)url.searchParams.set('terminalWindow',window);
  }
  return url.href;
}

// Native images/media/navigation cannot attach fetch headers. Carry only the
// window selector, never credentials, and never decorate external content URLs.
export function prepareTerminalLinks(root){
  const nodes=[...(root?.matches?.('[href],[src]')?[root]:[]),...(root?.querySelectorAll?.('[href],[src]')||[])];
  for(const node of nodes){
    if(node.hasAttribute('data-new-terminal'))continue;
    for(const attr of ['href','src']){
      const value=node.getAttribute(attr);if(!value||value.startsWith('#'))continue;
      let url;try{url=new URL(value,location.href);}catch{continue;}
      if(url.origin!==location.origin)continue;
      if(!/\/api\//.test(url.pathname)&&!/\/(?:account|settings|producer-browser|strategy-consultant)\.html$/.test(url.pathname))continue;
      const next=terminalURL(url.href);if(next!==url.href)node.setAttribute(attr,next);
    }
  }
}
if(typeof document!=='undefined'){
  prepareTerminalLinks(document);
  new MutationObserver(records=>{for(const record of records){if(record.type==='attributes')prepareTerminalLinks(record.target);else for(const node of record.addedNodes)if(node.nodeType===1)prepareTerminalLinks(node);}})
    .observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['href','src']});
}
