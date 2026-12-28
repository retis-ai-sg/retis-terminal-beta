/** The side rail: Favourites, Recent and My Files, and saving a group of open pages (LSEG gaps doc, gaps 5 and 7,
 * decided 2026-12-08).
 *
 * - My Files: the pages this Terminal keeps (/api/kept-phemas), the groups the person saved (/api/page-groups) and this
 *   window's workspaces. Favourites: the items the person starred. Recent: the items opened lately, newest first.
 * - A saved group keeps its pages, their places, their page values and their link group; it reopens here or in a new
 *   workspace, with its pages still linked (page-groups.js relink), and can be renamed or deleted.
 * - Each list is phemacast's list and detail (phemacast/agent_view/kit, served at /kit/): a filter, sorting, the chosen
 *   item's fields beside the list, a bar dragged to resize. Whether the rail is open, which list it shows, its width and
 *   its lists' places are this window's, kept in the Terminal (my_files.py), never in browser storage.
 * The Terminal only stores and shows what the person saved; nothing here knows what a page shows. */
import {t,currentLocale,translate} from './i18n.js';
import {resolveUIMessage,uiBundle} from './phema-i18n.js';
import {displayDateTime} from './time-display.js';
import {LINK_COLOURS,COLOUR_NAMES,KIND_NAMES,MAX_PAGES,groupPages,maximizedPage,startingChoice,suggestedColour,relink,freeName,rowKey,
 openedItem,fileRows,listedRows} from './page-groups.js';

const SECTIONS=['favourites','recent','files'];
const SECTION_NAMES={favourites:'Favourites',recent:'Recent',files:'My Files'};
const ICONS={
 favourites:'<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3Z"/>',
 recent:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 files:'<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6Z"/>',
 save:'<path d="M4 6h7M4 12h7M4 18h7"/><rect x="14" y="4" width="7" height="16" rx="1.5"/>',
};
const svg=name=>`<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const MIN_WIDTH=380,DEFAULT_WIDTH=560;
// A page by the name its window shows it under: its Phema's own catalog in the window's language (#814, #1189).
const pageName=b=>{const title=String(b?.customLayout?.name||b?.design?.title||t('Page'));return resolveUIMessage([uiBundle(b?.customLayout)],currentLocale(),title,translate);};
// A kept page by its own catalog's name for it; a group's page by the translations its summary sends (my_files.py).
const keptName=row=>resolveUIMessage([uiBundle(row)],currentLocale(),row.name||'Page',translate);
const titleIn=(title,names)=>names&&typeof names==='object'?resolveUIMessage([{version:1,defaultLocale:'en',messages:{[title]:names}}],currentLocale(),title,translate):translate(currentLocale(),title);

let host=null,kitLoad=null,kit=null,panel=null,panelLocale='',list=null,listFor='',loadedFor=null,loading=null,viewTimer=null,drawToken=0,pendingSelect=null;
// The Terminal draws its page again often; the rail's node is kept and put back, with where its lists were scrolled
// and the control that had focus.
const scrolls=new Map();let focused=null;
const state={view:{open:false,section:'files',width:null,lists:{}},stars:[],recent:[],kept:null,groups:null,error:''};
// Pages already open (by their Browser, with the Phema each showed), so only a page opened from now on joins Recent.
let seen=new WeakMap(),baseline=null,lastWorkspace=null;
// What the person changed on the rail before its kept view arrived: it wins over the kept view.
let changedEarly=null;

function el(tag,className,text){const node=document.createElement(tag);if(className)node.className=className;if(text!=null)node.textContent=text;return node;}
function button(text,onClick,className='button subtle'){const node=el('button',className,text);node.type='button';node.addEventListener('click',onClick);return node;}
const signedIn=()=>!!host?.user?.();
const when=value=>value?displayDateTime(value):'';

// ---- What app.js draws: the sidebar's entries, the rail's place, the toolbar's button --------------------------------
/** The sidebar's Favourites, Recent and My Files (One window). */
export function navHTML(){
 if(!host)return '';
 return `<div class="side-rail-nav"><span class="nav-label">${esc(t('MY FILES'))}</span>${SECTIONS.map(section=>{
  const on=state.view.open&&state.view.section===section;
  return `<button type="button" class="nav-item${on?' selected':''}" data-rail-section="${section}" aria-pressed="${on}" aria-controls="side-rail" title="${esc(t(SECTION_NAMES[section]))}">${svg(section)}<span>${esc(t(SECTION_NAMES[section]))}</span></button>`;}).join('')}</div>`;
}
/** Where the open rail goes, beside the sidebar (One window). */
export function panelHTML(){return host&&state.view.open?'<div data-side-rail-slot></div>':'';}
/** The toolbar's My Files button and, while open, the rail under it (Separate windows). */
export function toolbarHTML(){
 if(!host)return '';
 const open=state.view.open;
 return `<div class="arrange-menu side-rail-menu"><button type="button" class="toolbar-button" data-rail-toggle aria-haspopup="dialog" aria-expanded="${open}" title="${esc(t('Favourites, Recent and My Files'))}">${svg('files')}<span>${esc(t('My Files'))}</span></button>${open?'<div class="arrange-panel side-rail-drop"><div data-side-rail-slot></div></div>':''}</div>`;
}

/** Set up the rail for this Terminal page. host: {api, t, toast, render, persist, user, workspaces, current, separate,
 * maximized(), snapshot(browsers), hydrate(pages), addPages(browsers, {workspaceName, maximized}), loadWorkspace(id), openPhema(phema, key),
 * chooser()}. */
export function install(options){
 host=options;
 const app=document.querySelector('#app');
 if(app)new MutationObserver(afterRender).observe(app,{childList:true});
 document.addEventListener('click',onClick);
 document.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||!state.view.open||!host.separate()||document.querySelector('dialog[open]'))return;
  setOpen(false);
 });
 afterRender();
}

function onClick(event){
 const section=event.target.closest?.('[data-rail-section]');
 if(section){event.preventDefault();const name=section.dataset.railSection;setOpen(!(state.view.open&&state.view.section===name),name);return;}
 if(event.target.closest?.('[data-rail-toggle]')){event.preventDefault();setOpen(!state.view.open);return;}
 // Separate windows: a click outside the toolbar's rail closes it, as the toolbar's other menus close.
 if(state.view.open&&host.separate()&&!event.target.closest?.('.side-rail-menu,dialog,.side-rail-dialog'))setOpen(false);
}

/** Open or close the rail, on one of its lists; kept for this window. */
function setOpen(open,section=state.view.section){
 if(open&&!signedIn()){host.toast(t('Sign in to use your files.'));return;}
 state.view.open=open;state.view.section=SECTIONS.includes(section)?section:'files';
 saveView({open,section:state.view.section});
 host.render();
}
function saveView(change){
 if(!signedIn())return;
 if(changedEarly)changedEarly={...changedEarly,...change,lists:{...changedEarly.lists,...change.lists}};
 clearTimeout(viewTimer);const body={...(saveView.pending||{}),...change};saveView.pending=body;
 viewTimer=setTimeout(()=>{saveView.pending=null;host.api('/api/side-rail/view',{method:'PUT',body}).catch(()=>{});},250);
}

// ---- After each draw of the page: place the rail, and note what was opened ------------------------------------------
function afterRender(){
 if(!host)return;
 const user=host.user?.()?.id||null;
 if(user!==loadedFor){loadedFor=user;resetFor(user);}
 noteOpened();
 const slot=document.querySelector('[data-side-rail-slot]');
 if(!slot||!state.view.open)return;
 if(!panel||panelLocale!==currentLocale())buildPanel();
 const refocus=focused&&panel.contains(focused)&&(!document.activeElement||document.activeElement===document.body)?focused:null;
 slot.replaceWith(panel);
 for(const [selector,top] of scrolls){const node=panel.querySelector(selector);if(node)node.scrollTop=top;}
 refocus?.focus({preventScroll:true});
 syncPanel();
}
function resetFor(user){
 state.stars=[];state.recent=[];state.kept=null;state.groups=null;state.error='';
 list?.dispose();list=null;listFor='';panel=null;
 state.view={open:false,section:'files',width:null,lists:{}};
 baseline=null;changedEarly={};
 if(!user){changedEarly=null;host.render();return;}
 loading=load().finally(()=>{loading=null;});
}
async function load(){
 const rail=host.api('/api/side-rail').then(value=>{
  const kept=value?.view||{},early=changedEarly||{};const wasOpen=state.view.open;changedEarly=null;
  const view={...kept,...early,lists:{...(kept.lists&&typeof kept.lists==='object'?kept.lists:{}),...early.lists}};
  state.view={open:view.open===true,section:SECTIONS.includes(view.section)?view.section:'files',width:Number.isFinite(view.width)?view.width:null,lists:view.lists};
  state.stars=value?.stars||[];state.recent=value?.recent||[];
  if(state.view.open!==wasOpen)host.render();else redraw();
 }).catch(error=>{changedEarly=null;state.error=error.message;redraw();});
 const groups=loadGroups();
 const kept=loadKept();
 await Promise.allSettled([rail,groups,kept]);
}
async function loadGroups(){
 try{state.groups=(await host.api('/api/page-groups'))?.groups||[];}catch(error){state.groups=state.groups||[];state.error=error.message;}
 redraw();
}
async function loadKept(){
 try{state.kept=(await host.api('/api/kept-phemas'))?.phemas||[];}catch{state.kept=state.kept||[];}
 redraw();
}

// Recent: a workspace the person moved to, and each page opened since this page started (not those already open).
function noteOpened(){
 if(!signedIn())return;
 const all=host.workspaces()||[];
 if(all!==baseline){
  baseline=all;seen=new WeakMap();
  for(const w of all)for(const b of w.browsers||[])seen.set(b,b.customLayout?.id||null);
  lastWorkspace=host.current()?.id||null;return;
 }
 const w=host.current();
 if(w&&w.id!==lastWorkspace){lastWorkspace=w.id;remember({kind:'workspace',key:w.id,name:String(w.name||'').slice(0,60)||t('Workspace')});}
 const fresh=[];
 for(const each of all)for(const b of each.browsers||[]){
  const id=b.customLayout?.id||null;
  if(seen.has(b)&&seen.get(b)===id)continue;
  seen.set(b,id);if(id)fresh.push(b);
 }
 // Each page by the name the window shows it under: its Phema's own catalog in the window's language.
 const shown=b=>title=>resolveUIMessage([uiBundle(b.customLayout)],currentLocale(),title,translate);
 if(fresh.length)(state.kept?Promise.resolve():loadKept()).then(()=>{for(const b of fresh){const item=openedItem(b,state.kept,shown(b));if(item)remember(item);}});
}
async function remember(item){
 try{const value=await host.api('/api/side-rail/opened',{method:'POST',body:item});state.recent=value.recent||state.recent;state.stars=value.stars||state.stars;redraw();}catch{}
}
/** Pages a group is about to open: they join Recent as the group, not one by one. */
function alreadySeen(browsers){for(const b of browsers)seen.set(b,b.customLayout?.id||null);}

// ---- The panel ------------------------------------------------------------------------------------------------------
function buildPanel(){
 list?.dispose();list=null;listFor='';
 panelLocale=currentLocale();
 panel=el('aside','side-rail');panel.id='side-rail';panel.setAttribute('aria-label',t('Favourites, Recent and My Files'));
 const head=el('div','side-rail-head'),tabs=el('div','side-rail-tabs');tabs.setAttribute('role','tablist');
 for(const section of SECTIONS){
  const tab=el('button','side-rail-tab');tab.type='button';tab.setAttribute('role','tab');tab.dataset.railTab=section;
  tab.innerHTML=`${svg(section)}<span>${esc(t(SECTION_NAMES[section]))}</span>`;
  tab.addEventListener('click',()=>{if(state.view.section===section)return;state.view.section=section;saveView({section});syncPanel();syncNav();});
  tabs.append(tab);
 }
 const save=button('',()=>openSaveGroup(),'button subtle side-rail-save');save.innerHTML=`${svg('save')}<span>${esc(t('Save group'))}</span>`;
 save.title=t('Save open pages as a group');
 const close=button('×',()=>setOpen(false),'icon-button side-rail-close');close.setAttribute('aria-label',t('Close the side rail'));close.title=t('Close the side rail');
 head.append(tabs,save,close);
 const body=el('div','side-rail-body');
 const edge=el('div','side-rail-edge');edge.setAttribute('role','separator');edge.setAttribute('aria-orientation','vertical');edge.tabIndex=0;
 edge.setAttribute('aria-label',t('Drag to resize, or use Left and Right'));edge.title=t('Drag to resize, or use Left and Right');
 edge.addEventListener('pointerdown',startResize);
 edge.addEventListener('keydown',event=>{if(event.key!=='ArrowLeft'&&event.key!=='ArrowRight')return;event.preventDefault();resizeTo(width()+(event.key==='ArrowLeft'?-24:24));});
 panel.append(head,body,edge);
 panel.addEventListener('scroll',event=>{const target=event.target;if(target.classList?.contains('ld-rows'))scrolls.set('.ld-rows',target.scrollTop);else if(target.classList?.contains('ld-detail'))scrolls.set('.ld-detail',target.scrollTop);},true);
 panel.addEventListener('focusin',event=>{focused=event.target;});
}
// A click elsewhere on the page moves focus away from the rail for good.
document.addEventListener('pointerdown',event=>{if(panel&&!panel.contains(event.target))focused=null;},true);
const width=()=>panel?.getBoundingClientRect().width||state.view.width||DEFAULT_WIDTH;
function resizeTo(value){
 const most=Math.max(MIN_WIDTH,Math.round(innerWidth*.7));
 state.view.width=Math.round(Math.min(most,Math.max(MIN_WIDTH,value)));
 if(panel)panel.style.setProperty('--side-rail-width',state.view.width+'px');
 saveView({width:state.view.width});
}
function startResize(event){
 if(event.button!==0)return;event.preventDefault();
 const start=event.clientX,from=width(),edge=event.currentTarget;edge.setPointerCapture?.(event.pointerId);
 const move=e=>resizeTo(from+e.clientX-start);
 const end=()=>{edge.removeEventListener('pointermove',move);edge.removeEventListener('pointerup',end);edge.removeEventListener('pointercancel',end);};
 edge.addEventListener('pointermove',move);edge.addEventListener('pointerup',end);edge.addEventListener('pointercancel',end);
}
function syncNav(){
 document.querySelectorAll('[data-rail-section]').forEach(node=>{const on=state.view.open&&node.dataset.railSection===state.view.section;node.classList.toggle('selected',on);node.setAttribute('aria-pressed',String(on));});
}
function syncPanel(){
 if(!panel)return;
 if(state.view.width)panel.style.setProperty('--side-rail-width',state.view.width+'px');
 panel.querySelectorAll('[data-rail-tab]').forEach(tab=>tab.setAttribute('aria-selected',String(tab.dataset.railTab===state.view.section)));
 drawList();
}
function loadKit(){
 if(!kitLoad){
  if(!document.querySelector('link[data-list-detail-kit]')){const link=document.createElement('link');link.rel='stylesheet';link.href='/kit/list-detail.css';link.dataset.listDetailKit='';document.head.prepend(link);}
  kitLoad=import('/kit/list-detail.mjs').catch(error=>{kitLoad=null;throw error;});
 }
 return kitLoad;
}

// ---- The list and its rows ------------------------------------------------------------------------------------------
function files(){
 return fileRows({kept:state.kept||[],groups:state.groups||[],workspaces:host.workspaces()||[],currentWorkspace:host.current()?.id,stars:state.stars,named:keptName});
}
function rows(section=state.view.section){
 const all=files();
 if(section==='files')return all;
 return listedRows(section==='favourites'?state.stars:state.recent,all,state.stars);
}
const ready=section=>section==='files'?state.groups!==null&&state.kept!==null:!loading||state.groups!==null;
function redraw(){if(list&&listFor===state.view.section&&panel?.isConnected)list.update(rows(),{detail:true});syncNav();}

async function drawList(){
 const section=state.view.section,body=panel?.querySelector('.side-rail-body');if(!body)return;
 if(list&&listFor===section){list.update(rows());choosePending();return;}
 if(listFor===section&&!list)return;  // this list is still being drawn
 list?.dispose();list=null;listFor=section;scrolls.clear();const mine=++drawToken;
 if(!kit){
  body.innerHTML=`<p class="side-rail-note" role="status">${esc(t('Loading… {0} s',0))}</p>`;
  const started=Date.now(),tick=setInterval(()=>{const note=body.querySelector('.side-rail-note');if(note)note.textContent=t('Loading… {0} s',Math.floor((Date.now()-started)/1000));},1000);
  try{kit=await loadKit();}catch{listFor='';body.innerHTML=`<p class="side-rail-note">${esc(t('This Terminal could not load its list. Reload the page.'))}</p>`;return;}
  finally{clearInterval(tick);}
  if(mine!==drawToken)return;
 }
 const name='side-rail-'+section,keptKey='list-detail.'+name;
 const second=section==='recent'
  ?{key:'at',label:t('Opened'),align:'end',sort:'time',value:row=>row.at||null,text:row=>shortWhen(row.at)}
  :{key:'kind',label:t('Kind'),align:'end',value:row=>t(KIND_NAMES[row.kind]||'Page')};
 list=kit.mountListDetail(body,{name,label:t(SECTION_NAMES[section]),locale:currentLocale(),filter:t('Filter'),minList:170,minDetail:200,
  kept:{read:key=>state.view.lists[key]||null,write:(key,value)=>{state.view.lists[key]=value;saveView({lists:{[key]:value}});}},
  columns:[{key:'name',label:t('Name'),value:row=>row.name},second,
   ...(section==='recent'?[{key:'kind',label:t('Kind'),hidden:true,value:row=>t(KIND_NAMES[row.kind]||'Page')}]:[{key:'when',label:t('Changed'),hidden:true,sort:'time',value:row=>row.when||null}])],
  sort:section==='recent'?{key:'at',descending:true}:section==='favourites'?{key:'kind',descending:false}:{key:'name',descending:false},
  shows:section==='recent'?[]:[{id:'',label:t('All'),test:()=>true},{id:'page',label:t('Pages'),test:row=>row.kind==='page'},
   {id:'group',label:t('Groups'),test:row=>row.kind==='group'},{id:'workspace',label:t('Workspaces'),test:row=>row.kind==='workspace'}],
  key:rowKey,state:row=>row.missing?'missing':row.current?'current':row.starred?'starred':'',
  search:row=>[row.name,t(KIND_NAMES[row.kind]||''),...(row.titles||[]),row.description].filter(Boolean).join(' '),
  empty:t({favourites:'Star a page, group or workspace to keep it here.',recent:'Pages, groups and workspaces you open appear here.',files:'Nothing saved yet.'}[section]),
  none:t('Nothing matches.'),waiting:t('Loading… {0} s'),
  detail:(row,pane)=>drawDetail(row,pane)});
 const extra=list.panes.extra;extra.classList.add('side-rail-extra');
 if(state.error)list.note(state.error,true);
 if(ready(section)){list.update(rows());choosePending();}
 else{const stop=list.wait(t('Loading… {0} s'));(loading||Promise.resolve()).finally(()=>{stop();if(listFor===section){list?.update(rows());choosePending();}});}
}
function choosePending(){if(pendingSelect&&list){list.select(pendingSelect);pendingSelect=null;}}
function shortWhen(at){
 if(!at)return '';const age=Date.now()-at;
 if(age<60000)return t('Just now');if(age<3600000)return t('{0} min ago',Math.floor(age/60000));
 if(age<86400000)return t('{0} h ago',Math.floor(age/3600000));
 return when(at).slice(0,10);
}

// ---- The chosen item ------------------------------------------------------------------------------------------------
function drawDetail(row,pane){
 pane.classList.add('side-rail-detail');
 const head=el('div','side-rail-detail-head'),title=el('h3',null,row.name);
 head.append(title,el('small',null,t(KIND_NAMES[row.kind]||'Page')));
 const actions=el('div','side-rail-actions'),status=el('p','side-rail-status');status.setAttribute('role','status');
 const say=(text,error=false)=>{status.textContent=text||'';status.classList.toggle('is-error',!!error);};
 pane.append(head,actions);
 if(row.missing){
  pane.append(el('p','side-rail-gone',t({group:'This group is no longer saved.',workspace:'This workspace is no longer open in this window.'}[row.kind]||'This page is no longer kept.')));
  const remove=button(t('Remove from the list'),()=>forgetItem(row).catch(error=>say(error.message,true)));remove.dataset.railAction='forget';actions.append(remove);
  pane.append(status);return;
 }
 const busy=async(node,work)=>{node.disabled=true;try{await work();}catch(error){say(error.message,true);}finally{node.disabled=false;}};
 if(row.kind==='page'){
  const open=button(t('Open'),()=>busy(open,()=>openPage(row,say)),'button primary');open.dataset.railAction='open';actions.append(open);
 }else if(row.kind==='group'){
  const here=button(t('Open here'),()=>busy(here,()=>openGroup(row,{say})),'button primary');
  const fresh=button(t('Open in a new workspace'),()=>busy(fresh,()=>openGroup(row,{say,newWorkspace:true})));
  here.dataset.railAction='open-here';fresh.dataset.railAction='open-new';actions.append(here,fresh);
 }else{
  const open=button(row.current?t('You are in this workspace'):t('Open'),()=>{host.loadWorkspace(row.key);},'button primary');open.disabled=!!row.current;open.dataset.railAction='open';actions.append(open);
 }
 if(!row.reference||row.opens){
  const starButton=button(row.starred?t('Remove star'):t('Star'),()=>busy(starButton,()=>toggleStar(row)),'button subtle side-rail-star');
  starButton.setAttribute('aria-pressed',String(!!row.starred));starButton.dataset.starred=String(!!row.starred);starButton.dataset.railAction='star';actions.append(starButton);
 }
 if(row.kind==='group'){
  const renameButton=button(t('Rename'),()=>renameGroup(row,head,say)),deleteButton=button(t('Delete'),()=>confirmDelete(row,pane,say),'button subtle danger');
  renameButton.dataset.railAction='rename';deleteButton.dataset.railAction='delete';actions.append(renameButton,deleteButton);
 }
 const fields=pane.appendChild(el('div','side-rail-fields'));
 fields.innerHTML=kit.fieldsMarkup(detailGroups(row),{locale:currentLocale()});
 pane.append(status);
}
function detailGroups(row){
 if(row.kind==='page'){
  if(row.reference)return [{label:t('Page'),fields:[{label:t('Where it opens'),value:row.opens?t('From the library it came from.'):t('This Terminal does not keep this page. It opens from New Data Browser.'),wide:true},{label:t('Opened'),value:when(row.at)}]}];
  const from={bundled:t('Comes with the Terminal'),local:t('A program on this computer'),'app-consultant':t('App Consultant'),block:t('A block an agent kept for you'),edited:t('Saved from Phema Edit')}[row.source?.kind]||'';
  return [{label:t('Page'),fields:[{label:t('Description'),value:row.description,wide:true},{label:t('From'),value:from},{label:t('Kept since'),value:when(row.when)},{label:t('Opened'),value:when(row.at)}]}];
 }
 if(row.kind==='group')return [
  {label:t('Group'),fields:[{label:t('Pages'),value:String(row.pages||0)},{label:t('Link group'),value:row.linkGroup?t(COLOUR_NAMES[row.linkGroup]):t('Each page its own')},
   {label:t('Saved'),value:when(row.savedAt)},{label:t('Changed'),value:when(row.when)},{label:t('Opened'),value:when(row.at)}]},
  {label:t('Pages in this group'),fields:(row.titles||[]).map((title,index)=>({label:String(index+1).padStart(2,'0'),value:titleIn(title,row.titleNames?.[index])}))}];
 return [{label:t('Workspace'),fields:[{label:t('Pages'),value:String(row.pages||0)},{label:t('Changed'),value:when(row.when)},{label:t('Opened'),value:when(row.at)}]}];
}

async function toggleStar(row){
 const value=await host.api('/api/side-rail/'+(row.starred?'unstar':'star'),{method:'POST',body:{kind:row.kind,key:row.key,name:row.name}});
 state.stars=value.stars||[];state.recent=value.recent||state.recent;redraw();
}
async function forgetItem(row){
 const path=state.view.section==='favourites'?'/api/side-rail/unstar':'/api/side-rail/forget';
 const value=await host.api(path,{method:'POST',body:{kind:row.kind,key:row.key,name:row.name}});
 state.stars=value.stars||[];state.recent=value.recent||[];redraw();
}

async function openPage(row,say){
 if(row.opens){say(t('Opening {0}…',row.name));try{await host.openKey(row.key.slice('catalog:'.length));}finally{say('');}return;}
 if(row.reference){host.chooser();host.toast(t('Open {0} from New Data Browser.',row.name));return;}
 say(t('Opening {0}…',row.name));
 const kept=await host.api('/api/kept-phemas/'+encodeURIComponent(row.key));
 await host.openPhema(kept.phema,kept.source?.key||null,kept.settings||null);
 say('');
}

/** Which of these pages fills this workspace now, for the group to keep. */
const shownMaximized=picked=>maximizedPage(picked,{maximized:host.maximized?.()===true,activeId:host.activeId?.()});
/** Reopen a saved group: here, or in a new workspace named after it; its pages keep their places and values, and
 * those linked when saved stay linked, in a colour no other open page uses. A new workspace also opens on the page that
 * filled the workspace when the group was saved; opened here, the pages join this workspace as windows. */
async function openGroup(row,{say,newWorkspace=false}){
 say(t('Opening {0}…',row.name));
 const started=Date.now(),tick=setInterval(()=>say(t('Opening {0}… {1} s',row.name,Math.floor((Date.now()-started)/1000))),1000);
 try{
  const group=await host.api('/api/page-groups/'+encodeURIComponent(row.key));
  const room=MAX_PAGES-(newWorkspace?0:(host.current()?.browsers||[]).length);
  if(group.pages.length>room){say(t('This workspace has room for {0} more pages. Open the group in a new workspace.',Math.max(0,room)),true);return;}
  const used=newWorkspace?[]:(host.current()?.browsers||[]).map(b=>b.linkGroup);
  const browsers=host.hydrate(relink(group.pages,used));
  alreadySeen(browsers);
  await host.addPages(browsers,{workspaceName:newWorkspace?group.name:null,maximized:newWorkspace?group.maximized??null:null});
  remember({kind:'group',key:group.id,name:group.name});
  say('');host.toast(t('Opened {0}.',group.name));
 }finally{clearInterval(tick);}
}
function renameGroup(row,head,say){
 if(head.querySelector('form'))return;
 const form=el('form','side-rail-rename'),input=el('input');input.name='name';input.maxLength=60;input.required=true;input.value=row.name;
 input.setAttribute('aria-label',t('Group name'));
 const cancel=button(t('Cancel'),()=>form.replaceWith(...saved));
 const save=el('button','button primary',t('Save'));save.type='submit';
 form.append(input,save,cancel);
 const saved=[...head.childNodes];head.replaceChildren(form);input.focus();input.select();
 form.addEventListener('submit',async event=>{
  event.preventDefault();save.disabled=true;
  try{await host.api('/api/page-groups/'+encodeURIComponent(row.key),{method:'PUT',body:{name:input.value}});
   await reloadItems();host.toast(t('Renamed to {0}.',input.value.trim()));}
  catch(error){save.disabled=false;say(error.message,true);}
 });
 form.addEventListener('keydown',event=>{if(event.key==='Escape'){event.stopPropagation();head.replaceChildren(...saved);}});
}
function confirmDelete(row,pane,say){
 if(pane.querySelector('.side-rail-confirm'))return;
 const box=el('div','side-rail-confirm');box.setAttribute('role','alertdialog');box.setAttribute('aria-label',t('Delete {0}?',row.name));
 box.append(el('p',null,t('Delete {0}? Its pages stay open; only the saved group goes, and it cannot be undone.',row.name)));
 const yes=button(t('Delete'),async()=>{yes.disabled=true;try{await host.api('/api/page-groups/'+encodeURIComponent(row.key),{method:'DELETE'});await reloadItems();host.toast(t('Deleted {0}.',row.name));}catch(error){yes.disabled=false;say(error.message,true);}},'button danger');
 const no=button(t('Cancel'),()=>box.remove());
 box.append(yes,no);pane.querySelector('.side-rail-actions').after(box);no.focus();
}
async function reloadItems(){
 const [rail]=await Promise.all([host.api('/api/side-rail'),loadGroups()]);
 state.stars=rail?.stars||[];state.recent=rail?.recent||[];redraw();
}

// ---- For AI apps (mcp_access.py side_rail) ---------------------------------------------------------------------------
/** What an approved AI app may do in the side rail, with the same functions a click runs: list a section, star or
 * unstar an item, open one, save open pages as a group and rename a saved group. Forgetting and deleting stay the
 * person's. */
export const sideRailForAI={
 async list(section){
  if(!signedIn())throw new Error('Sign in to this Terminal window first.');
  if(!SECTIONS.includes(section))throw new Error('Name a section: favourites, recent or files.');
  if(loading)await loading;
  if(state.groups===null)await loadGroups();
  if(state.kept===null)await loadKept();
  return {section,items:rows(section).slice(0,50).map(row=>({kind:row.kind,key:row.key,name:row.name,starred:!!row.starred,
   ...(row.pages!=null?{pages:row.pages}:{}),...(row.titles?.length?{titles:row.titles.slice(0,24)}:{}),...(row.current?{current:true}:{}),
   ...(row.missing?{missing:true}:{}),...(row.when?{changed:new Date(row.when).toISOString()}:{}),...(row.at?{opened:new Date(row.at).toISOString()}:{})}))};
 },
 async star(kind,key,starred){
  const row=await findForAI(kind,key);
  if(row.reference&&!row.opens)throw new Error('That page opens from New Data Browser; it cannot be starred here.');
  if(!!row.starred!==!!starred)await toggleStar(row);
  return {kind,key,name:row.name,starred:!!starred};
 },
 async open(kind,key,{newWorkspace=false}={}){
  const row=await findForAI(kind,key),say=()=>{};
  if(row.missing)throw new Error('That item is no longer there.');
  if(row.kind==='group')await openGroup(row,{say,newWorkspace});
  else if(row.kind==='workspace'){if(!row.current)host.loadWorkspace(row.key);}
  else await openPage(row,say);
  return {opened:row.name,kind:row.kind};
 },
 /** Save open pages of this workspace as a group, as Save group does: `pages` (their ids; the starting choice when
  * empty), `name` and `linkGroup` (a link colour, or null for each page its own). */
 async saveGroup({name,pages=[],linkGroup=null}){
  if(!signedIn())throw new Error('Sign in to save groups.');
  const browsers=(host.current()?.browsers||[]).filter(b=>b.customLayout);
  if(!browsers.length)throw new Error('Open a page first, then save it in a group.');
  const wanted=new Set(pages.length?pages:startingChoice(browsers,host.activeId?.()));
  const picked=browsers.filter(b=>wanted.has(b.id));
  if(!picked.length)throw new Error('None of those pages is open in this workspace; show_window lists them.');
  if(picked.length>MAX_PAGES)throw new Error(`A group holds up to ${MAX_PAGES} pages.`);
  if(linkGroup!==null&&!LINK_COLOURS.includes(linkGroup))throw new Error('Choose a link colour: '+LINK_COLOURS.join(', ')+', or none.');
  if(state.groups===null)await loadGroups();
  const clean=String(name||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,60)||freeName(t('{0} group',pageName(picked[0]).slice(0,40)),(state.groups||[]).map(g=>g.name));
  for(const b of picked)b.linkGroup=linkGroup;
  const group=await host.api('/api/page-groups',{method:'POST',body:{name:clean,linkGroup,pages:groupPages(host.snapshot(picked)),maximized:shownMaximized(picked)}});
  host.render();await host.persist();await loadGroups();
  return {saved:group.name,key:group.id,pages:picked.length};
 },
 /** Rename a saved group (`key` as listed), as its Rename button does. */
 async renameGroup(key,name){
  if(!signedIn())throw new Error('Sign in to rename groups.');
  const row=await findForAI('group',key);
  if(row.missing)throw new Error('That item is no longer there.');
  const clean=String(name||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,60);
  if(!clean)throw new Error('Give the group a name.');
  await host.api('/api/page-groups/'+encodeURIComponent(row.key),{method:'PUT',body:{name:clean}});
  await reloadItems();
  return {renamed:clean,key:row.key,was:row.name};
 },
};
async function findForAI(kind,key){
 if(loading)await loading;
 if(state.groups===null)await loadGroups();
 if(state.kept===null)await loadKept();
 const all=[...files(),...listedRows(state.recent,files(),state.stars),...listedRows(state.stars,files(),state.stars)];
 const row=all.find(item=>item.kind===kind&&item.key===key);
 if(!row)throw new Error('No item of that kind and key in the side rail; list a section first.');
 return row;
}

// ---- Save group -----------------------------------------------------------------------------------------------------
/** Put open pages of this workspace into a group and save it: its name, its pages and the link group they share. */
export function openSaveGroup(){
 if(!signedIn()){host.toast(t('Sign in to save groups.'));return;}
 const browsers=(host.current()?.browsers||[]).filter(b=>b.customLayout);
 if(!browsers.length){host.toast(t('Open a page first, then save it in a group.'));return;}
 const activeId=host.activeId?.(),chosen=new Set(startingChoice(browsers,activeId));
 // Saved from Favourites, the group is starred there too and the rail stays on Favourites (#1188).
 const starring=state.view.open&&state.view.section==='favourites';
 const names=(state.groups||[]).map(g=>g.name);
 const dialog=el('dialog','modal side-rail-dialog');dialog.setAttribute('aria-label',t('Save group'));
 const form=el('form','side-rail-save-form');form.method='dialog';
 const top=el('div','side-rail-dialog-top');top.append(el('h2',null,t('Save group')));
 const close=button('×',()=>dialog.close(),'icon-button');close.setAttribute('aria-label',t('Close'));top.append(close);
 const nameLabel=el('label','side-rail-field'),name=el('input');name.name='name';name.maxLength=60;name.required=true;
 const front=browsers.find(b=>b.id===activeId)||browsers[0];
 name.value=freeName(t('{0} group',pageName(front).slice(0,40)),names);
 nameLabel.append(el('span',null,t('Name')),name);
 const colourBox=el('fieldset','side-rail-colours');colourBox.append(el('legend',null,t('Link group')));
 const pick=suggestedColour(browsers.filter(b=>chosen.has(b.id)),host.workspaces?.().flatMap(w=>w.browsers)||browsers,activeId);
 for(const colour of LINK_COLOURS){
  const option=el('label','side-rail-colour');const radio=el('input');radio.type='radio';radio.name='colour';radio.value=colour;radio.checked=colour===pick;
  const dot=el('span','link-dot');dot.dataset.link=colour;option.title=t(COLOUR_NAMES[colour]);
  option.append(radio,dot,el('span','sr-only',t(COLOUR_NAMES[colour])));colourBox.append(option);
 }
 const pagesBox=el('fieldset','side-rail-pages');pagesBox.append(el('legend',null,t('Pages ({0} at most)',MAX_PAGES)));
 // list-detail: none, a checklist of this workspace's open pages to choose from, not a list of items to browse
 browsers.forEach((b,index)=>{
  const row=el('label','side-rail-page');const box=el('input');box.type='checkbox';box.name='page';box.value=b.id;box.checked=chosen.has(b.id);
  const dot=el('span','link-dot');dot.dataset.link=LINK_COLOURS.includes(b.linkGroup)?b.linkGroup:'none';
  const title=el('span','side-rail-page-name',pageName(b));
  row.append(box,el('span','browser-number',String(index+1).padStart(2,'0')),dot,title);
  if(b.ticker)row.append(el('span','symbol-tag',b.ticker));
  pagesBox.append(row);
 });
 const note=el('p','side-rail-dialog-note',t('The pages join this link group now. The group keeps their places, page values and link group.'));
 const error=el('p','side-rail-status is-error');error.setAttribute('role','alert');
 const bottom=el('div','side-rail-dialog-bottom'),cancel=button(t('Cancel'),()=>dialog.close()),save=el('button','button primary',t('Save group'));save.type='submit';
 bottom.append(cancel,save);
 form.append(top,nameLabel,colourBox,pagesBox,note,error,bottom);dialog.append(form);
 document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 dialog.showModal();name.focus();name.select();
 form.addEventListener('submit',async event=>{
  event.preventDefault();error.textContent='';
  const ids=new Set([...form.querySelectorAll('input[name=page]:checked')].map(box=>box.value));
  const picked=browsers.filter(b=>ids.has(b.id)),colour=form.querySelector('input[name=colour]:checked')?.value||null;
  if(!picked.length){error.textContent=t('Choose at least one page.');return;}
  if(picked.length>MAX_PAGES){error.textContent=t('A group holds up to {0} pages.',MAX_PAGES);return;}
  save.disabled=true;save.textContent=t('Saving…');
  try{
   for(const b of picked)b.linkGroup=colour;
   const pages=groupPages(host.snapshot(picked));
   const group=await host.api('/api/page-groups',{method:'POST',body:{name:name.value,linkGroup:colour,pages,maximized:shownMaximized(picked)}});
   host.render();await host.persist();
   dialog.close();
   await loadGroups();
   pendingSelect='group:'+group.id;
   if(starring){
    const value=await host.api('/api/side-rail/star',{method:'POST',body:{kind:'group',key:group.id,name:group.name}});
    state.stars=value.stars||state.stars;state.recent=value.recent||state.recent;redraw();
    if(list&&listFor==='favourites')choosePending();
   }else{
    state.view.open=true;state.view.section='files';saveView({open:true,section:'files'});host.render();
    if(list&&listFor==='files')choosePending();
   }
   host.toast(t('Saved {0}.',group.name));
  }catch(failure){save.disabled=false;save.textContent=t('Save group');error.textContent=failure.message;}
 });
}
