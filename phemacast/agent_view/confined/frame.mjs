/** Trusted generic frame. Owner JavaScript executes only inside the WASM VM. */
import {newQuickJSWASMModuleFromVariant,newVariant} from 'quickjs-emscripten-core';
import variant from '@jitl/quickjs-wasmfile-release-sync';
import environment from 'phemacast-runtime:environment';
import wasmText from 'phemacast-runtime:wasm';
import {DrawingSurface,safeCSS} from './surface.mjs';
import {copyText} from './copy_text.mjs';
import {playSound,dropSound} from './play_sound.mjs';
import {pickTextFile,pickDocument,readDocument,dropDocument,dropDocuments,newFile,writeFile,finishFile} from './text_file.mjs';
import {takePicture,dropPictures} from './picture_file.mjs';
import {paintPreview,previewState} from './preview.mjs';
import {TIMED_OUT,UNAVAILABLE,channelText} from './channel_words.mjs';
const PROTOCOL='phemacast:agent-view-message/1';
// Two calls wait for the person's answer in the container's own dialog: holding points, and naming an agent on a
// resource's lists. They wait PERSON_WAIT_MS, longer than the dialog, which answers Cancel by itself first (host.mjs
// DIALOG_MS), so the view always hears the answer; every other call waits operationTimeoutMs.
const PERSON_WAITS=['hold-points','allow-agent'],PERSON_WAIT_MS=300000;
const wasm=Uint8Array.from(atob(wasmText),c=>c.charCodeAt(0)).buffer;
const defaultDateOptions=JSON.stringify(new Intl.DateTimeFormat().resolvedOptions());
const modulePromise=newQuickJSWASMModuleFromVariant(newVariant(variant,{wasmBinary:wasm,wasmModule:()=>WebAssembly.compile(wasm),wasmSourceMapData:{version:3,sources:[],names:[],mappings:''}}));
function boundedJSON(value){const text=JSON.stringify(value);if(!text||text.length>300000)throw Error('View value exceeds its limit');return text;}
// A layout picture (pickImage({maxEdge})) is a JPEG whose longest side is at most maxEdge (64 to 1600 px), shrunk until
// its base64 fits a view value; without options a view gets the 128-px portrait it always had.
const LAYOUT_CHARS=280000;
async function layoutPicture(image,edge){
 let scale=Math.min(1,edge/Math.max(image.width,image.height));
 for(let tries=0;tries<10;tries++){
  const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));
  const context=canvas.getContext('2d');context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);context.drawImage(image,0,0,canvas.width,canvas.height);
  for(const quality of [0.85,0.72,0.6]){
   const value=canvas.toDataURL('image/jpeg',quality).split(',')[1];
   if(value.length<=LAYOUT_CHARS)return {content_base64:value,type:'image/jpeg',width:canvas.width,height:canvas.height};
  }
  scale*=0.8;
 }
 throw Error('This picture is still too large after shrinking. Choose a simpler one.');
}
export function pickImage(root,options={}){
 if(!navigator.userActivation?.isActive)throw Error('Select an image from an explicit user action.');
 const layout=Number.isInteger(options?.maxEdge);
 if(layout&&(options.maxEdge<64||options.maxEdge>1600))throw Error('A layout picture is 64 to 1600 px on its longest side.');
 return new Promise((resolve,reject)=>{
  const input=document.createElement('input');input.type='file';input.accept='image/png,image/jpeg,image/webp';input.hidden=true;root.append(input);
  const finish=(value,error)=>{input.remove();error?reject(error):resolve(value);};
  input.addEventListener('cancel',()=>finish(null),{once:true});
  input.onchange=async()=>{try{
   const file=input.files?.[0];if(!file){finish(null);return;}
   const bytes=layout?10*1024*1024:2*1024*1024,pixels=layout?40000000:16000000;
   if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>bytes)throw Error(layout?'Choose a PNG, JPEG or WebP image up to 10 MB.':'Choose a PNG, JPEG or WebP image up to 2 MB.');
   const image=await createImageBitmap(file);if(image.width*image.height>pixels){image.close();throw Error(layout?'Choose an image up to 40 megapixels.':'Choose an image up to 16 megapixels.');}
   if(layout){try{finish(await layoutPicture(image,options.maxEdge));}finally{image.close();}return;}
   const scale=Math.min(1,128/image.width,128/image.height),canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));
   canvas.getContext('2d').drawImage(image,0,0,canvas.width,canvas.height);image.close();
   const value=canvas.toDataURL('image/png').split(',')[1];if(value.length>90000)throw Error('This portrait exceeds the bounded image input. Select a simpler image.');
   finish({content_base64:value});
  }catch(error){finish(null,error);}};input.click();
 });
}
// A picture the person pasted or dropped (picture_file.mjs), read once as a layout picture, as pickImage({maxEdge}) reads
// one they chose.
export async function readImage(value){
 const edge=value?.maxEdge;
 if(!Number.isInteger(edge)||edge<64||edge>1600)throw Error('A layout picture is 64 to 1600 px on its longest side.');
 const file=takePicture(value);
 if(file.size>10*1024*1024)throw Error('Choose a PNG, JPEG or WebP image up to 10 MB.');
 const image=await createImageBitmap(file);
 try{if(image.width*image.height>40000000)throw Error('Choose an image up to 40 megapixels.');return await layoutPicture(image,edge);}
 finally{image.close();}
}
export async function createConfinedRuntime(root,{script,style='',html='',context,invoke,post=()=>{},onError=()=>{},keys=[]}){
 const appearance=value=>{document.documentElement.dataset.theme=value.theme||'light';
  for(const [key,color]of Object.entries(value.colors||{}))if(/^[-a-z]{1,40}$/.test(key)&&/^#[a-f0-9]{3,8}$/i.test(color))document.documentElement.style.setProperty('--'+key,color);};
 appearance(context);
 const module=await modulePromise,runtime=module.newRuntime();runtime.setMemoryLimit(64*1024*1024);
 const vm=runtime.newContext();let closed=false,deadline=Date.now()+15000;const pending=new Set(),timers=new Set();
 runtime.setInterruptHandler(()=>closed||Date.now()>deadline);
 const error=value=>{const v=vm.dump(value);return new Error(v.message||'Owner script failed in its isolated runtime');};
 const run=code=>{deadline=Date.now()+15000;const result=vm.evalCode(code,'owner-view.js');if(result.error){const e=error(result.error);result.error.dispose();throw e;}result.value.dispose();drain();};
 const drain=()=>{if(closed)return;deadline=Date.now()+15000;for(let i=0;i<100&&runtime.hasPendingJob();i++){const result=runtime.executePendingJobs(100);if(result.error){const e=error(result.error);result.error.dispose();onError(e);break;}}};
 const deliver=(fn,args)=>{if(closed)return;try{run(fn+'(...'+boundedJSON(args)+')');}catch(e){onError(e);}};
 const surface=new DrawingSurface(root,(id,event)=>deliver('__deliverEvent',[id,event]),undefined,keys);
 // Where the view marks its call tiles (call.place): this trusted frame measures that element in its own viewport and
 // tells the container, which draws the tiles in its own layer over it. The view never gets a video element or media.
 // The view may mark a place for each picture instead ({element, key, what}): then each is measured with the part of it
 // that shows (its scrolling boxes cut it), and one the view draws something over, such as a menu, is left out meanwhile.
 let placed=null,pictures=null,measuring=0;
 const seen=node=>node?.isConnected&&!node.closest('[hidden]');
 const shown=(node,box)=>{let left=Math.max(0,box.left),top=Math.max(0,box.top),right=Math.min(innerWidth,box.right),bottom=Math.min(innerHeight,box.bottom);
  for(let up=node.parentElement;up&&up!==document.body;up=up.parentElement)if(getComputedStyle(up).overflow!=='visible'){
   const cut=up.getBoundingClientRect();left=Math.max(left,cut.left);top=Math.max(top,cut.top);right=Math.min(right,cut.right);bottom=Math.min(bottom,cut.bottom);}
  if(right-left<1||bottom-top<1)return null;
  for(const across of [.1,.5,.9])for(const down of [.1,.5,.9]){const over=node.getRootNode().elementFromPoint(left+(right-left)*across,top+(bottom-top)*down);if(over&&over!==node&&!node.contains(over)&&!over.contains(node))return null;}
  return {x:left,y:top,width:right-left,height:bottom-top};};
 const measure=()=>{measuring=0;if(closed)return;
  if(pictures){post('call-surface',{pictures:pictures.flatMap(({node,key,what})=>{if(!seen(node))return [];const box=node.getBoundingClientRect(),part=shown(node,box);
   return part?[{key,what,rect:{x:box.left,y:box.top,width:box.width,height:box.height},part}]:[];})});return;}
  let rect=null;
  if(seen(placed)){const box=placed.getBoundingClientRect();rect={x:box.left,y:box.top,width:box.width,height:box.height};}
  post('call-surface',{rect});};
 const remeasure=()=>{if(!measuring&&!closed)measuring=requestAnimationFrame(measure);};
 const resized=new ResizeObserver(remeasure),moved=new MutationObserver(remeasure);
 const placeCall=value=>{resized.disconnect();moved.disconnect();
  pictures=Array.isArray(value?.pictures)?value.pictures.slice(0,12).map(({node,key,what})=>({node:surface.node(Number(node)),key,what})):null;
  placed=pictures||value?.node==null?null:surface.node(Number(value.node));
  const nodes=pictures?pictures.map(item=>item.node):placed?[placed]:[];
  if(nodes.length){for(const node of nodes)resized.observe(node);resized.observe(document.documentElement);moved.observe(root,{childList:true,subtree:true,attributes:true});}
  remeasure();return {placed:!!nodes.length};};
 addEventListener('scroll',remeasure,{capture:true,passive:true});addEventListener('resize',remeasure);
 root.addEventListener('submit',event=>event.preventDefault(),true);
 const bind=(name,fn)=>{const handle=vm.newFunction(name,(...values)=>{try{const args=values.map(value=>vm.getString(value));const result=fn(...args);return result;}catch(e){return {error:vm.newError(e.message)};}});vm.setProp(vm.global,name,handle);handle.dispose();};
 bind('__surface',(method,json)=>vm.newString(JSON.stringify(surface.call(method,JSON.parse(json)))));
 bind('__context',()=>vm.newString(boundedJSON(context)));
 bind('__random',()=>vm.newString(crypto.randomUUID()));
 // The keys this view takes (its release's phemacast:keys, as the surface kept them), so it can say which to press.
 bind('__keys',()=>vm.newString(JSON.stringify([...surface.keys])));
 bind('__timer',(id,ms)=>{if(timers.size>=100)throw Error('Timer limit exceeded');const timer=setTimeout(()=>{timers.delete(timer);deliver('__deliverTimer',[id]);},Math.max(4,Math.min(30000,Number(ms)||0)));timers.add(timer);return vm.undefined;});
 bind('__format',(type,json)=>{if(json.length>4000)throw Error('Format request exceeds its limit');const [requestedLocale,requestedOptions,value]=JSON.parse(json);const locale=requestedLocale??undefined,options=requestedOptions??undefined;let result;
  if(type==='number')result=new Intl.NumberFormat(locale,options).format(value);
  else if(type==='numberOptions')result=JSON.stringify(new Intl.NumberFormat(locale,options).resolvedOptions());
  else if(type==='date')result=new Intl.DateTimeFormat(locale,options).format(value);
  else if(type==='parts')result=JSON.stringify(new Intl.DateTimeFormat(locale,options).formatToParts(value));
  else if(type==='dateOptions')result=!locale&&!options?defaultDateOptions:JSON.stringify(new Intl.DateTimeFormat(locale,options).resolvedOptions());
  else if(type==='supported'&&locale==='timeZone')result=JSON.stringify(Intl.supportedValuesOf('timeZone'));
  else throw Error('Undeclared presentation formatter');return vm.newString(result);});
 // Answers of the view's action handlers (environment.js __deliverAction), by action id.
 const actionReplies=new Map();
 bind('__actionReply',(id,json)=>{const settle=actionReplies.get(id);if(settle){actionReplies.delete(id);settle(json);}return vm.undefined;});
 bind('__operation',(type,json)=>{
  if(!['invoke','status','set-mode','pick-image','read-image','pick-text-file','pick-document','read-document','drop-document','new-file','write-file','play-sound','save-file','presentation','parameters','set-parameters','save-snapshot','snapshots','read-snapshot','schedule','runs','run-now','stop-run','notify-destinations','kept-read','kept-write','kept-drop','image-put','panels','panel-parameters','set-panel-parameters','open-link','open-phema','hold-points','allow-agent','places','open-place','invoke-at','unsaved','keeps','call-join','call-set','call-leave','call-video','call-listen','call-say','call-caption','call-effects','call-camera','call-devices','call-place','copy-text'].includes(type)||json.length>300000||pending.size>=16)throw Error(channelText(UNAVAILABLE,context.locale,script));
  // A page opens only right after the person's own click or key press in the view, as a link's new tab does.
  if((type==='open-phema'||type==='open-place')&&!navigator.userActivation?.isActive)throw Error('Open a page from your own click in the view.');
  // A call starts, and a microphone, camera or screen turns on, only right after the person's own click or key press.
  if((type==='call-join'||(type==='call-set'||type==='call-video')&&/"(?:microphone|camera|screen)":true/.test(json))&&!navigator.userActivation?.isActive)throw Error('Start a call from your own click in the view.');
  // Listening to the person starts only right after their own press in the view.
  if(type==='call-listen'&&/"on":true/.test(json)&&!navigator.userActivation?.isActive)throw Error('Ask by voice from your own press in the view.');
  // Copy, a sound and captions are the person's own: right after their press in the view, and never while an AI app's action runs.
  const pressed=!!navigator.userActivation?.isActive&&!actionReplies.size;
  if(type==='copy-text'&&!pressed)throw Error('Copy from your own press in the view.');
  const promise=vm.newPromise();pending.add(promise);
  // A picture is decoded here, in the frame: nothing leaves it (raster.mjs).
  // A document the person chose stays in the frame; the view reads it in bounded parts (text_file.mjs).
  const action=type==='copy-text'?copyText(JSON.parse(json).text):type==='play-sound'?playSound(JSON.parse(json),pressed):type==='call-caption'||type==='call-effects'||type==='call-camera'||type==='call-devices'?Promise.resolve().then(()=>invoke(type,{...JSON.parse(json),pressed})):type==='call-place'?placeCall(JSON.parse(json)):type==='image-put'?surface.images.put(JSON.parse(json)):type==='pick-image'?pickImage(root,JSON.parse(json)):type==='read-image'?readImage(JSON.parse(json)):type==='pick-text-file'?pickTextFile(root)
   :type==='pick-document'?pickDocument(root,JSON.parse(json)):type==='read-document'?readDocument(JSON.parse(json)):type==='drop-document'?dropDocument(JSON.parse(json))
   // A file the view hands the person is written here in parts, then given whole to the container, which asks the person.
   :type==='new-file'?newFile(JSON.parse(json)):type==='write-file'?writeFile(JSON.parse(json))
   :type==='save-file'?Promise.resolve().then(()=>invoke('save-file',finishFile(JSON.parse(json))))
   :Promise.resolve().then(()=>invoke(type,JSON.parse(json)));
  Promise.resolve(action).then(value=>{
   if(closed)return;deadline=Date.now()+15000;
   // An answer over the limit rejects the view's call, rather than leaving it waiting with nothing to say why.
   let text;try{text=boundedJSON(value);}catch(e){const error=vm.newError(e.message);promise.reject(error);error.dispose();return;}
   const result=vm.evalCode('JSON.parse('+JSON.stringify(text)+')');if(result.error){promise.reject(result.error);result.error.dispose();}else{promise.resolve(result.value);result.value.dispose();}
  },reason=>{if(closed)return;deadline=Date.now()+15000;const e=vm.newError(String(reason.message||reason));promise.reject(e);e.dispose();}).catch(e=>onError(e)).finally(()=>{if(!closed){pending.delete(promise);drain();promise.dispose();}});
  return promise.handle;
 });
 const dispose=()=>{if(closed)return;closed=true;resized.disconnect();moved.disconnect();cancelAnimationFrame(measuring);placed=null;removeEventListener('scroll',remeasure,{capture:true});removeEventListener('resize',remeasure);dropDocuments();dropPictures();dropSound();actionReplies.clear();for(const timer of timers)clearTimeout(timer);timers.clear();surface.dispose();for(const promise of pending)promise.dispose();pending.clear();vm.dispose();runtime.dispose();};
 try{
  const css=document.createElement('style');css.textContent=safeCSS(style);root.before(css);
  surface.markup(root,html);run(environment);run(script);
  return {dispose(){dispose();css.remove();},
   // Presentation fields only; the view's parameters and source mode stay as mounted.
   updateContext(value){if(closed)return;context={...context,...value};appearance(context);deliver('__deliverContext',[value]);},
   // An agent event the container pushes (rows it keeps current for the view's references): the view's onEvent handlers.
   agentEvent(value){if(closed)return;deliver('__deliverAgentEvent',[value]);},
   // The page's values changed ({values}): the view's onParameters handlers, then phemacast:parameters on its document.
   parametersChanged(value){if(closed)return;deliver('__deliverParameters',[value]);},
   // The call's state the container pushes (who is in, who speaks, what is on): the view's call.onState handlers.
   callState(value){if(closed)return;deliver('__deliverCall',[value]);},
   // An action the container asks for: the view's handler (actions.handle) runs it; resolves with its answer.
   action(id,name,input,by){return new Promise((resolve,reject)=>{
    if(closed||actionReplies.has(String(id))||actionReplies.size>=16){reject(Error(closed?'The view is not open; open its Browser window first.':'This view is busy with another action; try again in a moment.'));return;}
    actionReplies.set(String(id),json=>{let reply=null;try{reply=JSON.parse(json);}catch{}
     if(reply?.ok===true)resolve(reply.value===undefined?null:reply.value);
     else reject(Error(typeof reply?.error==='string'&&reply.error?reply.error:'The view could not take that action.'));});
    try{run('__deliverAction(...'+boundedJSON([String(id),String(name),input===undefined?null:input,String(by??'')])+')');}
    catch(e){actionReplies.delete(String(id));reject(e);}
   });},
   // The container asks the view to save its unsaved work (unsaved.onSave); resolves with {saved, reason}.
   save(id){return new Promise(resolve=>{
    if(closed||actionReplies.has(String(id))){resolve({saved:false,reason:closed?'The view closed before it saved.':'The view is already saving.'});return;}
    actionReplies.set(String(id),json=>{let reply=null;try{reply=JSON.parse(json);}catch{}
     resolve(reply?.value&&typeof reply.value==='object'?reply.value:{saved:false,reason:"The view couldn't save."});});
    try{run('__deliverSave('+boundedJSON(String(id))+')');}
    catch(e){actionReplies.delete(String(id));resolve({saved:false,reason:String(e.message||e)});}
   });},
   // Calls of the view's own still on their way, and AI actions it is still running: a picture now would be half-drawn.
   busy(){return closed?0:pending.size+actionReplies.size;},
   evaluate(code){deadline=Date.now()+15000;const r=vm.evalCode(code);if(r.error){const e=error(r.error);r.error.dispose();throw e;}const data=vm.dump(r.value);r.value.dispose();drain();return data;}};
 }catch(e){try{dispose();}catch{}throw e;}
}

// This is the only browser-facing channel. It supplies no credentials or URLs.
if(typeof window!=='undefined'){
 // failed: the view did not start. faulted: its own code threw, and no call of its has answered well since.
 let port=null,view=null,failed=false,faulted=false,sequence=0,operationTimeoutMs=35000,update=null;const pending=new Map();
 // The view's locale and its own script: the channel's own sentences reach it in its viewer's language unless its
 // script names them (channel_words.mjs).
 let locale='en',script='';const said=message=>channelText(message,locale,script);
 // The container asks the view to take an action (host.mjs AgentView#action); the reply carries the action's id.
 const answer=async data=>{
  if(typeof data.id!=='string'||!/^action-[0-9]+$/.test(data.id))return;
  const value=data.value&&typeof data.value==='object'?data.value:{};let reply;
  try{
   if(!view)throw Error(failed?'The view did not start; reload it.':'The view is still starting; try again in a moment.');
   const result=await view.action(data.id,typeof value.action==='string'?value.action:'',value.input,typeof value.by==='string'?value.by:'');
   const text=JSON.stringify(result===undefined?null:result)??'null';
   if(text.length>300000)throw Error("The action's input or answer exceeds its limit.");
   reply={ok:true,value:JSON.parse(text)};
  }catch(error){reply={ok:false,error:String(error?.message||error||'The view could not take that action.')};}
  port.postMessage({schema:PROTOCOL,type:'action-reply',id:data.id,...reply});
 };
 // The container asks for a picture of this view (host.mjs AgentView#preview), kept as its last known good one: only a
 // started, idle view that shows no error draws one (preview.mjs); the reply carries the request's own id.
 // The container asks the view to save (host.mjs AgentView#save); the reply carries the request's own id.
 const save=async data=>{
  if(typeof data.id!=='string'||!/^save-[0-9]+$/.test(data.id))return;
  const value=view?await view.save(data.id):{saved:false,reason:failed?'The view did not start; reload it.':'The view is still starting; try again in a moment.'};
  port.postMessage({schema:PROTOCOL,type:'save-reply',id:data.id,ok:true,value});
 };
 const preview=data=>{
  if(typeof data.id!=='string'||!/^preview-[0-9]+$/.test(data.id))return;let reply;
  try{
   const declined=previewState(document.querySelector('main'),{started:!!view,failed:failed||faulted,pending:pending.size+(view?.busy()||0)});
   if(declined)throw Error(declined);
   reply={ok:true,value:paintPreview(document,data.value&&typeof data.value==='object'?data.value:{})};
  }catch(error){reply={ok:false,error:String(error?.message||error||'This view did not draw a preview.')};}
  port.postMessage({schema:PROTOCOL,type:'preview-reply',id:data.id,...reply});
 };
 const invoke=(type,value)=>new Promise((resolve,reject)=>{const id='request-'+(++sequence);const timer=setTimeout(()=>{pending.delete(id);reject(Error(said(TIMED_OUT)));},PERSON_WAITS.includes(type)?PERSON_WAIT_MS:operationTimeoutMs);pending.set(id,{resolve,reject,timer});port.postMessage({schema:PROTOCOL,type,id,value});});
 const receive=async event=>{
  if(event.source!==parent||event.data?.schema!==PROTOCOL||event.data.type!=='connect'||event.ports.length!==1||port)return;
  removeEventListener('message',receive);port=event.ports[0];
  port.onmessage=event=>{const data=event.data;
   // A context change can arrive while the view is still starting; it is applied once the view exists.
   if(data?.schema===PROTOCOL&&data.type==='context'){if(typeof data.context?.locale==='string')locale=data.context.locale;if(view)view.updateContext(data.context);else update={...update,...data.context};return;}
   if(data?.schema===PROTOCOL&&data.type==='event'){if(view&&data.value?.schema==='phemacast:agent-event/1')view.agentEvent(data.value);return;}
   if(data?.schema===PROTOCOL&&data.type==='parameters'){if(view&&data.value?.values&&typeof data.value.values==='object')view.parametersChanged({values:data.value.values});return;}
   if(data?.schema===PROTOCOL&&data.type==='call'){if(view&&data.value&&typeof data.value==='object')view.callState(data.value);return;}
   if(data?.schema===PROTOCOL&&data.type==='action'){answer(data);return;}
   if(data?.schema===PROTOCOL&&data.type==='preview'){preview(data);return;}
   if(data?.schema===PROTOCOL&&data.type==='save'){save(data);return;}
   const request=pending.get(data?.id);if(!request)return;pending.delete(data.id);clearTimeout(request.timer);if(data.ok)faulted=false;data.ok?request.resolve(data.value):request.reject(Error(said(data.error)));};port.start();
  const spec=event.data.spec,context=event.data.context;
  if(typeof context?.locale==='string')locale=context.locale;if(typeof spec?.assets?.script?.text==='string')script=spec.assets.script.text;
  if(Number.isInteger(context.operationTimeoutMs)&&context.operationTimeoutMs>=1000&&context.operationTimeoutMs<=630000)operationTimeoutMs=context.operationTimeoutMs;
  try{view=await createConfinedRuntime(document.querySelector('main'),{script:spec.assets.script.text,style:spec.assets.style?.text||'',html:spec.html,keys:spec.keys,context,invoke,post:(type,value)=>port.postMessage({schema:PROTOCOL,type,value}),onError:error=>{faulted=true;const status=document.querySelector('[role=status]');if(status)status.textContent=error.message;}});if(update)view.updateContext(update);}
  catch(error){failed=true;document.querySelector('main').textContent=error.message;}
 };
 addEventListener('message',receive);parent.postMessage({schema:PROTOCOL,type:'ready'},'*');
 addEventListener('pagehide',()=>{view?.dispose();port?.close();for(const {timer}of pending.values())clearTimeout(timer);pending.clear();});
}
