/** Graph View: view and explore graph data, Neo4j Browser style (Alvin, 2026-12-11: "build a Graph View to view and
 * explore graphe data. support multiple data format, neo4j browser style"; plan: docs/plans/graph-view.md).
 *
 * A file the person opens is read and parsed here, in the Terminal's confined frame, and never leaves their computer
 * (graph-formats.mjs). Graphs kept in AssetStorage (the site's, or Local AssetStorage on this computer) are read,
 * expanded and saved through Local Graph, this view's owner, which answers with data requests the person's Terminal
 * runs on their account. The canvas, the model and the layout are phemacast's graph kit; the Table tab is the
 * list-detail kit, and Graph + Table shows both side by side, a choice in either choosing it in the other. The Terminal
 * keeps the label styles and their order, the inspector's and the table's widths, the open tab and the node limits (the
 * view's kept values). Undo takes back the last hide, expand or collapse, one step, as the Neo4j Browser's does.
 *
 * The find box is the one field the view draws itself (Alvin, 2026-12-11, "Allow it (Recommended)"); everything typed
 * there is reachable through the `find` AI action. The style popover uses buttons only.
 */
import {GraphModel,COLORS,SIZES,WIDTHS,ID_CAPTION,TYPE_CAPTION,MAX_SHOWN,WIDE,INITIAL_NODES,EXPAND_LIMIT} from '../../agent_view/kit/graph-model.mjs';
import {mountGraphCanvas} from '../../agent_view/kit/graph-canvas.mjs';
import {parseGraph,base64Bytes,utf8Text,MAX_ELEMENTS,WARNINGS} from '../../agent_view/kit/graph-formats.mjs';
import {savedWork} from '../../agent_view/kit/saved.mjs';
import {mountListDetail,fieldsMarkup,escapeHTML,waitingLine,opaque} from '../../agent_view/kit/list-detail.mjs';
import {wordsFor,fill} from './words.mjs';
import {SAMPLES,SAMPLE_IDS} from './samples.mjs';

export const REFERENCE='graph';
// What the person chose here is kept under KEPT; releases until 2026-12-24 kept it under FIRST_KEPT (kit/saved.mjs).
export const KEPT='graph-view.choices',FIRST_KEPT='graph-view';
const CALL_SECONDS=120;
const INSPECTOR={min:200,max:640,start:300,step:16};
// Graph + Table: the table's width beside the canvas.
const SIDE={min:320,max:1600,start:520,step:24,canvas:240};
// The node limits a person may choose (the Neo4j Browser's "initial node display" and "max neighbours").
export const INITIAL_CHOICES=[100,INITIAL_NODES,500,MAX_SHOWN];
export const EXPAND_CHOICES=[25,50,EXPAND_LIMIT,200];
// One call's input stays well under the frame's 300,000 characters.
const WRITE_BUDGET=240000,WRITE_ITEMS=400;
const OPEN_NODES=1000,OPEN_RELATIONSHIPS=3000;
const FORMAT_NAMES={'neo4j-json':'Neo4j JSON','cypher-json':'Cypher JSON','d3-json':'d3 JSON',graphml:'GraphML',gexf:'GEXF',gml:'GML',dot:'DOT',csv:'CSV'};
const TABS=['graph','both','table','text'],TABLE_TAB='table',PANES=['graph','table','text'];
// The panes each tab shows.
const SHOWS={graph:['graph'],both:['graph','table'],table:['table'],text:['text']};

const lower=value=>String(value??'').toLowerCase();
const plain=value=>{try{return JSON.stringify(value);}catch{return '';}};

export function mountGraphView(root,{bridge,context={}}){
 let locale=context.locale||'',w=wordsFor(locale);
 const state={model:null,name:'',format:'',source:null,warnings:[],fetched:new Set(),tab:'graph',inspector:INSPECTOR.start,side:SIDE.start,
  styles:{labels:{},types:{},order:[]},only:false,before:null,menu:null,styleFor:null,help:false,settings:false,busy:0,keptTimer:null,findTimer:null,
  tableDirty:true,textDirty:true,stores:null,disposed:false,undo:null,limits:{initial:INITIAL_NODES,expand:EXPAND_LIMIT},readMs:null,syncing:false};
 let canvas=null,table=null;
 // The language last asked for and the timer that looks again, the note as last said, and the table's state while it is drawn
 // again (settled: until it stands as before).
 let next=locale,again=null,noted=null,held=null,settled=null;

 root.innerHTML=`<div class="gvw" data-theme="dark">
<header class="gvw-head"><div class="gvw-tools">
<button type="button" data-act="open" data-w="open"></button><button type="button" data-act="add" data-w="add"></button>
<button type="button" data-act="samples" aria-expanded="false" data-w="samples"></button><button type="button" data-act="stored" aria-expanded="false" data-w="stored"></button>
<button type="button" data-act="save" aria-expanded="false" data-w="save"></button>
<input type="search" class="gvw-find" data-find maxlength="300" autocomplete="off" spellcheck="false">
<button type="button" data-act="only" aria-pressed="false" data-w="only"></button>
<button type="button" data-act="undo" disabled data-w="undo"></button>
<button type="button" data-act="settings" aria-expanded="false" data-w="settings"></button>
<button type="button" class="gvw-ghost" data-act="help" aria-expanded="false" data-w="help"></button></div>
<div class="gvw-menu" data-menu hidden></div><div class="gvw-help" data-help hidden></div><div class="gvw-style gvw-settings" data-settings hidden></div>
<div class="gvw-legend" data-legend></div><div class="gvw-style" data-style hidden></div></header>
<nav class="gvw-tabs" role="tablist">${TABS.map(tab=>`<button type="button" role="tab" data-tab="${tab}" data-w="${tab}" aria-selected="${tab==='graph'}"></button>`).join('')}<span class="gvw-status" data-status role="status"></span></nav>
<p class="gvw-note" data-note role="status" hidden></p>
<div class="gvw-body" data-body data-showing="graph">
<div class="gvw-pane" data-pane="graph"><div class="gvw-split" data-split>
<div class="gvw-canvas-box" data-canvas></div>
<div class="gvw-bar" data-bar role="separator" aria-orientation="vertical" tabindex="0"></div>
<aside class="gvw-inspector" data-inspector></aside></div></div>
<div class="gvw-bar gvw-side-bar" data-side-bar role="separator" aria-orientation="vertical" tabindex="0" hidden></div>
<div class="gvw-pane" data-pane="table" hidden></div>
<div class="gvw-pane" data-pane="text" hidden><pre class="gvw-text" data-text></pre></div>
<div class="gvw-empty" data-empty hidden></div>
</div></div>`;
 const $=selector=>root.querySelector(selector);
 const frame=$('.gvw'),findBox=$('[data-find]'),menu=$('[data-menu]'),helpBox=$('[data-help]'),legend=$('[data-legend]'),styleBox=$('[data-style]');
 const statusLine=$('[data-status]'),noteLine=$('[data-note]'),split=$('[data-split]'),canvasBox=$('[data-canvas]'),bar=$('[data-bar]');
 const inspector=$('[data-inspector]'),tablePane=$('[data-pane=table]'),textBox=$('[data-text]'),emptyBox=$('[data-empty]');
 const body=$('[data-body]'),sideBar=$('[data-side-bar]'),settingsBox=$('[data-settings]'),undoButton=$('[data-act=undo]');
 const panes=Object.fromEntries(PANES.map(pane=>[pane,$(`[data-pane=${pane}]`)])),tabButtons=Object.fromEntries(TABS.map(tab=>[tab,$(`[data-tab=${tab}]`)]));
 const onlyButton=$('[data-act=only]');

 // ---- words, theme, kept values ------------------------------------------------------------------------------------
 function applyWords(){
  for(const node of root.querySelectorAll('[data-w]'))node.textContent=w[node.getAttribute('data-w')]||'';
  findBox.placeholder=w.find;findBox.setAttribute('aria-label',w.findLabel);
  bar.setAttribute('aria-label',w.resize);bar.title=w.resize;sideBar.setAttribute('aria-label',w.resize);sideBar.title=w.resize;
  helpBox.innerHTML=`<p>${w.helpText.map(escapeHTML).join('</p><p>')}</p>`;
  drawUndo();
 }
 function setContext(value={}){
  if(value.theme)frame.setAttribute('data-theme',value.theme==='light'?'light':'dark');
  if(value.locale!==undefined){next=value.locale||'';if(again===null)follow();}
 }
 // The table's filter or menu typed in, until its value is committed (Enter) or the person leaves it (blur: text put back as
 // it was gives no change). The find box is never drawn again, so it holds nothing up.
 let typed=null;
 const typing=()=>{try{return !!typed&&typed.isConnected;}catch{return false;}};
 const left=()=>{const was=typed;typed=null;try{was?.removeEventListener?.('blur',left);}catch{}};
 const enter=event=>{if(typed===event.target)return;left();typed=event.target;typed?.addEventListener?.('blur',left);};
 for(const [type,run] of Object.entries({input:enter,change:left}))tablePane.addEventListener(type,run);
 /** The words in the Terminal's language, once no answer is waited for and the table isn't being typed in. */
 function follow(){
  again=null;if(state.disposed)return;
  if(wordsFor(next)===w){locale=next;return;}
  if(state.busy||typing()){again=setTimeout(follow,1000);return;}
  const sample=state.source?.kind==='sample'?state.source.id:null,was=w.sampleNames[sample];
  locale=next;w=wordsFor(locale);
  // A sample's name is the view's own word; a file added to it is named after it.
  if(was&&state.name.startsWith(was)){state.name=w.sampleNames[sample]+state.name.slice(was.length);canvasBox.querySelector('[data-graph]')?.setAttribute('aria-label',state.name);}
  applyWords();redrawAll();
 }
 const plain=value=>!!value&&typeof value==='object'&&!Array.isArray(value);
 const saved=savedWork(typeof bridge?.kept?.read==='function'&&typeof bridge.kept.write==='function'?bridge.kept:null,{name:KEPT,first:FIRST_KEPT,check:plain,
  join:(own,before)=>({...before,...own,styles:{labels:{...before.styles?.labels,...own.styles?.labels},types:{...before.styles?.types,...own.styles?.types},
   order:own.styles?.order?.length?own.styles.order:before.styles?.order||[]}}),adopt:adoptKept});
 // Every change writes all of them, so they are read first: one made before that, or while they can't be read, never
 // replaces the others.
 function keep(){
  if(state.disposed)return;clearTimeout(state.keptTimer);
  state.keptTimer=setTimeout(()=>saved.keep(()=>({styles:state.styles,inspector:state.inspector,side:state.side,tab:state.tab,limits:state.limits})),400);
 }
 // What the person changed before the kept ones came stays as they set it.
 let began=null;const untouched=name=>JSON.stringify(state[name])===began[name];
 function adoptKept(value){
   if(state.disposed)return;
   if(value.styles&&typeof value.styles==='object'){
    const order=state.styles.order?.length||!Array.isArray(value.styles.order)?state.styles.order||[]:value.styles.order.filter(label=>typeof label==='string').slice(0,50);
    state.styles={labels:{...(value.styles.labels||{}),...state.styles.labels},types:{...(value.styles.types||{}),...state.styles.types},order};
    if(state.model){state.model.styles=state.styles;canvas?.sync();drawLegend();}
   }
   if(value.limits&&typeof value.limits==='object'&&untouched('limits')){
    if(INITIAL_CHOICES.includes(value.limits.initial))state.limits.initial=value.limits.initial;
    if(EXPAND_CHOICES.includes(value.limits.expand))state.limits.expand=value.limits.expand;
    drawSettings();
   }
   if(Number.isFinite(value.inspector)&&untouched('inspector'))setInspector(value.inspector,false);
   if(Number.isFinite(value.side)&&untouched('side'))setSide(value.side,false);
   if(TABS.includes(value.tab)&&state.tab==='graph')showTab(value.tab,false);
 }

 // ---- notes and waiting --------------------------------------------------------------------------------------------
 /** The note under the tabs: its text, or how it is said (said again in another language). `from`: the step that said
 * it, when the next such step takes it back (a collapse's note). */
 function note(text,error=false,from=''){
  noted={text,error,from};const words=typeof text==='function'?text():text;
  noteLine.textContent=String(words||'');noteLine.hidden=!words;noteLine.classList.toggle('gvw-error',!!error);
 }
 /** An error in the view's own words, which `said` says in the language of the moment. */
 const trouble=(key,...args)=>Object.assign(Error(fill(w[key],...args)),{told:[key,args]});
 // A file the kit can't read is said in the window's language when the words have its code (English reads the kit's own).
 const WIDE_ALL=new RegExp(WIDE.source,'gu');
 const said=error=>error?.told?fill(w[error.told[0]],...error.told[1]):error?.code&&w.formatErrors?.[error.code]?fill(w.formatErrors[error.code],...(error.args||[])):String(error?.message||error||'');
 const warned=text=>{const code=Object.keys(WARNINGS).find(key=>WARNINGS[key]===text);return code&&w.formatWarnings?.[code]?fill(w.formatWarnings[code],MAX_ELEMENTS.toLocaleString(locale||undefined)):text;};
 /** A waiting line with its seconds where the answer goes; returns stop(). Another language waits for it (busy). */
 function waiting(node,label){
  const line=waitingLine(node,label,locale);line.node.classList.add('gvw-wait');state.busy+=1;let counted=true;
  return ()=>{if(counted){counted=false;state.busy-=1;}line.stop();};
 }
 function run(fn,raise=false){
  return Promise.resolve().then(async()=>{try{return await fn();}catch(error){note(()=>said(error),true);if(raise)throw error;}});
 }
 const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));

 // ---- calls to Local Graph (one at a time, each with a time limit) --------------------------------------------------
 const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'g'+Date.now().toString(36)+Math.floor(Math.random()*1e9).toString(36);}};
 function limited(promise,seconds){
  // The frame's timers wait at most 30 s each, so a longer limit waits in steps.
  return new Promise((resolve,reject)=>{
   let left=seconds*1000,timer=null,done=false;
   const step=()=>{if(done)return;if(left<=0){done=true;reject(trouble('noComponent'));return;}const wait=Math.min(left,25000);left-=wait;timer=setTimeout(step,wait);};
   step();promise.then(value=>{done=true;clearTimeout(timer);resolve(value);},error=>{done=true;clearTimeout(timer);reject(error);});
  });
 }
 let chain=Promise.resolve();
 function call(operation,parameters={}){
  const next=chain.then(async()=>{
   if(!bridge?.invoke)throw trouble('noComponent');
   const reply=await limited(Promise.resolve(bridge.invoke({compositionReference:REFERENCE,sourceMode:'parameters',
    input:{operation,parameters,request_key:requestKey()}})),CALL_SECONDS);
   if(reply?.error)throw Error(String(reply.error));
   if(!reply||!('response' in reply))throw trouble('noComponent');
   return reply.response;
  });
  chain=next.catch(()=>{});return next;
 }

 // ---- opening a graph ----------------------------------------------------------------------------------------------
 async function readFile(){
  if(typeof bridge?.pickGraphFile==='function'){
   const picked=await bridge.pickGraphFile();
   if(!picked)return null;
   const began=Date.now(),stop=waiting(emptyOrCanvas(),fill(w.readingPart,'{0}',1,picked.parts));
   try{
    const chunks=[];let size=0;
    for(let part=0;part<picked.parts;part+=1){
     const piece=await bridge.readDocument(picked.file,part);
     const bytes=base64Bytes(piece.content_base64);chunks.push(bytes);size+=bytes.length;
    }
    const all=new Uint8Array(size);let at=0;for(const chunk of chunks){all.set(chunk,at);at+=chunk.length;}
    return {name:picked.name,text:utf8Text(all),ms:Date.now()-began};
   }finally{stop();try{Promise.resolve(bridge.dropDocument?.(picked.file)).catch(()=>{});}catch{}}
  }
  if(typeof bridge?.pickTextFile==='function'){note(()=>w.noPicker);return await bridge.pickTextFile();}
  throw trouble('noPicker');
 }
 const emptyOrCanvas=()=>state.model?canvasBox:emptyBox;
 /** Parse after the waiting line has drawn: the parse itself runs at once. */
 async function parsed(file){
  const stop=waiting(emptyOrCanvas(),w.reading);
  try{
   await pause(30);
   const began=Date.now(),result=parseGraph(file.text,{name:file.name});
   // How long the graph took to read: its parts, then the parse (the Neo4j Browser's timing line).
   result.ms=(Number(file.ms)||0)+Date.now()-began;
   return result;
  }finally{stop();}
 }
 function openFile(add){
  return run(async()=>{
   const file=await readFile();if(!file)return;
   const result=await parsed(file);
   if(add&&state.model){
    const added=state.model.add(result.graph);
    state.model.show(added.slice(0,Math.max(0,MAX_SHOWN-state.model.shown.size)));
    state.name=state.name+' + '+file.name;state.warnings.push(...result.warnings);state.readMs=result.ms;forget();
    if(state.source?.kind==='store')state.source={kind:'file'};
    // What was added is laid out with the rest, and the view fits it all again once the layout settles.
    canvas.sync({fitAfter:true});changed({layout:false,legend:true});
    note(()=>fill(w.opened,file.name,FORMAT_NAMES[result.format]||result.format)+warningText(result.warnings));
    return;
   }
   useGraph(result.graph,{name:file.name,format:result.format,source:{kind:'file'},warnings:result.warnings,ms:result.ms});
  });
 }
 function openSample(id){
  const make=SAMPLES[id];if(!make)throw trouble('noMatches',id);
  const began=Date.now(),graph=make();
  useGraph(graph,{name:w.sampleNames[id]||id,format:'sample',source:{kind:'sample',id},warnings:[],ms:Date.now()-began});
  return {opened:w.sampleNames[id]||id};
 }
 function warningText(warnings){return warnings?.length?' '+fill(w.warnings,warnings.length)+': '+warnings.slice(0,3).map(warned).join(' '):'';}
 function useGraph(graph,{name,format,source,warnings,complete=true,total=null,ms=null}){
  canvas?.dispose();canvas=null;table?.dispose();table=null;held=null;
  state.model=new GraphModel(graph,{styles:state.styles});state.styles=state.model.styles;
  state.name=name;state.format=format;state.source=source;state.warnings=warnings||[];state.before=null;state.styleFor=null;
  state.readMs=Number.isFinite(ms)?ms:null;forget();
  state.fetched=new Set(complete?state.model.nodes.keys():[]);
  state.model.showInitial(state.limits.initial);
  if(findBox.value.trim())state.model.find(findBox.value,{only:false});
  emptyBox.hidden=true;showPanes();
  canvas=mountGraphCanvas(canvasBox,{model:state.model,label:name,zoomIn:'+',zoomOut:'−',fit:'⤢',
   onSelect:()=>{drawInspector();chooseRow();},
   onToggle:id=>run(()=>toggle(id)),onChange:()=>drawInspector()});
  canvas.sync({fitAfter:true});
  changed({legend:true});
  const shown=state.model.counts();
  if(total&&total>shown.nodes)note(()=>fill(w.partly,shown.nodes,total));
  else if(shown.nodes>shown.shownNodes)note(()=>fill(w.tooBig,shown.nodes,shown.shownNodes)+warningText(state.warnings));
  else if(format==='sample')note('');
  else if(source?.kind==='store')note(()=>fill(w.openedStore,name,source.storeName||''));
  else note(()=>fill(w.opened,name,FORMAT_NAMES[format]||format)+warningText(state.warnings));
 }

 // ---- what changed: the canvas, the legend, the status, the inspector, the other tabs -------------------------------
 function changed({layout=true,legend:legendToo=false}={}){
  if(!state.model)return;
  if(layout&&canvas)canvas.sync();
  if(legendToo)drawLegend();
  drawStatus();drawInspector();
  state.tableDirty=true;state.textDirty=true;
  drawTabs();
 }
 function redrawAll(){
  drawStatus();drawLegend();drawInspector();drawEmpty();drawUndo();if(state.menu)drawMenu();if(state.styleFor)drawStyle();drawSettings();
  if(noted)note(noted.text,noted.error,noted.from);
  state.tableDirty=true;state.textDirty=true;
  // The next table, drawn now or when its tab opens, starts as this one stands.
  if(table){held={...table.state(),rows:table.panes.rows.scrollTop,detail:table.panes.detail.scrollTop};table.dispose();table=null;}
  drawTabs();
 }
 /** The Table and Text tabs drawn again when shown (the Table also in Graph + Table). */
 function drawTabs(){if(SHOWS[state.tab].includes(TABLE_TAB))drawTable();else if(state.tab==='text')drawText();}
 /** A time as the status line says it: milliseconds under a second, else seconds. */
 const took=ms=>ms<1?w.underMs:ms<1000?fill(w.ms,Math.max(0,Math.round(ms)).toLocaleString(locale||undefined)):fill(w.seconds,(ms/1000).toLocaleString(locale||undefined,{maximumFractionDigits:1}));
 function drawStatus(){
  const model=state.model;
  if(!model){statusLine.textContent='';return;}
  const c=model.counts();
  let text=c.nodes>c.shownNodes?fill(w.counts,c.shownNodes,c.nodes,c.shownRelationships):fill(w.countsAll,c.nodes,c.shownRelationships);
  if(model.matches)text+=' · '+(model.matches.nodes.size||model.matches.relationships.size?fill(w.matches,model.matches.nodes.size,model.matches.relationships.size):fill(w.noMatches,model.query));
  if(state.readMs!=null)text+=' · '+fill(w.readIn,took(state.readMs));
  statusLine.textContent=(state.name?state.name+' · ':'')+text;
 }
 function drawEmpty(){
  if(state.model){emptyBox.hidden=true;return;}
  for(const pane of PANES)panes[pane].hidden=true;
  sideBar.hidden=true;
  emptyBox.hidden=false;
  emptyBox.innerHTML=`<p class="gvw-empty-title">${escapeHTML(w.empty)}</p><div class="gvw-empty-tools"><button type="button" data-act="open">${escapeHTML(w.open)}</button>${SAMPLE_IDS.map(id=>`<button type="button" data-sample="${id}">${escapeHTML(w.sampleNames[id])}</button>`).join('')}</div><p class="gvw-muted">${escapeHTML(w.emptyHint)}</p>`;
 }

 // ---- expanding and collapsing --------------------------------------------------------------------------------------
 async function toggle(id){
  const model=state.model;if(!model||!model.nodes.has(id))return;
  if(model.isExpanded(id))return collapse(id);
  return expand(id);
 }
 function collapse(id){
  const model=state.model,name=model.caption(model.nodes.get(id));
  remember(()=>fill(w.collapseWhat,name));
  const kept=[],hidden=model.collapse(id,kept);changed();
  // A collapse that leaves some of what its expand showed says which stayed and why, so a count that doesn't change
  // isn't taken for a collapse that did nothing.
  const stayed=kept.map(item=>({name:model.caption(model.nodes.get(item.id)),why:item.why}));
  if(stayed.length)note(()=>collapseNote(name,hidden.length,stayed),false,'collapse');else if(noted?.from==='collapse')note('');
  return {collapsed:name,hidden:hidden.length,kept:stayed};
 }
 /** Why a collapse left nodes shown, in the language of the moment: names grouped by what holds them. */
 function collapseNote(name,hidden,stayed){
  const names=list=>list.length>3?fill(w.andMore,list.slice(0,3).join(w.nameJoin),list.length-3):list.join(w.nameJoin);
  const reasons=['linked','pinned','chosen','expanded'].map(why=>stayed.filter(item=>item.why===why).map(item=>item.name)).map((list,at)=>list.length?fill(w.kept[at],names(list)):'').filter(Boolean);
  return hidden?fill(w.collapsedSome,name,hidden,reasons.join(w.reasonJoin)):fill(w.collapsedNone,name,reasons.join(w.reasonJoin));
 }
 async function expand(id){
  const model=state.model;
  if(state.source?.kind==='store'&&!state.fetched.has(id)){
   const name=model.caption(model.nodes.get(id)),stop=waiting(canvasBox,fill(w.expanding,name,'{0}'));
   try{
    const found=await call('graph_expand',{agent:state.source.agent,asset_id:state.source.asset,node:id});
    if(state.model!==model)return {expanded:name,added:0};
    model.add({nodes:found.nodes||[],relationships:found.relationships||[]});state.fetched.add(id);
   }finally{stop();}
  }
  const name=model.caption(model.nodes.get(id));remember(()=>fill(w.expandWhat,name));
  const added=model.expand(id,state.limits.expand);changed({legend:true});if(noted?.from==='collapse')note('');
  return {expanded:name,added:added.length};
 }

 // ---- undo: one step back after a hide, expand or collapse ---------------------------------------------------------
 /** `what`: how the step is said, in the language of the moment. */
 function remember(what,extra={}){if(!state.model)return;state.undo={snapshot:state.model.snapshot(),what,...extra};drawUndo();}
 function forget(){state.undo=null;drawUndo();}
 function drawUndo(){
  undoButton.disabled=!state.undo;
  const title=state.undo?fill(w.undoWhat,state.undo.what()):w.undoNone;
  // The title says what Undo takes back; the button's name stays Undo.
  undoButton.title=title;
 }
 function undo(){
  const step=state.undo,model=state.model;if(!step||!model)return null;
  state.undo=null;model.restore(step.snapshot);
  if(step.limits){state.limits={...step.limits};keep();drawSettings();}
  changed();drawUndo();if(noted?.from==='collapse')note('');
  return {undone:step.what()};
 }

 // ---- the inspector --------------------------------------------------------------------------------------------------
 function chip(kind,name){
  const style=kind==='label'?state.model.labelStyle(name):state.model.typeStyle(name);
  const colour=style.color==null?'':' gv-c'+style.color;
  return `<span class="gv-chip gvw-tag${colour}">${kind==='label'?'<span class="gv-chip-dot"></span>':'<span class="gv-chip-line"></span>'}<span class="gv-chip-name">${escapeHTML(name)}</span></span>`;
 }
 function propertyFields(properties){
  return Object.entries(properties).map(([key,value])=>({label:key,value,wide:typeof value==='string'&&value.length>60}));
 }
 function detailMarkup(selected,{buttons=true}={}){
  const model=state.model;
  if(!model||!selected)return `<p class="gvw-muted gvw-hint">${escapeHTML(w.chooseHint)}</p>`;
  if(selected.kind==='node'){
   const node=model.nodes.get(selected.id);if(!node)return '';
   const expanded=model.isExpanded(node.id),pinned=model.pinned.has(node.id),hidden=model.hiddenNeighbours(node.id),links=model.hiddenLinks(node.id);
   const unknown=state.source?.kind==='store'&&!state.fetched.has(node.id);
   const actions=buttons?`<div class="gvw-actions"><button type="button" data-node-act="${expanded?'collapse':'expand'}"${!expanded&&!unknown&&!hidden&&!links?' disabled':''}>${escapeHTML(expanded?w.collapse:w.expand)}</button><button type="button" data-node-act="${pinned?'unpin':'pin'}">${escapeHTML(pinned?w.unpin:w.pin)}</button><button type="button" data-node-act="center">${escapeHTML(w.focus)}</button><button type="button" data-node-act="hide">${escapeHTML(w.hide)}</button></div>`:'';
   const properties=propertyFields(node.properties);
   const identity=[...(opaque(node.id)?[]:[{label:w.id,value:node.id}]),{label:w.degree,value:model.degree(node.id)},...(unknown?[]:[{label:w.hidden,value:hidden}]),
    ...(links?[{label:w.hiddenLinks,value:links}]:[])];
   return `<div class="gvw-detail-head"><span class="gvw-kind">${escapeHTML(w.node)}</span><strong class="gvw-caption">${escapeHTML(model.caption(node))}</strong></div>
<div class="gvw-tags">${node.labels.map(label=>chip('label',label)).join('')}</div>${actions}
${properties.length?fieldsMarkup([{label:w.properties,fields:properties}],{locale}):`<p class="gvw-muted">${escapeHTML(w.noProperties)}</p>`}
${fieldsMarkup([{label:w.identity,fields:identity}],{locale})}`;
  }
  const r=model.relationships.get(selected.id);if(!r)return '';
  const from=model.nodes.get(r.source),to=model.nodes.get(r.target),properties=propertyFields(r.properties);
  const actions=buttons?`<div class="gvw-actions"><button type="button" data-rel-act="hide">${escapeHTML(w.hide)}</button></div>`:'';
  return `<div class="gvw-detail-head"><span class="gvw-kind">${escapeHTML(w.relationship)}</span>${chip('type',r.type)}</div>${actions}
<div class="gvw-ends"><button type="button" data-pick-node="${escapeHTML(r.source)}" title="${escapeHTML(w.from)}">${escapeHTML(model.caption(from))}</button><span>${model.directed?'→':'—'}</span><button type="button" data-pick-node="${escapeHTML(r.target)}" title="${escapeHTML(w.to)}">${escapeHTML(model.caption(to))}</button></div>
${properties.length?fieldsMarkup([{label:w.properties,fields:properties}],{locale}):`<p class="gvw-muted">${escapeHTML(w.noProperties)}</p>`}
${opaque(r.id)?'':fieldsMarkup([{label:w.identity,fields:[{label:w.id,value:r.id}]}],{locale})}`;
 }
 function drawInspector(){
  if(!state.model){inspector.innerHTML='';return;}
  inspector.innerHTML=detailMarkup(state.model.selected);
 }
 function nodeAction(kind,id){
  const model=state.model;if(!model?.nodes.has(id))return;
  if(kind==='expand')return run(()=>expand(id));
  if(kind==='collapse'){collapse(id);return;}
  if(kind==='pin'||kind==='unpin'){canvas.pin(id,kind==='pin');drawInspector();return;}
  if(kind==='center'){canvas.center(id);return;}
  if(kind==='hide'){const name=model.caption(model.nodes.get(id));remember(()=>fill(w.hideWhat,name));model.hide(id);changed();if(noted?.from==='collapse')note('');}
 }
 function hideRelationship(id){
  const model=state.model,r=model?.relationships.get(id);if(!r||!model.isShown('relationship',id))return;
  const name=model.relationshipName(r);remember(()=>fill(w.hideWhat,name));
  model.hideRelationship(id);changed();
 }
 function chooseNode(id){if(!state.model?.nodes.has(id))return;if(!state.model.shown.has(id)){state.model.show([id]);canvas.sync();}state.model.select('node',id);canvas.draw();drawInspector();chooseRow();canvas.center(id);}
 /** The canvas's choice chosen in the table too (Graph + Table, or for when the Table is opened). */
 function chooseRow(){
  if(!table||!state.model?.selected)return;
  state.syncing=true;try{table.select(keyOf(state.model.selected));}finally{state.syncing=false;}
 }

 // ---- the inspector's bar ---------------------------------------------------------------------------------------------
 function setInspector(width,save=true){
  const total=Number(split.clientWidth)||0,most=total>0?Math.max(INSPECTOR.min,total-240-6):INSPECTOR.max;
  state.inspector=Math.round(Math.max(INSPECTOR.min,Math.min(INSPECTOR.max,most,Number(width)||INSPECTOR.start)));
  split.style.setProperty('--gvw-inspector',state.inspector+'px');bar.setAttribute('aria-valuenow',String(state.inspector));
  if(save)keep();
 }
 let drag=null;
 bar.addEventListener('pointerdown',event=>{drag={rect:split.getBoundingClientRect()};frame.classList.add('gvw-dragging');});
 split.addEventListener('pointermove',event=>{if(!drag)return;setInspector(drag.rect.left+drag.rect.width-event.clientX,false);});
 const endDrag=()=>{if(!drag)return;drag=null;frame.classList.remove('gvw-dragging');keep();};
 split.addEventListener('pointerup',endDrag);split.addEventListener('pointerleave',endDrag);split.addEventListener('pointercancel',endDrag);
 bar.addEventListener('keydown',event=>{
  if(event.key==='ArrowLeft')setInspector(state.inspector+INSPECTOR.step);
  else if(event.key==='ArrowRight')setInspector(state.inspector-INSPECTOR.step);
 });

 // ---- Graph + Table: the bar between the canvas and the table --------------------------------------------------------
 /** The table's width as the person chose it. The grid keeps the canvas at least SIDE.canvas wide, so a narrow window
 * shows the table narrower without changing the choice, and a wider one gives it back (walk of 2026-12-12). */
 function setSide(width,save=true){
  state.side=Math.round(Math.max(SIDE.min,Math.min(SIDE.max,Number(width)||SIDE.start)));
  body.style.setProperty('--gvw-side',state.side+'px');sideBar.setAttribute('aria-valuenow',String(state.side));
  if(save)keep();
 }
 /** The table's width as drawn now: the keys move the bar from where it is. */
 const sideShown=()=>Number(tablePane.clientWidth)||state.side;
 let sideDrag=null;
 sideBar.addEventListener('pointerdown',()=>{sideDrag={rect:body.getBoundingClientRect()};frame.classList.add('gvw-dragging');});
 body.addEventListener('pointermove',event=>{if(!sideDrag)return;const {left,width}=sideDrag.rect;setSide(Math.min(width-SIDE.canvas-6,left+width-event.clientX),false);});
 const endSide=()=>{if(!sideDrag)return;sideDrag=null;frame.classList.remove('gvw-dragging');keep();};
 body.addEventListener('pointerup',endSide);body.addEventListener('pointerleave',endSide);body.addEventListener('pointercancel',endSide);
 sideBar.addEventListener('keydown',event=>{
  if(event.key==='ArrowLeft')setSide(Math.min(sideShown()+SIDE.step,(Number(body.clientWidth)||Infinity)-SIDE.canvas-6));
  else if(event.key==='ArrowRight')setSide(sideShown()-SIDE.step);
 });

 // ---- the legend and the style popover -------------------------------------------------------------------------------
 function drawLegend(){
  const model=state.model;
  if(!model){legend.innerHTML='';return;}
  const open=state.styleFor;
  const labels=model.labelCounts().map(({label,count})=>{
   const style=model.labelStyle(label),expanded=open?.kind==='label'&&open.name===label;
   return `<button type="button" class="gv-chip gv-c${style.color}" data-style-kind="label" data-style-name="${escapeHTML(label)}" aria-expanded="${expanded}" title="${escapeHTML(fill(w.style,label))}"><span class="gv-chip-dot"></span><span class="gv-chip-name">${escapeHTML(label)}</span><span class="gv-chip-count">${count}</span></button>`;
  });
  const types=model.typeCounts().map(({type,count})=>{
   const style=model.typeStyle(type),expanded=open?.kind==='type'&&open.name===type;
   return `<button type="button" class="gv-chip${style.color==null?'':' gv-c'+style.color}" data-style-kind="type" data-style-name="${escapeHTML(type)}" aria-expanded="${expanded}" title="${escapeHTML(fill(w.style,type))}"><span class="gv-chip-line"></span><span class="gv-chip-name">${escapeHTML(type)}</span><span class="gv-chip-count">${count}</span></button>`;
  });
  legend.innerHTML=labels.join('')+(labels.length&&types.length?'<span class="gvw-gap"></span>':'')+types.join('');
 }
 function drawStyle(){
  const model=state.model,open=state.styleFor;
  if(!model||!open){styleBox.hidden=true;styleBox.innerHTML='';return;}
  const style=open.kind==='label'?model.labelStyle(open.name):model.typeStyle(open.name);
  const keys=model.propertyKeys(open.kind,open.name).slice(0,30);
  const swatches=Array.from({length:COLORS},(_,index)=>`<button type="button" class="gv-swatch gv-c${index}" data-set="color" data-value="${index}" aria-pressed="${style.color===index}" aria-label="${escapeHTML(w.color)} ${index+1}"></button>`).join('');
  const sizes=open.kind==='label'?Object.keys(SIZES).map(size=>`<button type="button" data-set="size" data-value="${size}" aria-pressed="${style.size===size}">${size}</button>`).join('')
   :Object.keys(WIDTHS).map(size=>`<button type="button" data-set="width" data-value="${size}" aria-pressed="${style.width===size}">${size}</button>`).join('');
  const base=open.kind==='label'?[[ID_CAPTION,w.idCaption]]:[[TYPE_CAPTION,w.typeCaption]];
  // A node with several labels is drawn by one of them: this one first, when chosen (the Neo4j Browser's label order).
  const first=open.kind==='label'&&model.sharesNodes(open.name)
   ?`<div class="gvw-style-row"><span class="gvw-muted">${escapeHTML(w.several)}</span><div class="gvw-choices"><button type="button" data-set="first" data-value="${!style.first}" aria-pressed="${style.first}">${escapeHTML(w.drawFirst)}</button></div></div>`:'';
  const captions=[...base,...keys.map(key=>[key,key])].map(([key,text])=>`<button type="button" data-set="caption" data-value="${escapeHTML(key)}" aria-pressed="${style.caption===key}">${escapeHTML(text)}</button>`).join('');
  styleBox.hidden=false;
  styleBox.innerHTML=`<div class="gvw-style-head"><strong>${escapeHTML(fill(w.style,open.name))}</strong><button type="button" data-style-done>${escapeHTML(w.done)}</button></div>
<div class="gvw-style-row"><span class="gvw-muted">${escapeHTML(w.color)}</span><div class="gvw-swatches">${swatches}</div></div>
<div class="gvw-style-row"><span class="gvw-muted">${escapeHTML(open.kind==='label'?w.size:w.width)}</span><div class="gvw-choices">${sizes}</div></div>
<div class="gvw-style-row"><span class="gvw-muted">${escapeHTML(w.captionKey)}</span><div class="gvw-choices">${captions}</div></div>${first}`;
 }
 function setStyle(kind,name,change){
  const model=state.model;
  const before=model.setStyle(kind,name,change);state.styles=model.styles;keep();
  if(canvas){
   // A new size, or another label drawn first, changes the nodes' room in the layout.
   if(change.size!==undefined||change.first!==undefined)canvas.sync();else canvas.draw();
  }
  drawLegend();drawStyle();drawInspector();state.tableDirty=true;state.textDirty=true;
  drawTabs();
  return before;
 }

 // ---- the view's settings: how many nodes show at first and per expand ------------------------------------------------
 function drawSettings(){
  settingsBox.hidden=!state.settings;$('[data-act=settings]').setAttribute('aria-expanded',String(state.settings));
  if(!state.settings){settingsBox.innerHTML='';return;}
  const choices=(field,values)=>values.map(value=>`<button type="button" data-limit="${field}" data-value="${value}" aria-pressed="${state.limits[field]===value}">${escapeHTML(value.toLocaleString(locale||undefined))}</button>`).join('');
  settingsBox.innerHTML=`<div class="gvw-style-head"><strong>${escapeHTML(w.settingsTitle)}</strong><button type="button" data-settings-done>${escapeHTML(w.done)}</button></div>
<div class="gvw-style-row"><span class="gvw-muted">${escapeHTML(w.initialLimit)}</span><div class="gvw-choices">${choices('initial',INITIAL_CHOICES)}</div></div>
<div class="gvw-style-row"><span class="gvw-muted">${escapeHTML(w.expandLimit)}</span><div class="gvw-choices">${choices('expand',EXPAND_CHOICES)}</div></div>`;
 }
 /** Change the limits; a new first limit shows the open graph afresh with it, which Undo takes back. Returns the
 * limits before. */
 function setLimits(change){
  const before={...state.limits};
  if(change.expand!==undefined&&EXPAND_CHOICES.includes(Number(change.expand)))state.limits.expand=Number(change.expand);
  const initial=Number(change.initial);
  if(change.initial!==undefined&&INITIAL_CHOICES.includes(initial)&&initial!==before.initial){
   state.limits.initial=initial;
   const model=state.model;
   if(model){
    remember(()=>fill(w.limitWhat,initial.toLocaleString(locale||undefined)),{limits:before});
    model.showInitial(initial);state.before=null;
    const query=findBox.value;
    if(String(query).trim()){if(state.only)state.before={shown:new Set(model.shown),expanded:new Map(model.expanded)};model.find(query,{only:state.only});}
    canvas.sync({fitAfter:true});changed({layout:false});
   }
  }
  keep();drawSettings();
  return before;
 }

 // ---- menus: samples, stored graphs, saving ----------------------------------------------------------------------------
 function openMenu(kind){
  state.menu=state.menu===kind?null:kind;
  for(const name of ['samples','stored','save'])$(`[data-act=${name}]`).setAttribute('aria-expanded',String(state.menu===name));
  if(!state.menu){menu.hidden=true;menu.innerHTML='';return;}
  drawMenu();
  if(kind!=='samples')run(()=>loadStores(kind));
 }
 function placeOf(store){return store.local?w.thisComputer:w.site;}
 function drawMenu(){
  menu.hidden=false;
  if(state.menu==='samples'){
   menu.innerHTML=`<div class="gvw-menu-group">${SAMPLE_IDS.map(id=>`<button type="button" class="gvw-pick" data-sample="${id}">${escapeHTML(w.sampleNames[id])}</button>`).join('')}</div>`;
   return;
  }
  const stores=state.stores;
  const title=state.menu==='save'?w.saveWhere:w.storedTitle;
  if(!stores){menu.innerHTML=`<p class="gvw-menu-title">${escapeHTML(title)}</p><div data-menu-wait></div>`;return;}
  if(!stores.length){menu.innerHTML=`<p class="gvw-menu-title">${escapeHTML(title)}</p><p class="gvw-muted">${escapeHTML(w.noStores)}</p>`;return;}
  // One picker in two layers (AGENTS.md "Pickers choose the place first"): a heading for each place and its store.
  const groups=stores.map((store,index)=>{
   const head=`<h4 class="gvw-menu-head">${escapeHTML(placeOf(store)+' · '+store.name)}</h4>`;
   if(store.error)return head+`<p class="gvw-error">${escapeHTML(fill(w.storeFailed,store.name,store.error))}</p>`;
   if(state.menu==='save')return head+`<button type="button" class="gvw-pick" data-save-store="${index}">${escapeHTML(store.name)}</button>`;
   if(!store.assets?.length)return head+`<p class="gvw-muted">${escapeHTML(fill(w.storedNone,store.name))}</p>`;
   return head+store.assets.map((asset,at)=>`<button type="button" class="gvw-pick" data-open-store="${index}" data-open-asset="${at}"><span>${escapeHTML(asset.name)}</span><span class="gvw-muted">${escapeHTML(fill(w.countsAll,asset.nodes??0,asset.relationships??0))}</span></button>`).join('');
  });
  menu.innerHTML=`<p class="gvw-menu-title">${escapeHTML(title)}</p>${state.menu==='save'&&state.model?`<p class="gvw-muted">${escapeHTML(fill(w.saveNote,state.name))}</p>`:''}<div class="gvw-menu-group">${groups.join('')}</div>`;
 }
 async function loadStores(kind){
  state.stores=null;drawMenu();
  const stop=waiting($('[data-menu-wait]')||menu,w.storedLoading);
  try{
   const found=await call('graph_places',{assets:kind==='stored'});
   state.stores=Array.isArray(found?.stores)?found.stores:[];
  }catch(error){state.stores=[];note(()=>said(error),true);}
  finally{stop();}
  if(state.menu===kind)drawMenu();
  return state.stores;
 }
 async function openStored(store,asset){
  openMenu(null);
  const holder=emptyOrCanvas(),stop=waiting(holder,fill(w.opening,asset.name,'{0}')),began=Date.now();
  const nodes=[],relationships=[];let nodeOffset=0,edgeOffset=0,complete=true;
  try{
   while(nodeOffset!==null||edgeOffset!==null){
    const page=await call('graph_open',{agent:store.agent,asset_id:asset.asset_id,node_offset:nodeOffset,edge_offset:edgeOffset,
     edges:nodeOffset===null||nodes.length>=OPEN_NODES});
    nodes.push(...(page.nodes||[]));relationships.push(...(page.relationships||[]));
    // At most the first OPEN_NODES nodes and OPEN_RELATIONSHIPS relationships; double-clicking reads the rest's neighbours.
    if(nodes.length>OPEN_NODES){nodes.length=OPEN_NODES;complete=false;}
    if(relationships.length>OPEN_RELATIONSHIPS){relationships.length=OPEN_RELATIONSHIPS;complete=false;}
    nodeOffset=nodes.length>=OPEN_NODES?null:page.next_nodes??null;
    edgeOffset=relationships.length>=OPEN_RELATIONSHIPS?null:page.next_relationships??null;
    if((page.next_nodes!=null&&nodeOffset===null)||(page.next_relationships!=null&&edgeOffset===null))complete=false;
   }
  }finally{stop();}
  useGraph({directed:true,nodes,relationships},{name:asset.name,format:'store',complete,total:asset.nodes||null,ms:Date.now()-began,
   source:{kind:'store',agent:store.agent,asset:asset.asset_id,storeName:store.name}});
  return {opened:asset.name,nodes:nodes.length,relationships:relationships.length,complete};
 }
 async function saveTo(store){
  const model=state.model;if(!model)throw trouble('nothingToSave');
  openMenu(null);
  const name=String(state.name||w.title).slice(0,120);
  let done=0;const total=model.nodes.size+model.relationships.size;
  const holder=canvasBox;let stop=waiting(holder,fill(w.saving,store.name,'{0}',0));
  try{
   const created=await call('graph_save',{agent:store.agent,name});
   const write=async(kind,items)=>{
    for(const chunk of chunks(items)){
     await call('graph_write',{agent:store.agent,asset_id:created.asset_id,[kind]:chunk});
     done+=chunk.length;stop();stop=waiting(holder,fill(w.saving,store.name,'{0}',Math.floor(done*100/Math.max(1,total))));
    }
   };
   await write('nodes',[...model.nodes.values()].map(node=>({id:node.id,labels:node.labels,properties:node.properties})));
   await write('relationships',[...model.relationships.values()].map(r=>({id:r.id,type:r.type,source:r.source,target:r.target,properties:r.properties})));
   const saved={saved:name,store:store.name,nodes:model.nodes.size,relationships:model.relationships.size};
   note(()=>fill(w.saved,saved.saved,saved.store,saved.nodes,saved.relationships));
   return saved;
  }finally{stop();}
 }
 /** Items in calls each well under the frame's limit. */
 function chunks(items){
  const out=[];let chunk=[],size=0;
  for(const item of items){
   const length=plain(item).length+1;
   if(chunk.length&&(size+length>WRITE_BUDGET||chunk.length>=WRITE_ITEMS)){out.push(chunk);chunk=[];size=0;}
   chunk.push(item);size+=length;
  }
  if(chunk.length)out.push(chunk);
  return out;
 }

 // ---- tabs: Table (list and detail) and Text ------------------------------------------------------------------------
 const keyOf=selected=>(selected.kind==='node'?'n:':'r:')+selected.id;
 const tableActions={};
 function showTab(tab,save=true){
  if(!TABS.includes(tab))throw Error(tab);
  const was=state.tab;state.tab=tab;
  for(const name of TABS)tabButtons[name].setAttribute('aria-selected',String(name===tab));
  showPanes();
  if(SHOWS[tab].includes(TABLE_TAB))drawTable();else if(tab==='text')drawText();
  // The canvas is narrower beside the table and wider without it: the graph is fitted to its new width.
  if(SHOWS[tab].includes('graph')&&canvas){if(was!==tab&&(was==='both'||tab==='both'))canvas.fit();else canvas.draw();chooseRow();}
  if(save)keep();
 }
 /** The panes the open tab shows; Graph + Table also its bar. */
 function showPanes(){
  body.setAttribute('data-showing',state.tab);
  for(const pane of PANES)panes[pane].hidden=!state.model||!SHOWS[state.tab].includes(pane);
  sideBar.hidden=!state.model||state.tab!=='both';
  if(state.tab==='both')setSide(state.side,false);
 }
 function rowChosen(row){
  state.model.select(row.kind,row.id);drawInspector();
  // Graph + Table: a row chosen in the table is chosen on the canvas, and a node outside the view brought into it.
  if(state.tab==='both'&&canvas&&!state.syncing){if(row.kind==='node')canvas.reveal(row.id);else canvas.draw();}
 }
 function drawTable(){
  if(!state.model)return;
  const rows=state.model.rows();
  if(!table){
   // Drawn again for another language: the table starts from the earlier one's state, and tells the graph no choice of its own.
   const kept=bridge?.kept,from=held,was=from&&Promise.resolve(from);held=null;settled=was;
   const keeps=from?{read:()=>was,...(kept?.write?{write:(key,value)=>kept.write(key,value)}:{})}:kept;
   table=mountListDetail(tablePane,{name:'graph-items',label:w.table,locale,kept:keeps,sort:from?.sort,start:from,minList:220,minDetail:260,key:row=>row.key,
    // The filter looks in each row's properties too (a value such as a role, as well as the caption and labels).
    search:row=>[row.name,row.what,row.kind,row.text].join(' '),
    columns:[{key:'name',label:w.caption},{key:'what',label:w.what,width:'minmax(0,40%)'},{key:'kind',label:w.kind,hidden:true},{key:'degree',label:w.degree,hidden:true,sort:'number'}],
    itemName:row=>row.name,shows:[{id:'all',label:w.nodes+' + '+w.relationships},{id:'node',label:w.nodes,test:row=>row.kind==='node'},{id:'relationship',label:w.relationships,test:row=>row.kind==='relationship'}],
    rows,detail:(row,pane)=>{pane.innerHTML=detailMarkup({kind:row.kind,id:row.id},{buttons:false});},
    onSelect:row=>{if(row&&!settled)rowChosen(row);}});
   // The kit's find and open, which the view's own find_rows and open_rows reach after showing this tab.
   table.handleActions({handle:(name,fn)=>{tableActions[name]=fn;}},{find:'find_rows',open:'open_rows'});
   // Once the kit has read that state: the graph's own choice, which the filter may hide or the canvas have changed since,
   // and the places read.
   const mine=table;
   if(from)settled=was.then(()=>{
    if(table!==mine)return;settled=null;
    const key=state.model.selected?keyOf(state.model.selected):null;
    if(key!==null&&mine.selectedKey()!==key)chooseRow();
    if(mine.selectedKey()===from.selected){mine.panes.rows.scrollTop=from.rows;mine.panes.detail.scrollTop=from.detail;}
    else if(key===null&&mine.selected())rowChosen(mine.selected());
   });
  }else if(state.tableDirty)table.update(rows);
  state.tableDirty=false;
 }
 function drawText(){
  if(!state.model||!state.textDirty)return;
  const text=state.model.textTable({headers:[w.kind,w.what,w.caption,w.properties],kinds:{node:w.node,relationship:w.relationship}});
  // Each wide character (Chinese, Japanese, Korean) is drawn exactly two columns wide, so the table lines up in any font.
  textBox.innerHTML=escapeHTML(text.length>290000?text.slice(0,290000)+'\n…':text).replace(WIDE_ALL,ch=>'<span class="gvw-w2">'+ch+'</span>');
  state.textDirty=false;
 }

 // ---- find -----------------------------------------------------------------------------------------------------------
 function applyFind(text=findBox.value,only=state.only){
  const model=state.model;if(!model)return null;
  if(only&&String(text).trim()&&!state.before)state.before={shown:new Set(model.shown),expanded:new Map(model.expanded)};
  // Only matches shows another set of nodes, and ending it shows the earlier one: either way the last step's undo goes.
  if((only&&String(text).trim())||state.before)forget();
  model.find(text,{only});
  if(!model.onlyMatches&&state.before){model.shown=state.before.shown;model.expanded=state.before.expanded;state.before=null;}
  changed();
  return model.matches;
 }
 function setOnly(on){state.only=!!on;onlyButton.setAttribute('aria-pressed',String(state.only));}

 // ---- events ---------------------------------------------------------------------------------------------------------
 root.addEventListener('click',event=>{
  const target=event.target;if(!target)return;
  const act=target.closest('[data-act]');
  if(act){
   const kind=act.getAttribute('data-act');
   if(kind==='open'||kind==='add'){openMenu(null);openFile(kind==='add'&&!!state.model);}
   else if(kind==='samples'||kind==='stored')openMenu(kind);
   else if(kind==='save'){if(!state.model)note(()=>w.nothingToSave,true);else openMenu('save');}
   else if(kind==='only'){setOnly(!state.only);applyFind();}
   else if(kind==='undo')undo();
   else if(kind==='settings'){state.settings=!state.settings;drawSettings();}
   else if(kind==='help'){state.help=!state.help;helpBox.hidden=!state.help;act.setAttribute('aria-expanded',String(state.help));}
   return;
  }
  const sample=target.closest('[data-sample]');
  if(sample){openMenu(null);run(()=>openSample(sample.getAttribute('data-sample')));return;}
  const tab=target.closest('[data-tab]');
  if(tab){showTab(tab.getAttribute('data-tab'));return;}
  const chipButton=target.closest('[data-style-kind]');
  if(chipButton){
   const next={kind:chipButton.getAttribute('data-style-kind'),name:chipButton.getAttribute('data-style-name')};
   state.styleFor=state.styleFor&&state.styleFor.kind===next.kind&&state.styleFor.name===next.name?null:next;
   drawLegend();drawStyle();return;
  }
  if(target.closest('[data-style-done]')){state.styleFor=null;drawLegend();drawStyle();return;}
  if(target.closest('[data-settings-done]')){state.settings=false;drawSettings();return;}
  const limit=target.closest('[data-limit]');
  if(limit){setLimits({[limit.getAttribute('data-limit')]:Number(limit.getAttribute('data-value'))});return;}
  const set=target.closest('[data-set]');
  if(set&&state.styleFor){
   const field=set.getAttribute('data-set'),raw=set.getAttribute('data-value');
   setStyle(state.styleFor.kind,state.styleFor.name,{[field]:field==='color'?Number(raw):field==='first'?raw==='true':raw});return;
  }
  const nodeAct=target.closest('[data-node-act]');
  if(nodeAct&&state.model?.selected?.kind==='node'){nodeAction(nodeAct.getAttribute('data-node-act'),state.model.selected.id);return;}
  const relAct=target.closest('[data-rel-act]');
  if(relAct&&state.model?.selected?.kind==='relationship'){hideRelationship(state.model.selected.id);return;}
  const pick=target.closest('[data-pick-node]');
  if(pick){chooseNode(pick.getAttribute('data-pick-node'));return;}
  const stored=target.closest('[data-open-asset]');
  if(stored&&state.stores){
   const store=state.stores[Number(stored.getAttribute('data-open-store'))],asset=store?.assets?.[Number(stored.getAttribute('data-open-asset'))];
   if(asset)run(()=>openStored(store,asset));return;
  }
  const saving=target.closest('[data-save-store]');
  if(saving&&state.stores){const store=state.stores[Number(saving.getAttribute('data-save-store'))];if(store)run(()=>saveTo(store));}
 });
 findBox.addEventListener('input',()=>{clearTimeout(state.findTimer);state.findTimer=setTimeout(()=>applyFind(),250);});
 findBox.addEventListener('keydown',event=>{
  if(event.key==='Enter'){clearTimeout(state.findTimer);applyFind();}
  else if(event.key==='Escape'){findBox.value='';clearTimeout(state.findTimer);applyFind('');}
 });

 // ---- AI actions (release.py AI_ACTIONS): each runs what the click runs ------------------------------------------------
 const need=()=>{if(!state.model)throw Error(w.empty);return state.model;};
 const nodeNamed=(name,label)=>{const node=need().findNode(name,label);if(!node)throw Error(fill(w.noMatches,name));return node;};
 const tableAct=async(name,input)=>{need();if(!SHOWS[state.tab].includes(TABLE_TAB))showTab(TABLE_TAB);await settled;return tableActions[name](input);};
 const actions={
  describe:()=>({open:!!state.model,name:state.name,format:FORMAT_NAMES[state.format]||state.format||'',
   source:state.source?.kind||'',store:state.source?.storeName||'',tab:state.tab,warnings:state.warnings.slice(0,10),
   readMs:state.readMs,limits:{...state.limits},undo:state.undo?.what()||null,
   ...(state.model?state.model.describe({limit:60}):{}),view:canvas?.viewState()||null}),
  open_sample:input=>openSample(String(input?.sample||'')),
  find:input=>{
   need();const query=String(input?.query??'').slice(0,300);findBox.value=query;
   if(typeof input?.only==='boolean')setOnly(input.only);
   const found=applyFind(query,state.only),model=state.model;
   // `only` is the Only matches mode, as its button shows it: it stays on for the next find, also while the find is empty.
   return {query,only:state.only,nodes:found?found.nodes.size:0,relationships:found?found.relationships.size:0,
    first:found?[...found.nodes].slice(0,30).map(id=>model.caption(model.nodes.get(id))):[]};
  },
  select:input=>{
   const model=need(),name=String(input?.name||'').trim();
   if(input?.kind==='relationship'){
    const r=[...model.relationships.values()].find(item=>lower(model.relationshipName(item))===lower(name))
     ||[...model.relationships.values()].find(item=>lower(model.relationshipName(item)).includes(lower(name)));
    if(!r)throw Error(fill(w.noMatches,name));
    if(!model.shown.has(r.source)||!model.shown.has(r.target)){model.show([r.source,r.target]);canvas.sync();}
    model.select('relationship',r.id);canvas.draw();drawInspector();return {selected:model.relationshipName(r)};
   }
   const node=nodeNamed(name,input?.label);chooseNode(node.id);
   return {selected:model.caption(node),labels:node.labels};
  },
  expand:async input=>{const node=nodeNamed(String(input?.node||''),input?.label);if(!state.model.shown.has(node.id)){state.model.show([node.id]);}return expand(node.id);},
  collapse:input=>{need();const node=nodeNamed(String(input?.node||''),input?.label);return collapse(node.id);},
  set_style:input=>{
   const model=need(),kind=input?.type?'type':'label',name=String(input?.type||input?.label||'');
   const known=kind==='type'?model.typeOrder:model.labelOrder,found=known.find(item=>lower(item)===lower(name));
   if(!found)throw Error(fill(w.noMatches,name));
   const change={};
   if(input.color===null)change.color=null;else if(input.color!==undefined)change.color=Number(input.color);
   if(input.size!==undefined&&kind==='label')change.size=input.size;
   if(input.width!==undefined&&kind==='type')change.width=input.width;
   if(typeof input.first==='boolean'&&kind==='label')change.first=input.first;
   if(input.caption!==undefined){
    const caption=String(input.caption);
    const allowed=[kind==='label'?ID_CAPTION:TYPE_CAPTION,...model.propertyKeys(kind,found)];
    if(!allowed.includes(caption))throw Error(fill(w.noMatches,caption));
    change.caption=caption;
   }
   const before=setStyle(kind,found,change);
   // The window's Undo sets the earlier values of what changed, through this same action (ai-commands.js viewUndo).
   const back=Object.fromEntries(Object.keys(change).map(key=>[key,before[key]]));
   return {[kind]:found,before,after:kind==='type'?model.typeStyle(found):model.labelStyle(found),
    undo:{action:'set_style',input:{[kind]:found,...back}}};
  },
  set_limits:input=>{
   const before=setLimits({...(input?.initial!==undefined?{initial:input.initial}:{}),...(input?.expand!==undefined?{expand:input.expand}:{})});
   const back=Object.fromEntries(['initial','expand'].filter(key=>input?.[key]!==undefined).map(key=>[key,before[key]]));
   return {before,after:{...state.limits},undo:{action:'set_limits',input:back}};
  },
  show_tab:input=>{showTab(String(input?.tab||''));return {tab:state.tab};},
  fit:()=>{need();showTab('graph');canvas.fit();return {fitted:true};},
  // The Table tab's list (the list-detail kit): shown first, as a person would open it.
  find_rows:input=>tableAct('find_rows',input),
  open_rows:input=>tableAct('open_rows',input),
 };

 // ---- start ----------------------------------------------------------------------------------------------------------
 applyWords();setContext(context);setInspector(INSPECTOR.start,false);drawEmpty();
 began=Object.fromEntries(['limits','inspector','side'].map(name=>[name,JSON.stringify(state[name])]));saved.open();
 return {actions,setContext,showTab,openSample,state,
  dispose(){state.disposed=true;clearTimeout(again);clearTimeout(state.keptTimer);clearTimeout(state.findTimer);canvas?.dispose();table?.dispose();}};
}

// ---- the page ---------------------------------------------------------------------------------------------------------
const bridge=globalThis.phemacastAgentView;
if(bridge){
 const root=document.querySelector('#graph-view');
 try{
  const view=mountGraphView(root,{bridge,context:bridge.context||{}});
  globalThis.graphView=view;
  for(const [name,fn] of Object.entries(view.actions))try{bridge.actions?.handle?.(name,fn);}catch{}
 }catch(error){const status=document.createElement('p');status.setAttribute('role','alert');status.textContent=error.message;root.replaceChildren(status);}
 // A theme or language change in the Terminal reaches the open view without reloading it.
 document.addEventListener('phemacast:context',event=>globalThis.graphView?.setContext?.(event.detail||{}));
}
