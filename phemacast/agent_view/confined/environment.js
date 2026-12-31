/* Evaluated inside QuickJS only. All host crossings are bounded JSON strings. */
(()=>{
 const crossing=(method,args=[])=>JSON.parse(__surface(method,JSON.stringify(args))),nodes=new Map(),handlers=new Map();let next=0;
 const plainNode=value=>value instanceof Element?{node:value.__id}:value;
 const wrap=id=>id==null?null:(nodes.get(id)||new Element(id));
 const matrix=value=>value==null?null:{...value,inverse(){const {a,b,c,d,e,f}=this,k=a*d-b*c;return matrix({a:d/k,b:-b/k,c:-c/k,d:a/k,e:(c*f-d*e)/k,f:(b*e-a*f)/k});}};
 class Element{
  constructor(id){this.__id=id;nodes.set(id,this);this.dataset=new Proxy({},{get:(_,key)=>crossing('getAttr',[id,'data-'+String(key).replace(/[A-Z]/g,c=>'-'+c.toLowerCase())]),set:(_,key,value)=>{crossing('attr',[id,'data-'+String(key).replace(/[A-Z]/g,c=>'-'+c.toLowerCase()),value]);return true;},deleteProperty:(_,key)=>{crossing('removeAttr',[id,'data-'+String(key).replace(/[A-Z]/g,c=>'-'+c.toLowerCase())]);return true;}});
   this.style=new Proxy({},{set:(_,key,value)=>{crossing('style',[id,key,value]);return true;},get:(_,key)=>key==='setProperty'?((name,value)=>crossing('attr',[id,'style',name+':'+value])):undefined});
   this.classList={add:(...names)=>crossing('class',[id,'add',...names]),remove:(...names)=>crossing('class',[id,'remove',...names]),toggle:(...names)=>crossing('class',[id,'toggle',...names]),contains:name=>crossing('class',[id,'contains',name])};
  }
  setAttribute(name,value){crossing('attr',[this.__id,name,value]);}getAttribute(name){return crossing('getAttr',[this.__id,name]);}hasAttribute(name){return this.getAttribute(name)!==null;}removeAttribute(name){crossing('removeAttr',[this.__id,name]);}
  querySelector(selector){return wrap(crossing('query',[this.__id,selector]));}querySelectorAll(selector){return crossing('queryAll',[this.__id,selector]).map(wrap);}closest(selector){return wrap(crossing('closest',[this.__id,selector]));}matches(selector){return crossing('matches',[this.__id,selector]);}
  contains(other){return !!other&&crossing('contains',[this.__id,other.__id]);}
  append(...items){crossing('append',[this.__id,...items.map(plainNode)]);}prepend(...items){crossing('prepend',[this.__id,...items.map(plainNode)]);}replaceChildren(...items){crossing('replaceChildren',[this.__id,...items.map(plainNode)]);}replaceWith(...items){crossing('replaceWith',[this.__id,...items.map(plainNode)]);}after(...items){crossing('after',[this.__id,...items.map(plainNode)]);}before(...items){crossing('before',[this.__id,...items.map(plainNode)]);}remove(){crossing('remove',[this.__id]);}
  get content(){return wrap(crossing('content',[this.__id]));}get firstElementChild(){return this.children[0]||null;}get nodeType(){return 1;}get children(){return crossing('children',[this.__id]).map(wrap);}get options(){return crossing('options',[this.__id]).map(wrap);}get parentNode(){return wrap(crossing('parent',[this.__id]));}get parentElement(){return this.parentNode;}
  get innerHTML(){return crossing('get',[this.__id,'innerHTML']);}set innerHTML(value){crossing('html',[this.__id,value]);}
  getBoundingClientRect(){return crossing('rect',[this.__id]);}getScreenCTM(){return matrix(crossing('matrix',[this.__id]));}createSVGPoint(){return {x:0,y:0,matrixTransform(m){return {x:m.a*this.x+m.c*this.y+m.e,y:m.b*this.x+m.d*this.y+m.f};}};}
  focus(){crossing('focus',[this.__id]);}
  // A canvas draws pictures the view put, each stretched over a grid of points (raster.mjs).
  drawMesh(spec){return crossing('drawMesh',[this.__id,spec]);}
  // A chart's grid and series as class-tagged paths and texts, every panel in one call (paths.mjs); each frame's canvas goes as its id.
  drawPaths(frames){return crossing('drawPaths',[this.__id,(Array.isArray(frames)?frames:[]).map(f=>({...f,canvas:f?.canvas?.__id??null}))]);}
  addEventListener(type,fn){const id='event-'+(++next);handlers.set(id,{fn,node:this,type});crossing('listen',[this.__id,type,id]);}
  removeEventListener(type,fn){for(const [id,h]of handlers)if(h.node===this&&h.type===type&&h.fn===fn){crossing('unlisten',[this.__id,type,id]);handlers.delete(id);}}
 }
 for(const key of 'textContent id className lang title value type checked selected disabled hidden open required multiple tabIndex min max step name placeholder pattern maxLength rows cols scrollLeft scrollTop'.split(' '))Object.defineProperty(Element.prototype,key,{get(){return crossing('get',[this.__id,key]);},set(value){crossing('set',[this.__id,key,value]);}});
 for(const key of 'clientWidth clientHeight offsetWidth offsetHeight scrollHeight scrollWidth tagName nodeName isConnected selectionStart selectionEnd'.split(' '))Object.defineProperty(Element.prototype,key,{get(){return crossing('get',[this.__id,key]);}});
 for(const type of ['click','change','input','submit','toggle'])Object.defineProperty(Element.prototype,'on'+type,{set(fn){if(this['__on'+type])this.removeEventListener(type,this['__on'+type]);this['__on'+type]=fn;if(typeof fn==='function')this.addEventListener(type,fn);}});
 const root=wrap(1),documentHandlers=new Map();
 globalThis.document={createElement:tag=>wrap(crossing('create',[String(tag).toLowerCase()])),createElementNS:(ns,tag)=>wrap(crossing('createNS',[ns,tag])),createTextNode:text=>wrap(crossing('text',[text])),querySelector:s=>root.querySelector(s),querySelectorAll:s=>root.querySelectorAll(s),body:root,documentElement:root,visibilityState:'visible',addEventListener(type,fn){const listeners=documentHandlers.get(type)||new Set();listeners.add(fn);documentHandlers.set(type,listeners);},removeEventListener(type,fn){documentHandlers.get(type)?.delete(fn);},dispatchEvent(event){for(const fn of documentHandlers.get(event.type)||[])fn(event);return true;}};
 globalThis.CustomEvent=class{constructor(type,{detail}={}){this.type=type;this.detail=detail;}};
 globalThis.Option=function(text,value){const node=document.createElement('option');node.textContent=text;node.value=value;return node;};
 globalThis.HTMLElement=globalThis.Element=Element;
 globalThis.__deliverEvent=(id,event)=>{const handler=handlers.get(id);if(handler)handler.fn({...event,target:wrap(event.target),currentTarget:wrap(event.currentTarget),relatedTarget:wrap(event.relatedTarget),preventDefault(){},stopPropagation(){}});};
 globalThis.Intl={NumberFormat:function(locale,options){return {format:value=>__format('number',JSON.stringify([locale,options,value])),resolvedOptions:()=>JSON.parse(__format('numberOptions',JSON.stringify([locale,options])))};},DateTimeFormat:function(locale,options){return {format:value=>__format('date',JSON.stringify([locale,options,Number(value??Date.now())])),formatToParts:value=>JSON.parse(__format('parts',JSON.stringify([locale,options,Number(value)]))),resolvedOptions:()=>JSON.parse(__format('dateOptions',JSON.stringify([locale,options])))};},supportedValuesOf:key=>JSON.parse(__format('supported',JSON.stringify([key])))};
 globalThis.crypto=Object.freeze({randomUUID:()=>__random()});
 globalThis.console=Object.freeze({log(){},warn(){},error(){},info(){}});
 const timers=new Map();globalThis.setTimeout=(fn,ms=0)=>{const id='timer-'+(++next);timers.set(id,fn);__timer(id,Math.min(30000,Math.max(0,Number(ms))));return id;};globalThis.clearTimeout=id=>{timers.delete(id);};globalThis.__deliverTimer=id=>{const fn=timers.get(id);timers.delete(id);fn?.();};
 // A presentation change (such as the container's theme) updates context and tells the view on document.
 let context=JSON.parse(__context());
 globalThis.__deliverContext=value=>{context={...context,...value};document.dispatchEvent(new CustomEvent('phemacast:context',{detail:context}));};
 // Agent events the container pushes (phemacast:agent-event/1, such as rows it keeps current for a reference): each
 // handler the view gave onEvent runs; one that throws doesn't stop the others, and its error is reported after them.
 const agentHandlers=new Set();
 globalThis.__deliverAgentEvent=value=>{let failure=null;for(const fn of [...agentHandlers]){try{fn(value);}catch(e){failure=failure||e;}}if(failure)throw failure;};
 // The page's values as they change ({values}, as parameters() answers them): each handler the view gave onParameters
 // runs, then phemacast:parameters on document, as a presentation change does; a handler that throws doesn't stop the rest.
 const parameterHandlers=new Set();
 globalThis.__deliverParameters=value=>{let failure=null;for(const fn of [...parameterHandlers]){try{fn(value);}catch(e){failure=failure||e;}}
  document.dispatchEvent(new CustomEvent('phemacast:parameters',{detail:value}));if(failure)throw failure;};
 // A call (the container's call.mjs): the view asks to join, change or leave a room and marks where the tiles go; the
 // container holds the media and draws the tiles. The view hears only the call's state, through onState.
 const callHandlers=new Set();let callState={status:'idle',host:null,me:null,people:[],placed:false};
 globalThis.__deliverCall=value=>{callState=value;let failure=null;for(const fn of [...callHandlers]){try{fn(value);}catch(e){failure=failure||e;}}if(failure)throw failure;};
 // Actions the container asks the view to take (actions.handle). The view's own function runs each one, and its answer
 // leaves as bounded JSON through __actionReply (frame.mjs).
 const actions=new Map();
 const actionReply=(id,reply)=>{let text;try{text=JSON.stringify(reply);}catch(e){text=JSON.stringify({ok:false,error:'The view answered with something that is not data.'});}__actionReply(id,text);};
 globalThis.__deliverAction=(id,name,input,by)=>{
  const fn=actions.get(name);
  if(!fn){actionReply(id,{ok:false,error:"This view doesn't take that action."});return;}
  Promise.resolve().then(()=>fn(input,{by})).then(value=>actionReply(id,{ok:true,value:value===undefined?null:value}),
   error=>actionReply(id,{ok:false,error:String(error&&error.message||error||'The view could not take that action.')}));
 };
 // Unsaved work: the view says what is unsaved (unsaved.set) and gives its own save step (unsaved.onSave); the container
 // asks the person before it closes the view, and asks the view to save through __deliverSave. Its answer leaves through
 // __actionReply under the save's own id.
 let unsaved=null,saver=null;
 const tellUnsaved=()=>{try{__operation('unsaved',JSON.stringify(unsaved?{what:unsaved,canSave:!!saver}:null)).catch(()=>{});}catch(e){}};
 // What closing removes (keeps.set): content the view keeps in its window, which goes with it; the container asks first.
 let keeps=null;
 const tellKeeps=()=>{try{__operation('keeps',JSON.stringify(keeps?{what:keeps}:null)).catch(()=>{});}catch(e){}};
 globalThis.__deliverSave=id=>{
  if(!saver){actionReply(id,{ok:true,value:{saved:false,reason:'Open this view to save it.'}});return;}
  Promise.resolve().then(()=>saver()).then(value=>{const saved=!(value&&typeof value==='object'&&value.saved===false);if(saved)unsaved=null;
   actionReply(id,{ok:true,value:saved?{saved:true}:{saved:false,reason:String(value.reason||'')}});},
   error=>actionReply(id,{ok:true,value:{saved:false,reason:String(error&&error.message||error||'')}}));
 };
 const takenKeys=Object.freeze(JSON.parse(typeof __keys==='function'?__keys():'[]'));
 globalThis.phemacastAgentView=Object.freeze({get context(){return context;},requestKey:()=>__random(),
  // The keys this view takes from the browser (its release's phemacast:keys): an empty list where the frame takes none.
  keys:takenKeys,
  onEvent:fn=>{if(typeof fn!=='function')throw Error('Give onEvent a function');agentHandlers.add(fn);return ()=>{agentHandlers.delete(fn);};},
  onParameters:fn=>{if(typeof fn!=='function')throw Error('Give onParameters a function');parameterHandlers.add(fn);return ()=>{parameterHandlers.delete(fn);};},invoke:value=>__operation('invoke',JSON.stringify(value)),pickImage:options=>__operation('pick-image',JSON.stringify(options&&typeof options==='object'?{maxEdge:options.maxEdge}:{})),readImage:(file,options)=>__operation('read-image',JSON.stringify({file:String(file??''),maxEdge:options&&typeof options==='object'?options.maxEdge:undefined})),pickTextFile:()=>__operation('pick-text-file','{}'),pickDocument:()=>__operation('pick-document','{}'),pickGraphFile:()=>__operation('pick-document','{"kind":"graph"}'),readDocument:(file,part)=>__operation('read-document',JSON.stringify({file:String(file??''),part})),dropDocument:file=>__operation('drop-document',JSON.stringify({file:String(file??'')})),newFile:(name,type,size)=>__operation('new-file',JSON.stringify({name:String(name??''),type:String(type??''),size:Number(size)})),writeFile:(file,part,content)=>__operation('write-file',JSON.stringify({file:String(file??''),part:Number(part),content_base64:String(content??'')})),saveFile:(file,options)=>__operation('save-file',JSON.stringify({file:String(file??''),...(options?.open===true?{open:true}:{})})),playSound:value=>__operation('play-sound',JSON.stringify(value?.stop===true?{stop:true}:value&&typeof value==='object'&&!value.ready?{data:String(value.data??'')}:{ready:true})),copyText:text=>__operation('copy-text',JSON.stringify({text:String(text??'')})),setMode:value=>__operation('set-mode',JSON.stringify(value)),status:value=>__operation('status',JSON.stringify(value)),setPresentation:value=>__operation('presentation',JSON.stringify(value)),
  parameters:()=>__operation('parameters','{}'),setParameters:value=>__operation('set-parameters',JSON.stringify(value)),
  panels:()=>__operation('panels','{}'),openLink:url=>__operation('open-link',JSON.stringify({url:String(url??'')})),openPhema:key=>__operation('open-phema',JSON.stringify({key:String(key??'')})),
  // Points the person holds for one resource this view's own agent keeps, such as a bid: the container asks the person
  // first and answers {id, points, until, status}, or refuses.
  allowAgent:value=>__operation('allow-agent',JSON.stringify(value&&typeof value==='object'?{resource:value.resource,resourceName:value.resourceName,agentId:value.agentId,agentName:value.agentName,allow:value.allow}:{})),
  holdPoints:value=>__operation('hold-points',JSON.stringify(value&&typeof value==='object'?{agentId:value.agentId,resource:value.resource,points:value.points,until:value.until,payeeAgentId:value.payeeAgentId,payeeName:value.payeeName}:{})),
  // Where else this page is offered (places), opening one from the person's click (openPlace), and one of this page's
  // own references sent to the program at one of them (invokeAt; T-CC2): the container decides nothing of the call.
  places:()=>__operation('places','{}'),openPlace:key=>__operation('open-place',JSON.stringify({key:String(key??'')})),invokeAt:(key,value)=>__operation('invoke-at',JSON.stringify({key:String(key??''),request:value})),panelParameters:panel=>__operation('panel-parameters',JSON.stringify({panel})),setPanelParameters:(panel,values)=>__operation('set-panel-parameters',JSON.stringify({panel,values})),
  saveSnapshot:value=>__operation('save-snapshot',JSON.stringify(value)),snapshots:()=>__operation('snapshots','{}'),readSnapshot:id=>__operation('read-snapshot',JSON.stringify({id})),
  schedule:value=>__operation('schedule',JSON.stringify(value)),runs:()=>__operation('runs','{}'),runNow:value=>__operation('run-now',JSON.stringify(value)),stopRun:value=>__operation('stop-run',JSON.stringify(value)),
  notify:Object.freeze({destinations:()=>__operation('notify-destinations','{}')}),
  images:Object.freeze({put:value=>__operation('image-put',JSON.stringify(value)),drop:(...ids)=>{crossing('imageDrop',ids);}}),
  call:Object.freeze({join:value=>__operation('call-join',JSON.stringify(value&&typeof value==='object'?{server:value.server,ticket:value.ticket,microphone:value.microphone,camera:value.camera}:{})),
   set:value=>__operation('call-set',JSON.stringify(value&&typeof value==='object'?value:{})),leave:()=>__operation('call-leave','{}'),
   // Call speech: the container listens to the person and answers the text, or reads a text aloud with this device's voice.
   listen:value=>__operation('call-listen',JSON.stringify({on:value?.on===true,...(typeof value?.language==='string'?{language:value.language}:{})})),
   // Captions that keep listening, from the person's own press; the lines come in the call's state (captions).
   caption:value=>__operation('call-caption',JSON.stringify(value&&typeof value==='object'?{on:value.on===true,wait:value.wait===true,language:value.language,with:value.with,company:value.company,through:value.through}:{on:false})),
   say:value=>__operation('call-say',JSON.stringify(value?.stop===true?{stop:true}:{text:typeof value?.text==='string'?value.text:'',lang:typeof value?.lang==='string'?value.lang:''})),
   // Background and noise: the container's own panel, from the person's own press; the state says what is on (effects).
   effects:value=>__operation('call-effects',JSON.stringify({open:value?.open===true})),
   // Cameras: the container's own list of this device's cameras, from the person's own press; the state says how many (cameras).
   camera:value=>__operation('call-camera',JSON.stringify({open:value?.open===true})),
   // Microphones and speakers: the container's own list of one kind, from the person's own press; the state says how many
   // of each there are (microphones, speakers) and which one was taken away (unplugged).
   devices:value=>__operation('call-devices',JSON.stringify({open:value?.open===true,kind:value?.kind==='speaker'?'speaker':'microphone'})),
   // The call's pictures, in a room of their own beside the voices: show this person's camera or screen, or watch the others'.
   video:value=>__operation('call-video',JSON.stringify(value&&typeof value==='object'?{server:value.server,ticket:value.ticket,camera:value.camera,screen:value.screen,watch:value.watch}:{})),
   // One element: every picture in it, as a grid. A list of {element, key, what}: each picture over its own element, where
   // what is camera or screen and key is the person's key in the call's state.
   place:where=>__operation('call-place',JSON.stringify(Array.isArray(where)?{pictures:where.filter(item=>item?.element?.__id).map(item=>({node:item.element.__id,key:String(item.key??''),what:item.what==='screen'?'screen':'camera'}))}:{node:where&&where.__id?where.__id:null})),
   get state(){return callState;},onState:fn=>{if(typeof fn!=='function')throw Error('Give onState a function');callHandlers.add(fn);return ()=>{callHandlers.delete(fn);};}}),
  kept:Object.freeze({read:key=>__operation('kept-read',JSON.stringify({key})),write:(key,value)=>__operation('kept-write',JSON.stringify({key,value})),drop:key=>__operation('kept-drop',JSON.stringify({key}))}),
  actions:Object.freeze({handle:(name,fn)=>{if(typeof name!=='string'||!/^[a-z][a-z0-9_]{0,63}$/.test(name)||typeof fn!=='function')throw Error('Name the action and give it a function');actions.set(name,fn);}}),
  unsaved:Object.freeze({set:value=>{const what=value&&typeof value==='object'?String(value.what??'').replace(/\s+/g,' ').trim().slice(0,120):'';unsaved=value&&what?what:null;tellUnsaved();},
   onSave:fn=>{if(fn!==null&&typeof fn!=='function')throw Error('Give onSave a function');saver=fn;if(unsaved)tellUnsaved();}}),
  keeps:Object.freeze({set:value=>{const what=value&&typeof value==='object'?String(value.what??'').replace(/\s+/g,' ').trim().slice(0,120):'';keeps=value&&what?what:null;tellKeeps();}})});
})();
