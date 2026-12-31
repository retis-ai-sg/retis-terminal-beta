// One WebSocket per Terminal page (page_socket.py). A browser opens at most six HTTP/1.1
// connections to one host, for all its tabs together, and every Terminal page held some of them for good: its
// AI-command long poll and one live-rows stream for each Phema window with live prices. With three tabs open those took
// all six, and every other read waited in the browser until it gave up. A WebSocket is not one of the six, so the page
// takes both over this one socket. While it can't open (a Terminal or gateway that refuses it, or one that keeps
// closing), the page uses the HTTP routes as before: ai-commands.js long-polls and connected.js apiLines reads /live.
// The socket carries no business logic: the same AI commands and the same live lines as those routes. A Phema window
// whose views subscribe to a site agent's entries (phemacast:subscribe/1, release 0.3.5) also gets their lines here, as
// a `subscribed` event beside `live`; they come over this socket only.
export const SOCKET_PATH='/api/page-socket';
export const RETRY_FIRST=1000,RETRY_MAX=30000;  // reconnect after 1 s, doubling to 30 s
export const FAILURES=3,FAILURE_WINDOW=60000,REST=120000;  // closing 3 times in a minute: HTTP for 2 minutes
export const QUIET=40000;  // the Terminal sends a heartbeat every 15 s: a socket silent this long is gone
export const READY=10000;  // the Terminal answers the page's first message at once
export const MAX_MESSAGE=420000;  // a live line is at most 280 000 characters (browser/live.py MAX_EVENT)
// Close codes (page_socket.py): the Terminal refused this page or a message (HTTP from now on), or its sign-in ended.
export const BAD=4400,SIGNED_OUT=4401,REFUSED=4403;

/** The socket's address for this page: its own host, ws: or wss: as the page is http: or https:, naming its window and
 * never a credential (the browser key goes in the first message). */
export function socketURL(page,window){
 const url=new URL(SOCKET_PATH,page.href);url.protocol=url.protocol==='https:'?'wss:':'ws:';
 url.searchParams.set('terminalWindow',window);url.hash='';
 return url.href;
}

/** The Phema window a `/api/instances/<id>/live` path names, or ''. */
export function liveInstance(path){
 const match=/^\/api\/instances\/([^/?#]+)\/live$/.exec(String(path||''));
 if(!match)return '';
 try{return decodeURIComponent(match[1]);}catch{return '';}
}

/** The page's socket. `url()` and `hello()` are read at each connect; `allowed()` says whether the page may open it now
 * (signed in, and still holding its window); `onCommand` takes each AI command, `onSignedOut` runs when the Terminal
 * says the window's sign-in ended. States: idle, waiting (not allowed yet), connecting, open, resting (HTTP for a while),
 * off (HTTP for this page load), stopped. */
export function createPageSocket(options={}){
 const {url,hello,allowed=()=>true,onCommand=()=>{},onSignedOut=()=>{},Socket=globalThis.WebSocket,now=()=>Date.now(),
  setTimer=(run,ms)=>setTimeout(run,ms),clearTimer=id=>clearTimeout(id)}=options;
 let state='idle',ws=null,delay=RETRY_FIRST,retry=null,quiet=null,commands=false,ready=false;
 const failures=[],follows=new Map(),changes=new Set();
 function set(next){if(state===next)return;state=next;for(const each of [...changes])try{each(next);}catch{}}
 function schedule(ms){clearTimer(retry);retry=setTimer(()=>{retry=null;connect();},ms);}
 function send(value){if(ws&&ready)try{ws.send(JSON.stringify(value));}catch{}}

 function connect(){
  if(['off','stopped'].includes(state)||ws)return;
  if(typeof Socket!=='function'){set('off');return;}
  if(!allowed()){set('waiting');schedule(3000);return;}
  set('connecting');
  let socket;
  try{socket=new Socket(typeof url==='function'?url():url);}catch{closed(null,1006);return;}
  ws=socket;ready=false;
  socket.onopen=()=>{
   if(ws!==socket)return;
   try{socket.send(JSON.stringify({type:'hello',...(typeof hello==='function'?hello():hello)}));}catch{}
   watch(socket,READY);
  };
  socket.onmessage=event=>{if(ws===socket)message(socket,event?.data);};
  socket.onclose=event=>{if(ws===socket)closed(socket,Number(event?.code)||1006);};
  socket.onerror=()=>{};
 }
 // A socket that sends nothing for a while (the network went away without a word) is closed here, not waited on.
 function watch(socket,ms=QUIET){
  clearTimer(quiet);
  quiet=setTimer(()=>{if(ws!==socket)return;try{socket.close();}catch{}closed(socket,1006);},ms);
 }
 function message(socket,data){
  watch(socket);
  if(typeof data!=='string'||data.length>MAX_MESSAGE)return;
  let value;try{value=JSON.parse(data);}catch{return;}
  if(!value||typeof value!=='object')return;
  if(value.type==='ready'){ready=true;commands=value.commands===true;delay=RETRY_FIRST;set('open');return;}
  if(!ready)return;
  if(value.type==='command'){if(value.command&&typeof value.command==='object')try{onCommand(value.command);}catch{}return;}
  const follow=typeof value.id==='string'?follows.get(value.id):null;
  if(!follow)return;
  if(value.type==='live'){for(const each of [...follow.listeners])try{each.onLine(value.line);}catch{}return;}
  // A subscribed line goes to the same listeners, marked so the view runtime tells it from a live line.
  if(value.type==='subscribed'){if(value.line&&typeof value.line==='object')for(const each of [...follow.listeners])try{each.onLine({subscribed:value.line});}catch{}return;}
  if(value.type==='ended')end(value.id,null);
  else if(value.type==='refused'){
   const error=new Error(String(value.detail||value.status||'Refused'));error.status=Number(value.status)||0;error.detail=value.detail;
   end(value.id,error);
  }
 }
 function end(id,error){
  const follow=follows.get(id);if(!follow)return;
  follows.delete(id);for(const each of [...follow.listeners])each.done(error);
 }
 function closed(socket,code){
  if(socket&&ws!==socket)return;
  ws=null;ready=false;commands=false;clearTimer(quiet);
  try{if(socket){socket.onopen=socket.onmessage=socket.onclose=null;}}catch{}
  // Each view asks again, as when its /live ends, through whatever the page has then.
  for(const id of [...follows.keys()])end(id,null);
  if(state==='stopped')return;
  if(code===REFUSED||code===BAD){set('off');return;}
  if(code===SIGNED_OUT)try{onSignedOut();}catch{}
  const at=now();failures.push(at);
  while(failures.length&&at-failures[0]>FAILURE_WINDOW)failures.shift();
  if(failures.length>=FAILURES){failures.length=0;delay=RETRY_FIRST;set('resting');schedule(REST);return;}
  set('connecting');schedule(delay);delay=Math.min(RETRY_MAX,delay*2);
 }

 return {
  get state(){return state;},
  /** Whether the open socket takes this page's AI commands (the Terminal has AI apps for this window's Plaza). */
  get commands(){return ready&&commands;},
  start(){if(state==='idle')connect();},
  stop(){
   set('stopped');clearTimer(retry);clearTimer(quiet);
   const socket=ws;ws=null;ready=false;commands=false;
   for(const id of [...follows.keys()])end(id,null);
   try{socket?.close();}catch{}
  },
  /** true once the socket is open, waiting up to `ms` while it connects; false while the page uses HTTP. */
  ready(ms=0){
   if(state==='open')return Promise.resolve(true);
   if(state!=='connecting'||!(ms>0))return Promise.resolve(false);
   return new Promise(resolve=>{
    let timer=null;
    const done=value=>{changes.delete(on);clearTimer(timer);resolve(value);};
    const on=next=>{if(next==='open')done(true);else if(next!=='connecting')done(false);};
    changes.add(on);timer=setTimer(()=>done(false),ms);
   });
  },
  /** Resolves once the open socket closes (at once when it isn't open). */
  whenClosed(){
   if(state!=='open')return Promise.resolve();
   return new Promise(resolve=>{const on=next=>{if(next!=='open'){changes.delete(on);resolve();}};changes.add(on);});
  },
  /** Runs `listener` each time the socket opens; returns a function that stops it. */
  onOpen(listener){const on=next=>{if(next==='open')listener();};changes.add(on);return ()=>changes.delete(on);},
  /** A Phema window's live lines, as connected.js apiLines reads them from /live: each line to `onLine`; resolves when
   * they end (the window closed, or the socket did) and rejects when the Terminal refuses them, with its status.
   * `signal` stops them. Its views' subscribed lines reach `onLine` too, each as {subscribed: line}. */
  follow(id,{signal,onLine}={}){
   return new Promise((resolve,reject)=>{
    if(signal?.aborted){reject(signal.reason);return;}
    if(state!=='open'){resolve();return;}  // ended at once: the view asks again through what the page has then
    let entry=follows.get(id);
    if(!entry)follows.set(id,entry={listeners:new Set()});
    const listener={onLine:line=>onLine?.(line),done:error=>{signal?.removeEventListener?.('abort',leave);if(error)reject(error);else resolve();}};
    function leave(){
     if(!entry.listeners.delete(listener))return;
     if(!entry.listeners.size&&follows.get(id)===entry){follows.delete(id);send({type:'unfollow',id});}
     reject(signal.reason);
    }
    entry.listeners.add(listener);signal?.addEventListener?.('abort',leave,{once:true});
    // Each follow starts from every reference's latest line, as a /live of its own would.
    send({type:'follow',id});
   });
  },
  /** Whether the person can see the page: the Terminal gives a window's AI commands to the page they can see. */
  visible(value){send({type:'visible',visible:!!value});},
 };
}

let current=null;
/** This page's socket, once started; null before. */
export function pageSocket(){return current;}
/** Start this page's socket (once); it opens when `allowed()` and follows the page's visibility. */
export function startPageSocket(options){
 if(current)return current;
 current=createPageSocket(options);
 if(typeof document!=='undefined')document.addEventListener('visibilitychange',()=>current.visible(document.visibilityState!=='hidden'));
 current.start();
 return current;
}
