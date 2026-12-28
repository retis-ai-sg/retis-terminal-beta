/* Local Alerts' Briefings tab (release 0.3 #3): messages at set times, summarizing the sentiment Local Analyst keeps.
   The list's first entry, New briefing, opens the briefing form in the detail pane (phemacast's declarative controls,
   its values this window's page values), with Create briefing under it; a briefing's Change draws the same form in its
   own detail, with Save changes and Cancel. "Read my words" turns the person's sentence into a draft: it fills the form
   and shows what it understood with the next three runs; only the person's Create briefing makes one. An AI app may fill
   the same draft (draft_briefing) and never makes, sends or removes one. The release puts this script before alerts.js,
   which mounts it. */
(()=>{
'use strict';
const WEEK=['mon','tue','wed','thu','fri','sat','sun'];
const HOURS=[6,12,24,72];
const MARKET='TW';
const ZONES=['Asia/Taipei','Asia/Hong_Kong','Asia/Shanghai','Asia/Singapore','Asia/Tokyo','Europe/London','Europe/Paris',
 'America/New_York','America/Chicago','America/Los_Angeles','UTC'];
const WEEK_EN={mon:'Mon',tue:'Tue',wed:'Wed',thu:'Thu',fri:'Fri',sat:'Sat',sun:'Sun'};
// The form's Days and Window, as it names them.
const DAYS=[['every_day','Every day'],['weekdays','Weekdays (Mon to Fri)'],['days_of_week','Chosen days of the week'],
 ['trading_days','Trading days (TWSE, TPEx)'],['dates','Chosen dates']];
const HOURS_TEXT={6:'6 hours',12:'12 hours',24:'1 day',72:'3 days'};
const RUN_STATE={sent:'On time',late:'Late',now:'Sent on request',missed:'Missed',failed:'Not sent'};
const FIELD={times:'Times',days:'Days',symbols:'Stocks'};
const KINDS=[['line',/\bline\b|賴/i],['email',/e-?mail|電子郵件|信箱|郵件/i],['phone',/\bphone\b|手機/i],
 ['desktop',/this computer|\bdesktop\b|這台電腦|電腦/i]];
const PLACE_EN={line:'LINE',email:'Email',phone:'Paired phone',desktop:'This computer'};
const ZH={'Briefings':'定時摘要','Create briefing':'建立定時摘要','Read my words':'讀取文字','Save changes':'儲存變更','New briefing':'新定時摘要',
 'Briefing':'定時摘要','Next run':'下次送出','Search briefings':'搜尋定時摘要','No briefings match.':'沒有符合的定時摘要。','No briefings yet.':'尚無定時摘要。',
 'Say it':'用一句話描述','Every trading day at 08:30, sentiment on 2330 and 2454':'每個交易日早上 8:30，給我 2330 和 2454 的情緒摘要',
 'e.g. 2330, 2454':'例如 2330, 2454','e.g. 08:30, 18:00':'例如 08:30, 18:00','e.g. 2027-01-04':'例如 2027-01-04','Optional':'選填',
 'Chosen days of the week':'選擇星期幾','Chosen dates':'指定日期','Days of the week':'星期幾','Dates':'指定日期','AI summary':'AI 摘要','Name':'名稱',
 'Loading briefings… {0} s':'載入定時摘要… {0} 秒','Reading your words… {0} s':'讀取文字… {0} 秒','Creating… {0} s':'建立中… {0} 秒',
 'Saving… {0} s':'儲存中… {0} 秒','Writing the briefing… {0} s':'撰寫摘要中… {0} 秒','Loading runs… {0} s':'載入送出紀錄… {0} 秒',
 'Reading the trading days… {0} s':'讀取交易日… {0} 秒','Briefing created':'已建立定時摘要','Briefing saved':'已儲存定時摘要','Scheduled':'已排定','Run now':'立即送出',
 'Remove this briefing and its runs?':'確定移除此定時摘要與其送出紀錄？','Sent: see Last run.':'已送出，請看「最近一次」。',
 'It is still being written. It shows under Last run when it is sent.':'仍在撰寫中，送出後會顯示在「最近一次」。',
 'When':'時間','What':'內容','Days':'哪幾天','Times':'時刻','Time zone':'時區','Until':'到期日','Next runs':'接下來','Stocks':'股票',
 'Every day':'每天','Weekdays (Mon to Fri)':'平日（週一至週五）','Trading days (TWSE, TPEx)':'交易日（上市、上櫃）',
 'Mon':'週一','Tue':'週二','Wed':'週三','Thu':'週四','Fri':'週五','Sat':'週六','Sun':'週日',
 'the last {0} h':'過去 {0} 小時','Written by':'撰寫','Local LLM, from the scores':'Local LLM，依分數撰寫',
 'A plain list of the scores':'分數清單','A plain list for now: Local LLM is not running':'目前為分數清單：Local LLM 未執行','Language':'語言',
 'English':'英文','Traditional Chinese':'繁體中文','this computer is now in {0}':'這台電腦目前在 {0}',
 'Trading days':'交易日','Known from':'已知自','Made from: {0}':'原始描述：{0}','Known until':'已知至','Fetched':'取得時間','Days off ahead':'接下來的休市日',
 'The market\'s schedule doesn\'t cover {0}, so these count as weekdays and may be days off.':'市場的開休市日期未涵蓋 {0}，這幾天以平日計算，可能是休市日。',
 'The market\'s schedule covers only {1} to {2}, not {0}, so these count as weekdays and may be days off.':'市場的開休市日期只涵蓋 {1} 至 {2}，未涵蓋 {0}，這幾天以平日計算，可能是休市日。',
 'Not known yet: it runs on weekdays, and its message says so.':'尚不清楚：以平日送出，訊息中會註明。',
 'Last run':'最近一次','Earlier runs':'較早的紀錄','Due':'應送出','Message':'內容','Scores':'分數','Scores: average (opinions)':'分數：平均（評分筆數）','Model':'模型',
 'On time':'準時','Late':'遲送','Sent on request':'手動送出','Missed':'未送出','none':'無評分',
 'No runs yet.':'尚未送出過。','Why a plain list':'為何是清單','Local LLM was not running':'Local LLM 未執行','Local LLM took too long':'Local LLM 逾時',
 'Local LLM gave no summary':'Local LLM 沒有產生摘要','Draft':'草稿','Read by Local LLM':'由 Local LLM 讀取','Discard draft':'捨棄草稿',
 'Nothing is made until you press Create briefing.':'按下「建立定時摘要」之前不會建立任何內容。',
 'Could not read: {0}. Fill it in below.':'無法讀出：{0}。請在下方填寫。','Draft ready: check it, then press Create briefing.':'草稿已完成：請確認後按「建立定時摘要」。',
 'Draft an AI app filled in':'AI 應用程式填寫的草稿','{0} is not linked in Retis Notify.':'尚未在 Retis 通知連結 {0}。',
 'Say what you want in Say it, such as: every trading day at 08:30, sentiment on 2330 and 2454.':'請在「用一句話描述」寫下需求，例如：每個交易日早上 8:30，給我 2330 和 2454 的情緒摘要。',
 '"{0}" is not a time. Write it as 08:30.':'「{0}」不是時刻，請寫成 08:30。','Type a time such as 08:30.':'請輸入時刻，例如 08:30。',
 'A briefing has at most {0} times a day.':'每個定時摘要每天最多 {0} 個時刻。','Tick the days of the week.':'請勾選星期幾。',
 'Type the dates as 2027-01-04.':'請輸入日期，例如 2027-01-04。','"{0}" is not a date. Write it as 2027-01-04.':'「{0}」不是日期，請寫成 2027-01-04。',
 'Type the stocks, such as 2330, 2454.':'請輸入股票，例如 2330, 2454。','A briefing has at most {0} stocks.':'每個定時摘要最多 {0} 檔股票。','Sentiment {0}':'情緒摘要 {0}',
 'Local Analyst: running':'本機分析師：執行中',
 'Local LLM: running':'Local LLM：執行中','Local LLM: not running':'Local LLM：未執行','Local Analyst: not running':'本機分析師：未執行',
 'Local LLM writes the summary.':'由 Local LLM 撰寫摘要。','Local LLM is not running, so the plain list is sent.':'Local LLM 未執行，改送分數清單。',
 'Its scores are what a briefing reads.':'定時摘要讀取它的分數。','Local Analyst is not running, so there are no scores to read.':'本機分析師未執行，沒有分數可讀。',
 'No briefing named "{0}".':'沒有名為「{0}」的定時摘要。','Two briefings are named "{0}"; name it as the list does.':'有兩個定時摘要名為「{0}」；請使用清單上的名稱。',
 'Summary and scores':'摘要與分數','Nothing left to run':'沒有接下來的時間'};
// What Local Alerts says of briefings (briefing_store.py, briefings.py), in a Chinese viewer's words.
const SAID_ZH={'That briefing no longer exists.':'這個定時摘要已不存在。','The schedule named no days.':'行事曆沒有列出任何日期。',
 'Briefings are not running in this Local Alerts.':'這個本機警示沒有執行定時摘要。',
 'No source you can use publishes this market\'s trading days.':'你可用的來源都沒有提供此市場的交易日。',
 'No Data Consultant plans the trading days for you.':'目前沒有資料顧問可為你規劃交易日資料。',
 // Why the Terminal refused a call after the view's Phema changed or closed (phemacast's composition channel), as its
 // host says them: the view shows a refused call's reason in its own note.
 'The selected Phema has changed or closed. Reload this view.':'所選的 Phema 已變更或關閉。請重新載入此畫面。',
 'The Phema did not finish initializing. Reload this view.':'Phema 尚未完成初始化。請重新載入此畫面。',
 'The Phema could not initialize.':'Phema 無法初始化。',
 'The Phema source mode changed. Reload this view.':'Phema 的來源模式已變更。請重新載入此畫面。',
 'The Phema changed. Reload this view before another operation.':'Phema 已變更。請先重新載入此畫面，再進行其他操作。',
 'The mounted parameters or generation changed. Reload this view before another operation.':'此畫面所用的參數已變更，或頁面已重新執行。請先重新載入此畫面，再進行其他操作。',
 'The Terminal did not apply the parameter values. Reload this view.':'終端未套用這些參數值。請重新載入此畫面。'};
const SAID_ZH_PATTERNS=[[/^You have (\d+) briefings, the most/,m=>'已有 '+m[1]+' 個定時摘要，已達上限。請先移除一個。'],
 [/^This computer doesn't know the time zone ([^ ]+)\.$/,m=>'這台電腦不認得時區 '+m[1]+'。'],
 [/^The trading days could not be read: ?(.*)$/,m=>'無法讀取交易日：'+m[1]]];
const HELP_EN='A briefing is a message at set times, sent from this computer while the Terminal is closed too. Choose New briefing at the top of the list '
 +'and write it in Say it, such as "every trading day at 08:30, sentiment on 2330 and 2454, send it to my email", and press Read my words: '
 +'the form fills in and a draft shows what was understood with the next three runs. Or fill the form yourself. Send to offers LINE and email '
 +'once they are linked in Retis Notify; until then the draft says which is not linked. Nothing is made until you press '
 +'Create briefing. A briefing\'s Change opens the same form in its detail; Save changes keeps what you changed. '
 +'At each time it reads the scores Local Analyst already keeps for your stocks over the Window; it never starts scoring and spends no points. '
 +'Local LLM writes a short summary from the scores alone, or the plain list is sent when Local LLM is not running or AI summary is off. '
 +'After this computer slept, the newest run is sent late if it is less than 12 hours old; older ones are listed as missed. '
 +'Each briefing keeps its own time zone. Trading days come from TWSE\'s market schedule, which your Terminal brings when this tab opens; '
 +'for a day it does not cover, weekdays are used and the message says so. Messages off this computer carry the summary and scores, never a headline.';
const HELP_ZH='定時摘要會在設定的時間從這台電腦送出訊息，Terminal 關閉時也一樣。選擇清單最上方的「新定時摘要」，在「用一句話描述」寫下需求，例如「每個交易日早上 8:30，給我 2330 和 2454 的情緒摘要，寄到我的電子郵件」，'
 +'再按「讀取文字」：表單會自動填好，並顯示草稿，包含讀到的內容與接下來三次送出時間。也可以自己填表單。LINE 與電子郵件要先在 Retis Notify 連結，「傳送到」才會列出；尚未連結時，草稿會說明哪一個沒有連結。按下「建立定時摘要」之前不會建立任何內容。'
 +'定時摘要的「修改」會在它的詳細資料中開啟同一份表單，按「儲存變更」保存修改。'
 +'每到時間，它會讀取本機分析師在期間內為這些股票保存的分數；它不會啟動評分，也不花點數。Local LLM 只依分數撰寫簡短摘要；Local LLM 未執行或關閉 AI 摘要時，改送分數清單。'
 +'電腦休眠後，最近一次若未超過 12 小時會遲送，更早的列為未送出。每個定時摘要保留自己的時區。交易日來自證交所的開休市日期，由你的 Terminal 在開啟此分頁時取得；'
 +'未涵蓋的日子以平日送出，並在訊息中註明。傳到電腦以外的訊息只含摘要與分數，不含新聞標題。';

function mount(api){
 // before: what the tab held when the page was drawn again in another language (its `dispose`).
 const {box,bridge,context,kit,t,f,el,btn,zh,snapshot,note,noteError,clear,clearOnRow,refusal,errorText,wording,serial,call,live,say,placeName,sendToOf,sendToGroup,sentFields,notifiedText,
  formValues,setValues,values,press,controls,pair,bound,choice,sendItems,offComputer,NEW,linked,before,keptOf}=api;
 const language=context.locale||'en',sep=zh?'、':', ';
 // draft: what Read my words (or an AI app) understood, shown in New briefing's detail. editing: the briefing whose detail
 // shows the form (Change), with its row as it was then and the New briefing form's values before it, which come back
 // after Save changes or Cancel. form: the briefing form drawn now, {top, body, briefing}.
 let disposed=false,listing=before?.listing||null,loaded=!!before?.loaded,draft=before?.draft||null,editing=before?.editing||null,form=null,removing=before?.removing||null,
  pending=null,loadingRuns='',runsLine=null,calendarAsked=!!before?.calendarAsked,calendarError=before?.calendarError||'',calendarSaid=null;  // calendarSaid: the page's own words for it, as `note` takes them
 const runs=new Map(before?.runs);
 const rows=()=>listing?.briefings||[];
 const options={locale:context.locale,format:context.format};

 // --- words ------------------------------------------------------------------------------------------------------
 const when=(value,zone)=>value?kit.timeText(value,{...options,timezone:zone||context.timezone}):'';
 // A run's time as its briefing reads it: the weekday, then the date and clock in the briefing's own zone.
 function runTime(value,zone){
  let day='';try{day=new Intl.DateTimeFormat(zh?'zh-TW':'en',{weekday:'short',timeZone:zone}).format(Date.parse(value))+' ';}catch{}
  return day+when(value,zone);
 }
 const day=value=>value?kit.timeText(value,{...options,kind:'date'}):'';
 // The next runs on days the kept schedule doesn't cover, as a field under them: they count as weekdays. It says which
 // days the schedule does cover: late in the year a market's schedule names only the next year, so it starts after them,
 // and its end alone reads as if they were known (#1167, #1102).
 function guessedField(runs,zone){
  if(!runs?.length)return null;
  const kept=listing?.calendars?.[MARKET]||{},days=runs.map(x=>runTime(x,zone)).join(sep);
  const value=kept.covered_from&&kept.covered_until
   ?f(t('The market\'s schedule covers only {1} to {2}, not {0}, so these count as weekdays and may be days off.'),days,day(kept.covered_from),day(kept.covered_until))
   :f(t('The market\'s schedule doesn\'t cover {0}, so these count as weekdays and may be days off.'),days);
  return {label:t('Trading days'),value,wide:true};
 }
 function daysText(w){
  if(w.days==='days_of_week')return WEEK.filter(d=>(w.weekdays||[]).includes(d)).map(d=>t(WEEK_EN[d])).join(sep);
  if(w.days==='dates')return (w.dates||[]).join(sep);
  return t({every_day:'Every day',weekdays:'Weekdays (Mon to Fri)',trading_days:'Trading days (TWSE, TPEx)'}[w.days]||'');
 }
 const few=symbols=>symbols.slice(0,2).join(', ')+(symbols.length>2?' +'+(symbols.length-2):'');
 const briefingName=b=>b.name||f(t('Sentiment {0}'),few(b.what?.symbols||[]))+' · '+(b.when?.times||[]).join(', ');
 const windowText=hours=>f(t('the last {0} h'),hours||24);
 const score=value=>{const n=Math.round(Number(value));return Number.isFinite(n)?(n>0?'+':'')+n:'';};
 const usesTradingDays=()=>rows().some(b=>b.when?.days==='trading_days')||draft?.draft?.when?.days==='trading_days';

 // --- layout -----------------------------------------------------------------------------------------------------
 const analystChip=el('span','al-chip al-briefing-part'),llmChip=el('span','al-chip al-briefing-part');
 // The draft card lives in New briefing's detail, between Read my words and the fields it filled.
 const card=el('section','al-draft'),writing=el('div','al-line'),calendarLine=el('div','al-line'),listBox=el('div','al-list-fill');
 for(const node of [card,writing,calendarLine])node.hidden=true;
 box.replaceChildren(writing,calendarLine,listBox);
 // The list's first entry, kept first in its own group whatever the sort: its detail is the form for a new briefing.
 const NEW_ROW=Object.freeze({id:NEW,name:t('New briefing'),isNew:true});
 const rowsOf=()=>snapshot?[]:[NEW_ROW,...rows().map(b=>editing&&b.id===editing.id?editing.row:b)];
 const list=kit.mountListDetail(listBox,{name:'briefings',onSelect:clearOnRow(),label:t('Briefings'),locale:context.locale,kept:keptOf(before?.list),start:before?.list,filter:t('Search briefings'),
  columns:[{key:'name',label:t('Briefing'),value:b=>briefingName(b)},
   {key:'next',label:t('Next run'),sort:'time',below:true,value:b=>b.isNew?null:b.next_runs?.[0]||null,
    text:b=>b.isNew?'':b.state==='paused'?t('Paused'):b.next_runs?.[0]?runTime(b.next_runs[0],b.when.zone):t('Nothing left to run')},
   {key:'created',label:t('Created'),hidden:true,sort:'time',value:b=>b.created_at||null}],
  sort:{key:'next',descending:false},key:b=>b.id,state:b=>b.isNew?NEW:b.state,itemName:b=>briefingName(b),
  group:b=>b.isNew?{key:NEW,label:t('New'),rank:0}:{key:'briefings',label:t('Briefings'),rank:1},
  search:b=>b.isNew?b.name:[briefingName(b),(b.what?.symbols||[]).join(' '),daysText(b.when),b.said].filter(Boolean).join(' '),
  empty:t('No briefings yet.'),none:t('No briefings match.'),
  detail:(b,pane)=>{if(b.isNew)drawNew(pane);else draw(b,pane);return ()=>{form=null;if(runsLine){runsLine.stop();runsLine=null;}};}});

 // --- the form: phemacast's declarative controls in the detail pane, its values this window's page values ----------
 const split=value=>String(value||'').split(/[,，、;；\s]+/).map(x=>x.trim()).filter(Boolean);
 const limits=()=>({times:4,symbols:20,...(listing?.limits||{})});
 // A Taiwan listing's bare code is one on TWSE (2330 → 2330.TW), as the reader of words takes it; 6488.TWO says TPEx.
 const symbolOf=text=>{const code=text.toUpperCase();return /^\d{4,6}[A-Z]?$/.test(code)?code+'.TW':code;};
 const symbolsOf=value=>[...new Set(split(value).map(symbolOf))];
 function clockOf(text){
  const m=/^(\d{1,2})[:：](\d{2})$/.exec(text);
  if(!m||Number(m[1])>23||Number(m[2])>59)throw refusal('"{0}" is not a time. Write it as 08:30.',text.slice(0,20));
  return m[1].padStart(2,'0')+':'+m[2];
 }
 function fromForm(v){
  const times=[...new Set(split(v.briefing_times).map(clockOf))].sort();
  if(!times.length)throw refusal('Type a time such as 08:30.');
  if(times.length>limits().times)throw refusal('A briefing has at most {0} times a day.',limits().times);
  const days=['every_day','weekdays','days_of_week','trading_days','dates'].includes(v.briefing_days)?v.briefing_days:'weekdays';
  const rule={times,days,zone:v.briefing_zone||listing?.zone||context.timezone||'UTC'};
  if(days==='days_of_week'){rule.weekdays=WEEK.filter(d=>(v.briefing_weekdays||[]).includes(d));if(!rule.weekdays.length)throw refusal('Tick the days of the week.');}
  if(days==='dates'){
   rule.dates=[...new Set(split(v.briefing_dates))];if(!rule.dates.length)throw refusal('Type the dates as 2027-01-04.');
   const wrong=rule.dates.find(d=>!/^\d{4}-\d{2}-\d{2}$/.test(d)||!Number.isFinite(Date.parse(d+'T00:00:00Z')));
   if(wrong)throw refusal('"{0}" is not a date. Write it as 2027-01-04.',wrong.slice(0,20));rule.dates.sort();
  }
  if(days==='trading_days')rule.market=MARKET;
  if(/^\d{4}-\d{2}-\d{2}/.test(String(v.briefing_until||'')))rule.until=String(v.briefing_until).slice(0,10);
  const symbols=symbolsOf(v.briefing_symbols);
  if(!symbols.length)throw refusal('Type the stocks, such as 2330, 2454.');
  if(symbols.length>limits().symbols)throw refusal('A briefing has at most {0} stocks.',limits().symbols);
  const hours=HOURS.includes(Number(v.briefing_hours))?Number(v.briefing_hours):24;
  return {name:String(v.briefing_name||'').trim().slice(0,80),when:rule,what:{recipe:'sentiment_summary',symbols,hours,ai:v.briefing_ai!==false}};
 }
 // What the form shows for a briefing or a draft. A part nothing was read for is emptied, so it isn't taken by mistake.
 function formOf({when:w={},what={},name}){
  const values={briefing_times:(w.times||[]).join(', '),briefing_symbols:(what.symbols||[]).join(', '),
   briefing_weekdays:WEEK.filter(d=>(w.weekdays||[]).includes(d)),briefing_dates:(w.dates||[]).join(', '),briefing_until:w.until||'',briefing_zone:!w.zone||w.zone===listing?.zone?'':w.zone};
  if(w.days)values.briefing_days=w.days;
  if(what.hours)values.briefing_hours=what.hours;
  if(typeof what.ai==='boolean')values.briefing_ai=what.ai;
  if(typeof name==='string')values.briefing_name=name;
  return values;
 }
 const BRIEFING_KEYS=['briefing_text','briefing_name','briefing_times','briefing_days','briefing_weekdays','briefing_dates','briefing_until','briefing_zone',
  'briefing_symbols','briefing_hours','briefing_ai','briefing_deliver','briefing_style'];
 // Time zone lists this computer's (its name beside it), then the common ones and any a briefing or the value uses.
 function zoneItems(value){
  const own=listing?.zone||'UTC',used=[...rows().map(b=>b.when?.zone),value].filter(Boolean);
  return [{value:'',text:t('This computer')+' · '+own},...[...new Set([...ZONES,...used])].filter(z=>z!==own).slice(0,38).map(z=>({value:z,text:z}))];
 }
 const sayControls=()=>pair('briefing_text','Say it',{type:'textBox',...bound('text','briefing_text'),
  placeholderText:'Every trading day at 08:30, sentiment on 2330 and 2454',maxLength:300});
 // The fields a briefing takes; the days of the week or the dates only when Days asks for them, and what a message off
 // this computer may say only when Send to names somewhere off it.
 function briefingControls(v){
  const days=v.briefing_days;
  return [
   ...pair('briefing_symbols','Stocks',{type:'textBox',...bound('text','briefing_symbols'),placeholderText:'e.g. 2330, 2454',maxLength:840}),
   ...pair('briefing_times','Times',{type:'textBox',...bound('text','briefing_times'),placeholderText:'e.g. 08:30, 18:00',maxLength:60}),
   ...choice('briefing_days','Days',DAYS.map(([value,text])=>({value,text:t(text)}))),
   ...(days==='days_of_week'?pair('briefing_weekdays','Days of the week',{type:'checkedListBox',...bound('checkedValues','briefing_weekdays'),
    items:WEEK.map(d=>({value:d,text:t(WEEK_EN[d])}))}):[]),
   ...(days==='dates'?pair('briefing_dates','Dates',{type:'textBox',...bound('text','briefing_dates'),placeholderText:'e.g. 2027-01-04',maxLength:600}):[]),
   ...pair('briefing_until','Until',{type:'dateTimePicker',format:'short',...bound('value','briefing_until')}),
   ...choice('briefing_zone','Time zone',zoneItems(v.briefing_zone)),
   ...choice('briefing_hours','Window',HOURS.map(value=>({value,text:t(HOURS_TEXT[value])}))),
   {type:'label',name:'briefing_ai_label',text:''},{type:'checkBox',name:'briefing_ai',text:'AI summary',...bound('checked','briefing_ai')},
   ...pair('briefing_name','Name',{type:'textBox',...bound('text','briefing_name'),placeholderText:'Optional',maxLength:80}),
   ...pair('briefing_deliver','Send to',{type:'checkedListBox',...bound('checkedValues','briefing_deliver'),items:sendItems(v.briefing_deliver)}),
   ...(offComputer(v.briefing_deliver)?choice('briefing_style','Off this computer',[{value:'short',text:t('Summary and scores')},{value:'none',text:t('Content-free')}]):[])];
 }
 // A gesture's values go to the Terminal. Days and Send to change the fields shown, so the form is drawn again; a draft
 // follows what changed.
 async function changed(set){
  clear();
  try{await setValues(set);if('briefing_days' in set||'briefing_deliver' in set)drawForm();follow().catch(()=>{});}catch(error){noteError(error);}
 }
 // Whether the person is typing in the form (controls-entry.mjs keeps it: the confined frame has no activeElement). It
 // is drawn again now when they aren't, else once they leave it; while they type, only the form shows, so only it waits.
 const typing=()=>!!form&&controls.typingIn(form.top,form.body);
 const formAgain=()=>{if(!disposed)drawForm();};
 const formSoon=()=>{if(typing())controls.afterTyping(form.body,formAgain);else drawForm();};
 const redrawSoon=()=>{if(removing)return;if(typing())controls.afterTyping(form.body,formAgain);else list.redraw();};
 // The briefing form into a new pane (New briefing's has Say it on top), or again into the form drawn now.
 function drawForm(parts=null){
  if(parts)form=parts;
  if(!form)return;
  const v=values(),options={values:v,onValues:changed,translate:t};
  if(form.top)controls.renderControls(form.top,sayControls(),options);
  controls.renderControls(form.body,briefingControls(v),options);
 }
 function drawNew(pane){
  pane.replaceChildren();
  const head=el('div','al-head');head.append(el('h3','',t('New briefing')));
  const top=el('div','al-form'),body=el('div','al-form');
  const reading=el('div','al-actions'),read=btn('Read my words');press(read,()=>readWords());reading.append(read);
  const actions=el('div','al-actions'),create=btn('Create briefing','al-primary');press(create,()=>save());actions.append(create);
  pane.append(head,top,reading,card,body,actions);drawForm({top,body,briefing:null});drawCard();
 }

 // --- reading ----------------------------------------------------------------------------------------------------
 // What the detail says beside the briefing itself; the kit draws it again only when the briefing changed.
 const around=value=>JSON.stringify([value?.calendars,!!value?.llm,value?.zone]);
 // Of these, an open form shows only this computer's time zone (zoneItems), so it is drawn again only when that changed.
 // The trading days the Terminal hands over a moment after the tab opens change nothing in it, so it isn't drawn again
 // for them.
 const aroundForm=value=>JSON.stringify([value?.zone]);
 function take(value){
  const changed=form?aroundForm(value)!==aroundForm(listing):around(value)!==around(listing);listing=value;loaded=true;
  // A briefing removed while its form was open: the New briefing form gets its values back.
  if(editing&&!rows().some(b=>b.id===editing.id)){const was=editing;editing=null;setValues(was.before).catch(()=>null);}
  list.update(rowsOf(),{detail:true});if(changed)redrawSoon();
  tellChips(value);settle();
 }
 function tellChips(value){
  analystChip.textContent=t(value.analyst?'Local Analyst: running':'Local Analyst: not running');analystChip.dataset.state=value.analyst?'live':'none';
  analystChip.title=t(value.analyst?'Its scores are what a briefing reads.':'Local Analyst is not running, so there are no scores to read.');
  llmChip.textContent=t(value.llm?'Local LLM: running':'Local LLM: not running');llmChip.dataset.state=value.llm?'live':'';
  llmChip.title=t(value.llm?'Local LLM writes the summary.':'Local LLM is not running, so the plain list is sent.');
 }
 async function reload(first=false){
  if(snapshot||disposed)return;
  const stop=first||!loaded?list.wait(t('Loading briefings… {0} s')):null;
  try{take(await call('alerts_briefings',{language}));}
  catch(error){if(stop)stop();if(stop)list.note(errorText(error),true);else noteError(error,true);return;}
  await follow().catch(()=>{});
 }
 // Run now waits for its run, counting the seconds where it will show; the poll is quick until then.
 function settle(){
  if(!pending)return;
  const b=rows().find(x=>x.id===pending.id),done=!b||(b.last?.run||0)!==pending.last,long=Date.now()-pending.at>150000;
  if(!done&&!long){clearTimeout(pending.timer);pending.timer=setTimeout(()=>reload(),2000);return;}
  pending.line.stop();clearTimeout(pending.timer);pending=null;writing.hidden=true;
  if(b)note(w=>w.t(done?'Sent: see Last run.':'It is still being written. It shows under Last run when it is sent.'));
 }

 // --- trading days (B8): the person's Terminal hands them over when the kept ones are old ----------------------------
 async function calendar(force=false){
  const kept=listing?.calendars?.[MARKET];
  if(snapshot||disposed||!kept||(!force&&(calendarAsked||!kept.stale)))return;
  calendarAsked=true;calendarError='';calendarSaid=null;calendarLine.replaceChildren();calendarLine.hidden=false;
  const line=kit.waitingLine(calendarLine,t('Reading the trading days… {0} s'),context.locale);
  try{const answer=await call('alerts_briefing_calendar',{market:MARKET,...(force?{force:true}:{})});calendarError=answer.error||answer.calendar?.error||'';}
  catch(error){calendarError=error.message;calendarSaid=error.said;}
  line.stop();calendarLine.hidden=true;
  // Who uses no trading days needn't hear that they couldn't be read.
  if(calendarError&&usesTradingDays()){calendarLine.textContent=t('Trading days')+(zh?'：':': ')+say(calendarError);calendarLine.hidden=false;}
  if(disposed)return;
  await reload();
  // A draft on screen was worked out before these days came.
  if(draft?.draft.when?.days==='trading_days')await follow(true).catch(()=>{});
 }

 // --- a draft: the person's words, or an AI app's, in the form with its next runs ------------------------------------
 const keyOf=value=>JSON.stringify([value.when,value.what]);
 function drawCard(){
  card.replaceChildren();card.hidden=!draft;
  if(!draft)return;
  const {draft:d,missing,next_runs:next=[]}=draft,w=d.when||{},what=d.what||{};
  const head=el('div','al-head');head.append(el('h3','',t(draft.byAI?'Draft an AI app filled in':'Draft')));
  if(draft.read_by==='llm')head.append(el('span','al-chip',t('Read by Local LLM')));
  const facts=el('div');
  facts.innerHTML=kit.fieldsMarkup([{label:'',fields:[{label:t('When'),value:[w.days?daysText(w):'',(w.times||[]).join(', ')].filter(Boolean).join(' · ')},
   {label:t('Time zone'),value:w.zone},{label:t('Until'),value:w.until,kind:'date'},{label:t('Stocks'),value:(what.symbols||[]).join(', ')},
   {label:t('Window'),value:windowText(what.hours)},{label:t('Next runs'),value:next.map(x=>runTime(x,w.zone)),wide:true},guessedField(draft.next_guessed,w.zone)]}],options);
  const says=[];
  if(missing.length)says.push(el('p','al-error',f(t('Could not read: {0}. Fill it in below.'),missing.map(x=>t(FIELD[x]||x)).join(sep))));
  for(const kind of draft.unlinked||[])says.push(el('p','al-error',f(t('{0} is not linked in Retis Notify.'),t(PLACE_EN[kind]))));
  const actions=el('div','al-actions'),drop=btn('Discard draft');
  press(drop,()=>{draft=null;drawCard();note('');});
  actions.append(drop,el('span','al-said',t('Nothing is made until you press Create briefing.')));
  card.append(...[head,draft.said?el('p','al-said',(zh?'「':'“')+draft.said+(zh?'」':'”')):null,...says,facts,actions].filter(Boolean));
 }
 // The card follows the form: when the person changes it, what is understood and the next runs are worked out again.
 async function follow(again=false){
  if(!draft||editing||snapshot||disposed)return;
  let now;try{now=fromForm(values());}catch{return;}
  if(!draft||(!again&&keyOf(now)===draft.key))return;
  const answer=await call('alerts_briefing_draft',{when:now.when,what:now.what,language});
  if(!draft||disposed)return;
  draft={...draft,...answer,said:draft.said,read_by:draft.read_by,key:keyOf(now)};drawCard();
 }
 // The places the person's own words name, as the form's Send to takes them; a kind with none linked is said.
 function placesIn(text){
  const kinds=KINDS.filter(([,said])=>said.test(text)).map(([kind])=>kind),deliver=[],unlinked=[];
  for(const kind of kinds){
   if(kind==='desktop'||kind==='phone'){deliver.push(kind);continue;}
   const found=linked().filter(d=>d.kind===kind);if(found.length)deliver.push(...found.map(d=>d.id));else unlinked.push(kind);
  }
  return {deliver:deliver.slice(0,12),unlinked};
 }
 // The draft in the form (drawn again with it) and its card under Read my words.
 async function show(answer,{said='',name,byAI=false,deliver,unlinked}={}){
  const filled=formOf({...answer.draft,...(typeof name==='string'?{name}:{})});
  if(deliver?.length)filled.briefing_deliver=deliver;
  await setValues(filled);
  let key='';try{key=keyOf(fromForm(values()));}catch{}
  draft={...answer,said,byAI,unlinked,key};drawForm();drawCard();
  if(answer.draft.when?.days==='trading_days')calendar().catch(()=>{});
 }
 async function readWords(){
  // From the press: the last field may still be on its way to the Terminal.
  await serial(async()=>{
   live();const v=await formValues();
   const text=String(v.briefing_text||'').replace(/\s+/g,' ').trim().slice(0,300);
   if(!text)throw refusal('Say what you want in Say it, such as: every trading day at 08:30, sentiment on 2330 and 2454.');
   const held=symbolsOf(v.briefing_symbols).slice(0,limits().symbols);
   const answer=await call('alerts_briefing_draft',{text,language,...(v.briefing_zone?{zone:v.briefing_zone}:{}),...(held.length?{symbols:held}:{})});
   await show(answer,{said:text,...placesIn(text)});
   note(answer.missing.length?'':w=>w.t('Draft ready: check it, then press Create briefing.'));
  },'Reading your words… {0} s');
 }

 // --- making and changing one: the person's own buttons ---------------------------------------------------------------
 async function save(){
  await serial(async()=>{
   // What the form shows is checked at once (a time like 25:00); what is made is what the Terminal keeps, once saved.
   live();fromForm(values());const v=await formValues();
   const made=fromForm(v),sendTo=sendToOf({deliver:v.briefing_deliver,style:v.briefing_style},false);
   const said=draft?.said||'';
   const answer=await call('alerts_briefing_add',{...(made.name?{name:made.name}:{}),when:made.when,what:made.what,...sendTo,language,
     ...(said?{said:said.slice(0,200)}:{}),origin:{kind:draft?.byAI?'ai':'view'}});
   draft=null;drawCard();await reload();list.select(answer.briefing.id);
   const next=answer.briefing.next_runs?.[0];
   note(w=>w.t('Briefing created')+': '+w.briefingName(answer.briefing)+(next?' · '+w.t('Next run')+' '+w.runTime(next,answer.briefing.when.zone):''));
   if(made.when.days==='trading_days')calendar().catch(()=>{});
  },'Creating… {0} s');
 }
 // Change: the briefing's values in the form, in its own detail, until Save changes or Cancel puts the New briefing form back.
 const startEditing=b=>serial(async()=>{
  live();
  const before=editing?editing.before:Object.fromEntries(BRIEFING_KEYS.map(key=>[key,values()[key]]));
  editing={id:b.id,row:b,before};
  await setValues({...formOf({...b,name:b.name||''}),briefing_deliver:b.deliver?.length?[...b.deliver]:['desktop','phone'],briefing_style:b.style==='none'?'none':'short'});
  list.redraw();
 },null);
 async function endEditing(){
  const was=editing;editing=null;
  if(was)await setValues(was.before);
 }
 const changeBriefing=b=>serial(async()=>{
  live();fromForm(values());const v=await formValues();
  const made=fromForm(v),sendTo=sendToOf({deliver:v.briefing_deliver,style:v.briefing_style},false);
  const answer=await call('alerts_briefing_change',{id:b.id,fields:{name:made.name,when:made.when,what:{...b.what,...made.what},...sendTo}});
  await endEditing();await reload();list.select(b.id);list.redraw();note(w=>w.t('Briefing saved')+': '+w.briefingName(answer.briefing));
  if(made.when.days==='trading_days')calendar().catch(()=>{});
 },'Saving… {0} s');
 const cancelEditing=b=>serial(async()=>{await endEditing();list.update(rowsOf(),{detail:true});list.redraw();note(w=>w.f(w.t('Changes to {0} were not saved.'),w.briefingName(b)));});
 // Its seconds count from the press, where the run will show (#1169: nothing showed for 15 s until Local Alerts had
 // taken the run).
 function runNow(b){
  if(pending?.id===b.id)return;  // it is being written already
  if(pending){pending.line.stop();clearTimeout(pending.timer);}
  writing.replaceChildren();writing.hidden=false;
  const line=kit.waitingLine(writing,t('Writing the briefing… {0} s'),context.locale),mine=()=>pending?.line===line;
  pending={id:b.id,last:b.last?.run||0,at:Date.now(),timer:null,line};
  serial(async()=>{
   try{await call('alerts_briefing_run',{id:b.id});}
   catch(error){if(mine()){line.stop();clearTimeout(pending.timer);pending=null;writing.hidden=true;}throw error;}
   if(mine()){clearTimeout(pending.timer);pending.timer=setTimeout(()=>reload(),1200);}
  },null);
 }

 // --- one briefing -------------------------------------------------------------------------------------------------------
 const runText=r=>String(r.body||'').replace(/\s+/g,' ').trim();
 function scoresOf(r){
  const given=r.detail?.scores||[];
  return (r.detail?.symbols||[]).map(symbol=>{const row=given.find(x=>x.instrument===symbol);return symbol+' '+(row?.opinions?score(row.average)+' ('+row.opinions+')':t('none'));});
 }
 async function loadRuns(b){
  if(loadingRuns||disposed)return;
  loadingRuns=b.id;const key=b.last?.run||0;
  try{runs.set(b.id,{key,rows:(await call('alerts_briefing_runs',{id:b.id,limit:20})).runs||[]});}
  catch(error){runs.set(b.id,{key,rows:b.last?[b.last]:[],error});}
  loadingRuns='';if(!disposed&&!removing)list.redraw();
 }
 function draw(b,pane){
  pane.replaceChildren();removing=removing===b.id?removing:null;
  const head=el('div','al-head'),state=el('span','al-chip',t(b.state==='active'?'Scheduled':'Paused'));state.dataset.state=b.state==='active'?'live':'';
  head.append(el('h3','',briefingName(b)),state);
  // Being changed: the form in place of its detail, with Save changes and Cancel under it.
  if(editing?.id===b.id&&!snapshot){
   const body=el('div','al-form'),actions=el('div','al-actions'),save=btn('Save changes','al-primary'),cancel=btn('Cancel');
   press(save,()=>changeBriefing(b));press(cancel,()=>cancelEditing(b));actions.append(save,cancel);
   pane.append(head,body,actions);drawForm({top:null,body,briefing:b});return;
  }
  const actions=el('div','al-actions'),act=(text,fn,cls)=>{const n=press(btn(text,cls),fn);actions.append(n);};
  if(!snapshot){
   if(removing===b.id){
    actions.append(el('span','al-said',t('Remove this briefing and its runs?')));
    act('Yes, remove',()=>{removing=null;serial(async()=>{await call('alerts_briefing_remove',{id:b.id});await reload();note(w=>w.t('Removed')+': '+w.briefingName(b));},null);},'al-danger');
    act('Cancel',()=>{removing=null;list.redraw();});
   }else{
    act('Run now',()=>runNow(b));
    act(b.state==='active'?'Pause':'Resume',()=>serial(async()=>{await call(b.state==='active'?'alerts_briefing_pause':'alerts_briefing_resume',{id:b.id});
     await reload();note(w=>w.t(b.state==='active'?'Paused':'Resumed')+': '+w.briefingName(b));},null));
    act('Change',()=>startEditing(b));act('Remove',()=>{removing=b.id;list.redraw();},'al-danger');
   }
  }
  const w=b.when||{},what=b.what||{},own=listing?.zone,kept=listing?.calendars?.[MARKET]||{};
  const groups=[{label:t('When'),fields:[{label:t('Days'),value:daysText(w)},{label:t('Times'),value:(w.times||[]).join(', ')},
    {label:t('Time zone'),value:w.zone+(own&&own!==w.zone?' · '+f(t('this computer is now in {0}'),own):'')},{label:t('Until'),value:w.until,kind:'date'},
    {label:t('Next runs'),value:b.state==='paused'?t('Paused'):b.next_runs?.length?b.next_runs.map(x=>runTime(x,w.zone)):t('Nothing left to run'),wide:true},guessedField(b.next_guessed,w.zone)]},
   {label:t('What'),fields:[{label:t('Stocks'),value:(what.symbols||[]).join(', ')},{label:t('Window'),value:windowText(what.hours)},
    {label:t('Written by'),value:t(what.ai===false?'A plain list of the scores':listing?.llm?'Local LLM, from the scores':'A plain list for now: Local LLM is not running')},
    what.min_confidence!=null?{label:t('Min confidence'),value:String(what.min_confidence)}:null,
    {label:t('Language'),value:t(/^zh/i.test(b.language||'')?'Traditional Chinese':'English')}]},sendToGroup(b,{full:'Summary and scores',short:'Summary and scores',none:'Content-free'})];
  if(w.days==='trading_days')groups.push({label:t('Trading days'),fields:kept.fetched_at?[{label:t('Source'),value:kept.source},{label:t('Known from'),value:kept.covered_from,kind:'date'},{label:t('Known until'),value:kept.covered_until,kind:'date'},
    {label:t('Fetched'),value:kept.fetched_at,kind:'datetime'},{label:t('Days off ahead'),value:(kept.days_off||[]).slice(0,8),wide:true}]
   :[{label:t('Trading days'),value:t('Not known yet: it runs on weekdays, and its message says so.')}]});
  const cached=runs.get(b.id),had=cached?.rows||(b.last?[b.last]:[]),last=had[0];
  // What it last said comes first: that is what a briefing is opened to read.
  if(last){
   const why=last.detail?.llm;
   groups.unshift({label:t('Last run'),fields:[{label:t('State'),value:t(RUN_STATE[last.state]||'Not sent')},{label:t('Due'),value:when(last.due,w.zone)},
    last.state==='missed'?null:{label:t('Sent'),value:when(last.ran,w.zone)},{label:t('Message'),value:runText(last),wide:true},
    last.detail?.scores?.length?{label:t('Scores: average (opinions)'),value:scoresOf(last),wide:true}:null,last.detail?.model?{label:t('Model'),value:last.detail.model}:null,
    why?{label:t('Why a plain list'),value:t(why==='no-llm'?'Local LLM was not running':why==='slow'?'Local LLM took too long':'Local LLM gave no summary')}:null,
    last.state==='missed'?null:{label:t('Notification'),value:notifiedText(last.delivered,last.sent)},
    ...(last.state==='missed'?[]:sentFields(last))]});
  }else groups.push({label:t('Last run'),fields:[{label:t('State'),value:t('No runs yet.')}]});
  // Each earlier run as a labelled field, its time and state over what it said (not a list of items to choose from).
  if(had.length>1)groups.push({label:t('Earlier runs'),fields:had.slice(1).map(r=>({label:when(r.due,w.zone)+' · '+t(RUN_STATE[r.state]||'Not sent'),value:runText(r),wide:true}))});
  const facts=el('div');facts.innerHTML=kit.fieldsMarkup(groups,{...options,timezone:context.timezone});
  // The words it was made from, said as such: its times or days may have changed since (#1169).
  pane.append(head,...(b.said?[el('p','al-said',f(t('Made from: {0}'),(zh?'「':'“')+b.said+(zh?'」':'”')))]:[]),actions,facts);
  if(b.last&&cached?.key!==b.last.run&&!snapshot){if(!cached)runsLine=kit.waitingLine(pane,t('Loading runs… {0} s'),context.locale);loadRuns(b);}
  else if(cached?.error)pane.append(el('p','al-error',errorText(cached.error)));
 }

 // --- what an AI app may do: read briefings and fill a draft; never make, send, change or remove one --------------------
 function find(name){
  const wanted=String(name||'').trim(),lower=wanted.toLowerCase();
  let found=rows().filter(b=>briefingName(b).toLowerCase()===lower);
  if(!found.length)found=rows().filter(b=>briefingName(b).toLowerCase().includes(lower));
  if(found.length===1)return found[0];
  throw Error(f(t(found.length?'Two briefings are named "{0}"; name it as the list does.':'No briefing named "{0}".'),wanted));
 }
 const runSummary=r=>({due:r.due,...(r.state==='missed'?{}:{sent:r.ran}),state:r.state,said:runText(r)});
 const summary=b=>({briefing:briefingName(b),state:b.state,when:b.when,stocks:b.what?.symbols||[],hours:b.what?.hours,ai_summary:b.what?.ai!==false,
  send_to:(b.deliver||[]).map(placeName),next_runs:b.next_runs||[],...(b.last?{last_run:runSummary(b.last)}:{})});
 const actions={
  draft_briefing:async input=>{
   live();if(!loaded)await reload();
   const given={};for(const key of ['times','days','weekdays','dates','until','zone'])if(input[key]!=null)given[key]=input[key];
   const text=String(input.text||'').replace(/\s+/g,' ').trim(),symbols=(input.stocks||[]).map(x=>symbolOf(String(x).trim())).filter(Boolean);
   if(!text&&!Object.keys(given).length&&!symbols.length)throw Error('Give the words, or the times, days and stocks.');
   const answer=await serial(async()=>{
    let result=text?await call('alerts_briefing_draft',{text,language,...(given.zone?{zone:given.zone}:{}),...(symbols.length?{symbols}:{})})
     :{draft:{when:{zone:given.zone||listing?.zone||'UTC'},what:{recipe:'sentiment_summary',hours:24,ai:true}},missing:[],next_runs:[],read_by:''};
    const rule={...result.draft.when,...given},what={...result.draft.what,...(symbols.length?{symbols:[...new Set(symbols)]}:{}),
     ...(input.hours?{hours:input.hours}:{}),...(typeof input.ai_summary==='boolean'?{ai:input.ai_summary}:{})};
    if(given.days==='trading_days')rule.market=MARKET;
    const ready=rule.times?.length&&rule.days;
    if(ready&&(Object.keys(given).length||symbols.length||input.hours||typeof input.ai_summary==='boolean'))
     result={...result,...await call('alerts_briefing_draft',{when:rule,...(what.symbols?.length?{what}:{}),language}),read_by:result.read_by};
    result={...result,draft:{...result.draft,when:ready?result.draft.when:rule,what:{...what,...(result.draft.what||{})}}};
    result.missing=[!rule.times?.length&&'times',!rule.days&&'days',!what.symbols?.length&&'symbols'].filter(Boolean);
    api.open();list.select(NEW);await show(result,{said:text,byAI:true,...(typeof input.name==='string'?{name:input.name}:{})});note('');
    return result;
   },'Reading your words… {0} s',true);
   return {draft:{when:answer.draft.when,stocks:answer.draft.what.symbols||[],hours:answer.draft.what.hours,ai_summary:answer.draft.what.ai!==false},
    next_runs:answer.next_runs,...(answer.next_guessed?.length?{may_be_days_off:answer.next_guessed}:{}),missing:answer.missing,made:false,
    next:'The draft is in the New briefing form. The person checks it, chooses where it goes in Send to, and presses Create briefing.'};
  },
  list_briefing_runs:async input=>{
   if(!loaded)await reload();const b=find(input.briefing);
   const answer=await call('alerts_briefing_runs',{id:b.id,limit:Math.min(Number(input.limit)||20,100)});
   return {briefing:briefingName(b),runs:(answer.runs||[]).map(runSummary)};
  },
 };
 try{for(const [name,fn] of Object.entries(actions))bridge.actions?.handle?.(name,fn);}catch{}
 list.handleActions(bridge.actions,{find:'find_briefings',open:'open_briefings'});
 Object.assign(wording,{briefingName,runTime});
 if(!snapshot)list.update(rowsOf());
 if(listing)tellChips(listing);
 if(before?.calendarTold){calendarSaid=before.calendarSaid;if(calendarSaid)calendarError=calendarSaid(wording);
  calendarLine.textContent=t('Trading days')+(zh?'：':': ')+say(calendarError);calendarLine.hidden=false;}
 return {chips:[analystChip,llmChip],panes:list.panes,loaded:()=>loaded,busy:()=>!!pending,editing:()=>!!editing,reload,redraw:redrawSoon,drawForm:formSoon,
  opened:()=>reload(!loaded).then(()=>calendar()),refresh:async()=>{await reload();await calendar(usesTradingDays());},
  describe:async()=>{if(!snapshot)await reload();const kept=listing?.calendars?.[MARKET]||{},v=values();
   return {briefings:rows().map(summary),local_analyst:listing?.analyst?'running':'not running',local_llm:listing?.llm?'running':'not running',time_zone:listing?.zone||'',
    trading_days:kept.fetched_at?{source:kept.source,known_from:kept.covered_from,known_until:kept.covered_until}:{known_from:null,known_until:null},briefing_limits:limits(),
    // The briefing form's values (New briefing, or the briefing being changed), as the page values hold them.
    briefing_form:{text:v.briefing_text||'',stocks:v.briefing_symbols||'',times:v.briefing_times||'',days:v.briefing_days||'',weekdays:v.briefing_weekdays||[],
     dates:v.briefing_dates||'',until:v.briefing_until||null,zone:v.briefing_zone||listing?.zone||'',hours:v.briefing_hours??null,ai_summary:v.briefing_ai!==false,
     name:v.briefing_name||'',send_to:(Array.isArray(v.briefing_deliver)?v.briefing_deliver:[]).map(placeName),...(editing?{changing:briefingName(editing.row)}:{})}};},
  dispose(){
   const held={listing,loaded,draft,editing,removing,runs,calendarAsked,calendarError,calendarSaid,calendarTold:!calendarLine.hidden,list:list.state()};
   disposed=true;if(pending){pending.line.stop();clearTimeout(pending.timer);}list.dispose();return held;
  }};
}
globalThis.localAlertsBriefings={mount,ZH,SAID_ZH,SAID_ZH_PATTERNS,HELP_EN,HELP_ZH};
})();
