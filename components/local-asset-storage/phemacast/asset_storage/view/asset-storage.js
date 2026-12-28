/* Asset Storage: what an AssetStorage keeps (files, media, tables, vector sets, graphs) and, for whoever manages it,
   where it keeps each kind (its stores). It talks to the AssetStorage that serves it through one reference,
   `asset-console`. Both lists are phemacast's list-detail kit, which the release puts before this script: the assets
   beside the chosen asset's detail, and the stores beside the chosen store's detail. A row shows two fields, an asset's
   name with when it changed under it, a store's name with its state; the detail groups every field, and a JSON file's
   content reads as fields, its original text behind a button (Alvin, 2026-11-28: "the list should display 1 or 2 most
   important fields only ... no json should be displayed to user unless original format is necessary"). The view draws
   no input fields of its own; the kit's filter and sort are the only things typed or chosen outside buttons. When the
   Terminal's language changes, the open page is told again in it with what it already holds (retell, at the end). */
(()=>{
'use strict';
const bridge=globalThis.phemacastAgentView;
const root=document.querySelector('#asset-storage');
if(!bridge||!root)return;
const kit=globalThis.phemacastListDetail;
if(!kit||typeof kit.mountListDetail!=='function'){root.textContent=String(bridge.context?.locale||'').startsWith('zh')?'這個檢視版本缺少清單元件。':'This view release lacks its list-detail kit.';return;}
const REF='asset-console',PAGE=500,MOST=1000,ROWS=50;
const KINDS=['files','media','database','vectors','graph'];
const KIND_NAME={files:'Files',media:'Media',database:'Tables',vectors:'Vectors',graph:'Graphs'};
const ZH={'Asset Storage':'資產儲存','Assets':'資產','Stores':'儲存空間','Refresh':'重新整理','How to Use':'使用說明','All':'全部',
 'Files':'檔案','Media':'媒體','Tables':'資料表','Vectors':'向量','Graphs':'圖','Loading… {0} s':'載入中… {0} 秒','Name':'名稱','Kind':'類型',
 'Size':'大小','Updated':'更新','Search assets':'搜尋資產','Search stores':'搜尋儲存空間','No assets here yet.':'這裡還沒有資產。',
 'No assets match.':'沒有符合的資產。','Type':'格式','Store':'儲存空間','Revision':'版本','Visibility':'可見度','Tags':'標籤',
 'Description':'說明','Delete':'刪除','Confirm delete':'確認刪除','Cancel':'取消','Deleted':'已刪除','private':'私人',
 'owner':'同一擁有者','site':'整個站台','Rows':'列','of':'／','Previous':'上一頁','Next':'下一頁','Search in':'搜尋欄位',
 'No rows match.':'沒有符合的列。','Find similar':'尋找相似','Back to the list':'回到清單','Score':'相似度','Nodes':'節點','Edges':'邊',
 'Path from here':'從這裡找路徑','Path to here':'找到這裡的路徑','No path within 4 steps.':'4 步內沒有路徑。','Path':'路徑',
 'Properties':'屬性','Keeps':'保存','Kept in':'存放於','Where':'位置','State':'狀態','Default':'預設','Make default':'設為預設',
 'Remove':'移除','Confirm remove':'確認移除','ready':'可用','unavailable':'無法使用','Add a store':'新增儲存空間','Add store':'新增儲存空間',
 'Choose what it keeps.':'選擇要保存的類型。','Choose where it is kept.':'選擇存放方式。','Choose the folder.':'選擇資料夾。',
 'Choose the connection.':'選擇連線。','Make it the default':'設為預設','Built-in':'內建','This picture cannot be shown here.':'這張圖片無法在此顯示。',
 'The rest of this file is not shown.':'檔案其餘部分未顯示。','No preview for this type.':'此類型沒有預覽。','Columns':'欄位',
 'Dimensions':'維度','items':'項','AssetStorage returned no result.':'AssetStorage 沒有回傳結果。','The view closed.':'檢視已關閉。',
 'Data folder':'資料資料夾','Only the owner of this AssetStorage sees its stores.':'只有這個 AssetStorage 的擁有者可以看到它的儲存空間。',
 'used of':'已使用，上限','assets':'個資產','Store limit':'儲存上限','keeps free':'保留可用空間','Store added':'已新增儲存空間',
 'Store removed':'已移除儲存空間','Saved':'已儲存','Connection':'連線','Assets in it':'資產數','Showing the newest':'僅顯示最新的',
 'Search the rows':'搜尋列','Search':'搜尋','Clear':'清除','Yes':'是','No':'否','About':'概要','History':'紀錄',
 'Description and tags':'說明與標籤','Structure':'結構','Contents':'內容','Metric':'距離','Origin':'來源','Built-in store':'內建儲存空間',
 'File store':'檔案系統',
 'This file is too large to show as fields.':'這個檔案太大，無法以欄位顯示。','Show the original':'顯示原始內容','Hide the original':'隱藏原始內容'};
const SAID_ZH={'No such asset.':'找不到這個資產。','Only the owner deletes an asset.':'只有擁有者可以刪除資產。',
 'This store holds assets; delete them first.':'這個儲存空間仍有資產，請先刪除它們。','A built-in store stays.':'內建的儲存空間無法移除。',
 'Another store has that name.':'已有同名的儲存空間。',"Only this AssetStorage's owner changes its stores.":'只有這個 AssetStorage 的擁有者可以變更儲存空間。',
 'This would go over your storage quota.':'這會超過您的儲存配額。','The asset store is full.':'資產儲存空間已滿。',
 'The disk is too full to keep this asset.':'磁碟空間不足，無法保存。'};
// A JSON file's common keys, named in Chinese when its content reads as fields: JSON Schema's
// keywords and the fields Phemas and components often carry. Any other key reads as the file names it.
const FIELD_ZH=Object.assign(Object.create(null),{type:'類型',properties:'屬性',required:'必填',items:'項目',additionalProperties:'其他屬性',uniqueItems:'項目不可重複',
 minLength:'最短長度',maxLength:'最長長度',minimum:'最小值',maximum:'最大值',exclusiveMinimum:'下限（不含）',exclusiveMaximum:'上限（不含）',
 minItems:'最少項目數',maxItems:'最多項目數',enum:'可選的值',const:'固定值',default:'預設值',description:'說明',title:'標題',format:'格式',
 pattern:'格式規則',$schema:'結構描述',schema:'結構描述',oneOf:'其中之一',anyOf:'任一',allOf:'全部符合',$ref:'參照',examples:'範例',
 id:'識別碼',name:'名稱',version:'版本',kind:'種類',label:'標籤',value:'值',values:'值',address:'位址',inputSchema:'輸入結構',
 outputSchema:'輸出結構',panelSources:'面板來源',parameters:'參數',params:'參數',layout:'版面',children:'子項目',columns:'欄位',
 rows:'列',source:'來源',target:'目標',owner:'擁有者',created_at:'建立時間',createdAt:'建立時間',updated_at:'更新時間',updatedAt:'更新時間',
 references:'參照',extensions:'擴充',design:'設計',position:'位置',renderer:'繪製器',settings:'設定',status:'狀態',url:'網址',path:'路徑',
 capabilities:'功能',permissions:'權限',messages:'訊息',locale:'語言',media:'媒體',data:'資料'});
const HELP={en:['Assets: filter by name, kind, type, store or tag, sort by a column, and choose an asset; its details and contents show beside it. Drag the bar between them to resize.',
  'Tables: click a column to sort and pick a column to search in. Vectors: Find similar lists the nearest ones. Graphs: open a node to see its neighbors, and find a path between two nodes.',
  'Stores: where each kind is kept, on which backend. Add a store, make it the default of its kind, or remove an empty one.'],
 zh:['資產：可依名稱、類型、格式、儲存空間或標籤篩選，點欄位排序，選取資產後在旁邊顯示詳細資料與內容。拖曳中間的分隔線可調整寬度。',
  '資料表：點選欄位排序，並可選擇要搜尋的欄位。向量：「尋找相似」列出最接近的項目。圖：開啟節點可看到相鄰節點，並可找出兩個節點之間的路徑。',
  '儲存空間：每一類資產存放的位置與方式。可新增儲存空間、設為該類的預設，或移除空的儲存空間。']};
const context=bridge.context||{};
let locale=String(context.locale||'en'),disposed=false,images=[];
const zh=()=>/^zh/i.test(locale);
const t=s=>(zh()&&ZH[s])||s;
const say=m=>(zh()&&SAID_ZH[m])||m;
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined&&text!==null)n.textContent=String(text);return n;};
const btn=(label,cls,fn)=>{const b=el('button',cls,t(label));b.type='button';if(fn)b.onclick=fn;return b;};
const bytes=n=>{n=Number(n)||0;const units=['B','KB','MB','GB','TB'];let i=0;while(n>=1024&&i<units.length-1){n/=1024;i++;}return (i?n.toFixed(n<10?1:0):String(n))+' '+units[i];};
// Times read in the Terminal's display zone and format (the kit's clock, from phemacastAgentView.context): the confined
// frame's own Date may not know the zone, and its toLocaleString ignores the locale (Alvin, 2026-11-29: "the time
// displayed are UTC? make sure it display system timezone").
const when=s=>s?kit.timeText(s,{locale}):'';
// A value in a table cell or beside a vector, read as words: a list's items, a record's first fields (never JSON).
const show=v=>{
 if(v===null||v===undefined||v==='')return '—';
 if(Array.isArray(v))return v.map(item=>item!==null&&typeof item==='object'?'…':String(item)).join(', ').slice(0,200);
 if(typeof v==='object')return Object.entries(v).slice(0,4).map(([k,item])=>kit.humanize(k)+': '+(item!==null&&typeof item==='object'?'…':String(item))).join(' · ').slice(0,200);
 return String(v);
};
const state={tab:'assets',overview:null,detail:null,confirm:null,help:false,adding:false,
 table:{offset:0,order:null,desc:false,result:null},vectors:{offset:0,like:null,result:null},
 graph:{mode:'nodes',offset:0,node:null,from:null,result:null,path:null},add:{kind:null,backend:null,place:null,default:false}};

// ---- the frame ----------------------------------------------------------------------------------------------------
const bar=el('header','as-bar'),title=el('h2','as-title'),usage=el('span','as-usage'),tabs=el('nav','as-tabs');
const assetsTab=btn('Assets','as-tab',()=>setTab('assets')),storesTab=btn('Stores','as-tab',()=>setTab('stores'));
const refresh=btn('Refresh','as-ghost',()=>run(async()=>{
 await reload();
}));
const helpButton=btn('How to Use','as-ghost',()=>{state.help=!state.help;drawHelp();});
const status=el('p','as-status'),help=el('section','as-help');status.setAttribute('role','status');
const assetsBox=el('section','as-pane'),storesBox=el('section','as-pane'),storesNote=el('p','as-empty');
tabs.append(assetsTab,storesTab);bar.append(title,usage,tabs,el('span','as-spacer'),refresh,helpButton);
root.replaceChildren(bar,status,help,assetsBox,storesBox);
let noted=['',false];
const note=(text,error=false)=>{noted=[text,error];status.textContent=text?t(say(String(text))):'';status.className='as-status'+(error?' as-error':'');};

// Every call shows that it is waiting, with the seconds counted, where its answer goes.
function waiting(place){
 if(!place)return ()=>{};
 const line=kit.waitingLine(place,t('Loading… {0} s'),locale);
 return ()=>line.stop();
}
const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'r'+Date.now().toString(36)+Math.floor(Math.random()*1e12).toString(36);}};
async function call(operation,parameters={},place=null){
 const stop=place?(place.replaceChildren(),waiting(place)):()=>{};
 try{
  const reply=await bridge.invoke({compositionReference:REF,sourceMode:'parameters',input:{operation,parameters,request_key:requestKey()}});
  if(reply?.error)throw Error(String(reply.error));
  if(!reply?.response)throw Error('AssetStorage returned no result.');
  return reply.response;
 }finally{stop();}
}
// One change at a time: a click while another runs waits for it. An AI app's action gets the error back.
let queue=Promise.resolve(),asking=0;
// Counted while it runs: the page is not told in another language meanwhile (follow).
const counted=promise=>{asking++;const done=()=>{asking--;};promise.then(done,done);return promise;};
function run(fn,raise=false){
 const next=queue.then(async()=>{if(disposed)throw Error('The view closed.');note('');try{return await fn();}catch(error){note(error.message,true);if(raise)throw error;}});
 queue=next.catch(()=>{});return counted(next);
}
// A built-in store is named after what it keeps, in the page's language; one a person added keeps the name it was given
// (AssetStorage names the built-in ones in English: Files, Media, Database, Vectors, Graph).
const storeTitle=s=>s.builtin&&zh()&&KIND_NAME[s.kind]?t(KIND_NAME[s.kind]):s.name;
const storeName=id=>{const found=(state.overview?.stores||[]).find(s=>s.id===id);return found?storeTitle(found):id;};
// A backend's name in the page's language (a product's own name, such as SQLite, reads alike).
const backendName=name=>t(String(name||''));
const sizeText=a=>a.items!==undefined?a.items+' '+t('items')+' · '+bytes(a.size):bytes(a.size);

// ---- the assets: list and detail -------------------------------------------------------------------------------------
// The open asset's contents box while it is on the page: drawAsset sets it, and the kit's cleanup clears it before it
// clears the detail. A click in the contents (a pager, a sort, Find similar, a node) waits behind any change under way
// (run) and then for its answer; by then another asset may be open, or this one drawn again, and the box the click was
// made in is off the page, which the confined surface forgets on a long-open page (surface.mjs sweep). So the click
// draws into the box on the page now, and only while its asset's state (state.table, .vectors or .graph, which loadAsset
// replaces) is still the one it was made for.
let openContents=null;
const contentsFor=(s,key)=>state[key]===s?openContents:null;
// Each list is drawn by its own function, again when the language changes: `was` is what the list before it held (its
// controller's state), which then goes over what the Terminal keeps.
const keptOf=was=>({read:key=>was?Promise.resolve(was):counted(Promise.resolve(bridge.kept?.read?.(key))),write:(key,value)=>bridge.kept?.write?.(key,value)});
const drawAssets=was=>kit.mountListDetail(assetsBox,{name:'assets',label:t('Assets'),locale,kept:keptOf(was),start:was,filter:t('Search assets'),
 columns:[{key:'name',label:t('Name')},
  {key:'updated',label:t('Updated'),sort:'time',below:true,value:a=>a.updated_at,text:a=>when(a.updated_at)},
  {key:'size',label:t('Size'),sort:'number',hidden:true,value:a=>a.size,text:a=>sizeText(a)}],
 shows:[{id:'all',label:t('All')},...KINDS.map(kind=>({id:kind,label:t(KIND_NAME[kind]),test:a=>a.kind===kind}))],
 sort:{key:'updated',descending:true},key:a=>a.asset_id,itemName:a=>a.name,
 search:a=>[a.name,a.description,t(KIND_NAME[a.kind]||a.kind),a.asset_type,a.media_type,storeName(a.store),...(a.tags||[])].join(' '),
 redraw:'choice',empty:t('No assets here yet.'),none:t('No assets match.'),
 load:a=>readAsset(a),detail:(a,pane,{data})=>{drawAsset(pane,data);if(place)scrollBack(pane,place);return ()=>{openContents=null;dropImages();};}});
let assets=drawAssets();
const drawStores=was=>kit.mountListDetail(storesBox,{name:'stores',label:t('Stores'),locale,kept:keptOf(was),start:was,filter:t('Search stores'),
 columns:[{key:'name',label:t('Name'),value:s=>storeTitle(s)},
  {key:'state',label:t('State'),align:'end',value:s=>t(s.state||'')},
  {key:'assets',label:t('Assets in it'),sort:'number',hidden:true,value:s=>s.assets??null},
  {key:'bytes',label:t('Size'),sort:'number',hidden:true,value:s=>s.bytes??null,text:s=>s.bytes===undefined?'':bytes(s.bytes)}],
 key:s=>s.id,itemName:s=>s.name,state:s=>s.state==='ready'?'':'stopped',sort:{key:'name',descending:false},
 // The detail redraws when the chosen store changes too: Make default turns its Default to Yes at once (before, it read
 // 「預設 否」 until another store was chosen).
 search:s=>[s.name,storeTitle(s),t(KIND_NAME[s.kind]||s.kind),s.backend_name,backendName(s.backend_name),s.location,s.connection].join(' '),
 detail:(s,pane)=>{state.adding=false;drawStore(s,pane);}});
let storesList=drawStores();
const addButton=btn('Add a store','as-chip',()=>{state.adding=true;drawAdd(storesList.panes.detail);});
const limitsNote=el('p','as-note');
// A viewer who doesn't manage this AssetStorage sees one line instead of the stores. The list and the line both stay on
// the page, one of them hidden: a list taken off the page is forgotten by the confined surface on a long-open page
// (surface.mjs sweep), and its find and open actions, or the next reload once the viewer manages it, would then fail.
const dressStores=()=>{addButton.textContent=t('Add a store');storesList.panes.extra.append(addButton,limitsNote);storesBox.append(storesNote);};
dressStores();storesNote.hidden=true;

async function loadList(waits=true){
 const stop=waits?assets.wait(t('Loading… {0} s')):()=>{};
 try{
  let rows=[],cursor=null;
  do{const page=await call('list',{limit:PAGE,...(cursor?{cursor}:{})});rows=rows.concat(page.assets);cursor=page.next_cursor;}
  while(cursor&&rows.length<MOST);
  state.more=!!cursor;assets.update(rows);noteMore();
  return rows;
 }finally{stop();}
}
const noteMore=()=>{if(state.more)assets.note(t('Showing the newest')+' '+assets.rows().length);};
// The list waits, its seconds counted, from the first call on: with no rows yet it would otherwise say it holds nothing
// while the overview is read. The page's first read starts its wait as the page is drawn (starting).
let starting=null;
async function reload(){
 const stop=starting||assets.wait(t('Loading… {0} s'));starting=null;
 try{
  state.overview=await call('overview');
  drawBar();drawStoresTab();
  await loadList(false);
 }catch(error){
  // A list that could not be read is not an empty one: it says nothing.
  if(state.more===undefined)assets.update([],{empty:''});
  throw error;
 }finally{stop();}
}
function drawBar(){
 title.textContent=t('Asset Storage');assetsTab.textContent=t('Assets');storesTab.textContent=t('Stores');
 refresh.textContent=t('Refresh');helpButton.textContent=t('How to Use');
 assetsTab.className='as-tab'+(state.tab==='assets'?' as-on':'');storesTab.className='as-tab'+(state.tab==='stores'?' as-on':'');
 const u=state.overview?.usage;
 usage.textContent=u?bytes(u.bytes)+' '+t('used of')+' '+bytes(u.quota_bytes)+' · '+u.assets+' '+t('assets'):'';
}
// list-detail: none, the help's lines of text, not items to choose
function drawHelp(){help.hidden=!state.help;help.replaceChildren(...(zh()?HELP.zh:HELP.en).map(line=>el('p','',line)));}
function showTab(tab){
 state.tab=tab;assetsBox.hidden=tab!=='assets';storesBox.hidden=tab!=='stores';
 drawBar();
}
function setTab(tab){
 showTab(tab);
}

// ---- one asset ------------------------------------------------------------------------------------------------------
function dropImages(){if(images.length&&bridge.images?.drop){try{bridge.images.drop(...images);}catch{}}images=[];}
// The open asset as it was read, or why it was not: a list told again in another language shows it from here (`told`).
let read=null,told=null;
function readAsset(a){
 if(told?.id===a.asset_id)return told.answer;
 const answer=counted(loadAsset(a));read={id:a.asset_id,answer};return answer;
}
async function loadAsset(a){
 state.confirm=null;
 state.table={offset:0,order:null,desc:false,result:null};state.vectors={offset:0,like:null,result:null};
 state.graph={mode:'nodes',offset:0,node:null,from:null,result:null,path:null};
 const detail=await call('get',{asset_id:a.asset_id});
 if(a.asset_type==='table')state.table.result=await call('rows',{asset_id:a.asset_id,limit:ROWS});
 else if(a.asset_type==='vectors')state.vectors.result=await call('vectors',{asset_id:a.asset_id,limit:ROWS});
 else if(a.asset_type==='graph')state.graph.result=await call('graph',{asset_id:a.asset_id,query:'nodes',limit:ROWS});
 state.detail=detail;
 return detail;
}
// The detail's fields in groups (the kit's fieldsMarkup): label over value, empty ones left out.
function fields(groups){const box=el('div','as-fields');box.innerHTML=kit.fieldsMarkup(groups,{locale});return box;}
const named=(label,value)=>({label:t(label),value});
function drawAsset(pane,detail){
 detail=detail||state.detail;if(!detail)return;
 const a=detail.asset,head=el('div','as-detail-head'),actions=el('div','as-actions'),contents=el('div','as-contents');
 head.append(el('h3','',a.name),actions);
 const structure=[];
 if(a.columns)structure.push({label:t('Columns'),value:a.columns.map(c=>c.name+' ('+c.type+')')});
 if(a.dimensions)structure.push(named('Dimensions',a.dimensions),named('Metric',a.metric));
 if(a.nodes!==undefined)structure.push(named('Nodes',a.nodes),named('Edges',a.edges));
 const facts=fields([
  {label:t('About'),fields:[named('Kind',t(KIND_NAME[a.kind]||a.kind)),named('Type',a.media_type||a.asset_type),named('Size',sizeText(a)),named('Store',storeName(a.store))]},
  {label:t('History'),fields:[named('Updated',when(a.updated_at)),named('Revision',a.revision),named('Visibility',t(a.visibility))]},
  {label:t('Description and tags'),fields:[{label:t('Description'),value:a.description,wide:true},{label:t('Tags'),value:a.tags||[]}]},
  {label:t('Structure'),fields:structure}]);
 if(a.mine){
  if(state.confirm===a.asset_id)actions.append(btn('Confirm delete','as-danger',()=>run(async()=>{await call('delete',{asset_id:a.asset_id});
   state.detail=null;state.confirm=null;dropImages();note('Deleted');await reload();})),btn('Cancel','as-ghost',()=>{state.confirm=null;drawAsset(pane);}));
  else actions.append(btn('Delete','as-ghost',()=>{state.confirm=a.asset_id;drawAsset(pane);}));
 }
 pane.replaceChildren(head,facts,el('h4','as-contents-title',t('Contents')),contents);openContents=contents;
 drawContents(contents,detail);
}
const isJSON=(a,p)=>/json/i.test(String(a.media_type||p?.media_type||''))||/\.(?:geo)?json$/i.test(String(a.name||''));
function drawContents(contents,detail){
 const a=detail.asset,p=detail.preview;
 if(a.asset_type==='table')return drawTable(contents);
 if(a.asset_type==='vectors')return drawVectors(contents);
 if(a.asset_type==='graph')return drawGraph(contents);
 if(p?.kind==='image'){
  const canvas=el('canvas','as-picture');contents.replaceChildren(canvas);
  Promise.resolve(bridge.images.put({data:p.content_base64,type:p.media_type})).then(img=>{
   images.push(img.id);canvas.drawMesh({space:[img.width,img.height],items:[{image:img.id,cols:1,rows:1,points:[0,0,img.width,0,0,img.height,img.width,img.height]}]});
  }).catch(()=>contents.replaceChildren(el('p','as-empty',t('This picture cannot be shown here.'))));
  return;
 }
 if(p?.kind==='text'&&isJSON(a,p)){
  // A JSON file reads as fields; its original text shows only on request.
  let value;if(!p.truncated){try{value=JSON.parse(p.text);}catch{value=undefined;}}
  contents.replaceChildren();
  if(value!==undefined){const drawn=kit.drawContent(contents,{value,text:p.text,locale,...(zh()?{labels:FIELD_ZH}:{})});if(place?.original)drawn.showOriginal(true);return;}
  const original=el('pre','as-text',p.text);original.hidden=!place?.original;
  const toggle=btn(original.hidden?'Show the original':'Hide the original','as-ghost',()=>{original.hidden=!original.hidden;toggle.textContent=t(original.hidden?'Show the original':'Hide the original');});
  contents.append(el('p','as-note',t('This file is too large to show as fields.')),toggle,original);
  return;
 }
 // A text file's own text is its content: it shows as it is.
 if(p?.kind==='text'){contents.replaceChildren(el('pre','as-text',p.text),...(p.truncated?[el('p','as-note',t('The rest of this file is not shown.'))]:[]));return;}
 contents.replaceChildren(el('p','as-empty',t('No preview for this type.')));
}

// ---- a table's rows, inside its detail ------------------------------------------------------------------------------
// A click's answer draws into the contents on the page when it starts and when its answer comes (contentsFor, above).
async function loadRows(s){
 let contents=contentsFor(s,'table');if(!contents)return;
 const a=state.detail.asset;
 const result=await call('rows',{asset_id:a.asset_id,offset:s.offset,limit:ROWS,descending:s.desc,...(s.order?{order_by:s.order}:{})},contents);
 if(!(contents=contentsFor(s,'table')))return;
 s.result=result;drawTable(contents);
}
function drawTable(contents){
 const a=state.detail.asset,s=state.table,r=s.result;if(!r)return;
 const names=['id',...r.columns.map(c=>c.name)];
 // list-detail: none, the chosen table's rows are its values, shown inside its detail
 const table=el('table','as-grid'),head=el('tr'),thead=el('thead'),tbody=el('tbody');
 for(const name of names){
  const th=el('th');th.setAttribute('aria-sort',s.order===name?(s.desc?'descending':'ascending'):'none');
  th.append(btn(name+(s.order===name?(s.desc?' ↓':' ↑'):''),'as-sort',()=>run(async()=>{if(s.order===name)s.desc=!s.desc;else{s.order=name;s.desc=false;}s.offset=0;await loadRows(s);})));
  head.append(th);
 }
 thead.append(head);
 // list-detail: none, one row of the chosen table's values per line
 for(const row of r.rows){const tr=el('tr');for(const name of names)tr.append(el('td','',show(row[name])));tbody.append(tr);}
 table.append(thead,tbody);
 const pages=el('div','as-pager');
 pages.append(el('small','',r.total?(s.offset+1)+'–'+(s.offset+r.rows.length)+' '+t('of')+' '+r.total+' '+t('Rows').toLowerCase():t('No rows match.')));
 if(s.offset>0)pages.append(btn('Previous','as-ghost',()=>run(async()=>{s.offset=Math.max(0,s.offset-ROWS);await loadRows(s);})));
 if(r.next_offset!==null&&r.next_offset!==undefined)pages.append(btn('Next','as-ghost',()=>run(async()=>{s.offset=r.next_offset;await loadRows(s);})));
 const scroll=el('div','as-scroll');scroll.append(table);
 contents.replaceChildren(pages,scroll);
}

// ---- a vector set's vectors, inside its detail ----------------------------------------------------------------------
async function loadVectors(s){
 let contents=contentsFor(s,'vectors');if(!contents)return;
 const a=state.detail.asset;
 const result=s.like?await call('vectors',{asset_id:a.asset_id,like:s.like,limit:10},contents)
  :await call('vectors',{asset_id:a.asset_id,offset:s.offset,limit:ROWS},contents);
 if(!(contents=contentsFor(s,'vectors')))return;
 s.result=result;drawVectors(contents);
}
const meta=m=>Object.entries(m||{}).slice(0,4).map(([k,v])=>k+'='+show(v)).join(' · ');
function drawVectors(contents){
 const s=state.vectors,r=s.result;if(!r)return;
 // list-detail: none, the chosen vector set's vectors, a grid inside its detail
 const grid=el('div','as-scroll as-values');
 for(const item of r.items){
  const line=el('div','as-vector');
  line.append(el('span','as-name',item.id),el('small','',(item.score!==undefined?t('Score')+' '+Number(item.score).toFixed(3)+' · ':'')+meta(item.metadata)));
  if(!s.like)line.append(btn('Find similar','as-chip',()=>run(async()=>{s.like=item.id;await loadVectors(s);})));
  grid.append(line);
 }
 const pages=el('div','as-pager');
 if(s.like)pages.append(el('small','',t('Find similar')+': '+s.like),btn('Back to the list','as-ghost',()=>run(async()=>{s.like=null;await loadVectors(s);})));
 else{
  pages.append(el('small','',r.total?(s.offset+1)+'–'+(s.offset+r.items.length)+' '+t('of')+' '+r.total:t('No assets here yet.')));
  if(s.offset>0)pages.append(btn('Previous','as-ghost',()=>run(async()=>{s.offset=Math.max(0,s.offset-ROWS);await loadVectors(s);})));
  if(r.next_offset!==null&&r.next_offset!==undefined)pages.append(btn('Next','as-ghost',()=>run(async()=>{s.offset=r.next_offset;await loadVectors(s);})));
 }
 contents.replaceChildren(pages,grid);
}

// ---- a graph's nodes and edges, inside its detail -------------------------------------------------------------------
async function loadGraph(s){
 let contents=contentsFor(s,'graph');if(!contents)return;
 const a=state.detail.asset;
 const result=s.node?await call('graph',{asset_id:a.asset_id,query:'neighbors',node:s.node,direction:'both'},contents)
  :await call('graph',{asset_id:a.asset_id,query:s.mode,offset:s.offset,limit:ROWS},contents);
 if(!(contents=contentsFor(s,'graph')))return;
 s.result=result;drawGraph(contents);
}
async function findPath(s,target){
 let contents=contentsFor(s,'graph');if(!contents)return;
 const a=state.detail.asset;
 const found=await call('graph',{asset_id:a.asset_id,query:'path',source:s.from,target,max_depth:4},contents);
 if(!(contents=contentsFor(s,'graph')))return;
 s.path=found.path||{nodes:[],edges:[]};drawGraph(contents);
}
const nodeName=n=>n.id+((n.labels||[]).length?' ('+n.labels.join(', ')+')':'');
function drawGraph(contents){
 const s=state.graph,r=s.result;if(!r)return;
 const modes=el('div','as-chips');
 modes.append(btn('Nodes','as-chip'+(!s.node&&s.mode==='nodes'?' as-on':''),()=>run(async()=>{s.node=null;s.mode='nodes';s.offset=0;s.path=null;await loadGraph(s);})),
  btn('Edges','as-chip'+(!s.node&&s.mode==='edges'?' as-on':''),()=>run(async()=>{s.node=null;s.mode='edges';s.offset=0;s.path=null;await loadGraph(s);})));
 // list-detail: none, the chosen graph's nodes and edges, a grid inside its detail
 const grid=el('div','as-scroll as-values');
 const goTo=id=>run(async()=>{s.node=id;s.path=null;await loadGraph(s);});
 if(s.node){
  const here=(r.nodes||[]).find(n=>n.id===s.node),head=el('div','as-node-head');
  head.append(el('strong','',s.node));
  if(s.from&&s.from!==s.node)head.append(btn('Path to here','as-chip',()=>run(()=>findPath(s,s.node))));
  head.append(btn('Path from here','as-chip'+(s.from===s.node?' as-on':''),()=>{s.from=s.node;s.path=null;drawGraph(contents);}));
  grid.append(head);
  if(here)grid.append(el('small','as-note',t('Properties')+': '+meta(here.properties)));
  // list-detail: none, the open node's edges, inside the graph's detail
  for(const edge of r.edges||[]){
   const out=edge.source===s.node,other=out?edge.target:edge.source,line=el('div','as-edge');
   line.append(el('span','',(out?'→ ':'← ')+(edge.label||'')),btn(other,'as-link',()=>goTo(other)),el('small','',meta(edge.properties)));
   grid.append(line);
  }
 }else if(s.mode==='nodes'){
  // list-detail: none, the graph's nodes, inside its detail
  for(const node of r.nodes||[]){const line=el('div','as-edge');line.append(btn(nodeName(node),'as-link',()=>goTo(node.id)),el('small','',meta(node.properties)));grid.append(line);}
 }else{
  // list-detail: none, the graph's edges, inside its detail
  for(const edge of r.edges||[]){const line=el('div','as-edge');line.append(btn(edge.source,'as-link',()=>goTo(edge.source)),el('span','','→ '+(edge.label||'')+' →'),btn(edge.target,'as-link',()=>goTo(edge.target)));grid.append(line);}
 }
 const pages=el('div','as-pager');
 if(!s.node){
  if(s.offset>0)pages.append(btn('Previous','as-ghost',()=>run(async()=>{s.offset=Math.max(0,s.offset-ROWS);await loadGraph(s);})));
  if(r.next_offset!==null&&r.next_offset!==undefined)pages.append(btn('Next','as-ghost',()=>run(async()=>{s.offset=r.next_offset;await loadGraph(s);})));
 }
 const parts=[modes,pages];
 if(s.path){
  const path=el('p','as-path');
  path.textContent=s.path.nodes&&s.path.nodes.length?t('Path')+': '+s.path.nodes.map(n=>n.id).join(' → '):t('No path within 4 steps.');
  parts.push(path);
 }
 contents.replaceChildren(...parts,grid);
}

// ---- stores: list and detail, and adding one -------------------------------------------------------------------------
function drawStoresTab(){
 const o=state.overview,off=!o?.manage;
 storesNote.textContent=t('Only the owner of this AssetStorage sees its stores.');storesNote.hidden=!off;
 const box=storesBox.querySelector('.ld-box');if(box)box.hidden=off;
 if(off)return;
 const parts=[];
 // Each sentence ends as its language ends one: 「。」 in Chinese, with no space before the next.
 if(o.limits?.max_total_bytes)parts.push(t('Store limit')+' '+bytes(o.limits.max_total_bytes)+' · '+t('keeps free')+' '+bytes(o.limits.min_free_bytes)+(zh()?'。':'.'));
 if(o.settings_place==='manager')parts.push(zh()?'儲存上限、保留空間與檔案位置請在 Retis MAS 管理員 →「本機檔案庫」→「設定」中變更。':
  'Change the store limit, the free space it keeps and where its files are in Retis MAS Manager → Local AssetStorage → Settings.');
 limitsNote.textContent=parts.join(zh()?'':' ');addButton.textContent=t('Add a store');
 storesList.update(o.stores||[],{detail:!state.adding});
 if(state.adding)drawAdd(storesList.panes.detail);
}
function drawStore(s,pane){
 const actions=el('div','as-actions'),head=el('div','as-detail-head');
 const facts=fields([
  {label:t('Store'),fields:[named('Keeps',t(KIND_NAME[s.kind]||s.kind)),named('Kept in',backendName(s.backend_name)),
   named('Where',s.connection?t('Connection')+' '+s.connection:s.location),s.builtin?named('Origin',t('Built-in store')):null]},
  {label:t('State'),fields:[named('State',t(s.state||'')+(s.reason?' · '+say(s.reason):'')),named('Default',s.default?t('Yes'):t('No'))]},
  {label:t('Contents'),fields:[named('Assets in it',s.assets),named('Size',s.bytes===undefined?'':bytes(s.bytes))]}]);
 if(!s.default)actions.append(btn('Make default','as-chip',()=>run(async()=>{await call('store_change',{store_id:s.id,fields:{default:true}});note('Saved');await reload();})));
 if(!s.builtin&&!s.assets){
  if(state.confirm==='store:'+s.id)actions.append(btn('Confirm remove','as-danger',()=>run(async()=>{await call('store_remove',{store_id:s.id});state.confirm=null;note('Store removed');await reload();})),
   btn('Cancel','as-ghost',()=>{state.confirm=null;drawStore(s,pane);}));
  else actions.append(btn('Remove','as-chip',()=>{state.confirm='store:'+s.id;drawStore(s,pane);}));
 }
 head.append(el('h3','',storeTitle(s)),actions);
 pane.replaceChildren(head,facts);
}
function newStoreName(kind,place){
 const base=t(KIND_NAME[kind])+(place?.name?' · '+(place.location?t(place.name):place.name):'');
 const taken=new Set((state.overview?.stores||[]).map(s=>s.name.toLowerCase()));
 if(!taken.has(base.toLowerCase()))return base.slice(0,60);
 for(let n=2;n<100;n++){const name=(base+' '+n).slice(0,60);if(!taken.has(name.toLowerCase()))return name;}
 return (base+' '+Date.now()).slice(0,60);
}
function drawAdd(pane){
 const o=state.overview,a=state.add,box=el('section','as-add');
 box.append(el('h3','',t('Add a store')));
 const step=(label,items)=>{const line=el('div','as-chips');line.append(el('small','',t(label)),...items);box.append(line);};
 const again=()=>drawAdd(pane);
 step('Choose what it keeps.',KINDS.map(kind=>btn(KIND_NAME[kind],'as-chip'+(a.kind===kind?' as-on':''),()=>{state.add={kind,backend:null,place:null,default:false};again();})));
 if(a.kind)step('Choose where it is kept.',(o.kinds[a.kind]?.backends||[]).map(b=>btn(b.name,'as-chip'+(a.backend===b.id?' as-on':''),()=>{a.backend=b.id;a.place=null;again();})));
 if(a.kind&&a.backend){
  if(['postgres','supabase'].includes(a.backend)){
   const offered=(o.connections||[]).filter(c=>c.backend===a.backend);
   if(offered.length)step('Choose the connection.',offered.map(c=>btn(c.name,'as-chip'+(a.place?.connection===c.name?' as-on':''),()=>{a.place={connection:c.name,name:c.name};again();})));
   else box.append(el('p','as-note',zh()?'尚未設定這種資料庫連線，請在 AssetStorage 的設定中新增。':'No connection of this kind is set up. Add one to the AssetStorage configuration.'));
  }else step('Choose the folder.',(o.places||[]).map(p=>btn(t(p.name)+' · '+p.path,'as-chip'+(a.place?.location===p.path?' as-on':''),()=>{a.place={location:p.path,name:p.name};again();})));
 }
 if(a.kind&&a.backend&&a.place){
  const line=el('div','as-chips');
  line.append(btn('Make it the default','as-chip'+(a.default?' as-on':''),()=>{a.default=!a.default;again();}),
   btn('Add store','as-primary',()=>run(async()=>{
    const fields={name:newStoreName(a.kind,a.place),kind:a.kind,backend:a.backend,default:a.default,...(a.place.connection?{connection:a.place.connection}:{location:a.place.location})};
    const added=await call('store_add',{fields});state.add={kind:null,backend:null,place:null,default:false};state.adding=false;
    note('Store added');await reload();storesList.select(added.store.id);})));
  box.append(line);
 }
 box.append(btn('Cancel','as-ghost',()=>{state.adding=false;state.add={kind:null,backend:null,place:null,default:false};storesList.redraw();}));
 pane.replaceChildren(box);
}


// ---- what an AI app may ask (release.py AI_ACTIONS) ---------------------------------------------------------------------
// Each action takes the steps its click takes, through run(), so it waits for a change already under way and gets its
// error back. Assets, stores, vectors and graph nodes are named as the screen names them; asset and store ids stay out.
// Deleting an asset and removing a store are never offered.
function find(name){
 const wanted=String(name||'').trim().toLowerCase(),rows=assets.rows();
 let found=rows.filter(a=>a.name.toLowerCase()===wanted||a.asset_id===name);
 if(!found.length)found=rows.filter(a=>a.name.toLowerCase().includes(wanted));
 if(!found.length)throw Error('No asset is named '+name+'.');
 if(found.length>1)throw Error('Several assets are named '+name+'; name one exactly.');
 return found[0];
}
function collection(name,type,what){const asset=find(name);if(asset.asset_type!==type)throw Error(asset.name+' is not '+what+'.');return asset;}
const FIRST=20,TEXT_MOST=20000;
// A value as words where the screen shows words (a record or list inside a cell); numbers and text stay as they are.
const cell=v=>v!==null&&typeof v==='object'?show(v):v;
const wordsOf=m=>Object.fromEntries(Object.entries(m||{}).slice(0,8).map(([k,v])=>[k,cell(v)]));
const some=m=>m&&typeof m==='object'&&Object.keys(m).length>0;
const vectorFacts=item=>({name:item.id,...(item.score!==undefined?{score:Number(Number(item.score).toFixed(3))}:{}),...(some(item.metadata)?{metadata:wordsOf(item.metadata)}:{})});
const nodeFacts=node=>({name:node.id,...((node.labels||[]).length?{labels:node.labels}:{}),...(some(node.properties)?{properties:wordsOf(node.properties)}:{})});
const edgeFacts=edge=>({from:edge.source,to:edge.target,...(edge.label?{label:edge.label}:{}),...(some(edge.properties)?{properties:wordsOf(edge.properties)}:{})});
// A JSON file's content as the detail's fields (the kit's readableMarkup draws it so): keys read as labels, identifiers
// and empty values left out, long lists, records and text cut short.
const ID_KEY=/^(?:id|uuid|_id|key)$|(?:_id|Id|ID|_uuid|Uuid|_key)$/;
function asFields(value,depth=0){
 if(value===null||value===undefined||value==='')return undefined;
 if(typeof value==='string')return kit.opaque(value)?undefined:value.length>2000?value.slice(0,2000)+'…':value;
 if(typeof value!=='object')return value;
 if(depth>=6)return Array.isArray(value)?value.length+' items':Object.keys(value).length+' fields';
 if(Array.isArray(value)){
  const items=value.slice(0,50).map(item=>asFields(item,depth+1)).filter(item=>item!==undefined);
  return value.length>50?[...items,'and '+(value.length-50)+' more']:items;
 }
 const out={};let kept=0;
 for(const [key,item] of Object.entries(value)){
  if(ID_KEY.test(key)&&item!==null&&typeof item!=='object'&&typeof item!=='boolean')continue;
  const shown=asFields(item,depth+1);if(shown===undefined||(Array.isArray(shown)&&!shown.length))continue;
  if(++kept>100){out['…']='and more fields';break;}
  out[kit.humanize(key)]=shown;
 }
 return Object.keys(out).length?out:undefined;
}
// What the chosen asset's Contents shows: a table's first rows, a vector set's first vectors, a graph's first nodes, a
// picture's type and size, a JSON file as fields, a text file's text.
async function contentOf(a,p){
 if(a.asset_type==='table'){
  const r=await call('rows',{asset_id:a.asset_id,limit:FIRST}),names=['id',...r.columns.map(c=>c.name)];
  return {shows:'rows',total:r.total,rows:r.rows.map(row=>Object.fromEntries(names.map(name=>[name,cell(row[name])]))),...(r.next_offset!=null?{more:'rows reads the rest'}:{})};
 }
 if(a.asset_type==='vectors'){
  const r=await call('vectors',{asset_id:a.asset_id,limit:FIRST});
  return {shows:'vectors',total:r.total,vectors:r.items.map(vectorFacts),...(r.next_offset!=null?{more:'vectors reads the rest'}:{})};
 }
 if(a.asset_type==='graph'){
  const r=await call('graph',{asset_id:a.asset_id,query:'nodes',limit:FIRST});
  return {shows:'nodes',total:a.nodes,nodes:(r.nodes||[]).map(nodeFacts),...(r.next_offset!=null?{more:'graph reads the rest'}:{})};
 }
 if(p?.kind==='image')return {shows:'picture',media_type:p.media_type,size:bytes(a.size)};
 if(p?.kind==='text'&&isJSON(a,p)){
  let value;if(!p.truncated){try{value=JSON.parse(p.text);}catch{value=undefined;}}
  if(value!==undefined)return {shows:'fields',fields:asFields(value)??{}};
  return {shows:'text',note:t('This file is too large to show as fields.'),text:p.text.slice(0,TEXT_MOST),truncated:true};
 }
 if(p?.kind==='text')return {shows:'text',text:p.text.slice(0,TEXT_MOST),...(p.truncated||p.text.length>TEXT_MOST?{truncated:true}:{})};
 return {shows:'nothing',note:t('No preview for this type.'),...(/^image\//.test(String(a.media_type||''))?{media_type:a.media_type,size:bytes(a.size)}:{})};
}
// ---- stores, as the Stores tab shows them --------------------------------------------------------------------------
const NOT_OWNER='Only the owner of this AssetStorage sees its stores.';
async function managed(){state.overview=await call('overview');drawBar();drawStoresTab();if(!state.overview.manage)throw Error(NOT_OWNER);return state.overview;}
function storeNamed(o,name){
 const wanted=String(name||'').trim().toLowerCase(),stores=o.stores||[];
 let found=stores.filter(s=>s.name.toLowerCase()===wanted);
 if(!found.length)found=stores.filter(s=>s.name.toLowerCase().includes(wanted));
 if(!found.length)throw Error('No store is named '+name+'.');
 if(found.length>1)throw Error('Several stores are named '+name+'; name one exactly.');
 return found[0];
}
const where=s=>s.connection?t('Connection')+' '+s.connection:s.location;
const storeFacts=(s,manage)=>({name:s.name,kind:s.kind,backend:s.backend_name,default:!!s.default,...(s.state?{state:s.state}:{}),
 ...(s.reason?{reason:say(s.reason)}:{}),...(s.builtin?{built_in:true}:{}),
 ...(manage?{where:where(s),assets:s.assets??0,size:s.bytes===undefined?'':bytes(s.bytes)}:{})});
const folderName=p=>t(p.name);
// The choices Add a store offers: each kind's backends, the folders, and the connections set up for a database.
const addChoices=o=>({kept_in:Object.fromEntries(KINDS.map(kind=>[kind,(o.kinds?.[kind]?.backends||[]).map(b=>b.name)])),
 folders:(o.places||[]).map(p=>({name:folderName(p),path:p.path})),connections:(o.connections||[]).map(c=>({name:c.name,kept_in:c.backend}))});
// What describe and refresh answer: the overview as AssetStorage gives it now, the assets list and the stores.
function summary(){
 const o=state.overview||{},chosen=assets.selected(),list=assets.state();
 return {usage:o.usage,counts:o.counts,stores:(o.stores||[]).map(s=>storeFacts(s,o.manage)),open:chosen?.name||null,tab:state.tab,
  kind:list.show||'all',assets_shown:assets.shown().length,assets_count:assets.rows().length,...(list.filter?{filter:list.filter}:{}),
  ...(o.manage?{chosen_store:storesList.selected()?.name||null,add_store:addChoices(o),
   ...(o.limits?.max_total_bytes?{limits:{store_limit:bytes(o.limits.max_total_bytes),keeps_free:bytes(o.limits.min_free_bytes)}}:{})}
   :{stores_note:NOT_OWNER})};
}
const ACTIONS={
 // Read again: AssetStorage's overview as it is now, which the usage line and the Stores tab show too.
 describe:()=>run(async()=>{state.overview=await call('overview');drawBar();drawStoresTab();return summary();},true),
 refresh:()=>run(async()=>{await reload();return summary();},true),
 show_kind:input=>{
  if(!assets.setShow(String(input?.kind||'all')))throw Error('Choose all, files, media, database, vectors or graph.');
  setTab('assets');const shown=assets.shown();
  return {kind:assets.state().show,shown:shown.length,total:assets.rows().length,items:shown.slice(0,50).map(a=>a.name)};
 },
 read_asset:input=>run(async()=>{
  const chosen=input?.asset!==undefined?find(input.asset):assets.selected();
  if(!chosen)throw Error('No asset is open. Name one, or open one with open_assets.');
  const detail=await call('get',{asset_id:chosen.asset_id}),a=detail.asset;
  const out={name:a.name,kind:t(KIND_NAME[a.kind]||a.kind),type:a.media_type||a.asset_type,size:sizeText(a),store:storeName(a.store),
   updated:when(a.updated_at),revision:a.revision,visibility:t(a.visibility),...(a.description?{description:a.description}:{}),...((a.tags||[]).length?{tags:a.tags}:{})};
  if(a.columns)out.columns=a.columns.map(c=>c.name+' ('+c.type+')');
  if(a.dimensions)Object.assign(out,{dimensions:a.dimensions,metric:a.metric});
  if(a.nodes!==undefined)Object.assign(out,{nodes:a.nodes,edges:a.edges});
  out.content=await contentOf(a,detail.preview);
  return out;
 },true),
 rows:input=>run(async()=>{const asset=collection(input?.asset,'table','a table');
  const {asset:_named,...rest}=input;const found=await call('rows',{asset_id:asset.asset_id,...rest});return {columns:found.columns,rows:found.rows,total:found.total,next_offset:found.next_offset};},true),
 vectors:input=>run(async()=>{const asset=collection(input?.asset,'vectors','a vector set'),offset=input.offset||0;
  const found=await call('vectors',{asset_id:asset.asset_id,offset,limit:input.limit||ROWS});
  return {total:found.total,offset,vectors:found.items.map(vectorFacts),next_offset:found.next_offset??null};},true),
 similar:input=>run(async()=>{const asset=collection(input?.asset,'vectors','a vector set');
  const found=await call('vectors',{asset_id:asset.asset_id,like:input.item,limit:input.limit||10});return {items:found.items,metric:found.metric};},true),
 graph:input=>run(async()=>{const asset=collection(input?.asset,'graph','a graph'),list=input.list||'nodes',offset=input.offset||0;
  const found=await call('graph',{asset_id:asset.asset_id,query:list,offset,limit:input.limit||ROWS});
  return {list,total:list==='nodes'?asset.nodes:asset.edges,offset,[list]:(found[list]||[]).map(list==='nodes'?nodeFacts:edgeFacts),next_offset:found.next_offset??null};},true),
 neighbors:input=>run(async()=>{const asset=collection(input?.asset,'graph','a graph');
  const found=await call('graph',{asset_id:asset.asset_id,query:'neighbors',node:input.node,direction:input.direction||'both'});return {nodes:found.nodes,edges:found.edges};},true),
 // As Path from here on one node and Path to here on another do: the shortest path within 4 steps.
 path:input=>run(async()=>{const asset=collection(input?.asset,'graph','a graph');
  const found=await call('graph',{asset_id:asset.asset_id,query:'path',source:input.from,target:input.to,max_depth:4});
  const path=found.path||{nodes:[],edges:[]};
  return path.nodes&&path.nodes.length?{path:path.nodes.map(n=>n.id),edges:(path.edges||[]).map(edgeFacts)}:{path:[],note:t('No path within 4 steps.')};},true),
 open_tab:input=>{
  setTab(input?.tab==='stores'?'stores':'assets');
  return {tab:state.tab,...(state.tab==='stores'&&!state.overview?.manage?{note:NOT_OWNER}:{})};
 },
 // As Make default on the store's detail does; Undo makes the earlier default the default again.
 make_default:input=>run(async()=>{
  const o=await managed(),s=storeNamed(o,input?.store);
  if(s.default)throw Error(s.name+' is already the default for '+t(KIND_NAME[s.kind]||s.kind)+'.');
  const before=(o.stores||[]).find(x=>x.kind===s.kind&&x.default);
  await call('store_change',{store_id:s.id,fields:{default:true}});note('Saved');await reload();
  setTab('stores');storesList.select(s.id);
  return {store:s.name,default_for:t(KIND_NAME[s.kind]||s.kind),...(before?{undo:{action:'make_default',input:{store:before.name}}}:{})};
 },true),
 // As Add a store does: what it keeps, where it is kept, the folder or connection, and whether it is the default. The
 // Terminal asks the person first; nothing an AI app may do takes it away again (removing a store stays in the window).
 add_store:input=>run(async()=>{
  const o=await managed(),kind=input?.kind,a=input||{};
  if(!KINDS.includes(kind))throw Error('Choose what it keeps: files, media, database, vectors or graph.');
  const offered=o.kinds?.[kind]?.backends||[],backend=offered.find(b=>b.id===a.kept_in||b.name.toLowerCase()===String(a.kept_in||'').trim().toLowerCase());
  if(!backend)throw Error(t(KIND_NAME[kind])+' can be kept in '+(offered.map(b=>b.name).join(', ')||'nothing here')+'.');
  let place;
  if(['postgres','supabase'].includes(backend.id)){
   const choices=(o.connections||[]).filter(c=>c.backend===backend.id);
   if(!choices.length)throw Error('No connection of this kind is set up. Add one to the AssetStorage configuration.');
   const found=a.place===undefined&&choices.length===1?choices[0]:choices.find(c=>c.name.toLowerCase()===String(a.place||'').trim().toLowerCase());
   if(!found)throw Error('Choose the connection: '+choices.map(c=>c.name).join(', ')+'.');
   place={connection:found.name,name:found.name};
  }else{
   const choices=o.places||[];
   const found=a.place===undefined&&choices.length===1?choices[0]:choices.find(p=>[folderName(p),p.name,p.path].some(v=>String(v).toLowerCase()===String(a.place||'').trim().toLowerCase()));
   if(!found)throw Error('Choose the folder: '+choices.map(folderName).join(', ')+'.');
   place={location:found.path,name:folderName(found)};
  }
  const fields={name:newStoreName(kind,place),kind,backend:backend.id,default:!!a.default,...(place.connection?{connection:place.connection}:{location:place.location})};
  const added=await call('store_add',{fields});state.add={kind:null,backend:null,place:null,default:false};state.adding=false;
  note('Store added');await reload();setTab('stores');storesList.select(added.store.id);
  return {added:added.store.name,keeps:t(KIND_NAME[kind]),kept_in:backend.name,where:place.name,default:!!added.store.default};
 },true),
};
for(const [name,fn] of Object.entries(ACTIONS))try{bridge.actions?.handle?.(name,fn);}catch{}
// The kit's find and open for each list, which also show the list's tab.
const onTab=(tab,actions)=>actions&&typeof actions.handle==='function'?{handle:(name,fn)=>actions.handle(name,input=>{
 const loading=setTab(tab);return loading?loading.then(()=>fn(input)):fn(input);})}:null;
function handleLists(){
 assets.handleActions(onTab('assets',bridge.actions),{find:'find_assets',open:'open_assets'});
 storesList.handleActions(onTab('stores',bridge.actions),{find:'find_stores',open:'open_stores'});
}
handleLists();

// ---- start ----------------------------------------------------------------------------------------------------------
let clockShown=clockOf(context);
function clockOf(value){return JSON.stringify([value?.timezone||'',value?.format?.dateTime||'',value?.format?.clock||'']);}
function applyContext(detail){
 wanted=String(detail?.locale||wanted);root.dataset.theme=detail?.theme==='light'?'light':'dark';
 // A new display zone or format redraws the times the list and the open asset show.
 const clock=clockOf(detail);
 if(clock!==clockShown){clockShown=clock;assets.update(assets.rows(),{detail:false});assets.redraw();
 }
 if(timer===null)follow();
}
// The Terminal's language, once nothing is being read or changed and the filter is not being typed in (from its first
// letter until it is left): the page waits for that a second at a time.
let wanted=locale,timer=null,typed=null,place=null;
// Heard only to know that a field is being typed in: from its first letter (input) until Enter or until it is left (change,
// or blur alone when its text was put back as it was). One blur listener at a time: the frame keeps every one it is given.
const leftField=()=>{const field=typed;typed=null;try{field?.removeEventListener('blur',leftField);}catch{}};
const heard={input:({target})=>{if(target===typed)return;leftField();typed=target;target.addEventListener('blur',leftField);},change:leftField};
for(const [type,hear] of Object.entries(heard))root.addEventListener(type,hear);
const typing=()=>{try{return !!typed&&typed.isConnected&&typed.value!=='';}catch{return false;}};
function follow(){
 timer=null;const same=/^zh/i.test(wanted)===zh();if(disposed)return;
 if(!same&&(asking||typing())){timer=setTimeout(follow,1000);return;}
 locale=wanted;if(!same)retell();
}
// Where a list and its detail are scrolled to, with what scrolls inside the detail: a grid of values, a file's fields, a text.
const SCROLLS='.as-scroll,.ld-content,.as-text';
const scrolled=({panes})=>({rows:panes.rows.scrollTop,top:panes.detail.scrollTop,inner:[...panes.detail.querySelectorAll(SCROLLS)].map(node=>[node.scrollTop,node.scrollLeft])});
function scrollBack(pane,{top,inner}){
 [...pane.querySelectorAll(SCROLLS)].forEach((node,at)=>{if(inner[at])[node.scrollTop,node.scrollLeft]=inner[at];});pane.scrollTop=top;
}
/* Every word again in the new language, from what the page holds: the lists are drawn again with their choice, filter,
   sort, width and scroll, and the open detail with its page, its sort, a confirmation or an unfinished form. */
function retell(){
 const again=(list,draw)=>{const was=list.state();list.dispose();return draw(was);};
 drawBar();drawHelp();note(...noted);
 // The open asset's detail follows in a moment, from the answer it was read with, before the next timer runs.
 const pane=assets.panes.detail,rows=assets.rows();
 place={...scrolled(assets),original:pane.querySelector('.ld-original-toggle')?.getAttribute('aria-pressed')==='true'||pane.querySelector('.as-text')?.hidden===false};
 told=read;setTimeout(()=>{told=place=null;},0);
 // A list that could not be read is not an empty one: it says nothing, as before.
 assets=again(assets,drawAssets);assets.update(rows,state.more===undefined?{empty:''}:{});noteMore();assets.panes.rows.scrollTop=place.rows;
 const at=scrolled(storesList),{adding}=state;state.adding=false;
 storesList=again(storesList,drawStores);dressStores();if(state.overview)drawStoresTab();
 if(adding){state.adding=true;drawAdd(storesList.panes.detail);}
 storesList.panes.rows.scrollTop=at.rows;scrollBack(storesList.panes.detail,at);
 handleLists();
}
document.addEventListener('phemacast:context',event=>applyContext(event.detail||{}));
root.dataset.theme=context.theme==='light'?'light':'dark';
showTab('assets');drawHelp();
starting=assets.wait(t('Loading… {0} s'));
run(()=>reload());
globalThis.disposeAssetStorage=()=>{disposed=true;clearTimeout(timer);dropImages();assets.dispose();storesList.dispose();
};
})();
