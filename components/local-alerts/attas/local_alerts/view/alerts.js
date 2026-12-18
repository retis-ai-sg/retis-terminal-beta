/* Local Alerts: the person's price alerts, kept on this computer by Local Alerts, through its one `alerts-local`
   reference. The form above the view is the Terminal's own controls (the Phema's control panel), saved as this
   window's page values; Add alert reads them. Two lists, each beside the chosen item (phemacast's list-detail kit,
   which the release puts before this script): the alerts, and what fired. */
(()=>{
'use strict';
const REF='alerts-local',POLL_MS=10000;
const LEVEL=['crosses_above','crosses_below','crosses','above','below'];
const LINE=['line_crosses_above','line_crosses_below','line_crosses'];
const MOVE=['move_up','move_down','move'];
const IND=['indicator_crosses_above','indicator_crosses_below','indicator_crosses','indicator_above','indicator_below'];
// The form's indicator conditions: the indicator against Value, or the price against the indicator.
const IND_FORM={indicator_crosses_above:['indicator_crosses_above','level'],indicator_crosses_below:['indicator_crosses_below','level'],
 indicator_above:['indicator_above','level'],indicator_below:['indicator_below','level'],
 price_crosses_above_indicator:['indicator_crosses_above','price'],price_crosses_below_indicator:['indicator_crosses_below','price']};
const COOLDOWNS=[1,5,15,30,60,240,1440];
// Why an alert waits for the source it names (feed.py `standing`).
const WAITS={'another-mas-manager':'run by another MAS Manager, so not used; choose another source','not-available':'not available now'};
// The key stream's states, as the chip says them.
const KEY_STATE={'no-source':'source not found','no-plaza':'Plaza not reachable','no-mapping':'no live mapping'};
// Analyst conditions (Local Analyst on this computer): a stock's sentiment over a window, or a tag on a new story.
const SENT=['sentiment_above','sentiment_below'];
const HOURS=[1,3,6,12,24,72,168];
const KIND_EN={news:'News',sentiment_above:'Sentiment at or above',sentiment_below:'Sentiment at or below',tag:'Analyst tag or words',crosses_above:'Crosses above',crosses_below:'Crosses below',crosses:'Crosses',above:'At or above',below:'At or below',
 line_crosses_above:'Crosses above a line',line_crosses_below:'Crosses below a line',line_crosses:'Crosses a line',
 move_up:'Up by',move_down:'Down by',move:'Moves by',
 indicator_crosses_above:'crosses above',indicator_crosses_below:'crosses below',indicator_crosses:'crosses',
 indicator_above:'is at or above',indicator_below:'is at or below'};
const ZH={'Local Alerts':'本機警示','Alerts':'警示','Fired':'已觸發','Add alert':'新增警示','Test notification':'測試通知','Mark all read':'全部標為已讀',
 'Refresh':'更新','How to Use':'使用說明','Alert':'警示','State':'狀態','Symbol':'代號','Fired count':'觸發次數','Last fired':'上次觸發',
 'Created':'建立時間','Time':'時間','active':'監看中','paused':'已暫停','fired':'已觸發','expired':'已過期','Read':'已讀','Unread':'未讀',
 'Crosses above':'向上穿越','Crosses below':'向下穿越','Crosses':'穿越','At or above':'達到或高於','At or below':'達到或低於',
 'Crosses above a line':'向上穿越畫線','Crosses below a line':'向下穿越畫線','Crosses a line':'穿越畫線',
 'Up by':'上漲','Down by':'下跌','Moves by':'漲跌','(from the previous close)':'（較前一收盤）','(from when it was set)':'（較設定時）',
 'Pause':'暫停','Resume':'恢復','Remove':'移除','Remove this alert?':'確定移除此警示？','Yes, remove':'確定移除','Cancel':'取消',
 'Mark read':'標為已讀','Condition':'條件','Level':'價位','Line':'畫線','From':'起點','To':'終點','Percent':'幅度','Basis':'基準',
 'Previous close':'前一收盤','When set':'設定時','Now':'目前','Price':'價格','Change':'漲跌幅','Observed':'報價時間','Source':'來源',
 'Repeat':'重複','Once':'一次','Every time':'每次','Cooldown':'間隔','Expires':'到期','Never':'不到期','History':'紀錄','Made in':'建立於',
 'this window':'此視窗','a chart':'圖表','an AI app':'AI 應用程式','Note':'備註','Recent firings':'最近觸發','Notification':'通知',
 'Send to':'傳送到','Off this computer':'電腦以外','This computer':'這台電腦','Phone':'手機','Email':'電子郵件','Linked destination':'已連結的目的地',
 'Full text':'完整內容','What fired, no values':'只說觸發，不含數值','Content-free':'不含內容','Pushed':'已推播','Not linked':'未連結','Sent':'已傳送',
 'Limit reached':'已達上限','Points cap used up':'本月點數上限已用完','Offline':'未連線','Another account':'其他帳號','Stopped':'已停止','Not sent':'未傳送',
 'Use the form\'s Send to':'套用表單的傳送到','Send to changed':'已變更傳送到','Choose where to send it in Send to above.':'請在上方「傳送到」選擇要送到哪裡。',
 'Telegram, LINE and email messages pass through Retis\'s servers and that service\'s. Content-free sends only "open Retis".':'Telegram、LINE 與電子郵件的訊息會經過 Retis 和該服務的伺服器。不含內容的訊息只寫「請開啟 Retis」。',
 'Shown':'已顯示','Not shown: Retis MAS Manager is not running':'未顯示：Retis MAS Manager 未執行','Not shown':'未顯示','Waiting':'等待中',
 'Price source':'報價來源','No price source on this computer':'這台電腦沒有報價來源','automatic':'自動','Notifications':'通知',
 'Retis MAS Manager shows them':'由 Retis MAS Manager 顯示','Retis MAS Manager is not running':'Retis MAS Manager 未執行',
 'No alerts yet. Fill the form above, then Add alert.':'尚無警示。請填寫上方表單，再按「新增警示」。','No alerts match.':'沒有符合的警示。',
 'Nothing has fired yet.':'尚未觸發任何警示。','Nothing matches.':'沒有符合的項目。','Search alerts':'搜尋警示','Search':'搜尋',
 'Loading alerts… {0} s':'載入警示… {0} 秒','Adding… {0} s':'新增中… {0} 秒','Working… {0} s':'處理中… {0} 秒',
 'Added':'已新增','Paused':'已暫停','Resumed':'已恢復','Removed':'已移除','Marked read':'已標為已讀',
 'Type a symbol in the form above.':'請在上方表單輸入代號。','Type a level above 0 in the form above.':'請在上方表單輸入大於 0 的價位。',
 'Type a percent above 0 in the form above.':'請在上方表單輸入大於 0 的幅度。','A line is drawn on a chart.':'畫線警示請在圖表上建立。',
 'The test notification was shown.':'已顯示測試通知。','Watching':'監看','unread':'則未讀','minutes':'分鐘','Waiting for a price':'等待報價',
 'Price age':'報價距今','Last checked':'最後確認','Latest price':'最新價格','Under a minute':'不到 1 分鐘','{0} min':'{0} 分鐘','{0} h {1} min':'{0} 小時 {1} 分鐘','{0} days':'{0} 天',
 'retrying':'重試中','refused':'被拒絕','live':'即時','waiting':'等待中','Local Alerts returned no result.':'本機警示沒有回傳結果。',
 'This view shows a snapshot; switch it to live content first.':'此視圖顯示快照；請先切換到即時內容。','No alert named "{0}".':'沒有名為「{0}」的警示。',
 'Two alerts are named "{0}"; name it as the list does.':'有兩個警示名為「{0}」；請使用清單上的名稱。',
 'Your key':'你的金鑰','ready':'就緒','source not found':'找不到來源','Plaza not reachable':'讀不到 Plaza','no live mapping':'沒有即時對應',
 'Automatic':'自動','The key\'s source':'金鑰的來源','Source changed':'來源已變更','Use the form\'s Source':'套用表單的來源',
 'No source named "{0}".':'沒有名為「{0}」的來源。','not ready':'尚未就緒','outside MAS Manager':'非 MAS Manager 執行',
 'run by another MAS Manager, so not used; choose another source':'由另一個 MAS Manager 執行，因此不使用；請選擇其他來源','not available now':'目前無法使用',
 'Choose the source again in the form above.':'請在上方表單重新選擇來源。',
 'Pinned to':'限定連線','crosses above':'向上穿越','crosses below':'向下穿越','crosses':'穿越','is at or above':'達到或高於',
 'is at or below':'達到或低於','Indicator':'指標','Value':'數值','Calculator':'計算器','Not enough daily bars yet':'日線資料還不夠',
 'Waiting for a value':'等待數值','Type the indicator level in the form above.':'請在上方表單輸入指標的數值。','unavailable':'無法取得',
 'warming_up':'資料不足','Indicator now':'指標目前',
 'News':'新聞','New stories':'新報導','Topic':'主題','Words':'關鍵字','Every stock':'所有股票','Stories':'報導','Story':'報導',
 'and {0} more':'另有 {0} 則','Local RSS':'Local RSS','Local RSS is not running on this computer.':'這台電腦沒有執行 Local RSS。',
 'Checked by':'檢查者','Checks every 3 minutes':'每 3 分鐘檢查一次','News alerts are made in the News Monitor.':'新聞警示請在新聞監測中建立。',
 'RSS':'RSS 訂閱','Announcements':'公告','News Monitor':'新聞監測',
 'Sentiment at or above':'情緒達到或高於','Sentiment at or below':'情緒達到或低於','Analyst tag or words':'分析師標記或關鍵字','Tag':'標記',
 'Window':'期間','Sentiment now':'目前情緒','Sentiment level':'情緒門檻','Newest opinion':'最新看法','{0} opinions':'{0} 則','Average':'平均','Opinions':'則數','Min confidence':'最低信心','Analyst':'分析師',
 'No opinions in this window yet':'這段期間還沒有評分','{0} h':'{0} 小時','Local Analyst':'Local Analyst',
 'Type a sentiment level from -100 to 100 in the form above.':'請在上方表單輸入 -100 到 100 的情緒分數。',
 'Type a tag or words in the form above.':'請在上方表單輸入標記或關鍵字。','or':'或','Tagged':'標記時間'};
// What Local Alerts says (store.py, contracts.py), in a Chinese viewer's words; one this view doesn't know stays as it came.
const SAID_ZH={'This alert is no longer here; it may have been removed.':'這個警示已不在，可能已被移除。',
 'A line needs two different times.':'畫線需要兩個不同的時間點。','Choose an expiry in the future.':'請選擇未來的到期時間。',
 'This alert has expired. Choose a later expiry, or none, to watch again.':'此警示已過期。請選擇較晚的到期時間或不設到期，即可再次監看。',
 'Give a time with its offset, such as 2026-12-03T09:00:00+08:00.':'請輸入含時區的時間，例如 2026-12-03T09:00:00+08:00。',
 'Not enough daily bars yet for this indicator.':'這個指標的日線資料還不夠。',
 'No source on this computer gives daily bars now.':'這台電腦目前沒有提供日線的來源。',
 'This computer is not connected to a Plaza. Connect it in Retis MAS Manager first.':'這台電腦沒有連上 Plaza。請先在 Retis MAS Manager 連線。',
 'No Calculator this computer trusts on Plaza is running now.':'Plaza 上目前沒有這台電腦信任的計算器在執行。',
 'No Data Consultant this computer trusts on Plaza plans data now.':'Plaza 上目前沒有這台電腦信任的資料顧問可規劃資料。',
 'The Data Consultant could not be asked.':'目前無法詢問資料顧問。',
 'Retis MAS Manager is not running, so the Data Consultant\'s mapping cannot be read.':'Retis MAS Manager 未執行，因此讀不到資料顧問的對應。',
 'Local Analyst is not running on this computer.':'這台電腦沒有執行 Local Analyst。',
 'News alerts now follow what analysts say: add a sentiment or tag alert instead.':'新聞警示已改為依分析師的看法：請改新增情緒或標記警示。',
 'This tag alert watches every stock; add a new alert to watch a price or a sentiment.':'這個標記警示監看所有股票；請新增警示來監看價格或情緒。'};
const SAID_ZH_PATTERNS=[[/^Local Alerts keeps at most (\d+) alerts/,m=>'本機警示最多保存 '+m[1]+' 個警示。請先移除不再需要的警示。'],
 [/^Local Alerts watches at most (\d+) indicator alerts/,m=>'本機警示最多同時監看 '+m[1]+' 個指標警示。請先暫停或移除一個。'],
 [/^Local Alerts watches at most (\d+) analyst alerts/,m=>'本機警示最多同時監看 '+m[1]+' 個分析師警示。請先暫停或移除一個。'],
 [/^(.+) gave no latest price\.$/,m=>m[1]+' 沒有提供最新價格。'],[/^(.+) gave no latest price: (.+)$/s,m=>m[1]+' 沒有提供最新價格：'+m[2]],
 [/^(.+) did not answer: (.+)$/s,m=>m[1]+' 沒有回應：'+m[2]],[/^(.+) publishes no latest quotes\.$/,m=>m[1]+' 沒有發布最新報價。'],
 [/^The Data Consultant publishes no latest quotes for (.+)\.$/,m=>'資料顧問沒有 '+m[1]+' 的最新報價對應。'],
 [/^Invalid ([^:]*):/,m=>'輸入無效：'+m[1]]];
const HELP_EN='Local Alerts runs on this computer and watches the prices a source streams: one running here, or the source your own key is for. '
 +'Fill the form above (symbol, condition, value, repeat, note), then Add alert. Crosses fires when the price moves through the level, '
 +'At or above / At or below whenever it is there, Up by / Down by when it has moved that percent from the previous close (or from when '
 +'you set it). A repeating alert fires at most once in its cooldown. When one fires, Retis MAS Manager shows a notification on this '
 +'computer and it is listed under Fired. Choose an alert to pause, resume or remove it. Alerts on a line come from a chart. '
 +'With your own data-provider key and the source it is for (Retis MAS Manager → Local Alerts → Settings; a source on this computer '
 +'or on a Plaza this computer is linked to), the listings that source covers stream in real time; the key goes only to that source\'s vendor. '
 +'Source in the form chooses where an alert\'s prices come from: Automatic (the first source here that streams quotes, your MAS Manager\'s own first), the key\'s source, '
 +'or a source on this computer (never one another MAS Manager runs); to change an alert\'s, set it in the form and press Use the form\'s Source. Indicator conditions (RSI, SMA, EMA, MACD, Bollinger, on daily closes with the latest '
 +'price as today\'s close) are computed by the Calculator on your Plaza through Retis MAS Manager, at most once a minute each; '
 +'choose the indicator and its period (0 uses its usual one) in the form. Price crosses above indicator takes no Value. '
 +'When a source on this computer streams no new price for 2 minutes, its latest price is read instead, less often while nothing changes; '
 +'Price age and Last checked in an alert\'s detail say how old its price is. '
 +'Analyst alerts read what Local Analyst keeps on this computer: Sentiment at or above / below fires when the average score its '
 +'stock rules gave the stock\'s news over the Window reaches Value (-100 to +100), again only after a newer score; Analyst tag or words fires '
 +'when an analyst tags a new story with Tag, or a story an analyst tagged has every one of Words in its headline or summary '
 +'(either is enough), for the symbol, or any stock when Symbol is empty. Both are checked every 3 minutes. '
 +'Send to chooses where a firing goes: this computer, phones, and the Telegram chats, LINE accounts and email addresses '
 +'you linked in Retis Notify. Off this computer caps what those messages say; the price source\'s terms may allow less. '
 +'To change an alert\'s Send to, set it in the form and press Use the form\'s Send to.';
const HELP_ZH='本機警示在這台電腦執行，監看報價來源串流的價格：這台電腦上執行的來源，或你的金鑰所屬的來源。填寫上方表單（代號、條件、數值、重複、備註）後按「新增警示」。'
 +'「穿越」在價格穿過價位時觸發，「達到或高於／低於」只要價格在該處就觸發，「上漲／下跌」在價格較前一收盤（或設定時）變動達到該幅度時觸發。'
 +'重複的警示在間隔內最多觸發一次。觸發時，Retis MAS Manager 會在這台電腦顯示通知，並列在「已觸發」中。選取警示可暫停、恢復或移除。畫線警示請在圖表上建立。'
 +'在 Retis MAS Manager → 本機警示 → 設定 填入你自己的資料供應商金鑰並選擇它所屬的來源（這台電腦上的，或這台電腦連結的 Plaza 上的）後，該來源涵蓋的商品會即時串流；金鑰只會送到該來源的供應商。'
 +'表單的「來源」選擇警示的價格來自哪裡：自動（這台電腦第一個串流報價的來源，優先使用你的 MAS Manager 自己的）、金鑰的來源，或這台電腦上的某個來源（不會使用由另一個 MAS Manager 執行的來源）；要變更某個警示的來源，請在表單設定後按「套用表單的來源」。'
 +'指標條件（RSI、SMA、EMA、MACD、布林通道，以日收盤計算，今日收盤以最新價格代入）由 Retis MAS Manager 經 Plaza 請計算器計算，每個最多每分鐘一次；'
 +'在表單選擇指標與週期（0 表示使用常用值）。「價格向上穿越指標」不需填數值。'
 +'這台電腦上的來源 2 分鐘沒有串流新價格時，會改為讀取它的最新價格，價格沒有變動時讀取次數會減少；警示詳細資料的「報價距今」和「最後確認」顯示價格有多舊。'
 +'分析師警示讀取這台電腦上 Local Analyst 保存的資料：「情緒達到或高於／低於」在期間內分析師對該股新聞的平均分數達到數值（-100 到 +100）時觸發，'
 +'之後要有更新的評分才會再觸發；「分析師標記或關鍵字」在分析師為新報導加上該標記，或分析師標記過的報導標題或摘要含有所有關鍵字時觸發（任一即可），'
 +'限該代號，代號留空則為所有股票。兩者每 3 分鐘檢查一次。'
 +'「傳送到」選擇觸發時送到哪裡：這台電腦、手機，以及你在 Retis 通知連結的 Telegram、LINE 與電子郵件。'
 +'「電腦以外」限制這些訊息的內容；報價來源的條款可能限制更多。要變更既有警示的傳送到，請在表單設定後按「套用表單的傳送到」。';

function mount(root,bridge){
 const context=bridge.context||{},zh=/^zh/i.test(context.locale||'');
 const t=key=>zh?(ZH[key]||key):key;
 // Where an alert goes (release 0.3 #2): this computer, the phones and the owner's linked destinations, each named by
 // its kind (never an address or an id), and each firing's answer for each of them.
 const PLACE={desktop:'This computer',phone:'Phone',telegram:'Telegram',line:'LINE',email:'Email'};
 const SENT_STATE={shown:'Shown',pushed:'Pushed','not-linked':'Not linked',sent:'Sent',limit:'Limit reached','no-points':'Points cap used up',
  offline:'Offline','other-account':'Another account',stopped:'Stopped',failed:'Not sent'};
 const STYLE={full:'Full text',short:'What fired, no values',none:'Content-free'};
 // A linked destination by its kind and label (Telegram · My phone), as the form's Send to lists it.
 let places={};
 const placeName=key=>PLACE[key]?t(PLACE[key]):places[key]||t('Linked destination');
 const sentFields=e=>Object.entries(e.sent||{}).filter(([key])=>key!=='desktop').map(([key,state])=>({label:placeName(key),value:t(SENT_STATE[state]||'Not sent')}));
 function sendToGroup(a){
  const places=a.deliver&&a.deliver.length?a.deliver:['desktop','phone'],off=places.some(p=>!['desktop','phone'].includes(p));
  return {label:t('Send to'),fields:[{label:t('Send to'),value:places.map(placeName).join(', ')},
   off?{label:t('Off this computer'),value:t(STYLE[a.style||'short'])}:null,
   off?{label:t('Note'),value:t('Telegram, LINE and email messages pass through Retis\'s servers and that service\'s. Content-free sends only "open Retis".')}:null]};
 }
 const f=(text,...args)=>String(text).replace(/\{(\d)\}/g,(_,n)=>String(args[Number(n)]??''));
 const say=message=>{const text=String(message||'');if(!zh)return text;if(Object.hasOwn(SAID_ZH,text))return SAID_ZH[text];
  for(const [pattern,words] of SAID_ZH_PATTERNS){const m=pattern.exec(text);if(m)return words(m);}return text;};
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
 const btn=(text,cls)=>{const n=el('button',cls,t(text));n.type='button';return n;};
 const kit=globalThis.phemacastListDetail;
 if(!kit||typeof kit.mountListDetail!=='function')throw Error('This view release lacks its list-detail kit.');
 const snapshot=context.sourceMode==='snapshot';
 let disposed=false,timer=null,busy=false,tab='alerts',listing=null,events=[],removing=null,lastUnread=-1;
 root.dataset.theme=context.theme||'light';
 const onContext=event=>{root.dataset.theme=event.detail?.theme||'light';};document.addEventListener('phemacast:context',onContext);

 // --- numbers and words ------------------------------------------------------------------------------------------
 const price=value=>{const n=Number(value);if(!Number.isFinite(n))return '';
  const [whole,part='']=Math.abs(n).toFixed(4).replace(/0+$/,'').replace(/\.$/,'').split('.');
  return (n<0?'-':'')+whole.replace(/\B(?=(\d{3})+(?!\d))/g,',')+(part?'.'+part:'');};
 const percent=value=>{const n=Number(value);return Number.isFinite(n)?(n>0?'+':'')+n.toFixed(2)+'%':'';};
 const when=value=>value?kit.timeText(value,{locale:context.locale,timezone:context.timezone,format:context.format}):'';
 // How old a price is, and when Local Alerts last knew it to be the latest: a stream that says nothing looks the same as a
 // market that stands still, so the page says which it is.
 function ageText(value){
  const minutes=Math.floor((Date.now()-Date.parse(value))/60000);
  if(!Number.isFinite(minutes))return '';
  return minutes<1?t('Under a minute'):minutes<60?f(t('{0} min'),minutes):minutes<1440?f(t('{0} h {1} min'),Math.floor(minutes/60),minutes%60):f(t('{0} days'),Math.floor(minutes/1440));
 }
 function ageFields(quote){
  const age=ageText(quote.observedAt);
  return [age?{label:t('Price age'),value:age}:null,quote.checkedAt?{label:t('Last checked'),value:quote.checkedAt,kind:'datetime'}:null].filter(Boolean);
 }
 const kindText=kind=>t(KIND_EN[kind]||kind);
 const score=value=>{const n=Number(value);return Number.isFinite(n)?(n>0?'+':'')+String(Math.round(n*10)/10):'';};
 // A news alert's source as people say it: RSS, News or Announcements (a source key's kind).
 const sourceText=key=>t({rss:'RSS',news:'News',announcements:'Announcements'}[String(key||'').split(':')[0]]||key);
 // The condition as people say it: "Crosses above 1,050", "Up by 3% (from the previous close)", "Crosses a line".
 function conditionText(c){
  if(!c)return '';
  if(c.kind==='news')return t('News')+[c.topic,c.source?sourceText(c.source):'',c.words?'"'+c.words+'"':''].filter(Boolean).map(x=>' · '+x).join('');
  if(c.kind==='tag')return t('Analyst tag or words')+' · '+[c.tag,c.words&&'"'+c.words+'"'].filter(Boolean).join(' '+t('or')+' ');
  if(SENT.includes(c.kind))return kindText(c.kind)+' '+score(c.level)+' · '+f(t('{0} h'),c.hours||6);
  if(MOVE.includes(c.kind))return kindText(c.kind)+' '+c.percent+'% '+t(c.basis==='set_price'?'(from when it was set)':'(from the previous close)');
  if(LINE.includes(c.kind))return kindText(c.kind);
  if(IND.includes(c.kind))return c.against==='price'
   ?t('Price')+' '+kindText(c.kind)+' '+indicatorName(c.indicator)
   :indicatorName(c.indicator)+' '+kindText(c.kind)+' '+price(c.level);
  return kindText(c.kind)+' '+price(c.level);
 }
 // An indicator as people name it: RSI(14), MACD(12, 26, 9) signal (as Local Alerts' notification names it).
 function indicatorName(i){
  if(!i)return '';
  const numbers=Object.values(i.parameters||{}).map(v=>typeof v==='number'?price(v):String(v));
  return i.calculation.replace(/_/g,' ').toUpperCase()+(numbers.length?'('+numbers.join(', ')+')':'')+(i.component?' '+i.component:'');
 }
 const alertName=a=>a.name||((a.symbol||t('Every stock'))+' · '+conditionText(a.condition));
 // What one firing said, in the viewer's language (the notification itself is in the alert's own).
 function firedText(e){
  const d=e.detail||{},now=price(d.price);
  if(SENT.includes(d.kind))return e.symbol+' '+kindText(d.kind)+' '+score(d.level)+' · '+t('Average')+' '+score(d.average)+' ('+(Number(d.opinions)||0)+')';
  if(d.kind==='news'||d.kind==='tag'){const first=(d.stories||[])[0]?.title||'',more=Math.max((Number(d.count)||1)-1,0);
   return first+(more?(zh?'（':' (')+f(t('and {0} more'),more)+(zh?'）':')'):'');}
  if(String(d.kind||'').startsWith('move'))return e.symbol+' '+t(Number(d.moved)>=0?'Up by':'Down by')+' '+Math.abs(Number(d.moved)).toFixed(2)+'% · '+t('Price')+' '+now;
  if(String(d.kind||'').startsWith('indicator')){
   const a=alerts().find(x=>x.id===e.alert),i=a?.condition?.indicator;
   return e.symbol+' '+(i?indicatorName(i)+' ':'')+price(d.indicator)+' · '+t('Price')+' '+now;
  }
  if(d.kind==='above'||d.kind==='below')return e.symbol+' '+kindText(d.kind)+' '+price(d.level)+' · '+t('Price')+' '+now;
  const line=String(d.kind||'').startsWith('line');
  return e.symbol+' '+t(d.direction==='down'?(line?'Crosses below a line':'Crosses below'):(line?'Crosses above a line':'Crosses above'))+' '+price(d.level)+' · '+t('Price')+' '+now;
 }

 // --- layout -----------------------------------------------------------------------------------------------------
 const bar=el('div','al-bar'),brand=el('span','al-wordmark',t('Local Alerts')),chips=el('span','al-chips');
 const sourceChip=el('span','al-chip'),keyChip=el('span','al-chip'),managerChip=el('span','al-chip');keyChip.hidden=true;
 chips.append(sourceChip,keyChip,managerChip);
 const tabs=el('div','al-tabs'),alertsTab=btn('Alerts'),firedTab=btn('Fired');
 for(const node of [alertsTab,firedTab])node.setAttribute('role','tab');tabs.append(alertsTab,firedTab);
 const add=btn('Add alert','al-primary'),readAll=btn('Mark all read'),test=btn('Test notification'),refreshButton=btn('Refresh'),help=btn('How to Use');
 // Mark all read shows on the Fired tab only; the test notification is a setup check, so it sits with How to Use.
 bar.append(brand,chips,tabs,add,readAll,refreshButton,help);readAll.hidden=true;
 const status=el('p','al-status');status.setAttribute('role','status');
 const helpPanel=el('div','al-help');helpPanel.append(el('span','',zh?HELP_ZH:HELP_EN),test);helpPanel.hidden=true;
 help.addEventListener('click',()=>{helpPanel.hidden=!helpPanel.hidden;});
 const alertsBox=el('div','al-list-box'),firedBox=el('div','al-list-box');firedBox.hidden=true;
 root.replaceChildren(bar,status,helpPanel,alertsBox,firedBox);
 if(snapshot)for(const node of [add,readAll,test])node.hidden=true;
 let waiting=null;
 const note=(text,error=false)=>{if(waiting){waiting.stop();waiting=null;}status.textContent=text||'';status.className='al-status'+(error?' al-error':'');};
 // A call's waiting seconds where its answer will show (AGENTS.md: every query shows its waiting seconds).
 const wait=label=>{note('');waiting=kit.waitingLine(status,t(label),context.locale);return ()=>{if(waiting){waiting.stop();waiting=null;}};};

 const alertsList=kit.mountListDetail(alertsBox,{name:'alerts',label:t('Alerts'),locale:context.locale,kept:bridge.kept,filter:t('Search alerts'),
  columns:[{key:'name',label:t('Alert'),value:a=>alertName(a)},
   {key:'state',label:t('State'),align:'end',value:a=>a.state,text:a=>t(a.state)},
   {key:'symbol',label:t('Symbol'),hidden:true},
   {key:'fired',label:t('Fired count'),hidden:true,sort:'number',value:a=>Number(a.fired_count)||0},
   {key:'last',label:t('Last fired'),hidden:true,sort:'time',value:a=>a.last_fired_at||null},
   {key:'created',label:t('Created'),hidden:true,sort:'time',value:a=>a.created_at||null}],
  sort:{key:'created',descending:true},key:a=>a.id,state:a=>a.state,itemName:a=>alertName(a),
  search:a=>[alertName(a),a.symbol,conditionText(a.condition),a.note].filter(Boolean).join(' '),
  empty:t('No alerts yet. Fill the form above, then Add alert.'),none:t('No alerts match.'),
  detail:(a,pane)=>drawAlert(a,pane)});
 const firedList=kit.mountListDetail(firedBox,{name:'fired',label:t('Fired'),locale:context.locale,kept:bridge.kept,filter:t('Search'),
  columns:[{key:'name',label:t('Alert'),value:e=>e.name||e.symbol},
   {key:'at',label:t('Time'),sort:'time',below:true,value:e=>e.at||null,text:e=>when(e.at)},
   {key:'symbol',label:t('Symbol'),hidden:true}],
  sort:{key:'at',descending:true},key:e=>String(e.event),state:e=>e.read?'read':'unread',itemName:e=>(e.name||e.symbol)+' '+when(e.at),
  search:e=>[e.name,e.symbol,firedText(e)].join(' '),empty:t('Nothing has fired yet.'),none:t('Nothing matches.'),
  detail:(e,pane)=>drawFired(e,pane)});

 // --- calls ------------------------------------------------------------------------------------------------------
 const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'r'+Date.now().toString(36)+Math.floor(Math.random()*1e12).toString(36);}};
 async function call(operation,parameters={}){
  const reply=await bridge.invoke({compositionReference:REF,sourceMode:'parameters',input:{operation,parameters,request_key:requestKey()}});
  if(reply?.error)throw Error(String(reply.error));
  const result=reply?.response;
  if(!result)throw Error(t('Local Alerts returned no result.'));
  return result;
 }
 // One change at a time; a click while another runs waits for it. An AI app's action (`raise`) gets the error back.
 const idle=()=>new Promise(resolve=>{const check=()=>busy&&!disposed?setTimeout(check,150):resolve();check();});
 async function serial(fn,label,raise=false){
  while(busy&&!disposed)await idle();
  if(disposed){if(raise)throw Error('The view closed.');return undefined;}
  busy=true;const stop=wait(label||'Working… {0} s');
  try{return await fn();}catch(error){stop();note(say(error.message),true);if(raise)throw Error(say(error.message));return undefined;}
  finally{stop();busy=false;schedule(1500);}
 }
 function live(){if(snapshot)throw Error(t('This view shows a snapshot; switch it to live content first.'));}

 // --- reading --------------------------------------------------------------------------------------------------
 function take(value){
  listing=value;
  alertsList.update(value.alerts||[],{detail:true});
  fillSources().catch(()=>{});
  const unread=Number(value.unread)||0;
  // What fired is read again when something new fired, or while it is shown.
  if(tab==='fired'||!firedLoaded||unread!==lastUnread)loadFired().catch(()=>{});
  lastUnread=unread;
  firedTab.textContent=t('Fired')+(unread?' ('+unread+')':'');readAll.disabled=!unread;
  const streams=value.feed?.streams||[],sources=value.feed?.sources||[];
  const plain=streams.filter(s=>!String(s.resource).startsWith('keyed:'));
  const liveOne=plain.find(s=>s.state==='live'),named=liveOne||plain[0];
  if(!sources.length){sourceChip.textContent=t('No price source on this computer');sourceChip.dataset.state='none';}
  else{const source=sources.find(s=>s.resource===named?.resource)||sources[0];
   sourceChip.textContent=t('Price source')+': '+sourceWords(source?.name)+(named?' · '+t(named.state||'waiting'):'');sourceChip.dataset.state=liveOne?'live':'';}
  managerChip.textContent=t('Notifications')+': '+t(value.manager?'Retis MAS Manager shows them':'Retis MAS Manager is not running');
  managerChip.dataset.state=value.manager?'live':'none';
  // With the owner's own key (set in Retis MAS Manager, with the source it is for): its stream's state, and why it
  // isn't streaming. No vendor is named here: the source's own name is.
  const keyed=value.feed?.keyed,keyStream=keyed&&streams.find(s=>String(s.resource).startsWith('keyed:'));
  keyChip.hidden=!keyed;
  if(keyed){keyChip.textContent=t('Your key')+(keyed.name?' · '+keyed.name:'')+': '+t(KEY_STATE[keyStream?.state||keyed.state]||keyStream?.state||keyed.state);
   keyChip.dataset.state=keyStream?.state==='live'?'live':keyed.state==='ready'?'':'none';}
  for(const chip of [sourceChip,keyChip,managerChip])chip.title=chip.textContent;  // the whole text when the chip is cut short
  if(keyed)keyChip.title+=[keyStream?.reason||keyed.reason,keyed.hosts?.length?t('Pinned to')+' '+keyed.hosts.join(', '):''].filter(Boolean).map(x=>'\n'+say(x)).join('');
 }
 let firedLoaded=false;
 async function loadFired(){
  const answer=await call('alerts_fired',{limit:200});firedLoaded=true;
  events=answer.events||[];firedList.update(events,{detail:true});
  return answer;
 }
 async function reload(first=false){
  if(snapshot||disposed)return;
  const stop=first?alertsList.wait(t('Loading alerts… {0} s')):null;
  try{take(await call('alerts_list',{language:context.locale||'en'}));if(!busy)note('');}
  catch(error){if(stop)stop();if(first)alertsList.note(say(error.message),true);else note(say(error.message),true);}
 }
 function schedule(ms=POLL_MS){clearTimeout(timer);if(!disposed&&!snapshot)timer=setTimeout(()=>{reload().finally(()=>schedule());},ms);}

 // --- the form: the Terminal's controls above this view, saved as page values -----------------------------------
 async function formValues(){
  const answer=typeof bridge.parameters==='function'?await bridge.parameters():null;
  return answer?.values||context.parameters||{};
 }
 // The alert the form describes, or an error that says what to fill in.
 function fromForm(v){
  const symbol=String(v.symbol||'').trim().toUpperCase();
  const value=Number(v.value);
  if(v.kind==='tag'){
   const tag=String(v.tag||'').trim().slice(0,80),words=String(v.words||'').split(/\s+/).filter(Boolean).join(' ').slice(0,120);
   if(!tag&&!words)throw Error(t('Type a tag or words in the form above.'));
   return finish(symbol,{kind:'tag',...(tag?{tag}:{}),...(words?{words}:{})},v);
  }
  if(!symbol)throw Error(t('Type a symbol in the form above.'));
  if(SENT.includes(v.kind)){
   if(v.value===''||v.value==null||!Number.isFinite(value)||value<-100||value>100)throw Error(t('Type a sentiment level from -100 to 100 in the form above.'));
   return finish(symbol,{kind:v.kind,level:value,hours:HOURS.includes(Number(v.hours))?Number(v.hours):6},v);
  }
  if(IND_FORM[v.kind]){
   const [kind,against]=IND_FORM[v.kind];
   const [calculation,component]=String(v.indicator||'rsi').split(':');
   const parameters={...(listing?.offered?.[calculation]?.parameters||{})};
   if('period' in parameters&&Number(v.period)>0)parameters.period=Math.round(Number(v.period));
   const indicator={calculation,parameters,...(component?{component}:{})};
   if(against==='level'&&(v.value===''||v.value==null||!Number.isFinite(value)))throw Error(t('Type the indicator level in the form above.'));
   const condition=against==='price'?{kind,indicator,against}:{kind,indicator,level:value};
   return finish(symbol,condition,v);
  }
  const kind=LEVEL.includes(v.kind)||MOVE.includes(v.kind)?v.kind:LINE.includes(v.kind)?null:'crosses_above';
  if(!kind)throw Error(t('A line is drawn on a chart.'));
  const condition=MOVE.includes(kind)
   ?(()=>{if(!(value>0))throw Error(t('Type a percent above 0 in the form above.'));return {kind,percent:value,basis:v.basis==='set_price'?'set_price':'previous_close'};})()
   :(()=>{if(!(value>0))throw Error(t('Type a level above 0 in the form above.'));return {kind,level:value};})();
  return finish(symbol,condition,v);
 }
 function finish(symbol,condition,v){
  const alert={...(symbol?{symbol}:{}),condition,repeat:v.repeat==='every'?'every':'once',language:context.locale||'en',origin:{kind:'view'}};
  if(alert.repeat==='every')alert.cooldown_minutes=COOLDOWNS.includes(Number(v.cooldown_minutes))?Number(v.cooldown_minutes):15;
  const text=String(v.note||'').trim().slice(0,200);if(text)alert.note=text;
  return Object.assign(alert,sendToOf(v,true),sourceOf(v));
 }
 // The form's Send to: {} for this computer and phones (as every alert before release 0.3), else deliver, and style
 // when something is off the computer. `quiet` leaves the default out, so the call is the one older Local Alerts take.
 function sendToOf(v,quiet){
  if(!Array.isArray(v.deliver))return quiet?{}:{deliver:['desktop','phone'],style:'short'};
  const deliver=[...new Set(v.deliver.filter(x=>typeof x==='string'&&/^(desktop|phone|telegram|line|email|dst-[0-9a-f]{16})$/.test(x)))].slice(0,12);
  if(!deliver.length)throw Error(t('Choose where to send it in Send to above.'));
  const style=['full','short','none'].includes(v.style)?v.style:'short';
  const off=deliver.some(x=>x!=='desktop'&&x!=='phone');
  if(quiet&&!off&&deliver.length===2)return {};
  return {deliver,style};
 }
 // The sources an alert may choose (Local Alerts' `choices`): the key's source, wherever it is now, then each source
 // running on this computer that streams quotes. Each one's words, as the form's Source and the detail say them.
 function sourceChoices(){return Array.isArray(listing?.choices)?listing.choices:[];}
 // Two sources never share a name there: one no MAS Manager started says so (feed.py OUTSIDE), here in the person's words.
 function sourceWords(name){return String(name||'').replace(' · outside MAS Manager',' · '+t('outside MAS Manager'));}
 function sourceLabel(c){return c.keyed?t('The key\'s source')+(c.name?' · '+c.name:''):sourceWords(c.name);}
 function sourceOfAlert(a){
  const chosen=a.source?.resource;if(!chosen)return t('Automatic');
  if(WAITS[a.source_waits])return (sourceWords(a.source.name)||t('Source'))+' · '+t(WAITS[a.source_waits]);
  const c=sourceChoices().find(x=>x.resource===chosen);
  return c?sourceLabel(c):chosen==='keyed'?t('The key\'s source')+' · '+t('not ready'):(a.source.name||chosen);
 }
 // The form's Source: {} for Automatic, else the chosen source; one no longer listed is said, not guessed.
 function sourceOf(v){
  const value=String(v.price_source||'');if(!value)return {};
  const c=sourceChoices().find(x=>x.resource===value);
  if(!c)throw Error(t('Choose the source again in the form above.'));
  return {source:{resource:c.resource,name:String(c.name||'').slice(0,80)||c.resource}};
 }
 // The form's Source lists Automatic and the choices, in the person's language, written as the page value the menu
 // draws (source_choices), only when they changed.
 async function fillSources(){
  if(snapshot||disposed||typeof bridge.setParameters!=='function')return;
  const choices=[{value:'',text:t('Automatic')},...sourceChoices().slice(0,16).map(c=>({value:c.resource,text:sourceLabel(c).slice(0,100)}))];
  const values=await formValues();
  if(JSON.stringify(values.source_choices||null)!==JSON.stringify(choices)){try{await bridge.setParameters({source_choices:choices});}catch{}}
 }
 async function applySource(a){
  try{live();const fields={source:sourceOf(await formValues()).source||null};
   await serial(async()=>{const answer=await call('alerts_change',{id:a.id,fields});await reload();alertsList.select(a.id);
    note(t('Source changed')+': '+alertName(answer.alert));});}
  catch(error){note(say(error.message),true);}
 }
 // An AI app names a source as describe lists it; Automatic is none.
 function sourceNamed(name){
  const text=String(name||'').trim();
  if(!text||text.toLowerCase()==='automatic'||text===t('Automatic'))return null;
  const c=sourceChoices().find(x=>sourceLabel(x)===text||x.name===text||(x.keyed&&text.toLowerCase()==="the key's source"));
  if(!c)throw Error(f(t('No source named "{0}".'),text.slice(0,80)));
  return {resource:c.resource,name:String(c.name||'').slice(0,80)||c.resource};
 }
 async function applySendTo(a){
  try{live();const fields=sendToOf(await formValues(),false);
   await serial(async()=>{const answer=await call('alerts_change',{id:a.id,fields});await reload();alertsList.select(a.id);
    note(t('Send to changed')+': '+alertName(answer.alert));});}
  catch(error){note(say(error.message),true);}
 }
 // The form's Send to lists this computer, phones and the destinations linked in Retis Notify, in the person's
 // language: the view writes them as the page value the list draws (send_choices), only when they changed.
 async function loadPlaces(){
  if(snapshot||disposed)return;
  let rows;try{rows=(await call('alerts_destinations',{})).destinations||[];}catch{return;}
  const named=Object.fromEntries(rows.map(d=>[d.id,(t(PLACE[d.kind]||'Linked destination')+' · '+(d.label||'')).slice(0,80)]));
  const changed=JSON.stringify(named)!==JSON.stringify(places);places=named;
  const choices=[{value:'desktop',text:t('This computer')},{value:'phone',text:t('Phone')},
   ...rows.filter(d=>d.state==='active').map(d=>({value:d.id,text:named[d.id]}))];
  const values=await formValues();
  if(JSON.stringify(values.send_choices||null)!==JSON.stringify(choices)&&typeof bridge.setParameters==='function'){
   try{await bridge.setParameters({send_choices:choices});}catch{}
  }
  if(changed&&!removing)alertsList.redraw();
 }
 async function addAlert(alert,raise=false){
  return serial(async()=>{
   const answer=await call('alerts_add',alert);
   await reload();alertsList.select(answer.alert.id);
   note(t('Added')+': '+alertName(answer.alert));
   return answer.alert;
  },'Adding… {0} s',raise);
 }
 add.addEventListener('click',async()=>{
  if(busy)return;
  try{live();await addAlert(fromForm(await formValues()));}catch(error){note(say(error.message),true);}
 });

 // --- one alert --------------------------------------------------------------------------------------------------
 function drawAlert(a,pane){
  pane.replaceChildren();removing=removing===a.id?removing:null;
  const head=el('div','al-head'),title=el('h3','',alertName(a)),state=el('span','al-chip',t(a.state));state.dataset.state=a.state==='active'?'live':'';
  head.append(title,state);
  // The condition under the title only when the alert has a name of its own; otherwise the title already says it.
  const said=a.name?el('p','al-said',a.symbol+' · '+conditionText(a.condition)):null;
  const actions=el('div','al-actions');
  if(!snapshot){
   if(a.state==='active'){const pause=btn('Pause');pause.addEventListener('click',()=>setState(a.id,'pause'));actions.append(pause);}
   else{const resume=btn('Resume');resume.addEventListener('click',()=>setState(a.id,'resume'));actions.append(resume);}
   // Removing asks once more, in the window: it cannot be undone.
   if(removing===a.id){
    const sure=el('span','al-said',t('Remove this alert?')),yes=btn('Yes, remove','al-danger'),no=btn('Cancel');
    yes.addEventListener('click',()=>{removing=null;remove(a.id);});no.addEventListener('click',()=>{removing=null;alertsList.redraw();});
    actions.append(sure,yes,no);
   }else{const gone=btn('Remove','al-danger');gone.addEventListener('click',()=>{removing=a.id;alertsList.redraw();});actions.append(gone);}
   // Where it goes is the person's choice: the form's Send to, applied with this button (no AI action does it).
   const sendTo=btn("Use the form's Send to");sendTo.addEventListener('click',()=>applySendTo(a));actions.append(sendTo);
   // Its source too: the form's Source, applied with this button (an AI app names one in change_alert).
   const useSource=btn("Use the form's Source");useSource.addEventListener('click',()=>applySource(a));actions.append(useSource);
  }
  const c=a.condition||{},quote=a.quote||null;
  const conditionFields=[{label:t('Symbol'),value:a.symbol||t('Every stock')},{label:t('Condition'),value:kindText(c.kind)}];
  if(!(c.kind==='tag'||SENT.includes(c.kind)||c.kind==='news'))conditionFields.push({label:t('Price source'),value:sourceOfAlert(a)});
  if(c.kind==='news'){
   conditionFields.push(c.topic?{label:t('Topic'),value:c.topic}:null,c.source?{label:t('Source'),value:sourceText(c.source)}:null,
    c.words?{label:t('Words'),value:c.words}:null,{label:t('Note'),value:say('News alerts now follow what analysts say: add a sentiment or tag alert instead.')});
  }
  else if(c.kind==='tag')conditionFields.push(c.tag?{label:t('Tag'),value:c.tag}:null,c.words?{label:t('Words'),value:c.words}:null);
  else if(SENT.includes(c.kind))conditionFields.push({label:t('Sentiment level'),value:score(c.level)},{label:t('Window'),value:f(t('{0} h'),c.hours||6)},
   c.min_confidence!=null?{label:t('Min confidence'),value:String(c.min_confidence)}:null);
  else if(MOVE.includes(c.kind))conditionFields.push({label:t('Percent'),value:c.percent+'%'},{label:t('Basis'),value:t(c.basis==='set_price'?'When set':'Previous close')});
  else if(IND.includes(c.kind)){
   conditionFields.push({label:t('Indicator'),value:indicatorName(c.indicator)});
   if(c.against!=='price')conditionFields.push({label:t('Level'),value:price(c.level)});
  }
  else if(LINE.includes(c.kind))conditionFields.push({label:t('From'),value:when(c.line?.from?.at)+' · '+price(c.line?.from?.price)},
   {label:t('To'),value:when(c.line?.to?.at)+' · '+price(c.line?.to?.price)});
  else conditionFields.push({label:t('Level'),value:price(c.level)});
  const sourceName=quote?sourceWords((listing?.feed?.sources||[]).find(s=>s.resource===quote.source)?.name)
   ||(String(quote.source||'').startsWith('keyed:')?t('Your key')+(listing?.feed?.keyed?.name?' · '+listing.feed.keyed.name:''):''):'';
  const analyst=listing?.analyst||{};
  const analystKind=c.kind==='tag'||SENT.includes(c.kind);
  const nowFields=analystKind?[{label:t('Checked by'),value:analyst.state==='no-analyst'?say(analyst.reason):(analyst.source||t('Local Analyst'))},
   {label:t('Watching'),value:t('Checks every 3 minutes')},
   ...(SENT.includes(c.kind)?[a.sentiment&&a.sentiment.opinions?{label:t('Sentiment now'),value:score(a.sentiment.average)+' · '+f(t('{0} opinions'),a.sentiment.opinions)}
    :{label:t('Sentiment now'),value:t('No opinions in this window yet')}]:[])]
   :c.kind==='news'?[]:quote?[{label:t('Price'),value:price(quote.price)},{label:t('Change'),value:percent(quote.changePercent)},
   {label:t('Observed'),value:quote.observedAt,kind:'datetime'},...ageFields(quote),{label:t('Source'),value:sourceName}]
   :[{label:t('Price'),value:t('Waiting for a price')}];
  if(a.price_reason&&!analystKind&&c.kind!=='news')nowFields.push({label:t('Latest price'),value:say(a.price_reason)});
  const origin={view:'this window',chart:'a chart',ai:'an AI app'}[a.origin?.kind]||'';
  // An indicator alert's value now, from the Calculator, or why there is none yet.
  if(IND.includes(c.kind)){
   const i=a.indicator||{};
   nowFields.push(i.state==='ready'?{label:t('Indicator now'),value:price(i.value)}
    :{label:t('Indicator now'),value:i.reason?say(i.reason):t(i.state==='waiting'||!i.state?'Waiting for a value':i.state)});
   if(i.calculator)nowFields.push({label:t('Calculator'),value:i.calculator});
  }
  const groups=[{label:t('Condition'),fields:conditionFields},{label:t('Now'),fields:nowFields},
   {label:t('Repeat'),fields:[{label:t('Repeat'),value:t(a.repeat==='every'?'Every time':'Once')},
    a.repeat==='every'?{label:t('Cooldown'),value:(a.cooldown_minutes||15)+' '+t('minutes')}:null,
    {label:t('Expires'),value:a.expires_at||t('Never'),kind:a.expires_at?'datetime':''}]},sendToGroup(a),
   {label:t('History'),fields:[{label:t('Fired count'),value:Number(a.fired_count)||0},
    a.last_fired_at?{label:t('Last fired'),value:a.last_fired_at,kind:'datetime'}:null,
    {label:t('Created'),value:a.created_at,kind:'datetime'},origin?{label:t('Made in'),value:a.origin?.title==='News Monitor'?t('News Monitor'):t(origin)}:null]}];
  if(a.note)groups.push({label:t('Note'),fields:[{label:t('Note'),value:a.note}]});
  // Its latest firings, each a time and what it said, as labelled fields (not a list of items to choose from).
  const recent=(listing?.recent||[]).filter(e=>e.alert===a.id).slice(0,10);
  if(recent.length)groups.push({label:t('Recent firings'),fields:recent.map(e=>({label:when(e.at),value:firedText(e)}))});
  const facts=el('div');facts.innerHTML=kit.fieldsMarkup(groups,{locale:context.locale,timezone:context.timezone,format:context.format});
  pane.append(...[head,said,actions,facts].filter(Boolean));
 }
 async function setState(id,how,raise=false){
  return serial(async()=>{
   const answer=await call(how==='pause'?'alerts_pause':'alerts_resume',{id});
   await reload();note(t(how==='pause'?'Paused':'Resumed')+': '+alertName(answer.alert));
   return answer.alert;
  },null,raise);
 }
 function remove(id){
  serial(async()=>{const answer=await call('alerts_remove',{id});await reload();note(t('Removed')+': '+answer.symbol);},null);
 }

 // --- what fired -------------------------------------------------------------------------------------------------
 function drawFired(e,pane){
  pane.replaceChildren();
  const head=el('div','al-head'),title=el('h3','',e.name||e.symbol),state=el('span','al-chip',t(e.read?'Read':'Unread'));
  head.append(title,state);
  const said=el('p','al-said',firedText(e)),actions=el('div','al-actions');
  if(!e.read&&!snapshot){const mark=btn('Mark read');mark.addEventListener('click',()=>markRead([e.event]));actions.append(mark);}
  const d=e.detail||{};
  const shown=e.delivered==='shown'?'Shown':e.delivered==='no-manager'?'Not shown: Retis MAS Manager is not running':e.delivered==='pending'?'Waiting':'Not shown';
  if(SENT.includes(d.kind)){
   const facts=el('div');facts.innerHTML=kit.fieldsMarkup([{label:t('Fired'),fields:[{label:t('Time'),value:e.at,kind:'datetime'},
    {label:t('Symbol'),value:e.symbol},{label:t('Average'),value:score(d.average)},{label:t('Opinions'),value:Number(d.opinions)||0},
    {label:t('Window'),value:f(t('{0} h'),d.hours||6)},{label:t('Sentiment level'),value:score(d.level)},
    d.latestAt?{label:t('Newest opinion'),value:d.latestAt,kind:'datetime'}:null,{label:t('Notification'),value:t(shown)},...sentFields(e)]}],
    {locale:context.locale,timezone:context.timezone,format:context.format});
   pane.append(head,said,actions,facts);return;
  }
  if(d.kind==='news'||d.kind==='tag'){
   const stories=(d.stories||[]).map(s=>({label:when(s.taggedAt||s.publishedAt)+(s.analyst?' · '+s.analyst:s.source?' · '+s.source:''),value:s.title}));
   const facts=el('div');facts.innerHTML=kit.fieldsMarkup([{label:t('Fired'),fields:[{label:t('Time'),value:e.at,kind:'datetime'},
    {label:t('Symbol'),value:e.symbol||t('Every stock')},{label:t('New stories'),value:Number(d.count)||stories.length},
    {label:t('Notification'),value:t(shown)},...sentFields(e)]},{label:t('Stories'),fields:stories}],{locale:context.locale,timezone:context.timezone,format:context.format});
   const first=(d.stories||[])[0];
   if(first?.url&&typeof bridge.openLink==='function'){const open=btn('Story');open.addEventListener('click',()=>bridge.openLink(first.url));actions.append(open);}
   pane.append(head,said,actions,facts);return;
  }
  const fields=[{label:t('Time'),value:e.at,kind:'datetime'},{label:t('Symbol'),value:e.symbol},{label:t('Price'),value:price(d.price)},
   d.level!=null?{label:t('Level'),value:price(d.level)}:null,
   d.moved!=null?{label:t('Change'),value:percent(d.moved)}:null,
   {label:t('Observed'),value:d.observedAt,kind:'datetime'},{label:t('Notification'),value:t(shown)},...sentFields(e)];
  const facts=el('div');facts.innerHTML=kit.fieldsMarkup([{label:t('Fired'),fields}],{locale:context.locale,timezone:context.timezone,format:context.format});
  pane.append(head,said,actions,facts);
 }
 async function markRead(list,raise=false){
  return serial(async()=>{
   const answer=await call('alerts_read',list?{events:list}:{all:true});
   await loadFired();await reload();note(t('Marked read'));
   return answer;
  },null,raise);
 }
 readAll.addEventListener('click',()=>{if(!busy)markRead(null);});
 test.addEventListener('click',()=>{
  if(busy)return;
  serial(async()=>{const answer=await call('alerts_test',{language:context.locale||'en'});
   if(answer.shown)note(t('The test notification was shown.'));else note(t('Retis MAS Manager is not running'),true);},null);
 });
 refreshButton.addEventListener('click',()=>{if(!busy)serial(async()=>{await reload();if(tab==='fired')await loadFired();await loadPlaces();},null);});

 // --- tabs ---------------------------------------------------------------------------------------------------------
 function show(next){
  tab=next==='fired'?'fired':'alerts';
  alertsTab.setAttribute('aria-selected',String(tab==='alerts'));firedTab.setAttribute('aria-selected',String(tab==='fired'));
  alertsBox.hidden=tab!=='alerts';firedBox.hidden=tab!=='fired';readAll.hidden=snapshot||tab!=='fired';
  if(tab==='fired'&&!snapshot){const stop=firedList.wait(t('Working… {0} s'));loadFired().catch(error=>{stop();firedList.note(say(error.message),true);});}
 }
 alertsTab.addEventListener('click',()=>show('alerts'));firedTab.addEventListener('click',()=>show('fired'));

 // --- what an AI app may do (release.py VIEW_ACTIONS): each runs the steps a click runs ---------------------------
 const alerts=()=>listing?.alerts||[];
 // An alert as people name it: its name in the list, else its symbol when only one alert watches it.
 function find(name){
  const wanted=String(name||'').trim(),lower=wanted.toLowerCase(),rows=alerts();
  let found=rows.filter(a=>alertName(a).toLowerCase()===lower);
  if(!found.length)found=rows.filter(a=>a.symbol.toLowerCase()===lower);
  if(!found.length)found=rows.filter(a=>alertName(a).toLowerCase().includes(lower));
  if(found.length===1)return found[0];
  throw Error(f(t(found.length?'Two alerts are named "{0}"; name it as the list does.':'No alert named "{0}".'),wanted));
 }
 const summary=a=>({alert:alertName(a),symbol:a.symbol,condition:conditionText(a.condition),state:a.state,repeat:a.repeat,
  ...(a.repeat==='every'?{cooldown_minutes:a.cooldown_minutes}:{}),...(a.note?{note:a.note}:{}),...(a.expires_at?{expires_at:a.expires_at}:{}),
  ...(a.source?.resource?{source:sourceOfAlert(a)}:{}),
  fired_count:Number(a.fired_count)||0,...(a.last_fired_at?{last_fired_at:a.last_fired_at}:{}),
  ...(a.quote?{price:a.quote.price,change_percent:a.quote.changePercent,observed_at:a.quote.observedAt,...(a.quote.checkedAt?{checked_at:a.quote.checkedAt}:{})}:{}),
  ...(a.price_reason?{price_reason:a.price_reason}:{})});
 function conditionOf(input){
  const kind=input.condition;
  if(MOVE.includes(kind)){if(!(input.percent>0))throw Error('Give a percent above 0.');return {kind,percent:input.percent,basis:input.basis||'previous_close'};}
  if(LINE.includes(kind)){if(!input.line)throw Error('Give the line: two points, each a time and a price.');return {kind,line:input.line};}
  if(IND.includes(kind)){
   if(!input.indicator)throw Error('Give the indicator: its calculation, parameters and, for macd, component.');
   if(input.against==='price')return {kind,indicator:input.indicator,against:'price'};
   if(typeof input.level!=='number')throw Error('Give the indicator level.');
   return {kind,indicator:input.indicator,level:input.level};
  }
  if(kind==='tag'){const tag=String(input.tag||'').trim(),words=String(input.words||'').trim();
   if(!tag&&!words)throw Error('Give the tag, the words or both.');return {kind,...(tag?{tag}:{}),...(words?{words}:{})};}
  if(SENT.includes(kind)){
   if(typeof input.level!=='number'||input.level<-100||input.level>100)throw Error('Give a sentiment level from -100 to 100.');
   return {kind,level:input.level,...(HOURS.includes(input.hours)?{hours:input.hours}:{}),
    ...(typeof input.min_confidence==='number'?{min_confidence:input.min_confidence}:{})};
  }
  if(!(input.level>0))throw Error('Give a level above 0.');return {kind,level:input.level};
 }
 const actions={
  describe:async()=>{
   if(!snapshot)await reload();
   const feed=listing?.feed||{},form=await formValues().catch(()=>({}));
   return {alerts:alerts().map(summary),unread:Number(listing?.unread)||0,tab,
    price_sources:(feed.sources||[]).map(s=>s.name),sources:['Automatic',...sourceChoices().map(sourceLabel)],notifications:listing?.manager?'Retis MAS Manager shows them':'Retis MAS Manager is not running',
    form:{symbol:form.symbol||'',condition:form.kind||'',value:form.value??null,basis:form.basis||'',indicator:form.indicator||'',period:form.period??null,hours:form.hours??null,tag:form.tag||'',words:form.words||'',repeat:form.repeat||'',cooldown_minutes:form.cooldown_minutes??null,note:form.note||''},
    limits:listing?.limits||{}};
  },
  add_alert:async input=>{
   live();
   const symbol=String(input.symbol||'').trim().toUpperCase(),condition=conditionOf(input);
   if(!symbol&&condition.kind!=='tag')throw Error('Give the symbol.');
   const alert={...(symbol?{symbol}:{}),condition,repeat:input.repeat||'once',language:context.locale||'en',origin:{kind:'ai'}};
   for(const key of ['cooldown_minutes','name','note','expires_at'])if(input[key]!=null&&input[key]!=='')alert[key]=input[key];
   const source=input.source!=null?sourceNamed(input.source):null;if(source)alert.source=source;
   const added=await addAlert(alert,true);
   return {added:summary(added)};
  },
  change_alert:async input=>{
   live();const a=find(input.alert),fields={},before={};
   if(input.condition){fields.condition=conditionOf(input);before.condition=a.condition.kind;Object.assign(before,a.condition.kind&&MOVE.includes(a.condition.kind)?{percent:a.condition.percent,basis:a.condition.basis||'previous_close'}:LINE.includes(a.condition.kind)?{line:a.condition.line}
    :IND.includes(a.condition.kind)?{indicator:a.condition.indicator,...(a.condition.against==='price'?{against:'price'}:{level:a.condition.level})}:{level:a.condition.level});}
   for(const key of ['repeat','cooldown_minutes','name','note','expires_at'])if(key in input){fields[key]=input[key];before[key]=a[key]??(key==='expires_at'?null:key==='repeat'?'once':key==='cooldown_minutes'?15:'');}
   if('source' in input){fields.source=sourceNamed(input.source);before.source=a.source?.resource?sourceOfAlert(a):'Automatic';}
   if(!Object.keys(fields).length)throw Error('Name what changes.');
   const changed=await serial(async()=>{const answer=await call('alerts_change',{id:a.id,fields});await reload();alertsList.select(a.id);return answer.alert;},null,true);
   return {changed:summary(changed),undo:{action:'change_alert',input:{alert:alertName(changed),...before}}};
  },
  pause_alert:async input=>{live();const a=find(input.alert);const done=await setState(a.id,'pause',true);
   return {paused:summary(done),undo:{action:'resume_alert',input:{alert:alertName(done)}}};},
  resume_alert:async input=>{live();const a=find(input.alert);const done=await setState(a.id,'resume',true);
   return {resumed:summary(done),undo:{action:'pause_alert',input:{alert:alertName(done)}}};},
  list_fired:async input=>{
   const parameters={limit:Math.min(Number(input?.limit)||20,200)};
   if(input?.alert)parameters.id=find(input.alert).id;
   const answer=await call('alerts_fired',parameters);
   return {fired:(answer.events||[]).map(e=>({alert:e.name||e.symbol,at:e.at,said:firedText(e),read:!!e.read})),unread:answer.unread};
  },
  mark_read:async input=>{
   live();let list=null;
   if(input?.alert){const a=find(input.alert);list=(await call('alerts_fired',{id:a.id,limit:200})).events.filter(e=>!e.read).map(e=>e.event);if(!list.length)return {read:0};}
   const answer=await markRead(list,true);return {read:answer.read,unread:answer.unread};
  },
  show_tab:async input=>{show(input.tab);return {tab};},
 };
 try{for(const [name,fn] of Object.entries(actions))bridge.actions?.handle?.(name,fn);}catch{}
 alertsList.handleActions(bridge.actions,{find:'find_alerts',open:'open_alerts'});
 firedList.handleActions(bridge.actions,{find:'find_fired',open:'open_fired'});

 // --- start --------------------------------------------------------------------------------------------------------
 show('alerts');
 if(snapshot){note(t('This view shows a snapshot; switch it to live content first.'));}
 else reload(true).then(loadPlaces).finally(()=>schedule());
 return ()=>{disposed=true;clearTimeout(timer);document.removeEventListener('phemacast:context',onContext);alertsList.dispose();firedList.dispose();};
}
const bridge=globalThis.phemacastAgentView;
if(bridge&&typeof document!=='undefined'){const root=document.querySelector('#local-alerts');if(root)globalThis.disposeLocalAlerts=mount(root,bridge);}
})();
