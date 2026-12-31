/** Confined views may use only references already declared in their mounted Phema.
 * The ordinary authenticated composition endpoint remains the authority. This
 * adapter accepts no URL, target, identity, credential or new scope from code.
 */
import {sha256} from './host.mjs';
import {FAILURES as failures,PHEMA_CHANGED,MOUNT_CHANGED} from '../confined/channel_words.mjs';
const stable=value=>value&&typeof value==='object'?Array.isArray(value)?value.map(stable):Object.fromEntries(Object.keys(value).sort().map(key=>[key,stable(value[key])])):value;
const encoded=value=>JSON.stringify(stable(value));
const HASH=/^[a-f0-9]{64}$/;
// How a failed call ends, by its failure kind: the sentences live with their translations (confined/channel_words.mjs).
const scopeParts=state=>[state.parameterValues||{},state.instrumentOverrides||{},state.contentOverrides||{},state.entry?.design?.params||{}];
const mountScope=state=>encoded([state.generation??null,...scopeParts(state)]);
// A page's reads, capped (Alvin, 2026-12-14: "if the page is polling data, it should be capped"). Every view on one page
// (a Stock page holds about a dozen) reads the same instance, and each used to read it whole on its own timers: two
// Stock pages made about 900 reads a minute. Now the views on a page share one reader: a read of page values takes an
// answer up to 2 s old (15 s while the Terminal is hidden), a call waiting for its result one up to 250 ms old, so a
// page reads at most once each 2 s for its values and four times a second while calls wait, however many views poll.
// Every other read (a call's own checks, a snapshot, a run) reads afresh, and any write by a view on the page drops
// the shared answer, so a view still sees its own change. So does a save of page values by the Terminal itself (a field
// the person filled in, its settings panel, a linked page): its instance counts them (`saves`), as each starts and as
// it answers. A value changed on its server alone reaches the views within the cap.
export const PAGE_VALUES_MS=2000,HIDDEN_PAGE_VALUES_MS=15000,RESULT_MS=250;
const pageValuesAge=()=>globalThis.document?.hidden===true?HIDDEN_PAGE_VALUES_MS:PAGE_VALUES_MS;
const shared=new WeakMap();  // the container's request adapter -> Map(instance id -> {at, saves, promise})
function sharedRead(request,id,maxAge,saves=0){
 let reads=shared.get(request);if(!reads)shared.set(request,reads=new Map());
 const now=Date.now(),known=reads.get(id);
 // An answer, or a read on its way, started less than maxAge ago serves this read too, unless the container saved page
 // values since.
 if(known&&known.saves===saves&&now-known.at<maxAge)return known.promise;
 for(const [key,entry] of reads)if(now-entry.at>60000)reads.delete(key);
 const entry={at:now,saves};
 entry.promise=Promise.resolve().then(()=>request('/api/instances/'+encodeURIComponent(id))).catch(error=>{if(reads.get(id)===entry)reads.delete(id);throw error;});
 reads.set(id,entry);return entry.promise;
}
const forgetRead=(request,id)=>{shared.get(request)?.delete(id);};
// The container's notices that a page's values may have changed (watchValues): the first view on the page to look after
// a notice drops the shared answer, and the other views share the read it makes.
const noticed=new WeakMap();  // the container's request adapter -> Map(instance id -> the last notice looked at)
function forgetOnce(request,id,notice){
 let seen=noticed.get(request);if(!seen)noticed.set(request,seen=new Map());
 if(notice!==undefined&&seen.get(id)===notice)return;
 if(seen.size>200)seen.clear();
 seen.set(id,notice);forgetRead(request,id);
}
// A shared answer is hashed once, however many views on the page check it.
const hashes=new WeakMap();
function hashed(state,kind,make){
 let known=hashes.get(state);if(!known)hashes.set(state,known=new Map());
 if(!known.has(kind))known.set(kind,sha256(make(state)));
 return known.get(kind);
}
const phemaHash=state=>state&&typeof state==='object'?hashed(state,'phema',value=>encoded(value.phema)):sha256(encoded(state?.phema));
const scopeHash=state=>state&&typeof state==='object'?hashed(state,'scope',mountScope):sha256(mountScope(state));
// Page settings that no "$param" in the Phema binds are values Phemars on the page keep for themselves (a Monitor's
// tab, the backtest it shows). One view saving one must not disconnect the others: they read settings when they need
// them. A bound input (a page's instruments) is part of every view's mount, so changing it still asks for a reload.
// What the host reads live as the page changes binds nothing a view's mount holds: a port's value (the
// phemacast:ports extension) and a control's own media (phemacast:control.*: its dataBindings, data sources and
// events). A row clicked in a table control or a value from a linked page therefore leaves the page's views connected,
// and they read the new value as they read any page setting.
const LIVE_EXTENSION='phemacast:ports';
// A control's media and a viewer panel's (the page or picture the person chooses) bind page values the person changes
// in that panel; a view on the same page is not mounted on them.
const liveControl=value=>typeof value?.renderer?.id==='string'&&(value.renderer.id.startsWith('phemacast:control.')||value.renderer.id==='phemacast:media.viewer');
function boundNames(phema){
 const names=new Set();
 const walk=value=>{
  if(Array.isArray(value)){value.forEach(walk);return;}
  if(!value||typeof value!=='object')return;
  if(typeof value.$param==='string'){const [,first]=value.$param.split('/');names.add(first===undefined||first===''?'*':first.replace(/~1/g,'/').replace(/~0/g,'~'));}
  const control=liveControl(value);
  for(const [key,child] of Object.entries(value))if(key!==LIVE_EXTENSION&&!(control&&key==='media'))walk(child);
 };
 walk(phema);return names;
}
const boundScope=state=>{
 const names=boundNames(state.phema),isBound=key=>names.has('*')||names.has(key),values=state.parameterValues||{};
 const bound=Object.fromEntries(Object.keys(values).filter(isBound).map(key=>[key,values[key]]));
 // The Terminal also keeps a saved setting's value as that setting's default; only a bound parameter's default is
 // part of the mount. Every declaration itself (type, limits, titles) still is.
 const declared=Object.fromEntries(Object.entries(state.entry?.design?.params||{}).map(([key,schema])=>[key,
  isBound(key)||!schema||typeof schema!=='object'||Array.isArray(schema)?schema:Object.fromEntries(Object.entries(schema).filter(([name])=>name!=='default'))]));
 return encoded([bound,state.instrumentOverrides||{},state.contentOverrides||{},declared]);
};
// The bound part of a page's mount (boundScope) with the values a view wrote, and their declarations, as `before` had
// them: what the view's own write leaves unchanged. Anything else that changed there is someone else's change.
function boundBesides(state,before,keys){
 const values={...(state.parameterValues||{})},params={...(state.entry?.design?.params||{})};
 const was=before.parameterValues||{},declared=before.entry?.design?.params||{};
 for(const key of keys){
  if(Object.hasOwn(was,key))values[key]=was[key];else delete values[key];
  if(Object.hasOwn(declared,key))params[key]=declared[key];else delete params[key];
 }
 return boundScope({...state,parameterValues:values,entry:{...(state.entry||{}),design:{...(state.entry?.design||{}),params}}});
}
const STALE='The selected Phema has changed or closed. Reload this view.';
// How long a starting view waits while its container shows no instance of its page at all. While the container is
// opening one, the view waits as long as that takes, so the time before an instance shows is the only time counted:
// a workspace restored on a slow computer took over a minute to start its pages, and its views,
// which had stopped waiting at 30 s, kept saying the Phema did not finish initializing after the page was ready.
export const NO_INSTANCE_MS=30000;
const NAME=/^[A-Za-z][A-Za-z0-9_]{0,63}$/;
// A setting a view keeps for itself starts from the page's own default until the window saves a value for it.
const defaults=state=>Object.fromEntries(Object.entries(state?.entry?.design?.params||{}).filter(([key,schema])=>NAME.test(key)&&schema&&typeof schema==='object'&&Object.hasOwn(schema,'default')).map(([key,schema])=>[key,structuredClone(schema.default)]));
const withDefaults=(state,values)=>({...defaults(state),...structuredClone(values||{})});
const transient=error=>[408,425,429,500,502,503,504].includes(error?.status)||
 error?.name==='TypeError'&&/fetch|network|load failed/i.test(error.message||'');
function noSecrets(value){
 if(Array.isArray(value)){value.forEach(noSecrets);return;}
 if(value&&typeof value==='object')for(const [key,child] of Object.entries(value)){
  if(/^(?:__proto__|prototype|constructor|password|secret|token|access_token|refresh_token|authorization|cookie|api_key|caller_.*token)$/i.test(key))throw Error('Credentials and transport identities are not view inputs.');
  noSecrets(child);
 }
}
function content(phema,path){
 let value=phema;
 for(const component of path){const composition=value?.sections?.flatMap(section=>section.content||[]).find(item=>item.type==='phemacast:composition');value=composition?.components?.find(item=>item.id===component)?.phema;}
 const composition=value?.sections?.flatMap(section=>section.content||[]).find(item=>item.type==='phemacast:composition');
 if(!composition)throw Error('Mounted composition is unavailable.');return composition;
}
// The views on one page share its live route. The route carries every reference's rows and each
// view keeps only its own (deliverLive), so one connection serves them all. A browser keeps six connections per host:
// a page split into five live views held five of them while it was open, and the container's other reads waited
// behind them until they timed out.
const liveLinks=new WeakMap();  // the container's `lines` -> route path -> {listeners, latest, abort}
/** Join the shared connection to `path`, opening it for the first view: each reference's latest line first, then each
 * line as it comes. It resolves when the connection ends and rejects when it fails, for every view on it. `signal`
 * makes only this view leave; the connection closes once the last view has left. */
function joinLive(lines,path,{signal,onLine}){
 let paths=liveLinks.get(lines);if(!paths)liveLinks.set(lines,paths=new Map());
 return new Promise((resolve,reject)=>{
  if(signal?.aborted){reject(signal.reason);return;}
  let link=paths.get(path);
  if(!link){
   const own=link={listeners:new Set(),latest:new Map(),abort:new AbortController()};paths.set(path,own);
   const end=error=>{if(paths.get(path)===own)paths.delete(path);const left=[...own.listeners];own.listeners.clear();for(const each of left)each.done(error);};
   Promise.resolve().then(()=>lines(path,{signal:own.abort.signal,onLine:line=>{
    // A view that joins later starts from each reference's latest line, as a connection of its own would.
    if(line&&typeof line==='object'&&typeof line.reference==='string')own.latest.set(line.reference,line);
    for(const each of [...own.listeners])try{each.onLine(line);}catch{}
   }})).then(()=>end(null),end);
  }
  const listener={onLine,done:error=>{signal?.removeEventListener('abort',leave);if(error)reject(error);else resolve();}};
  function leave(){
   if(!link.listeners.delete(listener))return;
   if(!link.listeners.size){if(paths.get(path)===link)paths.delete(path);link.abort.abort();}
   reject(signal.reason);
  }
  link.listeners.add(listener);signal?.addEventListener('abort',leave,{once:true});
  for(const line of link.latest.values())try{onLine(line);}catch{}
 });
}
export class CompositionViewChannel{
 constructor({request,instance,prefix='',reference,timeoutMs=615000,onStale=()=>{},parameters=null,panels=null,lines=null,values=null}){
  this.otherPanels=panels;this.lines=typeof lines==='function'?lines:null;this.values=typeof values==='function'?values:null;
  if(typeof request!=='function'||typeof instance!=='function')throw Error('Actual container adapters are required.');
  this.request=request;this.instance=instance;this.onStale=onStale;this.updateParameters=parameters;this.prefix=prefix;this.reference=structuredClone(reference);this.timeoutMs=timeoutMs;
  const declaration=reference.extensions?.['phemacast:composition-references'];
  if(declaration?.version!=='1.0.0'||!Array.isArray(declaration.bindings)||declaration.bindings.length>32||!declaration.bindings.length)throw Error('A bounded declared reference channel is required.');
  this.bindings=new Map();for(const row of declaration.bindings){
   if(Object.keys(row).sort().join(',')!=='id,schemaDigest'||!/^[-A-Za-z0-9_]{1,100}$/.test(row.id)||!HASH.test(row.schemaDigest)||this.bindings.has(row.id))throw Error('Invalid declared reference binding.');
   this.bindings.set(row.id,row.schemaDigest);
  }
  this.pending=new Map();this.tail=Promise.resolve();this.writing=Promise.resolve();this.closed=false;this.phemaDigest=null;this.scopeDigest=null;this.mountDigest=null;
  // The channel waits 15 s longer than the page allows one reference (600 s, phemacast.core.composition), and the
  // view's frame 15 s longer than the channel.
  this.replyTimeoutMs=Math.min(630000,this.timeoutMs+15000);
 }
 async initialize(){
  let selected,since=Date.now();
  while(!selected?.remoteId){
   const current=this.instance();
   // A replacement is never adopted here; a moment with no instance at all (the container moving the view aside
   // while it re-renders) is waited out, as current() does after initialization.
   if(this.closed||selected&&current&&current!==selected)throw this.stale();
   if(current?.cancelled||current?.state?.status==='unavailable')throw Error(current?.state?.error||'The Phema could not initialize.');
   if(current)selected=current;
   if(selected?.remoteId)break;
   // The container is still opening the page: it gives the instance, or says it failed, closed or replaced it.
   if(current)since=Date.now();
   else if(Date.now()-since>=NO_INSTANCE_MS)throw Error('The Phema did not finish initializing. Reload this view.');
   await new Promise(resolve=>setTimeout(resolve,50));
  }
  this.remoteId=selected.remoteId;
  const state=await this.read();this.phemaDigest=await sha256(encoded(state.phema));this.scopeDigest=await sha256(mountScope(state));this.generation=state.generation??null;
  this.mountDigest=await sha256(encoded(scopeParts(state)));this.boundDigest=await sha256(boundScope(state));
  await this.verify(state);
  // The values the view starts from: it is told of the page's values only when they differ from these (watchValues).
  this.lastValues=encoded(withDefaults(state,state.parameterValues));
 }
 async verify(state){
  const node=content(state.phema,this.prefix?this.prefix.split('/').filter(Boolean):[]);
  for(const [id,hash] of this.bindings){
   const ref=node.references?.find(row=>row.id===id);
   if(!ref||ref.kind!=='pulse'||ref.target.agentId!==this.reference.agentId||ref.refresh?.trigger!=='manual'||!ref.interaction||
    await sha256(encoded(ref.interaction.inputSchema))!==hash)throw Error('The mounted reference differs from the declared owner view.');
  }
  // Light reads: the view's references that cost nothing (their permission rule allows at most 0 points) and declare
  // none of an action's effects (phemacast:operation-effects, every one false), such as a progress read. They answer
  // beside the view's other calls, and a host that knows them resolves them beside the page's.
  const rules=new Map((node.extensions?.['phemacast:permissions']?.references||[]).filter(rule=>rule&&typeof rule==='object').map(rule=>[rule.id,rule]));
  const NO_EFFECTS=['writesState','externalSend','paidExecution','startsJob','opensStream'];
  const declaresNone=ref=>{const effects=ref?.extensions?.['phemacast:operation-effects'];
   return !!effects&&typeof effects==='object'&&Object.keys(effects).length===NO_EFFECTS.length&&NO_EFFECTS.every(name=>effects[name]===false);};
  this.light=new Set([...this.bindings.keys()].filter(id=>rules.get(id)?.maxPoints===0&&declaresNone(node.references?.find(row=>row.id===id))));
  // Each reference's own limit in seconds: a light read waits no longer than its page allows it (invokeSelected).
  this.limits=new Map((node.references||[]).filter(row=>row&&typeof row==='object').map(row=>[row.id,row.timeoutSeconds]));
 }
 async queued(task){
  const next=this.tail.catch(()=>{}).then(task);this.tail=next;
  try{return await next;}finally{if(this.tail===next)this.tail=Promise.resolve();}
 }
 paths(){return new Set([...this.bindings.keys()].map(id=>(this.prefix?this.prefix+'/':'')+id));}
 /** This instance's Phema parameter values, kept by the Terminal, over the page's own defaults.
  * A read does not wait behind the view's calls, which can take a minute or more (a chart's rows, a page's picture),
  * so a view follows its page's values while one runs. It waits only for this view's own writes still on their way, so
  * a read after a write sees it, and for the container's own save of page values, so a view asked just after the person
  * filled in a field reads what the field shows. While the view is still bound to its instance it reads at once; after
  * the instance changed, the read takes its turn so the view rebinds first. */
 async parameters(){
  if(this.closed)throw this.stale();
  await this.writing;
  await this.savedByContainer();
  // The page's values, as the views on the page share them (sharedRead): at most PAGE_VALUES_MS old.
  const read=async()=>{const state=await this.read(pageValuesAge());const values=withDefaults(state,state.parameterValues);this.lastValues=encoded(values);return {values};};
  if((await this.current()).remoteId===this.remoteId)return read();
  return this.queued(read);
 }
 /** The page's values as they change (the view's `phemacast:parameters` event): the container tells the channel when it
  * saved the page's values, or saw them change, and `onValues({values})` hears them about 100 ms later, the page's values
  * with their defaults as `parameters()` answers them, only when they differ from what the view last read or wrote. A
  * look never asks the view to reload: when its page changed beyond its values (another Phema, the source mode, a bound
  * value such as the page's instruments) it says nothing, and the view's next call says what changed. A container
  * without the adapter (`values`) tells nothing, and the view reads as before. */
 watchValues(onValues){
  if(!this.values||typeof onValues!=='function'||this.unwatch)return;
  let timer=null,latest,looking=false,again=false;
  const look=async()=>{
   timer=null;if(this.closed)return;if(looking){again=true;return;}looking=true;
   try{
    // The view's own writes first: what it wrote it is never told of.
    await this.writing;
    const current=this.instance();
    if(this.closed||!current?.remoteId||current.remoteId!==this.remoteId)return;
    forgetOnce(this.request,this.remoteId,latest);
    const value=await sharedRead(this.request,this.remoteId,pageValuesAge(),current.saves);
    const state=value.state||value;
    if(this.closed||(state.sourceMode||'parameters')!==this.reference.sourceMode||this.phemaDigest&&await phemaHash(state)!==this.phemaDigest)return;
    if(this.scopeDigest&&await scopeHash(state)!==this.scopeDigest&&!await this.keptOnly(state))return;
    const values=withDefaults(state,state.parameterValues),text=encoded(values);
    if(this.closed||text===this.lastValues)return;
    this.lastValues=text;onValues({values});
   }catch{}  // a look that fails tells nothing; the view's next read or call says why
   finally{looking=false;if(again&&!this.closed){again=false;notice(latest);}}
  };
  const notice=value=>{if(this.closed)return;latest=value;clearTimeout(timer);timer=setTimeout(look,100);};
  const stop=this.values(notice);
  this.unwatch=()=>{clearTimeout(timer);if(typeof stop==='function')stop();};
 }
 /** Wait for the container's own save of page values on its way, if any (its instance's `saving`). One save at most, for
  * at most 30 s: neither a person who keeps changing a field nor a save that never answers holds a view's read. A save
  * the page refused saved nothing (it resolves to what was `refused`), so the one that sends its other values counts. */
 async savedByContainer(){
  let timer;const late=new Promise(resolve=>{timer=setTimeout(resolve,30000);});
  for(let saving=this.instance()?.saving;saving;){
   const outcome=await Promise.race([Promise.resolve(saving).catch(()=>{}),late]);
   saving=outcome?.refused?this.instance()?.saving:null;
  }
  clearTimeout(timer);
 }
 /** Set named parameter values (null removes one). The Terminal saves them with its workspace. */
 async setParameters(values){
  if(this.closed)throw this.stale();
  if(!values||typeof values!=='object'||Array.isArray(values)||!Object.keys(values).length||Object.keys(values).length>64||Object.keys(values).some(key=>!NAME.test(key)))throw Error('Send named Phema parameter values.');
  if(encoded(values).length>280000)throw Error('Parameter values exceed the bound.');noSecrets(values);
  if(typeof this.updateParameters!=='function')throw Error('This Terminal cannot save view parameters.');
  const write=this.queued(async()=>{
   // A field on the page still saving is saved first, so the write starts from its value, not one from before it.
   await this.savedByContainer();
   const before=await this.read(),expected={...(before.parameterValues||{})};
   for(const [key,value] of Object.entries(values)){if(value===null)delete expected[key];else expected[key]=structuredClone(value);}
   // 30 s for the container's save and the read that shows it, so one that never answers holds no later write for longer.
   const deadline=Date.now()+30000;
   forgetRead(this.request,this.remoteId);
   // The container answers once its save does, and rejects the values the page refuses with its reason: the write fails
   // then, at once. `refused` names their keys; the write's others stay, and the view follows its page to them before
   // its next operation, in the background. A page that never shows them ends that wait, not the view.
   try{await this.updateParameters(structuredClone(values));}
   catch(error){
    if(Array.isArray(error?.refused)){
     const held=before.parameterValues||{},kept={...expected};
     for(const key of error.refused){if(Object.hasOwn(held,key))kept[key]=held[key];else delete kept[key];}
     if(encoded(kept)!==encoded(held)){
      const follow=this.queued(()=>this.adopt(kept,deadline,true,Object.keys(values).filter(key=>!error.refused.includes(key)),before)).catch(()=>{});
      this.writing=Promise.all([this.writing,follow]).then(()=>{});
     }
    }
    throw error;
   }finally{forgetRead(this.request,this.remoteId);}
   const written=withDefaults(before,await this.adopt(expected,deadline,false,Object.keys(values),before));
   this.lastValues=encoded(written);
   return {values:written};
  });
  // A read waits for the writes before it (parameters), never for the view's calls.
  const settled=write.then(()=>{},()=>{});this.writing=Promise.all([this.writing,settled]).then(()=>{});
  return write;
 }
 /** The other open Phemas this Terminal lists (title, Phema, workspace, link group, the values each shares and the
  * ones it accepts). Only after the viewer allows this Phema to see them in its permission review. */
 async panels(){await this.panelAccess();return {panels:this.otherPanels.list()};}
 /** One other open Phema's shared page values. */
 async panelParameters(value){
  await this.panelAccess();
  const panel=this.otherPanels.read(value?.panel);if(!panel)throw Error('That panel is not open.');
  return {values:structuredClone(panel.parameters||{})};
 }
 /** Page values for another open Phema; it takes only the ones it shares for writing. */
 async setPanelParameters(value){
  if(this.closed)throw this.stale();
  if((await this.panelAccess())!=='readWrite')throw Error('This Phema may only read your other panels.');
  const values=value?.values;
  if(typeof value?.panel!=='string'||!values||typeof values!=='object'||Array.isArray(values)||!Object.keys(values).length||Object.keys(values).length>64||Object.keys(values).some(key=>!NAME.test(key)))throw Error('Send named page values for one panel.');
  if(encoded(values).length>280000)throw Error('Parameter values exceed the bound.');noSecrets(values);
  if(!this.otherPanels.set(value.panel,structuredClone(values)))throw Error('That panel is not open.');
  return {sent:true};
 }
 async panelAccess(){
  if(!this.otherPanels||typeof this.otherPanels.access!=='function')throw Error('This Terminal cannot show other panels.');
  const access=await this.otherPanels.access();
  if(!access?.declared)throw Error('This Phema does not ask to see other panels.');
  if(access.allowed!==true)throw Error('Allow this Phema to see your other panels in its permissions (♧).');
  return access.declared;
 }
 async adopt(expected,deadline,quiet=false,keys=null,before=null){
  // The Terminal re-runs the instance with the new values; accept only that change. `quiet`: a page that doesn't show
  // them in time ends the wait and leaves the view as it is (null), instead of asking for a reload. `keys`: the values
  // this view wrote, over the page as `before` had it. The page's settings nothing binds may be newer than the ones it
  // read (a field the person filled in meanwhile), and are taken as the page has them; a bound one (a page's
  // instruments) that changed besides is part of the view's mount, so the view is asked to reload at once, as a read
  // would ask, and its next call never goes out against the changed mount.
  const want=keys?encoded(Object.fromEntries(keys.map(key=>[key,expected[key]??null]))):encoded(expected);
  const mount=keys&&before?boundScope(before):null;
  for(;;){
   if(this.closed)throw this.stale();
   const current=await this.current();
   const value=await sharedRead(this.request,current.remoteId,0,current.saves);
   const state=value.state||value;
   if((state.sourceMode||'parameters')!==this.reference.sourceMode)throw this.stale('The Phema source mode changed. Reload this view.');
   if(mount!==null&&boundBesides(state,before,keys)!==mount)throw this.stale(MOUNT_CHANGED);
   const has=state.parameterValues||{};
   if((keys?encoded(Object.fromEntries(keys.map(key=>[key,has[key]??null]))):encoded(has))===want){
    await this.verify(state);
    this.remoteId=current.remoteId;this.phemaDigest=await sha256(encoded(state.phema));
    this.scopeDigest=await sha256(mountScope(state));this.generation=state.generation??null;this.mountDigest=await sha256(encoded(scopeParts(state)));this.boundDigest=await sha256(boundScope(state));
    return structuredClone(state.parameterValues||{});
   }
   if(Date.now()>=deadline){if(quiet)return null;throw this.stale('The Terminal did not apply the parameter values. Reload this view.');}
   await new Promise(resolve=>setTimeout(resolve,250));
  }
 }
 /** Keep one exact result this view received, as a content snapshot of its instance. */
 async saveSnapshot(value){
  if(!value||typeof value!=='object'||Object.keys(value).some(key=>!['compositionReference','receipt','label'].includes(key))||!this.bindings.has(value.compositionReference))throw Error('Save a result of a declared composition reference.');
  if(typeof value.receipt!=='string'||!value.receipt||value.receipt.length>200)throw Error('Name the exact result to save by its receipt.');
  const label=value.label===undefined?undefined:String(value.label).trim();
  if(label!==undefined&&(!label||label.length>120||/[\u0000-\u001f\u007f]/.test(label)))throw Error('Use a short plain label.');
  const path=(this.prefix?this.prefix+'/':'')+value.compositionReference;
  return this.queued(async()=>{
   await this.read();
   const saved=await this.write('/api/instances/'+encodeURIComponent(this.remoteId)+'/content',{method:'POST',
    body:{operation:'capture',references:[path],receipt:value.receipt,...(label?{label}:{})}});
   return {snapshotId:saved.snapshotId};
  });
 }
 /** Results this view keeps for itself in this Terminal under short names: null when none, or when the Phema or
  * this view's release changed since. Unlike parameters, keeping one re-runs nothing. */
 async keptRead(value){return this.kept('read',value);}
 async keptWrite(value){
  if(encoded(value?.value??null).length>300000)throw Error('A kept view result is limited to 300 KB.');noSecrets(value?.value);
  return this.kept('write',value);
 }
 async keptDrop(value){return this.kept('drop',value);}
 async kept(operation,value){
  if(this.closed)throw this.stale();
  const key=value?.key;if(typeof key!=='string'||!/^[A-Za-z0-9_.:-]{1,128}$/.test(key))throw Error('Name the kept result.');
  return this.write('/api/instances/'+encodeURIComponent(this.remoteId)+'/kept',{method:'POST',
   body:{operation,key,...(operation==='write'?{value:value.value}:{}),...(this.release?{release:this.release}:{})}});
 }
 /** Results saved for its instance's Phema, newest first: the ones this view saved, and whole-window snapshots (saved
  * with the window's snapshot control, naming no references: `references` null), which hold this view's results too.
  * `current` is the snapshot the window shows now, when it is in snapshot mode and listed here; null otherwise. */
 async snapshots(){
  return this.queued(async()=>{
   const state=await this.read();
   const value=await this.request('/api/instances/'+encodeURIComponent(this.remoteId)+'/content'),paths=this.paths();
   const own=path=>path.slice(this.prefix?this.prefix.length+1:0);
   const rows=(value.snapshots||[]).filter(row=>row.references==null||Array.isArray(row.references)&&row.references.length&&row.references.every(path=>paths.has(path)));
   const shown=state.sourceMode==='snapshot'&&typeof state.content?.snapshotId==='string'?state.content.snapshotId:null;
   return {snapshots:rows.map(row=>({id:row.id,createdAt:row.createdAt,label:row.label??null,references:Array.isArray(row.references)?row.references.map(own):null})),
    current:shown&&rows.some(row=>row.id===shown)?shown:null};
  });
 }
 async readSnapshot(value){
  const id=value?.id;if(typeof id!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(id))throw Error('Choose a saved result.');
  return this.queued(async()=>{
   await this.read();
   const saved=await this.write('/api/instances/'+encodeURIComponent(this.remoteId)+'/content',{method:'POST',body:{operation:'view',snapshotId:id}});
   const paths=this.paths(),results=Object.fromEntries(Object.entries(saved.results||{}).filter(([path])=>paths.has(path))
    .map(([path,result])=>[path.slice(this.prefix?this.prefix.length+1:0),result]));
   if(!Object.keys(results).length)throw Error('That saved result belongs to another view.');
   noSecrets(results);
   return {id,label:saved.label??null,capturedAt:saved.capturedAt??null,results};
  });
 }
 /** Ask this Terminal to call one declared reference on a timer, as this viewer, even with no view open.
  * Starting a run with an existing key replaces its inputs and keeps its carry-over value. */
 async schedule(value){
  // `notices` (release 0.3 #2, T5-4): where the run's results list notices, where they go and the style off this
  // computer; the Terminal keeps them and hands them to this computer's Retis MAS Manager.
  const fields=['compositionReference','key','label','everySeconds','input','keyField','carry','notices'];
  if(!value||typeof value!=='object'||Object.keys(value).some(key=>!fields.includes(key))||!this.bindings.has(value.compositionReference))throw Error('Schedule a declared composition reference.');
  if(encoded(value.input??null).length>200000||encoded(value.carry??null).length>200000||encoded(value.notices??null).length>4000)throw Error('Run inputs exceed the bound.');
  noSecrets(value.input);noSecrets(value.carry);noSecrets(value.notices);
  const {compositionReference,...run}=value;
  return this.queued(async()=>{
   await this.read();
   return this.visible(await this.write(this.runsPath(),{method:'POST',body:{...run,reference:this.pathOf(compositionReference)}}));
  });
 }
 /** This view's runs: those of its own declared references, with each one's latest result.
  * Reading them does not wait behind the view's calls and writes, which take turns and can be slow (a parameter
  * write waits for the instance to re-run): a view that polls its runs would otherwise report the Terminal as not
  * answering. While the view is still bound to its instance the list is read at once; the Terminal lists only this
  * window's runs of this Phema, and only this view's references are returned. After the instance changed, the read
  * takes its turn so the view rebinds first. */
 async runs(){
  if(this.closed)throw this.stale();
  if((await this.current()).remoteId===this.remoteId)return this.listRuns();
  return this.queued(async()=>{await this.read();return this.listRuns();});
 }
 async listRuns(){
  const value=await this.request(this.runsPath()),paths=this.paths();
  return {runs:(value.runs||[]).filter(run=>paths.has(run.reference)).map(run=>this.visible(run))};
 }
 /** The destinations this computer's Retis MAS Manager linked for messages off the computer (id, kind, masked label
  * and state), so a view offers only those for a run's notices. Read-only. */
 async notifyDestinations(){
  if(this.closed)throw this.stale();
  const value=await this.request('/api/notices/destinations');
  return {destinations:(value.destinations||[]).map(({id,kind,label,state})=>({id,kind,label,state}))};
 }
 /** One call of a running run now, with this call's inputs; its result continues the run's carry-over. */
 async runNow(value){
  if(!value||typeof value!=='object'||Object.keys(value).some(key=>!['id','input'].includes(key))||!/^[a-f0-9]{32}$/.test(value.id||''))throw Error('Choose a run of this view.');
  if(!value.input||typeof value.input!=='object'||Array.isArray(value.input)||encoded(value.input).length>200000)throw Error('Send the call inputs as one bounded object.');
  noSecrets(value.input);
  return this.queued(async()=>{
   await this.read();
   return this.visible(await this.write(this.runsPath()+'/'+value.id+'/now',{method:'POST',body:{input:value.input}}));
  });
 }
 /** Stop a run; `forget` also removes it with its carry-over and latest result. */
 async stopRun(value){
  if(!value||typeof value!=='object'||Object.keys(value).some(key=>!['id','forget'].includes(key))||!/^[a-f0-9]{32}$/.test(value.id||''))throw Error('Choose a run of this view.');
  return this.queued(async()=>{
   await this.read();
   return this.visible(await this.write(this.runsPath()+'/'+value.id+'/stop',{method:'POST',body:{forget:value.forget===true}}));
  });
 }
 runsPath(){return '/api/instances/'+encodeURIComponent(this.remoteId)+'/runs';}
 pathOf(id){return (this.prefix?this.prefix+'/':'')+id;}
 visible(run){
  if(run?.reference&&!this.paths().has(run.reference))throw Error('That run belongs to another view.');
  noSecrets(run);
  const {reference,...rest}=run||{};
  return reference?{...rest,compositionReference:reference.slice(this.prefix?this.prefix.length+1:0)}:rest;
 }
 /** A write to this view's instance: the page's shared answer is dropped before and after it, so the next read sees it. */
 async write(path,options){
  const request=this.request,id=this.remoteId;forgetRead(request,id);
  try{return await request(path,options);}finally{forgetRead(request,id);}
 }
 // A closed channel (its view reloaded or closed) says nothing: a call it still waited for ends quietly, and never puts the
 // lost-link notice over the view that replaced it.
 stale(message=STALE){if(!this.closed)this.onStale();return Error(message);}
 async current(){
  // The Terminal may replace this panel's instance, e.g. after a restart. Wait for the replacement.
  const deadline=Date.now()+30000;
  for(;;){
   const current=this.instance();
   if(this.closed||current?.cancelled)throw this.stale();
   if(current?.remoteId)return current;
   if(current?.state?.status==='unavailable'||Date.now()>=deadline)throw this.stale();
   await new Promise(resolve=>setTimeout(resolve,250));
  }
 }
 async rebind(current){
  // Reconnect only to the same Phema with the same mounted parameters, and never
  // while a dispatched call's receipt is still owed by the replaced instance.
  if(!this.phemaDigest||[...this.pending.values()].some(record=>record.dispatched))throw this.stale();
  const value=await this.request('/api/instances/'+encodeURIComponent(current.remoteId));
  const state=value.state||value;
  if(this.closed||this.instance()?.remoteId!==current.remoteId||(state.sourceMode||'parameters')!==this.reference.sourceMode||
   await sha256(encoded(state.phema))!==this.phemaDigest||await sha256(encoded(scopeParts(state)))!==this.mountDigest&&!await this.keptOnly(state))throw this.stale();
  this.remoteId=current.remoteId;this.scopeDigest=await sha256(mountScope(state));this.generation=state.generation??null;this.mountDigest=await sha256(encoded(scopeParts(state)));
 }
 /** The instance's state: a fresh read, or with `maxAge` an answer the page's views share (sharedRead). */
 async read(maxAge=0){
  if(this.closed)throw this.stale();
  const current=await this.current();
  if(current.remoteId!==this.remoteId)await this.rebind(current);
  const value=await sharedRead(this.request,this.remoteId,maxAge,current.saves);
  const state=value.state||value;
  if((state.sourceMode||'parameters')!==this.reference.sourceMode)throw this.stale('The Phema source mode changed. Reload this view.');
  if(this.phemaDigest&&await phemaHash(state)!==this.phemaDigest)throw this.stale(PHEMA_CHANGED);
  if(this.scopeDigest&&await scopeHash(state)!==this.scopeDigest){
   if(!await this.keptOnly(state))throw this.stale(MOUNT_CHANGED);
   this.scopeDigest=await sha256(mountScope(state));this.generation=state.generation??null;this.mountDigest=await sha256(encoded(scopeParts(state)));
  }
  return state;
 }
 /** True when, of this view's mount, only page settings nothing binds changed (another Phemar saved one), and no
  * call of this view is still owed a reply by the instance as it was. The Phema itself was already compared. */
 async keptOnly(state){
  if(!this.boundDigest||await sha256(boundScope(state))!==this.boundDigest)return false;
  // A call already sent is still answered by the instance when it kept its generation: a page value saved in place
  // (a viewer's picture, a control's value) does not re-run it. A re-run might drop the reply, so it asks for a reload.
  return ![...this.pending.values()].some(record=>record.dispatched)||(state.generation??null)===this.generation;
 }
 async invoke(message){
  // A light read (see verify) does not wait for the view's other calls; it still waits for its own previous one.
  if(this.light?.has(message?.compositionReference))return this.invokeSelected(message);
  // References share the instance's interaction lifecycle. Waiting requests
  // do not start a host deadline or prepare another active intent.
  const next=this.tail.catch(()=>{}).then(()=>this.invokeSelected(message));this.tail=next;
  try{return await next;}finally{if(this.tail===next)this.tail=Promise.resolve();}
 }
 async invokeSelected(message){
  if(this.closed||!message||Object.keys(message).sort().join(',')!=='compositionReference,input,sourceMode'||
   message.sourceMode!=='parameters'||message.sourceMode!==this.reference.sourceMode||!this.bindings.has(message.compositionReference))throw Error('Undeclared composition interaction.');
  if(encoded(message.input).length>280000)throw Error('Interaction inputs exceed the bound.');noSecrets(message.input);
  const id=message.compositionReference,path=(this.prefix?this.prefix+'/':'')+id;
  if(this.pending.has(id))throw Error('The previous interaction is still processing. Try again when it finishes.');
  const before=await this.read();const prior=encoded(before.content?.results?.[path]||{});
  const inputDigest=await sha256(encoded(message.input));
  const record={input:structuredClone(message.input),dispatched:false,processing:false};this.pending.set(id,record);
  try{
   // A light read gives up 10 s after its own limit (20 s when it names none), not the view's: a Forum check held the
   // next ones for 255 s.
   const limit=Number(this.limits?.get(id)),allowed=this.light?.has(id)?Math.min(this.timeoutMs,((Number.isFinite(limit)&&limit>0?limit:20)+10)*1000):this.timeoutMs;
   const deadline=Date.now()+allowed,began=Date.now();
   // The instance is read every 250 ms for a call's first 2 s, then every second: a long call (a chart's rows) read it
   // four times a second, and those reads made the page's other reads and saves wait their turn.
   const pause=()=>new Promise(resolve=>setTimeout(resolve,Date.now()-began<2000?250:1000));
   // A lost POST acknowledgement cannot prove that nothing was dispatched.
   // Observe its exact receipt; never send the mutation again.
   record.dispatched=true;
   try{await this.write('/api/instances/'+encodeURIComponent(this.remoteId)+'/content',{
    method:'POST',body:{operation:'interact',references:[path],inputs:message.input}});}
   catch(error){
    if(!transient(error)){if([400,401,403,404,409,413,422].includes(error?.status))this.pending.delete(id);throw error;}
   }
   while(Date.now()<deadline){
    let state;
    try{state=await this.read(RESULT_MS);}
    catch(error){if(!transient(error))throw error;await pause();continue;}
    const result=state.content?.results?.[path];
    if(result?.status==='resolving')record.processing=true;
    if(result?.status==='ready'&&result.value?.channel_receipt===message.input.request_key){this.pending.delete(id);noSecrets(result.value);if(result.value.error)throw Error(result.value.error);return structuredClone(result.value);}
    if(['blocked','failed','unavailable'].includes(result?.status)){
     // Updated resolvers bind all outcomes. Retain compatibility with older
     // resolvers, but never attribute a different request's outcome to this one.
     const exact=HASH.test(result.interactionDigest||'')?result.interactionDigest===inputDigest:
      record.processing||encoded(result)!==prior;
     if(exact){
      if(!['source-failed','source-timeout','request-conflict'].includes(result.reason))this.pending.delete(id);
      throw Error(failures[result.reason]||result.reason||result.error||'The publisher rejected this operation.');
     }
    }
    await pause();
   }
   throw Error('Delivery is uncertain. Check the owning agent history before another action.');
  }catch(error){error.dispatchOccurred=record.dispatched;throw error;}
  // A settled call never blocks later ones. An uncertain request is reported and
  // never resent; each new request carries its own key, which the publisher
  // deduplicates. Only a call still in flight holds the link.
  finally{this.pending.delete(id);}
 }
 /** Rows the container keeps current for this view's references (a live request, phemacast:live/1, in an answer):
  * each change reaches `onEvent` as an agent event naming the reference (`operationId`). The container answers on its
  * own route in JSON lines, one connection for all the views on a page (joinLive); it reconnects while the view is open
  * and waits longer after each failure. A container
  * without the route gives the view nothing, and the view keeps reading as before.
  * `kinds` says what the view's release declared: live rows (`live`, phemacast:live-rows) and entries it subscribes to
  * (`subscribe`, phemacast:subscribe, release 0.3.5), which come on the same connection; it is given only those. */
 listen(onEvent,{live=true,subscribe=false}={}){
  if(!this.lines||this.listening||typeof onEvent!=='function'||!(live||subscribe))return;this.listening=true;
  this.kinds={live:live===true,subscribe:subscribe===true};
  const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  (async()=>{let delay=1000;
   while(!this.closed){
    const id=this.remoteId;
    if(!id||this.reference.sourceMode!=='parameters'){await pause(1000);continue;}
    this.liveAbort=new AbortController();
    try{await joinLive(this.lines,'/api/instances/'+encodeURIComponent(id)+'/live',{signal:this.liveAbort.signal,onLine:line=>{delay=1000;this.deliverLive(line,onEvent);}});}
    catch(error){if(this.closed)return;if([404,405,501].includes(error?.status)&&!this.liveRouteSeen){this.listening=false;return;}}
    await pause(delay);delay=Math.min(30000,delay*2);
   }
  })();
 }
 deliverLive(line,onEvent){
  if(this.closed||!line||typeof line!=='object')return;
  this.liveRouteSeen=true;
  if(line.subscribed&&typeof line.subscribed==='object'){if(this.kinds?.subscribe)this.deliverSubscribed(line.subscribed,onEvent);return;}
  if(this.kinds&&!this.kinds.live)return;
  if(line.heartbeat||typeof line.reference!=='string')return;
  const prefix=this.prefix?this.prefix+'/':'';
  if(!line.reference.startsWith(prefix))return;
  const id=line.reference.slice(prefix.length);
  if(!this.bindings.has(id)||!Number.isInteger(line.sequence)||line.sequence<0||!line.streams||typeof line.streams!=='object')return;
  try{noSecrets(line.streams);}catch{return;}
  onEvent({schema:'phemacast:agent-event/1',operationId:id,sequence:line.sequence,revision:line.sequence,
   status:String(line.status||'unavailable'),value:{at:typeof line.at==='number'?line.at:null,streams:structuredClone(line.streams)}});
 }
 /** One subscribed line (phemacast:subscribe/1), as an agent event of kind `subscribed` for this view's reference:
  * value {state?: 'open'|'closed', at, batches: [{id, entries}], refused: [{id, reason}], restarted?, error?}. A line the
  * view already had is dropped (a follow that starts again gets what the Terminal kept again); when lines are missing
  * before it, it says `restarted`, so the view reads what it missed from the publisher. A heartbeat (Notify answered, its
  * wait is still open) comes as value {state: 'open', at, batches: [], refused: []}. */
 deliverSubscribed(line,onEvent){
  if(typeof line.reference!=='string')return;
  const prefix=this.prefix?this.prefix+'/':'';
  if(!line.reference.startsWith(prefix))return;
  const id=line.reference.slice(prefix.length);
  if(!this.bindings.has(id))return;
  try{noSecrets(line);}catch{return;}
  const at=typeof line.at==='number'?line.at:null,event={schema:'phemacast:agent-event/1',kind:'subscribed',operationId:id};
  if(line.heartbeat===true){onEvent({...event,status:'open',value:{state:'open',at,batches:[],refused:[]}});return;}
  if(!Number.isInteger(line.sequence)||line.sequence<1)return;
  this.subscribedSeen??=new Map();
  const key=this.remoteId+'\n'+id,last=this.subscribedSeen.get(key)||0;
  if(line.sequence<=last)return;
  this.subscribedSeen.set(key,line.sequence);
  const state=line.state==='open'||line.state==='closed'?line.state:null;
  const batches=(Array.isArray(line.batches)?line.batches:[]).filter(each=>each&&typeof each.id==='string'&&Array.isArray(each.entries))
   .map(each=>({id:each.id,entries:structuredClone(each.entries)}));
  const refused=(Array.isArray(line.refused)?line.refused:[]).filter(each=>each&&typeof each.id==='string')
   .map(each=>({id:each.id,reason:typeof each.reason==='string'&&each.reason?each.reason:'refused'}));
  const restarted=line.restarted===true||line.sequence!==last+1;
  onEvent({...event,sequence:line.sequence,revision:line.sequence,status:state||'open',value:{...(state?{state}:{}),at,batches,refused,
   ...(restarted?{restarted:true}:{}),...(state==='closed'&&typeof line.error==='string'?{error:line.error}:{})}});
 }
 close(){this.closed=true;this.liveAbort?.abort();this.unwatch?.();}
}
