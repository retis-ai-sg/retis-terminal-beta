/** Generic discovery and mounting of inert entries declared by owning agents. */
import {createOwnerBusy} from './owner-busy.js';
import {keepAboveDialogs} from './above-dialogs.js';
import {workspaceEntryReference} from './workspace-entry-navigation.js';
const escapeArg=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// The one status line on screen while something opens (null when none is).
let opening=null;
/** The status line while something opens: `label` at first, then `say(key,...args)` names what it waits for now, with
 * the seconds it has waited counted from 0 at once, as every query shows its time elapsed while it waits (AGENTS.md,
 * Waiting and filling the window). It keeps message keys, so a language change redraws it. Returns the function that
 * removes it, with `say` on it.
 * One line at a time: each open keeps its own start. The line shows the newest open still waiting, its step and its own
 * seconds; when that one ends, the line goes back to the one before it, with that open's step and its own count, and it
 * goes with the last one. Only the step is announced: the seconds are hidden from screen readers, so a polite live
 * region doesn't read a number every second. It shows over any open dialog, drawn inside the topmost one
 * (above-dialogs.js). */
export function openingIndicator(text,label='Loading layouts…'){
 if(!document.querySelector('link[data-workspace-launcher-style]')){
  const link=document.createElement('link');link.rel='stylesheet';
  link.href=new URL('./workspace-loading.css',import.meta.url).href;
  link.dataset.workspaceLauncherStyle='true';document.head.append(link);
 }
 opening?.place();  // back in sight if the dialog it was drawn in was taken away
 if(!opening?.node.isConnected){
  const node=document.createElement('div');node.className='workspace-opening-status';
  node.dataset.workspaceOpening='true';node.setAttribute('role','status');
  node.setAttribute('aria-live','polite');node.setAttribute('aria-busy','true');
  const spinner=document.createElement('span');spinner.className='workspace-opening-spinner';spinner.setAttribute('aria-hidden','true');
  const message=document.createElement('span'),elapsed=document.createElement('small');
  elapsed.className='workspace-opening-elapsed';elapsed.setAttribute('aria-hidden','true');
  node.append(spinner,message,elapsed);
  const above=keepAboveDialogs(node);
  const line={node,steps:[],timer:0,place:above.place},top=()=>line.steps.at(-1);
  // The newest open's seconds, from its own start.
  const count=()=>{const step=top();if(!step)return;
   const seconds=String(Math.round((Date.now()-step.started)/1000));
   elapsed.textContent=step.text('{0} s',seconds);elapsed.dataset.uiKey='{0} s';elapsed.dataset.uiArgs=JSON.stringify([seconds]);};
  // Its step, only when it changes (the live region announces it), then its count, ticking on its own whole seconds.
  line.draw=()=>{const step=top();if(!step)return;
   const shown=step.text(step.key,...step.args);
   if(message.textContent!==shown||message.dataset.uiKey!==step.key){message.textContent=shown;message.dataset.uiKey=step.key;message.dataset.uiArgs=JSON.stringify(step.args.map(escapeArg));}
   count();clearTimeout(line.timer);
   const tick=()=>{count();line.timer=setTimeout(tick,1000-((Date.now()-step.started)%1000));};
   line.timer=setTimeout(tick,1000-((Date.now()-step.started)%1000));};
  line.stop=()=>{clearTimeout(line.timer);above.release();node.remove();};
  opening=line;
 }
 const line=opening,step={text,key:label,args:[],started:Date.now()};
 line.steps.push(step);line.draw();
 const clear=()=>{
  const at=line.steps.indexOf(step);if(at<0)return;
  const shown=at===line.steps.length-1;line.steps.splice(at,1);
  if(!line.steps.length){line.stop();if(opening===line)opening=null;}
  else if(shown)line.draw();
 };
 clear.say=(key,...args)=>{step.key=key;step.args=args;if(line.steps.at(-1)===step)line.draw();};
 return clear;
}

export function installWorkspaceLauncher({request,text=x=>x,showButton=true}){
 let active,pending;
 // `where` names the Plaza asked first; `resolve` and `present` get `say` to name the step they wait for. `agent`, when
 // given, picks the entry that agent declares (its entry's reference names it), else the entry is matched by `name`.
 const openPreferred=({name,agent,resolve,present,where}={})=>{
  if(pending)return pending;
  const clearIndicator=openingIndicator(text);
  if(where)clearIndicator.say('Finding {0} on {1}…',name,where);
  pending=(async()=>{
   const value=await request('/api/agent-workspaces');
   if(!Array.isArray(value?.entries))throw new Error(text('Workspace discovery returned an invalid response.'));
   const named=e=>agent?workspaceEntryReference(e)?.target?.agentId===agent:
    typeof e?.name==='string'&&e.name.trim().toLocaleLowerCase()===String(name||'').trim().toLocaleLowerCase();
   const matches=value.entries.filter(e=>named(e)&&e.source_mode==='parameters'&&e.phema);
   if(matches.length!==1)throw new Error(matches.length?text('More than one matching owner entry is available. Choose it in Agent workspaces.'):String(name)+': '+text('No accessible owner entry is available.'));
   const detail=await resolve(matches[0],clearIndicator.say);
   if(present)return await present(detail,clearIndicator.say);
   document.dispatchEvent(new CustomEvent('phemacast:open-result',{detail}));
  })().finally(()=>{clearIndicator();pending=null;});
  return pending;
 };
 const open=({query=''}={})=>{
  if(active){active.search.value=query;active.filter();return active.dialog;}
  const controller=new AbortController(),dialog=document.createElement('dialog');dialog.className='config-dialog';
  const busy=createOwnerBusy(dialog,{label:()=>text('Loading agent workspaces…')});
  dialog.setAttribute('aria-label',text('Agent workspaces'));
  const header=document.createElement('header');header.className='config-dialog-header';
  const title=document.createElement('h2');title.textContent=text('Agent workspaces');header.append(title);
  const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label',text('Close'));
  close.onclick=()=>dismiss();header.append(close);dialog.append(header);
  const main=document.createElement('div');main.className='config-dialog-body';dialog.append(main);
  const controls=document.createElement('div');controls.style.cssText='display:flex;gap:8px;align-items:center';
  const search=document.createElement('input');search.type='search';search.value=query;
  search.placeholder=text('Search agent workspaces');search.setAttribute('aria-label',text('Search agent workspaces'));
  search.style.cssText='flex:1;min-width:0';controls.append(search);
  const refresh=document.createElement('button');refresh.type='button';refresh.textContent=text('Refresh');controls.append(refresh);main.append(controls);
  const status=document.createElement('p');status.setAttribute('role','status');main.append(status);
  const list=document.createElement('div');list.style.cssText='display:flex;flex-wrap:wrap;gap:8px';main.append(list);
  let entries=[],serial=0,loading=false,error='';
  const filter=()=>{
   list.replaceChildren();
   const shown=entries.filter(entry=>entry.name.toLocaleLowerCase().includes(search.value.trim().toLocaleLowerCase()));
   status.textContent=error||(loading?text('Loading agent workspaces…'):shown.length?'':text('No matching workspace entries are available for this account.'));
   for(const entry of shown){
    const button=document.createElement('button');button.type='button';button.textContent=entry.name;
    button.title=text('Source mode: Parameters');
    button.onclick=()=>{dismiss();document.dispatchEvent(new CustomEvent('phemacast:open-result',{
     detail:{phema:entry.phema,sourceMode:entry.source_mode}}));};list.append(button);
   }
  };
  const load=async()=>{
   return busy.run(async()=>{
   const requestId=++serial;entries=[];loading=true;error='';refresh.disabled=true;filter();
   try{
    const value=await request('/api/agent-workspaces',{signal:controller.signal});
    if(!dialog.open||requestId!==serial)return;
    if(!Array.isArray(value?.entries))throw new Error(text('Workspace discovery returned an invalid response.'));
    entries=value.entries.filter(entry=>typeof entry?.name==='string'&&entry.phema&&entry.source_mode==='parameters');
   }catch(cause){if(!dialog.open||controller.signal.aborted||requestId!==serial)return;error=String(cause.message||text('Workspace discovery is unavailable.'));}
   finally{if(dialog.open&&requestId===serial){loading=false;refresh.disabled=false;filter();}}
   });
  };
  search.oninput=filter;refresh.onclick=busy.bind(refresh,load);
  const cleanup=()=>{serial++;controller.abort();busy.dispose();if(active?.dialog===dialog)active=null;dialog.remove();};
  const dismiss=()=>{dialog.close();cleanup();};
  dialog.addEventListener('cancel',event=>{event.preventDefault();dismiss();});
  dialog.addEventListener('close',cleanup,{once:true});
  active={dialog,search,filter};document.body.append(dialog);dialog.showModal();load();return dialog;
 };
 if(!showButton)return {open,openPreferred};
 if(document.querySelector('[data-agent-workspaces]'))return {open,openPreferred};
 const button=document.createElement('button');button.type='button';button.dataset.agentWorkspaces='true';
 button.className='button';button.textContent=text('Agent workspaces');
 button.style.cssText='position:fixed;right:18px;bottom:18px;z-index:80';
 document.body.append(button);
 button.onclick=()=>open();
 return {open,openPreferred};
}
