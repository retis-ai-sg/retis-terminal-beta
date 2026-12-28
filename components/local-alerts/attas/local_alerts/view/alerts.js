/* Local Alerts: the person's price alerts, kept on this computer by Local Alerts, through its one `alerts-local`
   reference. Three lists, each beside the chosen item (phemacast's list-detail kit, which the release puts before this
   script): the alerts, what fired, and the briefings (briefings.js, also before). The alerts' first entry, New alert,
   opens the alert form in the detail pane with Add alert under it; an alert's Change draws the same form in its own
   detail, with Save changes and Cancel. An alert's conditions are rows, left · comparison · right, either side the
   price, its change, the volume or a calculation, the right side also a number (Alvin, 2026-12-21: "Conditions in the
   detail"). The forms are phemacast's declarative controls (kit/controls.mjs, joined before
   this script), and their values are this window's page values, which the Terminal keeps. When the Terminal's language
   changes, the open page is drawn again in it with what it already holds (`open`, at the end). */
(()=>{
'use strict';
const REF='alerts-local',POLL_MS=10000,NEW='new',LIMIT=1e12;
const LEVEL=['crosses_above','crosses_below','crosses','above','below'];
const LINE=['line_crosses_above','line_crosses_below','line_crosses'];
const MOVE=['move_up','move_down','move'];
const IND=['indicator_crosses_above','indicator_crosses_below','indicator_crosses','indicator_above','indicator_below'];
// What either side of a condition's row may be, in both languages (release.py puts Local Alerts' operands.catalog()
// before this script); Local Alerts' own answer replaces it once read.
const OPERANDS=globalThis.localAlertsOperands||{fields:{},ops:{},settings:{},calculations:{}};
const MAX_RULES=5;
// A new alert's first row (release.py FIRST_RULE): the price crosses above a number.
const FIRST_RULE=Object.freeze({left:'price',left_settings:{},op:'crosses_above',right:'number',right_settings:{},value:null,margin:null});
const newRule=()=>JSON.parse(JSON.stringify(FIRST_RULE));
// An older condition's comparison as a row's (a level, or an indicator against a level or the price).
const ROW_OP={crosses_above:'crosses_above',crosses_below:'crosses_below',crosses:'crosses',above:'ge',below:'le'};
const COOLDOWNS=[1,5,15,30,60,240,1440];
const COOLDOWN_TEXT={1:'1 min',5:'5 min',15:'15 min',30:'30 min',60:'1 hour',240:'4 hours',1440:'1 day'};
// Why an alert waits for the source it names (feed.py `standing`).
const WAITS={'another-mas-manager':'run by another MAS Manager, so not used; choose another source','not-available':'not available now'};
// The key stream's states, as the chip says them.
const KEY_STATE={'no-source':'source not found','no-plaza':'Plaza not reachable','no-mapping':'no live mapping'};
// Analyst conditions (Local Analyst on this computer): a stock's sentiment over a window, or a tag on a new story.
const SENT=['sentiment_above','sentiment_below'];
const HOURS=[1,3,6,12,24,72,168];
const HOURS_TEXT={1:'1 hour',3:'3 hours',6:'6 hours',12:'12 hours',24:'1 day',72:'3 days',168:'7 days'};
// The conditions the form offers (release.py FORM_KINDS), as its Condition list names them: prices and indicators as
// rows, or an analyst's sentiment or tag. A line comes from a chart.
const FORM_KINDS=['compare',...SENT,'tag'];
const FORM_TEXT={compare:'Prices and indicators',sentiment_above:'Sentiment at or above',sentiment_below:'Sentiment at or below',tag:'Analyst tag or words'};
// The forms' page values when the window has none yet (release.py PARAMETERS), and those the alert form shows.
const BLANK={symbol:'',kind:'compare',conditions:[newRule()],match:'all',value:0,hours:6,tag:'',words:'',repeat:'once',
 cooldown_minutes:15,note:'',deliver:['desktop','phone'],style:'short',price_source:'',briefing_text:'',briefing_name:'',briefing_times:'',
 briefing_days:'weekdays',briefing_weekdays:[],briefing_dates:'',briefing_until:'',briefing_zone:'',briefing_symbols:'',briefing_hours:24,
 briefing_ai:true,briefing_deliver:['desktop','phone'],briefing_style:'short'};
const ALERT_KEYS=['symbol','kind','conditions','match','value','hours','tag','words','repeat','cooldown_minutes','note','deliver','style','price_source'];
const KIND_EN={compare:'Prices and indicators',news:'News',sentiment_above:'Sentiment at or above',sentiment_below:'Sentiment at or below',tag:'Analyst tag or words',crosses_above:'Crosses above',crosses_below:'Crosses below',crosses:'Crosses',above:'At or above',below:'At or below',
 line_crosses_above:'Crosses above a line',line_crosses_below:'Crosses below a line',line_crosses:'Crosses a line',
 move_up:'Up by',move_down:'Down by',move:'Moves by',
 indicator_crosses_above:'crosses above',indicator_crosses_below:'crosses below',indicator_crosses:'crosses',
 indicator_above:'is at or above',indicator_below:'is at or below'};
const BRIEFINGS=globalThis.localAlertsBriefings;
// A quote's time with its offset, as contracts.py QUOTE_TIME_TEXT takes it (also +0800, any digits of a second).
const QUOTE_TIME_TEXT=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})$/;
const ZH={...BRIEFINGS.ZH,'Local Alerts & Briefings':'本機警示與定時摘要','Alerts':'警示','Fired':'已觸發','Fired ({0})':'已觸發（{0} 則未讀）','Add alert':'新增警示',
 'New':'新增','New alert':'新警示','Change':'修改','Price change':'漲跌幅','Saved':'已儲存','Nothing changed.':'沒有變更。',
 'Changes to {0} were not saved.':'{0} 的修改沒有儲存。','Up by %':'上漲 %','Down by %':'下跌 %','Moves by %':'漲跌 %',
 'Indicator crosses above':'指標向上穿越','Indicator crosses below':'指標向下穿越','Indicator at or above':'指標達到或高於',
 'Indicator at or below':'指標達到或低於','Price crosses above indicator':'價格向上穿越指標','Price crosses below indicator':'價格向下穿越指標',
 'MACD signal':'MACD 訊號線','MACD histogram':'MACD 柱狀體','Bollinger upper':'布林上軌','Bollinger middle':'布林中軌','Bollinger lower':'布林下軌',
 'Period':'週期','e.g. 2330.TW':'例如 2330.TW','e.g. earnings':'例如 財報','e.g. TSMC capex':'例如 台積電 資本支出',
 '1 min':'1 分鐘','5 min':'5 分鐘','15 min':'15 分鐘','30 min':'30 分鐘','1 hour':'1 小時','4 hours':'4 小時','1 day':'1 天',
 '3 hours':'3 小時','6 hours':'6 小時','12 hours':'12 小時','3 days':'3 天','7 days':'7 天','Test notification':'測試通知','Mark all read':'全部標為已讀',
 'Refresh':'更新','How to Use':'使用說明','Alert':'警示','State':'狀態','Symbol':'代號','Fired count':'觸發次數','Last fired':'上次觸發',
 'Created':'建立時間','Time':'時間','active':'監看中','paused':'已暫停','fired':'已觸發','expired':'已過期','Read':'已讀','Unread':'未讀',
 'Crosses above':'向上穿越','Crosses below':'向下穿越','Crosses':'穿越','At or above':'達到或高於','At or below':'達到或低於',
 'Crosses above a line':'向上穿越畫線','Crosses below a line':'向下穿越畫線','Crosses a line':'穿越畫線',
 'Up by':'上漲','Down by':'下跌','Moves by':'漲跌','(from the previous close)':'（較前一收盤）','(from when it was set)':'（較設定時）',
 'Pause':'暫停','Resume':'恢復','Remove':'移除','Remove this alert?':'確定移除此警示？','Yes, remove':'確定移除','Cancel':'取消',
 'Mark read':'標為已讀','Condition':'條件','Level':'價位','Line':'畫線','From':'起點','To':'終點','Percent':'幅度','Basis':'基準',
 'Previous close':'前一收盤','When set':'設定時','Now':'目前','Price':'價格','Observed':'報價時間','Source':'來源',
 'Repeat':'重複','Once':'一次','Every time':'每次','Cooldown':'間隔','Expires':'到期','Never':'不到期','History':'紀錄','Made in':'建立於',
 'this window':'此視窗','a chart':'圖表','an AI app':'AI 應用程式','Note':'備註','Recent firings':'最近觸發','Notification':'通知',
 'Send to':'傳送到','Off this computer':'電腦以外','This computer':'這台電腦','Paired phone':'已配對的手機','Email':'電子郵件','Linked destination':'已連結的目的地',
 'Full text':'完整內容','What fired, no values':'只說觸發，不含數值','Content-free':'不含內容','Pushed':'已推播','Not linked':'未連結','Sent':'已傳送',
 'Limit reached':'已達上限','Points cap used up':'本月點數上限已用完','Offline':'未連線','Another account':'其他帳號','Stopped':'已停止','Not sent':'未傳送',
 'Choose where to send it in Send to.':'請在「傳送到」選擇要送到哪裡。',
 'LINE and email messages pass through Retis\'s servers and that service\'s. Content-free sends only "open Retis".':'LINE 與電子郵件的訊息會經過 Retis 和該服務的伺服器。不含內容的訊息只寫「請開啟 Retis」。',
 'Shown':'已顯示','Not shown: Retis MAS Manager is not running':'未顯示：Retis MAS Manager 未執行',
 'Retis MAS Manager didn\'t answer in time. The notification may have been shown.':'Retis MAS Manager 沒有及時回應。通知可能已經顯示。',
 'Not sent: Retis MAS Manager didn\'t answer.':'未傳送：Retis MAS Manager 沒有回應。',
 'Retis MAS Manager refused the notification: {0}':'Retis MAS Manager 拒絕了這則通知：{0}','Retis MAS Manager refused the notification.':'Retis MAS Manager 拒絕了這則通知。','Not shown':'未顯示','Waiting':'等待中',
 'It counts only prices newer than this alert. The newest is from {0}; it is checked when the next one comes, such as at the next open.':'此警示只採用比它更新的報價。目前最新的報價時間是 {0}；下一筆報價進來時（例如下次開盤）才會檢查。',
 'Not shown: {0}':'未顯示：{0}','Not sent to this computer':'未傳送到這台電腦','this computer can\'t show them':'這台電腦無法顯示',
 'Send to can also send it to a paired phone, LINE or email.':'可以在「傳送到」改送到已配對的手機、LINE 或電子郵件。',
 'Price source':'報價來源','No price source on this computer':'這台電腦沒有報價來源','automatic':'自動','Notifications':'通知',
 'Retis MAS Manager shows them':'由 Retis MAS Manager 在這台電腦上顯示','Retis MAS Manager is not running':'Retis MAS Manager 未執行',
 'No alerts yet.':'尚無警示。','No alerts match.':'沒有符合的警示。',
 'Nothing has fired yet.':'尚未觸發任何警示。','Nothing matches.':'沒有符合的項目。','Search alerts':'搜尋警示','Search':'搜尋',
 'Loading alerts… {0} s':'載入警示… {0} 秒','Adding… {0} s':'新增中… {0} 秒','Working… {0} s':'處理中… {0} 秒',
 'Added':'已新增','Paused':'已暫停','Resumed':'已恢復','Removed':'已移除','Marked read':'已標為已讀',
 'Type a symbol.':'請輸入代號。','Type a level above 0.':'請輸入大於 0 的價位。',
 'Type a percent above 0.':'請輸入大於 0 的幅度。','A line is drawn on a chart.':'畫線警示請在圖表上建立。',
 'The test notification was shown.':'已顯示測試通知。','Watching':'監看','unread':'則未讀','minutes':'分鐘','Waiting for a price':'等待報價',
 'Price age':'報價距今','Last checked':'最後確認','Latest price':'最新價格','Under a minute':'不到 1 分鐘','{0} min':'{0} 分鐘','{0} h {1} min':'{0} 小時 {1} 分鐘','{0} days':'{0} 天',
 'No new prices':'收不到報價','not getting prices':'收不到報價','no live stream, reading prices instead':'沒有即時串流，改為定時讀取',
 '1 alert gets no new prices now, so it can\'t fire.':'1 個警示目前收不到新報價，因此不會觸發。','{0} alerts get no new prices now, so they can\'t fire.':'{0} 個警示目前收不到新報價，因此不會觸發。','Price stream':'報價串流',
 'retrying':'重試中','refused':'被拒絕','live':'即時','waiting':'等待中','Local Alerts returned no result.':'本機警示沒有回傳結果。',
 'This view shows a snapshot; switch it to live content first.':'此視圖顯示快照；請先切換到即時內容。','No alert named "{0}".':'沒有名為「{0}」的警示。',
 'Two alerts are named "{0}"; name it as the list does.':'有兩個警示名為「{0}」；請使用清單上的名稱。',
 'Your key':'你的金鑰','ready':'就緒','source not found':'找不到來源','Plaza not reachable':'讀不到 Plaza','no live mapping':'沒有即時對應',
 'Automatic':'自動','The key\'s source':'金鑰的來源',
 'No source named "{0}".':'沒有名為「{0}」的來源。','not ready':'尚未就緒','outside MAS Manager':'非 MAS Manager 執行',
 'run by another MAS Manager, so not used; choose another source':'由另一個 MAS Manager 執行，因此不使用；請選擇其他來源','not available now':'目前無法使用',
 'Choose the source again.':'請重新選擇來源。',
 'Pinned to':'限定連線','crosses above':'向上穿越','crosses below':'向下穿越','crosses':'穿越','is at or above':'達到或高於',
 'is at or below':'達到或低於','Indicator':'指標','Value':'數值','Calculator':'計算器','Not enough daily bars yet':'日線資料還不夠',
 'Waiting for a value':'等待數值','Type the indicator level.':'請輸入指標的數值。','unavailable':'無法取得',
 'warming_up':'資料不足','Indicator now':'指標目前',
 'News':'新聞','New stories':'新報導','Topic':'主題','Words':'關鍵字','Every stock':'所有股票','Stories':'報導','Story':'報導',
 'and {0} more':'另有 {0} 則','Local RSS':'Local RSS','Local RSS is not running on this computer.':'這台電腦沒有執行 Local RSS。',
 'Checked by':'檢查者','Checks every 3 minutes':'每 3 分鐘檢查一次','News alerts are made in the News Monitor.':'新聞警示請在新聞監測中建立。',
 'RSS':'RSS 訂閱','Announcements':'公告','News Monitor':'新聞監測',
 'Sentiment at or above':'情緒達到或高於','Sentiment at or below':'情緒達到或低於','Analyst tag or words':'分析師標記或關鍵字','Tag':'標記',
 'Window':'期間','Sentiment now':'目前情緒','Sentiment level':'情緒門檻','Newest opinion':'最新看法','{0} opinions':'{0} 則','Average':'平均','Opinions':'則數','Min confidence':'最低信心','Analyst':'分析師',
 'No opinions in this window yet':'這段期間還沒有評分','{0} h':'{0} 小時','Local Analyst':'本機分析師',
 'Type a sentiment level from -100 to 100.':'請輸入 -100 到 100 的情緒分數。',
 'Type a tag or words.':'請輸入標記或關鍵字。','or':'或','Tagged':'標記時間',
 'Tags and sentiment come from Local Analyst on this computer: its news sources, analysts and AssetStorage, set in its Analyst Sentiment page.':
  '標記與情緒來自這台電腦的 Local Analyst：它的新聞來源、分析師與檔案庫，在「分析師情緒」頁設定。',
 'Prices and indicators':'價格與指標','Condition {0}':'條件 {0}','Add condition':'再加一個條件',
 'Crosses above: only when it moves from below to above. At or above: whenever it is there.':'向上穿越：由下往上越過時才通知；達到或高於：只要在這個價位以上就通知。','Match':'符合','All conditions':'全部條件',
 'Any condition':'任一條件','Margin':'容差','and':'且','Number':'數值','Add a condition.':'請至少加入一個條件。',
 'Choose the left side of condition {0}.':'請選擇條件 {0} 的左邊。','Choose the comparison of condition {0}.':'請選擇條件 {0} 的比較方式。',
 'Choose the right side of condition {0}.':'請選擇條件 {0} 的右邊。','Type the number of condition {0}.':'請輸入條件 {0} 的數值。',
 'Type a number for {0} in condition {1}.':'請在條件 {1} 的「{0}」輸入數字。',
 'The margin of condition {0} is a number of 0 or more.':'條件 {0} 的容差需為 0 或以上的數字。'};
// The MAS Manager's words when this computer has nothing to show a notification with (attas/mas_manager/agent.py).
const NO_NOTIFIER='This computer has no notifier the Manager can use.';
// What Local Alerts says (store.py, contracts.py), in a Chinese viewer's words; one this view doesn't know stays as it came.
const SAID_ZH={...BRIEFINGS.SAID_ZH,'This alert is no longer here; it may have been removed.':'這個警示已不在，可能已被移除。',
 // Why Retis MAS Manager refused a notification (attas/mas_manager/agent.py notify), as the Test notification shows it.
 'Too many notifications this minute; try again shortly.':'這一分鐘的通知太多了，請稍後再試。',
 'This computer has no notifier the Manager can use.':'這台電腦沒有 Retis MAS Manager 可用的通知功能。',
 'A line needs two different times.':'畫線需要兩個不同的時間點。','Choose an expiry in the future.':'請選擇未來的到期時間。',
 'This alert has expired. Choose a later expiry, or none, to watch again.':'此警示已過期。請選擇較晚的到期時間或不設到期，即可再次監看。',
 'Give a time with its offset, such as 2026-12-03T09:00:00+08:00.':'請輸入含時區的時間，例如 2026-12-03T09:00:00+08:00。',
 'This source has no room for another live price stream now. Closing a page that shows live prices makes room.':'這個來源目前沒有空間再開一條即時報價串流。關閉一個顯示即時報價的頁面即可空出位置。',
 'Not enough daily bars yet for this indicator.':'這個指標的日線資料還不夠。',
 'No source on this computer gives daily bars now.':'這台電腦目前沒有提供日線的來源。',
 'This computer is not connected to a Plaza. Connect it in Retis MAS Manager first.':'這台電腦沒有連上 Plaza。請先在 Retis MAS Manager 連線。',
 'No Calculator this computer trusts on Plaza is running now.':'Plaza 上目前沒有這台電腦信任的計算器在執行。',
 'No Data Consultant this computer trusts on Plaza plans data now.':'Plaza 上目前沒有這台電腦信任的資料顧問可規劃資料。',
 'The Data Consultant could not be asked.':'目前無法詢問資料顧問。',
 'Retis MAS Manager is not running, so the Data Consultant\'s mapping cannot be read.':'Retis MAS Manager 未執行，因此讀不到資料顧問的對應。',
 'Retis MAS Manager couldn\'t handle this request; it may be another version.':'Retis MAS Manager 無法處理這個請求，可能是版本不符。',
 'Retis MAS Manager didn\'t answer in time.':'Retis MAS Manager 沒有及時回應。',
 'Local Analyst is not running on this computer.':'這台電腦沒有執行 Local Analyst。',
 'News alerts now follow what analysts say: add a sentiment or tag alert instead.':'新聞警示已改為依分析師的看法：請改新增情緒或標記警示。',
 'This tag alert watches every stock; add a new alert to watch a price or a sentiment.':'這個標記警示監看所有股票；請新增警示來監看價格或情緒。'};
const SAID_ZH_PATTERNS=[...BRIEFINGS.SAID_ZH_PATTERNS,[/^Local Alerts keeps at most (\d+) alerts/,m=>'本機警示最多保存 '+m[1]+' 個警示。請先移除不再需要的警示。'],
 [/^Local Alerts watches at most (\d+) indicator alerts/,m=>'本機警示最多同時監看 '+m[1]+' 個指標警示。請先暫停或移除一個。'],
 [/^Local Alerts watches at most (\d+) analyst alerts/,m=>'本機警示最多同時監看 '+m[1]+' 個分析師警示。請先暫停或移除一個。'],
 [/^(.+) gave no latest price\.$/,m=>m[1]+' 沒有提供最新價格。'],[/^(.+) gave no latest price: (.+)$/s,m=>m[1]+' 沒有提供最新價格：'+m[2]],
 [/^(.+) did not answer: (.+)$/s,m=>m[1]+' 沒有回應：'+m[2]],[/^(.+) publishes no latest quotes\.$/,m=>m[1]+' 沒有發布最新報價。'],
 [/^The Data Consultant publishes no latest quotes for (.+)\.$/,m=>'資料顧問沒有 '+m[1]+' 的最新報價對應。'],
 [/^Invalid ([^:]*):/,m=>'輸入無效：'+m[1]]];
const HELP_EN='Local Alerts & Briefings runs on this computer and watches the prices a source streams: one running here, or the source your own key is for. '
 +'Choose New alert at the top of the list: the symbol, then each condition as a row, left · comparison · right. Either side is the price, '
 +'its change %, the volume or a calculation (averages, RSI, MACD, KD, Bollinger and more, on daily bars with the latest price as today\'s close, '
 +'its settings beside it); the right side may also be a number. Crosses above / below fire when the left side moves through the right, '
 +'> ≥ < ≤ whenever it holds, = within its margin. Add condition adds a row (up to 5); Match says whether all of them must hold or any one. '
 +'Then Add alert. A repeating alert fires at most once in its cooldown. When one fires, Retis MAS Manager shows a notification on this '
 +'computer and it is listed under Fired. Choose an alert to pause, resume, change (Change, then Save changes) or remove it. Alerts on a line come from a chart. '
 +'With your own data-provider key and the source it is for (Retis MAS Manager → Local Alerts & Briefings → Settings; a source on this computer '
 +'or on a Plaza this computer is linked to), the listings that source covers stream in real time; the key goes only to that source\'s vendor. '
 +'Source chooses where an alert\'s prices come from: Automatic (the first source here that streams quotes, your MAS Manager\'s own first), the key\'s source, '
 +'or a source on this computer (never one another MAS Manager runs). Calculations are made by the Calculator on your Plaza through Retis MAS Manager, '
 +'at most once a minute each. An alert made before, on a level, a move or an indicator, shows as rows when you change it. '
 +'When a source on this computer streams no new price for 2 minutes, its latest price is read instead, less often while nothing changes; while the stream itself is stopped, after about 30 seconds; '
 +'Price age and Last checked in an alert\'s detail say how old its price is. '
 +'Analyst alerts read what Local Analyst keeps on this computer: Sentiment at or above / below fires when the average score its '
 +'stock rules gave the stock\'s news over the Window reaches Value (-100 to +100), again only after a newer score; Analyst tag or words fires '
 +'when an analyst tags a new story with Tag, or a story an analyst tagged has every one of Words in its headline or summary '
 +'(either is enough), for the symbol, or any stock when Symbol is empty. Both are checked every 3 minutes. '
 +'Send to chooses where a firing goes: this computer, a paired phone with notifications on, and the LINE accounts and email addresses '
 +'you linked in Retis Notify. Off this computer caps what those messages say; the price source\'s terms may allow less. '
 +'An alert\'s Change changes its Source and Send to too.';
const HELP_ZH='本機警示與定時摘要在這台電腦執行，監看報價來源串流的價格：這台電腦上執行的來源，或你的金鑰所屬的來源。選擇清單最上方的「新警示」：填入代號，'
 +'每個條件一列，左邊 · 比較 · 右邊。兩邊都可以是價格、漲跌幅、成交量，或計算（均線、RSI、MACD、KD、布林通道等，以日線計算，今日收盤以最新價格代入，參數在旁邊調整）；'
 +'右邊也可以是數值。「向上／向下穿越」在左邊穿過右邊時觸發，> ≥ < ≤ 只要成立就觸發，「=」在容差內觸發。「新增條件」加入一列（最多 5 列）；「符合」選擇全部條件或任一條件成立。'
 +'填好後按「新增警示」。'
 +'重複的警示在間隔內最多觸發一次。觸發時，Retis MAS Manager 會在這台電腦顯示通知，並列在「已觸發」中。選取警示可暫停、恢復、修改（按「修改」後按「儲存變更」）或移除。畫線警示請在圖表上建立。'
 +'在 Retis MAS Manager → 本機警示與定時摘要 → 設定 填入你自己的資料供應商金鑰並選擇它所屬的來源（這台電腦上的，或這台電腦連結的 Plaza 上的）後，該來源涵蓋的商品會即時串流；金鑰只會送到該來源的供應商。'
 +'「來源」選擇警示的價格來自哪裡：自動（這台電腦第一個串流報價的來源，優先使用你的 MAS Manager 自己的）、金鑰的來源，或這台電腦上的某個來源（不會使用由另一個 MAS Manager 執行的來源）。'
 +'計算由 Retis MAS Manager 經 Plaza 請計算器計算，每個最多每分鐘一次。之前建立的價位、漲跌幅或指標警示，修改時會以條件列顯示。'
 +'這台電腦上的來源 2 分鐘沒有串流新價格時，會改為讀取它的最新價格，價格沒有變動時讀取次數會減少；串流本身停止時，約 30 秒後就改為讀取；警示詳細資料的「報價距今」和「最後確認」顯示價格有多舊。'
 +'分析師警示讀取這台電腦上 Local Analyst 保存的資料：「情緒達到或高於／低於」在期間內分析師對該股新聞的平均分數達到數值（-100 到 +100）時觸發，'
 +'之後要有更新的評分才會再觸發；「分析師標記或關鍵字」在分析師為新報導加上該標記，或分析師標記過的報導標題或摘要含有所有關鍵字時觸發（任一即可），'
 +'限該代號，代號留空則為所有股票。兩者每 3 分鐘檢查一次。'
 +'「傳送到」選擇觸發時送到哪裡：這台電腦、已配對並開啟通知的手機，以及你在 Retis 通知連結的 LINE 與電子郵件。'
 +'「電腦以外」限制這些訊息的內容；報價來源的條款可能限制更多。警示的「修改」也能變更它的來源與傳送到。';

const chinese=context=>/^zh/i.test(context.locale||'');
/** Draws the page. `before`: what the page it replaces held (its `dispose`), when a new language draws it again; it is shown
 * as it was, and nothing is read again. */
function mount(root,bridge,context,before=null){
 const zh=chinese(context);
 const t=key=>zh?(ZH[key]||key):key;
 // Where an alert goes (release 0.3 #2): this computer, the phones and the owner's linked destinations, each named by
 // its kind (never an address or an id), and each firing's answer for each of them.
 const PLACE={desktop:'This computer',phone:'Paired phone',line:'LINE',email:'Email'};
 const SENT_STATE={shown:'Shown',pushed:'Pushed','not-linked':'Not linked',sent:'Sent',limit:'Limit reached','no-points':'Points cap used up',
  offline:'Offline','other-account':'Another account',stopped:'Stopped',failed:'Not sent'};
 const STYLE={full:'Full text',short:'What fired, no values',none:'Content-free'};
 // A linked destination by its kind and label (LINE · My phone), as the form's Send to lists it.
 const placesOf=rows=>Object.fromEntries(rows.map(d=>[d.id,(t(PLACE[d.kind]||'Linked destination')+' · '+(d.label||'')).slice(0,80)]));
 const activeOf=rows=>rows.filter(d=>d.state==='active');
 let destinations=before?.destinations||[],places=placesOf(destinations),linked=activeOf(destinations);
 // How many paired phones take the pushes, as Local Alerts last said (null: not said), and whether the forms' Paired phone
 // was unticked for it once since the page opened.
 let phones=before?.phones??null,phonesUnticked=!!before?.phonesUnticked;
 const placeName=key=>PLACE[key]?t(PLACE[key]):places[key]||t('Linked destination');
 const sentFields=e=>Object.entries(e.sent||{}).filter(([key])=>key!=='desktop').map(([key,state])=>({label:placeName(key),value:t(SENT_STATE[state]||'Not sent')}));
 function sendToGroup(a,styles=STYLE){
  const places=a.deliver&&a.deliver.length?a.deliver:['desktop','phone'],off=places.some(p=>!['desktop','phone'].includes(p));
  return {label:t('Send to'),fields:[{label:t('Send to'),value:places.map(placeName).join(', ')},
   off?{label:t('Off this computer'),value:t(styles[a.style||'short'])}:null,
   off?{label:t('Note'),value:t('LINE and email messages pass through Retis\'s servers and that service\'s. Content-free sends only "open Retis".')}:null]};
 }
 const f=(text,...args)=>String(text).replace(/\{(\d)\}/g,(_,n)=>String(args[Number(n)]??''));
 const say=message=>{const text=String(message||'');if(!zh)return text;if(Object.hasOwn(SAID_ZH,text))return SAID_ZH[text];
  for(const [pattern,words] of SAID_ZH_PATTERNS){const m=pattern.exec(text);if(m)return words(m);}return text;};
 // This page's words, for what the status line says: it is told as a function of them (`note`), so the page drawn in its
 // place tells it again in its own. A refusal is an error whose `said` does the same (an argument may be one too).
 const wording={t,f,say};
 const refusal=(key,...args)=>{const said=w=>w.f(w.t(key),...args.map(arg=>typeof arg==='function'?arg(w):arg));return Object.assign(Error(said(wording)),{said});};
 const errorText=(error,w=wording)=>error.said?error.said(w):w.say(error.message);
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
 const btn=(text,cls)=>{const n=el('button',cls,t(text));n.type='button';return n;};
 // What a button does when the person presses it, one at a time: while an action runs, its waiting line counts from the
 // press and these buttons are dimmed and do nothing, so a second press never makes a second alert or
 // briefing. aria-disabled, not disabled: the pressed button keeps the keyboard's place.
 const lock=n=>{if(busy)n.setAttribute('aria-disabled','true');else n.removeAttribute('aria-disabled');};
 const press=(n,fn)=>{n.dataset.press='';lock(n);n.addEventListener('click',()=>{if(!busy)fn();});return n;};
 const lockAll=()=>{for(const n of root.querySelectorAll('button[data-press]'))lock(n);};
 const kit=globalThis.phemacastListDetail,controls=globalThis.localAlertsControls;
 if(!kit||typeof kit.mountListDetail!=='function')throw Error('This view release lacks its list-detail kit.');
 if(!controls||typeof controls.renderControls!=='function'||typeof controls.typingIn!=='function'||typeof controls.afterTyping!=='function')throw Error('This view release lacks its controls kit.');
 const snapshot=context.sourceMode==='snapshot';
 // editing: the alert whose detail shows the form (Change), with its row as it was then and the New alert form's values
 // before it, which come back after Save changes or Cancel. form: the alert form drawn now, {body, alert}. draft: the
 // page values as this view last read or set them.
 let disposed=false,timer=null,busy=false,asking=0,tab=before?.tab||'alerts',listing=before?.listing||null,events=before?.events||[],removing=before?.removing||null,
  lastUnread=before?.lastUnread??-1,editing=before?.editing||null,form=null,noted=null;
 // Counts what is under way (a call, a change of the page values, a click waiting for its turn): the page isn't drawn
 // again in another language meanwhile.
 const counted=fn=>async(...given)=>{asking++;try{return await fn(...given);}finally{asking--;}};
 // One object for the view's life: the controls kit keeps the values it was drawn with and sends a value only when it
 // differs from them, so the draft is changed in place, never replaced (a field typed away and back is saved both times).
 const draft={...BLANK,...before?.draft};
 const refill=v=>{for(const key of Object.keys(draft))if(!(key in v))delete draft[key];Object.assign(draft,v);};

 // --- numbers and words ------------------------------------------------------------------------------------------
 const price=value=>{const n=Number(value);if(!Number.isFinite(n))return '';
  const [whole,part='']=Math.abs(n).toFixed(4).replace(/0+$/,'').replace(/\.$/,'').split('.');
  return (n<0?'-':'')+whole.replace(/\B(?=(\d{3})+(?!\d))/g,',')+(part?'.'+part:'');};
 // What a search looks in: the words as shown, and once more with the numbers' thousands commas taken out, so 2124
 // finds a price shown as 2,124 and 2,124 still finds it.
 const findable=parts=>{const text=parts.filter(Boolean).join(' '),plain=text.replace(/(\d),(?=\d{3}(?!\d))/g,'$1');
  return plain===text?text:text+' '+plain;};
 const sideNow=value=>value===null||value===undefined||value===''?'—':price(value);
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
  if(c.kind==='compare')return (c.rules||[]).map(ruleText).join(' '+t(c.match==='any'?'or':'and')+' ');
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
 // What either side of a row may be (operands.py), as people say it: Price, SMA(20), MACD(12, 26, 9) 訊號線, 1,050.
 const catalog=()=>listing?.operands||OPERANDS;
 const words=pair=>Array.isArray(pair)?String(pair[zh?1:0]??pair[0]??''):'';
 function operandName(o){
  if(!o)return '';
  if('number' in o)return price(o.number);
  if('field' in o)return words(catalog().fields[o.field])||o.field;
  const spec=catalog().calculations[o.calculation];
  if(!spec)return indicatorName(o);
  const title=words(spec.title),head=title.split(' ')[0];
  const numbers=Object.values(o.parameters||{}).map(v=>typeof v==='number'?price(v):String(v));
  // An output named as its calculation (ADX's adx) adds nothing to the name.
  const part=o.component?words(spec.components?.[o.component]):'',short=/^[A-Z%]{2,}$/.test(head)?head:title;
  return short+(numbers.length?'('+numbers.join(', ')+')':'')+(part&&!short.split(' ').includes(part)?' '+part:'');
 }
 // A comparison inside a sentence: "crosses above", "≥" (the list of choices keeps its capital).
 const opName=op=>{const said=(words(catalog().ops[op])||op).replace('（容差內）','').replace(' (within margin)','');
  return zh?said:said.charAt(0).toLowerCase()+said.slice(1);};
 const ruleText=r=>operandName(r.left)+' '+opName(r.op)+' '+operandName(r.right)+(r.op==='eq'&&r.margin?' ±'+price(r.margin):'');
 const alertName=a=>a.name||((a.symbol||t('Every stock'))+' · '+conditionText(a.condition));
 // What one firing said, in the viewer's language (the notification itself is in the alert's own).
 function firedText(e){
  const d=e.detail||{},now=price(d.price);
  if(SENT.includes(d.kind))return e.symbol+' '+kindText(d.kind)+' '+score(d.level)+' · '+t('Average')+' '+score(d.average)+' ('+(Number(d.opinions)||0)+')';
  if(d.kind==='news'||d.kind==='tag'){const first=(d.stories||[])[0]?.title||'',more=Math.max((Number(d.count)||1)-1,0);
   return first+(more?(zh?'（':' (')+f(t('and {0} more'),more)+(zh?'）':')'):'');}
  if(d.kind==='compare'){const a=alerts().find(x=>x.id===e.alert);return e.symbol+(a?' '+conditionText(a.condition):'')+' · '+t('Price')+' '+now;}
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
 const bar=el('div','al-bar'),brand=el('span','al-wordmark',t('Local Alerts & Briefings')),chips=el('span','al-chips');
 const sourceChip=el('span','al-chip al-price-part'),keyChip=el('span','al-chip al-price-part'),managerChip=el('span','al-chip');keyChip.hidden=true;
 chips.append(sourceChip,keyChip,managerChip);
 const tabs=el('div','al-tabs'),alertsTab=btn('Alerts'),firedTab=btn('Fired'),briefingsTab=btn('Briefings');
 for(const node of [alertsTab,firedTab,briefingsTab]){node.setAttribute('role','tab');tabs.append(node);}
 const readAll=btn('Mark all read'),test=btn('Test notification'),refreshButton=btn('Refresh'),help=btn('How to Use');
 // Mark all read shows on the Fired tab only; the test notification is a setup check, so it sits with How to Use.
 bar.append(brand,chips,tabs,readAll,refreshButton,help);readAll.hidden=true;
 const status=el('p','al-status');status.setAttribute('role','status');
 // Said on every tab while alerts get no price at all, with why; gone once one comes.
 const noPrices=el('p','al-no-prices al-price-part');noPrices.setAttribute('role','status');noPrices.hidden=true;
 const helpPanel=el('div','al-help');const helpText=el('span','',zh?HELP_ZH:HELP_EN);helpPanel.append(helpText,test);helpPanel.hidden=!before?.help;
 help.addEventListener('click',()=>{helpPanel.hidden=!helpPanel.hidden;});
 const alertsBox=el('div','al-list-box'),firedBox=el('div','al-list-box'),briefingsBox=el('div','al-list-box al-briefings');firedBox.hidden=briefingsBox.hidden=true;
 root.replaceChildren(bar,status,noPrices,helpPanel,alertsBox,firedBox,briefingsBox);
 if(snapshot)for(const node of [readAll,test])node.hidden=true;
 let waiting=null,readFailed=false;
 // What the status line says stays until the person's next action (a change in a form, another row or tab, a button):
 // `clear`. The page's own reads every POLL_MS take away only what a failed read said (`failed`), once one works.
 const note=(said,error=false,failed=false)=>{readFailed=failed;if(waiting){waiting.stop();waiting=null;}status.textContent=(typeof said==='function'?said(wording):said)||'';
  status.className='al-status'+(error?' al-error':'');noted=said?{said,error,failed}:null;};
 const noteError=(error,failed=false)=>note(w=>errorText(error,w),true,failed);
 const clear=()=>{if(!busy&&!snapshot)note('');};
 // A list's onSelect also tells of the same row drawn again with news of its own (a new price): that is no action.
 const clearOnRow=()=>{let last;return (row,key)=>{if(last!==undefined&&key!==last)clear();last=key;};};
 // A call's waiting seconds where its answer will show (AGENTS.md: every query shows its waiting seconds).
 const wait=label=>{note('');waiting=kit.waitingLine(status,t(label),context.locale);return ()=>{if(waiting){waiting.stop();waiting=null;}};};

 // The list's first entry, kept first in its own group whatever the sort: its detail is the form for a new alert.
 const NEW_ROW=Object.freeze({id:NEW,name:t('New alert'),isNew:true,symbol:''});
 const rowsOf=()=>snapshot?[]:[NEW_ROW,...alerts().map(a=>editing&&a.id===editing.id?editing.row:a)];
 // Drawn again, each list starts from where it was (its choice, filter, sort, folds and width) rather than what is kept.
 const keptOf=was=>was?{read:async()=>was,...(bridge.kept?.write?{write:(key,value)=>bridge.kept.write(key,value)}:{})}:bridge.kept;
 const alertsList=kit.mountListDetail(alertsBox,{name:'alerts',onSelect:clearOnRow(),label:t('Alerts'),locale:context.locale,kept:keptOf(before?.alertsList),start:before?.alertsList,filter:t('Search alerts'),
  columns:[{key:'name',label:t('Alert'),value:a=>alertName(a)},
   {key:'state',label:t('State'),align:'end',value:a=>a.isNew?null:a.state,text:a=>a.isNew?'':t(a.prices_stopped?'No new prices':a.state)},
   {key:'symbol',label:t('Symbol'),hidden:true},
   {key:'fired',label:t('Fired count'),hidden:true,sort:'number',value:a=>Number(a.fired_count)||0},
   {key:'last',label:t('Last fired'),hidden:true,sort:'time',value:a=>a.last_fired_at||null},
   {key:'created',label:t('Created'),hidden:true,sort:'time',value:a=>a.created_at||null}],
  sort:{key:'created',descending:true},key:a=>a.id,state:a=>a.isNew?NEW:a.prices_stopped?'stopped-prices':a.state,itemName:a=>alertName(a),
  group:a=>a.isNew?{key:NEW,label:t('New'),rank:0}:{key:'alerts',label:t('Alerts'),rank:1},
  search:a=>a.isNew?a.name:findable([alertName(a),a.symbol,conditionText(a.condition),a.note]),
  empty:t('No alerts yet.'),none:t('No alerts match.'),
  detail:(a,pane)=>{if(a.isNew)drawNew(pane);else drawAlert(a,pane);return ()=>{form=null;};}});
 const firedList=kit.mountListDetail(firedBox,{name:'fired',onSelect:clearOnRow(),label:t('Fired'),locale:context.locale,kept:keptOf(before?.firedList),start:before?.firedList,filter:t('Search'),
  columns:[{key:'name',label:t('Alert'),value:e=>e.name||e.symbol},
   {key:'at',label:t('Time'),sort:'time',below:true,value:e=>e.at||null,text:e=>when(e.at)},
   {key:'symbol',label:t('Symbol'),hidden:true}],
  sort:{key:'at',descending:true},key:e=>String(e.event),state:e=>e.read?'read':'unread',itemName:e=>(e.name||e.symbol)+' '+when(e.at),
  search:e=>findable([e.name,e.symbol,firedText(e)]),empty:t('Nothing has fired yet.'),none:t('Nothing matches.'),
  detail:(e,pane)=>drawFired(e,pane)});

 // --- calls ------------------------------------------------------------------------------------------------------
 const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'r'+Date.now().toString(36)+Math.floor(Math.random()*1e12).toString(36);}};
 const call=counted(async(operation,parameters={})=>{
  const reply=await bridge.invoke({compositionReference:REF,sourceMode:'parameters',input:{operation,parameters,request_key:requestKey()}});
  if(reply?.error)throw Error(String(reply.error));
  const result=reply?.response;
  if(!result)throw refusal('Local Alerts returned no result.');
  return result;
 });
 // One change at a time; a click while another runs waits for it. An AI app's action (`raise`) gets the error back.
 const idle=()=>new Promise(resolve=>{const check=()=>busy&&!disposed?setTimeout(check,150):resolve();check();});
 const serial=counted(async(fn,label,raise=false)=>{
  while(busy&&!disposed)await idle();
  if(disposed){if(raise)throw Error('The view closed.');return undefined;}
  busy=true;const stop=wait(label||'Working… {0} s');lockAll();
  try{return await fn();}catch(error){stop();noteError(error);if(raise)throw Error(say(error.message));return undefined;}
  finally{stop();busy=false;lockAll();schedule(1500);}
 });
 function live(){if(snapshot)throw refusal('This view shows a snapshot; switch it to live content first.');}

 // --- reading --------------------------------------------------------------------------------------------------
 function take(value){
  const sourcesBefore=JSON.stringify(sourceChoices()),analystBefore=analystNote();listing=value;
  // An alert removed while its form was open: the New alert form gets its values back.
  if(editing&&!alerts().some(a=>a.id===editing.id)){const was=editing;editing=null;setValues(was.before).catch(()=>null);}
  alertsList.update(rowsOf(),{detail:true});
  // The form's Source lists what Local Alerts offers now, and its analyst line whether Local Analyst runs.
  if(JSON.stringify(sourceChoices())!==sourcesBefore||analystNote()!==analystBefore)drawFormSoon();
  const unread=Number(value.unread)||0;
  // What fired is read again when something new fired, or while it is shown.
  if(tab==='fired'||!firedLoaded||unread!==lastUnread)loadFired().catch(()=>{});
  lastUnread=unread;tellFeed(value);
 }
 // The bar's words for it: how many are unread, and what watches prices.
 function tellFeed(value){
  const unread=Number(value.unread)||0;
  firedTab.textContent=unread?f(t('Fired ({0})'),unread):t('Fired');  // in Chinese, how many are unread (#1178)readAll.disabled=!unread;
  const streams=value.feed?.streams||[],sources=value.feed?.sources||[];
  const plain=streams.filter(s=>!String(s.resource).startsWith('keyed:'));
  const stopped=alerts().filter(a=>a.prices_stopped);
  const liveOne=plain.find(s=>s.state==='live'),named=liveOne||plain[0];
  if(!sources.length){sourceChip.textContent=t('No price source on this computer');sourceChip.dataset.state='none';}
  else{const source=sources.find(s=>s.resource===named?.resource)||sources[0];
   sourceChip.textContent=t('Price source')+': '+sourceWords(source?.name)+(named?' · '+t(stopped.length?'not getting prices':named.state==='retrying'&&!alerts().some(a=>a.price_reason)?'no live stream, reading prices instead':named.state||'waiting'):'');
   sourceChip.dataset.state=stopped.length?'none':liveOne?'live':'';}
  noPrices.hidden=!stopped.length;
  noPrices.textContent=stopped.length?[stopped.length===1?t('1 alert gets no new prices now, so it can\'t fire.'):f(t('{0} alerts get no new prices now, so they can\'t fire.'),stopped.length),...new Set([named?.state==='retrying'?named.reason:'',...stopped.map(a=>a.price_reason)].filter(Boolean).map(say))].join(zh?'':' '):'';
  // The MAS Manager runs but found nothing to show a notification with here (a computer with no notifier, such as
  // Linux without notify-send): said here too, not only on each firing (#1166).
  const unable=value.manager&&value.notifier;
  managerChip.textContent=t('Notifications')+': '+t(unable?'this computer can\'t show them':value.manager?'Retis MAS Manager shows them':'Retis MAS Manager is not running');
  managerChip.title=unable?say(value.notifier):'';
  managerChip.dataset.state=value.manager&&!unable?'live':'none';
  // With the owner's own key (set in Retis MAS Manager, with the source it is for): its stream's state, and why it
  // isn't streaming. No vendor is named here: the source's own name is.
  const keyed=value.feed?.keyed,keyStream=keyed&&streams.find(s=>String(s.resource).startsWith('keyed:'));
  keyChip.hidden=!keyed;
  if(keyed){keyChip.textContent=t('Your key')+(keyed.name?' · '+keyed.name:'')+': '+t(KEY_STATE[keyStream?.state||keyed.state]||keyStream?.state||keyed.state);
   keyChip.dataset.state=keyStream?.state==='live'?'live':keyed.state==='ready'?'':'none';}
  for(const chip of [sourceChip,keyChip,managerChip])chip.title=chip.textContent;  // the whole text when the chip is cut short
  if(keyed)keyChip.title+=[keyStream?.reason||keyed.reason,keyed.hosts?.length?t('Pinned to')+' '+keyed.hosts.join(', '):''].filter(Boolean).map(x=>'\n'+say(x)).join('');
 }
 let firedLoaded=!!before?.firedLoaded,firedError=before?.firedError||null;  // firedError: why Fired's last read failed, as its list says it
 async function loadFired(){
  const answer=await call('alerts_fired',{limit:200});firedLoaded=true;firedError=null;
  events=answer.events||[];firedList.update(events,{detail:true});
  return answer;
 }
 async function reload(first=false){
  if(snapshot||disposed)return;
  const stop=first?alertsList.wait(t('Loading alerts… {0} s')):null;
  try{take(await call('alerts_list',{language:context.locale||'en'}));if(!busy&&readFailed)note('');}
  catch(error){if(stop)stop();if(first)alertsList.note(errorText(error),true);else noteError(error,true);}
 }
 const poll=()=>Promise.all([reload(),tab==='briefings'?briefings.reload():null]);
 function schedule(ms=POLL_MS){clearTimeout(timer);if(!disposed&&!snapshot)timer=setTimeout(()=>{poll().finally(()=>schedule());},ms);}

 // --- the form: phemacast's declarative controls in the detail pane, its values this window's page values ----------
 const formValues=counted(async()=>{
  const answer=typeof bridge.parameters==='function'?await bridge.parameters():null;
  return {...BLANK,...(answer?.values||context.parameters||{})};
 });
 // A gesture's values go to the Terminal, which keeps them with the window. `changes` counts them and `saving` those on
 // their way, so a read of the page values that began before a change never puts the older values back (#706: the
 // condition chosen a moment ago turned back into the one before, and the alert was saved with it).
 let changes=0,saving=0;
 const setValues=counted(async set=>{
  changes++;saving++;
  try{
   Object.assign(draft,set);
   if(!snapshot&&typeof bridge.setParameters==='function')await bridge.setParameters(set);
  }finally{saving--;}
 });
 // The page values as the Terminal keeps them, or null when the form changed while they were read (what the form holds
 // is newer).
 async function freshValues(){
  if(saving)return null;
  const at=changes,v=await formValues();
  return at===changes&&!saving?v:null;
 }
 // A new condition, Repeat or Send to changes the fields the form shows, so it is drawn again; other values already
 // show what was typed. The controls kit keeps a typed number within its field's limits but leaves the typed text in the
 // box, so a number that lands on a limit is drawn again too: the box shows what is kept. A sentiment level has no
 // limits in its field, so Add alert says what it takes.
 const atLimit=set=>Object.entries(set).some(([key,value])=>typeof value==='number'&&(key==='value'||ROW_KEY.test(key))
  &&(Math.abs(value)===LIMIT||(/_(left|right)_/.test(key)&&(value===SETTING_MAX||value===SETTING_MIN))));
 async function changed(set){
  clear();
  try{
   // The conditions' rows: each field is bound to a name of its own (r0_left, r1_value, r0_right_period), kept in the
   // form's values in place; the rows go to the Terminal as the one page value `conditions`. Add condition and a row's
   // remove mark ask for a row more or less.
   const rows=Object.keys(set).filter(key=>ROW_KEY.test(key)||key==='add_rule'||key==='remove_rule');
   const page=Object.fromEntries(Object.entries(set).filter(([key])=>!rows.includes(key)));
   let redraw=['kind','repeat','deliver','match'].some(key=>key in set)||atLimit(set);
   if(rows.length){
    const next=JSON.parse(JSON.stringify(Array.isArray(draft.conditions)&&draft.conditions.length?draft.conditions:[newRule()]));
    for(const key of rows){
     if(key==='add_rule'){if(next.length<MAX_RULES)next.push(newRule());redraw=true;continue;}
     if(key==='remove_rule'){next.splice(Number(set.remove_rule),1);if(!next.length)next.push(newRule());redraw=true;continue;}
     scope[key]=set[key];
     const [,index,field,setting]=ROW_KEY.exec(key),row=next[Number(index)];if(!row)continue;
     if(setting)row[field+'_settings']={...(row[field+'_settings']||{}),[setting]:set[key]};
     else{
      row[field]=set[key];
      // A side newly chosen starts from its calculation's usual settings, shown beside it.
      if(field==='left'||field==='right'){const spec=catalog().calculations[String(set[key]||'').split(':')[0]];
       row[field+'_settings']=spec?{...spec.parameters}:{};redraw=true;}
      if(field==='op')redraw=true;
     }
    }
    page.conditions=next;
   }
   for(const [key,value] of Object.entries(page))if(key!=='conditions')scope[key]=value;
   // The draft holds the change at once, so the form is drawn with it now, not once the Terminal has kept it (#703: Add
   // condition and ✕ showed nothing for 2.5-3 s).
   const saved=setValues(page);
   if(redraw)drawForm();
   await saved;
  }catch(error){noteError(error);}
 }
 // Whether the person is typing in the form (controls-entry.mjs keeps it: the confined frame has no activeElement). The
 // form is drawn again now when they aren't, else once they leave it.
 const typing=()=>!!form&&controls.typingIn(form.body);
 const formAgain=()=>{if(!disposed)drawForm();};
 const drawFormSoon=()=>{if(typing())controls.afterTyping(form.body,formAgain);else drawForm();};
 const pair=(name,text,control)=>[{type:'label',name:name+'_label',text},{name,...control}];
 const bound=(state,name)=>({dataBindings:{[state]:{'$param':'/'+name}}});
 const choice=(name,text,items)=>pair(name,text,{type:'comboBox',dropDownStyle:'dropDownList',...bound('selectedValue',name),items});
 const offComputer=list=>Array.isArray(list)&&list.some(x=>x!=='desktop'&&x!=='phone');
 // Under an analyst condition, one line: Local Analyst on this computer gives its tags and scores,
 // and where they are set up, in Local Analyst's own words; once Local Alerts has found Local Analyst isn't running
 // here, that too, as an alert's detail says it.
 function analystNote(){
  const analyst=listing?.analyst||{},from=t('Tags and sentiment come from Local Analyst on this computer: its news sources, analysts and AssetStorage, set in its Analyst Sentiment page.');
  return analyst.state==='no-analyst'&&analyst.reason?from+(zh?'':' ')+say(analyst.reason):from;
 }
 const analystLine=()=>[{type:'label',name:'kind_note_label',text:''},{type:'panel',name:'kind_note',controls:[{type:'label',name:'kind_note_text',text:analystNote()}]}];
 // Send to: this computer, phones and the destinations linked in Retis Notify, each in the person's words (never an
 // address), and any the value already names.
 function sendItems(chosen){
  const items=[{value:'desktop',text:t('This computer')},{value:'phone',text:t('Paired phone')},...linked.map(d=>({value:d.id,text:placeName(d.id)}))];
  for(const value of Array.isArray(chosen)?chosen:[])if(!items.some(item=>item.value===value))items.push({value,text:placeName(value)});
  return items;
 }
 // Source: Automatic, then the sources Local Alerts offers; the one an alert being changed names stays listed, in its words.
 function sourceItems(value){
  const items=[{value:'',text:t('Automatic')},...sourceChoices().slice(0,16).map(c=>({value:c.resource,text:sourceLabel(c)}))];
  if(value&&!items.some(item=>item.value===value)){const a=editing&&alerts().find(x=>x.id===editing.id);items.push({value,text:a?sourceOfAlert(a):value});}
  return items;
 }
 // --- the conditions' rows: left · comparison · right, either side a field or a calculation, the right also a number --
 // A side as a row names it (price, number, sma, macd:signal), and back: a calculation takes its usual settings with
 // those typed beside it.
 const choiceOf=o=>'number' in o?'number':'field' in o?o.field:o.calculation+(o.component?':'+o.component:'');
 const settingsOf=o=>Object.fromEntries(Object.entries(o?.parameters||{}).filter(([,v])=>typeof v==='number'));
 function operandOf(choice,settings,n){
  const cat=catalog();
  if(Object.hasOwn(cat.fields,choice))return {field:choice};
  const [name,component]=String(choice||'').split(':'),spec=cat.calculations[name];
  if(!spec)return null;
  const parameters={...spec.parameters};
  for(const [key,value] of Object.entries(settings||{})){
   if(typeof value!=='number'||!Number.isFinite(value))throw refusal('Type a number for {0} in condition {1}.',w=>w.words(cat.settings[key])||key,n);
   parameters[key]=value;
  }
  return {calculation:name,parameters,...(component?{component}:{})};
 }
 // The rows an alert's condition reads as: its rules, or an older level, indicator or move from the previous close; null
 // when it reads as none (a line, a move from when it was set, an indicator Local Alerts doesn't list).
 function rowsOfCondition(c){
  if(!c)return null;
  const row=(left,op,right,value=null,margin=null)=>({left:choiceOf(left),left_settings:settingsOf(left),op,right:choiceOf(right),
   right_settings:settingsOf(right),value,margin});
  if(c.kind==='compare')return (c.rules||[]).map(r=>row(r.left,r.op,r.right,'number' in r.right?r.right.number:null,r.margin??null));
  if(LEVEL.includes(c.kind))return [row({field:'price'},ROW_OP[c.kind],{number:c.level},c.level)];
  if(IND.includes(c.kind)&&c.indicator&&catalog().calculations[c.indicator.calculation]){
   const op=ROW_OP[c.kind.replace('indicator_','')];
   return [c.against==='price'?row({field:'price'},op,c.indicator):row(c.indicator,op,{number:c.level},c.level)];
  }
  if(MOVE.includes(c.kind)&&c.basis!=='set_price'){
   const up=row({field:'change_percent'},'ge',{number:c.percent},c.percent),down=row({field:'change_percent'},'le',{number:-c.percent},-c.percent);
   return c.kind==='move_up'?[up]:c.kind==='move_down'?[down]:[up,down];
  }
  return null;
 }
 // The condition kind the form shows for an alert, or null when the form cannot show it (a line, drawn on a chart; a
 // news alert; a move from when it was set): such an alert's Change keeps its condition.
 function formKind(c){
  if(!c)return null;
  if(SENT.includes(c.kind)||c.kind==='tag')return c.kind;
  return rowsOfCondition(c)?'compare':null;
 }
 // The rules the rows describe, or an error that says what to fill in.
 function rulesFrom(v){
  const rows=(Array.isArray(v.conditions)?v.conditions:[]).slice(0,MAX_RULES);
  if(!rows.length)throw refusal('Add a condition.');
  return rows.map((r,i)=>{
   const n=i+1,left=r?operandOf(r.left,r.left_settings,n):null;
   if(!left)throw refusal('Choose the left side of condition {0}.',n);
   if(!Object.hasOwn(catalog().ops,r.op))throw refusal('Choose the comparison of condition {0}.',n);
   let right;
   if(r.right==='number'){
    const value=r.value===null||r.value===undefined||r.value===''?NaN:Number(r.value);
    if(!Number.isFinite(value))throw refusal('Type the number of condition {0}.',n);
    right={number:value};
   }else right=operandOf(r.right,r.right_settings,n);
   if(!right)throw refusal('Choose the right side of condition {0}.',n);
   const rule={left,op:r.op,right};
   if(r.op==='eq'&&r.margin!==null&&r.margin!==undefined&&r.margin!==''){
    const margin=Number(r.margin);if(!(margin>=0))throw refusal('The margin of condition {0} is a number of 0 or more.',n);rule.margin=margin;
   }
   return rule;
  });
 }
 // The form's values for the rows: each field bound to a name of its own, so the controls kit sets one at a time.
 const ROW_KEY=/^r(\d)_(left|right|op|value|margin)(?:_([a-z_]+))?$/;
 const SETTING_MIN=0,SETTING_MAX=1000;
 function rowValues(rows){
  const out={};
  (Array.isArray(rows)?rows:[]).slice(0,MAX_RULES).forEach((r,i)=>{
   for(const key of ['left','op','right','value','margin'])out['r'+i+'_'+key]=r?.[key]??null;
   for(const side of ['left','right'])for(const [key,value] of Object.entries(r?.[side+'_settings']||{}))out['r'+i+'_'+side+'_'+key]=value;
  });
  return out;
 }
 // The choices of a side: the quote's fields, a number (the right side only), then each calculation and its outputs.
 function sideItems(right){
  const cat=catalog(),items=Object.entries(cat.fields).map(([value,pair])=>({value,text:words(pair)}));
  if(right)items.push({value:'number',text:t('Number')});
  for(const [name,spec] of Object.entries(cat.calculations)){
   const parts=Object.entries(spec.components||{});
   const title=words(spec.title);
   if(parts.length)for(const [part,pair] of parts)items.push({value:name+':'+part,text:title.split(' ').includes(words(pair))?title:title+' '+words(pair)});
   else items.push({value:name,text:title});
  }
  return items;
 }
 // One row's fields, in one line that wraps: left (and its settings), comparison, right (its settings, or the number),
 // the margin of an =, and the mark that removes the row when there is more than one.
 function ruleControls(r,i,count){
  const cat=catalog(),name=key=>'r'+i+'_'+key;
  const pick=(key,items)=>({type:'comboBox',name:name(key),dropDownStyle:'dropDownList',...bound('selectedValue',name(key)),items});
  const settings=side=>{const spec=cat.calculations[String(r?.[side]||'').split(':')[0]];
   return spec?Object.keys(spec.parameters).map(key=>({type:'numericUpDown',name:name(side+'_'+key),text:words(cat.settings[key])||key,
    minimum:key==='offset'?-SETTING_MAX:SETTING_MIN,maximum:SETTING_MAX,increment:1,decimalPlaces:/period$/.test(key)?0:2,...bound('value',name(side+'_'+key))})):[];};
  return {type:'panel',name:'rule'+i,controls:[
   pick('left',sideItems(false)),...settings('left'),
   pick('op',Object.entries(cat.ops).map(([value,pair])=>({value,text:words(pair)}))),
   pick('right',sideItems(true)),
   ...(r?.right==='number'?[{type:'numericUpDown',name:name('value'),minimum:-LIMIT,maximum:LIMIT,increment:1,decimalPlaces:4,placeholderText:'Number',...bound('value',name('value'))}]:settings('right')),
   ...(r?.op==='eq'?[{type:'numericUpDown',name:name('margin'),text:'Margin',minimum:0,maximum:LIMIT,increment:1,decimalPlaces:4,...bound('value',name('margin'))}]:[]),
   ...(count>1?[{type:'button',name:name('remove'),text:'✕',events:{click:[{action:'setParameter',name:'remove_rule',value:i}]}}]:[])]};
 }
 function rulesControls(v){
  const rows=(Array.isArray(v.conditions)&&v.conditions.length?v.conditions:[FIRST_RULE]).slice(0,MAX_RULES);
  return [
   ...rows.flatMap((r,i)=>[{type:'label',name:'rule'+i+'_label',text:f(t('Condition {0}'),i+1)},ruleControls(r,i,rows.length)]),
   // A crossing and a level read alike, so a row that crosses says how they differ (#1178).
   ...(rows.some(r=>String(r?.op||'').startsWith('crosses'))?[{type:'label',name:'ops_note_label',text:''},{type:'panel',name:'ops_note',
    controls:[{type:'label',name:'ops_note_text',text:t('Crosses above: only when it moves from below to above. At or above: whenever it is there.')}]}]:[]),
   ...(rows.length>1?choice('match','Match',[{value:'all',text:t('All conditions')},{value:'any',text:t('Any condition')}]):[]),
   ...(rows.length<MAX_RULES?[{type:'label',name:'add_rule_label',text:''},
    {type:'button',name:'add_rule',text:'Add condition',events:{click:[{action:'setParameter',name:'add_rule',value:true}]}}]:[])];
 }
 // An alert's values as the form shows them.
 function formOf(a){
  const c=a.condition||{},rows=rowsOfCondition(c);
  return {symbol:a.symbol||'',kind:formKind(c)||BLANK.kind,conditions:rows&&rows.length?rows:[newRule()],
   match:c.kind==='compare'?(c.match==='any'?'any':'all'):c.kind==='move'?'any':'all',value:SENT.includes(c.kind)?Number(c.level)||0:0,
   hours:HOURS.includes(Number(c.hours))?Number(c.hours):6,tag:c.tag||'',words:c.words||'',repeat:a.repeat==='every'?'every':'once',
   cooldown_minutes:COOLDOWNS.includes(Number(a.cooldown_minutes))?Number(a.cooldown_minutes):15,note:a.note||'',
   deliver:a.deliver?.length?[...a.deliver]:['desktop','phone'],style:['full','short','none'].includes(a.style)?a.style:'short',price_source:a.source?.resource||''};
 }
 // The fields an alert of this condition takes; an alert being changed keeps its symbol, and one whose condition the form
 // cannot show keeps that condition, said in words.
 function alertControls(v,a){
  const fixed=!!a&&!formKind(a.condition),kind=FORM_KINDS.includes(v.kind)?v.kind:'compare',tag=kind==='tag',sent=SENT.includes(kind);
  const priceKind=fixed?!['tag','news',...SENT].includes(a.condition?.kind):!(tag||sent);
  const condition=fixed?[{type:'label',name:'kind_label',text:'Condition'},{type:'label',name:'kind_text',text:conditionText(a.condition)}]:[
   ...choice('kind','Condition',FORM_KINDS.map(value=>({value,text:t(FORM_TEXT[value])}))),
   ...(tag||sent?analystLine():[]),
   ...(kind==='compare'?rulesControls(v):[]),
   ...(sent?pair('value','Sentiment level',{type:'numericUpDown',increment:1,decimalPlaces:1,...bound('value','value')}):[]),
   ...(sent?choice('hours','Window',HOURS.map(value=>({value,text:t(HOURS_TEXT[value])}))):[]),
   ...(tag?pair('tag','Tag',{type:'textBox',...bound('text','tag'),placeholderText:'e.g. earnings',maxLength:80}):[]),
   ...(tag?pair('words','Words',{type:'textBox',...bound('text','words'),placeholderText:'e.g. TSMC capex',maxLength:120}):[])];
  return [
   ...pair('symbol','Symbol',{type:'textBox',...bound('text','symbol'),placeholderText:tag?'Every stock':'e.g. 2330.TW',maxLength:40,...(a?{enabled:false}:{})}),
   ...condition,
   ...choice('repeat','Repeat',[{value:'once',text:t('Once')},{value:'every',text:t('Every time')}]),
   ...(v.repeat==='every'?choice('cooldown_minutes','Cooldown',COOLDOWNS.map(value=>({value,text:t(COOLDOWN_TEXT[value])}))):[]),
   ...pair('note','Note',{type:'textBox',...bound('text','note'),maxLength:200}),
   ...pair('deliver','Send to',{type:'checkedListBox',...bound('checkedValues','deliver'),items:sendItems(v.deliver)}),
   ...(offComputer(v.deliver)?choice('style','Off this computer',Object.entries(STYLE).map(([value,text])=>({value,text:t(text)}))):[]),
   ...(priceKind?choice('price_source','Source',sourceItems(v.price_source)):[])];
 }
 // The alert form's values: the page values and each row's fields by their own names. One object for the view's life,
 // filled again in place before each draw and changed in place by each gesture (the controls kit compares a gesture
 // with the object the form was drawn with).
 const scope={};
 function fillScope(){for(const key of Object.keys(scope))delete scope[key];Object.assign(scope,draft,rowValues(draft.conditions));}
 // The alert form into `pane` (or again into the form drawn now).
 function drawForm(pane=null,a=null){
  if(!pane&&!form)return;
  const body=pane?el('div','al-form'):form.body;
  if(pane){form={body,alert:a};pane.append(body);}
  fillScope();
  controls.renderControls(body,alertControls(draft,form.alert),{values:scope,onValues:changed,translate:t});
 }
 function drawNew(pane){
  pane.replaceChildren();
  const head=el('div','al-head');head.append(el('h3','',t('New alert')));
  const actions=el('div','al-actions'),add=btn('Add alert','al-primary');
  // What the form shows is checked at once; what is sent is what the Terminal keeps, once the last field is saved. A
  // form that isn't whole yet may only be behind the Terminal (an AI app set the page values a moment ago), so it is
  // the Terminal's values that are refused.
  press(add,()=>serial(async()=>{live();try{fromForm(draft);}catch{}return addNow(fromForm(await formValues()),afresh);},'Adding… {0} s'));
  actions.append(add);
  pane.append(head);drawForm(pane,null);pane.append(actions);
 }
 // The condition the form describes, or an error that says what to fill in.
 function conditionFrom(v){
  const value=Number(v.value);
  if(!FORM_KINDS.includes(v.kind)||v.kind==='compare')return {kind:'compare',rules:rulesFrom(v),match:v.match==='any'?'any':'all'};
  if(v.kind==='tag'){
   const tag=String(v.tag||'').trim().slice(0,80),words=String(v.words||'').split(/\s+/).filter(Boolean).join(' ').slice(0,120);
   if(!tag&&!words)throw refusal('Type a tag or words.');
   return {kind:'tag',...(tag?{tag}:{}),...(words?{words}:{})};
  }
  if(SENT.includes(v.kind)){
   if(v.value===''||v.value==null||!Number.isFinite(value)||value<-100||value>100)throw refusal('Type a sentiment level from -100 to 100.');
   return {kind:v.kind,level:value,hours:HOURS.includes(Number(v.hours))?Number(v.hours):6};
  }
  return {kind:'compare',rules:rulesFrom(v),match:v.match==='any'?'any':'all'};
 }
 // The alert the form describes, or an error that says what to fill in.
 function fromForm(v){
  const symbol=String(v.symbol||'').trim().toUpperCase();
  if(!symbol&&v.kind!=='tag')throw refusal('Type a symbol.');
  return finish(symbol,conditionFrom(v),v);
 }
 // Only an alert on a price has a source.
 const onPrice=condition=>!['tag','news',...SENT].includes(condition?.kind);
 function finish(symbol,condition,v){
  const alert={...(symbol?{symbol}:{}),condition,repeat:v.repeat==='every'?'every':'once',language:context.locale||'en',origin:{kind:'view'}};
  if(alert.repeat==='every')alert.cooldown_minutes=COOLDOWNS.includes(Number(v.cooldown_minutes))?Number(v.cooldown_minutes):15;
  const text=String(v.note||'').trim().slice(0,200);if(text)alert.note=text;
  const shown=symbol&&onPrice(condition)?shownQuote(symbol):null;if(shown)alert.shown_quote=shown;
  return Object.assign(alert,sendToOf(v,true),onPrice(condition)?sourceOf(v):{});
 }
 // The price this page shows for the symbol now (in the detail of an alert on it), with its time and the source it came
 // from: an alert made here starts from it when its own source has no newer price kept (engine.py shown_start). An AI
 // app's add_alert sends none. Only one the contract takes: a price above zero and a time with its offset.
 function shownQuote(symbol){
  const q=(listing?.alerts||[]).find(a=>a.symbol===symbol&&a.quote)?.quote,fits=x=>Number.isFinite(x)&&Math.abs(x)<=1e12;
  if(!q||!fits(q.price)||q.price<=0||typeof q.observedAt!=='string'||q.observedAt.length>40
   ||!QUOTE_TIME_TEXT.test(q.observedAt)||typeof q.source!=='string'||!/^[A-Za-z0-9_.:@-]{1,200}$/.test(q.source))return null;
  return {symbol,price:q.price,...(fits(q.changePercent)?{change_percent:q.changePercent}:{}),observed_at:q.observedAt,source:q.source};
 }
 // The form's Send to: {} for this computer and phones (as every alert before release 0.3), else deliver, and style
 // when something is off the computer. `quiet` leaves the default out, so the call is the one older Local Alerts take.
 function sendToOf(v,quiet){
  if(!Array.isArray(v.deliver))return quiet?{}:{deliver:['desktop','phone'],style:'short'};
  const deliver=[...new Set(v.deliver.filter(x=>typeof x==='string'&&/^(desktop|phone|line|email|dst-[0-9a-f]{16})$/.test(x)))].slice(0,12);
  if(!deliver.length)throw refusal('Choose where to send it in Send to.');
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
  if(!c)throw refusal('Choose the source again.');
  return {source:{resource:c.resource,name:String(c.name||'').slice(0,80)||c.resource}};
 }
 // An AI app names a source as describe lists it; Automatic is none.
 function sourceNamed(name){
  const text=String(name||'').trim();
  if(!text||text.toLowerCase()==='automatic'||text===t('Automatic'))return null;
  const c=sourceChoices().find(x=>sourceLabel(x)===text||x.name===text||(x.keyed&&text.toLowerCase()==="the key's source"));
  if(!c)throw Error(f(t('No source named "{0}".'),text.slice(0,80)));
  return {resource:c.resource,name:String(c.name||'').slice(0,80)||c.resource};
 }
 // The destinations linked in Retis Notify, for Send to, each named by its kind and label.
 async function loadPlaces(){
  if(snapshot||disposed)return;
  let rows;try{const answer=await call('alerts_destinations',{});rows=answer.destinations||[];
   phones=Number.isInteger(answer.phones)?answer.phones:null;}catch{return;}
  await untickPhones();
  const named=placesOf(rows),active=activeOf(rows);
  const changed=JSON.stringify(named)!==JSON.stringify(places)||JSON.stringify(active)!==JSON.stringify(linked);destinations=rows;places=named;linked=active;
  if(!changed)return;
  if(!removing&&!typing())alertsList.redraw();  // while they type, only the form shows, and it is drawn once they leave it
  briefings.redraw();
  drawFormSoon();
  briefings.drawForm();
 }
 // With no paired phone taking the pushes, the New alert and New briefing forms leave Paired phone unticked (#703,
 // #1169: it was ticked on every new alert); once as the page opens, so a phone the person ticks then stays ticked.
 // A MAS Manager from before release 0.3.1 doesn't say, and nothing changes.
 async function untickPhones(){
  if(phones!==0||phonesUnticked||snapshot)return;
  phonesUnticked=true;
  // From the values the Terminal keeps, not the draft, which may not hold them yet as the page opens.
  let v;try{v=await formValues();}catch{return;}
  const off=list=>Array.isArray(list)&&list.includes('phone')?list.filter(x=>x!=='phone'):null,set={};
  const deliver=editing?null:off(v.deliver),briefing=briefings.editing()?null:off(v.briefing_deliver);
  if(deliver)set.deliver=deliver;
  if(briefing)set.briefing_deliver=briefing;
  if(Object.keys(set).length){await setValues(set).catch(()=>null);drawFormSoon();briefings.drawForm();}
 }
 async function addNow(alert,then=null){
  const answer=await call('alerts_add',alert);
  if(then)await then();
  await reload();alertsList.select(answer.alert.id);
  note(w=>w.t('Added')+': '+w.alertName(answer.alert));
  return answer.alert;
 }
 const addAlert=(alert,raise=false)=>serial(()=>addNow(alert),'Adding… {0} s',raise);
 // Once the form's alert is added, the next New alert starts empty (#706, #1103: it kept the last symbol, number and
 // note); where it goes and its source stay as the person chose them.
 const FRESH=['symbol','kind','conditions','match','value','hours','tag','words','repeat','cooldown_minutes','note'];
 async function afresh(){
  await setValues(JSON.parse(JSON.stringify(Object.fromEntries(FRESH.map(key=>[key,key==='conditions'?[newRule()]:BLANK[key]])))));
  if(form&&!form.alert)drawForm();
 }
 // Change: the alert's values in the form, in its own detail, until Save changes or Cancel puts the New alert form back.
 const startEditing=a=>serial(async()=>{
  live();
  const before=editing?editing.before:Object.fromEntries(ALERT_KEYS.map(key=>[key,draft[key]]));
  editing={id:a.id,row:a,before};
  await setValues(formOf(a));alertsList.redraw();
 },null);
 async function endEditing(){
  const was=editing;editing=null;
  if(was)await setValues(was.before);
 }
 // A level alert changed in the form stays a level alert (#1152): the form shows a level as one row, the price against
 // a number, and saves rows as a price-and-indicator condition, which a chart no longer draws as its ⏰ line. While the
 // alert was a level kind, one such row with no margin saves back as one: ≥ as 達到或高於, ≤ as 達到或低於, a crossing as
 // itself. Any other row, or more than one, stays rows.
 const LEVEL_OF_OP={ge:'above',le:'below',crosses_above:'crosses_above',crosses_below:'crosses_below',crosses:'crosses'};
 function asLevel(condition,was){
  if(!LEVEL.includes(was?.kind)||condition?.kind!=='compare'||!Array.isArray(condition.rules)||condition.rules.length!==1)return condition;
  const [rule]=condition.rules,kind=LEVEL_OF_OP[rule?.op],only=(o,key)=>!!o&&Object.keys(o).length===1&&key in o;
  if(!kind||!only(rule.left,'field')||rule.left.field!=='price'||!only(rule.right,'number')||'margin' in rule)return condition;
  const level=Number(rule.right.number);
  return Number.isFinite(level)&&level>0&&level<=LIMIT?{kind,level}:condition;
 }
 // What Save changes sends: only what the form changed (a changed condition starts watching afresh). A level alert's
 // condition before and after are both read as a level (asLevel), so one left as it was isn't sent.
 function changesOf(a,v){
  const was=formOf(a),fields={},same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  if(formKind(a.condition)){
   const now=asLevel(conditionFrom(v),a.condition);let before=null;try{before=asLevel(conditionFrom(was),a.condition);}catch{}
   if(!same(now,before))fields.condition=now;
  }
  const repeat=v.repeat==='every'?'every':'once';
  if(repeat!==was.repeat)fields.repeat=repeat;
  const cooldown=COOLDOWNS.includes(Number(v.cooldown_minutes))?Number(v.cooldown_minutes):15;
  if(repeat==='every'&&(fields.repeat||cooldown!==was.cooldown_minutes))fields.cooldown_minutes=cooldown;
  const text=String(v.note||'').trim().slice(0,200);if(text!==was.note)fields.note=text;
  // Where it goes: Off this computer counts only when something is off the computer.
  const sendTo=sendToOf(v,false),sendKey=s=>offComputer(s.deliver)?s:{deliver:s.deliver};
  if(!same(sendKey(sendTo),sendKey(sendToOf(was,false))))Object.assign(fields,sendTo);
  if(onPrice(fields.condition||a.condition)&&String(v.price_source||'')!==was.price_source)fields.source=sourceOf(v).source||null;
  return fields;
 }
 const changeAlert=a=>serial(async()=>{
  live();changesOf(a,draft);const fields=changesOf(a,await formValues());
  if(!Object.keys(fields).length){await endEditing();alertsList.update(rowsOf(),{detail:true});alertsList.redraw();note(w=>w.t('Nothing changed.'));return;}
  const answer=await call('alerts_change',{id:a.id,fields});
  await endEditing();await reload();alertsList.select(a.id);alertsList.redraw();note(w=>w.t('Saved')+': '+w.alertName(answer.alert));
 },'Saving… {0} s');
 const cancelEditing=a=>serial(async()=>{await endEditing();alertsList.update(rowsOf(),{detail:true});alertsList.redraw();note(w=>w.f(w.t('Changes to {0} were not saved.'),w.alertName(a)));});

 // --- one alert --------------------------------------------------------------------------------------------------
 function drawAlert(a,pane){
  pane.replaceChildren();removing=removing===a.id?removing:null;
  const head=el('div','al-head'),title=el('h3','',alertName(a)),state=el('span','al-chip',t(a.state));state.dataset.state=a.state==='active'?'live':'';
  head.append(title,state);
  // Being changed: the form in place of its detail, with Save changes and Cancel under it.
  if(editing?.id===a.id&&!snapshot){
   const actions=el('div','al-actions'),save=btn('Save changes','al-primary'),cancel=btn('Cancel');
   press(save,()=>changeAlert(a));press(cancel,()=>cancelEditing(a));actions.append(save,cancel);
   pane.append(head);drawForm(pane,a);pane.append(actions);return;
  }
  // The condition under the title only when the alert has a name of its own; otherwise the title already says it.
  const said=a.name?el('p','al-said',a.symbol+' · '+conditionText(a.condition)):null;
  const actions=el('div','al-actions');
  if(!snapshot){
   if(a.state==='active'){const pause=btn('Pause');press(pause,()=>setState(a.id,'pause'));actions.append(pause);}
   else{const resume=btn('Resume');press(resume,()=>setState(a.id,'resume'));actions.append(resume);}
   // Change: its condition, repeat, note, Send to and Source in the form, in this detail (its symbol stays).
   const change=btn('Change');press(change,()=>startEditing(a));actions.append(change);
   // Removing asks once more, in the window: it cannot be undone.
   if(removing===a.id){
    const sure=el('span','al-said',t('Remove this alert?')),yes=btn('Yes, remove','al-danger'),no=btn('Cancel');
    press(yes,()=>{removing=null;remove(a.id);});press(no,()=>{removing=null;alertsList.redraw();});
    actions.append(sure,yes,no);
   }else{const gone=btn('Remove','al-danger');press(gone,()=>{removing=a.id;alertsList.redraw();});actions.append(gone);}
  }
  const c=a.condition||{},quote=a.quote||null;
  const conditionFields=[{label:t('Symbol'),value:a.symbol||t('Every stock')},{label:t('Condition'),value:kindText(c.kind)}];
  if(!(c.kind==='tag'||SENT.includes(c.kind)||c.kind==='news'))conditionFields.push({label:t('Price source'),value:sourceOfAlert(a)});
  if(c.kind==='news'){
   conditionFields.push(c.topic?{label:t('Topic'),value:c.topic}:null,c.source?{label:t('Source'),value:sourceText(c.source)}:null,
    c.words?{label:t('Words'),value:c.words}:null,{label:t('Note'),value:say('News alerts now follow what analysts say: add a sentiment or tag alert instead.')});
  }
  else if(c.kind==='compare'){
   (c.rules||[]).forEach((r,i)=>conditionFields.push({label:f(t('Condition {0}'),i+1),value:ruleText(r)}));
   if((c.rules||[]).length>1)conditionFields.push({label:t('Match'),value:t(c.match==='any'?'Any condition':'All conditions')});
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
  const nowFields=analystKind?[{label:t('Checked by'),value:analyst.state==='no-analyst'?say(analyst.reason):t(analyst.source||'Local Analyst')},
   {label:t('Watching'),value:t('Checks every 3 minutes')},
   ...(SENT.includes(c.kind)?[a.sentiment&&a.sentiment.opinions?{label:t('Sentiment now'),value:score(a.sentiment.average)+' · '+f(t('{0} opinions'),a.sentiment.opinions)}
    :{label:t('Sentiment now'),value:t('No opinions in this window yet')}]:[])]
   :c.kind==='news'?[]:quote?[{label:t('Price'),value:price(quote.price)},{label:t('Price change'),value:percent(quote.changePercent)},
   {label:t('Observed'),value:quote.observedAt,kind:'datetime'},...ageFields(quote),{label:t('Source'),value:sourceName}]
   :[{label:t('Price'),value:t('Waiting for a price')}];
  const stream=a.prices_stopped&&(listing?.feed?.streams||[]).find(s=>s.state==='retrying'&&s.reason&&(!a.source?.resource||s.resource===a.source.resource));
  if(stream)nowFields.push({label:t('Price stream'),value:say(stream.reason)});
  if(a.price_reason&&!analystKind&&c.kind!=='news')nowFields.push({label:t('Latest price'),value:say(a.price_reason)});
  // It counts only a price newer than itself (D11), and the newest is older, as while the market is closed (#1177).
  if(a.waits_newer&&!analystKind)nowFields.push({label:t('Waiting'),value:f(t('It counts only prices newer than this alert. The newest is from {0}; it is checked when the next one comes, such as at the next open.'),
   kit.timeText(a.waits_newer,{locale:context.locale,timezone:context.timezone,format:context.format}))});
  const origin={view:'this window',chart:'a chart',ai:'an AI app'}[a.origin?.kind]||'';
  // The values of a compare alert's calculations now, from the Calculator, or why there is none yet.
  for(const row of a.calculations||[])nowFields.push({label:operandName(row.calculation),
   value:row.state==='ready'?price(row.value):row.reason?say(row.reason):t(row.state==='waiting'||!row.state?'Waiting for a value':row.state)});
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
   await reload();note(w=>w.t(how==='pause'?'Paused':'Resumed')+': '+w.alertName(answer.alert));
   return answer.alert;
  },null,raise);
 }
 function remove(id){
  serial(async()=>{const answer=await call('alerts_remove',{id});await reload();note(w=>w.t('Removed')+': '+answer.symbol);},null);
 }

 // --- what fired -------------------------------------------------------------------------------------------------
 function drawFired(e,pane){
  pane.replaceChildren();
  const head=el('div','al-head'),title=el('h3','',e.name||e.symbol),state=el('span','al-chip',t(e.read?'Read':'Unread'));
  head.append(title,state);
  const said=el('p','al-said',firedText(e)),actions=el('div','al-actions');
  if(!e.read&&!snapshot){const mark=btn('Mark read');mark.addEventListener('click',()=>markRead([e.event]));actions.append(mark);}
  const d=e.detail||{};
  const shown=notifiedText(e.delivered,e.sent);
  if(SENT.includes(d.kind)){
   const facts=el('div');facts.innerHTML=kit.fieldsMarkup([{label:t('Fired'),fields:[{label:t('Time'),value:e.at,kind:'datetime'},
    {label:t('Symbol'),value:e.symbol},{label:t('Average'),value:score(d.average)},{label:t('Opinions'),value:Number(d.opinions)||0},
    {label:t('Window'),value:f(t('{0} h'),d.hours||6)},{label:t('Sentiment level'),value:score(d.level)},
    d.latestAt?{label:t('Newest opinion'),value:d.latestAt,kind:'datetime'}:null,{label:t('Notification'),value:shown},...sentFields(e)]}],
    {locale:context.locale,timezone:context.timezone,format:context.format});
   pane.append(head,said,actions,facts);return;
  }
  if(d.kind==='news'||d.kind==='tag'){
   const stories=(d.stories||[]).map(s=>({label:when(s.taggedAt||s.publishedAt)+(s.analyst?' · '+s.analyst:s.source?' · '+s.source:''),value:s.title}));
   const facts=el('div');facts.innerHTML=kit.fieldsMarkup([{label:t('Fired'),fields:[{label:t('Time'),value:e.at,kind:'datetime'},
    {label:t('Symbol'),value:e.symbol||t('Every stock')},{label:t('New stories'),value:Number(d.count)||stories.length},
    {label:t('Notification'),value:shown},...sentFields(e)]},{label:t('Stories'),fields:stories}],{locale:context.locale,timezone:context.timezone,format:context.format});
   const first=(d.stories||[])[0];
   if(first?.url&&typeof bridge.openLink==='function'){const open=btn('Story');open.addEventListener('click',()=>bridge.openLink(first.url));actions.append(open);}
   pane.append(head,said,actions,facts);return;
  }
  const fields=[{label:t('Time'),value:e.at,kind:'datetime'},{label:t('Symbol'),value:e.symbol},{label:t('Price'),value:price(d.price)},
   d.level!=null?{label:t('Level'),value:price(d.level)}:null,
   d.moved!=null?{label:t('Price change'),value:percent(d.moved)}:null,
   // A compare alert's rows with their two sides then; a side not known yet shows as a dash.
   ...(d.kind==='compare'?(d.rules||[]).map((r,i)=>({label:f(t('Condition {0}'),i+1),value:sideNow(r.left)+' '+opName(r.op)+' '+sideNow(r.right)})):[]),
   {label:t('Observed'),value:d.observedAt,kind:'datetime'},{label:t('Notification'),value:shown},...sentFields(e)];
  const facts=el('div');facts.innerHTML=kit.fieldsMarkup([{label:t('Fired'),fields}],{locale:context.locale,timezone:context.timezone,format:context.format});
  pane.append(head,said,actions,facts);
 }
 async function markRead(list,raise=false){
  return serial(async()=>{
   const answer=await call('alerts_read',list?{events:list}:{all:true});
   await loadFired();await reload();note(w=>w.t('Marked read'));
   return answer;
  },null,raise);
 }
 readAll.addEventListener('click',()=>{if(!busy)markRead(null);});
 press(test,()=>{
  serial(async()=>{const answer=await call('alerts_test',{language:context.locale||'en'});
   if(answer.shown)note(w=>w.t('The test notification was shown.'));
   else note(w=>w.notShown(answer.delivered),true);},null);
 });
 // Why the test notification wasn't shown (notify.py): the MAS Manager's own reason when it refused, in the viewer's
 // language where there are words for it, else that it refused.
 const notShown=delivered=>delivered==='no-manager'?t('Retis MAS Manager is not running'):delivered==='passed-on'?t('Not shown'):notifiedText(delivered);
 // What became of a notice on this computer (notify.py), as its Notification field says it for a firing, a briefing's
 // run and the test: the MAS Manager's own reason when it refused, in the viewer's words where there are words for it.
 // `sent`: each destination's state, whose desktop says when it went elsewhere but couldn't show here (#1166).
 function notifiedText(delivered,sent){
  const status=String(delivered||'');
  if(status==='shown')return t('Shown');
  if(status==='pending')return t('Waiting');
  if(status==='no-manager')return t('Not shown: Retis MAS Manager is not running');
  if(status==='no-answer')return t('Retis MAS Manager didn\'t answer in time. The notification may have been shown.');
  if(status==='not-sent')return t('Not sent: Retis MAS Manager didn\'t answer.');
  if(status==='passed-on')return sent?.desktop==='failed'?noNotifier():t('Not sent to this computer');
  if(!status.startsWith('refused'))return t('Not shown');
  const why=status.replace(/^refused:?\s*/,'');
  if(why===NO_NOTIFIER)return noNotifier();
  return why&&(!zh||Object.hasOwn(SAID_ZH,why))?f(t('Retis MAS Manager refused the notification: {0}'),say(why)):t('Retis MAS Manager refused the notification.');
 }
 const noNotifier=()=>f(t('Not shown: {0}'),say(NO_NOTIFIER))+(zh?'':' ')+t('Send to can also send it to a paired phone, LINE or email.');
 refreshButton.addEventListener('click',()=>{if(!busy)serial(async()=>{await reload();if(tab==='fired')await loadFired();await loadPlaces();if(tab==='briefings')await briefings.refresh();},null);});

 Object.assign(wording,{words,alertName,notShown,notifiedText});

 // --- tabs ---------------------------------------------------------------------------------------------------------
 // The briefing form shares the alert form's controls, page values and Send to.
 const briefings=BRIEFINGS.mount({box:briefingsBox,bridge,context,kit,t,f,el,btn,zh,snapshot,note,noteError,clear,clearOnRow,refusal,errorText,wording,serial,call,live,say,placeName,sendToOf,sendToGroup,sentFields,notifiedText,
  formValues,setValues,values:()=>draft,press,controls,pair,bound,choice,sendItems,offComputer,NEW,linked:()=>linked,open:()=>{if(tab!=='briefings')show('briefings');},before:before?.briefings,keptOf});
 chips.append(...briefings.chips);
 const byTab={alerts:[alertsTab,alertsBox],fired:[firedTab,firedBox],briefings:[briefingsTab,briefingsBox]};
 // Where each tab's list and detail are scrolled. A hidden one can't say, so it is noted as the tab is left; `owed`: the
 // tabs of a page drawn again that haven't been put back where they were, which each is once it shows.
 const panes={alerts:alertsList.panes,fired:firedList.panes,briefings:briefings.panes},scrolls={...before?.scrolls},owed=new Set(Object.keys(scrolls));
 const noteScroll=()=>{scrolls[tab]={rows:panes[tab].rows.scrollTop,detail:panes[tab].detail.scrollTop};};
 const scrollBack=()=>{if(owed.delete(tab)){panes[tab].rows.scrollTop=scrolls[tab].rows;panes[tab].detail.scrollTop=scrolls[tab].detail;}};
 function show(next){clear();noteScroll();turn(next);scrollBack();readTab();}
 function turn(next){
  tab=Object.hasOwn(byTab,next)?next:'alerts';const there=tab==='briefings';
  for(const [name,[button,box]] of Object.entries(byTab)){button.setAttribute('aria-selected',String(name===tab));box.hidden=name!==tab;}
  readAll.hidden=snapshot||tab!=='fired';
  // Each tab's own chips: what watches prices, or what writes the briefings.
  root.dataset.tab=tab;
  helpText.textContent=there?(zh?BRIEFINGS.HELP_ZH:BRIEFINGS.HELP_EN):(zh?HELP_ZH:HELP_EN);
 }
 function readTab(){
  if(tab==='fired'&&!snapshot){const stop=firedList.wait(t('Working… {0} s'));loadFired().catch(error=>{stop();firedError=error;firedList.note(errorText(error),true);});}
  if(tab==='briefings'&&!snapshot)briefings.opened().catch(noteError);
 }
 alertsTab.addEventListener('click',()=>show('alerts'));firedTab.addEventListener('click',()=>show('fired'));briefingsTab.addEventListener('click',()=>show('briefings'));

 // --- what an AI app may do (release.py VIEW_ACTIONS): each runs the steps a click runs ---------------------------
 const alerts=()=>listing?.alerts||[];
 // An alert as people name it: its name in the list, else its symbol when only one alert watches it.
 function find(name){
  const wanted=String(name||'').trim(),lower=wanted.toLowerCase(),rows=alerts();
  let found=rows.filter(a=>alertName(a).toLowerCase()===lower);
  if(!found.length)found=rows.filter(a=>a.symbol.toLowerCase()===lower);
  if(!found.length)found=rows.filter(a=>findable([alertName(a)]).toLowerCase().includes(lower));
  if(found.length===1)return found[0];
  throw Error(f(t(found.length?'Two alerts are named "{0}"; name it as the list does.':'No alert named "{0}".'),wanted));
 }
 const summary=a=>({alert:alertName(a),symbol:a.symbol,condition:conditionText(a.condition),state:a.state,repeat:a.repeat,
  ...(a.repeat==='every'?{cooldown_minutes:a.cooldown_minutes}:{}),...(a.note?{note:a.note}:{}),...(a.expires_at?{expires_at:a.expires_at}:{}),
  ...(a.source?.resource?{source:sourceOfAlert(a)}:{}),
  fired_count:Number(a.fired_count)||0,...(a.last_fired_at?{last_fired_at:a.last_fired_at}:{}),
  ...(a.quote?{price:a.quote.price,change_percent:a.quote.changePercent,observed_at:a.quote.observedAt,...(a.quote.checkedAt?{checked_at:a.quote.checkedAt}:{})}:{}),
  ...(a.price_reason?{price_reason:a.price_reason}:{}),...(a.prices_stopped?{prices_stopped:true}:{}),
  ...(a.waits_newer?{waits_for_a_price_newer_than_itself:true,newest_price_at:a.waits_newer}:{})});
 function conditionOf(input){
  const kind=input.condition;
  if(MOVE.includes(kind)){if(!(input.percent>0))throw Error('Give a percent above 0.');return {kind,percent:input.percent,basis:input.basis||'previous_close'};}
  if(LINE.includes(kind)){if(!input.line)throw Error('Give the line: two points, each a time and a price.');return {kind,line:input.line};}
  if(kind==='compare'){
   if(!Array.isArray(input.rules)||!input.rules.length)throw Error('Give the rules: each left, op and right.');
   return {kind,rules:input.rules,match:input.match==='any'?'any':'all'};
  }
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
   const feed=listing?.feed||{},v=await formValues().catch(()=>({...draft}));
   // The alert form's values (New alert, or the alert being changed), as the page values hold them.
   return {alerts:alerts().map(summary),unread:Number(listing?.unread)||0,tab,
    price_sources:(feed.sources||[]).map(s=>s.name),sources:['Automatic',...sourceChoices().map(sourceLabel)],notifications:listing?.manager?'Retis MAS Manager shows them':'Retis MAS Manager is not running',
    form:{symbol:v.symbol||'',condition:v.kind||'',
     ...((v.kind||'compare')==='compare'?{conditions:(Array.isArray(v.conditions)?v.conditions:[]).map(r=>({left:r.left,...(Object.keys(r.left_settings||{}).length?{left_settings:r.left_settings}:{}),
      op:r.op,right:r.right,...(Object.keys(r.right_settings||{}).length?{right_settings:r.right_settings}:{}),...(r.right==='number'?{value:r.value??null}:{}),
      ...(r.op==='eq'&&r.margin!=null?{margin:r.margin}:{})})),match:v.match==='any'?'any':'all'}:{}),
     value:v.value??null,hours:v.hours??null,tag:v.tag||'',words:v.words||'',
     repeat:v.repeat||'',cooldown_minutes:v.cooldown_minutes??null,note:v.note||'',send_to:(Array.isArray(v.deliver)?v.deliver:[]).map(placeName),
     source:v.price_source?(sourceItems(v.price_source).find(item=>item.value===v.price_source)?.text||v.price_source):'Automatic',...(editing?{changing:alertName(editing.row)}:{})},
    // What a side of a rule may be: the quote's fields, the calculations (each with its usual settings and outputs),
    // the comparisons; on the right also a number.
    sides:{fields:Object.keys(catalog().fields),ops:Object.keys(catalog().ops),
     calculations:Object.fromEntries(Object.entries(catalog().calculations).map(([k,v])=>[k,{parameters:v.parameters,...(Object.keys(v.components||{}).length?{components:Object.keys(v.components)}:{})}]))},
    limits:listing?.limits||{},...await briefings.describe()};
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
    :a.condition.kind==='compare'?{rules:a.condition.rules,match:a.condition.match||'all'}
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
 // The page values can change outside the forms (an AI app sets the Phema's parameters), and the container tells a view
 // nothing when they do, so the view reads them every few seconds while it is shown (a message to its own window only)
 // and draws the forms again with them: at once, or once the person leaves the form they are typing in.
 const onParameters=async()=>{
  if(document.hidden||disposed)return;
  try{
   const v=await freshValues();if(!v||JSON.stringify(v)===JSON.stringify(draft))return;
   refill(v);drawFormSoon();briefings.drawForm();
  }catch{}
 };
 // A chain of timeouts, not setInterval: the confined frame a view runs in offers setTimeout only.
 let parametersTimer=null;
 const watchParameters=()=>{parametersTimer=setTimeout(()=>{onParameters().finally(()=>{if(!disposed)watchParameters();});},3000);};
 if(!snapshot)watchParameters();
 turn(tab);
 if(snapshot){note(w=>w.t('This view shows a snapshot; switch it to live content first.'));}
 // Drawn again in another language, with what was read shown as it was.
 else if(listing){
  alertsList.update(rowsOf());if(firedLoaded)firedList.update(events);if(firedError)firedList.note(errorText(firedError),true);tellFeed(listing);scrollBack();
  if(before.noted)note(before.noted.said,before.noted.error,before.noted.failed);
  schedule();
 }
 // New alert is there at once, the alerts once they are read.
 else{alertsList.update(rowsOf());freshValues().then(v=>{if(v)refill(v);}).catch(()=>null).then(()=>{if(disposed)return;drawForm();briefings.drawForm();});
  reload(true).then(loadPlaces).finally(()=>schedule());}
 // A tab drawn again before its first answer came is read now, as opening it does.
 if(before&&(tab==='fired'&&!firedLoaded||tab==='briefings'&&!briefings.loaded()))readTab();
 return {
  /** A change or a read under way, which drawing the page again would cut off. */
  busy:()=>busy||asking>0||briefings.busy(),
  /** Takes the page away; answers what it held, for the page that takes its place. */
  dispose(){
   noteScroll();
   const held={tab,listing,events,firedLoaded,firedError,lastUnread,destinations,phones,phonesUnticked,draft,editing,removing,noted,scrolls,help:!helpPanel.hidden,
    alertsList:alertsList.state(),firedList:firedList.state()};
   disposed=true;clearTimeout(timer);clearTimeout(parametersTimer);alertsList.dispose();firedList.dispose();held.briefings=briefings.dispose();
   return held;
  }};
}
/** The page, following the Terminal's theme at once, and its language as soon as nothing under way or being typed would be
 * cut off: it is then drawn again in it. */
function open(root,bridge){
 let context={...(bridge.context||{})},shown=chinese(context),timer=null,typed=null,held=false;
 const theme=()=>{root.dataset.theme=context.theme||'light';};theme();
 let view=mount(root,bridge,context);
 // A field typed in, until its value is taken (Enter, or leaving it, also with what it held before).
 const typing=()=>{try{return !!typed&&typed.isConnected;}catch{return false;}},left=new WeakSet();
 const onInput=event=>{
  const field=typed=event.target;if(left.has(field))return;
  left.add(field);field.addEventListener('blur',()=>{if(typed===field)typed=null;});
 };
 const onChange=()=>{typed=null;};
 // held: they were typing, and are still in the form's fields (a Tab into the next one keeps its cursor). Once they have
 // left, one more second: the press that ended the typing, such as Add alert, still lands on its button.
 const follow=()=>{
  timer=null;if(chinese(context)===shown){held=false;return;}
  const was=held;held=typing()||was&&globalThis.localAlertsControls.inForm();
  if(held||was||view.busy()){timer=setTimeout(follow,1000);return;}
  shown=chinese(context);view=mount(root,bridge,context,view.dispose());
 };
 const onContext=event=>{context={...context,...(event.detail||{})};theme();if(timer===null)follow();};
 // What the page hears from the fields the controls kit and the lists draw, only to know when someone is typing: it draws
 // none of its own. A table of events, as scripts/agent_view_ai_controls.py reads a call naming one as drawing a field.
 const heard={input:onInput,change:onChange};
 for(const [name,fn] of Object.entries(heard))root.addEventListener(name,fn);
 document.addEventListener('phemacast:context',onContext);
 return ()=>{clearTimeout(timer);for(const [name,fn] of Object.entries(heard))root.removeEventListener(name,fn);
  document.removeEventListener('phemacast:context',onContext);view.dispose();};
}
const bridge=globalThis.phemacastAgentView;
if(bridge&&typeof document!=='undefined'){const root=document.querySelector('#local-alerts');if(root)globalThis.disposeLocalAlerts=open(root,bridge);}
})();
