/* Local Chat's Memory page (記憶; release 0.3 #5, Alvin, 2026-12-22, "Approve the note",
   docs/plans/release-0.3-5-memory.md): what the person told Local Chat about themselves, kept for them alone on the
   computer that serves it. A list beside the chosen fact (phemacast's list-detail kit): filter, sort, New memory as a row
   of the list with its form in the detail, edit, and Undo learning for a learned one and delete, each after a confirm
   (#1160: Undo here took a fact away at once, where Delete asked first). Above the list, the
   person's two switches (memory on, shared with AI apps) and Forget everything after a confirm.
   A fact's kind and text are the page's own fields (AGENTS.md, the Local Chat exception): an AI app reaches them through
   `add_memory`, and reads the list through `find_memory` and `open_memory` only while the person shares their memory
   with AI apps. Deleting, Undo, Forget everything and the switches are never declared.
   Release 0.3 #10: Import from another app (import.js) opens in this tab's place, at the computer itself only. A long
   note brought in shows its title; its text is read when it is chosen, and the same field changes it. */
(()=>{
'use strict';
const NEW='new';

function mount(box,ctx){
 const {kit,t,say,el,btn,call,run,note,when,bridge}=ctx;
 const f=(s,...a)=>kit.format(t(s),...a);
 let info=null,drafting=false,confirm=null,disposed=false;
 const page=el('div','lc-fill lc-page'),importBox=el('div','lc-fill');importBox.hidden=true;
 const bar=el('div','lc-admin-bar'),hint=el('p','lc-status'),body=el('div','lc-fill');
 page.append(bar,hint,body);box.replaceChildren(page,importBox);
 let importing=null,imports=false;
 const zh=()=>String(ctx.locale()).startsWith('zh');
 const kinds=()=>info?.kinds||[];
 const kindName=id=>{const k=kinds().find(k=>k.id===id);return k?(zh()?k.names['zh-Hant']:k.names.en)||id:id;};
 const iso=at=>at?new Date(at*1000).toISOString():'';
 const origin=m=>m.origin==='learned'?(m.title?f('Learned from {0}',m.title):t('Learned')):m.origin==='imported'?
  f('Brought from {0}',m.source||''):t('Typed by you');
 // A choice's call: its buttons wait, with the seconds beside them, until Local LLM has answered (as on the admin page).
 const gone=new WeakSet();
 const drawn=buttons=>()=>{for(const b of buttons)gone.add(b);};
 const stepsOf=node=>[...node.querySelectorAll('button')];
 async function pending(buttons,place,fn){
  const line=kit.waitingLine(place,t('Waiting for Local LLM… {0} s'),ctx.locale());
  for(const b of buttons)b.disabled=true;
  try{return await fn();}finally{line.stop();for(const b of buttons)if(!gone.has(b))b.disabled=false;}
 }

 // ---- the list of facts, newest first, with New memory as its first row while it is drafted -------------------------
 const list=kit.mountListDetail(body,{locale:ctx.locale(),kept:bridge.kept,name:'memory',label:t('Memory'),filter:t('Search memory'),
  columns:[{key:'text',label:t('Memory'),value:m=>m.draft?t('New memory'):m.text},
   {key:'updated',label:t('Changed'),sort:'time',below:true,value:m=>iso(m.updated),text:m=>m.draft?'':[kindName(m.kind),...(m.long?[t('Long note')]:[]),when(m.updated)].join(' · ')}],
  key:m=>m.draft?NEW:m.id,itemName:m=>m.draft?t('New memory'):m.text,search:m=>m.draft?'':m.text+' '+kindName(m.kind),
  sort:{key:'updated',descending:true},redraw:'choice',empty:t('Nothing is remembered yet.'),load:m=>m.long?call('llm_chat_memory',{action:'read',id:m.id}):null,waiting:t('Loading… {0} s'),
  detail:(m,pane,more)=>drawFact(m,pane,more?.data)});
 const newFact=btn('New memory','',()=>{drafting=true;list.update(rows());list.select(NEW);});
 list.panes.extra.append(newFact);
 const rows=()=>{
  const facts=(info?.facts||[]).slice();
  return drafting?[{draft:true,kind:kinds()[0]?.id||'note',text:'',updated:Date.now()/1000+86400},...facts]:facts;
 };
 function drawFact(m,pane,read){
  const detail=el('div','lc-detail');
  detail.append(el('h3',null,m.draft?t('New memory'):m.long?m.text:kindName(m.kind)));
  // The kind, as buttons (the page's choices are buttons), and the text, the page's own field.
  let kind=m.kind;
  const kindBox=el('div','lc-field-group'),kindSteps=el('div','lc-steps');
  const drawKinds=()=>kindSteps.replaceChildren(...kinds().map(k=>{const b=btn('',k.id===kind?'lc-on':'',()=>{kind=k.id;drawKinds();});
   b.textContent=kindName(k.id);return b;}));
  drawKinds();kindBox.append(el('span','lc-label',t('Kind')),kindSteps);
  const textBox=el('label','lc-field-group'),text=el('textarea','lc-input');
  text.rows=m.long?14:3;text.maxLength=m.long?4000:200;text.value=m.long?read?.text||'':m.text||'';text.setAttribute('aria-label',t('What to remember'));
  textBox.append(el('span','lc-label',t('What to remember')),text);
  detail.append(kindBox,textBox);
  if(m.long)detail.append(el('p','lc-status',t('A long note is told to the model by its title; a model that can use tools reads its text when it needs it.')));
  if(!m.draft){
   const about=el('div','lc-field-group');
   about.append(el('span','lc-label',t('Where it came from')),el('span',null,origin(m)));
   const changed=el('div','lc-field-group');
   changed.append(el('span','lc-label',t('Changed')),el('span',null,when(m.updated)));
   detail.append(about,changed);
   if(m.replaced)detail.append(el('p','lc-status',t('Undo learning brings back what it replaced.')));
  }
  const steps=el('div','lc-steps');
  steps.append(btn('Save','lc-primary',()=>run(()=>pending(stepsOf(steps),detail,()=>save(m,kind,text.value)))));
  if(m.draft)steps.append(btn('Cancel','lc-ghost',()=>{drafting=false;list.update(rows());}));
  else{
   // Undo here removes the fact, or brings back what it replaced, for good: it asks first, as Delete does, with its
   // question after the buttons as Delete's is (#1160).
   const undoing=m.origin==='learned'&&confirm==='undo:'+m.id;
   if(m.origin==='learned'&&!undoing)steps.append(btn('Undo learning','',()=>{confirm='undo:'+m.id;list.redraw();}));
   if(confirm===m.id){
    const row=el('div','lc-confirm');
    row.append(el('span',null,t('Delete this memory?')),btn('Delete','lc-danger',()=>run(()=>pending(stepsOf(row),detail,async()=>{
     confirm=null;await change({action:'delete',id:m.id});note(t('Deleted'));}))),btn('Cancel','',()=>{confirm=null;list.redraw();}));
    steps.append(row);
   }else steps.append(btn('Delete','lc-danger',()=>{confirm=m.id;list.redraw();}));
   if(undoing){
    const row=el('div','lc-confirm');
    row.append(el('span',null,t(m.replaced?'Undo what Local Chat learned? What it replaced comes back, and this is not learned again.'
     :'Undo what Local Chat learned? It is removed, and not learned again.')),
     btn('Undo learning','lc-danger',()=>run(()=>pending(stepsOf(row),detail,async()=>{
      confirm=null;await change({action:'undo',id:m.id});note(t('Undone'));}))),btn('Cancel','',()=>{confirm=null;list.redraw();}));
    steps.append(row);
   }
  }
  detail.append(steps);
  pane.replaceChildren(detail);
  return drawn(stepsOf(steps));
 }
 async function save(m,kind,text){
  const got=await call('llm_chat_memory',m.draft?{action:'add',kind,text}:{action:'edit',id:m.id,kind,text});
  drafting=false;took(got);if(got.added)list.select(got.added);
  note(t('Saved'));
  return got;
 }
 async function change(parameters){const got=await call('llm_chat_memory',parameters);took(got);return got;}

 // ---- the person's switches, and Forget everything -----------------------------------------------------------------
 let forgetting=false;
 function drawBar(){
  if(disposed)return;
  const on=!!info?.on,share=!!info?.share,allowed=info?.allowed!==false;
  const turn=btn(on?'Turn memory off':'Turn memory on',on?'':'lc-primary',()=>run(()=>pending(stepsOf(bar),hint,()=>change({action:'switch',on:!on}))));
  turn.disabled=!on&&!allowed;
  const shareButton=btn(share?'Stop sharing with AI apps':'Share with AI apps','',()=>run(()=>pending(stepsOf(bar),hint,()=>change({action:'switch',share:!share}))));
  const parts=[turn,shareButton,...(imports&&globalThis.phemacastLocalChatImport?[btn('Import from another app','',()=>openImport())]:[]),el('span','lc-spacer')];
  if(forgetting){
   const row=el('span','lc-confirm');
   row.append(el('span',null,t('Forget everything Local Chat remembers about you? This cannot be undone.')),
    btn('Forget everything','lc-danger',()=>run(()=>pending(stepsOf(bar),hint,async()=>{forgetting=false;await change({action:'forget',confirm:true});note(t('Forgotten'));}))),
    btn('Cancel','',()=>{forgetting=false;drawBar();}));
   parts.push(row);
  }else{const forget=btn('Forget everything','lc-danger',()=>{forgetting=true;drawBar();});forget.disabled=!(info?.facts||[]).length;parts.push(forget);}
  bar.replaceChildren(...parts);
  hint.textContent=!allowed?t('The administrator has turned memory off here. What is kept stays until you delete it.')
   :on?f(share?'On: kept on this computer for you alone, and given to AI apps you allow. {0} of {1} kept.'
     :'On: kept on this computer for you alone; AI apps do not get it. {0} of {1} kept.',(info?.facts||[]).filter(m=>!m.long).length,info?.most||200)
   :t('Off: Local Chat learns nothing about you and tells the model nothing it kept.');
 }
 function took(got){
  if(disposed||!got)return;
  info=got;if('imports' in got)imports=got.imports===true;
  list.update(rows());drawBar();ctx.changed?.(info);
 }
 // ---- Import from another app, in this page's place (made each time it opens, so nothing it read stays) ------------
 function openImport(){
  closeImport();page.hidden=true;importBox.hidden=false;
  importing=globalThis.phemacastLocalChatImport.mount(importBox,{...ctx,took,kinds,kindName,close:closeImport});
 }
 function closeImport(){
  importing?.dispose();importing=null;importBox.replaceChildren();importBox.hidden=true;page.hidden=false;
 }
 async function load(){
  const stop=list.wait(t('Loading… {0} s'));
  try{took(await call('llm_chat_memory',{}));}finally{stop();}
  return info;
 }

 // ---- what an AI app may do here: add a fact; find and open them only while the person shares their memory, as Local
 // LLM says now (another page may have changed it) -----------------------------------------------------------------
 const shared=()=>{if(!info?.on||!info?.share)throw Error(t('The person does not share their memory with AI apps.'));};
 const gated=actions=>actions&&typeof actions.handle==='function'?{handle:(name,fn)=>actions.handle(name,async input=>{
  await load();shared();ctx.show?.();closeImport();return fn(input);})}:null;
 list.handleActions(gated(bridge.actions),{find:'find_memory',open:'open_memory'});
 try{bridge.actions?.handle?.('add_memory',input=>run(async()=>{
  ctx.show?.();closeImport();if(!info)await load();
  const kind=String(input?.kind||'note'),known=kinds().find(k=>k.id===kind||k.names.en===kind||k.names['zh-Hant']===kind);
  if(!known)throw Error(say('Choose one of the kinds.')+' '+kinds().map(k=>k.id).join(', '));
  const got=await save({draft:true},known.id,String(input?.text||''));
  const added=(got.facts||[]).find(m=>m.id===got.added);
  return {kind:known.id,text:added?.text||'',kept:(got.facts||[]).length};
 },true));}catch{}

 return {
  load,
  info:()=>info,
  took,
  relabel(){drawBar();list.update(rows());importing?.relabel();},
  // Shown again, it reads again: another page may have changed it.
  shown(on){if(on)run(()=>load());},
  dispose(){closeImport();disposed=true;list.dispose();},
 };
}
globalThis.phemacastLocalChatMemory=Object.freeze({mount});
})();
