// Save and copy picture: one button on a window that saves what it shows as a snapshot and copies a picture of it
// (Alvin, 2026-12-08, gap 12). Sending a link or a picture to other people waits for v2, and sharing people's own
// designs stays off in v1 (decided 2026-12-01), so nothing here sends anything anywhere.
//
// "Save" is the Terminal's existing saved-items store: the window's content kept as a snapshot under a label
// (browser/content.py `capture`), with the picture New Data Browser shows for it (/api/snapshot-previews), as the Phema
// content dialog's Save snapshot does; that dialog lists them under Snapshot. The side rail's My Files does not list
// snapshots yet (walk on 28410, 2026-12-09), so the button and its notices say snapshot. The copied picture is the
// window as it is on screen, its agent views drawn by themselves (workspace-previews.js framePictures).
import {ui as uiHTML,attribute,t} from './i18n.js';
import {toPngBlob} from './preview-raster.js';
import {framePictures,screenshot} from './workspace-previews.js';
import {keep} from './ai-capture.js';

const MAX_SIDE=4096;
let api=null,remoteIdOf=()=>null,browserOf=()=>null,notice=()=>{},show=()=>{};
const busy=new Set();

const SAVE_ICON='<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h3l1.5-2h7L17 8h3v11H4z"/><circle cx="12" cy="13.5" r="3.2"/></svg>';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/** The window's Save and copy picture button. */
export function saveButtonHTML(b){
 return uiHTML`<button class="icon-button" data-save-window="${esc(b.id)}" ${attribute('aria-label','Save a snapshot and copy a picture')} ${attribute('title','Save and copy picture')}>${SAVE_ICON}</button>`;
}

/** The name a saved window keeps: its Phema and symbol, then when it was saved. */
export function savedLabel(b,now=new Date()){
 const name=[String(b?.design?.title||'').trim(),String(b?.ticker||'').trim()].filter(Boolean).join(' · ')||t('Window');
 const stamp=now.toLocaleString(undefined,{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
 return (name.slice(0,90)+' · '+stamp).slice(0,120);
}

/** A PNG of the window as it is on screen, its agent views drawn by themselves; no password fields. */
export async function windowPicture(node){
 const overlays=await framePictures(node);
 const width=node.clientWidth,height=node.clientHeight;
 if(!node.isConnected||!width||!height)throw new Error(t('Nothing is showing to copy; bring the window to the front first.'));
 const ratio=Math.max(1,Math.min(2,window.devicePixelRatio||1,MAX_SIDE/width,MAX_SIDE/height));
 return toPngBlob(node,{width,height,canvasWidth:Math.round(width*ratio),canvasHeight:Math.round(height*ratio),pixelRatio:1,skipFonts:true,
  filter:n=>keep(n),overlays:overlays||[],backgroundColor:getComputedStyle(node).backgroundColor||getComputedStyle(document.body).backgroundColor,
  style:{position:'relative',left:'0',top:'0',transform:'none',margin:'0',boxShadow:'none',contentVisibility:'visible',contain:'none',inset:'0'}});
}

/** Start the copy at once, inside the click, as browsers ask: the picture follows when it is ready. Resolves true
 * once copied, or with the reason it wasn't. */
export function copyPicture(picture){
 try{
  if(!navigator.clipboard?.write||typeof ClipboardItem!=='function')return Promise.resolve(t('This browser can’t copy pictures.'));
  return navigator.clipboard.write([new ClipboardItem({'image/png':picture})]).then(()=>true,error=>error?.message||t('The picture could not be copied.'));
 }catch(error){return Promise.resolve(error?.message||t('The picture could not be copied.'));}
}

/** Keep the window's content in the saved-items store under its label, with its picture for the saved list. */
export async function saveWindow(id,node,b,label=null){
 const remoteId=remoteIdOf(id);
 if(!remoteId)throw new Error(t('This window is still opening. Try again in a moment.'));
 const saved=await api('/api/instances/'+encodeURIComponent(remoteId)+'/content',{method:'POST',body:{operation:'capture',label:label||savedLabel(b)}});
 try{
  const image=await screenshot(node);
  if(image&&/^[a-f0-9]{64}$/.test(saved.snapshotId||''))await api('/api/snapshot-previews/'+saved.snapshotId,{method:'PUT',body:{image,capturedAt:Date.now()},signal:AbortSignal.timeout(8000)});
 }catch{/* The saved item stays; My Files shows its layout instead of a picture. */}
 return saved;
}

async function run(button){
 const id=button.dataset.saveWindow,node=button.closest('[data-browser]');
 if(!id||!node||busy.has(id))return;
 busy.add(id);button.disabled=true;button.setAttribute('aria-busy','true');
 const started=Date.now(),tick=setInterval(()=>show(t('Saving… {0} s',Math.round((Date.now()-started)/1000))),1000);
 // The picture is taken first, before anything on the window changes.
 const picture=windowPicture(node),copied=copyPicture(picture);
 let saved=null,failed='';
 try{await picture.catch(()=>{});saved=await saveWindow(id,node,browserOf(id));}
 catch(error){failed=error?.message||t('The window could not be saved.');}
 const copy=await copied;
 clearInterval(tick);busy.delete(id);
 if(button.isConnected){button.disabled=false;button.removeAttribute('aria-busy');}
 if(saved&&copy===true)notice(t('Saved as a snapshot of this page. The picture is copied.'));
 else if(saved)notice(t('Saved as a snapshot of this page. The picture wasn’t copied: {0}',copy));
 else if(copy===true)notice(t('The picture is copied, but the window wasn’t saved: {0}',failed));
 else notice(t('The window wasn’t saved: {0}',failed));
}

/** `deps`: api, remoteIdOf(id), browser(id) (its Phema and symbol, for the saved name), notice(text) (a pop-up the
 * notification centre keeps) and show(text) (a passing one it doesn't, for the waiting seconds). */
export function installWindowSave(deps){
 api=deps.api;remoteIdOf=deps.remoteIdOf||remoteIdOf;browserOf=deps.browser||browserOf;notice=deps.notice||notice;show=deps.show||notice;
 document.addEventListener('click',event=>{const button=event.target.closest('[data-save-window]');if(button)run(button);});
}
