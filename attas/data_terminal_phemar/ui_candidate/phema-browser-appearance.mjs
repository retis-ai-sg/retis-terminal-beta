import {appearanceClass,appearanceFor} from './appearance.js';
import {customHTML,mountCustom,configureRendererUI} from './composition-renderers.js';
import './control-table.js';
import './control-forms.js';
import {linkScope} from './link-groups.js';
import {agentChoices,choicePulses} from './agent-choices.js';
import {MEDIA_TYPES,mediaHTML,mountScenes,mountMedia} from './composition-media.js';
import {ui as uiHTML,label,applyUI,translate,currentLocale,resolvedLocale,scopedTranslate,setUIText,attribute} from './i18n.js';
import {valueFormatter,currentDisplayFormat} from './display-format.js';
import {snapshotTables} from './snapshot-content.js';
import {displayTimezone,displayTime,displayDateTime,displayTimeTitle} from './time-display.js';
import {failureMessage,failureText,notAnsweringNote,NOT_ANSWERING,requestFailure} from './failure-messages.js';
// A panel whose program on this computer is not answering says so in the window's language, with what to do.
// The note names a component in its window's language from the names it carries (failure-messages.notAnsweringNote),
// also after that window's language changes.
const notAnsweringPanelNote=(message,names)=>{const said=notAnsweringNote(message,names);
 return uiHTML`<p class="panel-note" role="status" data-phema-ui="${esc(JSON.stringify(said.bundle||{}))}">${label(said.key,...said.args)}</p>`;};
configureRendererUI((host,context={})=>{const locale=host?resolvedLocale(host):context.locale||currentLocale();return {locale,formatValue:valueFormatter(locale),getLocale:()=>host?resolvedLocale(host):locale,label,setMessage:setUIText,translate:(key,...args)=>host?scopedTranslate(host,key,...args):translate(locale,key,...args),attribute};});
// A kept result names when it was fetched: the time today, the date and time before today.
const keptTime=at=>displayDateTime(at).slice(0,10)===displayDateTime(Date.now()).slice(0,10)?displayTime(at):displayDateTime(at);
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// One source per schema (AGENTS.md): each block reads each of its schemas from its own choice, else the Phema's default
// for that schema, else the automatic choice. The menus show only in Phema Edit; outside it a block names its source
// when the Phema's "Show source on blocks" is on. Each list holds only the sources serving that schema, by place.
const PHEMA=':phema';
function sourceName(rows,id){return (rows||[]).find(row=>row.id===id)?.name||'';}
function placeOptions(rows,chosen){
 const places=[...new Set((rows||[]).map(row=>row.place||'This Plaza'))];
 const option=row=>uiHTML`<option value="${esc(row.id)}" ${row.id===chosen?'selected':''}>${esc(row.name)}</option>`;
 if(places.length<2)return (rows||[]).map(option).join('');
 return places.map(place=>uiHTML`<optgroup label="${esc(translate(currentLocale(),place))}">${rows.filter(row=>(row.place||'This Plaza')===place).map(option).join('')}</optgroup>`).join('');
}
// {schema: {agentId, name, from}}: what each of a block's schemas reads from now ('block' or 'phema'); unnamed is automatic.
export function panelSourceChoices(menu){
 const result={};
 for(const schema of menu?.schemas||[]){const id=schema.chosen||schema.default;if(id)result[schema.id]={agentId:id,name:sourceName(schema.sources,id)||id,from:schema.chosen?'block':'phema'};}
 return result;
}
function schemaSelect(target,schema){
 const fallback=schema.default?sourceName(schema.sources,schema.default)||schema.default:translate(currentLocale(),'Automatic');
 return uiHTML`<select data-source-block="${esc(target)}" data-schema="${esc(schema.id)}" class="${schema.chosen?'':'source-follows'}" aria-label="${esc(translate(currentLocale(),'Source for {0}',translate(currentLocale(),schema.label||schema.id)))}"><option value="">${label('Phema default · {0}',fallback)}</option>${placeOptions(schema.sources,schema.chosen)}</select>`;
}
// The block whose sources an agent view reads: the reference its node links, else the one reference its view calls (the
// single binding it declares) when the page lists sources for it. An unlinked view's place stays empty, so its channel
// mounts the page's own composition and calls that same reference; the Phema Edit menus and the passed choices are its.
function sourceBlock(panel,browser){
 if(panel.referenceId)return panel.referenceId;
 if(panel.type!=='custom'||panel.capability?.id!=='phemacast:agent-view')return null;
 const bindings=panel.media?.extensions?.['phemacast:composition-references']?.bindings;
 const id=Array.isArray(bindings)&&bindings.length===1?bindings[0]?.id:null;
 return typeof id==='string'&&id!==PHEMA&&Object.hasOwn(browser.panelSources||{},id)?id:null;
}
export function sourceMenu(panel,browser,sourceMode){
 const block=sourceBlock(panel,browser),menu=block?browser.panelSources?.[block]:null,schemas=Array.isArray(menu?.schemas)?menu.schemas:[];
 if(!schemas.length)return '';
 const target=browser.id+'/'+block;
 if(!browser.editMode){
  // Outside Phema Edit: the source's name when the Phema shows sources; a page with several schemas names its own.
  if(!browser.panelSources?.[PHEMA]?.showSource||schemas.length!==1)return '';
  const chosen=panelSourceChoices(menu)[schemas[0].id];
  return uiHTML`<span class="muted panel-source-name" title="Data source">· ${chosen?esc(chosen.name):label('Automatic')}</span>`;
 }
 if(sourceMode==='snapshot')return '';
 if(schemas.length===1)return uiHTML`<label class="panel-source" title="Data source">${schemaSelect(target,schemas[0])}</label>`;
 const own=schemas.filter(schema=>schema.chosen).length;
 return uiHTML`<details class="panel-sources"><summary>${label('Sources · {0}',schemas.length)}${own?uiHTML` <span class="muted">(${label('{0} own',own)})</span>`:''}</summary><div class="panel-sources-pop" role="group" aria-label="Data sources"><strong>${label('Sources for {0}',panel.title||'')}</strong>${schemas.map(schema=>uiHTML`<label><span>${label(schema.label||schema.id)}</span>${schemaSelect(target,schema)}</label>`).join('')}<small>${label('Each list holds only sources that have that data. Phema default follows the Phema’s default sources.')}</small></div></details>`;
}
// The references a control binds ({"$result": …}), besides the panel's own.
function boundReferences(value,found=new Set(),depth=0){
 if(depth>12||!value||typeof value!=='object')return found;
 if(!Array.isArray(value)&&Object.hasOwn(value,'$result')){const ref=value.$result;found.add(typeof ref==='string'?ref:ref?.reference);return found;}
 for(const child of Object.values(value))boundReferences(child,found,depth+1);
 return found;
}
// What a control draws from: its document, the page values (declared defaults under the Browser's own), the results it
// binds, and the panel's field formats. Null while the panel's own data is still on its way, so it shows as waiting.
function controlValue(panel,browser,state,result){
 if(panel.referenceId&&result?.value===undefined)return null;
 const defaults=Object.fromEntries(Object.entries(browser.design?.params||{}).filter(([,schema])=>schema&&Object.hasOwn(schema,'default')).map(([key,schema])=>[key,schema.default]));
 const references=boundReferences(panel.media||{});if(panel.referenceId)references.add(panel.referenceId);
 const results=Object.fromEntries([...references].filter(id=>state.content?.results?.[id]?.value!==undefined).map(id=>[id,state.content.results[id].value]));
 // What it may read from other panels: its link group's values, the open Phemas, the panels it opened.
 return {control:panel.media||{},parameters:{...defaults,...(browser.parameterValues||{})},results,own:panel.referenceId||null,fieldFormats:panel.fieldFormats||{},...linkScope(browser),agents:agentChoices(choicePulses(panel.media||{}))};
}
// A block waiting for its data counts its seconds (Alvin, 2026-12-27: "Make it"). When each block
// began waiting, by its Browser and reference: set at the first draw that waits, deleted at the first that doesn't. One
// clock for the module redraws the words of every waiting block on the page once a second, and stops when none waits.
// The status says nothing aloud as it counts (aria-live off), so a screen reader isn't told each second.
const waitingSince=new Map();
let waitingClock=0,waitingDrawn=0;
// Rounded, so blocks that began waiting in the same moment show the same second when the clock ticks.
const waitedSeconds=key=>String(Math.max(0,Math.round((Date.now()-(waitingSince.get(key)??Date.now()))/1000)));
function countWaiting(){
 const shown=typeof document==='undefined'?[]:[...document.querySelectorAll('.content-loading[data-waiting]')];
 if(!shown.length&&Date.now()-waitingDrawn>2000){clearInterval(waitingClock);waitingClock=0;return;}
 for(const node of shown){
  const key=node.dataset.waiting,words=node.querySelector(':scope>[data-ui-key]');
  if(!words||!waitingSince.has(key))continue;
  const args=JSON.stringify([waitedSeconds(key)]);
  if(words.dataset.uiArgs!==args){words.dataset.uiArgs=args;applyUI(words);}
 }
}
function waitingFor(key){
 if(!waitingSince.has(key))waitingSince.set(key,Date.now());
 waitingDrawn=Date.now();
 if(!waitingClock&&typeof setInterval==='function'){waitingClock=setInterval(countWaiting,1000);waitingClock?.unref?.();}
 return waitedSeconds(key);
}
export function contentPanel(panel,browser,state,style){
 if(!MEDIA_TYPES.includes(panel.type)&&panel.type!=='custom')return null;
 const sourceMode=state.sourceMode||browser.sourceMode||'parameters';
 const result=state.content?.results?.[panel.referenceId],item=Array.isArray(result?.value)?result.value[0]:result?.value;
 let value=panel.media||item;
 // An agent view runs in its window's source mode: in a snapshot window it mounts read-only and shows the saved results.
 if(panel.type==='custom'&&panel.capability?.id==='phemacast:agent-view'&&sourceMode==='snapshot'&&panel.media&&typeof panel.media==='object')value={...panel.media,sourceMode:'snapshot'};
 // A control (phemacast:control.*) draws its own document with this panel's page values and the results it binds.
 if(panel.type==='custom'&&String(panel.capability?.id||'').startsWith('phemacast:control.'))value=controlValue(panel,browser,state,result);
 if(panel.type==='text'&&value&&!value.text)value={...value,text:value.comment||value.description||value.summary||value.title||JSON.stringify(value,null,2)};
 if(panel.type==='interactive')value={...panel.media,result:item,disabled:panel.media?.disabled===true||sourceMode==='snapshot'||state.status==='loading'};
 // A viewer shows the page setting it names as the Browser holds it now: its owner binds the setting only when the page opens.
 if(panel.type==='viewer'&&panel.media?.parameter&&browser.parameterValues&&Object.hasOwn(browser.parameterValues,panel.media.parameter))value={...panel.media,value:browser.parameterValues[panel.media.parameter]};
 const appearance=appearanceFor(panel,browser.customLayout);
 const custom=panel.type==='custom',customBody=custom?customHTML(panel.capability,value,{locale:browser.uiLanguage||currentLocale(),security:state.security,appearance,fieldFormats:panel.fieldFormats||{},authored:!!panel.media&&!panel.referenceId}):null,unavailable=(custom?customBody===null:!value);
 const referenceStatus=result?.status||(panel.referenceId?(state.error?'unavailable':'pending'):null);
 const waiting=panel.referenceId&&!value&&['pending','resolving'].includes(referenceStatus);
 const missing=panel.referenceId&&!value&&['unavailable','failed'].includes(referenceStatus);
 const waitKey=browser.id+'/'+(panel.referenceId||''),waited=waiting?waitingFor(waitKey):(waitingSince.delete(waitKey),'0');
 const body=referenceStatus==='unavailable'&&result?.reason===NOT_ANSWERING?uiHTML`${notAnsweringPanelNote(result.message,result.names)}${state.security?.componentUpdate?.key?uiHTML`<button type="button" class="button" data-component-update="${esc(state.security.componentUpdate.key)}">Update to the current version</button>`:''}`:referenceStatus==='blocked'&&result?.reason==='trust-unconfirmed'?uiHTML`<div class="panel-approval" role="status"><strong>Can’t confirm trust, retrying…</strong><p>Plaza hasn’t confirmed this layout’s agents yet. It reloads by itself in a few seconds.</p></div>`:referenceStatus==='blocked'?uiHTML`<div class="panel-approval" role="note"><strong>Approval required</strong><p>Approve this layout in Phema permissions to load its panels.</p><button type="button" class="button" data-phema-permissions="${esc(browser.id)}">Approve</button>${state.security?.componentUpdate?.key?uiHTML`<button type="button" class="button" data-component-update="${esc(state.security.componentUpdate.key)}">Update to the current version</button>`:''}</div>`:unavailable&&result?.reason==='manual'?uiHTML`<p class="panel-note">Refresh content</p>`:unavailable&&panel.fallback?mediaHTML('text',panel.fallback):waiting?uiHTML`<div class="content-loading" role="status" aria-live="off" data-waiting="${esc(waitKey)}"><span class="content-loading-spinner" aria-hidden="true"></span>${label('Loading data… {0} s',waited)}</div>`:missing?failureMessage(result?.reason||state.error)?uiHTML`<p class="panel-note">${label(failureMessage(result?.reason||state.error))}</p>`:result?.reason||state.error?mediaHTML('text',{text:requestFailure(result?.reason||state.error)}):uiHTML`<p class="panel-note">Data unavailable. Refresh to try again.</p>`:custom?customBody||uiHTML`<p class="panel-note">Renderer unavailable</p>`:mediaHTML(panel.type,value,{label:key=>translate(browser.uiLanguage||currentLocale(),key),uiLabel:label,uiAttribute:attribute,resourcePolicy:state.security});
 // A panel showing a result kept from an earlier fetch says when it was fetched, until ↻ fetches it anew.
 const keptAt=sourceMode!=='snapshot'&&result?.status==='ready'&&result.kept===true&&result.resolvedAt?result.resolvedAt:null;
 // A not-answering panel draws again when what it says or offers changes (its message, the current page's key).
 const block=sourceBlock(panel,browser);
 // A page an agent draws refreshes itself: its heading has no ↻ or status, and it learns its sources by schema here.
 const agentView=panel.type==='custom'&&panel.capability?.id==='phemacast:agent-view';
 // Its view is mounted on all of the page's content overrides (its composition channel's scope), so a source chosen
 // for any block draws it anew; kept, it lost its Phema connection at its next read. Each Phema Edit edit counts too
 // (`phemaRevision`, connected.js), so its views remount on the edited Phema.
 const renderKey=JSON.stringify([panel,value,referenceStatus,result?.reason,result?.reason===NOT_ANSWERING?[result.message,state.security?.componentUpdate?.key||null]:null,state.error,browser.editMode,style,sourceMode,currentDisplayFormat(),displayTimezone(),keptAt,block?browser.panelSources?.[block]:null,browser.panelSources?.[PHEMA]||null,agentView?browser.contentOverrides||{}:null,agentView?browser.phemaRevision||0:null]);
 const viewSources=agentView&&block?JSON.stringify({sources:panelSourceChoices(browser.panelSources?.[block]),showSource:!!browser.panelSources?.[PHEMA]?.showSource}):'';
 return uiHTML`<section data-panel-id="${esc(panel.id)}" data-content-render="${esc(renderKey)}" data-content-interaction="${esc(browser.id+'/'+(panel.referenceId||''))}" ${viewSources?uiHTML`data-view-sources="${esc(viewSources)}"`:''} class="template-panel composition-content ${esc(appearanceClass(appearance))} panel-${esc(panel.type)}" style="${esc(style)}"><div class="panel-heading">${uiHTML`<h3>${label(panel.title)}</h3>`}${panel.referenceId&&!agentView?uiHTML`<button type="button" class="block-refresh-button" data-content-refresh="${esc(browser.id+'/'+panel.referenceId)}" title="Refresh content" aria-label="Refresh content" ${sourceMode==='snapshot'||result?.status==='resolving'?'disabled':''}>↻</button>`:''}${sourceMenu(panel,browser,sourceMode)}${browser.editMode?uiHTML`<button type="button" class="block-refresh-button" data-content-config="${esc(browser.id+'/'+(panel.referenceId||''))}" title="Configure component" aria-label="Phema content">⚙</button>`:''}${agentView&&panel.referenceId?'':uiHTML`<span class="muted" title="${esc(keptAt?displayTimeTitle(keptAt):failureText(result?.reason,result?.message,result?.names))}">${keptAt?label('Updated {0}',keptTime(keptAt)):label(sourceMode==='snapshot'?'Snapshot':({pending:'Pending',resolving:'Resolving',ready:'Ready',stale:'Stale',unavailable:'Unavailable',failed:'Failed'})[referenceStatus]||'Static content')}</span>`}</div>${body}${unavailable&&panel.fallback?uiHTML`<small class="panel-note">Fallback content</small>`:''}</section>`;
}
export function mountContent(root=document){mountScenes(root);mountMedia(root);mountCustom(root);}
const SNAPSHOT_STATUS={ready:'Ready',partial:'Partial',completed:'Complete',loading:'Loading',waiting:'Waiting',unavailable:'Unavailable'};
// `bundle`: the page's own words (its Phema's phemacast:ui catalog), so View Content names its panels as the page does.
export async function openContentSnapshots(id,request,onSaved=null,onSources=null,page='',title='',shows=null,bundle=null){
 // Its own compact look (connected.css), as Workspace history's: browser.html loads no config-dialog.css, whose
 // look is the large settings one.
 const dialog=document.createElement('dialog');dialog.className='config-dialog phema-snapshots-dialog';
 dialog.innerHTML=uiHTML`<div class="config-dialog-header"><h2>Phema content</h2><button type="button" data-close aria-label="Close">×</button></div><div class="config-dialog-body"><fieldset class="default-sources" data-source-choice hidden><legend>Default sources</legend><div class="default-source-rows"></div><small>Each list holds only sources that have that data. Blocks follow these unless they choose their own.</small><label class="default-source-show"><input type="checkbox" name="show-source"> Show source on blocks</label></fieldset><label>Source mode<select name="mode"><option value="parameters">Parameters</option><option value="snapshot">Snapshot</option></select></label><label>Snapshot<select name="snapshot"></select></label><div class="phema-snapshot-actions"><button type="button" data-view>View Content</button><button type="button" data-save>Save snapshot</button><button type="button" data-use>Apply</button></div><p role="status"></p><p class="muted" data-list-note aria-live="polite" hidden></p><div class="snapshot-content" data-snapshot-content hidden></div></div>`;
 document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.querySelector('[data-close]').onclick=()=>dialog.close();dialog.showModal();
 const route='/api/instances/'+id+'/content',sources=dialog.querySelector('[data-source-choice]'),mode=dialog.querySelector('[name=mode]'),select=dialog.querySelector('[name=snapshot]'),status=dialog.querySelector('[role=status]'),note=dialog.querySelector('[data-list-note]'),preview=dialog.querySelector('[data-snapshot-content]');
 // Each saved snapshot reads as the page's name, when it was saved and its state: 「個股頁 · 2026-12-14 15:43:12 · 部分資料」.
 // `page` is the window's Phema name in the window's language, as its title bar shows it; saved
 // times read like Find layouts' list, in the Terminal's time zone, and the state in the interface language.
 // A snapshot someone named (save_snapshot's label, say) also reads as that name after the page's, as they wrote it:
 // 「個股頁 · 測試142 快照 · 2026-12-15 09:10:45 · 部分資料」. The camera's own name repeats the page and the time, so it
 // never shows: it starts with the window's Phema title as saved (`title`, untranslated), or "Window" without one
 // (window-save.js savedLabel, which cuts the title at 90 characters).
 const automatic=text=>[title,translate(currentLocale(),'Window')].some(name=>name&&(text.startsWith(name+' · ')||name.length>=88&&text.startsWith(name.slice(0,88))));
 const named=s=>{const text=typeof s.label==='string'?s.label.trim():'';return text&&!automatic(text)?text:'';};
 // The Phema's default source for each schema its blocks read (one source per schema), from any source this Terminal
 // can use for that schema, including a paired local copy; and whether blocks show their sources.
 function showSources(choices){
  const defaults=choices?.byPanel?.[PHEMA],rows=Array.isArray(defaults?.schemas)?defaults.schemas:[];
  sources.querySelector('.default-source-rows').innerHTML=rows.map(schema=>uiHTML`<label><span>${label(schema.label||schema.id)}</span><select data-default-schema="${esc(schema.id)}"><option value="">${label('Automatic')}</option>${placeOptions(schema.sources,schema.chosen)}</select></label>`).join('');
  sources.querySelector('[name=show-source]').checked=!!defaults?.showSource;sources.hidden=!rows.length;applyUI(sources);
 }
 async function post(body){const result=await request(route,{method:'POST',body});showSources(result.dataSources);onSources?.(result.contentOverrides,result.dataSources);status.textContent='';}
 sources.addEventListener('change',async event=>{
  const control=event.target;control.disabled=true;
  try{await post(control.name==='show-source'?{operation:'source-display',show:control.checked}:{operation:'source-default',schema:control.dataset.defaultSchema,source:control.value||null});}
  catch(e){status.textContent=e.message;}finally{control.disabled=false;}
 });
 // The list is the Terminal's newest answer, with a snapshot saved here put at its top and chosen as soon as its save
 // answers; its state follows with the list read again. Only the newest read counts, and no read
 // changes the mode or the snapshot the person chose, so Apply and View Content act on what the list shows. The first
 // answer also fills the default sources, and the mode the dialog opens in unless the person chose one already.
 let reads=0,filled=false,modeChosen=false,listed=[],wanted=null;
 const rowText=s=>[page,named(s),displayDateTime(new Date(s.createdAt*1000).toISOString()),s.status?translate(currentLocale(),SNAPSHOT_STATUS[s.status]||s.status):''].filter(Boolean).join(' · ');
 function drawList(){select.innerHTML=listed.map(s=>`<option value="${esc(s.id)}">${esc(rowText(s))}</option>`).join('');if(listed.some(s=>s.id===wanted))select.value=wanted;}
 async function load(){
  const turn=++reads,result=await request(route);
  if(!filled){filled=true;showSources(result.dataSources);if(!modeChosen)mode.value=result.sourceMode||'parameters';}
  if(turn!==reads)return;
  const snapshots=Array.isArray(result.snapshots)?result.snapshots:[];
  // A snapshot the person chose that this answer doesn't hold stays listed: a read never takes their choice away.
  const kept=listed.find(s=>s.id===wanted&&!snapshots.some(row=>row.id===s.id));
  if(wanted===null&&snapshots.some(s=>s.id===result.current?.snapshotId))wanted=result.current.snapshotId;
  listed=kept?[kept,...snapshots]:snapshots;drawList();
 }
 // One action at a time: the dialog stays locked until it finishes, so a result always belongs to the action that asked for it.
 let busy=false;
 const controls=()=>dialog.querySelectorAll('.config-dialog-body button,.config-dialog-body select');
 // View Content needs a chosen snapshot, and so does Apply in snapshot mode.
 const guard=()=>{if(busy)return;dialog.querySelector('[data-view]').disabled=!select.value;dialog.querySelector('[data-use]').disabled=mode.value==='snapshot'&&!select.value;};
 select.addEventListener('change',()=>{wanted=select.value;guard();});mode.addEventListener('change',()=>{modeChosen=true;guard();});
 const say=(key,...args)=>{status.textContent=translate(currentLocale(),key,...args);};
 // Each read of the list, the first one as the dialog opens and each one after a save: the line
 // under the status counts its seconds and says so when it fails. The first read, with the 快照 menu still empty, says
 // 「載入中… 0 秒」 at once; a save's read counts after the first second, which "Snapshot saved" and the new row fill.
 // Only the newest read tells; the line ends when it answers, and the count stops when the dialog closes. A read asked
 // once the dialog has closed (a save answering late) is never made. It answers whether the read came back.
 let waiting=null;
 const tell=(key,...args)=>{note.textContent=translate(currentLocale(),key,...args);note.hidden=false;};
 function read(first=false){
  if(!dialog.isConnected||!dialog.open)return Promise.resolve(false);
  clearInterval(waiting);note.hidden=true;
  const started=Date.now(),turn=reads+1,settle=error=>{if(turn!==reads)return;clearInterval(waiting);
   if(error)tell('The snapshot list couldn’t be updated: {0}',error.message||String(error));else note.hidden=true;guard();};
  const count=()=>tell(first?'Loading… {0} s':'Updating the snapshot list… {0} s',Math.floor((Date.now()-started)/1000));
  if(first)count();
  waiting=setInterval(()=>{if(!dialog.isConnected){clearInterval(waiting);return;}if(turn===reads)count();},1000);
  return load().then(()=>{settle(null);return true;},error=>{settle(error);return false;});
 }
 dialog.addEventListener('close',()=>clearInterval(waiting));
 // After a save: the new snapshot heads the list at once and is chosen, from the save's own answer. In the background,
 // the picture New Data Browser shows for it (onSaved, with `shown`: what the window showed when the save was asked;
 // a failed one keeps the snapshot), and the list read again for its state. Neither holds the dialog, and "Snapshot
 // saved" stays as it is.
 function afterSave(id,at,shown){
  listed=[{id,createdAt:at/1000},...listed.filter(s=>s.id!==id)];wanted=id;drawList();
  Promise.resolve().then(()=>onSaved?.(id,shown)).catch(()=>{});
  read();
 }
 dialog.addEventListener('click',async event=>{
  const action=event.target.closest('[data-view],[data-save],[data-use]');if(!action||busy)return;
  // What the window shows when a save is asked, for its picture to be checked against.
 const shown=action.matches('[data-save]')?shows?.()??null:null;
 busy=true;controls().forEach(c=>{c.disabled=true;});dialog.setAttribute('aria-busy','true');
  try{
   // What the chosen snapshot holds, as New Data Browser's View Content shows it: tables, never its JSON.
   if(action.matches('[data-view]')){say('Loading…');const data=await request('/api/phema-snapshots/'+encodeURIComponent(select.value));
    const words=(tag,key)=>{const node=document.createElement(tag);setUIText(node,key);return node;};
    const named=(node,name,key)=>{node.setAttribute(name,translate(resolvedLocale(),key));node.setAttribute('data-ui-attr-'+name,JSON.stringify({key,args:[]}));};
    preview.replaceChildren(...snapshotTables(data,{label:words,attribute:named,when:seconds=>seconds?displayDateTime(new Date(seconds*1000).toISOString()):''}));
    // Each panel by its name in the page's own words where the page has one (觀察清單, not Watchlist), else the Terminal's.
    if(bundle)preview.dataset.phemaUi=JSON.stringify(bundle);else delete preview.dataset.phemaUi;applyUI(preview);
    preview.hidden=false;status.textContent='';}
   if(action.matches('[data-save]')){say('Saving snapshot…');const saved=await request(route,{method:'POST',body:{operation:'capture'}});
    // Saved once the Terminal answers: the dialog says so and unlocks now, and the picture and the
    // list's new row follow.
    const at=Date.now();say('Snapshot saved · {0}',displayDateTime(new Date(at).toISOString()));afterSave(saved.snapshotId,at,shown);}
   if(action.matches('[data-use]')){say('Loading…');await request(route,{method:'POST',body:{sourceMode:mode.value,snapshotId:select.value}});dialog.close();}
  }catch(e){status.textContent=e.message;}
  finally{busy=false;if(dialog.isConnected){controls().forEach(c=>{c.disabled=false;});dialog.removeAttribute('aria-busy');guard();}}
 });
 // The first read counts and fails on the line under the status, as a save's does; one a save's own read took over from
 // says nothing: that one tells. Until the list comes, the buttons that need a snapshot wait for it.
 guard();
 if(await read(true))applyUI(dialog);
 guard();
}

export async function openContentPolicy(id,reference,request,onApply=()=>{}){
 const data=await request('/api/instances/'+id+'/content'),ref=data.references[reference];if(!ref)return openContentSnapshots(id,request);
 const dialog=document.createElement('dialog');dialog.className='config-dialog';dialog.innerHTML=uiHTML`<form><header class="config-dialog-header"><strong>Configure component</strong><button type="button" data-close>×</button></header><div class="config-dialog-body phema-form-grid"><label>Refresh<select name="trigger"><option value="open">On open</option><option value="change">On change</option><option value="manual">Manual</option><option value="interval">Interval</option></select></label><label>Seconds<input name="seconds" type="number" min="60" max="86400"></label><label>Freshness (seconds)<input name="age" type="number" min="0" max="31536000"></label><label>Timeout (seconds)<input name="timeout" type="number" min="1" max="120"></label><label>On failure<select name="failure"><option value="retain">Keep last result</option><option value="unavailable">Show unavailable</option></select></label><p role="status"></p></div><footer class="config-dialog-footer"><button type="button" data-close>Cancel</button><button type="submit">Apply</button></footer></form>`;
 document.body.append(dialog);const f=dialog.querySelector('form').elements;f.trigger.value=ref.refresh?.trigger||'open';f.seconds.value=ref.refresh?.seconds||600;f.age.value=ref.maxAgeSeconds||0;f.timeout.value=ref.timeoutSeconds||20;f.failure.value=ref.onFailure||'retain';if(ref.interaction)f.trigger.disabled=true;
 dialog.querySelector('form').onsubmit=async e=>{e.preventDefault();try{const updated=await request('/api/instances/'+id+'/content',{method:'POST',body:{operation:'configure',reference,values:{refresh:{trigger:f.trigger.value,...(f.trigger.value==='interval'?{seconds:Number(f.seconds.value)}:{})},maxAgeSeconds:Number(f.age.value),timeoutSeconds:Number(f.timeout.value),onFailure:f.failure.value}}});onApply(updated.contentOverrides);dialog.close();}catch(error){dialog.querySelector('[role=status]').textContent=error.message;}};dialog.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>dialog.close());dialog.addEventListener('close',()=>dialog.remove(),{once:true});applyUI(dialog);dialog.showModal();
}
