/**
 * Retis Windows: one Phema of this Terminal window shown in a browser window of its own (phema-window.html).
 *
 * The Terminal page stays the leader: it keeps the workspace and is the only page that saves it. A Retis Window draws
 * its one Browser, owns that Browser's instance, and talks to the leader over a BroadcastChannel named for the Terminal
 * window. While it is open it holds a Web Lock named for its Browser, and that lock is how the leader knows the window
 * is still there: a closed window frees its lock even when it had no chance to say so (P0 spike, 2026-12-01).
 *
 * Messages (each carries `type`; `key` is the Browser's previewId):
 *   Retis Window → leader: want {key}, hello {key, remoteId}, patch {key, snapshot, remoteId}, bring-back {key},
 *                          close-phema {key}, answer {id, ok, result|error}
 *   leader → Retis Window: browser {key, snapshot, workspaceId}, close {key}, raise {key}, command {id, key, kind,
 *                          args, by}, settings-changed, leader-here, leader-gone
 */
import {terminalWindow} from './terminal-session.js';

export const RETIS_PAGE='phema-window.html';
const KEY=/^[A-Za-z0-9_-]{1,80}$/;  // a previewId, as workspace-storage.js accepts it
const WINDOW=/^[a-f0-9]{32}$/;
const page=globalThis.location;

/** The Browser a page shows when it is a Retis Window (its previewId); null for any other page. */
export function retisKeyOf(location){
 const requested=new URLSearchParams(location?.search||'').get('browser')||'';
 return (location?.pathname||'').endsWith('/'+RETIS_PAGE)&&KEY.test(requested)?requested:null;
}

/** The Browser this page shows when it is a Retis Window; null on the Terminal page. */
export const retisKey=retisKeyOf(page);

/** The Web Lock a Retis Window holds while it shows Browser `key` of Terminal window `window`. */
export const browserLock=(window,key)=>'phemacast-terminal-browser:'+window+':'+key;

/** The name a Retis Window is opened under, so the page that opened it can find it again after it reloads. */
export const retisName=(window,key)=>'retis-'+window+'-'+key;

/** The address of Browser `key`'s Retis Window. */
export function retisURL(window,key,base=page?.href){
 const url=new URL(RETIS_PAGE,base);url.search='';url.hash='';
 url.searchParams.set('terminalWindow',window);url.searchParams.set('browser',key);
 return url.href;
}

/** The channel this Terminal window's pages share. Without BroadcastChannel it sends nothing and hears nothing. */
export function createBus(window=terminalWindow()){
 const channel=typeof BroadcastChannel==='function'&&WINDOW.test(window||'')?new BroadcastChannel('retis-window:'+window):null;
 const handlers=new Map();
 if(channel)channel.onmessage=event=>{
  const data=event.data;if(!data||typeof data!=='object'||typeof data.type!=='string')return;
  for(const handler of [...(handlers.get(data.type)||[])]){try{handler(data);}catch(error){console.warn('Retis Window:',error);}}
 };
 const bus={
  available:!!channel,
  send(type,payload={}){try{channel?.postMessage({...payload,type});}catch(error){console.warn('Retis Window:',error);}},
  /** Calls handler for each message of `type`; returns a function that stops it. */
  on(type,handler){
   if(!handlers.has(type))handlers.set(type,new Set());
   handlers.get(type).add(handler);
   return ()=>handlers.get(type)?.delete(handler);
  },
  /** Sends `type` and waits for the first `answerType` that `match` accepts; null after `timeoutMs`. */
  request(type,payload,answerType,{match=()=>true,timeoutMs=2000}={}){
   if(!channel)return Promise.resolve(null);
   return new Promise(resolve=>{
    const stop=bus.on(answerType,message=>{if(!match(message))return;clearTimeout(timer);stop();resolve(message);});
    const timer=setTimeout(()=>{stop();resolve(null);},timeoutMs);
    bus.send(type,payload);
   });
  },
  close(){channel?.close();handlers.clear();},
 };
 return bus;
}

/** Holds Browser `key`'s lock until this page goes away; false when another page already holds it. */
export function holdBrowser(window,key,locks=globalThis.navigator?.locks){
 if(!locks?.request)return Promise.resolve(true);
 return new Promise(resolve=>{
  locks.request(browserLock(window,key),{ifAvailable:true},lock=>{
   resolve(!!lock);
   if(lock)return new Promise(release=>globalThis.addEventListener?.('pagehide',release,{once:true}));
  }).catch(()=>resolve(true));
 });
}

/** The Browsers of Terminal window `window` that have a Retis Window open now, by their locks; null when unknown. */
export async function openRetisWindows(window,locks=globalThis.navigator?.locks){
 if(!locks?.query)return null;
 try{
  const {held=[]}=await locks.query(),prefix=browserLock(window,'');
  return new Set(held.map(lock=>lock?.name).filter(name=>typeof name==='string'&&name.startsWith(prefix)).map(name=>name.slice(prefix.length)));
 }catch{return null;}
}

/**
 * Which Retis Windows the leader should take back into its own canvas: those it knew as open (`known`) whose lock
 * has stayed free for `graceMs`, so a reloading Retis Window (which frees its lock for a moment) isn't taken for a
 * closed one. `missing` remembers since when each lock was free; `startedAt` gives windows that were open before this
 * page started the same grace. Pure, for tests.
 */
export function closedWindows({known,alive,missing,now,startedAt,graceMs=2000}){
 const closed=[];
 for(const key of known){
  if(alive.has(key)){missing.delete(key);continue;}
  if(!missing.has(key))missing.set(key,Math.max(now,startedAt));
  if(now-missing.get(key)>=graceMs&&now-startedAt>=graceMs*2){closed.push(key);missing.delete(key);}
 }
 for(const key of [...missing.keys()])if(!known.includes(key))missing.delete(key);
 return closed;
}

/** A Retis Window takes its Browser's lock as soon as it loads, so the leader sees it open from the start; false when
 * another page already shows that Browser. */
/** A Retis Window that shows a panel of the Terminal window (Settings) instead of a Phema: it holds no Browser's lock. */
export const retisPanel=retisKey&&new URLSearchParams(page?.search||'').get('panel')==='settings'?'settings':null;
export const retisHeld=retisKey&&!retisPanel?(globalThis.retisEarlyHold||holdBrowser(terminalWindow(),retisKey)):Promise.resolve(true);
