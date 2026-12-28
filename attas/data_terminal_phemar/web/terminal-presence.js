// Whether this tab's Terminal still answers. A request that cannot reach the Terminal at all means it is busy or its
// process stopped: the tab says it isn't answering, and asks /health every few seconds; once STOPPED_AFTER checks in a
// row got no answer, it says the Terminal stopped (a Terminal out of open files, still running).
// Once the Terminal answers again, `restarted()` decides whether it is a new process (this tab's panels and sign-in
// belonged to the old one, so it offers a reload) or the same one after a short gap (the tab carries on).
import {t} from './i18n.js';

const PROBE_MS=5000,STOPPED_AFTER=3;
let state='up',probe=0,restarted=async()=>true;
// Checks in a row that got no answer at all since this tab last saw the Terminal answer.
let misses=0;
// A request that got no answer asks /health once before the tab says the Terminal stopped (terminalStopped).
let confirming=null;
const listeners=new Set();
// The Terminal process this tab was opened with, as its /health names it (a new value at each start); null for a
// Terminal that does not say, which is then told apart by asking for one of this tab's panels (`restarted`).
let opened=null;
async function health(){
 const response=await fetch('/health',{credentials:'same-origin',cache:'no-store'});
 if(!response.ok)return null;
 try{const value=await response.json();return typeof value?.process==='string'?value.process:'';}catch{return '';}
}
if(typeof fetch==='function'&&typeof document!=='undefined')health().then(process=>{if(process)opened=process;},()=>{});
/** Whether the Terminal that answered now is a new process: by its /health when both say, else by a panel. */
async function replaced(process){
 return opened&&process?process!==opened:await restarted();
}

/** 'up', 'stopped', 'restarted', or 'moved' once this tab gave its window to a new tab (final). */
export function terminalPresence(){return state;}
/** Whether a stopped Terminal missed STOPPED_AFTER checks in a row: until then the tab says it isn't answering. */
export function stoppedConfirmed(){return state==='stopped'&&misses>=STOPPED_AFTER;}
export function onTerminalPresence(listener){listeners.add(listener);return ()=>listeners.delete(listener);}
/** How the tab tells a restarted Terminal from the same one coming back (connected.js asks for one of its panels). */
export function decideRestart(check){restarted=check;}

/** Whether this tab's Terminal stopped or was replaced by a new process, so its window may go to a new tab.
 * A tab that has not noticed yet asks now; a Terminal that is the same process keeps its window here. */
export async function terminalReplaced(){
 if(state!=='up')return state!=='moved';
 let process;
 try{process=await health();}catch{return true;}  // no answer at all: this tab's Terminal is gone
 try{if(await replaced(process)){set('restarted');return true;}}
 catch(error){if(error?.terminalUnreachable)return true;}
 return false;
}

// Why this tab's window moved ('' after a restart, 'toolbar' or 'return'; see windowMoved), and what takes it back.
let movedWhy='',takeBack=null;
/** This tab gave its window to a new tab: it says so and sends nothing more for that window. `reason` 'toolbar': it went
 * to this tab's own small toolbar, and `back` takes it back (terminal-session.js takeWindowBack); 'return': this small
 * toolbar gave it back to the tab it came from. */
export function windowMoved({reason='',back=null}={}){
 if(state==='moved')return;
 movedWhy=reason==='toolbar'||reason==='return'?reason:'';takeBack=movedWhy==='toolbar'&&typeof back==='function'?back:null;
 if(probe){clearInterval(probe);probe=0;}
 set('moved');
}

function set(next){
 if(state===next||state==='moved')return;
 state=next;misses=0;
 tell();
}
function tell(){
 for(const listener of listeners){try{listener(state);}catch{}}
 notice();
}

/** A fetch that failed before any answer: the browser's own error ("Failed to fetch"), never shown as it is. */
export function unreachable(error){return error instanceof TypeError||error?.name==='TypeError';}

/** The error a request reports when the Terminal did not answer; it also marks the Terminal stopped. */
export function terminalStopped(cause){
 // A browser's fetch can fail while the Terminal still runs (a reset connection, no free sockets):
 // the tab says it stopped only once /health doesn't answer either.
 if(state==='up')confirming??=health().then(process=>process!==null,()=>false)
  .then(up=>{if(!up&&state==='up'){set('stopped');watch();}}).finally(()=>{confirming=null;});
 if(state==='stopped')watch();
 const error=new Error(t('This Terminal is not responding. It may have stopped.'));
 error.status=0;error.terminalUnreachable=true;error.cause=cause;
 return error;
}

function watch(){
 if(probe||typeof fetch!=='function')return;
 probe=setInterval(async()=>{
  try{
   const process=await health();if(process===null)return;
   clearInterval(probe);probe=0;
   let restart;
   // A check that cannot reach the Terminal either keeps it stopped (that request started a new probe).
   try{restart=await replaced(process);}catch(error){if(error?.terminalUnreachable)return;restart=true;}
   set(restart?'restarted':'up');
  }catch{if(state==='stopped'&&++misses===STOPPED_AFTER)tell();}  // the top bar and the notice now say it stopped
 },PROBE_MS);
}

/** 'mac', 'windows' or '' for the computer this tab runs on. An app's Terminal answers on 127.0.0.1 only, so that is
 * also the app's computer. */
export function browserPlatform(nav=globalThis.navigator){
 const name=String(nav?.userAgentData?.platform||nav?.platform||nav?.userAgent||'');
 return /mac/i.test(name)?'mac':/win/i.test(name)?'windows':'';
}

/** The sentence the tab shows while its Terminal doesn't answer, before it counts as stopped. */
export function notAnsweringText(){return t("This Terminal isn't answering right now. This tab checks again every 5 seconds and carries on once it answers.");}
/** What the tab says while its Terminal doesn't answer: not answering at first, stopped after STOPPED_AFTER checks. */
export function unansweredText(launcherApp,platform=browserPlatform()){return misses>=STOPPED_AFTER?stoppedText(launcherApp,platform):notAnsweringText();}

/** Whether this page is in the Retis Terminal app's own window (its retisHost, as app.js detects the app), not a tab. */
const inApp=()=>{try{return !!globalThis.retisHost;}catch{return false;}};

/** The sentence the tab shows while its Terminal is stopped, naming how this Terminal is started. After Quit the app's
 * icon is gone, so the app is opened again where the computer keeps its apps; it then opens the Terminal in a new tab,
 * which takes this window over. The kit's `up` opens no tab, so this tab is reloaded. The app's own window (0.3) is no
 * tab and opening the app brings it forward without reloading it, so it is reloaded (#162). */
export function stoppedText(launcherApp,platform=browserPlatform()){
 if(!launcherApp)return t('This Terminal has stopped. Start it again with "python3 terminal.py up", then reload this tab.');
 if(inApp()&&platform==='mac')return t('This Terminal has stopped. Open {0} again from Applications, then reload this window.',launcherApp);
 if(inApp()&&platform==='windows')return t('This Terminal has stopped. Open {0} again from the Start menu, then reload this window.',launcherApp);
 return platform==='mac'?t('This Terminal has stopped. Open {0} again from Applications. It opens the Terminal in a new tab.',launcherApp)
  :platform==='windows'?t('This Terminal has stopped. Open {0} again from the Start menu. It opens the Terminal in a new tab.',launcherApp)
  :t('This Terminal has stopped. Open {0} again. It opens the Terminal in a new tab.',launcherApp);
}

/** The sentence a tab shows once it gave its window to a newer tab: what happened and which tab to use. After a restart,
 * reloading this tab can't take the window back (the newer tab's Terminal answers, so it keeps it), so it isn't offered
 * (#162). A window handed to this tab's small toolbar says so, and how to come back; only a restart says restarted.
 * `why` is why it moved (windowMoved), by default this tab's. */
export function movedMessage(launcherApp,why=movedWhy){
 if(why==='toolbar')return ['This window moved to its small toolbar. Continue there; you can close this tab. To come back here, close the small toolbar, then reload this tab.'];
 if(why==='return')return ['This window went back to the tab it came from. You can close this one.'];
 return launcherApp?['{0} restarted and opened this window in a new tab. Continue in that tab; you can close this one.',launcherApp]
  :['This Terminal restarted, and this window is now open in another tab. Continue in that tab; you can close this one.'];
}
export function movedText(launcherApp,why){return t(...movedMessage(launcherApp,why));}

/** The sentence a tab shows once its Terminal answers again as a new process. Started from the app, the Terminal opens
 * a new tab, which takes this window over a few seconds later; started by Retis MAS Manager, it opens none. So the app's
 * sentence names both at once, instead of asking for a reload and then, a moment later, to close this tab. The kit's
 * `up` opens no tab: this tab is reloaded. */
export function restartedMessage(launcherApp){
 if(launcherApp&&inApp())return ['{0} restarted. Reload this window to continue.',launcherApp];
 return launcherApp?['{0} restarted. If it opened a new tab, this window moves there in a moment; otherwise reload this tab.',launcherApp]
  :['This Terminal restarted. Reload this tab to continue.'];
}
export function restartedText(launcherApp){return t(...restartedMessage(launcherApp));}

let launcher='';
/** The app that starts this Terminal ('' for the kit), for the stopped notice. */
export function presenceLauncher(app){launcher=app||'';}

// One notice at the top of the page while the Terminal is stopped or after it restarted.
function notice(){
 if(typeof document==='undefined')return;
 let node=document.querySelector('[data-terminal-presence]');
 if(state==='up'){node?.remove();return;}
 if(!node){
  node=document.createElement('div');node.setAttribute('role','alert');node.className='terminal-presence-notice';node.dataset.terminalPresence='';
  document.body.prepend(node);
 }
 node.dataset.terminalPresence=state;
 const text=document.createElement('span');
 text.textContent=state==='stopped'?unansweredText(launcher):state==='moved'?movedText(launcher)
  :restartedText(launcher);
 node.replaceChildren(text);
 if(state==='restarted'){
  const reload=document.createElement('button');reload.type='button';reload.textContent=launcher&&inApp()?t('Reload this window'):t('Reload this tab');
  reload.onclick=()=>location.reload();node.append(reload);
 }
 // Handed to its small toolbar: one click takes the window back here (the toolbar closes, this tab reloads into it).
 if(state==='moved'&&takeBack){
  const back=document.createElement('button');back.type='button';back.textContent=t('Return to this tab');
  back.onclick=async()=>{
   back.disabled=true;let taken=false;
   try{taken=await takeBack();}catch{}
   if(taken)return;
   back.disabled=false;
   let why=node.querySelector('[data-return-failed]');
   if(!why){why=document.createElement('span');why.dataset.returnFailed='';node.append(why);}
   why.textContent=t("The small toolbar didn't answer. Close it, then reload this tab.");
  };
  node.append(back);
 }
}
