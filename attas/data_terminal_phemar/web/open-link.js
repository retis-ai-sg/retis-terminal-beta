// A view a link names: https://retis.ai/v/<key> (Alvin, 2026-12-02: "2 Universal links"; App Store guideline 4.7.4).
// The page opens it when it loads with ?open=<key>, as the iOS app starts it for a link, or on a `terminal:open-link`
// event ({detail: {key}}), as the iOS app hands a link to a page already open. <key> is a catalog key without its
// `library:` or `template:` prefix. The Terminal decides nothing about what a key means: it looks the key up among what
// the agent libraries' catalogs offer this account, as the chooser lists them, and opens it as the chooser does
// (app.js: in the current workspace, in a new window where there's room, never rearranging the others). Signed out,
// the link waits for the sign-in.
export const LINK_KEY=/^[a-z0-9][a-z0-9-]{0,63}$/;
export const OPEN_LINK_EVENT='terminal:open-link';
export const OPEN_PARAMETER='open';
export const NOT_OFFERED="This view isn't available on this site.";

// A link handed over before the Terminal has connected waits here: this module listens from the moment the page loads
// its scripts, while app.js still waits for the Terminal's first answer.
const early=[];
const keepEarly=event=>{early.push(event?.detail?.key);};
try{globalThis.addEventListener?.(OPEN_LINK_EVENT,keepEarly);}catch{}

/** The key a link names, or null when it names none. */
export function linkKey(value){return typeof value==='string'&&LINK_KEY.test(value)?value:null;}

/** The ?open=<key> the page was loaded with (null without one), dropped from the address bar and from its history
 * entry, so a reload or Back doesn't open it again. The other parameters and the hash stay as they were written. */
export function takeOpenParameter(loc=globalThis.location,hist=globalThis.history){
 const search=String(loc?.search||'');
 if(search.length<2)return null;
 let value=null;
 const rest=search.slice(1).split('&').filter(part=>{
  if(!part)return false;
  const [name,...raw]=part.split('=');
  let decoded;try{decoded=decodeURIComponent(name.replace(/\+/g,' '));}catch{return true;}
  if(decoded!==OPEN_PARAMETER)return true;
  if(value===null){try{value=decodeURIComponent(raw.join('=').replace(/\+/g,' '));}catch{value='';}}
  return false;
 });
 if(value===null)return null;
 try{hist?.replaceState?.(hist.state??null,'',String(loc.pathname||'')+(rest.length?'?'+rest.join('&'):'')+String(loc.hash||''));}catch{}
 return value;
}

/** Open what links ask for. `open(key)` opens the view and answers whether the catalogs offered it; `signedIn()` says
 * whether this window may open one now; `notice(text)` shows a short message; `text(key, ...args)` translates. Nothing
 * opens before `start()`, which the page calls once its workspace is drawn; `resume()` after a sign-in opens the link
 * that waited for it. A later link replaces one still waiting. */
export function createViewLinks({open,signedIn,notice,text=key=>key,events=globalThis,location:loc=globalThis.location,history:hist=globalThis.history}){
 let pending=null,started=false,busy=false;
 const failed=error=>notice(error?.uiKey?text(error.uiKey,...(Array.isArray(error.uiArgs)?error.uiArgs:[])):text(String(error?.message||error)));
 async function flush(){
  if(!started||busy||pending===null||!signedIn())return;
  const key=pending;pending=null;busy=true;
  try{if(!await open(key))notice(text(NOT_OFFERED));}
  catch(error){failed(error);}
  finally{busy=false;}
  return flush();  // a link that came while this one opened
 }
 function ask(value){
  const key=linkKey(value);
  if(!key){notice(text(NOT_OFFERED));return;}
  pending=key;
  flush();
 }
 const parameter=takeOpenParameter(loc,hist);
 if(parameter!==null)ask(parameter);
 if(events===globalThis){
  try{globalThis.removeEventListener?.(OPEN_LINK_EVENT,keepEarly);}catch{}
  for(const key of early.splice(0))ask(key);
 }
 events?.addEventListener?.(OPEN_LINK_EVENT,event=>ask(event?.detail?.key));
 return {start(){started=true;return flush();},resume:()=>flush(),pending:()=>pending};
}

// A page an open agent view asks for (bridge.openPhema(key); Alvin, 2026-12-02: "Approve views open"), by the catalog
// key the agent libraries list it under: library:<key> or template:<key>, where <key> is what its link names. It opens
// exactly as a link to it does (app.js), from that one catalog. A Retis Window shows one Phema and opens none.
export const PAGE_KEY=new RegExp('^(library|template):('+LINK_KEY.source.slice(1,-1)+')$');
export const FROM_TERMINAL='Open this page from the Terminal window.';

/** {prefix, key} for a catalog key a view may open (prefix with its colon), or null. */
export function pageKey(value){
 const found=typeof value==='string'?PAGE_KEY.exec(value):null;
 return found?{prefix:found[1]+':',key:found[2]}:null;
}

// A place an open view asks for (bridge.openPlace(key); Alvin, 2026-12-13): the same program's page on this computer,
// a paired computer or through Plaza, by the key bridge.places() gave it (view_places.py). It opens as the Phema
// chooser opens the page this Terminal keeps for it, in a new window. A Retis Window opens none.
export const PLACE_KEY=/^local:(?:[A-Za-z0-9_.-]{1,128}:)?[a-z0-9][a-z0-9-]{0,63}$/;
export function createPlaceOpener({open,text=key=>key,retis=false}){
 return async value=>{
  if(retis)throw Error(text(FROM_TERMINAL));
  const key=typeof value==='string'&&PLACE_KEY.test(value)?value:'';
  if(!key)throw Error(text(NOT_OFFERED));
  let opened;
  try{opened=await open(key);}
  catch(error){throw Error(error?.uiKey?text(error.uiKey,...(Array.isArray(error.uiArgs)?error.uiArgs:[])):text(String(error?.message||error)));}
  if(!opened)throw Error(text(NOT_OFFERED));
  return true;
 };
}

// A call an open view sends to the same program at another of its places (bridge.invokeAt(key, request); T-CC2,
// approved by Alvin on 2026-12-14: "a page may send a call to the same program at another of its places, carrying the
// person's device and account, and that program decides"). The view's host sends it as that place's own page sends it
// (phemacast place-calls.mjs): through the page this Terminal keeps for that place, opened as a Phema instance with no
// window. The Terminal routes that page's references to that place as it does for the page opened there (here, a paired
// computer, or through Plaza and Pipeline), with this window's device and account. It decides nothing about the call:
// it checks only that the key is one of the view's places now, read again here, never the page's word for it.
export const PLACE_NOT_OFFERED="This page isn't offered at that place now.";
export const PROGRAM_PAGES_ONLY="Only a program's own page sends calls to its other places.";
const PROGRAM=/^local-[A-Za-z0-9_-]{1,120}$/;
// While the view keeps an instance there it is read every half minute, so the Terminal keeps it, as the chooser keeps
// its own (phema-selector.js protectedSession); the view's host closes it with the view.
export const PLACE_KEEP_MS=30000;
/** `request` is the Terminal's api; `kept(key)` the page it keeps for a place ({phema}, phema-selector keptPhema) or
 * null; `toEntry` the Browser's conversion. Answers `({publisher, key, workspaceId})` with {current: true} for the view's
 * own place, else {remoteId, agentId, close()}: the instance there and the program its page must name. */
export function createPlaceCaller({request,kept,toEntry,text=key=>key,every=PLACE_KEEP_MS,timers=globalThis}){
 return async ({publisher,key,workspaceId}={})=>{
  if(typeof publisher!=='string'||!PROGRAM.test(publisher))throw Error(text(PROGRAM_PAGES_ONLY));
  if(typeof key!=='string'||!PLACE_KEY.test(key))throw Error(text(PLACE_NOT_OFFERED));
  const listed=await request('/api/view-places?publisher='+encodeURIComponent(publisher));
  const place=(Array.isArray(listed?.places)?listed.places:[]).find(row=>row&&row.key===key);
  if(!place)throw Error(text(PLACE_NOT_OFFERED));
  if(place.current===true)return {current:true};
  const found=typeof place.agent==='string'&&PROGRAM.test(place.agent)&&place.agent!==publisher?await kept(key):null;
  if(!found?.phema)throw Error(text(PLACE_NOT_OFFERED));
  if(typeof workspaceId!=='string'||!workspaceId)throw Error(text(FROM_TERMINAL));
  const opened=await request('/api/instances',{method:'POST',body:{entry:toEntry(found.phema),command:'CONTENT',sourceMode:'parameters',workspaceId}});
  if(typeof opened?.id!=='string'||!opened.id)throw Error(text(PLACE_NOT_OFFERED));
  const path='/api/instances/'+encodeURIComponent(opened.id);
  let closed=false;
  const timer=timers.setInterval(()=>{if(!closed)request(path).catch(()=>{});},every);
  return {remoteId:opened.id,agentId:place.agent,
   async close(){if(closed)return;closed=true;timers.clearInterval(timer);await request(path,{method:'DELETE'}).catch(()=>{});}};
 };
}

/** What opens the page a view asks for. `open({prefix, key})` opens it and answers whether the catalogs offered it;
 * `text(key, ...args)` translates. The view is answered true once the page opened; otherwise it gets the reason, in the
 * window's language: not on this site, not from a Retis Window, or the owner's own. */
export function createPageOpener({open,text=key=>key,retis=false}){
 return async value=>{
  if(retis)throw Error(text(FROM_TERMINAL));
  const page=pageKey(value);
  if(!page)throw Error(text(NOT_OFFERED));
  let opened;
  try{opened=await open(page);}
  catch(error){throw Error(error?.uiKey?text(error.uiKey,...(Array.isArray(error.uiArgs)?error.uiArgs:[])):text(String(error?.message||error)));}
  if(!opened)throw Error(text(NOT_OFFERED));
  return true;
 };
}
