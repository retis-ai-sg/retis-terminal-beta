/**
 * Unsaved work in this Terminal page, gathered for the person before a window closes or the app quits (Alvin,
 * 2026-12-06: "if choose close or quit, all windows should receive closing request and if anything need to save,
 * display a dialog to ask user if he want to save").
 *
 * Generic container code: each part says for itself whether it has unsaved work and how to save it, and nothing here
 * knows what the work is.
 *   - An open agent view says so through phemacast (`phemacastAgentView.unsaved`); its handle answers `unsaved()` and
 *     runs the view's own `save()`.
 *   - One of the Terminal's own dialogs whose form changed since it opened; Save presses its one submit button, the
 *     steps a click takes. A dialog with several submit buttons can't be saved from here: the person opens it.
 *   - The workspace, while a save is still on its way or the last one failed (the page says which, `workspace`).
 *   - Phema windows of their own (Retis Windows) report their items to the Terminal page over the window bus, and save
 *     them there when it asks (`remote`).
 *
 * An item is {id, kind: 'view' | 'dialog' | 'workspace', label, what, canSave, where}: `label` is the Phema's or
 * dialog's own title, `what` the view's own words (or the workspace's save error), `where` the Retis Window's key or ''.
 * The texts are content as it came; the one who shows them (the Mac app's dialog) adds its own words around them.
 *
 * What closing removes is gathered the same way, apart from unsaved work: a view that keeps saved
 * content in its window says what a close takes (`phemacastAgentView.keeps`), and its handle answers `keeps()`. Those
 * items are {id, kind: 'keeps', label, what, canSave: false, where}; `kept()` lists them, and Retis Windows report theirs
 * with their unsaved work.
 */
import {mountedAgentViews} from './agent-view-renderer-adapter.js';

export const VIEW_UNSAVED='phemacast:agent-view-unsaved';
export const VIEW_KEEPS='phemacast:agent-view-keeps';
const DIALOG_WAIT_MS=10000;
const clip=(value,limit)=>String(value??'').replace(/\s+/g,' ').trim().slice(0,limit);

/** A dialog's own title: its heading, else its aria-label. */
export function dialogTitle(dialog){
  const heading=dialog.querySelector('header strong,header h1,header h2,header h3,h1,h2,h3,legend');
  return clip(heading?.textContent||dialog.getAttribute('aria-label')||dialog.title||'',120);
}

/** The one button that applies a dialog's form, or null when it has none or several (then the person chooses). */
export function applyButton(form){
  const buttons=[...form.querySelectorAll('button,input[type=submit]')].filter(node=>
    (node.tagName==='BUTTON'?(node.getAttribute('type')||'submit').toLowerCase()==='submit':true)&&!node.disabled&&node.form===form);
  return buttons.length===1?buttons[0]:null;
}

const hasSubmit=form=>[...form.querySelectorAll('button,input[type=submit]')].some(node=>node.tagName!=='BUTTON'||(node.getAttribute('type')||'submit').toLowerCase()==='submit');

/**
 * Unsaved work in `root` (this page). `titleOf(viewRoot)` names the Phema a view belongs to. `workspace()` answers
 * null or {state: 'saving' | 'failed', what, save: async () => boolean}. `onChange()` is called, at most once a frame,
 * when the list may have changed. `ignore(dialog)` leaves out dialogs that aren't the person's work (such as this
 * prompt's own). `stillOpen(key)` says whether a Retis Window that reported is still open.
 */
export function createUnsavedWork({root=document,titleOf=()=>'',workspace=()=>null,onChange=()=>{},ignore=()=>false,stillOpen=()=>true}={}){
  const changed=new WeakSet(),ids=new WeakMap(),remote=new Map(),remoteKeeps=new Map();let next=0,queued=false;
  const idOf=node=>{if(!ids.has(node))ids.set(node,'dialog-'+(++next));return ids.get(node);};
  // At the next frame, or after a moment in a window the browser doesn't draw (hidden, minimized or behind others), which
  // runs no frames: a Retis Window still tells the Terminal page what a close would take.
  const changedSoon=()=>{if(queued)return;queued=true;const run=()=>{if(!queued)return;queued=false;try{onChange();}catch{}};
    requestAnimationFrame(run);setTimeout(run,300);};
  // A field the person changed inside an open dialog's form marks that dialog; a search box doesn't.
  const mark=event=>{
    const field=event.target;if(!(field instanceof Element)||field.matches('input[type=search]'))return;
    // A form with no submit button applies each change as it is made: nothing waits there.
    const dialog=field.closest('dialog[open]'),form=field.closest('form');if(!dialog||ignore(dialog)||!form||!hasSubmit(form))return;
    if(!changed.has(dialog)){changed.add(dialog);changedSoon();}
  };
  // A dialog that closes (applied or cancelled) holds nothing any more.
  const closed=event=>{if(event.target instanceof HTMLDialogElement&&changed.delete(event.target))changedSoon();};
  root.addEventListener('input',mark,true);root.addEventListener('change',mark,true);root.addEventListener('close',closed,true);
  root.addEventListener(VIEW_UNSAVED,changedSoon);root.addEventListener(VIEW_KEEPS,changedSoon);

  const openDialogs=()=>[...root.querySelectorAll('dialog[open]')].filter(dialog=>changed.has(dialog)&&!ignore(dialog));
  const views=()=>mountedAgentViews(root.body||root).map(view=>({view,state:typeof view.handle?.unsaved==='function'?view.handle.unsaved():null}))
    .filter(entry=>entry.state);
  const keepers=()=>mountedAgentViews(root.body||root).map(view=>({view,state:typeof view.handle?.keeps==='function'?view.handle.keeps():null}))
    .filter(entry=>entry.state);

  /** What closing removes in this page: each view that keeps content in its window; `within` keeps only those inside it. */
  function kept({within=null}={}){
    const items=[];
    for(const {view,state} of keepers()){
      if(within&&!within.contains(view.root))continue;
      const mount=typeof view.handle.mountId==='function'?view.handle.mountId():null;if(!mount)continue;
      items.push({id:'keeps:'+mount,kind:'keeps',label:clip(titleOf(view.root),120),what:clip(state.what,120),canSave:false,where:''});
    }
    return items;
  }

  /** This page's own items, without the ones Retis Windows reported; `within` keeps only the views inside it. */
  function local({within=null}={}){
    const items=[];
    for(const {view,state} of views()){
      if(within&&!within.contains(view.root))continue;
      const mount=typeof view.handle.mountId==='function'?view.handle.mountId():null;if(!mount)continue;
      items.push({id:'view:'+mount,kind:'view',label:clip(titleOf(view.root),120),what:clip(state.what,120),canSave:!!state.canSave,where:''});
    }
    if(within)return items;
    for(const dialog of openDialogs()){
      const form=dialog.querySelector('form');
      items.push({id:idOf(dialog),kind:'dialog',label:dialogTitle(dialog),what:'',canSave:!!(form&&applyButton(form)),where:''});
    }
    const work=workspace();
    if(work)items.push({id:'workspace',kind:'workspace',label:'',what:clip(work.what,200),state:work.state,canSave:true,where:''});
    return items;
  }

  /** Every item: this page's and, on the Terminal page, its Retis Windows'. */
  function items(){
    const all=local();
    for(const [key,list] of remote)if(stillOpen(key))for(const item of list)all.push({...item,id:'retis:'+key+':'+item.id,where:key});
    return all;
  }

  async function saveLocal(id){
    if(id.startsWith('view:')){
      const view=views().find(({view})=>typeof view.handle.mountId==='function'&&'view:'+view.handle.mountId()===id)?.view;
      if(!view)return {saved:true};  // It said it is clean since, or it closed.
      return view.handle.save();
    }
    if(id==='workspace'){
      const work=workspace();if(!work)return {saved:true};
      try{return await work.save()?{saved:true}:{saved:false,reason:clip(workspace()?.what||'',200)};}
      catch(error){return {saved:false,reason:clip(error?.message||error,200)};}
    }
    const dialog=openDialogs().find(node=>idOf(node)===id);if(!dialog)return {saved:true};
    const form=dialog.querySelector('form'),button=form&&applyButton(form);
    if(!button)return {saved:false,reason:''};
    const error=()=>clip([...dialog.querySelectorAll('[role=alert],.error,.form-error')].map(node=>node.textContent).join(' '),200);
    const before=error();
    form.requestSubmit(button);
    // The dialog's own code applies it and closes it; one that stays open still holds the changes. One that shows a new
    // error has refused: no need to wait longer.
    const until=Date.now()+DIALOG_WAIT_MS;
    while(dialog.open&&Date.now()<until&&!(error()&&error()!==before))await new Promise(resolve=>setTimeout(resolve,100));
    return dialog.open?{saved:false,reason:error()}:{saved:true};
  }

  /**
   * Save the items named, one after another, as a person would; each answers {id, saved, reason}. `saveRemote(key,
   * ids)` saves a Retis Window's items there (the Terminal page asks it over the bus).
   */
  async function save(list,{saveRemote=null}={}){
    const results=[],byWindow=new Map();
    for(const id of list){
      const match=/^retis:([A-Za-z0-9_-]{1,80}):(.+)$/.exec(id);
      if(match){if(!byWindow.has(match[1]))byWindow.set(match[1],[]);byWindow.get(match[1]).push({id,inner:match[2]});continue;}
      results.push({id,...await saveLocal(id)});
    }
    for(const [key,entries] of byWindow){
      let answers=[];
      try{answers=saveRemote?await saveRemote(key,entries.map(entry=>entry.inner)):[];}catch{}
      for(const entry of entries){
        const answer=answers.find(row=>row?.id===entry.inner);
        results.push({id:entry.id,saved:answer?.saved===true,reason:answer?.saved===true?'':clip(answer?.reason||'',200)});
      }
    }
    changedSoon();
    return results;
  }

  const reported=(list,kinds)=>(Array.isArray(list)?list:[]).slice(0,50).filter(item=>item&&typeof item==='object'&&typeof item.id==='string'&&item.id.length<=120&&kinds.includes(item.kind))
    .map(item=>({id:item.id,kind:item.kind,label:clip(item.label,120),what:clip(item.what,120),canSave:item.kind!=='keeps'&&item.canSave===true}));
  return {
    items,local,save,kept,
    /** What Retis Window `key` reported: its own `local()` items and, apart, its `kept()` ones; an empty list or null
     * forgets them. */
    setRemote(key,list,keeps=[]){
      const items=reported(list,['view','dialog']),keeping=reported(keeps,['keeps']);
      if(items.length)remote.set(key,items);else remote.delete(key);
      if(keeping.length)remoteKeeps.set(key,keeping);else remoteKeeps.delete(key);changedSoon();},
    /** What Retis Window `key` reported. */
    remoteOf:key=>(remote.get(key)||[]).map(item=>({...item,id:'retis:'+key+':'+item.id,where:key})),
    /** What Retis Window `key` reported its close would remove. */
    remoteKeepsOf:key=>stillOpen(key)?(remoteKeeps.get(key)||[]).map(item=>({...item,id:'retis:'+key+':'+item.id,where:key})):[],
    /** The Retis Windows that reported unsaved work. */
    remoteKeys:()=>[...remote.keys()],
    /** Asks for onChange soon, such as after the workspace's save state changed. */
    changed:changedSoon,
    dispose(){root.removeEventListener('input',mark,true);root.removeEventListener('change',mark,true);root.removeEventListener('close',closed,true);root.removeEventListener(VIEW_UNSAVED,changedSoon);root.removeEventListener(VIEW_KEEPS,changedSoon);},
  };
}

/**
 * The browser build: while something is unsaved, leaving the page asks first. Browsers show only their own box, with
 * no text of ours and no Save button. In the Retis Terminal app (retisHost) the app asks instead, with Save.
 */
export function guardLeaving(work,{host=null,skip=()=>false}={}){
  const leaving=event=>{if(host||skip()||!work.items().length)return;event.preventDefault();event.returnValue='';};
  addEventListener('beforeunload',leaving);
  return ()=>removeEventListener('beforeunload',leaving);
}
