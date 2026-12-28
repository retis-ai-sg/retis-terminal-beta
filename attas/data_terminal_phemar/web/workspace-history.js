// Workspace history (workspace_history.py): Terminal settings choose how many ten-minute, daily, weekly and monthly
// versions a window keeps, on top of every minute for the last 10 minutes and every hour for the last 24 hours.
// After each save the page takes a small picture of the window area for that version, which the history list shows.
import {ui as html,label,t,currentLocale} from './i18n.js';
import {keep} from './ai-capture.js';
import {toJpeg} from './preview-raster.js';
import {eachFramePicture} from './workspace-previews.js';

export const TIERS=[['tenMinute','Ten-minute versions'],['daily','Daily versions'],['weekly','Weekly versions'],['monthly','Monthly versions']];
export const DEFAULTS={tenMinute:6,daily:7,weekly:4,monthly:6};
// A picture is at most 480 × 300 (the Terminal takes up to 640 × 400), taken once the window has been quiet a moment.
export const PICTURE_WIDTH=480,PICTURE_HEIGHT=300,QUIET_MS=4000;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function historyCounts(value){
 const counts={...DEFAULTS};
 for(const [name] of TIERS)if(Number.isInteger(value?.[name])&&value[name]>=0&&value[name]<=999)counts[name]=value[name];
 return counts;
}

/** The Terminal settings section: four counts, the two fixed rules said once. */
export function workspaceHistorySettingsHTML(value){
 const counts=historyCounts(value);
 return html`<h3>Workspace history</h3><form data-connected-form="workspace-history" class="workspace-history-settings"><div class="market-color-fields">${TIERS.map(([name,text])=>html`<label>${label(text)}<input type="number" name="${name}" min="0" max="999" step="1" required value="${counts[name]}"></label>`).join('')}</div><p class="muted">${label('Every minute for the last 10 minutes and every hour for the last 24 hours are always kept.')}</p><button class="button" type="submit">Save workspace history</button></form>`;
}

export function workspaceHistoryValues(values){
 return Object.fromEntries(TIERS.map(([name])=>[name,Number(values[name])]));
}

// To the second, as two versions can be saved in one minute. The year shows only for versions from
// another year.
const when=stamp=>{const date=new Date(stamp*1000);return date.toLocaleString(currentLocale(),{...(date.getFullYear()!==new Date().getFullYear()?{year:'numeric'}:{}),month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});};

// The workspace's name and page count recorded when the version was saved (workspace_history.py); versions saved before
// it recorded them show neither.
function aboutHTML(entry){
 const name=typeof entry.workspace==='string'&&entry.workspace.trim()?entry.workspace:'',pages=Number.isInteger(entry.pages)&&entry.pages>=0?entry.pages:null;
 if(!name&&pages===null)return '';
 return html`<div class="workspace-history-about">${name?html`<b title="${esc(name)}" data-history-workspace>${esc(name)}</b>`:''}${pages===null?'':html`<span data-history-pages>${pages===1?label('1 page'):label('{0} pages',pages)}</span>`}</div>`;
}

function entryHTML(entry,current){
 return html`<li class="workspace-history-entry" data-history-revision="${entry.revision}"><figure class="workspace-history-picture" ${entry.picture?'data-history-picture':''}>${entry.picture?'':html`<span>${label('No picture')}</span>`}</figure>${aboutHTML(entry)}<div class="workspace-history-meta"><time>${esc(when(entry.updatedAt))}</time>${current?html`<strong>${label('Current')}</strong>`:html`<button type="button" class="button" data-restore-revision="${entry.revision}">${label('Restore revision')}</button>`}</div></li>`;
}

// Restoring a version asks first (#1187), then reloads; once reloaded, 復原 puts back the version it replaced (Alvin's
// choice (b), 2026-12-27). The replaced version's number goes across the reload in a one-time note in this window's
// session storage: discardable UI state, read and removed once, ignored after RESTORE_NOTE_MS.
export const RESTORE_NOTE='restore-undo',RESTORE_NOTE_MS=120000;
// The default workspace keeps its English name as saved and shows it in the window's language (app.js workspaceName).
const workspaceName=name=>name==='Research desk'?t(name):name;

/** The question before a version replaces the workspace: its name, when it was saved and its pages, where it recorded them. */
function confirmHTML(entry,current){
 const name=workspaceName([entry.workspace,current?.workspace].find(n=>typeof n==='string'&&n.trim())||t('Workspace'));
 const pages=Number.isInteger(entry.pages)&&entry.pages>=0?entry.pages:null;
 const question=pages===null?label('Restore “{0}” to its version of {1}? The current version stays in the history.',name,when(entry.updatedAt)):
  label('Restore “{0}” to its version of {1} ({2} pages)? The current version stays in the history.',name,when(entry.updatedAt),String(pages));
 return html`<div class="workspace-history-confirm" role="group" data-restore-question="${entry.revision}"><p>${question}</p><div><button type="button" class="button" data-restore-cancel>${label('Cancel')}</button><button type="button" class="button primary" data-restore-confirm="${entry.revision}">${label('Restore revision')}</button></div></div>`;
}

/** The Workspace history dialog: the current version and each kept version with its picture, newest first. `storage`
 * (this window's session storage, scoped as app.js scopes it) carries the note that offers 復原 after the reload. */
export async function openWorkspaceHistory({api,persist,storage=null,reload=()=>location.reload()}){
 await persist();
 const [{records,current},settings]=await Promise.all([api('/api/workspace-state/revisions'),api('/api/settings')]);
 const counts=historyCounts(settings?.preferences?.workspaceHistory);
 const entries=[...records].sort((a,b)=>b.revision-a.revision);
 const dialog=document.createElement('dialog');dialog.className='config-dialog workspace-history-dialog';
 dialog.innerHTML=html`<header class="config-header"><h2>Workspace history</h2><button data-close-history aria-label="Close">×</button></header><div class="config-dialog-body"><p class="muted">${label('Kept: every minute for the last 10 minutes, every hour for the last 24 hours, and the last {0} ten-minute, {1} daily, {2} weekly and {3} monthly versions.',counts.tenMinute,counts.daily,counts.weekly,counts.monthly)}</p><ol class="workspace-history-list">${current?entryHTML(current,true):''}${entries.map(entry=>entryHTML(entry,false)).join('')}</ol><p data-history-status role="status"></p></div>`;
 document.body.append(dialog);dialog.showModal();dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 dialog.addEventListener('click',async event=>{
  if(event.target.closest('[data-close-history]'))dialog.close();
  if(event.target.closest('[data-restore-cancel]')){const row=event.target.closest('[data-history-revision]');row?.querySelector('[data-restore-question]')?.remove();row?.querySelector('[data-restore-revision]')?.focus();return;}
  // 還原版本 asks first, in the version's own card; only its Restore revision replaces the workspace.
  const asked=event.target.closest('[data-restore-revision]')?.dataset.restoreRevision;
  if(asked!==undefined){
   dialog.querySelectorAll('[data-restore-question]').forEach(node=>node.remove());
   const entry=entries.find(row=>String(row.revision)===asked),card=event.target.closest('[data-history-revision]');
   if(entry&&card){card.insertAdjacentHTML('beforeend',confirmHTML(entry,current));card.querySelector('[data-restore-confirm]')?.focus();}
   return;
  }
  const value=event.target.closest('[data-restore-confirm]')?.dataset.restoreConfirm;
  if(value===undefined)return;
  try{
   await api('/api/workspace-state/rollback',{method:'POST',body:{previousRevision:Number(value),revision:current.revision}});
   try{storage?.setItem(RESTORE_NOTE,JSON.stringify({replaced:current.revision,at:Date.now()}));}catch{}
   reload();
  }
  catch(error){dialog.querySelector('[data-history-status]').textContent=error.message;}
 });
 // Pictures load after the list shows, a few at a time.
 const pending=[...dialog.querySelectorAll('[data-history-picture]')];
 const next=async()=>{
  for(let figure=pending.shift();figure;figure=pending.shift()){
   if(!dialog.isConnected)return;
   const revision=figure.closest('[data-history-revision]').dataset.historyRevision;
   try{const {image}=await api('/api/workspace-state/pictures/'+encodeURIComponent(revision));
    const img=document.createElement('img');img.src=image;img.alt='';img.loading='lazy';figure.replaceChildren(img);}
   catch{figure.innerHTML=html`<span>${label('No picture')}</span>`;}
  }
 };
 await Promise.all([next(),next(),next()]);
 return dialog;
}

/** Once a window has loaded after a restore, offer 復原 for a minute (undoToast): it restores the version the restore
 * replaced, which the store kept (store.py), and reloads. The note is read and removed at once; one older than
 * RESTORE_NOTE_MS, or none, shows nothing. Answers whether it offered. */
export function offerRestoreUndo({api,storage,undoToast,label,html,notice=()=>{},reload=()=>location.reload()}){
 let note=null;
 try{const raw=storage?.getItem(RESTORE_NOTE);storage?.removeItem(RESTORE_NOTE);note=raw?JSON.parse(raw):null;}catch{note=null;}
 if(!note||!Number.isInteger(note.replaced)||!Number.isFinite(note.at)||Date.now()-note.at>RESTORE_NOTE_MS||note.at>Date.now()+1000)return false;
 undoToast({text:label('Restored an earlier version of this workspace.'),onUndo:async()=>{
  try{
   const {current}=await api('/api/workspace-state/revisions');
   await api('/api/workspace-state/rollback',{method:'POST',body:{previousRevision:note.replaced,revision:current.revision}});
   reload();
  }catch(error){notice(error?.message||String(error));}
 }},{label,html});
 return true;
}

/** A window that couldn't load its workspace drops the note with no card; the replaced version stays in the history. */
export function dropRestoreUndo(storage){try{storage?.removeItem(RESTORE_NOTE);}catch{}}

/** Takes a picture of the window area once saves have been quiet for a moment, and files it with that version. */
// Agent views draw inside sandboxed frames that a page capture can't see, so the history picture showed every view as an
// empty frame. Each view a person can see now draws its own picture into it, as New Data Browser's
// previews and the camera's picture do: not a view in a hidden window or wholly under another window, and only the
// part no window in front covers. A busy view, one that can't draw itself, or one slower than VIEW_MS shows a box
// saying its picture isn't available. The picture is taken after the save, so this never holds a version back.
export const VIEW_MS=3000;
const meet=(a,b)=>{const x=Math.max(a.x,b.x),y=Math.max(a.y,b.y),width=Math.min(a.x+a.width,b.x+b.width)-x,height=Math.min(a.y+a.height,b.y+b.height)-y;
 return width>0&&height>0?{x,y,width,height}:null;};
// What is left of `rects` once `cut` is taken out of them: at most four rectangles for each.
function without(rects,cut){
 const left=[];
 for(const r of rects){
  const m=meet(r,cut);if(!m){left.push(r);continue;}
  if(m.y>r.y)left.push({x:r.x,y:r.y,width:r.width,height:m.y-r.y});
  if(m.y+m.height<r.y+r.height)left.push({x:r.x,y:m.y+m.height,width:r.width,height:r.y+r.height-m.y-m.height});
  if(m.x>r.x)left.push({x:r.x,y:m.y,width:m.x-r.x,height:m.height});
  if(m.x+m.width<r.x+r.width)left.push({x:m.x+m.width,y:m.y,width:r.x+r.width-m.x-m.width,height:m.height});
 }
 return left;
}
const showing=node=>node.getClientRects().length>0&&getComputedStyle(node).visibility!=='hidden';
/** The agent views' own pictures over `area`, each clipped to the part of its frame a person sees now. */
export async function viewPictures(area,{timeoutMs=VIEW_MS}={}){
 const box=area.getBoundingClientRect(),kx=box.width?area.offsetWidth/box.width:1,ky=box.height?area.offsetHeight/box.height:1;
 const place=node=>{const r=node.getBoundingClientRect();return {x:(r.left-box.left)*kx,y:(r.top-box.top)*ky,width:r.width*kx,height:r.height*ky};};
 const whole={x:0,y:0,width:area.offsetWidth,height:area.offsetHeight};
 const windows=[...area.querySelectorAll('[data-browser]')].filter(showing);
 const z=node=>Number.parseInt(getComputedStyle(node).zIndex,10)||0;
 // A window in front: a higher stacking order, or the same one and later in the page.
 const inFront=(win,other)=>z(other)>z(win)||z(other)===z(win)&&Boolean(win.compareDocumentPosition(other)&Node.DOCUMENT_POSITION_FOLLOWING);
 const frames=[],seen=new Map();
 for(const frame of area.querySelectorAll('iframe[sandbox]')){
  if(!showing(frame))continue;
  const win=frame.closest('[data-browser]'),within=win?meet(place(win),whole):whole;
  let parts=within?[meet(place(frame),within)].filter(Boolean):[];
  for(const other of windows)if(win&&other!==win&&!other.contains(win)&&!win.contains(other)&&inFront(win,other))parts=without(parts,place(other));
  if(parts.length){frames.push(frame);seen.set(frame,parts);}
 }
 if(!frames.length)return [];
 const pictures=await eachFramePicture(area,{frames,timeoutMs,limits:{maxWidth:PICTURE_WIDTH,maxHeight:PICTURE_HEIGHT,maxBytes:120_000},
  skip:frame=>Boolean(frame.closest('[aria-busy="true"]'))});
 return pictures.map((row,i)=>({...row,clip:seen.get(frames[i])}));
}

export function historyPictures({api,area,revision,enabled=()=>true,quiet=QUIET_MS}){
 let timer=null,busy=false;
 const take=async()=>{
  timer=null;
  const node=area(),saved=revision();
  if(busy||!enabled()||document.hidden||!node||!Number.isInteger(saved))return;
  const width=node.clientWidth,height=node.clientHeight;if(!width||!height)return;
  const scale=Math.min(1,PICTURE_WIDTH/width,PICTURE_HEIGHT/height);
  busy=true;
  try{
   const overlays=await viewPictures(node).catch(()=>[]);
   const image=await toJpeg(node,{width,height,canvasWidth:Math.round(width*scale),canvasHeight:Math.round(height*scale),pixelRatio:1,skipFonts:true,quality:.6,
    filter:n=>keep(n),overlays,...(node.dataset.pictureStyle?{style:JSON.parse(node.dataset.pictureStyle)}:{}),backgroundColor:getComputedStyle(node).backgroundColor||getComputedStyle(document.body).backgroundColor});
   // Only file it if nothing was saved while the picture was drawn.
   if(revision()===saved)await api('/api/workspace-state/pictures/'+saved,{method:'PUT',body:{image}});
  }catch{}
  finally{busy=false;}
 };
 return {saved(){clearTimeout(timer);timer=setTimeout(take,quiet);},take};
}
