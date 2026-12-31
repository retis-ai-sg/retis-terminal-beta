/** Versioned generic host. Application content still comes from its publisher. */
import {AgentViewNode} from './node.mjs';
import {CompositionViewChannel} from './composition-channel.mjs';
// The media client calls use (call-client.mjs), captured with this host release: its size and digest are set at capture
// (host_releases.py, esbuild --define), so the host loads only those exact bytes, and only when a call starts.
const CALL_CLIENT=typeof PHEMACAST_CALL_CLIENT==='undefined'?null:PHEMACAST_CALL_CLIENT;
export function callClientLoader(hostRelease,client=CALL_CLIENT){
 if(!client||!/^[a-f0-9]{64}$/.test(hostRelease||'')||!/^[a-f0-9]{64}$/.test(client.digest||''))return null;
 let loading=null;
 return ()=>loading??=(async()=>{
  const path='/api/agent-view-host-releases/'+hostRelease+'/call-client.mjs';
  const response=await fetch(path,{credentials:'omit',redirect:'error',cache:'force-cache'});if(!response.ok)throw Error('The call client is unavailable.');
  const bytes=new Uint8Array(await response.arrayBuffer());
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(b=>b.toString(16).padStart(2,'0')).join('');
  if(bytes.length!==client.bytes||hash!==client.digest)throw Error('The call client changed.');
  // The same content-addressed route checks the file again on every read, as it does for host.mjs. A page shown under a
  // proxy's path imported this host under it, and a module import is not rewritten as a fetch is: use the same path.
  const own=new URL(import.meta.url),host='/api/agent-view-host-releases/'+hostRelease+'/host.mjs';
  return import(own.pathname.endsWith(host)?own.origin+own.pathname.slice(0,-host.length)+path:path);
 })().catch(error=>{loading=null;throw error;});
}
// A call's background and noise effects (call-effects.mjs), captured with this host release beside the files they use
// (call-effects/), loaded only when the person turns one on: the host checks the module's size and digest as it does the
// call client's, and the module checks its WebAssembly and model the same way.
const CALL_EFFECTS=typeof PHEMACAST_CALL_EFFECTS==='undefined'?null:PHEMACAST_CALL_EFFECTS;
export function callEffects(hostRelease,effects=CALL_EFFECTS,keep=null){
 if(!effects||!/^[a-f0-9]{64}$/.test(hostRelease||'')||!/^[a-f0-9]{64}$/.test(effects.digest||''))return null;
 const own=new URL(import.meta.url),host='/api/agent-view-host-releases/'+hostRelease+'/host.mjs',folder='/api/agent-view-host-releases/'+hostRelease+'/call-effects/';
 // A page shown under a proxy's path imported this host under it: its effects' files are under the same path.
 const base=(own.pathname.endsWith(host)?own.origin+own.pathname.slice(0,-host.length):own.origin)+folder;
 let loading=null;
 const loader=()=>loading??=(async()=>{
  const response=await fetch(base+'call-effects.mjs',{credentials:'omit',redirect:'error',cache:'force-cache'});if(!response.ok)throw Error('The call effects are unavailable.');
  const bytes=new Uint8Array(await response.arrayBuffer());
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(b=>b.toString(16).padStart(2,'0')).join('');
  if(bytes.length!==effects.bytes||hash!==effects.digest)throw Error('The call effects changed.');
  return import(base+'call-effects.mjs');
 })().catch(error=>{loading=null;throw error;});
 return {loader,base,...(keep?{keep}:{})};
}
// The host's own words, in the viewer's language (walk of 2026-11-18: a Chinese Terminal showed them in English).
const WORDS={lost:{en:'This view lost its Phema connection.','zh-Hant':'此畫面與 Phema 的連線已中斷。','zh-Hans':'此画面与 Phema 的连接已中断。',
  ja:'このビューは Phema との接続を失いました。',es:'Esta vista perdió su conexión con el Phema.',fr:'Cette vue a perdu sa connexion au Phema.'},
 reload:{en:'Reload view','zh-Hant':'重新載入畫面','zh-Hans':'重新载入画面',ja:'ビューを再読み込み',es:'Recargar vista',fr:'Recharger la vue'},
 // A view's wait until it connects counts its seconds (release 0.3.1, W15).
 loading:{en:'Loading… {0} s','zh-Hant':'載入中… {0} 秒','zh-Hans':'加载中… {0} 秒',ja:'読み込み中… {0} 秒',es:'Cargando… {0} s',fr:'Chargement… {0} s'},
 // The channel's reasons a view could not start, shown under the banner or in place of the view.
 'The selected Phema has changed or closed. Reload this view.':{'zh-Hant':'所選的 Phema 已變更或關閉。請重新載入此畫面。','zh-Hans':'所选的 Phema 已更改或关闭。请重新载入此画面。',
  ja:'選択した Phema が変更されたか、閉じられました。このビューを再読み込みしてください。',es:'El Phema seleccionado cambió o se cerró. Vuelve a cargar esta vista.',fr:'Le Phema sélectionné a changé ou a été fermé. Rechargez cette vue.'},
 'The Phema did not finish initializing. Reload this view.':{'zh-Hant':'Phema 尚未完成初始化。請重新載入此畫面。','zh-Hans':'Phema 尚未完成初始化。请重新载入此画面。',
  ja:'Phema の初期化が完了しませんでした。このビューを再読み込みしてください。',es:'El Phema no terminó de inicializarse. Vuelve a cargar esta vista.',fr:'Le Phema n’a pas fini de s’initialiser. Rechargez cette vue.'},
 'The Phema could not initialize.':{'zh-Hant':'Phema 無法初始化。','zh-Hans':'Phema 无法初始化。',
  ja:'Phema を初期化できませんでした。',es:'El Phema no pudo inicializarse.',fr:'Le Phema n’a pas pu s’initialiser.'},
 // The channel's reasons an open view stopped (composition-channel.mjs).
 'The Phema source mode changed. Reload this view.':{'zh-Hant':'Phema 的來源模式已變更。請重新載入此畫面。','zh-Hans':'Phema 的来源模式已更改。请重新载入此画面。',
  ja:'Phema のソースモードが変更されました。このビューを再読み込みしてください。',es:'El modo de origen del Phema cambió. Vuelve a cargar esta vista.',fr:'Le mode de source du Phema a changé. Rechargez cette vue.'},
 'The Phema changed. Reload this view before another operation.':{'zh-Hant':'Phema 已變更。請先重新載入此畫面，再進行其他操作。','zh-Hans':'Phema 已更改。请先重新载入此画面，再进行其他操作。',
  ja:'Phema が変更されました。次の操作の前にこのビューを再読み込みしてください。',es:'El Phema cambió. Vuelve a cargar esta vista antes de otra operación.',fr:'Le Phema a changé. Rechargez cette vue avant une autre opération.'},
 'The mounted parameters or generation changed. Reload this view before another operation.':{'zh-Hant':'此畫面所用的參數已變更，或頁面已重新執行。請先重新載入此畫面，再進行其他操作。',
  'zh-Hans':'此画面所用的参数已更改，或页面已重新运行。请先重新载入此画面，再进行其他操作。',ja:'このビューのパラメーターが変更されたか、ページが再実行されました。次の操作の前にこのビューを再読み込みしてください。',
  es:'Los parámetros de esta vista cambiaron o la página se volvió a ejecutar. Vuelve a cargar esta vista antes de otra operación.',fr:'Les paramètres de cette vue ont changé ou la page a été réexécutée. Rechargez cette vue avant une autre opération.'},
 'The Terminal did not apply the parameter values. Reload this view.':{'zh-Hant':'終端未套用這些參數值。請重新載入此畫面。','zh-Hans':'终端未应用这些参数值。请重新载入此画面。',
  ja:'ターミナルはパラメーター値を適用しませんでした。このビューを再読み込みしてください。',es:'El terminal no aplicó los valores de los parámetros. Vuelve a cargar esta vista.',fr:'Le terminal n’a pas appliqué les valeurs des paramètres. Rechargez cette vue.'},
 // Two reasons a view could not start that read as code to people (release 0.3.1, P6, #1053): the page differs from what
 // was saved (composition-channel.mjs verify), and the host no longer holds the view's review (node.mjs REVIEW_GONE). Only
 // what people see changes: the channel and the host still throw the English, which views such as the Designer check.
 'The mounted reference differs from the declared owner view.':{en:'This page can\'t be restored as it was saved. Open it again from New Data Browser.',
  'zh-Hant':'這一頁無法照儲存時的樣子還原，請從『新增資料瀏覽器』重新開啟。','zh-Hans':'这一页无法按保存时的样子还原，请从“新建数据浏览器”重新打开。',
  ja:'このページは保存したときの状態に戻せません。「新規データブラウザー」からもう一度開いてください。',
  es:'Esta página no se puede restaurar como se guardó. Vuelve a abrirla desde Nuevo explorador de datos.',
  fr:'Cette page ne peut pas être restaurée telle qu’elle a été enregistrée. Rouvrez-la depuis Nouveau navigateur de données.'},
 'Review unavailable for this user/window.':{en:'This block could not load just now. Reload the view.',
  'zh-Hant':'這個區塊暫時無法載入，請重新載入畫面。','zh-Hans':'这个区块暂时无法载入，请重新载入画面。',
  ja:'このブロックは今は読み込めませんでした。ビューを再読み込みしてください。',es:'Este bloque no se pudo cargar ahora. Vuelve a cargar la vista.',
  fr:'Ce bloc n’a pas pu se charger pour l’instant. Rechargez la vue.'}};
/** The host's own words (`WORDS`), in the viewer's language; any other text as it came. */
const NOT_STARTED='The Phema did not finish initializing. Reload this view.';
export const say=(word,locale)=>{const code=String(locale||'en'),words=Object.hasOwn(WORDS,word)?WORDS[word]:null;if(!words)return word;
 return words[/^zh[-_](hant|tw|hk|mo)/i.test(code)?'zh-Hant':/^zh/i.test(code)?'zh-Hans':code.slice(0,2).toLowerCase()]||words.en||word;};

/** The root of an open view announces this (bubbling) a second after the view's calls have all answered: a good
 * moment for its container to ask the handle's `preview(limits)` for a picture to keep. */
export const VIEW_SETTLED='phemacast:agent-view-settled';
/** This host counts a view's loading line itself until the view connects, going on from the container's `loadingSince`
 * (release 0.3.1, W15): the container's own line may give way to it. */
export const COUNTS_LOADING=true;
/** The root of an open view announces this (bubbling) when what the view says is unsaved changes; `detail` is
 * {what, canSave} or null. The container asks the handle's `unsaved()` and `save()` before it closes the view. */
export const VIEW_UNSAVED='phemacast:agent-view-unsaved';
/** The root of an open view announces this (bubbling) when what the view says closing it removes changes; `detail` is
 * {what} or null. The container asks the handle's `keeps()` before it closes the view, and asks the person first. */
export const VIEW_KEEPS='phemacast:agent-view-keeps';

// `viewTitle()` names the view as the container shows it (its window's title, in the viewer's language), for the
// container's own cards about the view, such as the save card.
// `placeInstance(key)`: the container's instance of the same page at another of the view's places, for a call sent there
// (`invokeAt`, place-calls.mjs); the view's composition channel is made over it as over the view's own instance.
// `speech`: the container's speech-to-text adapter for call speech ({transcribe}), when this computer has one (W1).
// `loadingSince`: when the container's own loading line began counting (Date.now()), so the view's count goes on from it.
export function mountAgentView(root,reference,context,{request,presentation,compositionContext,onPresentation,openPhema,places,openPlace,placeInstance,hostRelease,runtimeDigest,startTimeoutMs,call,viewTitle,speech,loadingSince}){
 Object.assign(root.style,{display:'flex',flexDirection:'column',flex:'1',minHeight:'0',overflow:'hidden'});
 const target=root.querySelector('[data-agent-view-host]');
 Object.assign(target.style,{height:'100%',flex:'1',minHeight:'0'});
 const status=document.createElement('p');status.setAttribute('role','status');target.append(status);
 let closed=false,settling=null;
 // One counting line from the first moment until the view connects (release 0.3.1, W15, #960, #990): the frame's load is
 // not the view's start, which is when its port arrives (the host's 'Connected'); a view whose script was still starting
 // showed a blank page with no line.
 let counting=null,connected=false,since=Date.now();
 const count=()=>{status.textContent=say('loading',presentation(root,context).locale).replace('{0}',String(Math.max(0,Math.floor((Date.now()-since)/1000))));};
 const stopCount=()=>{clearInterval(counting);counting=null;};
 const startCount=from=>{stopCount();connected=false;since=from;status.hidden=false;count();if(!status.isConnected)target.prepend(status);
  counting=setInterval(()=>{if(closed)stopCount();else count();},1000);};
 const settled=()=>{clearTimeout(settling);settling=setTimeout(()=>{if(!closed&&root.isConnected)root.dispatchEvent(new CustomEvent(VIEW_SETTLED,{bubbles:true}));},1000);};
 // When the view's Phema link can't be reconnected, offer one remount of the same reference.
 const stale=document.createElement('div'),note=document.createElement('span'),reload=document.createElement('button');
 stale.setAttribute('role','status');
 Object.assign(stale.style,{display:'none',alignItems:'center',gap:'8px',padding:'4px 8px',fontSize:'12px',borderBottom:'1px solid currentColor'});
 // A view that didn't start offers the same Reload view under its reason (release 0.3.1, S6, #731): the panel was dead
 // until the whole window reloaded.
 const retry=document.createElement('button');
 const label=()=>{const locale=presentation(root,context).locale;note.textContent=say('lost',locale);reload.textContent=retry.textContent=say('reload',locale);};
 label();reload.type=retry.type='button';
 for(const button of [reload,retry])Object.assign(button.style,{font:'inherit',color:'inherit',background:'transparent',border:'1px solid currentColor',borderRadius:'4px',padding:'2px 8px',cursor:'pointer'});
 stale.append(note,reload);target.parentNode.insertBefore(stale,target);
 // Calls: the container's own adapter, else the media client captured with this host release; none, and a view's call is refused.
 const client=call?.client||callClientLoader(hostRelease);
 const node=new AgentViewNode(target,{request,context:presentation(root,context),hostRelease,runtimeDigest,onPresentation,openPhema,places,openPlace,startTimeoutMs,onSettled:settled,
  ...(typeof viewTitle==='function'?{viewTitle}:{}),
  call:client?{client,...(call?.consent?{consent:call.consent}:{}),...(call?.allowKeep?{allowKeep:call.allowKeep}:{}),...(call?.speech||speech?{speech:call?.speech||speech}:{}),
   // Background and noise: the container's own, else this release's; `call.keep` keeps the choice for an app's window.
   ...((call?.effects||callEffects(hostRelease,undefined,call?.keep))?{effects:call?.effects||callEffects(hostRelease,undefined,call?.keep)}:{})}:null,
  onUnsaved:state=>{if(!closed&&root.isConnected)root.dispatchEvent(new CustomEvent(VIEW_UNSAVED,{bubbles:true,detail:state?{...state}:null}));},
  onKeeps:state=>{if(!closed&&root.isConnected)root.dispatchEvent(new CustomEvent(VIEW_KEEPS,{bubbles:true,detail:state?{...state}:null}));},
  ...(compositionContext?{compositionChannel:value=>new CompositionViewChannel({...compositionContext(root,value),reference:value,onStale:()=>{if(!closed)stale.style.display='flex';}})}:{}),
  // A place's channel: the same request adapter and place in the page, over that place's instance; it reads none of
  // this window's page values or other panels.
  ...(compositionContext&&typeof placeInstance==='function'?{placeInstance,placeChannel:(value,instance)=>{const {request,prefix}=compositionContext(root,value);
   return new CompositionViewChannel({request,prefix,reference:value,instance:()=>instance});}}:{}),
  // Mounting replaces the target's children; bring the status back when it has something to say.
  onStatus:value=>{
   if(value==='Connected'){connected=true;stopCount();status.hidden=true;settled();return;}
   // The frame loaded: the line goes on counting until the view connects (it may connect first).
   if(value==='Mounted'){if(!connected&&!status.hidden&&!status.isConnected)target.prepend(status);return;}
   stopCount();status.textContent=value;status.hidden=false;if(!status.isConnected)target.prepend(status);}});
 // A page that didn't finish its start in time is tried once more by itself first: its container is often still opening
 // it. Any other reason, and a second time, shows the reason with Reload view.
 let retried=false,first=Number.isFinite(loadingSince)&&loadingSince<=Date.now()?loadingSince:null;
 const mount=from=>{const began=from??first??Date.now();first=null;retry.remove();startCount(began);
  return node.reload(reference).then(done=>{retried=false;return done;},error=>{if(closed)return;
  if(error?.message===NOT_STARTED&&!retried){retried=true;return mount(began);}
  retried=false;stopCount();target.replaceChildren(status);status.hidden=false;status.textContent=say(error.message,presentation(root,context).locale);status.after(retry);});};
 reload.addEventListener('click',()=>{stale.style.display='none';mount();});
 retry.addEventListener('click',()=>mount());
 // The container announces a presentation change (such as its theme); the open view follows without remounting.
 const follow=()=>{if(!closed){node.updateContext(presentation(root,context));label();}};
 addEventListener('phemacast:presentation-changed',follow);
 mount();
 // A picture the view's own frame draws of itself (AgentView#preview), covering the view's frame: refused while the
 // view is starting, shows a host status or has lost its Phema link.
 const preview=limits=>closed||!status.hidden||stale.style.display!=='none'?Promise.reject(Error('This view is not ready.')):node.preview(limits);
 // The dispose function is also the container's handle on the open view: the actions it offers AI apps, and a way to
 // ask it to take one (the container checks each call before it gets here), and its picture.
 const dispose=()=>{closed=true;clearTimeout(settling);stopCount();removeEventListener('phemacast:presentation-changed',follow);stale.remove();node.dispose();};
 // Unsaved work the view reports (`unsaved()`: {what, canSave} or null) and its own save step (`save()`: never rejects).
 const unsaved=()=>closed?null:node.unsaved,save=options=>closed?Promise.resolve({saved:false,reason:'The view closed before it saved.'}):node.save(options);
 // What the view says closing it removes (`keeps()`: {what} or null; null once closed).
 const keeps=()=>closed?null:node.keeps;
 // The view's call, as the container sees it (`call()`: its state or null); the container may show it beside the view.
 // `reload()` opens the view again, as its Reload view button does: the container asks it after the page's approval
 // changes, so the view calls once more under the new decision.
 const again=()=>{if(closed)return Promise.resolve();stale.style.display='none';return mount();};
 return Object.assign(dispose,{action:(name,input,options)=>node.action(name,input,options),actions:()=>node.actions,mountId:()=>node.mountId,preview,unsaved,save,keeps,call:()=>closed?null:node.call(),reload:again});
}
