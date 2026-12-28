/* RSS Viewer (revision 5): the subscriptions and articles Local RSS keeps for its user, through its one `rss_local`
   reference. Every RSS source the user can reach is listed by Local RSS (a Terminal data request); the one picked is
   used to browse groups and to refresh. Local RSS keeps the subscriptions; this Phema keeps only the source picked, and
   the Terminal keeps this viewer's choices (its lists' places and sorts, the story tools). When the Terminal's language
   changes, the open page is drawn again in it with what it already holds (`open`, at the end). */
(()=>{
'use strict';
const REF='rss-local',WAKE_MS=30000;
// The most an AI app's translate spends in one action: what its parts cost (release.py TRANSLATE_POINTS, the Phema's
// grant for one call), and how long it starts new parts: the Terminal waits 280 s for a run action's answer, and one
// part may take the reference's 120 s.
const TRANSLATE_POINTS=40,TRANSLATE_MS=120000;
// What a translation sends an outside AI provider, in the consent question's languages (phemacast kit/ai-consent.mjs).
const SENDS={en:"the story's headline and text",'zh-Hant':'這則新聞的標題與內文','zh-Hans':'这则新闻的标题与正文',ja:'記事の見出しと本文',
 es:'el titular y el texto de la noticia',fr:'le titre et le texte de l’article'};
const FREQUENCIES=[[0,'Manual'],[60,'1 min'],[300,'5 min'],[900,'15 min'],[1800,'30 min'],[3600,'1 hour'],[21600,'6 hours'],[86400,'1 day']];
const LANGUAGES={'zh-Hant':'繁體中文','zh-Hans':'简体中文','en':'English','ja':'日本語'};
const TOPICS_ZH={stocks:'股票',markets:'市場',industry:'產業',technology:'科技',international:'國際','cross-strait':'兩岸',finance:'財經',
 business:'商業','personal-finance':'理財',crypto:'加密貨幣','central-banks':'央行'};
const ZH={'About':'概要','Language':'語言','Topics':'主題','Source':'來源','State':'狀態','RSS Viewer':'RSS 閱讀器','Articles':'文章','Subscriptions':'訂閱','Refresh':'更新','How to Use':'使用說明','RSS source':'RSS 來源',
 'this computer':'本機','Search articles':'搜尋文章','All feeds':'所有訂閱','All in':'全部：','Manual':'手動','1 min':'1 分鐘','5 min':'5 分鐘',
 '15 min':'15 分鐘','30 min':'30 分鐘','1 hour':'1 小時','6 hours':'6 小時','1 day':'1 天','Group default':'群組預設','feeds':'個訂閱',
 'Following · synced':'已追蹤 · 同步','Own':'自訂','Off':'已關閉','On':'開啟','Default frequency':'預設更新頻率','Rename':'重新命名',
 'Unfollow':'取消追蹤','Remove group':'移除群組','Remove':'移除','Group name':'群組名稱','My subscriptions':'我的訂閱',
 'Browse groups':'瀏覽群組','All languages':'所有語言','All topics':'所有主題','Search groups':'搜尋群組','Follow':'追蹤','Following':'已追蹤',
 'Add a feed':'新增訂閱','Feed URL':'訂閱網址','Name (optional)':'名稱（選填）','Group (optional)':'群組（選填）','Add feed':'新增訂閱',
 'Frequency':'更新頻率','Import OPML':'匯入 OPML','Export OPML':'匯出 OPML','Choose file':'選擇檔案','Import':'匯入','Close':'關閉',
 'Paste OPML here, or choose an OPML file.':'在此貼上 OPML，或選擇 OPML 檔案。','Copy this OPML into another reader.':'將此 OPML 複製到其他閱讀器。',
 'Loading…':'載入中…','Updated':'已更新','articles':'篇文章','No articles yet. Subscribe to feeds, then refresh.':'尚無文章。請訂閱後更新。',
 'No articles match.':'沒有符合的文章。','Select an article to read.':'選取文章閱讀。','Reading feed content':'閱讀訂閱內容',
 'Read':'已讀取','failed':'個失敗','waiting for the background reader':'個由背景讀取','through':'經由','Imported':'已匯入',
 'already listed':'個已存在','over the limit':'個超過上限','No feeds found in this OPML.':'此 OPML 中沒有訂閱。',
 'Moved your earlier feeds into Local RSS':'已將先前的訂閱移入 Local RSS','Now following':'已追蹤','No groups match.':'沒有符合的群組。',
 'Snapshot':'快照','View Content':'檢視內容','No saved snapshots.':'沒有已儲存的快照。','Snapshot content · refresh is off.':'快照內容 · 已關閉更新。',
 'waiting':'等待讀取','error':'錯誤','Directory':'目錄',
 'Open article':'開啟原文','Translate':'翻譯','Translating…':'翻譯中…','Show original':'顯示原文','Show translation':'顯示譯文',
 'Translated with':'譯文 · 模型','Model':'模型','Loading models…':'載入模型…','No model found':'找不到可用的模型','Translate to':'翻譯成',
 'This computer':'本機','Your key':'自有金鑰','Plaza (points)':'Plaza（點數）','points':'點','usually up to':'每段通常最多','My note':'我的筆記','Note store':'筆記儲存位置',
 'Choose a store…':'選擇儲存空間…','No Local AssetStorage: install it in Retis MAS Manager':'沒有本機檔案庫：請在 Retis MAS 管理員安裝','Write a note…':'寫下筆記…','Save note':'儲存筆記',
 'Saved':'已儲存','Note removed':'已刪除筆記','Any time':'不限時間','Today':'今天','Last 24 hours':'24 小時內','Last 3 days':'3 天內',
 'Last 7 days':'7 天內','Last 30 days':'30 天內','Newest first':'最新優先','Oldest first':'最舊優先','Date':'日期','Sort':'排序','Resize':'調整寬度',
 'Smaller text':'縮小文字','Larger text':'放大文字','Collapse note':'收合筆記','Show note':'展開筆記','Note':'筆記',
 'Select an article to write a note.':'選取文章後可寫筆記。','Resize note':'調整筆記寬度','Tagged by':'標記者','more tags':'個標籤',
 'Group':'群組','Feeds':'訂閱數','Title':'標題','Feed':'訂閱','article':'篇文章','No groups yet. Follow one in Browse groups, or add a feed.':'尚無群組。可在「瀏覽群組」追蹤，或新增訂閱。'};
// What Local RSS and the feeds say (feeds.py, subscriptions.py, local.py, library.py), in a Chinese viewer's words. A
// message with a number or a name in it is matched by its pattern below.
const SAID_ZH={'Paste OPML or choose an OPML file.':'請貼上 OPML，或選擇 OPML 檔案。','Use an OPML document up to 100 KB.':'OPML 文件不可超過 100 KB。','OPML with a document type or entity declarations is not supported.':'不支援含有文件類型或實體宣告的 OPML。','This is not an OPML document.':'這不是 OPML 文件。','Use a public HTTP or HTTPS feed URL without credentials or a custom port.':'請使用公開的 HTTP 或 HTTPS 訂閱網址，不含帳號密碼或自訂連接埠。',
 'The feed hostname could not be resolved.':'找不到這個訂閱網址的主機。','Feeds must resolve only to public internet addresses.':'訂閱網址只能指向公開的網際網路位址。',
 'The feed redirected too many times.':'這個訂閱轉址太多次。','The feed redirected from HTTPS to HTTP.':'這個訂閱從 HTTPS 轉址到 HTTP，已停止讀取。',
 'The feed returned an unsupported compressed response.':'這個訂閱回應了不支援的壓縮格式。','The feed exceeds the 1 MB size limit.':'這個訂閱超過 1 MB 的大小上限。',
 'The feed could not be retrieved.':'無法取得這個訂閱。','The feed is empty or too large.':'這個訂閱是空的，或內容太大。',
 'Feed document types and entity declarations are not supported.':'不支援含文件類型或實體宣告的訂閱。',
 'The response is not valid RSS or Atom XML.':'回應的內容不是有效的 RSS 或 Atom XML。','The response is not an RSS or Atom feed.':'回應的內容不是 RSS 或 Atom 訂閱。',
 "The feed's certificate could not be verified.":'無法驗證這個訂閱網站的憑證。','The feed could not be reached within the time limit.':'這個訂閱在時限內沒有回應。',
 'The feed could not be reached.':'無法連上這個訂閱。',
 'A feed with this URL is already in your subscriptions.':'這個訂閱網址已在您的訂閱中。','Name the group.':'請輸入群組名稱。',
 'That group is not in your subscriptions.':'這個群組不在您的訂閱中。','That feed is not in your subscriptions.':'這個訂閱不在您的訂閱中。',
 'A feed from a followed group stays in its group; turn it off instead.':'已追蹤群組的訂閱會留在原群組；若不需要，請將它關閉。',
 'The RSS subscriptions file is not one this Local RSS can read.':'這個 Local RSS 無法讀取目前的訂閱檔案。',
 'That RSS source did not answer.':'該 RSS 來源沒有回應。','That RSS source refused the request.':'該 RSS 來源拒絕了這個要求。',
 'That RSS source answered with something this Local RSS cannot read.':'該 RSS 來源的回應無法由 Local RSS 讀取。',
 'That RSS source has no feed group directory.':'該 RSS 來源沒有訂閱群組目錄。','Choose a Local RSS operation.':'請選擇 Local RSS 的操作。',
 'That article is no longer kept.':'這篇文章已不再保留。','Local RSS returned no result.':'Local RSS 沒有回傳結果。',
 'The model answered with no text.':'模型沒有回傳文字。','No answer came back.':'沒有收到回應。','That note could not be read.':'無法讀取這則筆記。',
 'This Terminal cannot list agents.':'這個 Terminal 無法列出代理。','Send an http or https link.':'只能開啟 http 或 https 連結。',
 'The quote exceeds this Phema payment grant.':'這個模型每次的收費超過 RSS Viewer 允許的點數（每次 40 點），或此 Phema 尚未在 ♧ 權限中允許付費。請改用本機模型，或在 ♧ 允許後再試。'};
// The components' names in Chinese, as Retis MAS Manager shows them (scripts/build_components.py).
const COMPONENTS_ZH={'Local AssetStorage':'本機檔案庫','Local RSS':'本機 RSS','AssetStorage':'檔案庫'};
// The Terminal's payment grant refusal names the price and the limit.
const GRANT_REFUSED=/^The quote \((\d+(?:\.\d+)?) points\) exceeds this Phema payment grant \((\d+(?:\.\d+)?) points\)\.$/;
const SAID_ZH_PATTERNS=[[GRANT_REFUSED,m=>'這個模型這次收費 '+m[1]+' 點，超過此 Phema 允許的 '+m[2]+' 點（RSS Viewer 每次最多 40 點；0 點表示 ♧ 權限中尚未允許付費）。請改用本機模型，或在 ♧ 允許後再試。'],
 [/^The feed returned HTTP (\d{3})\.$/,m=>'這個訂閱回應 HTTP '+m[1]+'。'],
 [/^Keep up to (\d+) feeds\.$/,m=>'最多可保留 '+m[1]+' 個訂閱。'],[/^Keep up to (\d+) groups\.$/,m=>'最多可保留 '+m[1]+' 個群組。'],
 [/^That RSS source lists no group (.+)\.$/,m=>'該 RSS 來源沒有群組 '+m[1]+'。'],
 [/^Choose a frequency of ([\d, ]+) seconds\.$/,m=>'請選擇更新頻率（秒）：'+m[1]+'。'],
 [/^Invalid .+ request: text may not contain control characters\.$/,()=>'文字不可包含控制字元。'],
 [/^A note is at most (\d+) characters/,m=>'筆記最多 '+m[1]+' 個字，且不可包含換行與 Tab 以外的控制字元。']];
const HELP_EN='Local RSS keeps your subscriptions on this computer and reads them in the background. Articles lists what it has read; select one to read the text its feed supplies (often an excerpt). Subscriptions: choose a group on the left to switch it or its feeds on or off, set the group\'s default frequency or a feed\'s own, rename or remove it. A followed group stays in sync with its directory: new feeds are added, dropped ones removed, your choices kept. Browse groups lists the directory of the RSS source picked above (any RSS source you can reach, on this computer or on Plaza); choose a group to see its feeds, and Follow adds it. Add your own feeds by URL or Import OPML; Export OPML shows yours to copy. Refresh reads now, through the picked source. With a story open: Open article opens its page in your browser; pick a model and a language, then Translate (a model on this computer is free, your own key is billed by its vendor, a Plaza model costs points; before a story first goes to an outside AI provider, the reader asks you); My note keeps your note on the story in the AssetStorage you pick. Every list has a filter box and a sort; drag the bars between the panes to resize them, and fold the note away with ».';
const HELP_ZH='Local RSS 在這台電腦保存您的訂閱，並在背景讀取。「文章」列出已讀取的內容，選取後顯示訂閱提供的文字（多為摘要）。「訂閱」中在左側選擇群組，即可開關群組或單一訂閱、設定群組預設更新頻率或單一訂閱的頻率，並重新命名或移除。已追蹤的群組會與目錄同步：新增的訂閱會加入、移除的會刪除，您的設定保留。「瀏覽群組」列出上方所選 RSS 來源（本機或 Plaza 上您可使用的任何 RSS 來源）的目錄，選擇群組可查看其訂閱，按「追蹤」加入。也可用網址新增自己的訂閱或匯入 OPML；「匯出 OPML」顯示您的清單供複製。「更新」會經由所選來源立即讀取。開啟文章後：「開啟原文」在瀏覽器開啟原始網頁；選擇模型與語言後按「翻譯」（本機模型免費，自有金鑰由供應商計費，Plaza 模型使用點數；新聞第一次傳給外部 AI 服務商前，閱讀器會先徵求您同意）；「我的筆記」將筆記存放在您選擇的檔案庫。每個清單都可篩選與排序；拖曳窗格之間的分隔線可調整寬度，按 » 可收起筆記。';
const chinese=context=>/^zh/i.test(context.locale||'');
// The language the page is drawn in. Outside mount, so what the status line says (`note`) can be told again in another.
let zh=false;
/** Draws the page. `held`: what the page it replaces held (its `dispose`), when a new language draws it again; it is shown
 * as it was, and nothing is asked again. */
function mount(root,bridge,context,held=null){
 zh=chinese(context);
 const t=key=>zh?(ZH[key]||key):key;
 // A message from Local RSS or a feed, in the viewer's language; one this viewer doesn't know stays as it came.
 const PAID_EN={'The quote exceeds this Phema payment grant.':'This model costs more per call than the RSS Viewer may spend (40 points), or paying isn\'t allowed yet in the Phema\'s permissions (♧). Pick a model on this computer, or allow it in ♧ and try again.'};
 const paidEn=text=>{const m=GRANT_REFUSED.exec(text);return m?'This model asks '+m[1]+' points for this call, more than this Phema allows ('+m[2]+' points; the RSS Viewer may spend up to 40, and 0 means paying isn\'t allowed yet in ♧). Pick a model on this computer, or allow it in ♧ and try again.':PAID_EN[text]||text;};
 const say=message=>{const text=String(message||'');if(!zh)return paidEn(text);if(Object.hasOwn(SAID_ZH,text))return SAID_ZH[text];
  for(const [pattern,words] of SAID_ZH_PATTERNS){const m=pattern.exec(text);if(m)return words(m);}return text;};
 // A refusal this page words itself: it keeps how to say it again (`told`), so the status line can change language.
 const refuse=key=>Object.assign(Error(t(key)),{told:()=>t(key)});
 const problem=error=>error?.told?error.told():say(error?.message);
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
 const btn=(text,cls)=>{const n=el('button',cls,t(text));n.type='button';return n;};
 const option=(text,value)=>{const n=el('option','',text);n.value=String(value);return n;};
 const frequencySelect=(value,withDefault)=>{const n=el('select');n.setAttribute('aria-label',t('Frequency'));if(withDefault)n.append(option(t('Group default'),''));
  for(const [v,label] of FREQUENCIES)n.append(option(t(label),v));n.value=value==null?'':String(value);return n;};
 const topicLabel=value=>zh?(TOPICS_ZH[value]||value):value;
 const groupName=group=>(zh?group.name?.['zh-Hant']:group.name?.en)||group.name?.en||group.id;
 // A store or source in a menu: a component by its name in the viewer's language, as Retis MAS Manager names it, without
 // "· this computer" when that name already says so ("Local AssetStorage · 本機").
 const placeName=s=>{const own=zh&&COMPONENTS_ZH[s.name];return own?(s.local?own:own+' · Plaza'):s.name+(s.local?' · '+t('this computer'):' · Plaza');};
 let disposed=false,timer=null,busy=false,asking=0,loaded=false,noted=null,tab='articles',subs=null,sources=[],source='',articles=[],selected='',listing=null,texts=new Map(),self='';
 // One story's tools (story.py): the model and language to translate with, the AssetStorage notes go to, the list's date
 // filter and each panel's text size, kept as this viewer's choices in the Terminal. The lists keep their own places and
 // sorts there too (phemacast's list-detail kit).
 let prefs={llm:null,language:zh?'zh-Hant':'en',store:'',when:'',sizes:{list:1,story:1,note:1},consents:[]},llms=null,stores=null,choicesAsked=false;
 // `prefs.consents`: the outside AI providers the viewer agreed to send stories to (the site's model or their own key),
 // kept with these choices and sent with every translation; Local RSS sends nothing to a provider without it. The
 // question waiting for the viewer's answer, on the story it belongs to, is `consentAsk`.
 let consentAsk=null;
 const SCALES=[0.85,1,1.15,1.3,1.5,1.75];
 let translated=new Map(),showing=new Map(),notes=new Map(),drafts=new Map();const loadingNotes=new Set(),translating=new Set();
 // The tags analysts gave the stories (Local Analyst, through Local RSS), by address; asked again for an untagged one
 // after TAGS_AGAIN_MS, since tagging runs every half hour.
 const TAGS_AGAIN_MS=600000;let tagsByUrl=new Map(),tagsAskedAt=new Map(),tagsLoading=false;
 // Every change keeps all of them, so they are read first: what can't be read is never replaced. Releases until 2026-12-24
 // kept them under the `first` name (phemacast/agent_view/kit/saved.mjs). What the person changed before they came wins.
 const {savedWork,othersBeside}=globalThis.phemacastSavedWork,began=JSON.parse(JSON.stringify(prefs)),plain=value=>!!value&&typeof value==='object'&&!Array.isArray(value);
 const joinedConsents=(now,before)=>consentKit.clean(othersBeside(consentKit.clean(before),consentKit.clean(now),'provider'));
 const savedPrefs=savedWork(typeof bridge.kept?.read==='function'&&typeof bridge.kept.write==='function'?bridge.kept:null,{name:'rss.saved.story',first:'rss:v2:story',check:plain,
  join:(now,before)=>({...before,...now,consents:joinedConsents(now.consents,before.consents)}),
  adopt:value=>{
   const taken=Object.entries(value).filter(([k])=>k!=='consents'&&Object.hasOwn(prefs,k)&&JSON.stringify(prefs[k])===JSON.stringify(began[k]));
   prefs={...prefs,...Object.fromEntries(taken),consents:joinedConsents(prefs.consents,value.consents)};
   showPrefs();
  }});
 const showPrefs=()=>{prefs.sizes={list:1,story:1,note:1,...(plain(prefs.sizes)?prefs.sizes:{})};whenPick.value=prefs.when||'';applyLayout();listSizes.replaceChildren(sizeButtons('list'));};
 const keepPrefs=()=>{savedPrefs.keep(()=>prefs);};
 const llmKey=m=>m?[m.source,m.agent,m.provider,m.model].join('|'):'';
 // --- layout -----------------------------------------------------------------------------------------------------
 // Every list here is a list beside the chosen item (AGENTS.md "Lists are list and detail"; Alvin, 2026-11-27), drawn by
 // phemacast's list-detail kit, which the release puts before this script: the articles beside the story and its note,
 // your groups beside the chosen group's feeds, and the directory beside the chosen group's description and feeds.
 const kit=globalThis.phemacastListDetail;
 if(!kit||typeof kit.mountListDetail!=='function')throw Error('This view release lacks its list-detail kit.');
 // phemacast's consent question (phemacast/agent_view/ai_consent.py), which the release also puts before this script.
 const consentKit=globalThis.phemacastAiConsent;
 if(!consentKit||typeof consentKit.consentBox!=='function')throw Error('This view release lacks its consent kit.');
 const snapshotMode=context.sourceMode==='snapshot';
 const bar=el('div','rss-bar'),brand=el('span','rss-wordmark',t('RSS Viewer')),sourcePick=el('select','rsr-source'),tabs=el('div','rsr-tabs');
 sourcePick.setAttribute('aria-label',t('RSS source'));
 const articlesTab=btn('Articles','rsr-tab'),subsTab=btn('Subscriptions','rsr-tab'),browseTab=btn('Browse groups','rsr-tab'),refresh=btn('Refresh','rss-primary'),help=btn('How to Use');
 for(const node of [articlesTab,subsTab,browseTab])node.setAttribute('role','tab');tabs.append(articlesTab,subsTab,browseTab);
 bar.append(brand,sourcePick,tabs,refresh,help);
 const status=el('p','rss-status');status.setAttribute('role','status');
 const helpPanel=el('p','rss-help',zh?HELP_ZH:HELP_EN);helpPanel.hidden=true;help.onclick=()=>{helpPanel.hidden=!helpPanel.hidden;};
 // Articles: which feed or group, and how recent, above the list; the list's own filter box and sort are the kit's.
 const articlesPane=el('section','rsr-articles'),tools=el('div','rsr-tools'),filter=el('select','rss-filter'),listSizes=el('span','rsr-list-sizes'),articlesBox=el('div','rsr-list-box');
 filter.setAttribute('aria-label',t('All feeds'));
 const whenPick=el('select','rsr-when');whenPick.setAttribute('aria-label',t('Date'));
 for(const [value,label] of [['','Any time'],['today','Today'],['24h','Last 24 hours'],['3d','Last 3 days'],['7d','Last 7 days'],['30d','Last 30 days']])whenPick.append(option(t(label),value));
 tools.append(filter,whenPick,listSizes);articlesPane.append(tools,articlesBox);
 // Subscriptions: adding a feed (or OPML) above the list of your groups.
 const subsPane=el('section','rsr-subs'),groupsBox=el('div','rsr-list-box');
 const adding=el('section','rsr-add'),form=el('div','rss-form'),url=el('input'),name=el('input'),groupField=el('input'),every=frequencySelect(null,true),add=btn('Add feed','rss-primary');
 url.type='url';url.placeholder=t('Feed URL');url.maxLength=2048;url.setAttribute('aria-label',t('Feed URL'));
 name.type='text';name.placeholder=t('Name (optional)');name.maxLength=100;name.setAttribute('aria-label',t('Name (optional)'));
 groupField.type='text';groupField.placeholder=t('Group (optional)');groupField.maxLength=60;groupField.setAttribute('aria-label',t('Group (optional)'));
 const opmlTools=el('div','rss-tools'),importButton=btn('Import OPML'),exportButton=btn('Export OPML');
 const transfer=el('div','rss-transfer'),transferNote=el('small','rss-transfer-note'),opmlText=el('textarea','rss-opml'),transferActions=el('div','rss-form'),chooseFile=btn('Choose file'),importNow=btn('Import','rss-primary'),closeTransfer=btn('Close');
 opmlText.rows=8;opmlText.setAttribute('aria-label','OPML');transferActions.append(chooseFile,importNow,closeTransfer);transfer.append(transferNote,opmlText,transferActions);transfer.hidden=true;
 form.append(url,name,groupField,every,add,importButton,exportButton);adding.append(form,transfer);
 subsPane.append(adding,groupsBox);subsPane.hidden=true;
 // Browse groups: the picked source's directory, by language and topic, beside the chosen group.
 const browsePane=el('section','rsr-browse'),browseBar=el('div','rsr-tools'),directoryBox=el('div','rsr-list-box');
 const language=el('select'),topic=el('select');
 language.setAttribute('aria-label',t('All languages'));language.append(option(t('All languages'),''));for(const [code,label] of Object.entries(LANGUAGES))language.append(option(label,code));
 topic.setAttribute('aria-label',t('All topics'));topic.append(option(t('All topics'),''));
 browseBar.append(language,topic);browsePane.append(browseBar,directoryBox);browsePane.hidden=true;
 root.replaceChildren(bar,status,helpPanel,articlesPane,subsPane,browsePane);
 const description=group=>(zh?group.description?.['zh-Hant']:group.description?.en)||group.description?.en||'';
 const articleCount=zh?{count:'{0} 篇文章',one:'1 篇文章',some:'{0} / {1} 篇文章'}:{count:'{0} articles',one:'1 article',some:'{0} of {1} articles'};
 // Drawn again, a list starts from where it was (its choice, filter, sort and width) rather than from what is kept.
 const placeOf=name=>held?{start:held.lists[name],kept:{read:async()=>held.lists[name],...(bridge.kept?.write?{write:(key,value)=>bridge.kept.write(key,value)}:{})}}:{kept:bridge.kept};
 // Each story's title and, under it, when it came out, newest first (Alvin, 2026-11-28: a row shows the one or two
 // fields that matter most); its feed, text and tags are in the chosen story beside the list, and still found by the
 // filter. The note on it is in a third pane that folds away (not on a snapshot).
 const articlesList=kit.mountListDetail(articlesBox,{name:'articles',label:t('Articles'),locale:context.locale,...placeOf('articles'),filter:t('Search articles'),words:articleCount,
  columns:[{key:'title',label:t('Title')},
   {key:'published',label:t('Date'),sort:'time',below:true,value:a=>a.published_at||null,text:a=>a.published_at?when(a.published_at):''},
   {key:'feed',label:t('Feed'),hidden:true,value:a=>a.feed_name||''}],
  sort:{key:'published',descending:true},key:a=>a.feed+a.id,
  search:a=>[a.title,a.summary,a.feed_name,...(tagsByUrl.get(a.url)||[]).map(entry=>entry.tag)].filter(Boolean).join(' '),
  redraw:'choice',empty:t('No articles yet. Subscribe to feeds, then refresh.'),none:t('No articles match.'),
  detail:(item,pane)=>{selected=item.feed+item.id;renderStory(item,pane);},onSelect:(item,key)=>{selected=key;},
  ...(snapshotMode?{}:{secondary:{label:t('My note'),minWidth:200,draw:(item,pane)=>renderNotes(item,pane)}})});
 // Your groups: each one's name and whether it is on; the chosen group's facts, switches, frequency, name and feeds
 // beside it.
 const groupsList=kit.mountListDetail(groupsBox,{name:'groups',label:t('My subscriptions'),locale:context.locale,...placeOf('groups'),filter:t('Search groups'),
  columns:[{key:'name',label:t('Group')},{key:'on',label:t('State'),align:'end',value:g=>g.enabled?t('On'):t('Off')},
   {key:'count',label:t('Feeds'),hidden:true,sort:'number',value:g=>g.feeds.length}],
  key:g=>g.key,state:g=>g.enabled?'on':'off',search:g=>[g.name,...g.feeds.map(f=>(f.name||'')+' '+f.url)].join(' '),
  empty:t('No groups yet. Follow one in Browse groups, or add a feed.'),none:t('No groups match.'),detail:(g,pane)=>renderGroup(g,pane)});
 // The directory: each group's name and how many feeds it has (a mark when followed); the chosen one's language, topics,
 // description, feeds and Follow beside it.
 const directoryList=kit.mountListDetail(directoryBox,{name:'directory',label:t('Browse groups'),locale:context.locale,...placeOf('directory'),filter:t('Search groups'),
  columns:[{key:'name',label:t('Group'),text:g=>groupName(g)},
   {key:'count',label:t('Feeds'),sort:'number',align:'end',value:g=>(g.feeds||[]).length,text:g=>(g.feeds||[]).length+' '+t('feeds')},
   {key:'language',label:t('Language'),hidden:true,value:g=>LANGUAGES[g.language]||g.language||''}],
  key:g=>g.id,state:g=>g.followed?'followed':'',search:g=>[groupName(g),g.name?.en,description(g),...(g.feeds||[]).map(f=>f.name)].filter(Boolean).join(' '),
  empty:t('No groups match.'),none:t('No groups match.'),detail:(g,pane)=>renderDirectoryGroup(g,pane)});
 // The status line. `value`: its text, or how to say it, so it reads in the new language when the page is drawn again.
 const note=(value,error=false)=>{if(disposed)return;noted={value,error};status.textContent=typeof value==='function'?value():value;status.className='rss-status'+(error?' rss-error':'');};
 // --- calls ------------------------------------------------------------------------------------------------------
 // Each call's request key, from the host (it needs a secure page); a local one otherwise.
 const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'r'+Date.now().toString(36)+Math.floor(Math.random()*1e12).toString(36);}};
 // What is under way, from its click to its end (`busy()`, at the end): drawing the page again would cut it off.
 const during=async work=>{asking++;try{return await work();}finally{asking--;}};
 async function call(operation,parameters={}){
  const reply=await during(()=>bridge.invoke({compositionReference:REF,sourceMode:'parameters',input:{operation,parameters,request_key:requestKey()}}));
  if(disposed)throw Error('The view closed.');
  if(reply?.error)throw Error(String(reply.error));
  const result=reply?.response;
  if(!result)throw Error('Local RSS returned no result.');
  if(result.kind==='subscriptions')take(result);
  return result;
 }
 // One action at a time; a click while another runs waits for it.
 const idle=()=>new Promise(resolve=>{const check=()=>busy&&!disposed?setTimeout(check,150):resolve();check();});
 // An AI app's action (`raise`) gets the error back as well as the note.
 const action=(fn,raise=false)=>()=>during(async()=>{while(busy&&!disposed)await idle();if(disposed){if(raise)throw Error('The view closed.');return;}busy=true;refresh.disabled=true;try{return await fn();}catch(error){note(()=>problem(error),true);if(raise)throw error;}finally{busy=false;refresh.disabled=false;schedule();}});
 const serial=fn=>action(fn,true)();
 // A control's action with its value read at the click: a click while another action runs waits for it, and by then
 // an answer may have drawn the control's pane again, leaving the control off the page, where the confined surface
 // forgets it on a long-open view (surface.mjs sweep).
 const atClick=(read,fn)=>()=>{const value=read();return action(()=>fn(value))();};
 const picked=()=>source&&source!==self?source:undefined;
 // Each feed's status after a read: a feed that failed shows why under it at once, not at the next change.
 const statuses=()=>call('rss_subscriptions').catch(()=>{});
 // --- subscriptions -----------------------------------------------------------------------------------------------
 // The list is drawn again when the subscriptions change (their revision); a feed's status (its error, its title) comes
 // from reading it, which changes no revision, so each answer repaints the rows in place, keeping what is being typed.
 const rows=new Map(),renames=[];  // renames: each group's name field, with the group it renames
 let renaming=null;  // a new name typed and not yet taken, when the page is drawn again
 // A feed's new status also reaches the list's data (without drawing the open group again), so a group opened later shows it.
 function take(result){const changed=!subs||subs.revision!==result.revision;subs=result;self=result.self||self;
  if(changed){renderMine();renderFilter();if(listing)renderDirectory();}
  else{for(const feed of subs.feeds||[])rows.get(feed.url)?.(feed);renderMine({detail:false});}}
 const groupFeeds=key=>(subs?.feeds||[]).filter(f=>f.group===key);
 // The list of groups; the chosen group's detail is drawn again when its data changed (its feeds included).
 function renderMine(options){groupsList.update((subs?.groups||[]).map(group=>({...group,feeds:groupFeeds(group.key)})),options);}
 /** The chosen group: its switch, default frequency, name and Unfollow or Remove, then its feeds, each with its switch,
  * frequency and Remove (for one of your own). */
 function renderGroup(group,pane){
  rows.clear();renames.length=0;
  const facts=el('div','rsr-fields');
  facts.innerHTML=kit.fieldsMarkup([{label:t('About'),fields:[{label:t('Feeds'),value:group.feeds.length},
   {label:t('Source'),value:group.source==='directory'?t('Following · synced'):t('Own')},
   {label:t('Frequency'),value:t(FREQUENCIES.find(f=>f[0]===group.refresh_seconds)?.[1]||'15 min')},{label:t('State'),value:group.enabled?t('On'):t('Off')}]}],{locale:context.locale});
  pane.append(el('h3','rsr-group-name',group.name),facts);
  const controls=el('div','rsr-group-controls'),onBox=el('input'),onLabel=el('label','rsr-check');
  onBox.type='checkbox';onBox.checked=group.enabled;onBox.setAttribute('aria-label',group.name);onLabel.append(onBox,el('span','',t('On')));
  const defaultEvery=frequencySelect(group.refresh_seconds,false);defaultEvery.setAttribute('aria-label',t('Default frequency')+' · '+group.name);
  const rename=el('input'),renameButton=btn('Rename'),drop=btn(group.source==='directory'?'Unfollow':'Remove group');
  rename.type='text';rename.maxLength=60;rename.value=renaming?.key===group.key?renaming.text:group.name;rename.setAttribute('aria-label',t('Group name'));renames.push([rename,group]);
  onBox.onchange=atClick(()=>onBox.checked,on=>call('rss_set_group',{key:group.key,enabled:on}));
  defaultEvery.onchange=atClick(()=>Number(defaultEvery.value),seconds=>call('rss_set_group',{key:group.key,refresh_seconds:seconds}));
  renameButton.onclick=atClick(()=>rename.value.trim(),async value=>{if(value&&value!==group.name)await call('rss_set_group',{key:group.key,name:value});});
  drop.onclick=action(async()=>{await call('rss_set_group',{key:group.key,remove:true});await loadArticles();});
  controls.append(onLabel,defaultEvery,rename,renameButton,drop);
  // list-detail: none, the chosen group's feeds with their switches: a grid inside its detail
  const feeds=el('div','rsr-feed-grid');
  for(const feed of group.feeds)feeds.append(feedRow(feed));
  pane.append(controls,feeds);
  // The kit calls this when it takes the group off the page (another choice, or a filter that leaves none): the rows
  // and name fields go with it, so no later answer paints them and no AI action reads them, as the confined surface
  // forgets nodes kept off the page (surface.mjs sweep).
  return ()=>{rows.clear();renames.length=0;};
 }
 function feedRow(feed){
  const row=el('div','rss-feed'),onBox=el('input');onBox.type='checkbox';onBox.checked=feed.enabled;onBox.setAttribute('aria-label',feed.name||feed.url);
  const title=el('span'),detail=el('small'),label=el('span','rss-feed-name');label.append(title,detail);
  const paint=now=>{const problem=now.status?.status==='error'?say(now.status.error):'';title.textContent=now.name||now.status?.title||now.url;
   detail.textContent=problem||now.url;detail.className=problem?'rss-error':'';};
  paint(feed);rows.set(feed.url,paint);
  const own=frequencySelect(feed.refresh_seconds,true);own.setAttribute('aria-label',t('Frequency')+' · '+(feed.name||feed.url));
  onBox.onchange=atClick(()=>onBox.checked,on=>call('rss_update_feed',{url:feed.url,enabled:on}));
  own.onchange=atClick(()=>own.value===''?null:Number(own.value),seconds=>call('rss_update_feed',{url:feed.url,refresh_seconds:seconds}));
  row.append(onBox,label,own);
  if(feed.origin!=='directory'){const remove=btn('Remove');remove.onclick=action(()=>call('rss_remove_feed',{url:feed.url}));row.append(remove);}
  return row;
 }
 async function addFeed({url:value,name:label,group,refresh_seconds},taken=()=>{}){
  const had=new Set((subs?.feeds||[]).map(f=>f.url));
  await call('rss_add_feed',{url:value,...(label?{name:label}:{}),...(group?{group}:{}),...(refresh_seconds!=null?{refresh_seconds}:{})});
  taken();
  // Read the new feed now; the background reader takes it from here.
  const added=(subs?.feeds||[]).find(f=>!had.has(f.url));if(added){await call('rss_refresh',{feed:added.url}).catch(()=>{});await statuses();}await loadArticles();
  return added?(subs?.feeds||[]).find(f=>f.url===added.url)||added:null;
 }
 add.onclick=action(async()=>{
  const value=url.value.trim();if(!value)return;
  await addFeed({url:value,name:name.value.trim(),group:groupField.value.trim(),refresh_seconds:every.value!==''?Number(every.value):null},()=>{url.value='';name.value='';});
 });
 // --- browsing the picked source's directory ------------------------------------------------------------------------
 let topicsListed=false;
 async function loadDirectory(){
  const parameters={...(picked()?{source:picked()}:{}),...(language.value?{language:language.value}:{}),...(topic.value?{topic:topic.value}:{})};
  const stop=listing?()=>{}:directoryList.wait();
  try{listing=await call('rss_directory',parameters);}finally{stop();}
  if(!topicsListed){listTopics(topic.value);topicsListed=true;}
  renderDirectory();
 }
 function listTopics(keep){topic.replaceChildren(option(t('All topics'),''));for(const value of listing?.topics||[])topic.append(option(topicLabel(value),value));topic.value=keep;}
 // A group is followed once, from whichever source it was followed: Local RSS keeps one group for each directory id.
 const heldGroup=id=>(subs?.groups||[]).find(g=>g.source==='directory'&&g.directory_id===id);
 // The directory's groups, each marked when followed, so the chosen group's Follow turns to Following.
 function renderDirectory(){directoryList.update((listing?.groups||[]).map(group=>({...group,followed:Boolean(heldGroup(group.id))})));}
 /** The chosen directory group: its description, Follow (from the source this listing came from, even if the picker has
  * moved on since), and its feeds. */
 function renderDirectoryGroup(group,pane){
  const from=listing?.source&&listing.source!==self?listing.source:undefined;
  const followed=Boolean(heldGroup(group.id)),follow=btn(followed?'Following':'Follow',followed?'':'rss-primary');follow.disabled=followed;
  follow.setAttribute('aria-label',t(followed?'Following':'Follow')+' '+groupName(group));
  follow.onclick=action(()=>followGroup(group,from));
  const facts=el('div','rsr-fields');
  facts.innerHTML=kit.fieldsMarkup([{label:t('About'),fields:[{label:t('Language'),value:LANGUAGES[group.language]||group.language||''},
   {label:t('Feeds'),value:(group.feeds||[]).length},{label:t('State'),value:followed?t('Following'):''},
   {label:t('Topics'),value:(group.topics||[]).map(topicLabel)}]}],{locale:context.locale});
  pane.append(el('h3','rsr-group-name',groupName(group)),facts,el('p','rsr-description',description(group)),follow);
  // list-detail: none, the chosen group's feeds, their names and addresses to read before following
  const feeds=el('div','rsr-dir-feeds');
  for(const feed of group.feeds||[]){const line=el('div','rsr-dir-feed');line.append(el('span','',feed.name),el('small','',feed.url));feeds.append(line);}
  pane.append(feeds);
 }
 // Follow a directory group from `from` (another RSS source), or from the picked one when it is this Local RSS.
 async function followGroup(group,from){
  if(heldGroup(group.id)){if(listing)renderDirectory();return false;}const had=new Set((subs?.groups||[]).map(g=>g.key));
  await call('rss_follow',{id:group.id,name:groupName(group).slice(0,60),...(from?{source:from}:{})});if(listing)renderDirectory();note(()=>t('Now following')+' '+groupName(group));
  const added=(subs?.groups||[]).find(g=>!had.has(g.key));if(added){await call('rss_refresh',{group:added.key,...(from?{source:from}:{})}).catch(()=>{});await statuses();}await loadArticles();
  return true;
 }
 language.onchange=action(loadDirectory);topic.onchange=action(loadDirectory);
 // --- OPML -----------------------------------------------------------------------------------------------------------
 const importing=()=>{transfer.hidden=false;opmlText.removeAttribute('readonly');opmlText.value='';transferNote.textContent=t('Paste OPML here, or choose an OPML file.');chooseFile.hidden=typeof bridge.pickTextFile!=='function';importNow.hidden=false;};
 const exporting=()=>{const groups=new Map((subs?.groups||[]).map(g=>[g.key,g.name]));transfer.hidden=false;opmlText.setAttribute('readonly','');
  opmlText.value=globalThis.RSSOPML.write((subs?.feeds||[]).map(f=>({url:f.url,name:f.name,group:groups.get(f.group)||''})),t('RSS Viewer'));
  transferNote.textContent=t('Copy this OPML into another reader.');chooseFile.hidden=true;importNow.hidden=true;};
 importButton.onclick=importing;exportButton.onclick=exporting;
 closeTransfer.onclick=()=>{transfer.hidden=true;opmlText.value='';};
 chooseFile.onclick=async()=>{try{const file=await during(()=>bridge.pickTextFile());if(file?.text!=null)opmlText.value=file.text;}catch(error){note(()=>problem(error),true);}};
 async function importOPML(text,taken=()=>{}){
  const found=globalThis.RSSOPML.parse(text).feeds;if(!found.length)throw refuse('No feeds found in this OPML.');
  const result=await call('rss_import',{feeds:found.slice(0,500).map(f=>({url:f.url,...(f.name?{name:f.name}:{}),...(f.group?{group:f.group}:{})}))});
  taken();const c=result.imported||{};
  note(()=>t('Imported')+' '+(c.added||0)+' '+t('feeds')+(c.listed?' · '+c.listed+' '+t('already listed'):'')+(c.over?' · '+c.over+' '+t('over the limit'):''),Boolean(c.over));
  return c;
 }
 importNow.onclick=action(()=>importOPML(opmlText.value,()=>{transfer.hidden=true;opmlText.value='';}));
 // --- text size per panel (the panels' widths are the list kit's) ------------------------------------------------------
 function applyLayout(){
  const sizes=prefs.sizes||{};
  articlesPane.setAttribute('style',['list','story','note'].map(panel=>'--rsr-'+panel+'-scale:'+(SCALES.includes(sizes[panel])?sizes[panel]:1)).join(';'));
 }
 function sizeButtons(panel){
  const box=el('span','rsr-sizes'),smaller=btn('A−','rsr-size'),larger=btn('A+','rsr-size');
  smaller.setAttribute('aria-label',t('Smaller text'));larger.setAttribute('aria-label',t('Larger text'));smaller.title=t('Smaller text');larger.title=t('Larger text');
  const at=()=>Math.max(0,SCALES.indexOf((prefs.sizes||{})[panel]??1));
  const step=delta=>{const next=SCALES[Math.min(SCALES.length-1,Math.max(0,at()+delta))];prefs.sizes={...(prefs.sizes||{}),[panel]:next};keepPrefs();applyLayout();
   smaller.disabled=at()===0;larger.disabled=at()===SCALES.length-1;};
  smaller.disabled=at()===0;larger.disabled=at()===SCALES.length-1;
  smaller.onclick=()=>step(-1);larger.onclick=()=>step(1);box.append(smaller,larger);return box;
 }
 listSizes.replaceChildren(sizeButtons('list'));
 // --- articles ---------------------------------------------------------------------------------------------------------
 function renderFilter(){
  const choice=filter.value,values=[''];filter.replaceChildren(option(t('All feeds'),''));
  for(const group of subs?.groups||[]){
   const box=el('optgroup');box.setAttribute('label',group.name);filter.append(box);
   const all=option(t('All in')+' '+group.name,'group:'+group.key);box.append(all);values.push(all.value);
   for(const feed of groupFeeds(group.key)){box.append(option(feed.name||feed.url,feed.url));values.push(feed.url);}
  }
  filter.value=values.includes(choice)?choice:'';
 }
 function when(value){try{return new Intl.DateTimeFormat(context.locale||'en',{timeZone:context.timezone||'UTC',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(new Date(value).getTime());}catch{return '';}}
 // The calendar day of a time in the viewer's time zone, for Today.
 const dayOf=ms=>{try{return new Intl.DateTimeFormat('en-CA',{timeZone:context.timezone||'UTC',year:'numeric',month:'2-digit',day:'2-digit'}).format(ms);}catch{return '';}};
 const SPANS={'24h':864e5,'3d':3*864e5,'7d':7*864e5,'30d':30*864e5};
 const timeOf=a=>{const ms=Date.parse(a.published_at||'');return Number.isFinite(ms)?ms:null;};
 // The stories of the feed or group picked, as recent as the date choice says; the list's filter box and sort (the kit's)
 // narrow and order them.
 function shown(){
  const choice=filter.value,now=Date.now(),today=prefs.when==='today'?dayOf(now):'';
  return articles.filter(a=>(!choice||(choice.startsWith('group:')?a.group===choice.slice(6):a.feed===choice))
   &&(!prefs.when||(()=>{const ms=timeOf(a);return ms!==null&&(today?dayOf(ms)===today:now-ms<=SPANS[prefs.when]);})()));
 }
 function tagInfo(entry){
  const lines=[entry.tag];
  for(const by of entry.by){
   if(by.members?.length)lines.push(by.members.map(m=>m.name+(m.code?' ('+m.code+')':'')).join('、'));
   lines.push(t('Tagged by')+' '+(by.analyst||'—')+(by.tagged_at?' · '+when(by.tagged_at):''));
  }
  return lines.join('\n');
 }
 // A story's tags as chips; each one's tooltip says which members it is about, who tagged it and when.
 function tagChips(url,most){
  const found=tagsByUrl.get(url)||[];if(!found.length)return null;
  const box=el('div','rsr-tags');
  for(const entry of found.slice(0,most)){const chip=el('span','rsr-tag',entry.tag);chip.title=tagInfo(entry);box.append(chip);}
  if(found.length>most){const more=el('span','rsr-tag rsr-tag-more','+'+(found.length-most));more.title=found.slice(most).map(tagInfo).join('\n\n');box.append(more);}
  return box;
 }
 function queueTags(){
  if(context.sourceMode==='snapshot'||tagsLoading)return;
  const now=Date.now(),urls=[...new Set(articles.map(a=>a.url).filter(Boolean))]
   .filter(u=>!tagsAskedAt.has(u)||(!(tagsByUrl.get(u)||[]).length&&now-tagsAskedAt.get(u)>TAGS_AGAIN_MS)).slice(0,300);
  if(!urls.length)return;
  tagsLoading=true;
  action(async()=>{
   try{
    const got=(await call('rss_tags',{urls})).tags||{};
    for(const u of urls){tagsAskedAt.set(u,Date.now());tagsByUrl.set(u,got[u]||[]);}
    if(urls.some(u=>(got[u]||[]).length))renderArticles();
   }catch{for(const u of urls)tagsAskedAt.set(u,Date.now());}  // no Local Analyst: the stories just have no tags
   finally{tagsLoading=false;}
  })();
 }
 // The list again (its filter, sort, choice and scroll stay); the chosen story and its note drawn again with what changed
 // (a translation, a note loaded), unless another story was chosen, which the list draws itself.
 function renderArticles(){
  if(disposed)return;
  const before=articlesList.selectedKey();
  articlesList.update(shown());
  selected=articlesList.selectedKey()||'';
  if(selected&&selected===before)articlesList.redraw();
 }
 // --- one story: open its page, translate it, keep a note on it ---------------------------------------------------------
 let reader=null,resuming=false;  // resuming: the page is being drawn again, which asks nothing
 function renderStory(item,pane){
  reader=el('article','rss-reader');reader.setAttribute('aria-label',t('Reading feed content'));pane.append(reader);
  const key=item.feed+item.id,slot=key+'|'+prefs.language,translation=translated.get(slot),inTranslation=Boolean(translation&&showing.get(key));
  // A translation fills in part by part; the parts still coming show as an ellipsis.
  const translatedText=translation?translation.parts.filter(part=>part!=null).join('\n\n')+(translating.has(slot)?'\n\n…':''):'';
  const body=el('div','rss-body',inTranslation?translatedText:(texts.get(key)??item.summary??''));
  const storyTools=el('div','rsr-story-tools');
  if(item.url){
   // The view can't open a page itself; the Terminal opens it in a new tab. An older Terminal shows the address to copy.
   if(typeof bridge.openLink==='function'){const page=btn('Open article');page.title=item.url;page.onclick=()=>{during(()=>bridge.openLink(item.url)).catch(error=>note(()=>problem(error),true));};storyTools.append(page);}
   else storyTools.append(el('span','rsr-url',item.url));
  }
  if(context.sourceMode!=='snapshot')storyTools.append(...translateTools(item,key,translation,inTranslation));
  storyTools.append(sizeButtons('story'));
  reader.append(el('div','rss-meta',[item.feed_name,item.author,item.published_at?when(item.published_at):''].filter(Boolean).join(' · ')),
   el('h2','',inTranslation?translation.title||item.title:item.title));
  const chips=tagChips(item.url,40);if(chips)reader.append(chips);
  if(inTranslation)reader.append(el('p','rsr-translated',t('Translated with')+' '+(translation.model||'')));
  reader.append(storyTools,...consentHere(key),body);
  if(!texts.has(key)&&!resuming)call('rss_article',{feed:item.feed,id:item.id}).then(r=>{texts.set(key,r.article.content||r.article.summary||'');if(selected===key&&!disposed&&!showing.get(key))body.textContent=texts.get(key);}).catch(()=>{});
  if(!choicesAsked&&context.sourceMode!=='snapshot')loadChoices();
 }
 function translateTools(item,key,translation,inTranslation){
  const model=el('select','rsr-llm');model.setAttribute('aria-label',t('Model'));
  if(llms===null)model.append(option(t('Loading models…'),''));
  else if(!llms.length)model.append(option(t('No model found'),''));
  else{
   const heading={local:t('This computer'),own:t('Your key'),site:t('Plaza (points)')};
   for(const kind of ['local','own','site']){const rows=llms.filter(m=>m.source===kind);if(!rows.length)continue;const box=el('optgroup');box.setAttribute('label',heading[kind]);
    for(const m of rows)box.append(option(m.name+' · '+m.by+(m.points?' · '+t('usually up to')+' '+m.points+' '+t('points'):''),llmKey(m)));model.append(box);}
   model.value=llms.some(m=>llmKey(m)===llmKey(prefs.llm))?llmKey(prefs.llm):llmKey(llms[0]);
  }
  model.onchange=()=>{prefs.llm=(llms||[]).find(m=>llmKey(m)===model.value)||null;keepPrefs();};
  const language=el('select','rsr-lang');language.setAttribute('aria-label',t('Translate to'));
  for(const [code,label] of Object.entries(LANGUAGES))language.append(option(label,code));language.value=prefs.language;
  language.onchange=()=>{prefs.language=language.value;keepPrefs();renderArticles();};
  const slot=key+'|'+prefs.language,busyHere=translating.has(slot);
  const go=btn(busyHere?'Translating…':translation?(inTranslation?'Show original':'Show translation'):'Translate');
  go.disabled=busyHere||(!translation&&!(llms&&llms.length));
  go.onclick=translation&&!busyHere?()=>{showing.set(key,!inTranslation);renderArticles();}:()=>{
   const chosen=(llms||[]).find(m=>llmKey(m)===model.value);if(!chosen||translating.has(slot))return;
   prefs.llm=chosen;keepPrefs();
   // Nothing goes to an outside AI provider before the viewer agrees: the reader asks first, and translates on Agree.
   if(consentKit.needed(chosen.source,chosen.provider,prefs.consents)){askConsent(key,chosen,{item,chosen});return;}
   startTranslation(item,key,chosen,prefs.language);
  };
  return [model,language,go];
 }
 function startTranslation(item,key,chosen,language){
  const slot=key+'|'+language;if(translating.has(slot))return;
  translating.add(slot);showing.set(key,true);note(()=>t('Translating…'));renderArticles();
  translatePart(item,key,chosen,language,0);
 }
 // The consent question on the story it belongs to: Agree keeps the answer with this viewer's choices and goes on
 // (`next`); Not now leaves the story as it was. `consent` names the provider (a model row, or Local RSS's answer).
 function askConsent(key,consent,next){
  const provider=consent.provider,name=consent.providerName||consentKit.providerName(provider);
  consentAsk={key,provider,providerName:name,via:consent.source==='own'?'own':'service',next};note('');renderArticles();
 }
 // What goes on once the viewer agrees, as data, so the question outlives a page drawn again: the translation asked for
 // (`language`: with the model and language an AI app named, which are then kept), or the part it stopped at (`part`).
 function goOn(key,{item,chosen,language,part}){
  if(part!==undefined){translating.add(key+'|'+language);showing.set(key,true);renderArticles();translatePart(item,key,chosen,language,part);return;}
  if(language){prefs.llm=chosen;prefs.language=language;keepPrefs();}
  startTranslation(item,key,chosen,prefs.language);
 }
 function consentHere(key){
  if(!consentAsk||consentAsk.key!==key)return [];
  const asked=consentAsk;
  return [consentKit.consentBox({locale:context.locale,provider:asked.provider,providerName:asked.providerName,
   what:SENDS[consentKit.consentLanguage(context.locale)]||SENDS.en,via:asked.via,
   onAgree:()=>{prefs.consents=consentKit.grant(prefs.consents,asked.provider,new Date().toISOString());keepPrefs();consentAsk=null;goOn(key,asked.next);},
   onDecline:()=>{consentAsk=null;renderArticles();}})];
 }
 // One part per call, each its own action: a slow model on this computer answers each part in time, the story fills
 // in as parts come back, and other actions (a note, a refresh) run in between.
 function translatePart(item,key,chosen,language,part){
  const slot=key+'|'+language;
  action(async()=>{
   let result;
   try{result=await translateOne(item,key,chosen,language,part);}
   catch(error){
    translating.delete(slot);
    // Local RSS sent nothing: the viewer's consent is asked for on the story, and the translation goes on from this part.
    if(error.consent){askConsent(key,{...error.consent,source:chosen.source},{item,chosen,language,part});return;}
    if(selected===key)renderArticles();throw error;}
   const held=translated.get(slot),done=held.parts.filter(text=>text!=null).length,more=part+1<result.parts;
   if(!more)translating.delete(slot);
   note(()=>more?t('Translating…')+' '+done+'/'+held.total:t('Translated with')+' '+held.model);
   if(selected===key)renderArticles();
   if(more&&!disposed)translatePart(item,key,chosen,language,part+1);
  })();
 }
 // One part, as Local RSS translates it with the model chosen (or answers with the part it keeps), into the story's
 // translation this window keeps. Translate and an AI app's translate both take each part this way.
 async function translateOne(item,key,chosen,language,part){
  const result=await call('rss_translate',{feed:item.feed,id:item.id,language,part,llm:{source:chosen.source,agent:chosen.agent,provider:chosen.provider,model:chosen.model},
   ai_consent:prefs.consents});
  if(result.status===consentKit.STATUS){
   const error=Error('Agree to send this story to '+(result.consent?.providerName||consentKit.providerName(chosen.provider))+' first: nothing was sent.');
   error.consent=result.consent||{provider:chosen.provider};throw error;
  }
  const slot=key+'|'+language,held=translated.get(slot)||{title:'',parts:[],total:result.parts,model:''};
  held.parts[part]=result.text||'';if(part===0)held.title=result.title||'';held.total=result.parts;held.model=result.model||held.model;
  translated.set(slot,held);
  return result;
 }
 // The note on the chosen story, in the third pane (the kit's, which folds away): the AssetStorage picked, the note and Save
 // note; what is typed survives a redraw.
 function renderNotes(item,pane){
  const box=el('aside','rsr-notes');box.setAttribute('aria-label',t('My note'));
  const head=el('div','rsr-pane-head');head.append(sizeButtons('note'));
  const body=el('div','rsr-notes-body');body.append(...notePanel(item,item.feed+item.id));
  box.append(head,body);pane.replaceChildren(box);
 }
 function notePanel(item,key){
  const pick=el('select','rsr-store'),text=el('textarea','rsr-note-text'),row=el('div','rsr-note-actions');
  const save=btn('Save note','rss-primary'),said=el('small','rsr-note-said');
  pick.setAttribute('aria-label',t('Note store'));text.setAttribute('aria-label',t('My note'));text.rows=4;text.maxLength=20000;text.placeholder=t('Write a note…');
  pick.append(option(stores===null?t('Loading…'):stores.length?t('Choose a store…'):t('No Local AssetStorage: install it in Retis MAS Manager'),''));
  for(const s of stores||[])pick.append(option(placeName(s),s.agentId));
  pick.value=(stores||[]).some(s=>s.agentId===prefs.store)?prefs.store:'';
  const noteKey=pick.value+'|'+key,held=notes.get(noteKey);
  text.value=drafts.has(key)?drafts.get(key):held?.text||'';
  text.disabled=save.disabled=!pick.value||!held;
  said.textContent=held?.error?say(held.error):(held?.updated?t('Saved')+' · '+when(held.updated):pick.value&&!held?t('Loading…'):'');
  if(held?.error)said.className='rsr-note-said rss-error';
  if(pick.value&&!held&&!loadingNotes.has(noteKey)){
   loadingNotes.add(noteKey);
   action(async()=>{
    try{const r=await call('rss_note',{feed:item.feed,id:item.id,store:pick.value});notes.set(noteKey,{text:r.text||'',asset_id:r.asset_id||null,updated:r.updated||null});}
    catch(error){notes.set(noteKey,{text:'',asset_id:null,error:error.message});}
    finally{loadingNotes.delete(noteKey);}
    if(selected===key)renderArticles();
   })();
  }
  pick.onchange=()=>{prefs.store=pick.value;keepPrefs();renderArticles();};
  text.oninput=()=>{drafts.set(key,text.value);};
  // A translation draws this pane again part by part, so a Save that waits for one reads the note at its click.
  save.onclick=atClick(()=>[pick.value,text.value],([store,value])=>saveNote(item,key,store,value,notes.get(noteKey)||{}));
  row.append(save,said);
  return [pick,text,row];
 }
 async function saveNote(item,key,store,value,before){
  const r=await call('rss_save_note',{feed:item.feed,id:item.id,store,text:value,...(before.asset_id?{asset_id:before.asset_id}:{})});
  notes.set(store+'|'+key,{text:r.text||'',asset_id:r.asset_id||null,updated:r.updated||null});drafts.delete(key);
  note(()=>t(r.deleted?'Note removed':'Saved'));renderArticles();
  return r;
 }
 // The models and stores, asked once a story is open (Terminal data requests: they take a moment).
 function loadChoices(){
  choicesAsked=true;
  action(async()=>{
   try{llms=(await call('rss_llms')).llms||[];}catch(error){llms=[];note(()=>problem(error),true);}
   try{stores=(await call('rss_stores')).stores||[];}catch{stores=[];}
   if(!prefs.llm&&llms.length)prefs.llm=llms[0];
   renderArticles();
  })();
 }
 whenPick.onchange=()=>{prefs.when=whenPick.value;keepPrefs();renderArticles();};
 // The articles of the group or feed the filter picks, asked of Local RSS: an older group's articles may not be among
 // the newest of every feed.
 const picks=value=>value.startsWith('group:')?{group:value.slice(6)}:value?{feed:value}:{};
 let loadedFor='';
 async function loadArticles(){
  const choice=filter.value,result=await call('rss_articles',picks(choice));
  if(choice!==filter.value)return;  // the filter moved on; its own load follows
  const before=articles.length&&articles[0].feed+articles[0].id,after=result.items.length&&result.items[0].feed+result.items[0].id;
  if(choice!==loadedFor||before!==after||articles.length!==result.items.length){articles=result.items;loadedFor=choice;renderArticles();}
  loaded=true;note(()=>t('Updated')+' · '+articles.length+' '+t('articles'));
  queueTags();
 }
 const reloadArticles=action(loadArticles);
 filter.onchange=()=>{renderArticles();if(context.sourceMode!=='snapshot'){note(()=>t('Loading…'));reloadArticles();}};
 async function refreshNow(){
  note(()=>t('Loading…'));const result=await call('rss_refresh',picked()?{source:picked()}:{});await statuses();await loadArticles();
  const by=picked(),via=by?sources.find(s=>s.agentId===by)?.name||by:'';
  // Everything read within the last minute: the list is current, so say only that.
  if(!result.read&&!result.failed&&!result.waiting&&!result.error)return result;
  note(()=>t('Read')+' '+result.read+' '+t('feeds')+(result.failed?' · '+result.failed+' '+t('failed'):'')+(result.waiting?' · '+result.waiting+' '+t('waiting for the background reader'):'')+(via?' · '+t('through')+' '+via:'')+(result.error?' · '+say(result.error):''),Boolean(result.failed||result.error));
  return result;
 }
 refresh.onclick=action(refreshNow);
 // --- tabs and the source picker ---------------------------------------------------------------------------------------
 function show(which){tab=which;
  for(const [pane,node,id] of [[articlesPane,articlesTab,'articles'],[subsPane,subsTab,'subscriptions'],[browsePane,browseTab,'browse']]){
   pane.hidden=which!==id;node.setAttribute('aria-selected',String(which===id));node.className='rsr-tab'+(which===id?' rsr-active':'');}}
 articlesTab.onclick=()=>show('articles');
 subsTab.onclick=()=>show('subscriptions');
 browseTab.onclick=action(async()=>{show('browse');if(!listing)await loadDirectory();});
 function renderSources(){sourcePick.replaceChildren();
  for(const s of sources)sourcePick.append(option(placeName(s),s.agentId));
  if(sources.some(s=>s.agentId===source))sourcePick.value=source;}
 async function chooseSource(value){source=value;if(typeof bridge.setParameters==='function')await bridge.setParameters({source_agent:source});topicsListed=false;listing=null;directoryList.update([]);if(tab==='browse')await loadDirectory();}
 sourcePick.onchange=action(()=>chooseSource(sourcePick.value));
 // --- page values: the source picked, groups another panel asks to follow, an earlier copy's feeds -------------------
 async function pageValues(){
  const values=typeof bridge.parameters==='function'?(await bridge.parameters())?.values||{}:context.parameters||{};
  if(values.source_agent&&!source)source=values.source_agent;
  const asked=Array.isArray(values.follow)?values.follow:[];
  if(asked.length){
   const names=[];
   for(const entry of asked){try{await call('rss_follow',{id:entry.id,...(entry.source&&entry.source!==self?{source:entry.source}:{}),...(entry.name?{name:entry.name}:{})});names.push(entry.name||entry.id);}catch(error){note(()=>problem(error),true);}}
   await bridge.setParameters({follow:[]});
   if(names.length){note(()=>t('Now following')+' '+names.join(', '));await call('rss_refresh',{}).catch(()=>{});await loadArticles();if(listing)await loadDirectory();}
  }
  const earlier=Array.isArray(values.feeds)?values.feeds:[];
  if(earlier.length){
   const result=await call('rss_import',{feeds:earlier.slice(0,500).map(f=>({url:f.url,...(f.name?{name:f.name}:{}),...(f.group?{group:f.group}:{}),enabled:f.enabled!==false,
    ...(Object.hasOwn(f,'refresh_seconds')?{refresh_seconds:f.refresh_seconds}:{})}))});
   await bridge.setParameters({feeds:[],groups:[]});
   if(result.imported?.added)note(()=>t('Moved your earlier feeds into Local RSS')+' · '+result.imported.added+' '+t('feeds'));
  }
 }
 // --- waking ---------------------------------------------------------------------------------------------------------
 function schedule(){clearTimeout(timer);if(disposed)return;
  timer=setTimeout(async()=>{if(!busy){busy=true;try{await pageValues();await call('rss_subscriptions');await loadArticles();}catch(error){note(()=>problem(error),true);}finally{busy=false;}}schedule();},WAKE_MS);}
 let started=Promise.resolve();
 // --- snapshot mode: the saved snapshots the Snapshot menu lists, and View Content ------------------------------------
 let pickSnapshot=null,savedList=null,savedLoading=Promise.resolve(),savedProblem='';
 const snapshotLabel=row=>row.label||when(row.createdAt);
 async function openSnapshot(id){
  const saved=await during(()=>bridge.readSnapshot(id));if(disposed)return;const result=saved.results?.[REF]?.value;const data=result?.response||result;
  articles=data?.kind==='articles'?data.items:[];renderArticles();note(()=>t('Snapshot content · refresh is off.'));
 }
 // --- What an AI app may ask (release.py READER_ACTIONS) ----------------------------------------------------------------
 // Each action takes the steps a click takes, through the same functions and one action at a time, so Local RSS keeps the
 // subscriptions as it always does and the window shows the outcome. Feeds are named by their names or addresses, groups
 // and stories by their names and titles, RSS sources, AssetStorages and saved snapshots by the names the menus show.
 // translate takes a Plaza model only, at most TRANSLATE_POINTS an action by its price. Not offered: translating with
 // the person's own key or a model on this computer (keys are never offered to AI apps), Remove, Remove group and
 // Unfollow, Import OPML from a file (the text is enough), Open article (`show` answers with the address), and an empty
 // note (it removes the note).
 // Undo (the Terminal's, `undo` in an edit's answer): set_group, set_feed and a replaced note give their inverse, the
 // same action with what was there before; set_text_size too. Subscribing, following and importing give none: Local RSS
 // keeps them, and removing is not offered.
 const fail=text=>new Error(text),quoted=text=>'“'+text+'”';
 const same=(a,b)=>String(a??'').trim().toLowerCase()===String(b??'').trim().toLowerCase();
 const brief=(text,most)=>{const value=String(text??'');return value.length>most?value.slice(0,most-1)+'…':value;};
 // `where`: the action that lists the items by these names.
 function named(list,name,what,labels,where='describe'){
  const exact=list.filter(x=>labels(x).includes(name)),found=exact.length?exact:list.filter(x=>labels(x).some(label=>same(label,name)));
  if(!found.length)throw fail('There is no '+what+' named '+quoted(name)+'. '+where+' lists them.');
  if(found.length>1)throw fail('More than one '+what+' is named '+quoted(name)+'.');
  return found[0];
 }
 // The AssetStorages notes may go to, asked of the Terminal once (as a story's note pane asks).
 async function loadStores(){if(stores===null)await serial(async()=>{if(stores===null){try{stores=(await call('rss_stores')).stores||[];}catch{stores=[];}}});return stores;}
 // The models a story may be translated with, asked of the Terminal once (as an open story's Model menu asks); an AI
 // app is offered only the Plaza ones (source `site`), which cost points.
 async function loadModels(){
  if(llms===null)await serial(async()=>{if(llms===null){llms=(await call('rss_llms')).llms||[];if(!prefs.llm&&llms.length)prefs.llm=llms[0];renderArticles();}});
  return llms;
 }
 const plazaModels=()=>(llms||[]).filter(m=>m.source==='site');
 const modelFacts=m=>({name:m.name,by:m.by,...(typeof m.points==='number'?{points:m.points}:{}),picked:llmKey(m)===llmKey(prefs.llm)});
 const SORTS={date:'published',title:'title',feed:'feed'},SORTED={published:'date',title:'title',feed:'feed'};
 // A story's tags as the chips and their tooltips say them: the tag, the members it is about, who tagged it.
 const tagFacts=url=>(tagsByUrl.get(url)||[]).slice(0,40).map(entry=>({tag:entry.tag,
  about:[...new Set((entry.by||[]).flatMap(by=>(by.members||[]).map(m=>m.name+(m.code?' ('+m.code+')':''))))].slice(0,20),
  tagged_by:[...new Set((entry.by||[]).map(by=>by.analyst).filter(Boolean))]}));
 // The directory a page at a time, 20 groups to a page, as the list shows it (its filter box and sort applied).
 const DIRECTORY_PAGE=20;
 function directoryFacts(page=1){
  const shown=directoryList.shown(),pages=Math.max(1,Math.ceil(shown.length/DIRECTORY_PAGE)),at=Math.min(Math.max(1,page),pages);
  const from=listing?.source?(sources.find(s=>s.agentId===listing.source)?.name||(listing.source===self?'Local RSS':null)):null;
  const open=directoryList.selected();
  return {source:from,language:language.value,topic:topic.value,search:directoryList.state().filter,
   languages:Object.entries(LANGUAGES).map(([code,name])=>({code,name})),topics:(listing?.topics||[]).map(code=>({code,name:topicLabel(code)})),
   count:shown.length,page:at,pages,groups:shown.slice((at-1)*DIRECTORY_PAGE,at*DIRECTORY_PAGE).map(g=>({name:groupName(g),
    language:LANGUAGES[g.language]||g.language||'',topics:(g.topics||[]).map(topicLabel),feeds:(g.feeds||[]).length,followed:Boolean(heldGroup(g.id))})),
   open:open?groupName(open):null};
 }
 const directoryGroupFacts=g=>({name:groupName(g),language:LANGUAGES[g.language]||g.language||'',topics:(g.topics||[]).map(topicLabel),
  description:description(g),followed:Boolean(heldGroup(g.id)),feeds:(g.feeds||[]).map(f=>({name:f.name,url:f.url}))});
 const feedName=f=>f.name||f.status?.title||f.url;
 const groupNamed=name=>named(subs?.groups||[],name,'group',g=>[g.name]);
 const feedNamed=ref=>named(subs?.feeds||[],ref,'feed',f=>[f.url,f.name,f.status?.title].filter(Boolean));
 const storyNamed=title=>named(articlesList.shown(),title,'story in the list',a=>[a.title]);
 const feedFacts=f=>({name:feedName(f),url:f.url,on:!!f.enabled,frequency_seconds:f.refresh_seconds??null,
  ...(f.status?.status==='error'?{problem:say(f.status.error)}:{})});
 const groupFacts=g=>({name:g.name,followed:g.source==='directory',on:!!g.enabled,frequency_seconds:g.refresh_seconds??900,feeds:groupFeeds(g.key).map(feedFacts)});
 const storyFacts=a=>{const tags=(tagsByUrl.get(a.url)||[]).map(entry=>entry.tag);
  return {title:a.title,feed:a.feed_name,published_at:a.published_at||null,...(tags.length?{tags:tags.slice(0,12)}:{})};};
 function filterName(){const value=filter.value;if(!value)return '';
  if(value.startsWith('group:'))return (subs?.groups||[]).find(g=>g.key===value.slice(6))?.name||'';
  const f=(subs?.feeds||[]).find(x=>x.url===value);return f?feedName(f):value;}
 function listFacts(){const items=articlesList.shown(),open=items.find(a=>a.feed+a.id===selected),sort=articlesList.state().sort;
  return {tab,filter:filterName(),search:articlesList.state().filter,when:prefs.when||'',
   ...(sort?{sort:SORTED[sort.key]||sort.key,descending:!!sort.descending}:{}),
   count:items.length,stories:items.slice(0,20).map(storyFacts),open:open?storyFacts(open):null};}
 // The story open (or `item`), as the reader shows it: its original, or the translation kept for it when that is shown.
 function openFacts(item){
  const key=item.feed+item.id,translation=translated.get(key+'|'+prefs.language),inTranslation=Boolean(translation&&showing.get(key));
  const text=inTranslation?translation.parts.filter(part=>part!=null).join('\n\n'):texts.get(key)||item.summary||'';
  return {...storyFacts(item),url:item.url||null,showing:inTranslation?'translation':'original',
   ...(inTranslation?{translated_title:translation.title||item.title,translated_with:translation.model||null,...(translating.has(key+'|'+prefs.language)?{translating:true}:{})}:{}),
   ...(translation&&!inTranslation?{translation_kept:true}:{}),tags:tagFacts(item.url),text:brief(text,1500)};
 }
 // Your groups as the Subscriptions tab lists them (its filter box applied), and the one open beside them.
 function subscriptionFacts(){const shown=groupsList.shown(),open=groupsList.selected();
  return {search:groupsList.state().filter,shown:shown.slice(0,40).map(g=>g.name),open:open?groupFacts(open):null};}
 function live(){if(context.sourceMode==='snapshot')throw fail('This view shows a snapshot; switch it to live content first.');}
 async function ready(){live();await started;if(!subs)throw fail('Local RSS has not answered yet; try again in a moment.');}
 // A group's new name typed and not yet taken (Rename) would be drawn over.
 function notRenaming(){for(const [field,group] of renames)if(field.value.trim()!==group.name)throw fail(quoted(group.name)+' is being edited in the window.');}
 const actions={
  async describe(){
   await started;
   const snapshot=context.sourceMode==='snapshot';
   if(snapshot)await savedLoading;else if(subs){await loadStores();try{await loadModels();}catch{}}
   const picks=sources.find(s=>s.agentId===source),sizes=prefs.sizes||{};
   return {source:picks?picks.name:null,
    ...(snapshot?{snapshot:true,snapshots:(savedList||[]).slice(0,50).map(row=>({name:snapshotLabel(row),saved_at:row.createdAt||null})),
     ...(savedProblem?{problem:say(savedProblem)}:{})}
     :{sources:sources.map(s=>({name:s.name,on_this_computer:!!s.local,picked:s.agentId===source})),
      stores:(stores||[]).map(s=>({name:s.name,on_this_computer:!!s.local,picked_for_notes:s.agentId===prefs.store})),
      models:plazaModels().map(modelFacts),translate_to:prefs.language}),
    text_sizes:{list:sizes.list??1,story:sizes.story??1,note:sizes.note??1},
    groups:(subs?.groups||[]).map(groupFacts),...listFacts()};
  },
  async show({tab:which,filter:pick,search:words,when:span,sort:by,descending,article,original,group_search:groupWords,group}){
   await ready();
   // A group's new name typed and not yet taken would be lost when another group opens (or the filter hides it).
   if(group!==undefined||groupWords!==undefined)notRenaming();
   if(which==='browse')await serial(async()=>{show('browse');if(!listing)await loadDirectory();});
   else if(which==='subscriptions')show('subscriptions');
   else if(which==='articles')show('articles');
   if(pick!==undefined){
    let value='';
    if(pick!==''){const group=(subs.groups||[]).find(g=>same(g.name,pick));value=group?'group:'+group.key:feedNamed(pick).url;}
    filter.value=value;renderArticles();note(()=>t('Loading…'));await serial(loadArticles);
   }
   // As the Date menu does.
   if(span!==undefined&&span!==(prefs.when||'')){prefs.when=span;whenPick.value=span;keepPrefs();renderArticles();}
   if(words!==undefined)articlesList.setFilter(words);
   // As the Sort menu does: a date sort starts newest first.
   if(by!==undefined||descending!==undefined){const now=articlesList.state().sort||{key:'published',descending:true},key=by!==undefined?SORTS[by]:now.key;
    articlesList.setSort(key,descending!==undefined?descending:key!==now.key?key==='published':now.descending);}
   let story=null;
   if(article!==undefined){
    if(tab!=='articles')show('articles');
    const item=storyNamed(article),key=item.feed+item.id;
    articlesList.select(key);selected=key;
    if(!texts.has(key)){const r=await call('rss_article',{feed:item.feed,id:item.id});texts.set(key,r.article.content||r.article.summary||'');if(selected===key)renderArticles();}
    story=item;
   }
   // Show original and Show translation: only a translation this window already keeps (translate makes one).
   if(original!==undefined){
    const item=story||articlesList.selected();if(!item)throw fail('No story is open; name one with article.');
    const key=item.feed+item.id;
    if(!original&&!translated.has(key+'|'+prefs.language))throw fail('No translation of '+quoted(item.title)+' is kept in this window; translate makes one.');
    if(showing.get(key)!==!original){showing.set(key,!original);renderArticles();}
    story=item;
   }
   // Your groups: their filter box, and one opened beside them.
   if(groupWords!==undefined)groupsList.setFilter(groupWords);
   if(group!==undefined){
    const found=groupNamed(group);if(tab!=='subscriptions')show('subscriptions');
    if(!groupsList.shown().some(g=>g.key===found.key))groupsList.setFilter('');
    groupsList.select(found.key);
   }
   return {...listFacts(),...(story?{open:openFacts(story)}:{}),
    ...(tab==='subscriptions'||groupWords!==undefined||group!==undefined?{subscriptions:subscriptionFacts()}:{}),
    ...(tab==='browse'?{directory:directoryFacts(1)}:{})};
  },
  async browse({language:code,topic:word,search:words,group,page=1}){
   await ready();
   await serial(async()=>{
    show('browse');
    if(!listing)await loadDirectory();
    let again=false;
    // As the language and topic menus do: the directory is asked again for them.
    if(code!==undefined&&code!==language.value){if(code&&!LANGUAGES[code])throw fail('Choose a language from '+Object.keys(LANGUAGES).join(', ')+'.');language.value=code;again=true;}
    if(word!==undefined){
     const wanted=String(word).trim(),value=!wanted?'':(listing?.topics||[]).find(x=>same(x,wanted)||same(topicLabel(x),wanted));
     if(value===undefined)throw fail('There is no topic '+quoted(wanted)+'. browse lists them.');
     if(value!==topic.value){if(value&&![...topic.options].some(o=>o.value===value))topic.append(option(topicLabel(value),value));topic.value=value;again=true;}
    }
    if(again)await loadDirectory();
   });
   if(words!==undefined)directoryList.setFilter(words);
   let opened=null;
   if(group!==undefined){
    const found=named(listing?.groups||[],group,'feed group',g=>[g.name?.en,g.name?.['zh-Hant']].filter(Boolean),'browse');
    if(!directoryList.shown().some(g=>g.id===found.id))directoryList.setFilter('');
    directoryList.select(found.id);opened=directoryGroupFacts(found);
   }
   return {directory:directoryFacts(page),...(opened?{group:opened}:{})};
  },
  async add_feed({url:address,name:label,group,frequency_seconds}){
   await ready();
   const added=await serial(()=>addFeed({url:address.trim(),name:(label||'').trim(),group:(group||'').trim(),refresh_seconds:frequency_seconds??null}));
   if(!added)throw fail('Local RSS did not add the feed.');
   const kept=(subs?.groups||[]).find(g=>g.key===added.group);
   return {feed:feedFacts(added),group:kept?.name||null};
  },
  async follow_group({group,source:by}){
   await ready();
   let from=picked();
   if(by!==undefined){const chosen=named(sources,by,'RSS source',s=>[s.name]);from=chosen.agentId!==self?chosen.agentId:undefined;}
   return serial(async()=>{
    const found=await call('rss_directory',from?{source:from}:{});
    const wanted=named(found.groups||[],group,'feed group',g=>[g.name?.en,g.name?.['zh-Hant'],g.id].filter(Boolean),'browse');
    const added=await followGroup(wanted,from);
    return {group:groupName(wanted),following:true,...(added?{}:{already:true}),feeds:(wanted.feeds||[]).map(f=>f.name)};
   });
  },
  async set_group({group,on,frequency_seconds,name:renamed}){
   await ready();notRenaming();
   const found=groupNamed(group);
   // Undo: set_group again on the group by its name now, with what it had before for each setting changed.
   const earlier={...(on!==undefined?{on:!!found.enabled}:{}),...(frequency_seconds!==undefined?{frequency_seconds:found.refresh_seconds??900}:{})},oldName=found.name;
   return serial(async()=>{
    if(on!==undefined)await call('rss_set_group',{key:found.key,enabled:on});
    if(frequency_seconds!==undefined)await call('rss_set_group',{key:found.key,refresh_seconds:frequency_seconds});
    if(renamed!==undefined&&renamed.trim()!==found.name)await call('rss_set_group',{key:found.key,name:renamed.trim()});
    const now=(subs?.groups||[]).find(g=>g.key===found.key),name=(now||found).name;
    const back={...earlier,...(name!==oldName?{name:oldName}:{})};
    return {group:groupFacts(now||found),...(Object.keys(back).length?{undo:{action:'set_group',input:{group:name,...back}}}:{})};
   });
  },
  async set_feed({feed,on,frequency_seconds}){
   await ready();notRenaming();
   const found=feedNamed(feed);
   // Undo: set_feed again on the feed by its address, with what it had before (null: its group's default).
   const back={...(on!==undefined?{on:!!found.enabled}:{}),...(frequency_seconds!==undefined?{frequency_seconds:found.refresh_seconds??null}:{})};
   return serial(async()=>{
    if(on!==undefined)await call('rss_update_feed',{url:found.url,enabled:on});
    if(frequency_seconds!==undefined)await call('rss_update_feed',{url:found.url,refresh_seconds:frequency_seconds});
    return {feed:feedFacts((subs?.feeds||[]).find(f=>f.url===found.url)||found),
     ...(Object.keys(back).length?{undo:{action:'set_feed',input:{feed:found.url,...back}}}:{})};
   });
  },
  async import_opml({opml}){
   await ready();notRenaming();
   const c=await serial(()=>importOPML(opml));
   return {added:c.added||0,already_listed:c.listed||0,over_the_limit:c.over||0};
  },
  async choose_source({source:by}){
   await ready();
   const chosen=named(sources,by,'RSS source',s=>[s.name]);
   // Undo: choose_source again with the source saved before, while the menu lists it by that one name; with none saved
   // before (the view then reads through Local RSS), or one no longer listed, the window's earlier parameter values.
   let saved='';try{saved=(typeof bridge.parameters==='function'?(await bridge.parameters())?.values:context.parameters)?.source_agent||'';}catch{}
   const earlier=saved&&sources.find(s=>s.agentId===saved),label=String(earlier?.name||'');
   const undo=label&&label.length<=120&&sources.filter(s=>s.name===label).length===1?{action:'choose_source',input:{source:label}}:'parameters';
   sourcePick.value=chosen.agentId;
   await serial(()=>chooseSource(chosen.agentId));
   return {source:chosen.name,undo};
  },
  async refresh(){
   await ready();
   const result=await serial(refreshNow);
   return {read:result?.read||0,failed:result?.failed||0,waiting:result?.waiting||0,articles:articles.length,...(result?.error?{problem:say(result.error)}:{})};
  },
  async save_note({article,text:value,store:by}){
   await ready();
   if(!String(value).trim())throw fail('Write the note; an empty note would remove it.');
   const item=storyNamed(article),key=item.feed+item.id,editing=()=>drafts.has(key);
   if(editing())throw fail('The note on '+quoted(item.title)+' is being edited in the window.');
   await loadStores();
   const chosen=by!==undefined?named(stores,by,'AssetStorage',s=>[s.name]):stores.find(s=>s.agentId===prefs.store);
   if(!chosen)throw fail('No AssetStorage is picked for notes; name one with store.');
   if(prefs.store!==chosen.agentId){prefs.store=chosen.agentId;keepPrefs();}
   if(tab!=='articles')show('articles');
   articlesList.select(key);selected=key;
   return serial(async()=>{
    // As the note panel does: the note kept on the story, then Save note.
    const before=await call('rss_note',{feed:item.feed,id:item.id,store:chosen.agentId});
    if(editing())throw fail('The note on '+quoted(item.title)+' is being edited in the window.');
    const r=await saveNote(item,key,chosen.agentId,value,{asset_id:before.asset_id||null});
    // Undo: save_note again with the note kept before, in the same AssetStorage. A first note has none: an empty note,
    // which would remove it, is not offered.
    const earlier=String(before.text||''),title=String(item.title||''),storeName=String(chosen.name||'');
    const undo=earlier.trim()&&earlier.length<=20000&&title&&title.length<=500?{action:'save_note',input:{article:title,text:earlier,
     ...(storeName&&storeName.length<=120&&stores.filter(s=>s.name===storeName).length===1?{store:storeName}:{})}}:null;
    return {article:item.title,store:chosen.name,saved:!r.deleted,replaced:Boolean(before.text),...(undo?{undo}:{})};
   });
  },
  async translate({article,language:code,model:by}){
   const began=Date.now();
   await ready();
   if(code!==undefined&&!LANGUAGES[code])throw fail('Choose a language from '+Object.keys(LANGUAGES).join(', ')+'.');
   const item=article!==undefined?storyNamed(article):articlesList.selected();
   if(!item)throw fail('No story is open; name one with article.');
   await loadModels();
   const plaza=plazaModels();
   if(!plaza.length)throw fail('No Plaza model is listed to translate with'+(llms.length?'; your own key and models on this computer are used only in the window.':'.'));
   const chosen=by!==undefined?named(plaza,by,'Plaza model',m=>[m.name,m.model]):plaza.find(m=>llmKey(m)===llmKey(prefs.llm))||plaza[0];
   const language=code||prefs.language,key=item.feed+item.id,slot=key+'|'+language;
   if(translating.has(slot))throw fail(quoted(item.title)+' is being translated in the window.');
   // Only the viewer agrees to send stories to an outside AI provider: the window asks them, on the story, and an AI app
   // is told so; nothing is sent.
   if(consentKit.needed(chosen.source,chosen.provider,prefs.consents)){
    if(tab!=='articles')show('articles');
    articlesList.select(key);selected=key;
    askConsent(key,chosen,{item,chosen,language});
    throw fail('Agree to send this story to '+consentKit.providerName(chosen.provider)+' first: the person answers that in the window, and nothing was sent.');
   }
   // As the Model and Translate to menus and Translate do: the choices are kept, and the story opens on its translation,
   // which fills in part by part. Parts this window or Local RSS already keeps cost nothing.
   prefs.llm=chosen;prefs.language=language;keepPrefs();
   if(tab!=='articles')show('articles');
   articlesList.select(key);selected=key;showing.set(key,true);translating.add(slot);note(()=>t('Translating…'));renderArticles();
   const price=typeof chosen.points==='number'?chosen.points:null;
   let spent=0,paid=0;
   try{
    for(let part=0;;part++){
     const held=translated.get(slot);
     if(held&&part>=held.total)break;
     if(held?.parts[part]!=null)continue;
     // Within TRANSLATE_POINTS: what the parts so far cost and the most the next one usually may (one paid part when the
     // model lists no price), and in time for the answer.
     if(paid&&(price===null||spent+price>TRANSLATE_POINTS||Date.now()-began>TRANSLATE_MS))break;
     const result=await serial(()=>translateOne(item,key,chosen,language,part));
     if(!result.kept){paid++;spent+=typeof result.points==='number'?result.points:price||0;}
     if(selected===key)renderArticles();
    }
   }finally{translating.delete(slot);if(selected===key)renderArticles();}
   const held=translated.get(slot),parts=held.parts.filter(text=>text!=null),more=parts.length<held.total;
   note(()=>t('Translated with')+' '+held.model+(more?' · '+parts.length+'/'+held.total:''));
   return {article:item.title,language,model:chosen.name,title:held.title||item.title,text:brief(parts.join('\n\n'),20000),
    parts:held.total,translated:parts.length,...(more?{more:true}:{}),...(price!==null?{points:spent}:{})};
  },
  async read_note({article,store:by}){
   await ready();
   const item=storyNamed(article),key=item.feed+item.id;
   await loadStores();
   const chosen=by!==undefined?named(stores,by,'AssetStorage',s=>[s.name]):stores.find(s=>s.agentId===prefs.store);
   if(!chosen)throw fail('No AssetStorage is picked for notes; name one with store.');
   // As the note pane reads it; the pane shows it too when this story's note in that AssetStorage is open.
   const r=await serial(()=>call('rss_note',{feed:item.feed,id:item.id,store:chosen.agentId}));
   notes.set(chosen.agentId+'|'+key,{text:r.text||'',asset_id:r.asset_id||null,updated:r.updated||null});
   if(selected===key&&prefs.store===chosen.agentId)renderArticles();
   return {article:item.title,store:chosen.name,text:String(r.text||''),saved_at:r.updated||null,...(drafts.has(key)?{being_typed:true}:{})};
  },
  async set_text_size({pane,size}){
   await started;
   if(!SCALES.includes(size))throw fail('Choose a size from '+SCALES.join(', ')+'.');
   const before=(prefs.sizes||{})[pane]??1;
   // As A− and A+ do: the size is kept as this viewer's choice, and the buttons show how far it can go.
   prefs.sizes={...(prefs.sizes||{}),[pane]:size};keepPrefs();applyLayout();
   listSizes.replaceChildren(sizeButtons('list'));if(pane!=='list'&&articlesList.selected())articlesList.redraw();
   return {pane,size,...(before!==size&&SCALES.includes(before)?{undo:{action:'set_text_size',input:{pane,size:before}}}:{})};
  },
  async view_snapshot({snapshot}){
   if(context.sourceMode!=='snapshot')throw fail('This view shows live content; a saved snapshot is shown in snapshot mode.');
   await savedLoading;
   const row=named(savedList||[],snapshot,'saved snapshot',r=>[snapshotLabel(r),r.createdAt].filter(Boolean));
   if(pickSnapshot)pickSnapshot.value=row.id;
   await openSnapshot(row.id);
   return {snapshot:snapshotLabel(row),...listFacts()};
  },
 };
 // An older Terminal's view host has no `actions`; the view works as before.
 try{for(const [name,run] of Object.entries(actions)){const fn=(...asked)=>during(()=>run(...asked));bridge.actions?.handle?.(name,fn);}}catch{}
 // --- drawn again in another language --------------------------------------------------------------------------------------
 const lists={articles:articlesList,groups:groupsList,directory:directoryList};
 const TABS={articles:'articles',subscriptions:'groups',browse:'directory'};
 // Each tab's panes with their scroll places: a hidden pane has none, so each tab shows for a moment (nothing is painted).
 const eachPane=take=>{const at=tab;for(const [which,name] of Object.entries(TABS)){show(which);const {rows,detail,secondary}=lists[name].panes;take(name,[rows,detail,secondary].filter(Boolean));}show(at);};
 const view={
  /** A change, a read, a translation or an AI app's action under way, which drawing the page again would cut off. */
  busy:()=>busy||asking>0||translating.size>0,
  /** Takes the page away; answers what it held, for the page that takes its place. */
  dispose(){
   const typed=renames.find(([field,group])=>field.value!==group.name),scroll={};
   eachPane((name,panes)=>{scroll[name]=panes.map(pane=>pane.scrollTop);});
   const data={subs,self,sources,source,articles,loadedFor,listing,topicsListed,texts,prefs,llms,stores,choicesAsked,consentAsk,translated,showing,notes,drafts,tagsByUrl,tagsAskedAt,
    savedList,savedProblem,renaming:typed?{key:typed[1].key,text:typed[0].value}:null};
   const was={data,loaded,noted,tab,scroll,help:!helpPanel.hidden,filter:filter.value,language:language.value,topic:topic.value,snapshot:pickSnapshot?.value||'',
    feed:[url,name,groupField,every].map(field=>field.value),opml:transfer.hidden?null:{exported:opmlText.hasAttribute('readonly'),text:opmlText.value},
    lists:Object.fromEntries(Object.entries(lists).map(([key,list])=>[key,list.state()]))};
   disposed=true;clearTimeout(timer);for(const list of Object.values(lists))list.dispose();
   return was;
  }};
 function resume(){
  resuming=true;
  ({subs,self,sources,source,articles,loadedFor,listing,topicsListed,texts,prefs,llms,stores,choicesAsked,consentAsk,translated,showing,notes,drafts,tagsByUrl,tagsAskedAt,savedList,savedProblem,renaming}=held.data);
  helpPanel.hidden=!held.help;[url,name,groupField,every].forEach((field,at)=>{field.value=held.feed[at];});
  if(held.opml){(held.opml.exported?exporting:importing)();if(!held.opml.exported)opmlText.value=held.opml.text;}
  whenPick.value=prefs.when||'';applyLayout();listSizes.replaceChildren(sizeButtons('list'));
  renderSources();renderFilter();filter.value=held.filter;renderArticles();
  if(subs)renderMine();renaming=null;
  language.value=held.language;if(listing){listTopics(held.topic);renderDirectory();}
  show(held.tab);if(held.noted)note(held.noted.value,held.noted.error);resuming=false;
  // Once the lists have their widths back, which they take a moment later.
  Promise.resolve().then(()=>{if(!disposed)eachPane((name,panes)=>panes.forEach((pane,at)=>{pane.scrollTop=held.scroll[name][at]||0;}));});
 }
 if(context.sourceMode==='snapshot'){
  refresh.hidden=true;subsTab.hidden=true;browseTab.hidden=true;sourcePick.hidden=true;pickSnapshot=el('select');const viewContent=btn('View Content');pickSnapshot.setAttribute('aria-label',t('Snapshot'));bar.append(pickSnapshot,viewContent);viewContent.disabled=true;
  const listSaved=()=>{for(const row of savedList)pickSnapshot.append(option(snapshotLabel(row),row.id));viewContent.disabled=!pickSnapshot.options.length;};
  viewContent.onclick=async()=>{try{await openSnapshot(pickSnapshot.value);}catch(error){note(()=>problem(error),true);}};
  show('articles');
  if(held){resume();listSaved();pickSnapshot.value=held.snapshot;return view;}
  savedLoading=during(async()=>bridge.snapshots()).then(value=>{if(disposed)return;savedList=value?.snapshots||[];listSaved();if(viewContent.disabled)note(()=>t('No saved snapshots.'));})
   .catch(error=>{savedList=[];savedProblem=error.message;note(()=>problem(error),true);});
  renderArticles();return view;
 }
 show('articles');
 if(held)resume();
 if(held?.loaded){loaded=true;schedule();return view;}
 started=Promise.resolve().then(action(async()=>{
  note(()=>t('Loading…'));
  const stopWaiting=articlesList.wait();
  await savedPrefs.open();showPrefs();
  // The list's waiting seconds stay until the first articles arrive (or an error says why).
  void stopWaiting;
  await call('rss_subscriptions');
  await pageValues();
  try{sources=(await call('rss_sources')).sources||[];}catch(error){sources=[];}
  if(!sources.some(s=>s.agentId===self)&&self)sources.unshift({agentId:self,name:'Local RSS',local:true,self:true});
  if(!source||!sources.some(s=>s.agentId===source))source=self;
  renderSources();
  await loadArticles();
 })).catch(error=>{note(()=>problem(error),true);articlesList.note(problem(error),true);});
 return view;
}
/** The page, following the Terminal's theme at once, and its language as soon as nothing under way or being typed would be
 * cut off: it is then drawn again in it. Answers how to take it away. */
function open(root,bridge){
 let context={...(bridge.context||{})},view=mount(root,bridge,context),timer=null,typed=null;
 const theme=()=>{root.dataset.theme=context.theme||'light';};
 // A field typed in, until its value is committed (Enter) or the person leaves it (blur: text put back as it was gives no change).
 const typing=()=>{try{return !!typed&&typed.isConnected;}catch{return false;}};
 const onChange=()=>{const was=typed;typed=null;try{was?.removeEventListener?.('blur',onChange);}catch{}};
 const onInput=event=>{if(typed===event.target)return;onChange();typed=event.target;typed?.addEventListener?.('blur',onChange);};
 const follow=()=>{
  timer=null;if(chinese(context)===zh)return;
  if(typing()||view.busy()){timer=setTimeout(follow,1000);return;}
  view=mount(root,bridge,context,view.dispose());
 };
 const onContext=event=>{context={...context,...(event.detail||{})};theme();if(timer===null)follow();};
 theme();root.addEventListener('input',onInput);root.addEventListener('change',onChange);document.addEventListener('phemacast:context',onContext);
 return ()=>{clearTimeout(timer);root.removeEventListener('input',onInput);root.removeEventListener('change',onChange);
  document.removeEventListener('phemacast:context',onContext);view.dispose();};
}
globalThis.RSSReader=Object.freeze({mount:open});
const bridge=globalThis.phemacastAgentView;
if(bridge&&typeof document!=='undefined'){const root=document.querySelector('#rss-viewer');if(root)globalThis.disposeRSSReader=open(root,bridge);}
})();
