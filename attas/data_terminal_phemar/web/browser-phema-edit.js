import {api,esc,browserState,applyBrowserPhemaEdit,searchPulses,loadPulses} from './connected.js';
import {ui as html,label,attribute,applyUI,setUIText,message,currentLocale} from './i18n.js';
import {entryToPhema} from './phema-transfer.js';
import {editableCopy,compatibleDisplays,updateDisplay,deleteComponent,updateTabs,browserSettings,keptSettings} from './browser-phema-model.js';
import {setTemplatePosition,setGridSnapping,addPulseTemplate} from './layout-composition.js';
import {layoutScope,templateStyle,TEMPLATE_LABELS} from './layout-presentation.js';
import {openPhemaEditor} from './phema-editor.js';
import {undoToast} from './ai-commands.js';
import {uiBundle,resolveUIMessage} from './phema-i18n.js';

let controls,removal;const busy=new Set();let gesture;
const working=b=>b.customLayout||browserState(b).entry;
export const phemaEditGesture=b=>gesture?.b===b;
// One source per schema: the Phema's default sources (the ▣ Phema content dialog) and whether blocks show their sources.
function sourceTools(b){
 const defaults=b.panelSources?.[':phema'];if(!defaults?.schemas?.length)return '';
 return html`<button type="button" data-content-settings="${esc(b.id)}/">${label('Default sources…')}</button><label><input type="checkbox" data-source-display="${esc(b.id)}" ${defaults.showSource?'checked':''}>${label('Show source on blocks')}</label>`;
}
export function phemaEditToolbar(b){return b.editMode?html`<div class="phema-edit-toolbar" data-phema-browser="${esc(b.id)}"><strong>Phema Edit</strong><button data-phema-action="add">＋ ${label('Data block')}</button><button data-phema-action="media">＋ ${label('Media / Phema')}</button><label><input type="checkbox" data-phema-snap ${b.design.layout.snapToGrid!==false?'checked':''}>${label('Snap to grid')}</label>${sourceTools(b)}<button data-phema-action="save">${label('Save Phema')}</button><span role="status" data-edit-feedback></span></div>`:'';}
function errorDialog(b,error){const dialog=document.createElement('dialog');dialog.className='phema-edit-dialog';dialog.dataset.uiLocale=b.uiLanguage||'';dialog.innerHTML=html`<p role="alert">${label(error.message)}</p><button data-close>${label('Close')}</button>`;document.body.append(dialog);applyUI(dialog);dialog.showModal();dialog.querySelector('[data-close]').onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();}
export function togglePhemaEdit(b){
 if(!b.editMode&&browserState(b).sourceMode==='snapshot'){errorDialog(b,new Error('Switch to parameter mode before editing a Phema.'));return;}
 b.editMode=!b.editMode;controls.render(b);
}
async function apply(b,next,settings){
 if(busy.has(b.id))throw new Error('An edit is being saved. Try again shortly.');
 busy.add(b.id);try{await applyBrowserPhemaEdit(b,editableCopy(next),settings);endUndo(b);controls.render(b);}finally{busy.delete(b.id);}
}
// A block's × removes it at once, with Undo for 60 s (the 設定 block's × sits just under the
// window's own ×). Undo puts back the Phema as it was and what the removal dropped from the window's settings (the
// block's sources, field mapping, refresh and values), keeping anything set since. Another edit of the page ends it.
const RESTORED=['fieldBindings','refreshOverrides','contentOverrides','instrumentOverrides','parameterValues'];
function endUndo(b){if(removal?.b!==b)return;removal.card?.remove();removal=null;}
export async function removeBlock(b,id,run=apply){
 const before=working(b),title=before.design.layout.children.find(n=>n.id===id)?.title,saved=browserSettings(b);
 // The block goes at once, with a note while the page saves; it comes back if the save fails (#1142).
 const section=[...document.querySelectorAll('[data-phema-handles]')].find(n=>n.dataset.phemaHandles===id&&n.dataset.phemaBrowser===b.id)?.closest('[data-panel-id]');
 if(section)section.hidden=true;feedback(b,'Removing {0}…',message(title||'Block'));
 try{await run(b,deleteComponent(before,id));}catch(error){if(section?.isConnected)section.hidden=false;feedback(b);throw error;}
 feedback(b);
 const offer={b};
 undoToast({text:label('Removed {0}.',message(title||'Block')),onUndo:async()=>{
  if(removal!==offer||controls?.find(b.id)!==b)return;removal=null;
  const now=browserSettings(b);
  try{await run(b,before,Object.fromEntries(RESTORED.map(k=>[k,{...saved[k],...now[k]}])));}catch(error){errorDialog(b,error);}
 }},{label,html});
 // The window's language, and the Phema's own words for the block's title.
 offer.card=document.querySelector('[data-ai-undo]');
 if(offer.card){offer.card.dataset.uiLocale=b.uiLanguage||'';offer.card.dataset.phemaUi=JSON.stringify(uiBundle(before)||{});applyUI(offer.card);}
 removal=offer;
}
function dialog(b,title,content,action='Apply'){
 const node=document.createElement('dialog');node.className='phema-edit-dialog';node.dataset.uiLocale=b.uiLanguage||'';
 node.innerHTML=html`<form><header><strong>${label(title)}</strong><button type="button" data-close aria-label="Close">×</button></header><div class="phema-edit-body">${content}<p role="status" data-feedback></p></div><footer><button type="button" data-close>${label('Cancel')}</button><button class="button primary" type="submit">${label(action)}</button></footer></form>`;
 document.body.append(node);applyUI(node);node.showModal();node.querySelectorAll('[data-close]').forEach(n=>n.onclick=()=>node.close());node.onclose=()=>node.remove();return node;
}
function submit(node,callback){node.querySelector('form').onsubmit=async event=>{event.preventDefault();const button=node.querySelector('[type=submit]'),status=node.querySelector('[data-feedback]');button.disabled=true;status.style.color='var(--muted)';setUIText(status,'Applying changes…');applyUI(node);try{await callback(event.target.elements);node.close();}catch(error){status.style.color='var(--red)';setUIText(status,error.message);applyUI(node);}finally{button.disabled=false;}};}
function configure(b,id){
 const entry=working(b),n=entry.design.layout.children.find(n=>n.id===id)||entry.design.layout.tabbedView;
 if(!n)return;
 if(n.referenceId||n.componentId||n.media||n.type==='phemar'){openPhemaEditor(entry,next=>apply(b,next),id,{uiLanguage:b.uiLanguage});return;}
 const choices=compatibleDisplays(entry,n),req=entry.design.dataRequirements.find(r=>r.id===n.requirementId);
 const d=dialog(b,'Edit component',html`<div class="phema-edit-fields">${n===entry.design.layout.tabbedView?html`<label>${label('Tab names, one per line')}<textarea name="tabs" rows="${n.tabs.length}" required>${esc(n.tabs.map(tab=>tab.title).join('\n'))}</textarea></label>`:html`<label>${label('Title')}<input name="title" maxlength="80" value="${esc(n.title)}" required></label>`}${n.template?html`<label>${label('Display template')}<select name="template">${[...new Set([n.template,...choices])].map(k=>html`<option value="${esc(k)}" ${k===n.template?'selected':''}>${label(TEMPLATE_LABELS[k]||k)}</option>`).join('')}</select></label>`:''}${entry.design.layout.tabbedView&&n.id!==entry.design.layout.tabbedView.id?html`<label>${label('Layout tab')}<select name="tab"><option value="">${label('Top level')}</option>${entry.design.layout.tabbedView.tabs.map(tab=>html`<option value="${esc(tab.id)}" ${n.tabId===tab.id?'selected':''}>${label(tab.title)}</option>`).join('')}</select></label>`:''}${Object.entries(n.position).map(([key,v])=>html`<label>${label(({column:'Column',row:'Row',columnSpan:'Width',rowSpan:'Height'})[key])}<input name="${key}" type="number" min="1" max="${key==='row'?24:key==='rowSpan'?6:12}" step="any" value="${v}" required></label>`).join('')}</div>${req?html`<details><summary>${label('Block schema')}</summary><code>${esc(req.schema||req.modelRef?.id||'')}</code><p>${esc(req.fields.join(', '))}</p></details>`:''}`);
 submit(d,async f=>{
  const p=Object.fromEntries(Object.keys(n.position).map(k=>[k,Number(f[k].value)]));
  if(n.id===entry.design.layout.tabbedView?.id){await apply(b,updateTabs(entry,p,f.tabs.value.split('\n')));}
  else await apply(b,updateDisplay(entry,id,{title:f.title.value,template:f.template?.value,tabId:f.tab?.value,position:p}));
 });
}
async function addData(b){
 // A search as the person types (summaries of at most 50 publishers), then the chosen pulse's record read by its id
 // (AGENTS.md, Plaza directory search): never every agent's pulses.
 const d=dialog(b,'Add data block',html`<label>${label('Search pulses')}<input name="search" type="search" autocomplete="off"></label><p class="panel-note" data-pulse-search role="status"></p><div class="phema-edit-fields"><label>${label('Pulse')}<select name="pulse" required></select></label><label>${label('Display template')}<select name="template" required></select></label></div>`),f=d.querySelector('form').elements,note=d.querySelector('[data-pulse-search]');
 const displays=p=>(p?.templates||[]).filter(k=>!['discussion','pulse-chat'].includes(k));
 let searched=0,chosen=0,timer;
 const templates=async()=>{
  const id=f.pulse.value,mine=++chosen;delete note.dataset.error;f.template.innerHTML='';if(!id)return;
  let pulse;try{[pulse]=await loadPulses([id]);}catch(error){if(mine===chosen){note.dataset.error='';note.textContent=error.message;}return;}
  if(mine!==chosen||!d.isConnected)return;
  f.template.innerHTML=displays(pulse).map(k=>html`<option value="${esc(k)}">${label(TEMPLATE_LABELS[k]||k)}</option>`).join('');
  if(!pulse)setUIText(note,'This pulse could not be read from Plaza. Search again.');else if(!displays(pulse).length)setUIText(note,'This pulse offers no display for a data block.');
  applyUI(d);
 };
 const search=async()=>{
  const text=f.search.value.trim(),mine=++searched;chosen++;delete note.dataset.error;
  if(!text){f.pulse.innerHTML='';f.template.innerHTML='';setUIText(note,'Type a pulse or publisher name to search Plaza.');applyUI(d);return;}
  const started=Date.now(),tick=()=>{setUIText(note,'Searching… {0} s',Math.floor((Date.now()-started)/1000));applyUI(d);};tick();const waiting=setInterval(tick,1000);
  try{
   const result=await searchPulses(text);if(mine!==searched||!d.isConnected)return;
   const publisher=id=>result.publishers.find(p=>p.id===id)?.name||id;
   f.pulse.innerHTML=result.pulses.map(p=>html`<option value="${esc(p.id)}">${esc(p.name)} · ${esc(publisher(p.publisherId))}</option>`).join('');
   if(!result.pulses.length)setUIText(note,'No pulses match this search.');
   else if(result.truncated)setUIText(note,'More publishers matched than one search shows; narrow your search.');
   else setUIText(note,'{0} matching pulses',result.pulses.length);
   applyUI(d);await templates();
  }catch(error){if(mine===searched){note.dataset.error='';note.textContent=error.message;}}
  finally{clearInterval(waiting);}
 };
 f.search.oninput=()=>{clearTimeout(timer);timer=setTimeout(search,300);};f.pulse.onchange=templates;search();
 submit(d,async()=>{const [pulse]=await loadPulses([f.pulse.value]);if(!pulse)throw new Error('This pulse could not be read from Plaza. Search again.');const entry=working(b),next=addPulseTemplate(entry,pulse.id,f.template.value);if(JSON.stringify(next)===JSON.stringify(entry))throw new Error('No free canvas space.');await apply(b,next);});
}
// Save Phema keeps the page in this Terminal under a name, with the sources and values chosen for it: a new copy, or over
// one saved here before. Change layout, New Data Browser and My Files open it.
const reading=new Set();
function feedback(b,key,...args){const node=[...document.querySelectorAll('.phema-edit-toolbar')].find(n=>n.dataset.phemaBrowser===b.id)?.querySelector('[data-edit-feedback]');if(!node)return;if(key)setUIText(node,key,...args);else node.textContent='';applyUI(node);}
async function savePhema(b){
 if(reading.has(b.id))return;reading.add(b.id);
 // Only the copies saved from Phema Edit are read (#1142), so the dialog doesn't wait on this computer's programs; the
 // seconds show beside the button while it reads.
 const started=Date.now(),tick=()=>feedback(b,'Preparing to save… {0} s',Math.floor((Date.now()-started)/1000));tick();const waiting=setInterval(tick,1000);let listed;
 try{listed=await api('/api/kept-phemas?kind=edited');}finally{clearInterval(waiting);reading.delete(b.id);feedback(b);}
 const mine=(listed?.phemas||[]).filter(r=>r.source?.kind==='edited'),entry=working(b);
 const own=mine.find(r=>r.source.key===b.selectionKey),name=own?.name||resolveUIMessage([uiBundle(entry)],b.uiLanguage||currentLocale(),entry.name);
 const d=dialog(b,'Save Phema',html`<div class="phema-edit-fields"><label>${label('Name')}<input name="name" value="${esc(name)}" maxlength="80" required></label>${mine.length?html`<label>${label('Save as')}<select name="record"><option value="">${label('New copy')}</option>${mine.map(r=>html`<option value="${esc(r.id)}" ${r===own?'selected':''}>${label('Replace {0}',r.name)}</option>`).join('')}</select></label>`:''}</div><small>${label('Kept in this Terminal for your account, with the sources and values you chose. Open it with Change layout.')}</small>`,'Save'),f=d.querySelector('form').elements;
 if(f.record)f.record.onchange=()=>{const row=mine.find(r=>r.id===f.record.value);if(row)f.name.value=row.name;};
 submit(d,async()=>{
  const row=mine.find(r=>r.id===f.record?.value),next=editableCopy(working(b));
  next.name=f.name.value.trim();if(!next.name)throw new Error('Enter a Phema name.');next.design.title=next.name;
  if(!row)next.id='custom-browser-'+crypto.randomUUID();
  const kept=await api('/api/kept-phemas',{method:'POST',body:{phema:entryToPhema(next),name:next.name,settings:keptSettings(b),...(row?{replaces:{id:row.id,revision:row.source.revision}}:{})}});
  // The window becomes the saved copy, with its name, title and id, and its views remount on it (#1142).
  await apply(b,next);
  b.selectionKey=kept.source.key;
  feedback(b,'Saved in this Terminal');
 });
}
export function mountPhemaEdit(root,b){
 if(!root)return;const layout=root.matches('.browser-layout')?root:root.querySelector('.browser-layout');if(!layout)return;
 layout.classList.toggle('phema-editing',!!b.editMode);if(!b.editMode){layout.querySelectorAll('[data-phema-handles]').forEach(n=>n.remove());return;}
 const entry=working(b);if(!entry)return;
 for(const section of layout.querySelectorAll('[data-panel-id]')){
  if(section.closest('.nested-phema-layout'))continue;
  const id=section.dataset.panelId,node=entry.design.layout.children.find(n=>n.id===id)|| (entry.design.layout.tabbedView?.id===id?entry.design.layout.tabbedView:null);if(!node||section.querySelector(':scope > [data-phema-handles]'))continue;
  const bar=document.createElement('div');bar.dataset.phemaHandles=id;bar.dataset.phemaBrowser=b.id;bar.className='phema-edit-handles';
  bar.innerHTML=html`<button data-phema-drag="${esc(id)}" ${attribute('aria-label','Move component {0}',node.title||'Tabbed view')} title="Drag to move. Arrow keys to move; Shift + arrows to resize.">⠿</button><button data-phema-config="${esc(id)}" ${attribute('aria-label','Edit component {0}',node.title||'Tabbed view')}>⚙</button>${node.requirementId?html`<button data-block-mapping="${esc(b.id+'/'+id)}" title="Sources & field mapping" aria-label="Sources & field mapping">☷</button>`:''}${node!==entry.design.layout.tabbedView?html`<button data-phema-remove="${esc(id)}" ${attribute('aria-label','Remove component {0}',node.title)}>×</button>`:''}<button data-phema-resize="${esc(id)}" ${attribute('aria-label','Resize component {0}',node.title||'Tabbed view')}>◢</button>`;
  section.append(bar);
 }
 applyUI(root);
}
export function installPhemaEdit(options){
 controls=options;
 document.addEventListener('click',async event=>{
  const btn=event.target.closest('[data-phema-action],[data-phema-config],[data-phema-remove]');if(!btn)return;
  const b=controls.find(btn.closest('[data-phema-browser]').dataset.phemaBrowser);if(!b)return;event.preventDefault();
  try{if(btn.dataset.phemaConfig)configure(b,btn.dataset.phemaConfig);else if(btn.dataset.phemaRemove)await removeBlock(b,btn.dataset.phemaRemove);else if(btn.dataset.phemaAction==='add')await addData(b);else if(btn.dataset.phemaAction==='media')openPhemaEditor(working(b),next=>apply(b,next),'',{uiLanguage:b.uiLanguage});else if(btn.dataset.phemaAction==='save')await savePhema(b);}catch(error){errorDialog(b,error);}
 });
 document.addEventListener('change',async event=>{if(!event.target.matches('[data-phema-snap]'))return;const b=controls.find(event.target.closest('[data-phema-browser]').dataset.phemaBrowser);try{await apply(b,setGridSnapping(working(b),event.target.checked));}catch(error){errorDialog(b,error);controls.render(b);}});
 document.addEventListener('pointerdown',event=>{
  const btn=event.target.closest('[data-phema-drag],[data-phema-resize]');if(!btn||event.button!==0)return;
  const b=controls.find(btn.closest('[data-phema-browser]').dataset.phemaBrowser),id=btn.dataset.phemaDrag||btn.dataset.phemaResize,entry=working(b),node=entry.design.layout.children.find(n=>n.id===id)||entry.design.layout.tabbedView;
  const tile=btn.closest('[data-panel-id]'),canvas=tile.parentElement,box=tile.getBoundingClientRect(),style=getComputedStyle(canvas),gapX=parseFloat(style.columnGap)||0,gapY=parseFloat(style.rowGap)||0;
  gesture={b,id,entry,tile,btn,startX:event.clientX,startY:event.clientY,position:{...node.position},dx:(box.width+gapX)/node.position.columnSpan,dy:(box.height+gapY)/node.position.rowSpan,resize:!!btn.dataset.phemaResize,scope:node.tabId?layoutScope(entry.design.layout,node.tabId):layoutScope(entry.design.layout)};
  event.preventDefault();event.stopPropagation();btn.setPointerCapture(event.pointerId);
 },true);
 document.addEventListener('pointermove',event=>{if(!gesture)return;const g=gesture,snap=g.entry.design.layout.snapToGrid!==false,round=v=>snap?Math.round(v):Number(v.toFixed(2));let p={...g.position};
  if(g.resize){p.columnSpan=Math.max(1,Math.min(13-p.column,round(p.columnSpan+(event.clientX-g.startX)/g.dx)));p.rowSpan=Math.max(1,Math.min(6,25-p.row,round(p.rowSpan+(event.clientY-g.startY)/g.dy)));}
  else{p.column=Math.max(1,Math.min(13-p.columnSpan,round(p.column+(event.clientX-g.startX)/g.dx)));p.row=Math.max(1,Math.min(25-p.rowSpan,round(p.row+(event.clientY-g.startY)/g.dy)));}
  const next=setTemplatePosition(g.entry,g.id,p),candidate=next.design.layout.children.find(n=>n.id===g.id)||next.design.layout.tabbedView;g.next=next;g.tile.style.cssText=templateStyle(candidate,g.scope);
 });
 async function finish(event,cancel=false){if(!gesture)return;const g=gesture;gesture=null;
  // A move while the last edit is still saving puts the block back and says so beside the toolbar, with no dialog (#1142).
  if(!cancel&&busy.has(g.b.id)&&g.next&&JSON.stringify(g.next)!==JSON.stringify(g.entry)){controls.render(g.b);feedback(g.b,'An edit is being saved. Try again shortly.');return;}
  try{if(!cancel&&g.next&&JSON.stringify(g.next)!==JSON.stringify(g.entry))await apply(g.b,g.next);else controls.render(g.b);}catch(error){controls.render(g.b);errorDialog(g.b,error);}}
 document.addEventListener('pointerup',event=>finish(event));document.addEventListener('pointercancel',event=>finish(event,true));
 document.addEventListener('keydown',async event=>{const btn=event.target.closest('[data-phema-drag],[data-phema-resize]');if(!btn||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;event.preventDefault();event.stopPropagation();const b=controls.find(btn.closest('[data-phema-browser]').dataset.phemaBrowser),entry=working(b),id=btn.dataset.phemaDrag||btn.dataset.phemaResize,node=entry.design.layout.children.find(n=>n.id===id)||entry.design.layout.tabbedView,p={...node.position};const resize=event.shiftKey||!!btn.dataset.phemaResize,key=['ArrowLeft','ArrowRight'].includes(event.key)?resize?'columnSpan':'column':resize?'rowSpan':'row';p[key]+= ['ArrowRight','ArrowDown'].includes(event.key)?1:-1;
  // A press while the last edit saves is left out, and a place that is taken is said, each beside the toolbar (#1142).
  if(busy.has(b.id)){feedback(b,'An edit is being saved. Try again shortly.');return;}
  const next=setTemplatePosition(entry,id,p);if(next===entry){feedback(b,'Component overlaps another block or is outside the grid.');return;}
  try{await apply(b,next);document.querySelector('[data-phema-browser="'+b.id+'"] [data-phema-'+(btn.dataset.phemaResize?'resize':'drag')+'="'+id+'"]')?.focus();}catch(error){errorDialog(b,error);}});
}
