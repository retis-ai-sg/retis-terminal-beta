/** Opt-in generic Phemacast script host, with no application adapters. */
import {installAgentViewRenderer} from './agent-view-renderer-adapter.js';
import {registerRenderer} from './composition-renderers.js';
import {api,apiLines,runtime,accountName,compositionViewInstance,setCompositionViewParameters,viewRequest,watchCompositionViewValues} from './connected.js';
import {otherPanelsFor} from './link-groups.js';
import {currentDisplayFormat} from './display-format.js';
import {resolvedLocale} from './i18n.js';
const PALETTE=['accent','background','surface','text'];
function hostColors(){const values=(document.documentElement.dataset.themePalette||'').split(' ');
 return values.length===PALETTE.length&&values.every(value=>/^#[0-9a-f]{6}$/i.test(value))?Object.fromEntries(PALETTE.map((name,index)=>['host-'+name,values[index]])):{};}
// A program on this computer (such as Retis MAS Manager, which offers them as Plaza links) is also given the Plazas this
// Terminal is on and authorized on: addresses only, the window's own marked. The Terminal answers only for its own
// programs (plaza_selection.py); the list is read again at most every 30 s and an open view follows a change.
const plazaLists=new Map();
function plazasFor(reference){
 const agent=typeof reference?.agentId==='string'&&/^local-[A-Za-z0-9_-]{1,120}$/.test(reference.agentId)?reference.agentId:'';
 if(!agent)return undefined;
 const known=plazaLists.get(agent);
 if(!known||(!known.asking&&Date.now()-known.at>30000)){
  const entry={at:Date.now(),value:known?.value,asking:true,refused:known?.refused};plazaLists.set(agent,entry);
  if(!entry.refused)api('/api/plaza-connection?agent='+encodeURIComponent(agent)).then(answer=>{
   const value=Array.isArray(answer?.plazas)?answer.plazas.slice(0,20):[];entry.asking=false;
   if(JSON.stringify(value)!==JSON.stringify(entry.value)){entry.value=value;dispatchEvent(new CustomEvent('phemacast:presentation-changed'));}
  }).catch(error=>{entry.asking=false;entry.refused=error?.status===403;});
  else entry.asking=false;
 }
 return plazaLists.get(agent).value;
}
// A page an open view asks for (bridge.openPhema(key); Alvin, 2026-12-02: "Approve views open"): the Terminal page sets
// how it opens one (app.js), as a link to that page opens it. Before that, none opens.
let pageOpener=null;
export function setViewPageOpener(open){pageOpener=typeof open==='function'?open:null;}
/** Open the page a view names: true once it opened; false while no opener is set; otherwise the opener's reason. */
export const openViewPage=key=>pageOpener?pageOpener(key):false;
// Where else an open view's own page is offered (bridge.places; Alvin, 2026-12-13: "a page may ask the Terminal where
// else the same page is offered ... it may open one of them in a new window"): the same program on this computer, a
// paired computer or through Plaza, as the Phema chooser keeps them (view_places.py). Only a program's view asks.
async function viewPlaces(reference){
 const agent=typeof reference?.agentId==='string'&&/^local-[A-Za-z0-9_-]{1,120}$/.test(reference.agentId)?reference.agentId:'';
 if(!agent)return [];
 const answer=await api('/api/view-places?publisher='+encodeURIComponent(agent));
 return Array.isArray(answer?.places)?answer.places.slice(0,50):[];
}
// How a place opens (app.js sets it): as the Phema chooser opens the page this Terminal keeps for it.
let placeOpener=null;
export function setViewPlaceOpener(open){placeOpener=typeof open==='function'?open:null;}
const openViewPlace=key=>placeOpener?placeOpener(key):false;
// A call an open view sends to the same program at another of its places (bridge.invokeAt; T-CC2, Alvin, 2026-12-14):
// app.js sets how the page kept for that place opens as an instance of its own, in the view's own workspace, with no
// window (open-link.js createPlaceCaller). The Terminal reads the view's places again for each and decides nothing else.
let placeCaller=null;
export function setViewPlaceCaller(open){placeCaller=typeof open==='function'?open:null;}
async function viewPlaceInstance(reference,key,root){
 if(!placeCaller)throw Error("This page can't send calls to its other places here.");
 // The workspace of the view's own instance, as its Browser last heard it, else as the Terminal keeps it.
 const own=compositionViewInstance(root).instance;let workspaceId=own?.state?.workspaceId;
 if(!workspaceId&&own?.remoteId)workspaceId=(await api('/api/instances/'+encodeURIComponent(own.remoteId)))?.workspaceId;
 return placeCaller({publisher:reference?.agentId,key,workspaceId});
}
function timezone(){const selected=runtime.settings?.preferences?.displayTimezone;try{if(typeof selected==='string'){new Intl.DateTimeFormat('en',{timeZone:selected});return selected;}}catch{}return Intl.DateTimeFormat().resolvedOptions().timeZone;}
// Call speech (W1): a clip goes only to Local Voice on this computer (a `speech` program, never another computer's or a
// paired device's), through the Terminal's local-resources route; the Terminal keeps neither the clip nor the text.
async function transcribe({audio,mediaType,language}){
 const listed=await api('/api/local-resources');
 const own=(listed?.resources||[]).find(row=>row.kind==='speech'&&row.online!==false&&!row.paired&&!row.relay&&!row.computer);
 if(!own)throw Error(speechMissing());
 const answer=await api('/api/local-resources/call',{method:'POST',body:{resourceId:own.id,operation:'speech_to_text',parameters:{audio,language,media_type:mediaType}}});
 return {text:typeof answer?.text==='string'?answer.text:''};
}
function speechMissing(){const locale=resolvedLocale(document.documentElement);
 return /^zh[-_]?(hant|tw|hk|mo)/i.test(locale)?'請在 Retis MAS Manager 安裝 Local Voice，即可用語音提問。':/^zh/i.test(locale)?'请在 Retis MAS Manager 安装 Local Voice，即可用语音提问。'
  :/^ja/i.test(locale)?'音声で質問するには、Retis MAS Manager に Local Voice をインストールしてください。':'Install Local Voice in Retis MAS Manager to ask by voice.';}
installAgentViewRenderer({register:registerRenderer,speech:{transcribe},openPhema:openViewPage,places:viewPlaces,openPlace:openViewPlace,placeInstance:viewPlaceInstance,request:(path,body)=>api(path,{method:'POST',headers:{'X-Phemacast-View-Request':'1'},body}),
 compositionContext:(root,reference)=>({request:viewRequest,lines:apiLines,prefix:compositionViewInstance(root).prefix,instance:()=>compositionViewInstance(root).instance,
  parameters:values=>setCompositionViewParameters(root,values),
  // The page's values as they change: the view hears them as phemacast:parameters (release 0.3.1, H3).
  values:listener=>watchCompositionViewValues(root,listener),
  // The other open Phemas, once the viewer allows this Phema to see them (its permission review, ♧).
  panels:{...otherPanelsFor(root.closest('[data-browser]')?.dataset.browser||''),
   access:async()=>{const id=compositionViewInstance(root).instance?.remoteId;if(!id)throw Error('This view is not open in a Browser.');return (await api('/api/instances/'+encodeURIComponent(id)+'/permissions'))?.panelAccess||{declared:null,allowed:false};}}}),
 // Every view also learns the window's account display name, as the window's bar names it (release 0.3.1, N7: Alvin,
 // 2026-12-27, choice (b)); a signed-out window gives none, and never the account's id or e-mail address.
 presentation:(root,context,reference)=>{const plazas=plazasFor(reference),sources=viewSources(root),account=accountName(runtime.user).slice(0,80);
  return {locale:root.isConnected?resolvedLocale(root):context.locale||resolvedLocale(root),timezone:timezone(),theme:document.documentElement.dataset.theme||'dark',colors:hostColors(),density:'compact',format:currentDisplayFormat(),...(plazas?{plazas}:{}),...sources,...(account?{account}:{})};}});
// One source per schema: the source the viewer chose for each schema the page declares ({dataSources: {schema: {agentId,
// name, from}}}, from the block's choice or the Phema default; a schema not named reads automatically), and whether the
// Phema shows sources on its blocks. The Browser writes them on the page's block; choosing again draws the block anew.
function viewSources(root){
 const text=root.closest?.('[data-view-sources]')?.dataset.viewSources;if(!text)return {};
 try{const value=JSON.parse(text);return {dataSources:value.sources&&typeof value.sources==='object'?value.sources:{},showSource:value.showSource===true};}
 catch{return {};}
}
// Open agent views follow the Terminal's theme and language, and a browser's own language, without reopening; the
// generic host listens for this event and asks `presentation` again. Views get the base (dark or light) and the main
// colors, which a view may use as --host-accent, --host-background, --host-surface and --host-text (theme.js writes
// them to data-theme-palette). Applying the same value again announces nothing.
const announce=records=>{if(records.some(record=>record.oldValue!==record.target.getAttribute(record.attributeName)))dispatchEvent(new CustomEvent('phemacast:presentation-changed'));};
new MutationObserver(announce).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme','data-theme-palette','lang'],attributeOldValue:true});
new MutationObserver(announce).observe(document.documentElement,{subtree:true,attributes:true,attributeFilter:['data-ui-locale'],attributeOldValue:true});
