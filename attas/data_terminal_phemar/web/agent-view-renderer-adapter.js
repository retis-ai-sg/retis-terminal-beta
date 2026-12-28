/** Stable container bootstrap; fresh approved host selection for each mount. */
import {loadApprovedHost} from './agent-view-host-loader.js';
import {agentViewPresentation} from './agent-view-presentation.js';
// The views open now, each with the handle its host returns (an AI app's action reaches the view through it).
const mounted=new Map();
/** The agent views mounted inside `container`: their root, reference and host handle. */
export function mountedAgentViews(container){return [...mounted].filter(([root])=>root.isConnected&&container.contains(root)).map(([root,entry])=>({root,...entry}));}
/** Opens each of these views again (`reload()`, as its Reload view button does), so it calls once more: the container asks
 * it after a page's approval changes. A view with unsaved work is left as it is; a view that can't reload is skipped. */
export function reloadAgentViews(views){
 let reloaded=0;
 for(const {handle} of views||[]){
  let unsaved=null;try{unsaved=typeof handle?.unsaved==='function'?handle.unsaved():null;}catch{unsaved=null;}
  if(unsaved||typeof handle?.reload!=='function')continue;
  reloaded++;Promise.resolve().then(()=>handle.reload()).catch(()=>{});
 }
 return reloaded;
}
// The views this page shows, told to the view host once a minute: a full window drops only views no page shows any more
// (left by a reload or a closed tab), never one on screen.
export const SHOWN_MS=60000;
export function shownMountIds(){
 return [...mounted].filter(([root])=>root.isConnected).map(([,entry])=>typeof entry.handle?.mountId==='function'?entry.handle.mountId():null)
  .filter(id=>typeof id==='string'&&/^[A-Za-z0-9_-]{1,200}$/.test(id)).slice(0,200);
}
let telling=null;
// The view's window title as the Terminal shows it, in the Terminal's language: its window's caption, else its panel's
// heading. The view host names the view by it on its own cards (the save card).
export function agentViewWindowTitle(root){
 if(!root?.isConnected)return '';
 const surface=root.closest('[data-browser]')||root.closest('#browser-surface');
 const caption=surface?.querySelector('.browser-title-line strong')||(surface?.id==='browser-surface'?surface.querySelector(':scope > header strong'):null);
 const heading=root.closest('[data-panel-id]')?.querySelector('.panel-heading h3');
 return String((caption?.textContent||'').trim()||(heading?.textContent||'').trim()).slice(0,120);
}
// `openPhema(key)` opens the catalog page an open view asks for (bridge.openPhema) and answers whether it opened one.
// `places(reference)` lists where else the view's own page is offered, and `openPlace(key)` opens one of them
// (bridge.places, bridge.openPlace; Alvin, 2026-12-13). `placeInstance(reference, key, root)` opens the page kept for
// one of them as an instance the view's calls there go through (bridge.invokeAt; T-CC2, Alvin, 2026-12-14).
// `speech`: the Terminal's speech-to-text for call speech (W1): Local Voice on this computer, through its local resources.
export function installAgentViewRenderer({register,request,presentation,compositionContext,openPhema,places,openPlace,placeInstance,speech}){
 telling??=setInterval(()=>{const mountIds=shownMountIds();if(mountIds.length)request('/api/agent-views/shown',{mountIds}).catch(()=>{});},SHOWN_MS);
 register({id:'phemacast:agent-view',version:'1.0.0',render:()=>'<section data-agent-view-host style="height:100%;min-height:0"></section>',mount(root,reference,context){
  let closed=false,dispose=null;const caption=agentViewPresentation(root);
  // The wait counts its seconds from the first moment (release 0.3.1, W15, #990: about 30 s of a still 載入中… while the
  // approved host loaded). It stops once someone else changed the line, hid or removed it, or the view closed; the view
  // host goes on counting from the same moment.
  const status=document.createElement('p');status.setAttribute('role','status');const locale=presentation(root,context).locale,began=Date.now();
  const words=({'zh-Hant':'載入中… {0} 秒','zh-TW':'載入中… {0} 秒','zh-Hans':'加载中… {0} 秒','zh-CN':'加载中… {0} 秒',ja:'読み込み中… {0} 秒'}[locale]||'Loading… {0} s');
  let shown='';const show=()=>{shown=words.replace('{0}',String(Math.floor((Date.now()-began)/1000)));status.textContent=shown;};
  show();root.querySelector('[data-agent-view-host]').append(status);
  const counting=setInterval(()=>{if(closed||status.hidden||!status.isConnected||status.textContent!==shown)clearInterval(counting);else show();},1000);
  loadApprovedHost(request).then(({reference:host,module})=>{
   if(closed||!root.isConnected)return;
   // `presentation` also learns which view asks (agent-view-renderer.js gives a program on this computer its Plazas).
   dispose=module.mountAgentView(root,reference,context,{request,presentation:(r,c)=>presentation(r,c,reference),compositionContext,openPhema,places:()=>places?places(reference):[],openPlace,...(placeInstance?{placeInstance:key=>placeInstance(reference,key,root)}:{}),hostRelease:host.release,runtimeDigest:host.runtime.digest,onPresentation:caption.update,viewTitle:()=>agentViewWindowTitle(root),...(speech?{speech}:{}),loadingSince:began});
   // A host that counts its own line (COUNTS_LOADING) takes over the count from the same moment; an earlier host release
   // leaves this line until the view's frame replaces it.
   if(module.COUNTS_LOADING===true)status.remove();
   mounted.set(root,{reference,handle:dispose});
  }).catch(error=>{if(closed||!root.isConnected)return;status.textContent=error.message;status.hidden=false;root.querySelector('[data-agent-view-host]').replaceChildren(status);});
  return ()=>{closed=true;clearInterval(counting);mounted.delete(root);caption.dispose();dispose?.();};
 }});
}
