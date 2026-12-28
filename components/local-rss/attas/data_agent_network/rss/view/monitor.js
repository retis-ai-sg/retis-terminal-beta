/* News Monitor: one list of stories across the news this person reaches, from Local RSS through its one `rss-local`
   reference (operation rss_monitor). The query bar above the view is the Terminal's own controls (the Phema's control
   panel), kept as this window's page values; the view reads them and follows them while it is open. The stock is a
   linked page value: a monitor in a link group follows the stock of the pages linked with it, and choosing a stock on a
   story sends it to them. The stories are a list beside the chosen story (phemacast's list-detail kit, which the
   release puts before this script). When the Terminal's language changes, the open page is drawn again in it with what
   it already holds (`open`, at the end). */
(()=>{
'use strict';
// WATCH_MS: how often the page values are read (the bridge shares one read for 2 s). READ_MS: how long one read of the news
// may take before the page stops waiting for it (one never ended).
const REF='rss-local',WATCH_MS=1000,REFRESH_MS=180000,READ_MS=120000;
const KIND_EN={rss:'RSS',news:'News',announcements:'Announcement'};
const ZH={'News Monitor':'新聞監測','Stories':'新聞','Story':'新聞','Headline':'標題','Time':'時間','Source':'來源','Stocks':'個股',
 'Publisher':'發布者','Tags':'標記','Text':'內文','Analyst':'分析師','Refresh':'更新','How to Use':'使用說明','Alert on this':'為此設定警示',
 'Open article':'開啟原文','All stocks':'所有個股','All topics':'所有主題','All sources':'所有來源','Topic':'主題','Stock':'個股',
 'RSS':'RSS','News':'新聞','Announcement':'重大訊息','RSS subscriptions':'RSS 訂閱','Source news':'來源新聞','Announcements':'重大訊息',
 'Search stories':'搜尋新聞','No stories match this query.':'沒有符合此查詢的新聞。',
 'No stories yet. Subscribe to feeds in the RSS Viewer, or pick a stock to read your sources\' news.':'尚無新聞。請在 RSS 閱讀器訂閱，或選擇個股以讀取來源新聞。',
 'Loading news… {0} s':'載入新聞… {0} 秒','Adding… {0} s':'新增中… {0} 秒','Loading… {0} s':'載入中… {0} 秒',
 'Tagged by {0}':'由 {0} 標記','Clause':'條款','Event date':'事件日期','Feed tags':'訂閱標記','Checked':'檢查時間',
 '{0} of {1} stories':'{0} / {1} 則新聞','Alert added: {0}':'已新增警示：{0}','Kept by {0}':'保存於 {0}','Names':'名稱',
 'This view shows a snapshot; switch it to live content first.':'此視圖顯示快照；請先切換到即時內容。',
 'Show all':'全部顯示','Clear':'清除','No text kept for this story.':'這則新聞沒有保存內文。',
 'No story named "{0}".':'沒有名為「{0}」的新聞。','Follow':'跟隨',
 'No material announcements for {0} in this period.':'{0} 在這段期間沒有重大訊息。','Pick a stock to see its material announcements.':'請選擇個股以查看重大訊息。',
 "Pick a stock to read your sources' news.":'請選擇個股以讀取來源新聞。'};
const SAID_ZH={'This Terminal cannot save view parameters.':'此 Terminal 無法儲存檢視的參數。','Local Alerts is not running on this computer. Install or start it in Retis MAS Manager.':'這台電腦沒有執行本機警示。請在 Retis MAS Manager 安裝或啟動它。',
 'No analyst tags: start Local Analyst and give it a tagging rule.':'沒有分析師標記：請啟動本機分析師並設定標記規則。',
 'Local RSS returned no result.':'Local RSS 沒有回傳結果。','That article is no longer kept.':'這篇文章已不再保留。','Local Alerts did not add the alert.':'本機警示沒有新增警示。',
 'Choose a topic or type words first: alerts follow the stories analysts tag.':'請先選擇主題或輸入關鍵字：警示依分析師標記的報導。',
 'The news took too long to answer. Press Refresh to try again.':'讀取新聞逾時。請按「更新」重試。'};
// Why a source's read failed, after its name (monitor.py source_note: "Fugle: no answer").
const REASON_ZH={'no answer':'沒有回應'};
const HELP_EN='The News Monitor lists the news you reach in one place: your RSS subscriptions (kept by Local RSS), news and '
 +'TWSE/TPEx announcements from your sources for the stock chosen, and the market news feeds, with the tags your analysts '
 +'gave them (Local Analyst). Set Stock, Topic, Source, Words and Since in the bar above. Put this window in a link group '
 +'and it follows the stock of the linked pages; a stock chip on a story sends that stock to them. Choose a topic or a '
 +'source chip to filter by it. With a topic or words chosen, Alert on this has Local Alerts on this computer notify you when an '
 +'analyst tags a new story with the topic, or a story an analyst tagged has the words in its headline or summary (for the stock '
 +'chosen, if any), checked every few minutes, also while the Terminal is closed. '
 +'Your sources\' news is read by your Terminal from the sources on your account.';
const HELP_ZH='新聞監測把您能取得的新聞放在一處：您的 RSS 訂閱（由 Local RSS 保存）、所選個股來自您來源的新聞與證交所／櫃買中心重大訊息，'
 +'以及市場新聞，附上您的分析師（本機分析師）給的標記。在上方列設定個股、主題、來源、關鍵字與期間。把這個視窗放進連結群組，'
 +'它會跟隨連結頁面的個股；按新聞上的個股標籤會把該個股送給它們。按主題或來源標籤即可依它篩選。'
 +'選定主題或輸入關鍵字後，「為此設定警示」會讓這台電腦上的本機警示在分析師為新報導加上此標記，或分析師標記過的報導標題或摘要含有這些關鍵字時通知您（若選了個股則限該股；每隔幾分鐘檢查一次，Terminal 關閉時也會）。'
 +'來源新聞由您的 Terminal 向您帳戶上的來源讀取。';

const chinese=context=>/^zh/i.test(context.locale||'');
/** Draws the page. `before`: what the page it replaces held (its `dispose`), when a new language draws it again; it is shown
 * as it was, and nothing is read again. */
function mount(root,bridge,context,before=null){
 const zh=chinese(context);
 const t=key=>zh?(ZH[key]||key):key;
 const f=(text,...args)=>String(text).replace(/\{(\d)\}/g,(_,n)=>String(args[Number(n)]??''));
 const say=message=>{
  const text=String(message||'');if(!zh)return text;if(Object.hasOwn(SAID_ZH,text))return SAID_ZH[text];
  const named=/^(.{1,80}?): (.+)$/.exec(text),reason=named&&(SAID_ZH[named[2]]||REASON_ZH[named[2]]);
  return reason?named[1]+'：'+reason:text;
 };
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
 const btn=(text,cls)=>{const n=el('button',cls,t(text));n.type='button';return n;};
 const kit=globalThis.phemacastListDetail;
 if(!kit||typeof kit.mountListDetail!=='function')throw Error('This view release lacks its list-detail kit.');
 const snapshot=context.sourceMode==='snapshot';
 // asking: the reads and changes under way. carried: the page is being drawn from what the one before it held.
 // query: what the last read was asked for. page: what the query bar says now, which a read under way doesn't know yet.
 // asked: the last read's query (JSON); shownFor: the query of the stories shown. current: the read under way, which a
 // newer one ends (`end`). writing: page values being written here, which a read of them begun before may not show yet.
 let disposed=false,watchTimer=null,refreshTimer=null,asking=0,result=before?.result||null,carried=!!result,
  query=before?.query||{},page=query,asked=before?.asked||'',shownFor=before?.shownFor??(result?asked:''),texts=new Map(before?.texts),
  current=null,writes=0,writing=0;
 const under=async run=>{asking++;try{return await run();}finally{asking--;}};
 const when=value=>value?kit.timeText(value,{locale:context.locale,timezone:context.timezone,format:context.format}):'';
 const kindName=kind=>t(KIND_EN[kind]||kind);

 // --- layout -----------------------------------------------------------------------------------------------------
 const bar=el('div','nm-bar'),brand=el('span','nm-wordmark',t('News Monitor')),chips=el('span','nm-chips');
 const stockChip=el('span','nm-chip'),countChip=el('span','nm-chip');chips.append(stockChip,countChip);
 const alertButton=btn('Alert on this','nm-primary'),refreshButton=btn('Refresh'),help=btn('How to Use');
 bar.append(brand,chips,alertButton,refreshButton,help);
 // Two lines, so the page's own reads never write over an answer to the person: `outcome` says what came of what they did
 // and stays until their next action; `status` is the reads' (waiting, notes on sources, a read that failed).
 const outcome=el('p','nm-status'),status=el('p','nm-status');for(const node of [outcome,status])node.setAttribute('role','status');
 const helpPanel=el('div','nm-help',zh?HELP_ZH:HELP_EN);helpPanel.hidden=!before?.help;
 help.addEventListener('click',()=>{helpPanel.hidden=!helpPanel.hidden;});
 // The topics and sources the stories come with: choosing one sets the query bar's value (a click, not a field).
 const facetBar=el('div','nm-facets');
 const listBox=el('div','nm-list-box');
 root.replaceChildren(bar,outcome,status,helpPanel,facetBar,listBox);
 // What a line says is kept as its parts, each a text and what fills it, so a new language can say it again.
 const tell=([text,...args])=>args.length?f(t(text),...args):say(t(text));
 function line(node){
  let waiting=null,noted=[[],false];
  const rest=()=>{if(waiting){waiting.stop();waiting=null;}};
  const note=(parts,error=false)=>{if(disposed)return;rest();noted=[parts,error];
   node.textContent=parts.map(tell).join(' · ');node.className='nm-status'+(error?' nm-error':'');};
  const wait=label=>{note([]);const mine=waiting=kit.waitingLine(node,t(label),context.locale);return ()=>{if(waiting===mine)rest();};};
  return {note,wait,noted:()=>noted,clear:()=>{if(!waiting)note([]);}};
 }
 const answered=line(outcome),reading=line(status);
 const failed=error=>answered.note([[error.message]],true);
 // Another story chosen is an action; the list choosing one itself as a read brings its stories is not.
 let updating=false,chosen;
 const onSelect=(row,key)=>{if(chosen!==undefined&&key!==chosen&&!updating)answered.clear();chosen=key;};
 const fill=options=>{updating=true;try{list.update(result.stories||[],{...options,empty:emptyText()});}finally{updating=false;}};
 // What an empty list says, for the query it answers (announcements chosen for a stock said to
 // subscribe to feeds).
 function emptyText(){
  const q=wire(query),kind=kindOf(q.source);
  if(kind==='announcements')return q.instrument?f(t('No material announcements for {0} in this period.'),q.instrument):t('Pick a stock to see its material announcements.');
  if(kind==='news'&&!q.instrument)return t("Pick a stock to read your sources' news.");
  if(!(result?.looked_at>0))return t('No stories yet. Subscribe to feeds in the RSS Viewer, or pick a stock to read your sources\' news.');
  return t('No stories match this query.');
 }

 // Drawn again, the list starts from where it was (its choice, filter, sort and width) rather than what is kept.
 const kept=before?{read:async()=>before.list,...(bridge.kept?.write?{write:(key,value)=>bridge.kept.write(key,value)}:{})}:bridge.kept;
 const list=kit.mountListDetail(listBox,{name:'stories',onSelect,label:t('Stories'),locale:context.locale,kept,start:before?.list,filter:t('Search stories'),
  columns:[{key:'title',label:t('Headline'),value:s=>s.title},
   {key:'time',label:t('Time'),sort:'time',below:true,value:s=>s.publishedAt||null,text:s=>[when(s.publishedAt),s.source?.name].filter(Boolean).join(' · ')},
   {key:'source',label:t('Source'),hidden:true,value:s=>s.source?.name||''}],
  sort:{key:'time',descending:true},key:s=>s.key,state:s=>s.source?.kind||'',itemName:s=>s.title,
  search:s=>[s.title,s.summary,s.publisher,s.source?.name,...(s.instruments||[]),...(s.tags||[]).map(x=>x.tag)].join(' '),
  empty:t('No stories yet. Subscribe to feeds in the RSS Viewer, or pick a stock to read your sources\' news.'),
  none:t('No stories match this query.'),detail:(s,pane)=>drawStory(s,pane)});

 // --- calls ------------------------------------------------------------------------------------------------------
 const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'r'+Date.now().toString(36)+Math.floor(Math.random()*1e12).toString(36);}};
 const ask=async(operation,parameters={})=>{
  const reply=await bridge.invoke({compositionReference:REF,sourceMode:'parameters',input:{operation,parameters,request_key:requestKey()}});
  if(reply?.error)throw Error(String(reply.error));
  const answer=reply?.response;
  if(!answer)throw Error('Local RSS returned no result.');
  return answer;
 };
 const call=(operation,parameters={})=>under(()=>ask(operation,parameters));
 function live(){if(snapshot)throw Error(t('This view shows a snapshot; switch it to live content first.'));}
 // The Source menu lists the kinds of source; a source chip names one source (its key, rss:<group> or news:<agent>), kept
 // beside the kind as `outlet`, so the menu still shows the kind rather than going blank. An outlet
 // of another kind than the menu's is left behind. A key written as the source itself (by an older page) is split so.
 const kindOf=value=>String(value||'').split(':')[0];
 const queryOf=values=>{const q={};for(const key of ['instrument','topic','source','outlet','words','when']){const v=String(values?.[key]??'').trim();if(v)q[key]=key==='instrument'?v.toUpperCase():v;}
  if(q.source?.includes(':')){q.outlet=q.source;q.source=kindOf(q.source);}
  if(q.outlet&&kindOf(q.outlet)!==q.source)delete q.outlet;
  if(!('when' in q)&&values?.when===undefined)q.when='3d';return q;};
 // The query as Local RSS takes it: the one source chosen, or the kind.
 const wire=q=>{const out={...q};delete out.outlet;if(q.outlet)out.source=q.outlet;return out;};
 // Page values that say the source the old way, or an outlet left behind, are put right (the menu shows the kind).
 const tidy=values=>{
  const source=String(values?.source||''),outlet=String(values?.outlet||''),q=queryOf(values);
  if(!source.includes(':')&&(!outlet||q.outlet))return;
  Promise.resolve().then(()=>bridge.setParameters?.({source:q.source||null,outlet:q.outlet||null})).catch(()=>{});
 };
 async function pageValues(){
  const answer=typeof bridge.parameters==='function'?await bridge.parameters():null;
  return answer?.values||context.parameters||{};
 }
 // The stock goes to linked pages two ways, as the Watchlist sends it: on its own, and as a list of one for pages that
 // take a list (the Stock page). A cleared stock leaves the list, which such a page can't show empty.
 const listed=stock=>stock?{selected:[stock]}:{};
 const setValues=given=>under(async()=>{
  answered.clear();
  if(typeof bridge.setParameters!=='function')throw Error('This Terminal cannot save view parameters.');
  const values={...given};
  if('source' in values){const value=String(values.source??'');values.source=value?kindOf(value):null;values.outlet=value.includes(':')?value:null;}
  // Shown at once: the Terminal writes page values only after a read under way answers. That read
  // gives way now. A write that fails puts the query back to the page values the Terminal kept and reads them again,
  // unless a newer choice was made meanwhile, which answers for itself.
  const was=query;
  query=page=queryOf({...query,...Object.fromEntries(Object.entries(values).map(([k,v])=>[k,v??'']))});
  current?.end(ENDED);drawBar();drawFacets();const stop=reading.wait('Loading news… {0} s');
  const mine=++writes;writing++;
  try{await bridge.setParameters({...values,...listed(queryOf(values).instrument)});}
  catch(error){
   const kept=writes===mine?await pageValues().catch(()=>null):null;
   if(writes===mine){query=page=kept?queryOf(kept):was;drawBar();drawFacets();load();}
   throw error;
  }finally{writing--;stop();}
  await load();
 });

 // --- reading ----------------------------------------------------------------------------------------------------
 // A read starts at once: one under way for an older query, or one that hangs, gives way to it, and its answer is left
 // unread (changes waited for the read under way, and one read never ended, nor let Refresh start
 // another). The stories of another query are not shown meanwhile: the list waits, and the bar says the new query.
 const ENDED=Symbol('ended');
 function load(raise=false){
  if(snapshot||disposed)return Promise.resolve(result);
  current?.end(ENDED);
  let end,timer;const ended=new Promise((_,reject)=>{end=reject;});ended.catch(()=>{});
  const mine={end:reason=>end(reason)};current=mine;
  asked=JSON.stringify(query);
  const fresh=!!result&&asked!==shownFor;
  if(fresh){updating=true;try{list.update([],{empty:''});}finally{updating=false;}facetBar.hidden=true;reading.note([]);}
  const stop=result&&!fresh?reading.wait('Loading news… {0} s'):list.wait(t('Loading news… {0} s'));
  drawBar();
  // The frame ends every timer within 30 seconds, so the time limit is kept in steps.
  const due=Date.now()+READ_MS;
  const step=()=>{const left=due-Date.now();if(left<=0)end(Error('The news took too long to answer. Press Refresh to try again.'));else timer=setTimeout(step,Math.min(30000,left));};
  step();
  return under(async()=>{
   try{
    const answer=await Promise.race([ask('rss_monitor',wire(query)),ended]);
    result=answer;shownFor=asked;
    fill({detail:true});
    drawBar();drawFacets();
    reading.note((result.notes||[]).map(text=>[text]));
   }catch(error){
    if(error===ENDED)return result;
    stop();reading.note([[error.message]],true);
    if(shownFor!==asked)list.note(say(error.message),true);
    if(raise)throw Error(say(error.message));
   }finally{clearTimeout(timer);stop();if(current===mine){current=null;schedule();}}
   return result;
  });
 }
 // The page reads the news again REFRESH_MS after its last read. The frame ends every timer within 30 seconds, so it
 // waits in steps.
 function schedule(){
  clearTimeout(refreshTimer);if(disposed||snapshot)return;
  const due=Date.now()+REFRESH_MS;
  const step=()=>{const left=due-Date.now();if(left<=0)load();else refreshTimer=setTimeout(step,Math.min(30000,left));};
  step();
 }
 // The query bar and linked pages change the page values: read them often, and load again when the query changed.
 function watch(){
  if(disposed)return;
  const since=writes;
  pageValues().then(values=>{
   if(writing||writes!==since)return;  // read before this page's own write of them
   page=queryOf(values);drawAlert();tidy(values);
   if(JSON.stringify(page)===asked)return;
   answered.clear();
   if(page.instrument&&page.instrument!==query.instrument)Promise.resolve().then(()=>bridge.setParameters?.(listed(page.instrument))).catch(()=>{});
   query=page;load();
  })
   .catch(()=>{}).finally(()=>{if(!disposed)watchTimer=setTimeout(watch,WATCH_MS);});
 }

 // The chips say the query asked for; the count, only when the stories shown answer it.
 function drawBar(){
  const shown=!!result&&shownFor===asked;
  stockChip.textContent=t('Stock')+': '+(query.instrument||t('All stocks'));stockChip.dataset.state=query.instrument?'live':'';
  const names=shown?(result?.aliases||[]).join(', '):'';stockChip.title=stockChip.textContent+(names?'\n'+t('Names')+': '+names:'');
  countChip.textContent=shown?f(t('{0} of {1} stories'),result.matched??0,result.looked_at??0):'';countChip.hidden=!shown;
  countChip.title=shown?t('Checked')+' '+when(result.checked_at):'';drawAlert();
 }
 // An alert needs a tag or words, as the query bar has them now.
 function drawAlert(){alertButton.hidden=!!snapshot||!(page.topic||page.words);}
 function chip(text,active,onClick,title){
  const node=btn(text,'nm-facet');node.setAttribute('aria-pressed',String(!!active));if(title)node.title=title;
  node.addEventListener('click',()=>{onClick().catch(failed);});return node;
 }
 // Clear takes away only the chips' choices (topic, source); the stock and the words set in the query bar stay
 // ("「清除」只清除標籤篩選"; a retest found the stock emptied too).
 function drawFacets(){
  facetBar.replaceChildren();
  const topics=(result?.topics||[]).slice(0,14),sources=result?.sources||[],chosen=wire(query).source||'';
  if(query.topic||query.source){facetBar.append(chip('Clear',false,()=>setValues({topic:null,source:null})));}
  for(const s of sources){const on=chosen===s.key;
   facetBar.append(chip(s.name+' ('+s.count+')',on,()=>setValues({source:on?null:s.key}),kindName(s.kind)));}
  if(sources.length&&topics.length)facetBar.append(el('span','nm-sep','·'));
  for(const x of topics){const on=(query.topic||'').toLowerCase()===x.topic.toLowerCase();
   facetBar.append(chip('#'+x.topic+' ('+x.count+')',on,()=>setValues({topic:on?null:x.topic}),t('Topic')));}
  facetBar.hidden=!facetBar.children.length;  // the confined frame offers children, not childElementCount
 }

 // --- one story ----------------------------------------------------------------------------------------------------
 function drawStory(s,pane){
  pane.replaceChildren();
  const head=el('div','nm-head'),title=el('h3','',s.title),kind=el('span','nm-chip',kindName(s.source?.kind));kind.dataset.kind=s.source?.kind||'';
  head.append(title,kind);
  const actions=el('div','nm-actions');
  if(s.url&&typeof bridge.openLink==='function'){const open=btn('Open article');open.title=s.url;
   open.addEventListener('click',()=>{under(()=>bridge.openLink(s.url)).catch(failed);});actions.append(open);}
  // An older Terminal can't open a page for the view: it shows the address to copy.
  else if(s.url){const address=el('span','nm-address',s.url);address.title=s.url;actions.append(address);}
  for(const code of (s.instruments||[]).slice(0,12)){
   const stock=btn(code,'nm-stock');stock.title=t('Follow')+' '+code;stock.setAttribute('aria-pressed',String(code===query.instrument));
   if(!snapshot)stock.addEventListener('click',()=>{setValues({instrument:code}).catch(failed);});
   actions.append(stock);
  }
  const fields=[{label:t('Time'),value:s.publishedAt,kind:'datetime'},{label:t('Source'),value:s.source?.name||''},
   s.publisher?{label:t('Publisher'),value:s.publisher}:null,
   (s.instruments||[]).length?{label:t('Stocks'),value:s.instruments.join(', ')}:null,
   s.clause?{label:t('Clause'),value:s.clause}:null,s.eventAt?{label:t('Event date'),value:s.eventAt}:null,
   (s.feedTags||[]).length?{label:t('Feed tags'),value:s.feedTags.join(', ')}:null];
  const groups=[{label:t('Story'),fields}];
  if((s.tags||[]).length)groups.push({label:t('Tags'),fields:s.tags.map(x=>({label:'#'+x.tag,
   value:x.by.map(b=>[f(t('Tagged by {0}'),b.analyst||t('Analyst')),b.members.map(m=>m.name||m.code).filter(Boolean).join(', ')].filter(Boolean).join(': ')).join(' · ')}))});
  const facts=el('div');facts.innerHTML=kit.fieldsMarkup(groups,{locale:context.locale,timezone:context.timezone,format:context.format});
  const body=el('div','nm-text',texts.get(s.key)||s.summary||'');
  pane.append(head,actions,facts,el('h4','',t('Text')),body);
  // An article Local RSS keeps has its whole text there; other sources' stories carry their summary. One that couldn't be
  // read isn't asked for again by a new language.
  if(s.source?.kind==='rss'&&s.feed&&s.id&&!texts.has(s.key)&&!snapshot){
   if(!carried)call('rss_article',{feed:s.feed,id:s.id}).then(r=>{const text=r.article?.content||r.article?.summary||'';texts.set(s.key,text);
    if(list.selectedKey()===s.key&&!disposed)body.textContent=text||t('No text kept for this story.');}).catch(()=>{});
  }else if(!body.textContent)body.textContent=t('No text kept for this story.');
 }

 // --- a news alert in Local Alerts -------------------------------------------------------------------------------
 // `more`: what an AI app names itself. The rest is the query bar's now, not what the stories shown were asked for.
 async function addAlert(origin,more={}){
  live();
  const stop=answered.wait('Adding… {0} s');
  try{
   try{page=queryOf(await pageValues());}catch{}
   const input={...page,...more};
   const parameters={...Object.fromEntries(['instrument','topic','words'].filter(k=>input[k]).map(k=>[k,input[k]])),
    language:context.locale||'en',origin,...(input.name?{name:input.name}:{})};
   const answer=await call('rss_news_alert',parameters);
   const a=answer.alert||{},name=a.name||[a.symbol,a.condition?.tag&&'#'+a.condition.tag,a.condition?.words].filter(Boolean).join(' ')||t('News');
   stop();answered.note([['Alert added: {0}',name],['Kept by {0}',answer.place||'Local Alerts']]);
   return {added:name,kept_by:answer.place||'Local Alerts',condition:a.condition||{},stock:a.symbol||''};
  }catch(error){stop();failed(error);throw Error(say(error.message));}
 }
 alertButton.addEventListener('click',()=>{addAlert('view').catch(()=>{});});
 // Refresh reads again now, also while a read is under way: that one gives way.
 refreshButton.addEventListener('click',()=>{answered.clear();load();});

 // --- what an AI app may do (monitor_release.py VIEW_ACTIONS): each runs the steps a click runs ------------------
 const summary=s=>({headline:s.title,time:s.publishedAt,source:s.source?.name||'',kind:s.source?.kind||'',
  ...(s.instruments?.length?{stocks:s.instruments}:{}),...(s.tags?.length?{tags:s.tags.map(x=>x.tag)}:{})});
 function findStory(name){
  const wanted=String(name||'').trim().toLowerCase(),rows=result?.stories||[];
  const found=rows.find(s=>s.title.toLowerCase()===wanted)||rows.find(s=>s.title.toLowerCase().includes(wanted));
  if(!found)throw Error(f(t('No story named "{0}".'),name));
  return found;
 }
 const actions={
  describe:async()=>{
   if(!snapshot&&!result)await load(true);
   const open=list.selected();
   return {query:wire(query),stories:(result?.stories||[]).slice(0,50).map(summary),matched:result?.matched??0,
    sources:(result?.sources||[]).map(s=>({name:s.name,key:s.key,kind:s.kind,count:s.count})),
    topics:(result?.topics||[]).map(x=>({topic:x.topic,count:x.count})),...(open?{open:summary(open)}:{}),
    ...(result?.notes?.length?{notes:result.notes}:{})};
  },
  show:async input=>{
   live();
   const values={};for(const key of ['instrument','topic','source','words','when'])if(key in input)values[key]=input[key]===''?null:input[key];
   if(Object.keys(values).length)await setValues(values);
   if(input.story){const s=findStory(input.story);list.select(s.key);
    const text=s.source?.kind==='rss'&&s.feed?(await call('rss_article',{feed:s.feed,id:s.id}).then(r=>r.article?.content||r.article?.summary||'').catch(()=>s.summary)):s.summary;
    return {opened:{...summary(s),url:s.url||'',text:String(text||'').slice(0,4000)}};}
   return {query:wire(query),matched:result?.matched??0,stories:(result?.stories||[]).slice(0,50).map(summary)};
  },
  follow_stock:async input=>{live();const before=query.instrument||'';await setValues({instrument:String(input.stock).toUpperCase()});
   return {stock:query.instrument,matched:result?.matched??0,undo:{action:'show',input:{instrument:before}}};},
  refresh:async()=>{live();await load(true);return {matched:result?.matched??0,checked_at:result?.checked_at};},
  add_news_alert:async input=>addAlert('ai',input),
 };
 try{for(const [name,fn] of Object.entries(actions))bridge.actions?.handle?.(name,fn);}catch{}
 list.handleActions(bridge.actions,{find:'find_stories',open:'open_stories'});

 // --- start --------------------------------------------------------------------------------------------------------
 drawBar();facetBar.hidden=true;
 if(snapshot){reading.note([['This view shows a snapshot; switch it to live content first.']]);}
 // Drawn again in another language, with what was read shown as it was.
 else if(carried){
  drawFacets();fill();carried=false;answered.note(...before.noted[0]);reading.note(...before.noted[1]);
  facetBar.scrollLeft=before.scroll.facets;list.panes.rows.scrollTop=before.scroll.rows;list.panes.detail.scrollTop=before.scroll.detail;
  schedule();watchTimer=setTimeout(watch,WATCH_MS);
 }
 else pageValues().then(values=>{query=page=queryOf(values);tidy(values);}).catch(()=>{query=page=queryOf({});})
  .finally(()=>{if(disposed)return;drawBar();load();watchTimer=setTimeout(watch,WATCH_MS);});
 return {
  /** A read or a change under way, which drawing the page again would cut off. */
  busy:()=>asking>0,
  /** Takes the page away; answers what it held, for the page that takes its place. */
  dispose(){
   const held={result,query,asked,shownFor,texts,noted:[answered.noted(),reading.noted()],help:!helpPanel.hidden,list:list.state(),
    scroll:{facets:facetBar.scrollLeft,rows:list.panes.rows.scrollTop,detail:list.panes.detail.scrollTop}};
   disposed=true;clearTimeout(watchTimer);clearTimeout(refreshTimer);current?.end(ENDED);list.dispose();return held;
  }};
}
/** The page, following the Terminal's theme at once, and its language as soon as nothing under way or being typed would be
 * cut off: it is then drawn again in it. */
function open(root,bridge){
 let context={...(bridge.context||{})},shown=chinese(context),view=mount(root,bridge,context),timer=null,typed=null;
 const theme=()=>{root.dataset.theme=context.theme||'light';};
 // A field typed in, until its value is committed (Enter) or the person leaves it (blur: text put back as it was gives no change).
 const typing=()=>{try{return !!typed&&typed.isConnected;}catch{return false;}};
 const left=()=>{const was=typed;typed=null;try{was?.removeEventListener?.('blur',left);}catch{}};
 const enter=event=>{if(typed===event.target)return;left();typed=event.target;typed?.addEventListener?.('blur',left);};
 const fields=[['input',enter],['change',left]];
 const follow=()=>{
  timer=null;if(chinese(context)===shown)return;
  if(typing()||view.busy()){timer=setTimeout(follow,1000);return;}
  shown=chinese(context);view=mount(root,bridge,context,view.dispose());
 };
 const onContext=event=>{context={...context,...(event.detail||{})};theme();if(timer===null)follow();};
 theme();for(const [type,heard] of fields)root.addEventListener(type,heard);
 document.addEventListener('phemacast:context',onContext);
 return ()=>{clearTimeout(timer);for(const [type,heard] of fields)root.removeEventListener(type,heard);
  document.removeEventListener('phemacast:context',onContext);view.dispose();};
}
const bridge=globalThis.phemacastAgentView;
if(bridge&&typeof document!=='undefined'){const root=document.querySelector('#news-monitor');if(root)globalThis.disposeNewsMonitor=open(root,bridge);}
})();
