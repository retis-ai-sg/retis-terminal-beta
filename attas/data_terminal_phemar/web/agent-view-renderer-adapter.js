/** Stable container bootstrap; fresh approved host selection for each mount. */
import {loadApprovedHost} from './agent-view-host-loader.js';
import {agentViewPresentation} from './agent-view-presentation.js';
// The views open now, each with the handle its host returns (an AI app's action reaches the view through it).
const mounted=new Map();
/** The agent views mounted inside `container`: their root, reference and host handle. */
export function mountedAgentViews(container){return [...mounted].filter(([root])=>root.isConnected&&container.contains(root)).map(([root,entry])=>({root,...entry}));}
// The views this page shows, told to the view host once a minute: a full window drops only views no page shows any more
// (left by a reload or a closed tab), never one on screen.
export const SHOWN_MS=60000;
export function shownMountIds(){
 return [...mounted].filter(([root])=>root.isConnected).map(([,entry])=>typeof entry.handle?.mountId==='function'?entry.handle.mountId():null)
  .filter(id=>typeof id==='string'&&/^[A-Za-z0-9_-]{1,200}$/.test(id)).slice(0,200);
}
let telling=null;
// `openPhema(key)` opens the catalog page an open view asks for (bridge.openPhema) and answers whether it opened one.
// `places(reference)` lists where else the view's own page is offered, and `openPlace(key)` opens one of them
// (bridge.places, bridge.openPlace; Alvin, 2026-12-13).
export function installAgentViewRenderer({register,request,presentation,compositionContext,openPhema,places,openPlace}){
 telling??=setInterval(()=>{const mountIds=shownMountIds();if(mountIds.length)request('/api/agent-views/shown',{mountIds}).catch(()=>{});},SHOWN_MS);
 register({id:'phemacast:agent-view',version:'1.0.0',render:()=>'<section data-agent-view-host style="height:100%;min-height:0"></section>',mount(root,reference,context){
  let closed=false,dispose=null;const caption=agentViewPresentation(root);
  const status=document.createElement('p');status.setAttribute('role','status');const locale=presentation(root,context).locale;status.textContent=({'zh-Hant':'載入中…','zh-TW':'載入中…','zh-Hans':'加载中…','zh-CN':'加载中…',ja:'読み込み中…'}[locale]||'Loading…');root.querySelector('[data-agent-view-host]').append(status);
  loadApprovedHost(request).then(({reference:host,module})=>{
   if(closed||!root.isConnected)return;
   // `presentation` also learns which view asks (agent-view-renderer.js gives a program on this computer its Plazas).
   dispose=module.mountAgentView(root,reference,context,{request,presentation:(r,c)=>presentation(r,c,reference),compositionContext,openPhema,places:()=>places?places(reference):[],openPlace,hostRelease:host.release,runtimeDigest:host.runtime.digest,onPresentation:caption.update});
   mounted.set(root,{reference,handle:dispose});
  }).catch(error=>{if(closed||!root.isConnected)return;status.textContent=error.message;status.hidden=false;root.querySelector('[data-agent-view-host]').replaceChildren(status);});
  return ()=>{closed=true;mounted.delete(root);caption.dispose();dispose?.();};
 }});
}
