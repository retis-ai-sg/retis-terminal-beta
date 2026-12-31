// Save and copy picture: one button on a window that saves what it shows as a snapshot and copies a picture of it
// (Alvin, 2026-12-08, gap 12). Sending a link or a picture to other people waits for v2, and sharing people's own
// designs stays off in v1 (decided 2026-12-01), so nothing here sends anything anywhere.
//
// "Save" is the Terminal's existing saved-items store: the window's content kept as a snapshot under a label
// (browser/content.py `capture`), with the picture New Data Browser shows for it (/api/snapshot-previews), as the Phema
// content dialog's Save snapshot does; that dialog lists them under Snapshot. The side rail's My Files does not list
// snapshots yet (walk on 28410, 2026-12-09), so the button and its notices say snapshot. The copied picture is the
// window as it is on screen, its agent views drawn by themselves (workspace-previews.js eachFramePicture).
import {ui as uiHTML,attribute,t} from './i18n.js';
import {toPngBlob} from './preview-raster.js';
import {eachFramePicture,screenshot} from './workspace-previews.js';
import {keep} from './ai-capture.js';

const MAX_SIDE=4096;
let api=null,remoteIdOf=()=>null,browserOf=()=>null,notice=()=>{},show=()=>{};
const busy=new Set();
// How long the picture's copy may still take once the snapshot is saved, and how long the saved list's picture may
// take; neither holds up the other (else a copy that never answers keeps "Saving… 602 s" on screen with the snapshot
// saved in its first 4 s). `busyWaitMs`: how long the copied picture waits for a view that is only busy, so a view with
// its data on screen isn't an empty box. Tests shorten them.
export const windowSaveForTests={copyWaitMs:15000,previewWaitMs:20000,busyWaitMs:5000};
const TOO_LONG=Symbol('too long');
const within=(promise,ms)=>Promise.race([promise,new Promise(resolve=>setTimeout(()=>resolve(TOO_LONG),ms))]);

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

/** A PNG of the window as it is on screen, its agent views drawn by themselves; no password fields. A view that is only
 * busy is asked again for a few seconds; one that still can't draw itself shows a box saying its picture isn't
 * available, and the others still show. */
export async function windowPicture(node){
 const overlays=await eachFramePicture(node,{waitMs:windowSaveForTests.busyWaitMs});
 const width=node.clientWidth,height=node.clientHeight;
 if(!node.isConnected||!width||!height)throw new Error(t('Nothing is showing to copy; bring the window to the front first.'));
 const ratio=Math.max(1,Math.min(2,window.devicePixelRatio||1,MAX_SIDE/width,MAX_SIDE/height));
 return toPngBlob(node,{width,height,canvasWidth:Math.round(width*ratio),canvasHeight:Math.round(height*ratio),pixelRatio:1,skipFonts:true,
  filter:n=>keep(n),overlays,backgroundColor:getComputedStyle(node).backgroundColor||getComputedStyle(document.body).backgroundColor,
  style:{position:'relative',left:'0',top:'0',transform:'none',margin:'0',boxShadow:'none',contentVisibility:'visible',contain:'none',inset:'0'}});
}

/** Start the copy at once, inside the click, as browsers ask: the picture follows when it is ready. Resolves true
 * once copied, or with the reason it wasn't. */
export function copyPicture(picture){
 try{
  if(!navigator.clipboard?.write||typeof ClipboardItem!=='function')return Promise.resolve(t('This browser can’t copy pictures.'));
  return navigator.clipboard.write([new ClipboardItem({'image/png':picture})]).then(()=>true,copyFailure);
 }catch(error){return Promise.resolve(copyFailure(error));}
}

/** Why the copy failed, in our own words: the browser's own message ("Document is not focused.") is English whatever
 * the window's language, so it goes only to the console, for reports. */
function copyFailure(error){
 if(!(error instanceof DOMException))return error?.message||t('The picture could not be copied.');
 console.warn('The picture was not copied:',error.name,error.message);
 return error.name==='NotAllowedError'
  ?t('The browser didn’t allow the copy. Click inside the window, then press the camera button again.')
  :t('The picture could not be copied.');
}

/** Keep the window's content in the saved-items store under its label. */
async function captureWindow(id,b,label=null){
 const remoteId=remoteIdOf(id);
 if(!remoteId)throw new Error(t('This window is still opening. Try again in a moment.'));
 return api('/api/instances/'+encodeURIComponent(remoteId)+'/content',{method:'POST',body:{operation:'capture',label:label||savedLabel(b)}});
}

/** The saved item's picture for the saved list, given up after previewWaitMs: the saved item stays, and My Files
 * shows its layout instead of a picture. */
async function keepPreview(node,saved){
 try{
  const image=await within(screenshot(node),windowSaveForTests.previewWaitMs);
  if(typeof image==='string'&&/^[a-f0-9]{64}$/.test(saved.snapshotId||''))await api('/api/snapshot-previews/'+saved.snapshotId,{method:'PUT',body:{image,capturedAt:Date.now()},signal:AbortSignal.timeout(8000)});
 }catch{/* The saved item stays without a picture. */}
}

/** Keep the window's content in the saved-items store under its label, with its picture for the saved list. */
export async function saveWindow(id,node,b,label=null){
 const saved=await captureWindow(id,b,label);
 await keepPreview(node,saved);
 return saved;
}

async function run(button){
 const id=button.dataset.saveWindow,node=button.closest('[data-browser]');
 if(!id||!node||busy.has(id))return;
 busy.add(id);button.disabled=true;button.setAttribute('aria-busy','true');
 const counting=(key,from=Date.now())=>setInterval(()=>show(t(key,Math.round((Date.now()-from)/1000))),1000);
 let tick=counting('Saving… {0} s');
 // The picture is taken first, before anything on the window changes.
 const picture=windowPicture(node),copied=copyPicture(picture);
 let copy;copied.then(value=>{copy=value;});
 let saved=null,failed='';
 try{await picture.catch(()=>{});saved=await captureWindow(id,browserOf(id));}
 catch(error){failed=error?.message||t('The window could not be saved.');}
 clearInterval(tick);
 // The saved list's picture follows on its own; the person's answer never waits for it.
 if(saved)keepPreview(node,saved);
 const late=()=>t('The copy took too long. Press the camera button again to copy the picture.');
 if(saved&&copy===undefined){
  // Saved, while the copy still runs: say the save now, then the copy on its own, within its own time.
  notice(t('Saved as a snapshot of this page. Copying the picture…'));
  tick=counting('Saved. Copying the picture… {0} s');
  const result=await within(copied,windowSaveForTests.copyWaitMs);
  clearInterval(tick);
  notice(result===true?t('The picture is copied.'):t('The picture wasn’t copied: {0}',result===TOO_LONG?late():result));
 }else{
  if(copy===undefined){const result=await within(copied,windowSaveForTests.copyWaitMs);copy=result===TOO_LONG?late():result;}
  if(saved&&copy===true)notice(t('Saved as a snapshot of this page. The picture is copied.'));
  else if(saved)notice(t('Saved as a snapshot of this page. The picture wasn’t copied: {0}',copy));
  else if(copy===true)notice(t('The picture is copied, but the window wasn’t saved: {0}',failed));
  else notice(t('The window wasn’t saved: {0}',failed));
 }
 busy.delete(id);
 if(button.isConnected){button.disabled=false;button.removeAttribute('aria-busy');}
}

/** `deps`: api, remoteIdOf(id), browser(id) (its Phema and symbol, for the saved name), notice(text) (a pop-up the
 * notification centre keeps) and show(text) (a passing one it doesn't, for the waiting seconds). */
export function installWindowSave(deps){
 api=deps.api;remoteIdOf=deps.remoteIdOf||remoteIdOf;browserOf=deps.browser||browserOf;notice=deps.notice||notice;show=deps.show||notice;
 document.addEventListener('click',event=>{const button=event.target.closest('[data-save-window]');if(button)run(button);});
}
