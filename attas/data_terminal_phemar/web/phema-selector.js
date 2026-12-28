/** Generic owner-declared selection dialog over every Phema storage. Search and resolution stay with each storage. */
import {validateUIBundle,resolveUIMessage} from "./phema-i18n.js";
import {createOwnerBusy} from './owner-busy.js';
import {displayDateTime} from './time-display.js';
import {TERMINAL_STORAGE as TERMINAL} from './phema-storages.js';
import {componentName,componentState,busySeconds} from './failure-messages.js';
import {snapshotTables} from './snapshot-content.js';
// A Phema's panels and their places on its grid, as the chooser's diagram draws them.
export function layoutOutline(phema){
 try{
  const layout=composition(phema).presentation?.document?.design?.layout||{},columns=Number(layout.columns)||12;
  return {columns,panels:(Array.isArray(layout.children)?layout.children:[]).slice(0,64).map((node,index)=>{const p=node?.position||{};
   return {label:String(node?.title||node?.label||'Panel '+(index+1)).slice(0,200),column:Number(p.column)||1,row:Number(p.row)||index+1,
    columnSpan:Number(p.columnSpan)||columns,rowSpan:Number(p.rowSpan)||1};})};
 }catch{return {columns:12,panels:[]};}
}
const composition = phema => {
 const parts=phema?.sections?.flatMap(s=>s.content||[]).filter(n=>n.type==='phemacast:composition');
 if(parts?.length!==1)throw Error('A resolved selection Phema is required.');
 return parts[0];
};
// The owner answered an open with no Phema it resolved. The error carries its key, so where it shows (the chooser's
// status line, a link's or a page's note) it reads in the viewer's language and redraws in another; `text`, where the
// caller has it, also puts the message itself in that language, for a toast that shows only the message.
const UNRESOLVED='The owner did not return a resolved Phema.';
const unresolved=(text=key=>key)=>Object.assign(Error(text(UNRESOLVED)),{uiKey:UNRESOLVED,uiArgs:[]});
const el=(tag,text='',className='')=>{const node=document.createElement(tag);node.textContent=text;node.className=className;return node;};
// A saved value on one line: a list joined with commas, an object's own entries as "name value".
// What to ask the owner for when opening a snapshot: the values its Phema was opened with, so the owner returns the
// definition the snapshot was saved from. Its `parameters` also hold what the views kept on top (a tab, a chart
// range); the owner would bind those into another definition, and the Terminal would refuse the snapshot as
// another revision. A snapshot saved before it kept them apart opens with the values the open
// form asks for, as parameter mode does: the owner fills the others from their defaults.
export function openedWith(snapshot,schema){
 if(snapshot.phemaParameters&&typeof snapshot.phemaParameters==='object'&&!Array.isArray(snapshot.phemaParameters))return snapshot.phemaParameters;
 const saved=snapshot.parameters||{},properties=schema?.properties||{};
 return Object.fromEntries(Object.entries(saved).filter(([key])=>Object.hasOwn(properties,key)&&properties[key]?.readOnly!==true));
}
// What kind of failure kept an open from finishing, as the host names it (pulse_forms.failure), in the viewer's language;
// the owner's own reason, when it refused with one, is shown instead.
export const OPEN_FAILURES={
 timeout:'The layout owner did not answer in time. Try again.',
 unavailable:'The layout owner cannot be found or reached now. Try again later.',
 denied:'Plaza or the layout owner did not allow this account to open it.',
 busy:'The site is busy. Try again in a moment.',
 server:'The layout owner had a server error. Try again.',
 invalid:'The layout owner sent an answer that cannot be used. Try again.'};
// The owner refused a read with its own reason. Right for an open; a library's list that couldn't be read says so itself
// (LIST_UNREAD).
const OWNER_REFUSED='The layout owner could not open it: {0}';
const effects=['writesState','externalSend','paidExecution','startsJob','opensStream'];
const readonly=ref=>ref?.kind==='pulse'&&ref.refresh?.trigger==='manual'&&ref.extensions?.['phemacast:operation-binding']&&
 effects.every(k=>ref.extensions?.['phemacast:operation-effects']?.[k]===false)&&Object.keys(ref.extensions['phemacast:operation-effects']).length===effects.length;

async function protectedSession({phema,request,toEntry,workspaceId}){
 const refs=composition(phema).references;
 if(!refs?.length||refs.some(ref=>!readonly(ref)))throw Error('Selection requires protected, effect-free owner reads.');
 const mount=await request('/api/instances',{method:'POST',body:{entry:toEntry(phema),command:'CONTENT',sourceMode:'parameters',workspaceId}});
 if(!mount?.id)throw Error('Selection mount returned no identity.');
 const path='/api/instances/'+encodeURIComponent(mount.id),capability=mount.content?.transportCapability;
 let closed=false,heartbeat;
 const close=async()=>{if(!closed){closed=true;clearInterval(heartbeat);await request(path,{method:'DELETE'});}};
 if(capability?.id!=='phemacast:neutral-operation-form'||!['1.0.0','1.1.0'].includes(capability.version)){
  await close();throw Error('Protected selection transport is unavailable.');
 }
 heartbeat=setInterval(()=>{if(!closed)request(path).catch(()=>{});},30000);
 heartbeat?.unref?.();  // a library's session is kept open between uses: under node (the tests) it keeps nothing running
 return {close,async read(reference,inputs){
  if(closed)throw Error('Selection dialog is closed.');
  if(!refs.some(r=>r.id===reference))throw Error('Undeclared selection reference.');
  const intent=crypto.randomUUID().replaceAll('-','');
  const prepared=await request(path+'/content',{method:'POST',body:{operation:'prepare-interaction',references:[reference],inputs,requestKey:intent}});
  if(prepared.intentId!==intent||prepared.state!=='prepared'||!/^[a-f0-9]{64}$/.test(prepared.wireDigest))throw Error('Selection preparation could not be verified.');
  const result=await request(path+'/content',{method:'POST',body:{operation:'invoke-interaction',references:[reference],requestKey:intent,wireDigest:prepared.wireDigest}});
  if(result.intentId!==intent||result.wireDigest!==prepared.wireDigest)throw Error('Selection result could not be verified.');
  // The owner refused or the call did not finish: say so in the viewer's language, with the owner's reason when it gave
  // one, else what kind of failure it was when the host knows it.
  if(result.state!=='complete'){const reason=typeof result.refusal==='string'&&result.refusal.trim()?result.refusal.trim():null;
   const kind=Object.hasOwn(OPEN_FAILURES,result.failure)?OPEN_FAILURES[result.failure]:null;
   const uiKey=reason?OWNER_REFUSED:kind||'The layout could not be opened. Try again.';
   throw Object.assign(Error(reason?'The layout owner could not open it: '+reason:uiKey),{uiKey,uiArgs:reason?[reason]:[],...(kind&&!reason?{failure:result.failure}:{})});}
  return result.value;
 }};
}

/** The starter workspace an owner publishes in its catalog (phemacast.core.starter_workspace): the one Phema with
 * the identity `getting-started` carries `phemacast:starter-workspace`, a name and the catalog keys to open in
 * order. Each is opened with no parameters through the owner's own selection, as Open in New Data Browser would.
 * Returns null when the owner publishes none; nothing here chooses what a workspace holds. */
export const STARTER_PHEMA='getting-started';
export async function readStarterWorkspace({phema,request,toEntry,workspaceId,locale='en',limit=12,onProgress=()=>{}}){
 const entry=composition(phema).extensions?.['phemacast:selector-entry'];
 if(entry?.version!=='1.0.0'||!entry.phema)throw Error('The owner has not declared a Phema selector.');
 toEntry(entry.phema);
 const picker=composition(entry.phema).extensions?.['phemacast:selection'];
 if(picker?.version!=='1.0.0'||!picker.catalogReference||!picker.openReference)throw Error('The owner selection definition is invalid.');
 const session=await protectedSession({phema:entry.phema,request,toEntry,workspaceId});
 try{
  const catalog=await session.read(picker.catalogReference,{query:''});
  if(catalog?.schema!=='phemacast:selection-catalog/1'||!Array.isArray(catalog.items)||catalog.items.length>200)throw Error('The owner returned an invalid Phema list.');
  const open=async item=>{
   const value=await session.read(picker.openReference,{key:item.key,revision:item.revision,source_mode:'parameters',parameters:{}});
   if(!value?.phema||value.resolved!==true||value.source_mode!=='parameters')throw unresolved();
   toEntry(value.phema);return value.phema;
  };
  const starters=catalog.items.filter(item=>item?.phemaId===STARTER_PHEMA&&item.available===true);
  if(starters.length!==1)return null;
  const document=await open(starters[0]),starter=composition(document).extensions?.['phemacast:starter-workspace'];
  if(starter?.version!=='1.0.0'||typeof starter.name!=='string'||!starter.name.trim()||!Array.isArray(starter.items)||
     !starter.items.length||starter.items.length>12||starter.items.some(item=>typeof item?.key!=='string'))
   throw Error('The starter workspace definition is invalid.');
  // The starter's name in the viewer's language, from the starter document's own messages.
  const bundles=[composition(document).presentation?.document?.extensions?.['phemacast:ui'],starters[0].extensions?.['phemacast:ui']]
   .map(bundle=>{try{return bundle?validateUIBundle(bundle):null;}catch{return null;}});
  const name=resolveUIMessage(bundles,locale,starter.name,(_locale,key)=>key).trim().slice(0,60);
  const phemas=[],skipped=[],listed=starter.items.slice(0,limit);
  for(const [index,{key}] of listed.entries()){
   const item=catalog.items.find(row=>row?.key===key);
   // An entry this account cannot open stays out; the others still open.
   if(!item?.available){skipped.push(key);continue;}
   // Each read is one call to the owner, one after another: the window says which one it waits for.
   try{onProgress({name,index:index+1,total:listed.length});}catch{}
   try{phemas.push(await open(item));}catch(error){skipped.push(key);console.warn('Starter workspace:',key,error.message);}
  }
  return {name,phemas,skipped};
 }finally{await session.close().catch(error=>console.error('Starter workspace cleanup:',error.message));}
}

/** Workspace templates an owner publishes in its catalog (phemacast.core.workspace_template): each is one Phema
 * carrying `phemacast:workspace-template`, a name, the roles it is made for and its tabs, each tab naming the catalog
 * keys of its pages with the values to open them with. The owner's list item carries the same declaration, so the
 * templates are listed without opening each one. Nothing here chooses what a template holds. */
export const WORKSPACE_TEMPLATE='phemacast:workspace-template';
const ROLE=/^[a-z][a-z0-9-]{0,39}$/,VALUE_NAME=/^[A-Za-z][A-Za-z0-9_]{0,63}$/;
const named=value=>typeof value==='string'&&value.trim()!==''&&value.length<=60;
/** The declaration when it is one, as phemacast.core.workspace_template.validate checks it; null otherwise. */
export function workspaceTemplate(value){
 const exactly=(object,keys)=>object&&typeof object==='object'&&!Array.isArray(object)&&Object.keys(object).sort().join()===keys.slice().sort().join();
 if(!exactly(value,['version','name','roles','tabs'])||value.version!=='1.0.0'||!named(value.name))return null;
 if(!Array.isArray(value.roles)||!value.roles.length||value.roles.length>8||new Set(value.roles).size!==value.roles.length||
    value.roles.some(role=>typeof role!=='string'||!ROLE.test(role)))return null;
 if(!Array.isArray(value.tabs)||!value.tabs.length||value.tabs.length>6)return null;
 let count=0;const tabs=new Set();
 for(const tab of value.tabs){
  if(!exactly(tab,['name','items'])||!named(tab.name)||tabs.has(tab.name)||!Array.isArray(tab.items)||!tab.items.length)return null;
  tabs.add(tab.name);const keys=new Set();
  for(const item of tab.items){
   if(!item||typeof item!=='object'||typeof item.key!=='string'||!item.key||item.key.length>200||keys.has(item.key))return null;
   if(Object.keys(item).some(k=>k!=='key'&&k!=='parameters'))return null;
   const values=item.parameters??{};
   if(!values||typeof values!=='object'||Array.isArray(values)||Object.keys(values).length>32||
      Object.keys(values).some(k=>!VALUE_NAME.test(k))||JSON.stringify(values).length>4096)return null;
   keys.add(item.key);count++;
  }
 }
 return count<=12?value:null;
}
/** The template a resolved Phema carries, with its own messages; null when it carries none (or an invalid one). */
export function templateIn(phema){
 try{
  const part=composition(phema),template=workspaceTemplate(part.extensions?.[WORKSPACE_TEMPLATE]);
  if(!template)return null;
  const bundle=part.presentation?.document?.extensions?.['phemacast:ui'];
  return {template,bundles:[(()=>{try{return bundle?validateUIBundle(bundle):null;}catch{return null;}})()].filter(Boolean)};
 }catch{return null;}
}
const bundlesOf=item=>[(()=>{try{const bundle=item?.extensions?.['phemacast:ui'];return bundle?validateUIBundle(bundle):null;}catch{return null;}})()].filter(Boolean);
/** The workspace templates the owner lists now, in its order: each with its key, its declaration, and its name,
 * description and tab names in the viewer's language. */
export async function readWorkspaceTemplates({phema,request,toEntry,workspaceId,locale='en'}){
 const {picker,session}=await ownerLibrary({phema,request,toEntry,workspaceId});
 try{
  const catalog=await session.read(picker.catalogReference,{query:''});
  if(catalog?.schema!=='phemacast:selection-catalog/1'||!Array.isArray(catalog.items)||catalog.items.length>200)throw Error('The owner returned an invalid Phema list.');
  return catalog.items.flatMap(item=>{
   const template=item?.available===true&&typeof item.key==='string'?workspaceTemplate(item.extensions?.[WORKSPACE_TEMPLATE]):null;
   if(!template)return [];
   const bundles=bundlesOf(item),say=text=>resolveUIMessage(bundles,locale,text,(_locale,key)=>key);
   return [{key:item.key,template,bundles,name:say(template.name).trim().slice(0,60)||template.name,
     description:typeof item.description==='string'?say(item.description).slice(0,300):'',roles:template.roles.slice(),
     tabs:template.tabs.map(tab=>say(tab.name).slice(0,60))}];
  });
 }finally{await session.close().catch(error=>console.error('Workspace templates cleanup:',error.message));}
}
/** Opens a template's pages through the owner's own selection, as Open in New Data Browser would, each with the
 * values the template gives it, one read after another. Returns its tabs with the Phemas that opened; a page this
 * account cannot open is skipped and the others still open. */
export async function openWorkspaceTemplate({phema,request,toEntry,workspaceId,template,onProgress=()=>{}}){
 if(!workspaceTemplate(template))throw Error('The workspace template definition is invalid.');
 const {picker,session}=await ownerLibrary({phema,request,toEntry,workspaceId});
 try{
  const catalog=await session.read(picker.catalogReference,{query:''});
  if(catalog?.schema!=='phemacast:selection-catalog/1'||!Array.isArray(catalog.items)||catalog.items.length>200)throw Error('The owner returned an invalid Phema list.');
  const total=template.tabs.reduce((n,tab)=>n+tab.items.length,0),tabs=[],skipped=[];let index=0;
  for(const tab of template.tabs){
   const phemas=[];
   for(const {key,parameters} of tab.items){
    index++;
    const item=catalog.items.find(row=>row?.key===key);
    if(!item?.available){skipped.push(key);continue;}
    try{onProgress({index,total});}catch{}
    try{
     const value=await session.read(picker.openReference,{key:item.key,revision:item.revision,source_mode:'parameters',parameters:parameters||{}});
     if(!value?.phema||value.resolved!==true||value.source_mode!=='parameters')throw unresolved();
     toEntry(value.phema);phemas.push({phema:value.phema,key:item.key});
    }catch(error){skipped.push(key);console.warn('Workspace template:',key,error.message);}
   }
   tabs.push({name:tab.name,phemas});
  }
  return {tabs,skipped};
 }finally{await session.close().catch(error=>console.error('Workspace template cleanup:',error.message));}
}

// A storage that has not answered after this long gets a note; its results join the list whenever they arrive.
const SLOW_MS=8000;
// An owner's selector entry: its `phemacast:selection` definition, its UI messages and a protected session for its reads.
async function ownerLibrary({phema,request,toEntry,workspaceId}){
 const entry=composition(phema).extensions?.['phemacast:selector-entry'];
 if(entry?.version!=='1.0.0'||!entry.phema)throw Error('The owner has not declared a Phema selector.');
 toEntry(entry.phema);
 const picker=composition(entry.phema).extensions?.['phemacast:selection'];
 if(picker?.version!=='1.0.0'||!picker.catalogReference||!picker.openReference)throw Error('The owner selection definition is invalid.');
 const declared=composition(entry.phema).presentation?.document?.extensions?.['phemacast:ui'];
 const ui=declared?validateUIBundle(declared):null;
 return {picker,ui,session:await protectedSession({phema:entry.phema,request,toEntry,workspaceId})};
}

// The agent libraries this account may use now, as the dialog's storage list names them (not this Terminal's own).
// Why a library could not be asked, as the window reads it (the Terminal's own sentence, or the owner's): by its key in
// the viewer's language when the error carries one (as the chooser's notes say it), else its message as it came.
const reasonOf=(error,text=key=>key)=>{const args=Array.isArray(error?.uiArgs)?error.uiArgs:[];
 return String(error?.uiKey?String(text(error.uiKey,...args)).replace(/\{(\d+)\}/g,(match,i)=>args[i]??match):error?.message||error||'').slice(0,300);};
/** A library that did not answer when nothing else offered what was asked: an error that names it
 * and says why, the site's "busy, try again in N s" included, instead of the "not offered" a null would turn into.
 * Each library by its name in the window's language (`text`); a library whose list (its catalog) could not be read
 * (`list`) says that, never that an owner could not open something (#944). */
const LIST_UNREAD='Could not read the list of {0}: {1}';
export function notAsked(failures,text=key=>key){
 const names=[...new Set(failures.map(row=>text(row.library)))].join(', '),reason=failures[0].reason;
 const uiKey=failures.every(row=>row.list===true)?LIST_UNREAD:'Could not ask {0}: {1}';
 return Object.assign(Error(uiKey.replace('{0}',()=>names).replace('{1}',()=>reason)),{uiKey,uiArgs:[names,reason]});
}
// Why a library's list could not be read: the owner's own reason when it refused, else as reasonOf says it.
const listReason=(error,text)=>error?.uiKey===OWNER_REFUSED&&typeof error.uiArgs?.[0]==='string'?error.uiArgs[0].slice(0,300):reasonOf(error,text);
// A library's list read failed: its row in the failures notAsked names.
const listFailure=(storage,error,text)=>({library:storage.name,reason:listReason(error,text),list:true});
/** A catalog page's parameters as an AI app passes them, from the item's own parameterSchema (release 0.3.1 T2): each one
 * it declares (a readOnly one too, which a page is opened with, such as Risk Controller's organization), with its title,
 * whether it takes several values (`many`) and an example of its value, in the shape it takes. Null when the item
 * declares no parameterSchema. */
export function parametersOf(schema){
 const properties=schema&&typeof schema==='object'&&schema.properties&&typeof schema.properties==='object'?schema.properties:null;
 if(!properties)return null;
 return Object.entries(properties).slice(0,40).map(([name,rule])=>{
  rule=rule&&typeof rule==='object'?rule:{};
  const example=Array.isArray(rule.examples)&&rule.examples.length?rule.examples[0]:rule.default,shown=JSON.stringify(example);
  return {name,...(typeof rule.title==='string'&&rule.title.trim()?{title:rule.title.trim().slice(0,80)}:{}),
   many:rule.type==='array'&&rule.maxItems!==1,...(example!==undefined&&shown!==undefined&&shown.length<=200?{example}:{})};
 });
}
async function librariesOf(storages){
 if(typeof storages!=='function')return [];
 const found=await Promise.resolve().then(storages);
 return (Array.isArray(found)?found:[]).filter(row=>row?.id&&row.id!==TERMINAL&&typeof row.selector==='function'&&typeof row.name==='string');
}

/** One search over every place Phemas are stored: this Terminal's own store (`/api/kept-phemas`) and each agent
 * library `storages()` discovers. Each storage has a checkbox; the merged list labels each result with its storage.
 * `preference` keeps the storages left out and the Arrange windows choice in the Terminal's store
 * ({get()→{excluded,arrange}|null, set(value)}). */
// The libraries' default lists (an empty search) as last shown, so the dialog opens on them while each library is asked
// again. A hint only: nothing opens from it, and each library's answer replaces it.
const CACHE_VERSION=1,CACHE_LIMIT=1_500_000;
function readListCache(cache){
 try{
  const value=JSON.parse(cache?.read?.()||'null');
  if(value?.version!==CACHE_VERSION||!Array.isArray(value.storages)||value.storages.length>50)return [];
  return value.storages.filter(row=>typeof row?.id==='string'&&row.id.startsWith('agent:')&&typeof row.name==='string'&&
   Array.isArray(row.items)&&row.items.length<=200&&row.items.every(item=>typeof item?.key==='string'&&typeof item.name==='string'))
   .map(row=>({id:row.id,name:row.name.slice(0,150),ui:row.ui?validateUIBundle(row.ui):null,items:row.items}));
 }catch{return [];}
}

// The window has no room for another page (twelve open): said before the owner is asked, in the viewer's language, with
// its key so a note redraws it in another (#944, #1141: at the limit an open waited a minute or more, then said it only in
// the status line).
const FULL={uiKey:'Close a browser before opening another.',uiArgs:[]};
const full=(text=key=>key)=>Object.assign(Error(text(FULL.uiKey)),FULL);
// A workspace template (a role workspace) opens a workspace of its own and needs no room: its catalog item carries the
// declaration, as the Phema it opens does (openChosenPhema). A key's `template:` prefix says nothing: the pages built in
// as presentations (MAS Manager, AI Designer) are still listed so, and open as pages.
const opensWorkspace=item=>!!workspaceTemplate(item?.extensions?.[WORKSPACE_TEMPLATE]);
// An agent library's selector and protected session is kept after its first use and closed ten minutes after its last
// (librarySetup).
const SETUP_IDLE_MS=600_000;
const keptLibrary=storage=>typeof storage?.id==='string'&&storage.id.startsWith('agent:');
/** `room()` says whether the window can take one more page: false at its limit. A workspace template opens a workspace
 * of its own and needs none (opensWorkspace). */
export function installPhemaSelector({request,toEntry,workspaceId,text=x=>x,onOpen,previews=null,trustOwner=null,storages:discover=null,preference=null,cache=null,singlePage=null,room=null}){
 let active;
 // Each agent library's setup, kept for this Terminal tab (the Terminal installs one chooser per page) after its first
 // use (#837: every search, open and AI-app read started two Browser workers and two Plaza checks per library again,
 // about 25 s). Keyed by the library and the workspace its page was mounted in. Signing out reloads the page, which ends
 // them all; the Terminal stops their Browser workers once their heartbeats stop.
 const SETUPS=new Map();
 // Forget a kept library session and close it (a read failed): the next use opens a new one.
 function forgetSetup(setup){
  if(!setup)return;
  for(const [key,kept] of SETUPS)if(kept.setup===setup){clearTimeout(kept.timer);SETUPS.delete(key);}
  setup.then(({session})=>session.close()).catch(()=>{});
 }
 // A library's setup ({picker, ui, session}): the one kept for it, each use restarting its ten idle minutes, or a new one.
 // A storage that isn't an agent library (one owner's catalog given to the dialog) gets a new one, which its user closes.
 function librarySetup(storage){
  const open=()=>Promise.resolve().then(()=>storage.selector()).then(phema=>ownerLibrary({phema,request,toEntry,workspaceId:workspaceId()}));
  if(!keptLibrary(storage))return open();
  const key=storage.id+'\n'+workspaceId();
  let kept=SETUPS.get(key);
  if(!kept){
   kept={setup:open(),timer:null};SETUPS.set(key,kept);
   const mine=kept;mine.setup.catch(()=>{if(SETUPS.get(key)===mine){clearTimeout(mine.timer);SETUPS.delete(key);}});
  }
  clearTimeout(kept.timer);
  const idle=kept;idle.timer=setTimeout(()=>{if(SETUPS.get(key)===idle)forgetSetup(idle.setup);},SETUP_IDLE_MS);
  idle.timer?.unref?.();  // under node (the tests), the idle timer alone keeps nothing running
  return kept.setup;
 }
 // Done with a setup: a kept one stays open for the next use; any other closes.
 const doneWith=(storage,setup)=>{if(setup&&!keptLibrary(storage))setup.then(({session})=>session.close()).catch(()=>{});};
 // Open one item a library's catalog listed (searchLibraries), as the dialog's Open does with its parameters: the owner
 // resolves it, and the window opens it where `onOpen` puts a new window.
 async function openListed(item,storages,options,parameters={}){
  const storage=(await librariesOf(storages)).find(row=>row.id===item.storage);
  if(!storage)throw Error('That library is not available now; search again.');
  const pending=librarySetup(storage),setup=await pending;
  try{
   const listed=await setup.session.read(setup.picker.catalogReference,{query:item.name}).catch(error=>{forgetSetup(pending);throw notAsked([listFailure(storage,error,text)],text);});
   const entry=(listed?.items||[]).find(row=>row?.key===item.key);
   if(!entry)throw Error('That Phema is no longer in its library; search again.');
   await openEntry(setup,entry,options,parameters);
   return {name:item.name,library:item.library};
  }finally{doneWith(storage,pending);}
 }
 // The owner resolves one entry of its catalog through the library's open session, and the window opens it.
 async function openEntry(setup,entry,options,parameters){
  // No room for another page: said before the owner is asked to open it, once its catalog item says it isn't a template.
  if(room?.()===false&&!opensWorkspace(entry))throw full(text);
  const value=await setup.session.read(setup.picker.openReference,{key:entry.key,revision:entry.revision,source_mode:'parameters',parameters});
  if(!value?.phema||value.resolved!==true||value.source_mode!=='parameters')throw unresolved(text);
  toEntry(value.phema);
  await onOpen({phema:value.phema,sourceMode:'parameters',target:'new',selectionKey:entry.key,...options});
 }
 // Open a key in the one library whose owner is known (universal search's row names the agent that answered
 // it): only that library is resolved and listed, and that same session opens it. Undefined when that
 // library isn't among this account's, or answered without the key; the caller then asks every library.
 async function openInOwnersLibrary({wanted,prefixes,storage,name,say,options,parameters}){
  say('Finding {0} on {1}…',name||wanted,text(storage.uiKey||storage.name));
  let pending=null,setup=null,entry=null,listing=false;
  try{
   try{
    pending=librarySetup(storage);setup=await pending;listing=true;
    const listed=await setup.session.read(setup.picker.catalogReference,{query:''});
    if(listed?.schema!=='phemacast:selection-catalog/1'||!Array.isArray(listed.items))throw Error('The owner returned an invalid Phema list.');
    const items=listed.items.slice(0,200).filter(row=>typeof row?.key==='string'&&typeof row.name==='string'&&row.available!==false);
    entry=prefixes.map(prefix=>items.find(row=>row.key===prefix+wanted)).find(Boolean);
   }catch(error){forgetSetup(pending);pending=null;
    throw notAsked([listing?listFailure(storage,error,text):{library:storage.name,reason:reasonOf(error,text)}],text);}  // as an open over every library says it
   if(!entry)return undefined;
   say('Opening {0}…',entry.name);
   await openEntry(setup,entry,options,parameters);
   return {name:entry.name,library:storage.name};
  }finally{doneWith(storage,pending);}
 }
 return {
 /** For an AI app (mcp_access.py search_phemas, open_phema): the Phemas each agent library lists for `query`, by
  * name and library name as the dialog shows them, without the dialog. A library that can't be asked is left out and
  * named in `unanswered`. Each library's session closes when its answer is in. */
 async searchLibraries({query='',storages=discover,library=null}={}){
  const found=[],unanswered=[],failures=[];
  // When this window last opened each one, or when it was saved if later, as the chooser's Last opened order uses.
  const remembered=preference?.get?.()||{},opened=new Map((Array.isArray(remembered.opened)?remembered.opened:[])
   .filter(row=>typeof row?.storage==='string'&&typeof row.key==='string'&&Number.isFinite(row.at)).map(row=>[row.storage+'\n'+row.key,row.at]));
  // `library`: only the library so named, when the AI app named one (asking every library in turn could take its open
  // past the minute it waits).
  const named=library?String(library).trim().toLowerCase():null;
  for(const storage of (await librariesOf(storages)).filter(row=>!named||row.name.trim().toLowerCase()===named)){
   let pending=null,listing=false;
   try{
    pending=librarySetup(storage);const setup=await pending;listing=true;
    const value=await setup.session.read(setup.picker.catalogReference,{query:String(query||'').slice(0,499)});
    if(value?.schema!=='phemacast:selection-catalog/1'||!Array.isArray(value.items))throw Error('The owner returned an invalid Phema list.');
    for(const item of value.items.slice(0,200))if(typeof item?.key==='string'&&typeof item.name==='string'&&item.available!==false){
     // Its name as the window shows it (`shownName`, where it differs), and in every language it gives (`names`), from
     // its own translations: an AI app names a page as the screen does (N3).
     const bundles=bundlesOf(item),shown=resolveUIMessage(bundles,globalThis.document?.documentElement?.lang||'en',item.name,(_locale,key)=>key);
     const names=[item.name,...Object.values(bundles[0]?.messages?.[item.name]||{}).filter(text=>typeof text==='string')];
     // The parameters it takes, so an AI app opens it with the right names (T2).
     const parameters=parametersOf(item.parameterSchema);
     found.push({name:item.name,...(shown&&shown!==item.name?{shownName:shown}:{}),names,description:typeof item.description==='string'?item.description:'',library:storage.name,storage:storage.id,key:item.key,
      ...(parameters?{parameters}:{}),
      ...(Number.isFinite(Number(item.savedAt))&&Number(item.savedAt)>0?{savedAt:Number(item.savedAt)}:{}),
      ...(opened.has(storage.id+'\n'+item.key)?{lastOpened:Math.round(opened.get(storage.id+'\n'+item.key)/1000)}:{})});
    }
   }catch(error){forgetSetup(pending);pending=null;unanswered.push(storage.name);
    // By the name an AI app's search names it (search_phemas pairs these with `unanswered`); notAsked says it in the
    // window's language.
    failures.push(listing?listFailure(storage,error,text):{library:storage.name,reason:reasonOf(error,text)});}
   finally{doneWith(storage,pending);}
  }
  // The chooser's order: newest opened or saved first, each library's own order after that, or by name if the person
  // sorts the chooser so.
  const when=item=>Math.max(item.lastOpened||0,item.savedAt||0),position=new Map(found.map((item,i)=>[item,i]));
  if(remembered.sort!=='name')found.sort((a,b)=>when(b)-when(a)||position.get(a)-position.get(b));
  else{const collator=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});found.sort((a,b)=>collator.compare(a.name,b.name)||position.get(a)-position.get(b));}
  return {found,unanswered,failures};
 },
 /** Open a library's Phema by its name (and library, when several have one so named), as the dialog's Open does with
  * its parameters: the owner resolves it, and the window opens it where `onOpen` puts a new window. */
 async openFromLibrary({name,library=null,storages=discover,options={}}){
  const wanted=String(name||'').trim().toLowerCase(),inLibrary=library?String(library).trim().toLowerCase():null;
  const {found,failures}=await this.searchLibraries({query:name,storages,library});
  // By its own name, or a name it gives in any language: the one the window shows (shownName) among them.
  const named=item=>[item.name,item.shownName,...(item.names||[])].some(text=>typeof text==='string'&&text.trim().toLowerCase()===wanted);
  const matches=found.filter(item=>named(item)&&(!inLibrary||item.library.trim().toLowerCase()===inLibrary));
  if(!matches.length&&failures.length)throw notAsked(failures,text);
  if(!matches.length)return null;
  if(matches.length>1)throw Error('Several libraries have a Phema named '+name+': '+matches.map(item=>item.library).join(', ')+'. Name the library.');
  return openListed(matches[0],storages,options);
 },
 /** Open the Phema a link names by its catalog key without its prefix (open-link.js: https://retis.ai/v/<key>):
  * `library:<key>` first, then `template:<key>`, among what the agent libraries offer this account now, opened as
  * openFromLibrary opens one. The key goes to the owner as its own catalog listed it. Null when none offers it.
  * `prefixes` narrows the catalogs tried, in order: a view's openPhema names the one its page is listed under. The owner
  * opens it with `parameters` (its page values), else with its defaults. */
 async openByKey({key,prefixes=['library:','template:'],storages=discover,options={},parameters={},owner=null,name='',onStep=null}){
  const wanted=String(key||'');
  if(!wanted)return null;
  // No room for another page: openEntry says so once the catalog names the item, before the owner is asked to open it
  // (a role workspace's link still opens).
  // `owner`: the agent whose search answered this key (universal search); `onStep(key,...args)` hears each step as it
  // starts. A link or a Recent item knows only the key, and every library is asked as before.
  const say=(...args)=>{try{onStep?.(...args);}catch{}};
  const mine=owner?(await librariesOf(storages)).find(row=>row.id==='agent:'+owner):null;
  if(mine){const opened=await openInOwnersLibrary({wanted,prefixes,storage:mine,name,say,options,parameters});if(opened!==undefined)return opened;}
  const {found,failures}=await this.searchLibraries({query:'',storages});
  const item=prefixes.map(prefix=>found.find(row=>row.key===prefix+wanted)).find(Boolean);
  // Not found while a library didn't answer (the site gateway refused it, say): its reason, never "not offered".
  if(!item&&failures.length)throw notAsked(failures,text);
  // `parameters`: page values the page opens set to (universal search opens a page on the chosen instrument).
  return item?openListed(item,storages,options,parameters):null;
 },
 /** The page this Terminal keeps for a program on this computer or another (`local:<id>`, `local:<computer>:<id>`, as
  * the chooser lists them): {name, phema, source}, or null when none is kept under that key. A view's openPlace opens
  * it (openKept) and its invokeAt sends calls through an instance of it (open-link.js createPlaceCaller). */
 async keptPhema({key}){
  const wanted=String(key||'');
  if(!wanted.startsWith('local:'))return null;
  let rows=[];try{const value=await request('/api/kept-phemas');rows=Array.isArray(value?.phemas)?value.phemas:[];}catch{return null;}
  const row=rows.find(item=>item?.source?.key===wanted);
  if(!row)return null;
  const kept=await request('/api/kept-phemas/'+encodeURIComponent(row.id));
  toEntry(kept.phema);
  return {name:row.name,phema:kept.phema,source:kept.source||null};
 },
 /** That page, opened as the chooser opens a kept Phema: a view's openPlace (Alvin, 2026-12-13). Null when none is
  * kept under that key. */
 async openKept({key,options={}}){
  const kept=await this.keptPhema({key});
  if(!kept)return null;
  await onOpen({phema:kept.phema,sourceMode:'parameters',target:'new',selectionKey:kept.source?.key||null,...options});
  return {name:kept.name};
 },
 /** Phemas kept in this Terminal, when no agent library can be asked. Opens only when there are some. */
 async openSaved(options={}){
  let kept=[];try{const value=await request('/api/kept-phemas');kept=Array.isArray(value?.phemas)?value.phemas:[];}catch{kept=[];}
  return kept.length?this.open({...options,phema:null,storages:null}):null;
 },
 /** `phema`, an owner's resolved Phema that declares a selector, searches that one library (named `name`);
  * otherwise `storages` (by default the discovery given at install) lists the agent libraries. `pick`, when given,
  * makes the dialog choose a Phema instead of opening it: the chosen one goes to pick({name, key, storage, phemaId,
  * preview, picture}), with the last screenshot this Terminal saved of it as a data: URL when there is one. */
 open({phema=null,name=null,storages=discover,target:initialTarget='new',current=null,pick=null}={}){
  if(active){active.search.focus();return active.dialog;}
  if(phema)composition(phema);
  const lang=()=>document.documentElement.lang||'en';
  const itemUI=new WeakMap(),storageOf=new WeakMap(),states=[];
  // An item's own messages, then its storage's, then the other storages' and the Terminal's own.
  const bundles=item=>{const own=storageOf.get(item)?.ui||null;return [itemUI.get(item)||null,own,...states.map(s=>s.ui).filter(b=>b&&b!==own)];};
  const say=(key,item,args=[])=>resolveUIMessage(bundles(item),lang(),key,(_locale,key)=>text(key)).replace(/\{(\d+)\}/g,(match,i)=>args[i]??match);
  const put=(node,key,item,args=[])=>{node.textContent=say(key,item,args);node.dataset.uiKey=key;node.dataset.uiArgs=JSON.stringify(args);return node;};
  const label=(tag,key,className='',item,args=[])=>put(el(tag,'',className),key,item,args);
  const attribute=(node,name,key,item)=>{node.setAttribute(name,say(key,item));node.setAttribute('data-ui-attr-'+name,JSON.stringify({key,args:[]}));};
  const scoped=(node,bundle)=>{if(bundle)node.dataset.phemaUi=JSON.stringify(bundle);else delete node.dataset.phemaUi;};
  const dialog=el('dialog','','phema-selector');attribute(dialog,'aria-label','Phema layouts');
  const busy=createOwnerBusy(dialog,{label:()=>say('Loading Phemas…'),elapsed:seconds=>say('{0} s',undefined,[seconds])});
  const header=el('header'),heading=label('strong',pick?'Choose a Phema to copy':'Phema layouts'),dismiss=el('button','×');
  dismiss.type='button';attribute(dismiss,'aria-label','Close dialog');header.append(heading,dismiss);
  const searchForm=el('form','','ps-search'),search=el('input'),find=label('button','Search'),refresh=el('button','↻');
  search.type='search';attribute(search,'placeholder','Search Phemas');attribute(search,'aria-label','Search Phemas');search.maxLength=499;
  // Emptying the box lists everything again, as Search with an empty box does (#726).
  search.addEventListener('input',()=>{if(!search.value.trim()){places.clear();load();}});
  find.type='submit';refresh.type='button';attribute(refresh,'aria-label','Refresh Phema list');
  const remembered=preference?.get?.()||{},excluded=new Set(Array.isArray(remembered.excluded)?remembered.excluded:[]);
  // When this window opened each Phema from here (newest 100), for sorting by Last opened.
  const opened=new Map((Array.isArray(remembered.opened)?remembered.opened:[]).filter(row=>typeof row?.storage==='string'&&typeof row.key==='string'&&Number.isFinite(row.at))
   .map(row=>[row.storage+'\n'+row.key,row]));
  // Where to search: one checkbox per storage, kept as this window's preference.
  const storageBar=el('div','','ps-storages');storageBar.setAttribute('role','group');attribute(storageBar,'aria-label','Search in');storageBar.append(label('span','Search in','ps-storages-label'));
  // The list's order: the Phemas this window opened most recently first and the others in each storage's own order,
  // or by name in the window's language.
  const sortField=el('label','','ps-sort'),sort=el('select');attribute(sort,'aria-label','Sort by');
  for(const [key,value] of [['Last opened','opened'],['Name','name']]){const option=label('option',key);option.value=value;sort.append(option);}
  sort.value=remembered.sort==='name'?'name':'opened';sortField.append(label('span','Sort by'),sort);
  searchForm.append(search,find,refresh,storageBar,sortField);
  const status=el('p','','ps-status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const notes=el('p','','ps-storage-notes'),statusRow=el('div','','ps-status-row');notes.hidden=true;statusRow.append(status,notes);
  const body=el('div','','ps-columns'),catalog=el('aside','','ps-catalog'),detail=el('section','','ps-detail');
  catalog.setAttribute('role','listbox');attribute(catalog,'aria-label','Phemas');attribute(detail,'aria-label','Phema preview');body.append(catalog,detail);
  // Working in the shown Phema's form or source mode makes it the viewer's pick.
  detail.addEventListener('input',()=>{if(selection)picked=true;});detail.addEventListener('change',()=>{if(selection)picked=true;});
  const listBox=el('div','','ps-list');catalog.append(listBox);
  const footer=el('footer'),target=el('select'),targetLabel=el('label'),open=el('button','','ps-primary');targetLabel.append(label('span','Open layout in'));open.append(label('span','Open Phema'));
  attribute(target,'aria-label','Open layout in');for(const [key,value] of [['New Data Browser','new'],['Current Data Browser','current']]){const option=label('option',key);option.value=value;target.append(option);}
  target.value=initialTarget==='current'?'current':'new';targetLabel.append(target);open.type='button';open.disabled=true;
  // Opening into the current Data Browser replaces its layout and symbols; say so before it happens.
  const replaces=label('small',"Opening replaces this browser's content.",'ps-replace-note');
  // A new Data Browser either tiles every window again or leaves the open ones where they are. Tiling is off until the
  // person ticks it, and only their own tick or untick is kept: opening a Phema keeps what they chose, or nothing
  // (Alvin, 2026-11-27: "never rearrange automatically unless user ask for it"; ticked by default, it re-tiled Claude
  // Test on 2026-12-11).
  const arrangeField=el('label','','ps-arrange'),arrange=el('input');arrange.type='checkbox';arrange.checked=remembered.arrange===true;
  let arrangeChosen=typeof remembered.arrange==='boolean'?remembered.arrange:undefined;
  arrangeField.append(arrange,label('span','Arrange windows'));attribute(arrangeField,'title','Tile all Data Browsers after opening');
  // A workspace showing one page at a time keeps doing so: the new page opens in front, and Arrange windows tiles the
  // others behind it, out of sight. One line under the box says so, and names the button that shows them side by side
  // (Alvin: "(b) Explain beside it").
  const arrangeBox=el('div','','ps-arrange-box'),arrangeNote=label('small','In single-page view they are tiled out of sight; Tile all browsers under Terminal commands shows them side by side.','ps-arrange-note');
  attribute(arrangeNote,'title','In single-page view they are tiled out of sight; Tile all browsers under Terminal commands shows them side by side.');arrangeBox.append(arrangeField,arrangeNote);
  const placement=()=>{replaces.hidden=target.value!=='current';arrangeBox.hidden=target.value==='current';arrangeNote.hidden=singlePage?.()!==true;};placement();target.onchange=placement;
  // Beside Open: while a row from the libraries' last lists waits for its library, its seconds; then why it can't open.
  const openNote=el('small','','ps-open-note');openNote.setAttribute('role','status');openNote.setAttribute('aria-live','polite');openNote.hidden=true;
  footer.append(targetLabel,replaces,arrangeBox,openNote,open);dialog.append(header,searchForm,statusRow,body,footer);
  // Choosing a Phema opens nothing: no window to open it in, and one button that hands it over.
  if(pick){targetLabel.hidden=true;replaces.hidden=true;arrangeBox.hidden=true;open.replaceChildren(label('span','Use this Phema'));}
  let closed=false,opening=false,picked=false,selection,controls=[],mode,shot,chosen=null,savedRows=[],discovery=null,discovering=false;
  // When the list began waiting for its places, and the timer that counts its seconds while it says so.
  let loadingSince=0,loadingTick=null;
  // When discovery last began asking which libraries this account may use (#726: nothing said which place still connected).
  let discoverySince=0;
  // Plaza's lists on this account's own Phemas (who may see, open and change each), read once per dialog.
  const permissions=request('/api/phema-permissions').catch(()=>null);
  // Each library's default list as it last answered, kept as a hint for the next opening (see readListCache).
  const caching=typeof storages==='function'&&!phema&&!!cache,cached=caching?readListCache(cache):[],listed=new Map(cached.map(row=>[row.id,row]));
  function saveLists(){
   if(!caching)return;
   try{
    const value=JSON.stringify({version:CACHE_VERSION,storages:[...listed.values()].map(({id,name,ui,items})=>({id,name,ui,items}))});
    if(value.length<=CACHE_LIMIT)cache.write(value);
   }catch{/* A full or blocked browser store only loses the hint. */}
  }
  const remember=()=>{
   const value={excluded:[...excluded].slice(-50),...(arrangeChosen===undefined?{}:{arrange:arrangeChosen}),sort:sort.value,opened:[...opened.values()].sort((a,b)=>b.at-a.at).slice(0,100)};
   // Saving can be refused (a window that may not change settings); the choice still holds while the dialog is open.
   Promise.resolve().then(()=>preference?.set?.(value)).catch(error=>console.warn('Phema chooser preference:',error.message));
  };
  arrange.onchange=()=>{arrangeChosen=arrange.checked;remember();};sort.onchange=()=>{places.clear();remember();renderList();};
  const noteOpened=item=>{const storage=storageOf.get(item)?.storage.id;if(!storage)return;opened.set(storage+'\n'+item.key,{storage,key:item.key,at:Date.now()});remember();};
  // Saved screenshots arrive after the list; one can move a library's Phema up under Last opened.
  const unwatch=previews?.watch(()=>{if(closed)return;if(selection)paint(selection);if(sort.value==='opened'&&states.some(s=>s.items.length))renderList();});previews?.load();
  const report=error=>{if(!closed){if(error?.uiKey){put(status,error.uiKey,undefined,error.uiArgs||[]);return;}delete status.dataset.uiKey;delete status.dataset.uiArgs;status.textContent=error.message||String(error);}};
  const failure=error=>error?.uiKey?say(error.uiKey,undefined,error.uiArgs||[]):String(error?.message||error);
  // A library named after an agent shows its name in the window's language where the word table has it.
  const storageName=state=>say(state.storage.uiKey||state.storage.name);
  // A library's setup for the dialog: the kept one (each use keeps it ten more minutes), or the dialog's own for another storage.
  const setupOf=state=>state.setup=keptLibrary(state.storage)||!state.setup?librarySetup(state.storage):state.setup;
  // Open is ready as soon as the row is: one from the libraries' last lists waits for its library after the click (fresh).
  function update(){const fromSnapshot=mode?.value==='snapshot';
   if(pick){open.disabled=opening||!selection?.available;return;}
   open.disabled=opening||!selection?.available||(fromSnapshot?!chosen:mode?.value!=='parameters'||controls.some(c=>!c.input.checkValidity()));}
  // A row from the libraries' last lists is a hint: Open on it waits for its library's answer, counting the seconds beside
  // Open, then opens the row as the library answered it, or says there why it can't. A Phema kept in this Terminal (one
  // on this computer included) opens without an agent and waits for none.
  let pending=null;
  const quiet=()=>Object.assign(Error('Not opened.'),{quiet:true});
  const notOpened=(uiKey,uiArgs=[])=>Object.assign(Error(uiKey),{uiKey,uiArgs,beside:true});
  function fresh(item){
   const state=storageOf.get(item);
   // A row its library listed before it failed opens only once that library answers again.
   if(item&&!item.saved&&state?.phase==='failed')return Promise.reject(notOpened('Could not ask {0}: {1}',[storageName(state),state.reason||discovery||'']));
   if(!item||item.saved||state?.phase!=='loading')return Promise.resolve(item);
   return new Promise((resolve,reject)=>{
    const started=Date.now();
    const count=()=>{if(!closed)put(openNote,'Opens once {0} answers… {1} s',undefined,[storageName(state),String(Math.round((Date.now()-started)/1000))]);};
    openNote.classList.remove('ps-error');openNote.removeAttribute('title');openNote.hidden=false;count();const tick=setInterval(count,1000);
    pending={item,state,settle(error,row){clearInterval(tick);pending=null;openNote.hidden=true;if(error)reject(error);else resolve(row);}};
    answered();
   });
  }
  // Whenever the list is drawn again: the waited-for library answered, failed or left the list.
  function answered(){
   if(!pending)return;
   const {item,state,settle}=pending;
   if(closed||!state.included){settle(quiet());return;}  // closed, or the person left that library out
   if(!states.includes(state)){settle(notOpened('That library is not available now; search again.'));return;}
   if(state.phase==='loading')return;
   if(state.phase==='failed'){settle(notOpened('Could not ask {0}: {1}',[storageName(state),state.reason||discovery||'']));return;}
   const row=state.items.find(entry=>entry.key===item.key);
   if(!row?.available){settle(notOpened('That Phema is no longer in its library; search again.'));return;}
   settle(null,row);
  }
  // While a Phema opens: its name and the seconds it has waited, beside Open. Returns the stop.
  function opensFor(item){
   const started=Date.now(),name=say(item.name,item);
   const count=()=>{if(!closed)put(openNote,'Opening {0}… {1} s',undefined,[name,String(Math.round((Date.now()-started)/1000))]);};
   openNote.classList.remove('ps-error');openNote.removeAttribute('title');openNote.hidden=false;count();
   const tick=setInterval(count,1000);let stopped=false;
   return ()=>{if(stopped)return;stopped=true;clearInterval(tick);openNote.hidden=true;};
  }
  // Why Open did nothing: beside Open when it waited there, else in the status line; nothing when the person moved on.
  function notOpen(error){
   if(closed||error?.quiet)return;
   if(!error?.beside){report(error);return;}
   put(openNote,error.uiKey,undefined,error.uiArgs);openNote.title=openNote.textContent;openNote.classList.add('ps-error');openNote.hidden=false;
  }
  const when=seconds=>displayDateTime(new Date(seconds*1000).toISOString());
  function enlargeImage(src,title='Screenshot taken with this snapshot'){
   const viewer=el('dialog','','layout-preview-dialog'),header=el('header'),close=el('button','×');attribute(close,'aria-label','Close dialog');
   header.append(label('strong',title),close);const image=el('img');image.src=src;image.alt='';viewer.append(header,image);
   close.onclick=()=>viewer.close();viewer.onclose=()=>viewer.remove();document.body.append(viewer);viewer.showModal();
  }
  // The screenshot saved with the chosen snapshot; an older snapshot without one keeps the diagram.
  function paintSnapshot(item){
   const fallback=()=>{if(shot?.isConnected)shot.replaceChildren(label('p','No screenshot was saved with this snapshot','ps-shot-note'),diagram(item.preview,item));};
   if(!chosen?.screenshot){fallback();return;}
   const wanted=chosen.id;
   request('/api/snapshot-previews/'+encodeURIComponent(wanted)).then(saved=>{
    if(!shot?.isConnected||chosen?.id!==wanted)return;
    const enlarge=el('button','','ps-shot');enlarge.type='button';attribute(enlarge,'aria-label','Enlarge preview');
    const image=el('img');image.alt='';image.src=saved.image;enlarge.append(image);enlarge.onclick=()=>enlargeImage(saved.image);
    const note=el('p','','ps-shot-note');note.append(label('span','Screenshot taken with this snapshot'),document.createTextNode(' · '+when(chosen.createdAt)+' · '),label('span','Saved image, not live data'));
    const structure=el('details','','ps-structure');structure.append(label('summary','Layout structure'),diagram(item.preview,item));
    shot.replaceChildren(enlarge,note,structure);
   }).catch(fallback);
  }
  function diagram(preview,item){
   const grid=el('div','','ps-diagram');attribute(grid,'aria-label','Layout preview');
   const panels=preview?.panels||[],columns=Math.max(1,Math.min(24,Number(preview?.columns)||12));
   let rows=1;
   for(const p of panels){const r=Math.max(1,Math.min(128,Number(p.row)||1)),h=Math.max(1,Math.min(128,Number(p.rowSpan)||1));rows=Math.max(rows,r+h-1);}
   grid.style.gridTemplateColumns=`repeat(${columns},minmax(0,1fr))`;grid.style.gridTemplateRows=`repeat(${rows},minmax(0,1fr))`;
   for(const p of panels){
    const panel=label('div',p.label||'Panel','ps-panel',item);
    const col=Math.max(1,Math.min(columns,Number(p.column)||1)),width=Math.max(1,Math.min(columns-col+1,Number(p.columnSpan)||columns));
    panel.style.gridColumn=`${col}/span ${width}`;panel.style.gridRow=`${Math.max(1,Math.min(128,Number(p.row)||1))}/span ${Math.max(1,Math.min(128,Number(p.rowSpan)||1))}`;
    grid.append(panel);
   }
   if(!panels.length)grid.append(label('p','No layout preview is available.'));
   return grid;
  }
  // The picture its publisher made of what it shows, with sample data (phemacast.core.phema_picture): asked once per
  // dialog, only for the item chosen. A Phema kept here from a component on this computer asks the component through
  // this Terminal; a library's asks the library's own picture reference, when its selection declares one.
  const pictures=new Map();
  // A Phema may also ship its picture per language (`pictures`, {language: {image}}): each one that is a picture is
  // kept, any other is left out, and the window's language picks one, else the default picture (Alvin, 2026-12-27:
  // "A picture per language", #960).
  const drawn=value=>typeof value?.image==='string'&&value.image.length<=170000&&/^data:image\/(webp|jpeg);base64,[A-Za-z0-9+/]+=*$/.test(value.image);
  const picture=value=>{
   if(value?.schema!=='phemacast:phema-picture/1'||!drawn(value))return null;
   const given=value.pictures&&typeof value.pictures==='object'&&!Array.isArray(value.pictures)?value.pictures:{};
   const languages=Object.fromEntries(Object.entries(given).filter(([,each])=>drawn(each)));
   const {pictures:_,...rest}=value;return Object.keys(languages).length?{...rest,pictures:languages}:rest;
  };
  function ownerPicture(item){
   const state=storageOf.get(item),key=(state?.storage.id||'')+'\n'+item.key;
   if(!pictures.has(key))pictures.set(key,(async()=>{
    if(item.saved)return item.saved.source?.kind==='local'?(await request('/api/kept-phemas/'+encodeURIComponent(item.saved.id)+'/picture'))?.picture:null;
    if(!item.available||!state?.setup)return null;
    const {picker,session}=await setupOf(state);
    return picker.pictureReference?session.read(picker.pictureReference,{key:item.key,revision:Number(item.revision)||1}):null;
   })().then(picture).catch(()=>null));
   return pictures.get(key);
  }
  function paintOwner(item){
   const none=()=>shot.replaceChildren(label('p','No saved screenshot yet','ps-shot-note'),diagram(item.preview,item));
   const started=Date.now(),waiting=el('div');
   const count=()=>waiting.replaceChildren(label('p','Loading the picture… {0} s','ps-shot-note',item,[Math.round((Date.now()-started)/1000)]));
   count();shot.replaceChildren(waiting);const tick=setInterval(()=>{if(!waiting.isConnected)return clearInterval(tick);count();},1000);
   ownerPicture(item).then(found=>{
    clearInterval(tick);if(closed||selection!==item||!waiting.isConnected)return;
    if(!found){none();return;}
    // The picture of the window's language when the Phema ships one, else its default picture.
    const src=found.pictures?.[lang()]?.image||found.image;
    const enlarge=el('button','','ps-shot');enlarge.type='button';attribute(enlarge,'aria-label','Enlarge preview');
    const image=el('img');image.alt='';image.src=src;enlarge.append(image);enlarge.onclick=()=>enlargeImage(src,'Picture from its publisher');
    const note=el('p','','ps-shot-note');note.append(label('span','Picture from its publisher'),document.createTextNode(' · '),label('span','Sample data, not live data'));
    const structure=el('details','','ps-structure');structure.append(label('summary','Layout structure'),diagram(item.preview,item));
    shot.replaceChildren(enlarge,note,structure);
   });
  }
  // The last good instance the user's own Terminal saw, never live data; else its publisher's picture; else the diagram.
  function paint(item){
   if(!shot?.isConnected)return;
   if(mode?.value==='snapshot'){paintSnapshot(item);return;}
   const saved=previews?.forPhema(item.phemaId);
   if(!saved){paintOwner(item);return;}
   const enlarge=el('button','','ps-shot');enlarge.type='button';attribute(enlarge,'aria-label','Enlarge preview');
   const image=el('img');image.alt='';image.src=saved.thumbnail;enlarge.append(image);enlarge.onclick=()=>previews.open(saved.layoutPreviewKey);
   previews.full(saved.layoutPreviewKey).then(src=>{if(image.isConnected)image.src=src;}).catch(()=>{});
   const note=el('p','','ps-shot-note');note.append(label('span','Last known preview'),document.createTextNode(' · '+previews.note(saved)+' · '),label('span','Saved image, not live data'));
   const structure=el('details','','ps-structure');structure.append(label('summary','Layout structure'),diagram(item.preview,item));
   shot.replaceChildren(enlarge,note,structure);
  }
  // Change layout starts on the entry this Browser opened. Its key tells it apart from another owner's copy that
  // keeps the same Phema id; a Browser saved before keys matches by id only when one item has it.
  function reopened(item){
   if(!current||item?.saved)return false;
   if(current.key)return item.key===current.key;
   const sameId=states.filter(s=>s.included).flatMap(s=>s.items).filter(row=>!row.saved&&row.available&&row.phemaId===current.phemaId);
   return sameId.length===1&&sameId[0]===item;
  }
  const sameEntry=(a,b)=>!!a&&!!b&&a.key===b.key&&storageOf.get(a)===storageOf.get(b);
  function show(item){
   if(!pending&&!sameEntry(item,selection))openNote.hidden=true;  // what it said was about another row
   selection=item;controls=[];chosen=null;mode=null;detail.replaceChildren();scoped(detail,itemUI.get(item)||storageOf.get(item)?.ui);scoped(open,itemUI.get(item));
   for(const button of listBox.querySelectorAll('.ps-option'))button.setAttribute('aria-selected',String(button.dataset.key===item.key&&button.dataset.storage===storageOf.get(item)?.storage.id));
   shot=el('div','','ps-shot-slot');detail.append(label('h2',item.name,'',item),label('p',item.description||'','ps-description',item));
   // The Phema's own author, from Plaza; the agent that stores it only serves it.
   if(typeof item.owner?.name==='string'&&item.owner.name){
    const line=el('div','','ps-owner-line'),href=item.owner.record&&trustOwner?.(item.owner.record);
    line.append(label('span','Owner: {0}','ps-owner',item,[item.owner.name]));
    // Plaza's page, where you choose to trust this owner's account; nothing changes here.
    // A separate element: translation rewrites the owner text and would drop a link inside it.
    if(href){const link=label('a','Trust this owner on Plaza','ps-owner-trust');link.href=href;link.target='_blank';link.rel='noopener';line.append(link);}
    detail.append(line);
   }
   const permissionSlot=el('div','','ps-permissions-slot');detail.append(permissionSlot);
   const keeper=storageOf.get(item)?.storage.id;
   if(typeof keeper==='string'&&keeper.startsWith('agent:')&&!item.saved)permissions.then(value=>{
    const own=value?.available&&(value.phemas||[]).find(row=>row.agentId===keeper.slice(6)&&row.key===item.key);
    if(!own||closed||selection!==item)return;
    const toggle=label('button','Permissions','ps-permissions-toggle');toggle.type='button';toggle.setAttribute('aria-expanded','false');
    const panel=el('div','','ps-permissions');panel.hidden=true;
    toggle.onclick=()=>{panel.hidden=!panel.hidden;toggle.setAttribute('aria-expanded',String(!panel.hidden));if(!panel.hidden)permissionPanel(panel,own,value.roles||[],item);};
    permissionSlot.replaceChildren(toggle,panel);
   });
   detail.append(shot);paint(item);
   // A Phema or block kept in this Terminal lists no layout: its own copy gives it, read once when it is chosen, as
   // Open does, so a kept block never shows 「目前無法提供版面預覽。」. The wait shows its seconds.
   if(item.saved&&!item.preview?.panels?.length&&!item.outlineRead){
    item.outlineRead=true;const started=Date.now(),waiting=el('div');
    const count=()=>waiting.replaceChildren(label('p','Loading the layout… {0} s','ps-shot-note',item,[Math.round((Date.now()-started)/1000)]));
    count();shot.replaceChildren(waiting);const tick=setInterval(()=>{if(!waiting.isConnected)return clearInterval(tick);count();},1000);
    request('/api/kept-phemas/'+encodeURIComponent(item.saved.id)).then(kept=>{
     item.preview=layoutOutline(kept?.phema);  // the layout only: Open finds its picture by the copy's id, as before
     // And its own words, so the drawing names its blocks in the window's language (#892: 個股頁's blocks read Quote and
     // K line): the kept list carries only its name's and description's.
     try{const bundle=composition(kept?.phema).presentation?.document?.extensions?.['phemacast:ui'];
      if(bundle){itemUI.set(item,validateUIBundle(bundle));if(!closed&&selection===item){scoped(detail,itemUI.get(item));scoped(open,itemUI.get(item));}}}catch{}
    // Only the picture area is drawn again: the rest of the pane stays as the person may already be using it (Open).
    }).catch(()=>{}).finally(()=>{clearInterval(tick);if(!closed&&selection===item)paint(item);});
   }
   const previewButton=label('button','View Content');previewButton.type='button';
   const inspected=el('div','','ps-inspection');inspected.hidden=true;
   const table=el('table');attribute(table,'aria-label','Layout structure');
   const top=el('tr');for(const title of ['Panel','Column','Row','Width','Height'])top.append(label('th',title));table.append(top);
   for(const panel of item.preview?.panels||[]){const row=el('tr');for(const key of ['label','column','row','columnSpan','rowSpan'])row.append(key==='label'?label('td',panel[key]||'','',item):el('td',String(panel[key]??'')));table.append(row);}
   inspected.append(table);
   // In snapshot mode View Content shows what the chosen snapshot holds: its symbols and each panel's saved state, each
   // panel by its layout title and its state in the interface language (snapshot-content.js, as ▣ Phema content does).
   async function snapshotContent(){
    const value=await request('/api/phema-snapshots/'+encodeURIComponent(chosen.id));
    // The values the open form asks for; one a view keeps itself (readOnly) is not shown.
    const parameter=key=>{const rule=item.parameterSchema?.properties?.[key];return rule?.readOnly===true?null:rule?.title||key;};
    return snapshotTables(value,{label:(tag,key)=>label(tag,key,'',item),attribute:(node,name,key)=>attribute(node,name,key),when,parameter,savedAt:chosen.createdAt});
   }
   previewButton.onclick=async()=>{
    if(inspected.hidden&&mode.value==='snapshot'){if(!chosen)return;try{inspected.replaceChildren(...await snapshotContent());}catch(error){report(error);return;}}
    else if(inspected.hidden)inspected.replaceChildren(table);
    inspected.hidden=!inspected.hidden;previewButton.setAttribute('aria-expanded',String(!inspected.hidden));
   };
   previewButton.setAttribute('aria-expanded','false');
   const snapshotField=el('label','','ps-snapshot');snapshotField.hidden=true;snapshotField.append(label('span','Snapshot'));
   const snapshotSelect=el('select');attribute(snapshotSelect,'aria-label','Snapshot');snapshotField.append(snapshotSelect);
   const noSnapshots=label('p','No saved snapshots yet. Open with parameters, then save one with ▣ Phema content → Save snapshot.','ps-snapshot-note');noSnapshots.hidden=true;
   const choose=value=>{chosen=value;inspected.hidden=true;previewButton.setAttribute('aria-expanded','false');paint(item);update();};
   snapshotSelect.onchange=()=>choose(snapshots.find(s=>s.id===snapshotSelect.value)||null);
   let snapshots=[];
   // The viewer's own saved Browser snapshots of this Phema, newest first.
   async function loadSnapshots(){
    try{
     const result=await request('/api/phema-snapshots?phemaId='+encodeURIComponent(item.phemaId));
     if(closed||selection!==item||mode.value!=='snapshot')return;
     snapshots=Array.isArray(result?.snapshots)?result.snapshots:[];
     snapshotSelect.replaceChildren(...snapshots.map(s=>{const option=el('option',when(s.createdAt)+(s.label?' · '+s.label:''));option.value=s.id;return option;}));
     snapshotField.hidden=!snapshots.length;noSnapshots.hidden=!!snapshots.length;choose(snapshots[0]||null);
    }catch(error){report(error);}
   }
   const modeLabel=el('label');modeLabel.append(label('span','Source mode'));mode=el('select');attribute(mode,'aria-label','Source mode');
   for(const [key,value] of [['Parameters','parameters'],['Snapshot','snapshot']]){const option=label('option',key);option.value=value;mode.append(option);}
   for(const option of mode.options)option.disabled=!(item.sourceModes||[]).includes(option.value);
   mode.value='parameters';modeLabel.append(mode);attribute(mode,'title',item.snapshotReason||'',item);
   mode.onchange=()=>{
    const fromSnapshot=mode.value==='snapshot';chosen=null;form.hidden=fromSnapshot;snapshotField.hidden=true;noSnapshots.hidden=true;inspected.hidden=true;
    previewButton.setAttribute('aria-expanded','false');paint(item);update();if(fromSnapshot)loadSnapshots();
   };
   const toolbar=el('div','','ps-preview-tools');toolbar.append(modeLabel,snapshotField,previewButton);detail.append(toolbar,noSnapshots,inspected);
   if(item.unavailableReason)detail.append(label('p',item.unavailableReason,'ps-error',item));
   const schema=item.parameterSchema||{},form=el('div','','ps-parameters');
   // Its owner lets you open it with its saved values only: they show, and none can be changed.
   const locked=item.parametersLocked===true;
   if(locked&&Object.values(schema.properties||{}).some(s=>s.readOnly!==true))form.append(label('p','Only its owner can change these parameters.','ps-locked-note'));
   for(const [key,s] of Object.entries(schema.properties||{})){
    // A parameter its view keeps itself starts from its default; there is nothing to choose here.
    if(s.readOnly===true)continue;
    // Change layout starts from the open layout's own values, not the template's defaults.
    const start=!locked&&reopened(item)&&Object.hasOwn(current.parameters,key)?current.parameters[key]:s.default;
    const field=el('label'),input=el(s.enum||s.oneOf?'select':'input');field.append(label('span',s.title||key,'',item));
    attribute(input,'aria-label',s.title||key,item);
    // A field's own help: its description as a tooltip, its first example as the placeholder. Values are never rewritten.
    if(typeof s.description==='string'&&s.description.trim())attribute(field,'title',s.description,item);
    const example=Array.isArray(s.examples)?s.examples[0]:undefined;
    if(s.enum||s.oneOf){for(const choice of s.oneOf||s.enum.map(value=>({const:value,title:String(value)}))){const option=choice.title?label('option',choice.title,'',item):el('option',String(choice.const));option.value=String(choice.const);input.append(option);};input.value=String(start??'');}
    else if(s.type==='boolean'){input.type='checkbox';input.checked=start===true;}
    else if(['integer','number'].includes(s.type)){input.type='number';input.step=s.type==='integer'?'1':'any';if(s.minimum!==undefined)input.min=String(s.minimum);if(s.maximum!==undefined)input.max=String(s.maximum);input.value=String(start??'');}
    else if(s.type==='string'||s.type==='array'){input.type='text';input.value=s.type==='array'?(Array.isArray(start)?start:[]).join(', '):String(start??'');if(s.maxLength)input.maxLength=s.maxLength;
     if(example!==undefined)input.placeholder=Array.isArray(example)?example.join(', '):String(example);}
    else {input.type='text';input.disabled=true;attribute(input,'placeholder','Unsupported parameter control');const copy={...item,available:false};storageOf.set(copy,storageOf.get(item));if(itemUI.has(item))itemUI.set(copy,itemUI.get(item));item=copy;selection=item;}
    if(locked)input.disabled=true;
    input.required=(schema.required||[]).includes(key);
    // A list typed with commas holds no more and no fewer values than its parameter allows, said under the field, and
    // Open waits until it does (#1049: two codes went to a page that takes one, and its owner refused them in English).
    const note=s.type==='array'?el('small','','ps-error ps-field-note'):null;
    const counted=()=>{
     if(!note)return;
     const n=input.value.split(',').map(v=>v.trim()).filter(Boolean).length;
     const [message,args]=s.maxItems===1&&n>1?['Enter one only.',[]]:s.maxItems&&n>s.maxItems?['Enter at most {0}, separated by commas.',[String(s.maxItems)]]
      :s.minItems&&n<s.minItems?['Enter at least {0}.',[String(s.minItems)]]:[null,[]];
     input.setCustomValidity(message?say(message,undefined,args):'');
     if(message)put(note,message,undefined,args);else{note.textContent='';delete note.dataset.uiKey;delete note.dataset.uiArgs;}
     note.hidden=!message;
    };
    input.oninput=()=>{counted();update();};counted();field.append(input,...(note?[note]:[]));form.append(field);controls.push({key,s,input});
   }
   detail.append(form,keepTools(item));if(!pick)open.replaceChildren(label('span','Open'),document.createTextNode(' '),label('span',item.name,'',item));update();
  }
  // Who may see, open and change one of this account's Phemas: three lists, each everyone, only you, or roles you
  // made. Saved to Plaza through this window's session; the agent that keeps the Phema enforces them.
  const RIGHTS=[['see','See'],['open','Open'],['change','Change parameters']],MODES=[['everyone','Everyone'],['owner','Only me'],['roles','Chosen roles']];
  function permissionPanel(panel,own,roles,item){
   const draft=Object.fromEntries(RIGHTS.map(([right])=>[right,{mode:own.rights?.[right]?.mode||'everyone',roles:(own.rights?.[right]?.roles||[]).map(role=>role.id)}]));
   const note=el('p','','ps-permissions-status');note.setAttribute('role','status');
   const rows=RIGHTS.map(([right,name])=>{
    const row=el('div','','ps-permission-row'),select=el('select'),picks=el('div','','ps-permission-roles');
    row.dataset.right=right;attribute(select,'aria-label',name);
    for(const [value,text] of MODES){const option=label('option',text);option.value=value;select.append(option);}
    select.value=draft[right].mode;
    const fill=()=>{
     picks.hidden=draft[right].mode!=='roles';
     if(picks.hidden){picks.replaceChildren();return;}
     if(!roles.length){picks.replaceChildren(label('span','You have no roles yet. Create one in the Permission Viewer.','ps-muted'));return;}
     picks.replaceChildren(...roles.map(role=>{
      const choice=el('label'),box=el('input');box.type='checkbox';box.value=role.id;box.checked=draft[right].roles.includes(role.id);
      box.onchange=()=>{draft[right].roles=roles.map(r=>r.id).filter(id=>id===role.id?box.checked:draft[right].roles.includes(id));};
      choice.append(box,document.createTextNode(' '+role.name));return choice;
     }));
    };
    select.onchange=()=>{draft[right].mode=select.value;fill();};
    row.append(label('span',name,'ps-permission-name'),select,picks);fill();return row;
   });
   const save=label('button','Save'),cancel=label('button','Cancel');save.type='button';cancel.type='button';
   save.onclick=async()=>{
    const empty=RIGHTS.find(([right])=>draft[right].mode==='roles'&&!draft[right].roles.length);
    if(empty){put(note,'Choose roles for {0}.',item,[say(empty[1],item)]);return;}
    save.disabled=true;
    try{
     const answer=await request('/api/phema-permissions',{method:'PUT',body:{agentId:own.agentId,key:own.key,...draft}});
     own.rights=answer?.rights||own.rights;if(!closed)put(note,'Saved',item);
    }catch(error){if(!closed)note.textContent=error.message||String(error);}
    finally{save.disabled=false;}
   };
   cancel.onclick=()=>{panel.hidden=true;panel.previousSibling?.setAttribute?.('aria-expanded','false');};
   const tools=el('div','','ps-permission-tools');tools.append(save,cancel);
   panel.replaceChildren(label('p','Who may see, open and change this Phema','ps-permissions-title'),...rows,tools,note);
  }
  // What the form would open with: the values the viewer chose.
  function chosenParameters(){
   const parameters=Object.create(null);
   // A Phema whose parameters are locked opens with its saved values: it sends none.
   if(selection?.parametersLocked===true)return parameters;
   for(const {key,s,input} of controls)parameters[key]=s.type==='boolean'?input.checked:['integer','number'].includes(s.type)?Number(input.value):s.type==='array'?input.value.split(',').map(x=>x.trim()).filter(Boolean):input.value;
   return parameters;
  }
  // The newer revision an agent library offers for a Phema kept here from it.
  const newer=row=>row.source?.kind==='local'||row.source?.kind==='bundled'?null:states.filter(s=>s.storage.id!==TERMINAL&&s.included)
   .flatMap(s=>s.items).find(item=>item.key===row.source?.key&&item.available&&Number(item.revision)>Number(row.source?.revision))||null;
  // A local Phema (shipped by a component on this computer) is updated by the Terminal; a library one from its library.
  const savedItem=row=>({key:'saved:'+row.id,name:row.name||row.id,description:row.description||'',available:true,sourceModes:['parameters'],
   parameterSchema:{},saved:row,update:row.source?.kind==='local'?(row.update?{local:true,revision:row.update.revision}:null):newer(row),
   // A page of this computer that is missing something here (phema_library.page_marks): this version doesn't include
   // it, it isn't for this computer, its component isn't installed, or its component isn't ready.
   ...(['not-offered','not-here','not-installed','not-ready'].includes(row.missing?.reason)?{missing:row.missing}:{}),
   ...(row.extensions?{extensions:row.extensions}:{})});
  // Local matches what a Phema is called, as kept and as shown in the window's language.
  const matches=(item,query)=>{const q=query.toLocaleLowerCase();return !q||[item.name,item.description,say(item.name,item),item.description?say(item.description,item):'']
   .some(v=>String(v||'').toLocaleLowerCase().includes(q));};
  // Returns the words its list now matches: those in the box when the answer came.
  async function loadSaved(){
   const value=await request('/api/kept-phemas');savedRows=Array.isArray(value?.phemas)?value.phemas:[];
   const state=states[0],words=search.value.trim();state.items=savedRows.map(savedItem);
   // Its own name and description in the viewer's language, as the kept Phema carries them (before the search matches).
   for(const item of state.items){storageOf.set(item,state);const bundle=item.extensions?.['phemacast:ui'];if(bundle)try{itemUI.set(item,validateUIBundle(bundle));}catch{}}
   state.items=state.items.filter(item=>matches(item,words));
   return words;
  }
  // Until a storage answers a new search, only its earlier Phemas that the search matches here (the test this
  // Terminal's own Phemas use) stay in the list and its count; its answer then replaces them.
  function narrow(state,query){
   if(state.answered===query)return;
   state.items=state.items.filter(item=>matches(item,query));state.answered=null;
  }
  // A library's newer revisions can arrive after the kept Phemas; their badges follow.
  function refreshUpdates(){for(const item of states[0].items)if(!item.update?.local)item.update=newer(item.saved);}
  async function keep(item,parameters){
   const {picker,session}=await setupOf(storageOf.get(item));
   const value=await session.read(picker.openReference,{key:item.key,revision:item.revision,source_mode:'parameters',parameters});
   if(!value?.phema||value.resolved!==true)throw unresolved(text);
   toEntry(value.phema);
   await request('/api/kept-phemas',{method:'PUT',body:{phema:value.phema,key:item.key,revision:Number(item.revision)||1,name:item.name,description:item.description||''}});
   await loadSaved();renderList();
  }
  // What a kept page of this computer is missing here, said on its own: the component by its name in the window's
  // language, its state in the words of Retis MAS Manager's page.
  const missingBadge=item=>({'not-offered':'Not in this version','not-here':'Not on this computer','not-installed':'Not installed'})[item.missing.reason]
   ||componentState(item.missing.state);
  function missingNote(item){
   const {reason,names,state}=item.missing,name=componentName(names,'',lang());
   if(reason==='not-offered')return label('p','This version no longer includes this page. You can remove it from this Terminal.','ps-error ps-missing-note');
   if(reason==='not-here')return label('p','This page is not available on this computer. You can remove it from this Terminal.','ps-error ps-missing-note');
   if(!name)return el('span');
   if(reason==='not-installed')return label('p','Install {0} in Retis MAS Manager.','ps-error ps-missing-note',undefined,[name]);
   if(state==='stopped')return label('p','{0} is stopped in Retis MAS Manager. Start it there.','ps-error ps-missing-note',undefined,[name]);
   // Its state in the window's language, kept as a message so a change of language says it again.
   const word=componentState(state),note=label('p','{0} is not ready in Retis MAS Manager ({1}). Check it there.','ps-error ps-missing-note',undefined,[name,say(word)]);
   note.dataset.uiArgs=JSON.stringify([name,{uiMessage:word,args:[]}]);
   return note;
  }
  // Keeping a library's Phema here, or updating, opening and removing one kept here.
  function keepTools(item){
   const tools=el('div','','ps-keep');
   if(item.saved){
    if(item.missing)tools.append(missingNote(item));
    tools.append(label('p','Kept in this Terminal; it opens without asking the catalog.','ps-description'));
    if(item.update?.local){const update=label('button','Update');update.type='button';
     update.onclick=busy.bind(update,async()=>{try{await request('/api/kept-phemas/'+encodeURIComponent(item.saved.id)+'/update',{method:'POST',body:{}});put(status,'Updated in this Terminal');await loadSaved();renderList();}catch(error){report(error);}});tools.append(update);}
    else if(item.update){const update=label('button','Update from catalog');update.type='button';
     update.onclick=busy.bind(update,async()=>{try{await keep(item.update,{});put(status,'Updated in this Terminal');}catch(error){report(error);}});tools.append(update);}
    // Removing it asks first, in a row under the button, as deleting a workspace does: Cancel,
    // focused, leaves it and goes back to the button; Remove there removes it.
    const remove=label('button','Remove from this Terminal');remove.type='button';
    remove.onclick=()=>{
     tools.querySelector('.ps-confirm')?.remove();
     const ask=el('div','','ps-confirm'),question=label('p','Remove “{0}” from this Terminal? Its saved parameters go with it.','',undefined,[say(item.name,item)]);
     ask.setAttribute('role','alertdialog');question.id='ps-confirm-text';ask.setAttribute('aria-labelledby',question.id);
     const yes=label('button','Remove','danger'),no=label('button','Cancel');yes.type=no.type='button';
     no.onclick=()=>{ask.remove();remove.focus();};
     yes.onclick=busy.bind(yes,async()=>{try{await request('/api/kept-phemas/'+encodeURIComponent(item.saved.id),{method:'DELETE'});selection=null;picked=false;detail.replaceChildren();await loadSaved();renderList();update();}catch(error){report(error);}});
     ask.append(question,yes,no);tools.append(ask);no.focus();
    };
    tools.append(remove);
   }else if(storageOf.get(item)?.setup&&item.available){
    const save=label('button','Save in this Terminal');save.type='button';
    save.onclick=busy.bind(save,async()=>{try{await keep(item,chosenParameters());put(status,'Saved in this Terminal');}catch(error){report(error);}});
    tools.append(save);
   }
   return tools;
  }
  // One list for every storage ticked: this Terminal's first, then each library's in its own order, each labelled.
  function option(item){
   const state=storageOf.get(item),button=el('button','','ps-option');button.type='button';button.setAttribute('role','option');
   button.dataset.key=item.key;button.dataset.storage=state.storage.id;button.setAttribute('aria-selected',String(sameEntry(item,selection)));
   scoped(button,itemUI.get(item));
   const head=el('span','','ps-option-head'),badge=label('span',state.storage.uiKey||state.storage.name,'ps-source');
   head.append(label('strong',item.name,'',item),badge);
   // A reusable block an agent kept here for the person (phema_library `block`): shown so the person sees and can delete it.
   if(item.saved?.source?.kind==='block')head.append(label('span','Block','ps-source'));
   // An update says so beside the name, so a row stays two lines: its name, then its description.
   if(item.update)head.append(label('span','Update available','ps-badge'));
   else if(item.missing){head.append(label('span',missingBadge(item),'ps-badge ps-missing'));button.classList.add('ps-not-installed');}
   button.append(head);
   if(typeof item.description==='string'&&item.description.trim()){button.append(label('small',item.description,'',item));attribute(button,'title',item.description,item);}
   button.onclick=()=>{if(pending&&!sameEntry(pending.item,item))pending.settle(quiet());picked=true;show(item);};
   return button;
  }
  function paintStatus(){
   if(closed)return;
   const included=states.filter(s=>s.included),count=included.reduce((n,s)=>n+s.items.length,0);
   const loading=!!included.length&&!count&&(included.some(s=>s.phase==='loading')||discovering);
   // Rows already listed while the other places are still being looked for: the note counts its seconds on the same timer.
   const looking=discovering&&count>0;
   // A code typed without its market whose listing is being looked up (T5): its seconds count on the same timer.
   const lookups=included.filter(s=>s.lookup),lookingUp=lookups.some(s=>s.lookup.phase==='looking');
   if(loading)loadingSince||=Date.now();else loadingSince=0;
   if(loading||looking||lookingUp)loadingTick??=setInterval(paintStatus,1000);else{clearInterval(loadingTick);loadingTick=null;}
   // Discovery answered and named no library: only this Terminal's own Phemas can be listed.
   const noLibrary=discoverySince>0&&!discovering&&!discovery&&!states.some(s=>s.storage.id!==TERMINAL);
   if(!included.length)put(status,'Choose where to search.');
   else if(count)put(status,'{0} Phemas',undefined,[String(count)]);
   else if(loading)put(status,'Loading Phemas… {0} s',undefined,[String(Math.floor((Date.now()-loadingSince)/1000))]);
   // A place that could not be searched (its reason is in the note beside this) leaves "none" unknown there.
   else if(discovery||included.some(s=>s.phase==='failed'))put(status,'No matching Phemas in the places that answered.');
   else put(status,'No matching Phemas.');
   const lines=[...included.filter(s=>s.note).map(s=>label('span',s.note,'',undefined,[storageName(s),...(s.reason?[s.reason]:[])])),
    ...(discovery?[label('span','Other Phema storages could not be listed: {0}','',undefined,[discovery])]:[]),
    ...(looking?[label('span','Looking for other Phema storages… {0} s','',undefined,[String(Math.floor((Date.now()-discoverySince)/1000))])]:[]),
    ...(noLibrary?[label('span','No other Phema storage answered. Press ↻ to look again.')]:[]),
    ...lookups.map(s=>s.lookup.phase==='looking'?label('span','Looking up the market of {0}… {1} s','',undefined,
     [s.lookup.word,String(Math.floor((Date.now()-s.lookup.since)/1000))]):choiceLine(s))];
   notes.replaceChildren(...lines);notes.hidden=!lines.length;notes.title=lines.map(line=>line.textContent).join(' · ');
   // The listings to choose from wrap onto more lines rather than being cut off.
   notes.style.whiteSpace=lookups.some(s=>s.lookup.phase==='choose')?'normal':'';
  }
  const updateKey=item=>item?.update?(item.update.local?'local@':item.update.key+'@')+item.update.revision:'';
  // When this window last opened it: its own record or, for a library's Phema, the newest screenshot this Terminal
  // kept of it (one opened before openings were recorded); or when it was last saved, if later, so a newly saved
  // Phema comes first. Its storage gives that save time in seconds.
  const lastOpened=item=>Math.max(Number(opened.get(storageOf.get(item)?.storage.id+'\n'+item.key)?.at)||0,
   item.saved?0:Number(previews?.forPhema(item.phemaId)?.capturedAt)||0,
   1000*(Number(item.saved?item.saved.savedAt:item.savedAt)||0));
  function sorted(rows){
   const position=new Map(rows.map((row,i)=>[row,i]));
   if(sort.value==='name'){
    const collator=new Intl.Collator(lang(),{numeric:true,sensitivity:'base'});
    return rows.slice().sort((a,b)=>collator.compare(say(a.name,a),say(b.name,b))||position.get(a)-position.get(b));
   }
   const when=new Map(rows.map(row=>[row,lastOpened(row)]));
   return rows.slice().sort((a,b)=>when.get(b)-when.get(a)||position.get(a)-position.get(b));
  }
  // A row keeps the place it was first shown in while libraries answer and pictures arrive, so the one the person aims
  // at is still there when they click (#1052). Only rows not shown yet are sorted, after the others. A new sort, a
  // search or ↻ orders them all afresh (places.clear()). Sorted by name, the list is one sorted list whenever the pointer
  // isn't on it (#892: libraries answering at different times left it in two runs); leaving it sorts what joined while
  // the pointer was there.
  const places=new Map();let nextPlace=0,unsorted=false;
  const placeOf=row=>(storageOf.get(row)?.storage.id||'')+'\n'+row.key;
  function order(rows){
   const byName=sort.value==='name',hover=listBox.matches(':hover');
   if(byName&&!hover){places.clear();unsorted=false;}
   const shown=rows.filter(row=>places.has(placeOf(row))).sort((a,b)=>places.get(placeOf(a))-places.get(placeOf(b)));
   const fresh=sorted(rows.filter(row=>!places.has(placeOf(row))));
   if(byName&&shown.length&&fresh.length)unsorted=true;
   for(const row of fresh)places.set(placeOf(row),nextPlace++);
   return [...shown,...fresh];
  }
  listBox.addEventListener('mouseleave',()=>{if(unsorted&&sort.value==='name')renderList();});
  function renderList(){
   if(closed)return;
   const shownUpdate=updateKey(selection);
   refreshUpdates();
   const rows=order(states.filter(s=>s.included).flatMap(s=>s.items));
   listBox.replaceChildren(...rows.map(option));
   // The viewer's own pick (a click, or a value typed in its form) stays; otherwise the entry this Browser opened, else
   // the top of the list as it now stands, so the chosen order decides what is shown first.
   const kept=selection?rows.find(row=>sameEntry(row,selection)):null;
   const next=(picked&&kept)||rows.find(row=>row.available&&reopened(row))||rows.find(row=>row.available)||rows[0]||null;
   if(!next){selection=null;picked=false;detail.replaceChildren();if(!pick){scoped(open,null);open.replaceChildren(label('span','Open Phema'));}}
   // A fresh answer replaces the cached or earlier copy of the shown row: redraw it unless the viewer is working in it.
   else if(!sameEntry(next,selection)||updateKey(next)!==shownUpdate||(!picked&&next!==selection))show(next);
   else {selection=next;for(const button of listBox.querySelectorAll('.ps-option'))button.setAttribute('aria-selected',String(button.dataset.key===next.key&&button.dataset.storage===storageOf.get(next).storage.id));}
   paintStatus();update();answered();
  }
  // A library's catalog answer, checked, its items known as that library's.
  function listedBy(state,value){
   if(value?.schema!=='phemacast:selection-catalog/1'||!Array.isArray(value.items)||value.items.length>200)throw Error('The owner returned an invalid Phema list.');
   for(const item of value.items){
    if(typeof item.key!=='string'||typeof item.name!=='string')throw Error('The owner returned an invalid Phema item.');
    const bundle=item.extensions?.['phemacast:ui'];if(bundle)itemUI.set(item,validateUIBundle(bundle));storageOf.set(item,state);
   }
   return value.items;
  }
  // A code typed without its market (2454): the catalog lists the pages that open on it as typed and names the word in
  // its answer's `lookup`. The Terminal's own instrument search (/api/search) finds the code's listings, and the catalog
  // is asked again with the one listing (2454.TW), so 個股頁 opens on it; a code on several markets is a choice; none
  // found, or no answer, keeps the code as typed (release 0.3.1 T5). Each word is looked up once while the dialog is open.
  const listingsOf=new Map();let finders=null;
  function listings(word){
   if(!listingsOf.has(word))listingsOf.set(word,(async()=>{
    finders??=Promise.resolve().then(()=>request('/api/search/agents')).then(value=>(Array.isArray(value?.agents)?value.agents:[])
     .filter(agent=>typeof agent?.agentId==='string'&&Array.isArray(agent.kinds)&&agent.kinds.includes('instrument'))).catch(()=>[]);
    const answers=await Promise.all((await finders).map(agent=>Promise.resolve().then(()=>request('/api/search',{method:'POST',
     body:{agent:agent.agentId,query:word,kinds:['instrument'],language:lang(),limit:10}})).catch(()=>null)));
    const found=new Map();
    for(const row of answers.flatMap(value=>Array.isArray(value?.results)?value.results:[])){
     const symbol=row?.kind==='instrument'&&typeof row.open?.item?.symbol==='string'?row.open.item.symbol.trim():'';
     const [code,market]=symbol.toUpperCase().split('.');
     if(code!==word.toUpperCase()||!market||found.has(symbol.toUpperCase()))continue;
     found.set(symbol.toUpperCase(),{symbol,title:typeof row.title==='string'?row.title.slice(0,60):'',subtitle:typeof row.subtitle==='string'?row.subtitle.slice(0,80):''});
    }
    return [...found.values()];
   })());
   return listingsOf.get(word);
  }
  function lookUp(state,query,word){
   const look={word,query,run:state.run,since:Date.now(),phase:'looking',choices:[],node:null};
   state.lookup=look;paintStatus();
   const current=()=>!closed&&state.lookup===look&&state.run===look.run&&search.value.trim()===query;
   listings(word).then(async found=>{
    if(!current())return;
    if(found.length===1)await askAgain(state,look,found[0].symbol);
    else if(found.length>1){look.phase='choose';look.choices=found.slice(0,6);paintStatus();return;}
    if(state.lookup===look)state.lookup=null;
    paintStatus();
   });
  }
  // The catalog asked again with the word replaced by its listing; the list still answers the words in the box.
  async function askAgain(state,look,symbol){
   const words=look.query.split(/\s+/).map(word=>word.toUpperCase()===look.word.toUpperCase()?symbol:word).join(' ');
   try{
    const {picker,session}=await setupOf(state);
    const value=await session.read(picker.catalogReference,{query:words});
    if(closed||state.run!==look.run||search.value.trim()!==look.query)return;
    state.items=listedBy(state,value);
   }catch{return;}  // its first answer stays: its pages open on the code as typed
   renderStorages();renderList();
  }
  // "2454 is listed on more than one market. Choose one:" and a button for each listing; the one chosen asks again.
  function choiceLine(state){
   const look=state.lookup;
   if(look.node)return look.node;
   const line=el('span','','ps-lookup-choice');
   line.append(label('span','{0} is listed on more than one market. Choose one:','',undefined,[look.word]));
   for(const listing of look.choices){
    const button=el('button',listing.symbol+(listing.title?' · '+listing.title:''),'text-button ps-lookup-listing');button.type='button';
    button.dataset.listing=listing.symbol;if(listing.subtitle)button.title=listing.subtitle;
    button.onclick=async()=>{
     if(state.lookup!==look)return;
     look.phase='looking';look.since=Date.now();look.node=null;picked=false;paintStatus();
     await askAgain(state,look,listing.symbol);
     if(state.lookup===look)state.lookup=null;
     paintStatus();
    };
    line.append(' ',button);
   }
   return look.node=line;
  }
  // Search one storage with the current query. Its results replace its earlier ones when they arrive.
  function searchStorage(state,{retry=false}={}){
   if(closed||!state.included)return Promise.resolve();
   const query=search.value.trim();narrow(state,query);
   // A library known only from the cached list is asked once discovery names it again.
   if(state.storage.id!==TERMINAL&&!state.storage.selector){state.phase='loading';renderStorages();renderList();return Promise.resolve();}
   const run=++state.run;
   state.phase='loading';state.note=null;state.reason=null;state.lookup=null;clearTimeout(state.slow);
   state.slow=setTimeout(()=>{if(!closed&&state.run===run&&state.phase==='loading'){state.note='{0} is still searching; until it answers, only Phemas that match are shown.';paintStatus();}},SLOW_MS);
   renderStorages();renderList();
   let answered=query;
   return busy.run(async()=>{
    try{
     if(state.storage.id===TERMINAL){answered=await loadSaved();if(state.run!==run)return;}
     else{
      const {picker,ui,session}=await setupOf(state);
      state.ui=ui;if(ui&&!dialog.dataset.phemaUi)scoped(dialog,ui);
      const value=await session.read(picker.catalogReference,{query});
      if(closed||state.run!==run)return;
      state.items=listedBy(state,value);
      if(!query&&caching){listed.set(state.storage.id,{id:state.storage.id,name:state.storage.name,ui,items:value.items});saveLists();}
      // A code typed without its market: its listing is looked up, and the catalog asked again with it (T5).
      const word=(Array.isArray(value.lookup)?value.lookup:[]).map(row=>row?.kind==='instrument'&&typeof row.word==='string'?row.word.trim():'')
       .find(word=>word&&query.split(/\s+/).some(typed=>typed.toUpperCase()===word.toUpperCase()));
      if(word)lookUp(state,query,word);
     }
     state.answered=answered;state.phase='ready';state.note=null;state.reason=null;  // its answer ends the still-searching note
    }catch(error){
     if(closed||state.run!==run)return;
     // It keeps the rows it last listed for these same words, as the list showed them (the Terminal busy);
     // they open once it answers again. Rows for other words go. The others stay. A library is asked afresh next time.
     if(state.answered!==query)state.items=[];
     state.phase='failed';state.note='{0} could not be searched: {1}';state.reason=failure(error);
     if(state.setup){forgetSetup(state.setup);state.setup=null;}
     // The site was busy: this library is searched once more after the seconds its sentence gives.
     const wait=retry?null:busySeconds(error?.detail)??busySeconds(error?.message);
     if(wait!==null)setTimeout(()=>{if(!closed&&state.run===run&&state.included&&state.phase==='failed')searchStorage(state,{retry:true});},Math.min(wait,120)*1000);
    }finally{
     if(state.run===run){clearTimeout(state.slow);if(state.phase==='loading')state.phase='ready';
      // Words typed while it answered: its answer is for words no longer in the box.
      if(!closed&&search.value.trim()!==query)followTyped();
      renderStorages();renderList();}
    }
   }).catch(()=>{});  // the dialog closed meanwhile
  }
  // Ask every storage whose list answers other words than the box now holds again, with the box's words, so the list
  // never ends on Phemas for words no longer there. One that could not be searched waits for Search or ↻.
  function followTyped(){
   const words=search.value.trim();
   for(const state of states)if(state.included&&state.phase==='ready'&&state.answered!==words)searchStorage(state);
  }
  function addStorage(storage){
   const state={storage,included:!excluded.has(storage.id),items:[],answered:'',phase:'idle',note:null,reason:null,run:0,slow:null,setup:null,ui:null,box:null};
   states.push(state);
   const box=el('input'),field=el('label','','ps-storage');box.type='checkbox';box.checked=state.included;state.box=field;
   field.append(box,label('span',storage.uiKey||storage.name));
   box.onchange=()=>{
    state.included=box.checked;if(box.checked)excluded.delete(storage.id);else excluded.add(storage.id);remember();
    if(box.checked)searchStorage(state);else{++state.run;clearTimeout(state.slow);state.phase='idle';state.note=null;renderStorages();renderList();}
   };
   storageBar.append(field);return state;
  }
  function renderStorages(){for(const state of states)state.box.setAttribute('aria-busy',String(state.included&&state.phase==='loading'));}
  function load(){for(const state of states)if(state.included)searchStorage(state);paintStatus();}
  addStorage({id:TERMINAL,uiKey:'Local'});
  if(phema)addStorage({id:'catalog',...(name?{name:String(name)}:{uiKey:'Catalog'}),selector:async()=>phema});
  else if(typeof storages==='function'){
   // The libraries as last listed show at once, each marked as still being asked; nothing opens from them.
   for(const row of cached){
    const state=addStorage({id:row.id,name:row.name});state.ui=row.ui;state.phase='loading';
    state.items=row.items;for(const item of row.items){storageOf.set(item,state);const bundle=item.extensions?.['phemacast:ui'];if(bundle)try{itemUI.set(item,validateUIBundle(bundle));}catch{}}
   }
   renderStorages();if(cached.length)renderList();
   discover();
  }
  // The libraries this account may use now; each is asked again, and a cached one that is gone leaves the list. ↻ asks
  // again too, so a list that could not be read (the site busy) comes back without reopening the dialog.
  function discover(){
   if(typeof storages!=='function'||phema)return;
   discovering=true;discovery=null;discoverySince=Date.now();paintStatus();
   Promise.resolve().then(storages).then(found=>{
    discovering=false;
    if(closed)return;
    const current=new Set();
    for(const storage of found||[]){
     if(!storage?.id||storage.id===TERMINAL||current.has(storage.id))continue;
     current.add(storage.id);
     const known=states.find(s=>s.storage.id===storage.id);
     if(known){known.storage=storage;put(known.box.lastChild,storage.uiKey||storage.name);if(known.included)searchStorage(known);else{known.phase='idle';renderStorages();}}
     else searchStorage(addStorage(storage));
    }
    for(const state of states.filter(s=>s.storage.id!==TERMINAL&&!current.has(s.storage.id))){
     ++state.run;state.box.remove();states.splice(states.indexOf(state),1);listed.delete(state.storage.id);
    }
    saveLists();renderList();
   }).catch(error=>{
    discovering=false;
    if(closed)return;discovery=failure(error);
    // Without discovery no cached library can be asked or opened.
    for(const state of states)if(state.storage.id!==TERMINAL&&!state.storage.selector){state.items=[];state.phase='failed';}
    renderStorages();renderList();
   });
  }
  open.onclick=busy.bind(open,async()=>{
   if(open.disabled)return;
   // The row shown is the one to open, whatever its library's answer puts first meanwhile.
   picked=true;openNote.hidden=true;
   if(pick){
    opening=true;update();
    try{
     const item=await fresh(selection);if(closed)return;
     const storage=storageOf.get(item)?.storage.id||'';
     let preview=item.preview,phemaId=item.phemaId||'',key=item.key;
     if(item.saved){
      // Kept here: its own copy gives the layout, and the library key it was kept from names it to its owner.
      const kept=await request('/api/kept-phemas/'+encodeURIComponent(item.saved.id));
      if(closed)return;
      preview=layoutOutline(kept.phema);phemaId=typeof kept.phema?.id==='string'?kept.phema.id:'';
      if(typeof kept.source?.key==='string'&&kept.source.key)key=kept.source.key;
     }
     const saved=phemaId?previews?.forPhema(phemaId):null;
     let picture='';if(saved){try{picture=await previews.full(saved.layoutPreviewKey);}catch{picture='';}}
     if(closed)return;
     // The name and the block names in the viewer's language, as this list shows them: the pane that keeps the choice
     // draws them as given (Alvin, 2026-11-26: the Original design pane showed the Watch's part names in English).
     const outline=preview||{columns:12,panels:[]};
     const panels=(Array.isArray(outline.panels)?outline.panels:[]).map(p=>p&&typeof p.label==='string'&&p.label?{...p,label:say(p.label,item)}:p);
     await pick({name:say(item.name,item),key,storage,phemaId,preview:{...outline,panels},picture:typeof picture==='string'?picture:''});
     dialog.close();
    }catch(error){notOpen(error);}finally{opening=false;update();}
    return;
   }
   // No room for a new page: said beside Open at once, before the owner is asked (a template opens a workspace of its own).
   if(target.value==='new'&&!opensWorkspace(selection)&&room?.()===false){notOpen(notOpened(FULL.uiKey));return;}
   opening=true;update();
   const parameters=chosenParameters(),snapshot=mode.value==='snapshot'?chosen:null;
   const placed=target.value==='new'?{arrange:arrange.checked}:{};
   let stop=()=>{};
   try{
    const item=await fresh(selection);if(closed)return;
    // Beside Open, as the wait for a library is: the seconds the open has waited, then what kind of failure stopped it.
    stop=opensFor(item);
    if(item.saved){
     // Kept here: open this Terminal's copy, with the parameters it was kept with.
     const kept=await request('/api/kept-phemas/'+encodeURIComponent(item.saved.id));
     if(closed)return;
     toEntry(kept.phema);
     await onOpen({phema:kept.phema,...(kept.settings?{settings:kept.settings}:{}),sourceMode:'parameters',target:target.value,selectionKey:kept.source?.key||null,...placed});noteOpened(item);dialog.close();
     return;
    }
    // A snapshot opens the same definition with the symbols it was saved with.
    const {picker,session}=await setupOf(storageOf.get(item));
    const value=await session.read(picker.openReference,{key:item.key,revision:item.revision,source_mode:mode.value,parameters:snapshot?openedWith(snapshot,item.parameterSchema):parameters})
     .catch(error=>{throw error?.uiKey?Object.assign(error,{beside:true}):error;});
    if(closed)return;
    if(!value?.phema||value.resolved!==true||!['parameters','snapshot'].includes(value.source_mode))throw unresolved(text);
    toEntry(value.phema);
    await onOpen({phema:value.phema,sourceMode:value.source_mode,target:target.value,selectionKey:item.key,...(snapshot?{snapshotId:snapshot.id}:{}),...placed});noteOpened(item);dialog.close();
   }catch(error){stop();notOpen(error);}finally{stop();opening=false;update();}
  });
  // ↻ lists the libraries again as well as searching them; Search searches the ones listed.
  searchForm.onsubmit=event=>{event.preventDefault();places.clear();load();};
  refresh.onclick=()=>{places.clear();if(typeof storages!=='function'||phema){load();return;}searchStorage(states[0]);discover();};dismiss.onclick=()=>dialog.close();
  dialog.addEventListener('close',()=>{
   closed=true;clearInterval(loadingTick);active=null;pending?.settle(quiet());unwatch?.();busy.dispose();dialog.remove();
   // An agent library's session stays open for the next search (librarySetup); any other closes with the dialog.
   for(const state of states){clearTimeout(state.slow);if(!keptLibrary(state.storage))state.setup?.then(({session})=>session.close()).catch(error=>console.error('Selection cleanup:',error.message));}
  },{once:true});
  if(!document.querySelector('link[data-phema-selector-style]')){const link=document.createElement('link');link.rel='stylesheet';link.href=new URL('./phema-selector.css',import.meta.url).href;link.dataset.phemaSelectorStyle='true';document.head.append(link);}
  document.body.append(dialog);active={dialog,search};dialog.showModal();search.focus();load();return dialog;
 }};
}
