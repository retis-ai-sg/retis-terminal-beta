/* One opt-in generic Phema renderer candidate; no application adapters. */
import {AgentView,confirmationDialog} from './host.mjs';
import {createPlaceCalls} from './place-calls.mjs';
import {createOwnerBusy} from '../../operation_forms_candidate/owner-busy.js';
const HASH=/^[a-f0-9]{64}$/;
// The host's answer for a review it no longer holds (host.py REVIEW_GONE); a container may translate the message and
// keep the answer itself in `detail`.
const REVIEW_GONE='Review unavailable for this user/window.';
const reviewGone=error=>(error?.detail??error?.message)===REVIEW_GONE;
function resolved(value){
 if(Array.isArray(value))return value.forEach(resolved);
 if(value&&typeof value==='object'){
  if(Object.keys(value).length===1&&Object.hasOwn(value,'$param'))throw Error('Resolve Phema parameters before mounting an agent view');
  Object.values(value).forEach(resolved);
 }
}
export function validateAgentViewReference(value){
 const required=['agentId','viewId','release','manifestDigest','parameters','sourceMode'],optional=['extensions'];
 if(!value||typeof value!=='object'||required.some(key=>!Object.hasOwn(value,key))||Object.keys(value).some(key=>![...required,...optional].includes(key)))throw Error('Provide a canonical agent-view reference');
 // A reference either pins one exact release or follows the release its publisher advertises now.
 const follows=value.release==='current'&&value.manifestDigest==='current';
 if(typeof value.agentId!=='string'||!value.agentId||value.agentId.length>200||typeof value.viewId!=='string'||!value.viewId||value.viewId.length>128||!follows&&(!HASH.test(value.release)||!HASH.test(value.manifestDigest)))throw Error('Pin the publisher, view, release and manifest digest');
 if(!['parameters','snapshot'].includes(value.sourceMode)||!value.parameters||Array.isArray(value.parameters)||typeof value.parameters!=='object')throw Error('Select an explicit source mode and resolved parameters');
 if(value.extensions&&Object.keys(value.extensions).some(key=>!/^([a-z][a-z0-9.-]+):[A-Za-z0-9._-]+$/.test(key)))throw Error('Preserve only namespaced reference extensions');
 if(JSON.stringify(value).length>300000)throw Error('View reference exceeds its limit');resolved(value.parameters);
 return structuredClone(value);
}
export function interfaceMountAcceptance(review){
 if(!HASH.test(review?.reviewDigest))throw Error('Invalid host review digest');
 const choices=review.deploymentApproval??review.disclosure,keys=['codeExecution','privateData','localNetwork'];
 if(!choices||keys.some(key=>typeof choices[key]!=='boolean'))throw Error('Invalid host interface disclosure');
 return {reviewDigest:review.reviewDigest,...Object.fromEntries(keys.map(key=>[key,choices[key]]))};
}
export class AgentViewNode {
 // `placeInstance(key)` and `placeChannel(reference, instance)`: how a call reaches the same program at another of its
 // places (`invokeAt`, place-calls.mjs). A container without them sends none there.
 constructor(root,{request,context,compositionChannel=null,confirm=confirmationDialog,onStatus=()=>{},onMode=()=>{},onPresentation=()=>{},onSettled=()=>{},onUnsaved=()=>{},onKeeps=()=>{},openPhema=null,places=null,openPlace=null,placeInstance=null,placeChannel=null,call=null,viewTitle=null,hostRelease=null,runtimeDigest=null,startTimeoutMs}){
  if(typeof request!=='function')throw Error('A verified host request adapter is required');
  if(hostRelease!==null&&!HASH.test(hostRelease))throw Error('Pin an approved generic host release');
  if(hostRelease!==null&&!HASH.test(runtimeDigest))throw Error('Pin the generic host runtime digest');
  this.hostRelease=hostRelease;this.runtimeDigest=runtimeDigest;
  this.request=request;this.context=context;this.createCompositionChannel=compositionChannel;this.epoch=0;
  this.busy=createOwnerBusy(root,{locale:()=>this.context?.locale||'en'});
  this.placeAdapters={open:placeInstance,channel:placeChannel};this.placeCalls=createPlaceCalls(this.placeAdapters);
  this.view=new AgentView(root,{context,confirm,onStatus,onMode,onPresentation,onSettled,onUnsaved,onKeeps,openPhema,places,openPlace,call,viewTitle,startTimeoutMs,
   invokeAt:this.placeCalls?(key,request)=>this.invokeAt(key,request):null,transport:(type,value,mountId)=>{
   if(!/^[A-Za-z0-9_-]{1,200}$/.test(mountId)||!['propose','confirm','mode-propose','mode-confirm','set-mode','invoke','status','hold-points','allow-agent','close'].includes(type))throw Error('Undeclared host view target');
   return request('/api/agent-views/mounts/'+mountId+'/'+type,value);
  }});
 }
 async reload(reference){
  return this.busy.run(async()=>{
  const value=validateAgentViewReference(reference),epoch=++this.epoch;
  let channel=null;
  if(value.extensions?.['phemacast:composition-references']){
   if(typeof this.createCompositionChannel!=='function')throw Error('This client has not installed composition reference channels.');
   channel=this.createCompositionChannel(value);await channel.initialize();
  }
  // A busy window can drop a review before its approval gets there, and the view then never opened.
  // Ask for a new one once, with every check again; any other refusal, and a second drop, is the answer.
  let reviewed,spec;
  for(let again=false;;again=true){
   reviewed=await this.request('/api/agent-views/reviews',{publisherAgentId:value.agentId,viewId:value.viewId,
    manifestDigest:value.manifestDigest,parameters:value.parameters,sourceMode:value.sourceMode,...(this.hostRelease?{hostRelease:this.hostRelease}:{})});
   if(epoch!==this.epoch)return false;
   const follows=value.manifestDigest==='current';
   if(follows?!HASH.test(reviewed.manifestDigest)||!HASH.test(reviewed.release):reviewed.manifestDigest!==value.manifestDigest||reviewed.release!==value.release)throw Error('Owner review differs from the pinned Phema release');
   // Opening an accepted Phema is the interface action. The host has already
   // checked publisher trust, registry contracts, assets and this user/window.
   // Individual effects still use their ordinary scoped grants and confirmation.
   const approval=interfaceMountAcceptance(reviewed);
   if(!/^[A-Za-z0-9_-]{1,200}$/.test(reviewed.reviewId))throw Error('Invalid host review receipt');
   // Results the view keeps apply to this exact release only.
   if(channel)channel.release=reviewed.manifestDigest;
   try{spec=await this.request('/api/agent-views/reviews/'+reviewed.reviewId+'/approve',approval);break;}
   catch(error){if(again||!reviewGone(error))throw error;if(epoch!==this.epoch)return false;}
  }
  if(!/^[A-Za-z0-9_-]{1,200}$/.test(spec.mountId))throw Error('Invalid host mount receipt');
  if(epoch!==this.epoch){await this.request('/api/agent-views/mounts/'+spec.mountId+'/close',{});return false;}
  if(spec.manifestDigest!==reviewed.manifestDigest)throw Error('Mounted view differs from the reviewed exact release');
  if(this.hostRelease&&(spec.hostRelease!==this.hostRelease||spec.runtime?.digest!==this.runtimeDigest)){await this.request('/api/agent-views/mounts/'+spec.mountId+'/close',{});throw Error('Mounted generic host or runtime differs from the selected release');}
  this.view.compositionChannel?.close();this.view.compositionChannel=channel;
  // The places a call went to belong to the mount before; the next call opens them again for this one.
  this.placeCalls?.close();this.placeCalls=createPlaceCalls(this.placeAdapters);
  await this.view.mount(spec);this.reference=value;
  // Rows the container keeps current for this view's references reach it as agent events (`phemacast:event`). Only a
  // release that declares live rows (`phemacast:live-rows`, spec.live) listens: each stream holds one of the six
  // connections a browser keeps per host for as long as the view is open, and the other views' calls wait behind them.
  // Entries a release subscribes to (`phemacast:subscribe`, spec.subscribe, release 0.3.5) come the same way, each as an
  // event of kind `subscribed`, and only to a release that declares them.
  const live=spec.live===true,subscribe=spec.subscribe===true;
  if(live||subscribe)channel?.listen?.(event=>{if(this.view.compositionChannel===channel)this.view.pushEvent(event);},{live,subscribe});
  // The page's values as they change reach it as `phemacast:parameters` (release 0.3.1, H3): a view that subscribes
  // follows its page at once instead of on its next look; one that doesn't keeps reading as before.
  channel?.watchValues?.(value=>{if(this.view.compositionChannel===channel)this.view.pushParameters(value);});
  return true;
  });
 }
 pushEvent(value){this.view.pushEvent(value);}
 /** One of the view's declared references sent to the same program at another of its places (`invokeAt`; T-CC2), as
  * that place's own page sends it; the view's own place answers through the view's own channel. */
 invokeAt(key,request){
  const own=this.view.compositionChannel;
  if(!this.placeCalls)return Promise.reject(Error("This page can't send calls to its other places here."));
  if(!own||!this.reference)return Promise.reject(Error('This view has no mounted composition channel.'));
  return this.placeCalls.invoke(key,request,{own,reference:this.reference});
 }
 /** An action the open view offers AI apps, run by the view's own code (`AgentView#action`). */
 action(name,input,options){return this.view.action(name,input,options);}
 /** What the open view says is unsaved ({what, canSave}), or null; and a way to ask it to save (AgentView#save). */
 get unsaved(){return this.view.unsaved?{...this.view.unsaved}:null;}
 /** What the open view says closing it removes ({what}), or null (AgentView#keeps). */
 get keeps(){return this.view.keeps?{...this.view.keeps}:null;}
 save(options){return this.view.save(options);}
 /** The actions the mounted release offers AI apps, as declared in its reviewed manifest; [] before a mount. */
 get actions(){return structuredClone(this.view.spec?.aiActions||[]);}
 /** A picture of the open view for a last-known-good preview (`AgentView#preview`); refused while it reloads. */
 preview(limits){
  if(this.busy.pending||!this.reference||!this.view.spec)return Promise.reject(Error('This view is not ready.'));
  return this.view.preview(limits);
 }
 get mountId(){return this.view.spec?this.view.mountId:null;}
 /** The open view's call state (AgentView#call), or null. */
 call(){return this.view.call();}
 updateContext(value){this.context=value;this.view.updateContext(value);}
 dispose(){this.epoch++;this.placeCalls?.close();this.view.dispose();this.busy.dispose();}
}
