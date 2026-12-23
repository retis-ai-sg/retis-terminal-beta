// What an approved AI app asks this window to show (mcp_access.py, stage 2): open a Phema, set its parameters,
// arrange, close, save a workspace. The page takes commands over its socket (page-socket.js), else with a long poll;
// both keep working while the tab is in the background. It runs each with the page's own actions (the same ones a
// click uses) and answers. It runs nothing the window could not do itself, and only for this window's own approved apps.
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));

// This page's own name, new for each page load: a window open in two pages (two browsers, say) gets each AI command in
// one of them, the one the Terminal chose, so the steps of one request never land in different pages (mcp_access.py).
// Whether the person can see the page helps it choose.
export function commandsAddress(page,visible){
 return '/api/mcp/commands/next?page='+encodeURIComponent(page)+'&visible='+(visible?'1':'0');
}
export function newPageName(){
 return globalThis.crypto?.randomUUID?globalThis.crypto.randomUUID().replaceAll('-',''):Array.from({length:4},()=>Math.random().toString(36).slice(2,10)).join('');
}

// Run one command with the page's own actions and answer it by POST, as the Terminal asked.
async function runCommand(host,command){
 const by=typeof command.by==='string'?command.by.slice(0,80):'';
 const watch=command.withdrawable===true?watchWithdrawn(host,command.id):null;
 let answer;
 try{answer={ok:true,result:await host.run(String(command.kind||''),command.args&&typeof command.args==='object'?command.args:{},by,{signal:watch?.signal})};}
 catch(error){answer={ok:false,error:String(error?.message||error)};}
 finally{watch?.stop();}
 const taken=await host.api('/api/mcp/commands/'+encodeURIComponent(command.id),{method:'POST',body:answer}).then(()=>true,error=>error?.status!==404);
 // The AI app had stopped waiting: the card closed, or an Allow came just after; either way nothing ran.
 if(watch&&!taken)host.withdrawn?.(by);
}

/** Take this window's AI commands: over the page's socket while it is open (`host.socket()`, page-socket.js), with the
 * long poll while it isn't. Returns {page, take}: the page's name, and what the socket hands each command to. Commands
 * run one at a time, in order, and one that came twice (a socket that closed as it sent it) runs once. */
export function installAICommands(host){
 let failures=0,running=false,queue=Promise.resolve();const page=newPageName(),recent=[];
 function take(command){
  if(!command||typeof command.id!=='string'||recent.includes(command.id))return queue;
  recent.push(command.id);if(recent.length>64)recent.shift();
  return queue=queue.then(()=>runCommand(host,command)).catch(()=>{});
 }
 async function loop(){
  if(running)return;running=true;
  await wait(0);  // the page starts its socket just after this (app.js): look for it before the first long poll
  while(true){
   if(!host.signedIn()){await wait(3000);continue;}
   // While the socket is open and takes this window's commands, no HTTP connection is held for them.
   const socket=host.socket?.();
   if(socket&&await socket.ready(3000)&&socket.commands){await socket.whenClosed();continue;}
   let reply;
   // Never through the browser's HTTP cache: Chrome lets one request per URL out at a time, so with two Terminal windows
   // open one window's poll waited up to 20 s for the other's (its cache-lock timeout), and so did every AI command
   // (Strategy Builder walk of 2026-11-29: every action paid ~20 s).
   try{reply=await host.api(commandsAddress(page,globalThis.document?.visibilityState!=='hidden'),{cache:'no-store'});failures=0;}
   catch(error){
    if(error.status===404||error.status===403){await wait(60000);continue;}  // no AI apps here, or not a window yet
    failures++;await wait(Math.min(30000,1000*2**Math.min(failures,5)));continue;
   }
   // A server that answered at once without waiting is not a Terminal that serves AI apps: try again later.
   if(!reply||reply.waited!==true){await wait(30000);continue;}
   const command=reply.command;if(!command||typeof command.id!=='string')continue;
   await take(command);
  }
 }
 loop();
 return {page,take};
}

// While the person decides, the page asks every 2 s whether the AI app still waits for the answer. One that stopped
// waiting (its own time limit, or someone stopped it) has withdrawn the request, and the card closes.
export function watchWithdrawn(host,id,every=2000){
 const controller=new AbortController();let stopped=false;
 (async()=>{
  while(!stopped){
   await wait(every);if(stopped)return;
   try{await host.api('/api/mcp/commands/'+encodeURIComponent(id));}
   catch(error){if(error?.status===404){controller.abort();return;}}
  }
 })();
 return {signal:controller.signal,stop:()=>{stopped=true;}};
}

// The answer of an Allow card: true (Allow), false (Deny) or null (no answer). It closes on its own after `seconds`,
// counting down where the person sees it, so the AI app hears the answer before it stops waiting itself (Claude Code
// waits about a minute); and at once when the AI app stopped waiting (`signal`).
function decide(card,{seconds,signal,label},resolve){
 let left=Math.max(1,Math.round(Number(seconds)||45)),done=false;
 const shown=card.querySelector?.('[data-ai-left]'),show=()=>{if(shown)shown.innerHTML=label('{0} s left',left);};  // label() gives markup (a translated span), not text
 const finish=answer=>{if(done)return;done=true;clearInterval(timer);signal?.removeEventListener?.('abort',withdrawn);card.remove();resolve(answer);};
 const withdrawn=()=>finish(null);
 const timer=setInterval(()=>{left--;show();if(left<=0)finish(null);},1000);
 show();
 if(signal?.aborted)queueMicrotask(withdrawn);else signal?.addEventListener?.('abort',withdrawn);
 return finish;
}

// "<app> asks to spend up to N more points today": the person's Allow or Deny for more than the AI points budget, in
// the middle of the window where the person sees it (Alvin, 2026-11-27), as the sign-in and action cards are.
// It never blocks the page; an unanswered request counts as Deny, and the AI app is told nobody answered.
export function askToSpend({by,points,what,seconds,signal},{label,esc,html}){
 return new Promise(resolve=>{
  const card=document.createElement('div');card.setAttribute('role','alertdialog');card.dataset.aiSpendRequest='';
  card.style.cssText='position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:1001;width:min(24rem,calc(100vw - 32px));box-sizing:border-box;padding:16px;background:var(--raised);color:var(--text);border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35)';
  card.innerHTML=html`<p><strong>${label('{0} asks to spend up to {1} more points today.',esc(by||'An AI app'),Number(points)||0)}</strong></p><p class="muted">${label('For: {0}',esc(what||''))}</p><div style="display:flex;gap:8px;align-items:center;justify-content:flex-end;margin-top:10px"><span class="muted" data-ai-left style="margin-right:auto"></span><button type="button" class="button subtle" data-spend="deny">${label('Deny')}</button><button type="button" class="button primary" data-spend="allow">${label('Allow')}</button></div>`;
  const finish=decide(card,{seconds,signal,label},resolve);
  card.addEventListener('click',event=>{const button=event.target.closest('[data-spend]');if(button)finish(button.dataset.spend==='allow');});
  document.body.append(card);
 });
}

// How Undo puts back an AI app's edit in an agent view, from the view's answer (`undo`): another of its declared edit
// actions and that action's input, run through the view's own code ({action, input}); or 'parameters', when the change
// lives only in the window's parameter values ({parameters: true}). null: the window offers no Undo, since writing
// parameters back can't reach what a view keeps elsewhere (live 2026-11-27, Taiwan Semiconductor Watch).
export function viewUndo(handle,value){
 const undo=value&&typeof value==='object'&&!Array.isArray(value)?value.undo:null;
 if(undo==='parameters')return {parameters:true};
 if(!undo||typeof undo!=='object'||Array.isArray(undo)||typeof undo.action!=='string')return null;
 const input=undo.input===undefined?{}:undo.input;
 if(!input||typeof input!=='object'||Array.isArray(input))return null;
 let declared=[];try{declared=typeof handle?.actions==='function'?handle.actions():[];}catch{}
 if(!Array.isArray(declared)||!declared.some(item=>item?.id===undo.action&&item.effect==='edit'))return null;
 try{return {action:undo.action,input:JSON.parse(JSON.stringify(input))};}catch{return null;}
}

// The panel an AI app names an agent view by (view_action): the path of the reference its surface shows, else its view
// id. When two surfaces of the Browser's Phema show one view (a list beside its detail, as Trader View does), the view id
// would name both, so each takes its own surface id instead, on every tab, whichever tab is showing.
export function viewPanel({path,surface,viewId},children=[]){
 if(path)return path;
 const view=String(viewId||'view');
 const shared=!!viewId&&(Array.isArray(children)?children:[]).filter(child=>child?.media?.viewId===viewId).length>1;
 return shared&&surface?String(surface):view;
}

// "<app> changed <view>." with Undo for 60 s: an AI app's edit in an agent view (mcp_access.py view_action). Long
// enough for a person who reads the AI app's answer before looking at the window (Alvin, 2026-11-27: 60, not 30).
export function undoToast({text,onUndo,seconds=60},{label,html}){
 document.querySelector('[data-ai-undo]')?.remove();
 const card=document.createElement('div');card.setAttribute('role','status');card.dataset.aiUndo='';
 card.style.cssText='position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:1001;display:flex;gap:12px;align-items:center;max-width:min(32rem,calc(100vw - 32px));padding:10px 12px;background:var(--raised);color:var(--text);border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35)';
 card.innerHTML=html`<span>${text}</span><button type="button" class="button subtle" data-ai-undo-button>${label('Undo')}</button>`;
 const close=()=>{clearTimeout(timer);card.remove();};
 const timer=setTimeout(close,seconds*1000);
 card.querySelector('[data-ai-undo-button]').addEventListener('click',async()=>{close();await onUndo();});
 document.body.append(card);
}

// An agent view's AI action title in the Terminal's language: the view publishes its titles in each language
// (phemacast:ui, carried by the server as `titles`); English, or a view that publishes none, keeps the title as sent.
export function titleIn(what,titles,language){
 if(!titles||typeof titles!=='object'||!language||language==='en')return what;
 const found=titles[language]??titles[String(language).split('-')[0]];
 return typeof found==='string'&&found?found:what;
}

// "<agent> asks you to confirm": an agent's own words (a data request's confirm card, mcp_access.py confirm_call) with
// Cancel and the button the agent named, from a fixed list the Terminal translates. Its text is shown as text only.
export function askToConfirm({by,what,lines=[],button,seconds,signal},{label,esc,html}){
 return new Promise(resolve=>{
  const card=document.createElement('div');card.setAttribute('role','alertdialog');card.dataset.aiActionRequest='';
  card.style.cssText='position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:1001;width:min(26rem,calc(100vw - 32px));box-sizing:border-box;padding:16px;background:var(--raised);color:var(--text);border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35)';
  const words=(Array.isArray(lines)?lines:[]).slice(0,6).map(line=>`<li>${esc(String(line).slice(0,200))}</li>`).join('');
  card.innerHTML=html`<p class="muted">${label('{0} asks you to confirm',esc(by||'An agent'))}</p><p><strong>${esc(String(what||'').slice(0,120))}</strong></p>${words?`<ul style="margin:6px 0 0;padding-left:18px">${words}</ul>`:''}<div style="display:flex;gap:8px;align-items:center;justify-content:flex-end;margin-top:10px"><span class="muted" data-ai-left style="margin-right:auto"></span><button type="button" class="button subtle" data-allow="deny">${label('Cancel')}</button><button type="button" class="button primary" data-allow="allow">${label(button)}</button></div>`;
  const finish=decide(card,{seconds,signal,label},resolve);
  card.addEventListener('click',event=>{const node=event.target.closest('[data-allow]');if(node)finish(node.dataset.allow==='allow');});
  document.body.append(card);
 });
}

// "<app> asks to: <action>" with Allow and Deny, for an action whose owner asks every time (confirm: always).
export function askToAllow({by,what,seconds,signal},{label,esc,html}){
 return new Promise(resolve=>{
  const card=document.createElement('div');card.setAttribute('role','alertdialog');card.dataset.aiActionRequest='';
  card.style.cssText='position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);z-index:1001;width:min(24rem,calc(100vw - 32px));box-sizing:border-box;padding:16px;background:var(--raised);color:var(--text);border:1px solid var(--line);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.35)';
  card.innerHTML=html`<p><strong>${label('{0} asks to: {1}',esc(by||'An AI app'),esc(what||''))}</strong></p><div style="display:flex;gap:8px;align-items:center;justify-content:flex-end;margin-top:10px"><span class="muted" data-ai-left style="margin-right:auto"></span><button type="button" class="button subtle" data-allow="deny">${label('Deny')}</button><button type="button" class="button primary" data-allow="allow">${label('Allow')}</button></div>`;
  const finish=decide(card,{seconds,signal,label},resolve);
  card.addEventListener('click',event=>{const button=event.target.closest('[data-allow]');if(button)finish(button.dataset.allow==='allow');});
  document.body.append(card);
 });
}
