/* Retis MAS Manager view. It runs in the Terminal's confined frame and reaches the manager on this computer
 * only through the Phema's one composition reference (bridge.invoke). The manager keeps no Terminal data. */
(()=>{
const REFERENCE='mas-manager';
const STATES={not_installed:'Not installed',installing:'Installing',stopped:'Stopped',starting:'Starting',running:'Running',
 needs_data:'Needs data',needs_server:'Needs its server',unhealthy:'Unhealthy',restarting:'Restarting',waiting:'Waiting',
 needs_settings:'Needs settings'};
// What a row says while a start, stop, restart, removal or roll back it asked for is under way.
const OPERATIONS={start:'Starting…',stop:'Stopping…',restart:'Restarting…',remove:'Removing…',rollback:'Rolling back…'};
// The manager's own reasons beside a state, in the viewer's language. A reason a component gives is shown as it is.
// Only the app hands over what the bundled Terminal needs (its key): after a restart of this computer it waits for it.
const REASONS={'waiting for handover':'Starts when you open Retis Terminal','needs settings':'Choose its settings to start it','port closed':'Not answering','keeps crashing':'Keeps crashing','not ready':'Not ready','loading':'Loading',
 'health check answered in an unknown format':'Its health check answered in an unknown format'};
// Components the viewer depends on while this page is open: an update asks before restarting them.
const ASK_BEFORE_RESTART=new Set(['terminal']);
// An answer without a result: thrown in English, as every error is, and worded where it shows.
const NO_RESULT='The manager returned no result.';
// A status read that waits this long counts as the manager not answering: the Terminal's channel
// may hold a call to a stopped manager for minutes before it gives up.
const NO_ANSWER_MS=8000;
const HELP=['Choose a Retis component on the left to see it on the right: install it, update it, start or stop it, or read its log.',
 'Local devices: approve each device that asks to pair if its code matches, or revoke it later. A paired device uses all of each component you share; starting, stopping, logs and settings stay on this computer.',
 'Share through Plaza: choose the components your paired devices may use.',
 'Plaza: name this computer, check the sites it links to, then switch on the components your other devices, and people you let use it there, may use.',
 'Devices on Plaza: allow or block each device that uses this computer through Plaza, and how many devices may.',
 'Updates install beside the current version; Roll back returns to the previous one.',
 'Large data never comes with a component: a component that says Needs data offers its own download.',
 'A component works in your Terminal as soon as it runs: no sign-in or pairing.',
 'Remove keeps the component\'s data unless you untick Keep data.'];
// Each tab's ⓘ: how a device connects to what that tab offers (Alvin, 2026-12-02).
// The coding consultants, which talk with those on the owner's other computers through the Computers view: Local
// Coding Consultant, and the two it replaces while they're still installed (plan coding-consultant-environments.md, D3).
const CONSULTANTS=new Set(['local-coding-consultant','local-claude-consultant','local-codex-consultant']);
const TAB_GUIDES={
 components:{title:'Components',lines:[
  'Components run on this computer. Install one, then start it.',
  'This computer\'s Retis Terminal finds each running component by itself and uses it at once: no sign-in, pairing or Plaza.',
  'If the Terminal doesn\'t list one yet, choose Discover under This device in its Settings.',
  'Other devices use them through Local devices or Share through Plaza.']},
 devices:{title:'Local devices',lines:[
  'For a phone, tablet or another computer on this network.',
  'Switch on Share with paired devices.',
  'On that device, open Retis Terminal\'s Settings, find this computer under Local computers and choose Pair. Name the device there: without a name it can\'t pair.',
  'Check that both screens show the same code, then approve the device here.',
  'In Share through Plaza, switch on Share for each component it may use. A paired device uses all of each shared component; starting, stopping, logs, settings and installs stay on this computer.',
  'Away from this network, a paired device still reaches this computer through Plaza while this computer is linked to one.',
  'Computers: pair this computer with your other computers\' Managers, on this network or through a Plaza both are linked to, then approve the code on the other computer. Coding consultants shared with paired devices there can then talk with this computer\'s.']},
 sharing:{title:'Share through Plaza',lines:[
  'For your own devices anywhere, and people you let use this computer on a Plaza.',
  'Name this computer: its components show as LLM@name everywhere.',
  'Check each Plaza to link to. If it asks, approve the link on that Plaza.',
  'Choose a component on the left and switch on Share on Plaza.',
  'Retis Terminal signed in to that Plaza with your account, on any device, then lists it with the agents and in pickers.',
  'Share is for paired devices; Share on Plaza is for your Terminals on that Plaza.',
  'Devices on Plaza lists each device that has asked to use this computer through Plaza: allow it or block it.',
  'Calls come through Plaza\'s Pipeline, so keep this computer on.']}};
const MESSAGES={
 'Computers':'電腦','Filter computers':'篩選電腦','Not paired':'未配對','Waiting for approval there':'等待對方核准',
 'Paired with this computer':'已與這台電腦配對','Denied there':'對方已拒絕','Removed there':'對方已移除','Unknown':'不明',
 'No other Retis MAS Manager on this network or through Plaza. Open Retis MAS Manager on your other computer, on the same network or linked to the same Plaza under your account.':
  '這個網路上或經由 Plaza 都沒有其他 Retis MAS 管理員。請在你的另一台電腦上開啟 Retis MAS 管理員，在同一個網路上，或以你的帳號連結到同一個 Plaza。',
 'No computers match.':'沒有符合的電腦。','On this network':'在這個網路上','Not now':'目前不在','Pair':'配對','Pair again':'重新配對','Forget':'忘記',
 'Reached':'連線方式','Through Plaza':'經由 Plaza',
 'On {0}, open Retis MAS Manager, Local devices, and approve this computer if it shows the same code.':
  '在 {0} 上開啟 Retis MAS 管理員的「本地裝置」，顯示相同的配對碼時核准這台電腦。',
 'Coding consultants {0} shares with paired devices can talk with this computer\'s.':'{0} 分享給已配對裝置的程式顧問，可以和這台電腦的程式顧問對話。',
 '{0} no longer lets this computer in. Pair again to ask once more.':'{0} 已不再讓這台電腦連線。重新配對即可再次要求。',
 'Forget {0}? Its coding consultants can\'t talk with this computer\'s until you pair again.':'要忘記 {0} 嗎？重新配對前，它的程式顧問無法和這台電腦的對話。',
 'Approved there; confirm here':'對方已核准，請在這裡確認','Confirm':'確認','Its pin':'對方的憑證指紋','This computer\'s pin':'這台電腦的憑證指紋',
 'On {0}, open Retis MAS Manager, Local devices, and approve this computer if it shows the same code and pin. Then confirm here.':
  '在 {0} 上開啟 Retis MAS 管理員的「本地裝置」，顯示相同的配對碼和憑證指紋時核准這台電腦，再回到這裡確認。',
 '{0} approved this computer. Confirm only if its page showed the same code and pin; until then nothing goes there.':
  '{0} 已核准這台電腦。只有在對方頁面顯示相同的配對碼和憑證指紋時才確認；確認前不會傳送任何內容過去。',
 'Approve only if the code and pin match the ones that computer shows.':'只有在配對碼和憑證指紋與那台電腦顯示的相同時才核准。',
 'Your other computers\' Managers, on this network or through Plaza. Paired, their coding consultants and this computer\'s can talk.':
  '你其他電腦的管理員，在這個網路上或經由 Plaza。配對後，它們的程式顧問可以和這台電腦的程式顧問對話。',
 'Computers: pair this computer with your other computers\' Managers, on this network or through a Plaza both are linked to, then approve the code on the other computer. Coding consultants shared with paired devices there can then talk with this computer\'s.':
  '電腦：將這台電腦與你其他電腦的管理員配對（在同一網路上，或經由兩台都連結的 Plaza），再到另一台電腦上核准配對碼。那台電腦分享給已配對裝置的程式顧問，就能和這台電腦的程式顧問對話。',
 'Refresh':'重新整理','Check for updates':'檢查更新','How to use':'使用說明','This computer':'這台電腦',
 'Component':'元件','Version':'版本','Status':'狀態','Actions':'操作','State':'目前狀態',
 'Memory':'記憶體','On disk':'磁碟用量','Data':'資料','Platform':'平台','Pairing request':'配對要求','Can use':'可使用',
 'Code':'配對碼','Updates at next start':'下次啟動時更新',
 'Not installed':'未安裝','Installing':'安裝中','Stopped':'已停止','Starting':'啟動中','Running':'執行中','Needs data':'還要下載資料','Needs its server':'找不到所需的伺服器',
 'Unhealthy':'異常','Restarting':'重新啟動中','Waiting':'等待中','Starts when you open Retis Terminal':'開啟 Retis Terminal 時啟動',
 'Starting…':'啟動中…','Stopping…':'停止中…','Restarting…':'重新啟動中…','Removing…':'移除中…','Rolling back…':'換回前一版中…',
 'Loading':'載入中','Not answering':'沒有回應','Keeps crashing':'一再當機','Not ready':'尚未就緒','Attempt {0}':'第 {0} 次嘗試',
 'Health check failed':'健康檢查失敗','Its health check answered in an unknown format':'健康檢查的回應格式無法辨識',
 'Component updates come with new versions of this app.':'元件更新隨本 App 的新版本提供。',
 'Install':'安裝','Update':'更新','Start':'啟動','Stop':'停止','Restart':'重新啟動','Roll back':'換回前一版','Logs':'記錄','Remove':'移除',
 'Update to {0}':'更新至 {0}','Not offered for this computer':'此電腦無可用版本',
 'Accept and install':'同意並安裝','Accept and update':'同意並更新','Accept these terms first:':'請先同意以下條款：','Cancel':'取消',
 'Licences':'授權條款','and {0} more':'以及另外 {0} 個','Third-party notices':'第三方授權聲明','No notices.':'沒有授權聲明。',
 'Install downloads these from the Python Package Index (PyPI):':'安裝時會從 Python 套件索引（PyPI）下載以下程式庫：',
 'Restart now':'立即重新啟動','At next start':'下次啟動時','Restart {0} now to finish the update?':'立即重新啟動 {0} 以完成更新？',
 'Remove {0}?':'移除 {0}？','Roll {0} back to {1}?':'要將 {0} 換回前一版 {1} 嗎？','Keep data':'保留資料','Close':'關閉','Recent events':'最近事件','No events in the last 3 days.':'最近 3 天沒有事件。',
 'Parts list {0} · checked {1}':'元件清單 {0} · 檢查於 {1}','Updates not checked yet.':'尚未檢查更新。',
 'These are the licences of the open-source libraries {0} uses, as their authors published them (in English).':
  '以下是 {0} 使用的開源程式庫授權條款，依作者發布的原文（英文）列出。',
 'Updates at next start: {0}':'下次啟動時更新：{0}','{0} failed: {1}':'{0} 失敗：{1}',
 'The manager returned no result.':'管理員沒有回應。','Pending':'待處理','Retis MAS Manager':'Retis MAS 管理員',
 // Closing a popup with changes not saved asks first (#820), and a list of projects shows each one's folder where its
 // name alone doesn't tell them apart.
 'Close without saving?':'不儲存就關閉嗎？','Your changes are lost.':'您所做的變更將會遺失。','Discard changes':'放棄變更',
 'Keep editing':'繼續編輯','Folder':'資料夾',
 // A component's latest error: a short line in the viewer's language, the log's own line behind Details (#916).
 '{0} logged an error at {1}':'{0} 在 {1} 記下一個錯誤','{0} logged an error':'{0} 記下一個錯誤','Details':'詳細',
 'Hide details':'隱藏詳細',
 // Wording asked for in #1183 and #1185: the data a component still downloads after it installs, a data download's
 // progress in the viewer's language, the version Roll back returns to, and what its data folder holds.
 'After it installs, Download data fetches: {0}':'安裝後，還要按「下載資料」下載：{0}',
 'Downloading {0} · {1} s':'下載中：{0} · {1} 秒','Downloading {0} · {1} s · {2} so far':'下載中：{0} · {1} 秒 · 已下載 {2}',
 'Roll back to {0}':'換回 {0}','Settings and data':'設定與資料',
 // What an install or update does now, and for how long (#730, #904); a program starting is checked (#730).
 'Downloading {0}%':'下載中 {0}%','Downloading…':'下載中…','Preparing its files…':'準備檔案中…',
 'Installing its libraries…':'安裝所需程式庫中…','Waiting for another task…':'等待其他工作完成…','Installing…':'安裝中…',
 '{0} s':'{0} 秒','Checking…':'檢查中…',
 // When the manager doesn't answer (#1067): the components below are as it last gave them, and wait.
 'Retis MAS Manager is not answering. The list below is from {0}; its buttons wait until it answers.':
  'Retis MAS 管理員沒有回應。下方清單是 {0} 的資料；按鈕要等管理員回應後才能使用。',
 'Asking it again… {0} s':'再次詢問中… {0} 秒',
 // The Terminal's own words when it can't reach the manager (local_resources.py MANAGER_NOT_ANSWERING).
 'Retis MAS Manager is not answering on this computer. Try again in a few minutes; if it still does not answer, restart the computer.':
  '這台電腦上的 Retis MAS 管理員沒有回應。請過幾分鐘再試；如果仍然沒有回應，請重新啟動電腦。',
 // Why another computer couldn't be paired (computers.py, agent.py).
 "That computer didn't answer in time.":'那台電腦沒有及時回應，請稍後再試。',
 "Couldn't reach that computer. Check this computer's network and try again in a moment.":'連不到那台電腦。請檢查這台電腦的網路，稍後再試。',
 // What the Terminal's composition channel says when a call failed on the way (composition-channel.mjs failures).
 'The source failed before returning a verified result.':'管理員在回覆前就失敗了，請稍後再試。',
 'The source timed out. Check its result before retrying.':'管理員回覆逾時。請先確認結果再重試。',
 'The source is unavailable.':'管理員目前無法使用。',
 'Problem report':'問題回報','Report saved on this computer: {0}':'回報已存於這台電腦：{0}','Download data':'下載資料','Download {0}':'下載 {0}',
 'Stop download':'停止下載','Download finished':'下載完成','Download failed':'下載失敗',
 'CPU {0}% · memory {1}':'CPU {0}% · 記憶體 {1}','{0} on disk':'磁碟用量 {0}','{0} on disk ({1} data)':'磁碟用量 {0}（資料 {1}）','Data download':'資料下載','Free disk: {0}':'可用磁碟：{0}',
 '{0} keeps crashing.':'{0} 一再當機。','{0} has been unhealthy for a while.':'{0} 已異常一段時間。',
 '{0} could not download its data.':'{0} 無法下載資料。',
 'Choose a Retis component on the left to see it on the right: install it, update it, start or stop it, or read its log.':'在左側選擇 Retis 元件，右側即顯示它：可安裝、更新、啟動、停止或查看記錄。',
 'Updates install beside the current version; Roll back returns to the previous one.':'更新會安裝在目前版本旁；「復原」可回到上一版。',
 'Large data never comes with a component: a component that says Needs data offers its own download.':'大型資料不隨元件安裝；顯示「需要資料」的元件會提供自己的下載。',
 'A component works in your Terminal as soon as it runs: no sign-in or pairing.':'元件一執行，終端即可使用，無需登入或配對。',
 'Remove keeps the component\'s data unless you untick Keep data.':'移除時會保留元件資料，除非取消勾選「保留資料」。'};
// Paired devices (the Devices tab, on this computer only) and a paired device's own view of this page.
Object.assign(MESSAGES,{'Coding agents':'程式代理','Off':'關閉','On':'開啟','Default':'預設',
 'Running {0}':'執行中 {0}','Resource usage':'資源用量','Updates':'更新','More':'更多',
 'Open this Phema with parameters.':'請以參數模式開啟此 Phema。','Components':'元件','Devices':'裝置','Share with paired devices':'與配對裝置分享',
 'Local devices: approve each device that asks to pair if its code matches, or revoke it later. A paired device uses all of each component you share; starting, stopping, logs and settings stay on this computer.':
  '本地裝置：要求配對的裝置代碼相符時予以核准，之後也可撤銷。配對裝置可使用你分享的每個元件的全部功能；啟動、停止、記錄與設定只能在這台電腦上操作。',
 'Share through Plaza: choose the components your paired devices may use.':
  '經由 Plaza 分享：選擇配對裝置可使用的元件。',
 'Not sharing.':'未分享。','Devices on this network can ask to pair: {0}':'這個網路上的裝置可要求配對：{0}','No network to share on.':'沒有可分享的網路。',
 'Port {0} is busy.':'連接埠 {0} 已被使用。',
 'Windows may ask whether Retis Terminal may use private networks. Allow it: paired devices reach this computer over this network, and nothing else listens there.':
  'Windows 可能會詢問是否允許 Retis Terminal 使用私人網路。請允許：配對裝置經由這個網路連到這台電腦，其他程式都不在網路上接收連線。','Waiting for approval':'等待核准','Approve only if this code matches the one on the device.':'只有在代碼與裝置上顯示的相同時才核准。',
 'Waiting for the device…':'等待裝置…','Approve':'核准','Deny':'拒絕','Paired devices':'已配對裝置','Revoke':'撤銷','Revoke {0}?':'撤銷 {0}？',
 'Last seen {0}':'最後連線 {0}','Never connected':'尚未連線','Role':'角色','Viewer':'檢視者','Operator':'操作者','Admin':'管理者',
 'Member':'成員','Role before':'先前的角色',
 'Shared components':'分享的元件','Share':'分享','Permission':'權限',
 'No devices yet. On the device, open Retis Terminal and choose this computer to pair.':'尚無裝置。在裝置上開啟 Retis Terminal 並選擇這台電腦配對。',
 'Waiting for the manager… {0} s':'等待管理員… {0} 秒','Paired computer':'配對的電腦',
 'Set · type a new one to replace it':'已設定 · 輸入新值以取代','Not set':'未設定'});
// This computer on a Plaza (plaza_link.py).
Object.assign(MESSAGES,{'Plaza: name this computer, check the sites it links to, then switch on the components your other devices, and people you let use it there, may use.':
  'Plaza：為這台電腦命名、勾選要連結的站台，再開啟要分享的元件，供你的其他裝置及你在站台上允許使用的人使用。',
 'Plaza':'Plaza','Computer name':'電腦名稱','Your other devices and the sites show this computer by this name.':'你的其他裝置與站台以此名稱顯示這台電腦。',
 'Give a name of at most 40 characters.':'名稱最多 40 個字元。',
 'Linked':'已連結','Not linked':'未連結','This window\'s Plaza':'此視窗的 Plaza','Authorized':'已授權','Leave':'離開',
 'Leave {0}? This computer\'s approval there is forgotten.':'離開 {0}？這台電腦在該站台的核准會被清除。','Try again':'重試',
 'Other site address':'其他站台網址','Link':'連結','Choose the Plaza to leave.':'請選擇要離開的 Plaza。',
 'This computer is not linked to that Plaza.':'這台電腦未連結該 Plaza。','This computer links to at most {0} Plazas.':'這台電腦最多連結 {0} 個 Plaza。',
 'Give the site\'s address, such as https://<site>.':'請輸入站台網址，例如 https://<站台>。',
 'Can\'t find {0}. Check the site\'s address.':'找不到 {0}，請檢查站台網址。','{0}\'s certificate couldn\'t be checked.':'無法驗證 {0} 的憑證。',
 '{0} didn\'t answer. Check the address, or try again later.':'{0} 沒有回應，請檢查網址或稍後再試。',
 'Waiting for the site\'s Pipeline…':'等待站台的 Pipeline…','Approve this computer at {0}.':'請在 {0} 核准這台電腦。',
 'Waiting for the site owner to approve this computer.':'等待站台擁有者核准這台電腦。','Connecting to {0}…':'正在連線至 {0}…',
 'Registering with the site has not worked yet: it refused with status {0}: {1}':'尚未在站台註冊成功：站台拒絕（狀態 {0}）：{1}',
 'Registering with the site has not worked yet: {0}':'尚未在站台註冊成功：{0}','Renewing the site session failed: {0}':'更新站台工作階段失敗：{0}',
 'Open':'開啟',
 'Connect to share the components you switch on with your other devices and the people you let use them.':
  '連線後，你開啟的元件可供你的其他裝置及你允許使用的人使用。',
 'Share on Plaza':'在 Plaza 分享','On Plaza':'在 Plaza 上','Not on Plaza.':'未在 Plaza 分享。','Its own agents: {0}':'它自己的代理：{0}','Agents on Plaza':'Plaza 上的代理','Read':'讀取','Write':'寫入','No agent uses it through Plaza.':'沒有代理透過 Plaza 使用它。','Agent name':'代理名稱','Find':'尋找','Let it use {0}':'讓它使用 {0}','Plaza agent':'Plaza 代理','Finding… {0} s':'尋找中… {0} 秒','Loading… {0} s':'載入中… {0} 秒','No agent on Plaza matches.':'Plaza 上沒有相符的代理。','Type at least two letters of its name.':'請輸入名稱至少兩個字。','Found agents':'找到的代理','An agent you let in also asks under Devices on Plaza at its first call: allow it there.':'你讓它使用的代理第一次呼叫時，也會出現在「Plaza 上的裝置」等你允許。',
 'Your own Terminals can use it through Plaza; other accounts once you let them there.':
  '你自己的終端可透過 Plaza 使用；其他帳號需你在 Plaza 上允許。','On Plaza':'Plaza'});
// Devices on Plaza (Share through Plaza): the devices that use this computer through Plaza, which Plaza allows
// (docs/spec/pipeline-access.md).
Object.assign(MESSAGES,{'Devices on Plaza: allow or block each device that uses this computer through Plaza, and how many devices may.':
  'Plaza 上的裝置：允許或封鎖經由 Plaza 使用這台電腦的每個裝置，以及最多幾個裝置。',
 'Devices on Plaza lists each device that has asked to use this computer through Plaza: allow it or block it.':
  '「Plaza 上的裝置」列出每個要求經由 Plaza 使用這台電腦的裝置：允許或封鎖它。',
 'Devices on Plaza':'Plaza 上的裝置','{0} waiting':'{0} 個等待中','Access':'存取','Waiting for you':'等待你核准','Blocked':'已封鎖',
 'All':'全部','Allowed':'已允許','Last used':'最後使用','Asked':'要求時間',
 'Unnamed device':'未命名裝置','No device has used this computer through Plaza yet.':'尚無裝置經由 Plaza 使用這台電腦。',
 'Link this computer to a Plaza first: the devices that use it through Plaza show here.':'請先將這台電腦連結到 Plaza，經由 Plaza 使用它的裝置會顯示在這裡。',
 'Seats: {0} of {1} used':'席位：已用 {0} / {1}','Limit':'上限','Your account: {0} of {1} seats across your agents':'你的帳號：所有代理共用，已用 {0} / {1} 個席位',
 'Computer':'電腦','Account':'帳號','Your own device':'你自己的裝置','Yes':'是','Times':'時間','Allowed on':'允許時間','Not used yet':'尚未使用','Request ends':'要求到期',
 'Seat frees':'席位釋出','Allow':'允許','Block':'封鎖','Remove {0}? It asks again at its next call.':'移除 {0}？它下次呼叫時會再次要求。',
 'Your own device waits only when no seat is free: remove a device or raise the limit.':'你自己的裝置只有在沒有空席位時才會等待：請移除一個裝置或提高上限。',
 'Choose a limit from 0 to {0} devices.':'請選擇 0 到 {0} 個裝置的上限。',
 'No free seat on {0}: its limit is {1}. Remove a device or raise the limit.':'沒有空席位：{0} 最多允許 {1} 個裝置。請移除一個裝置或提高上限。',
 'Every seat your account allows ({0}) is used. Remove a device from one of your agents first.':'你的帳號允許的 {0} 個席位都已使用。請先從你的某個代理移除一個裝置。',
 'Your agents\' limits would add up to {0}, more than your account allows ({1}).':'你的代理上限加總將達 {0} 個裝置；你的帳號只允許 {1} 個。',
 'The site\'s own agents keep no device list.':'站台自己的代理不需要裝置清單。','That agent is not one you manage.':'那不是你管理的代理。',
 'This computer is not connected to that site.':'這台電腦未連線到該站台。','No such device on this agent.':'此代理沒有這個裝置。'});
// The open version (devices.py; Alvin, 2026-12-06).
Object.assign(MESSAGES,{
 'Every paired device uses all of it. Starting, stopping, logs and settings stay on this computer.':'每個配對裝置都可使用它的全部功能。啟動、停止、記錄與設定只能在這台電腦上操作。',
 'Show devices':'查看裝置','OK':'確定',
 'Paired devices no longer have roles. Each one now uses all of every component you share, and starting, stopping, logs and settings happen only on this computer.':
  '配對裝置不再有角色。每個裝置現在都可使用你分享的每個元件的全部功能；啟動、停止、記錄與設定只能在這台電腦上操作。'});
// The lists (phemacast's list-detail kit): their filters, sorts and the chosen item's details.
Object.assign(MESSAGES,{'Local devices':'本地裝置','Share through Plaza':'經由 Plaza 分享','Filter components':'篩選元件','Filter devices':'篩選裝置','No components.':'尚無元件。',
 'No components match.':'沒有符合的元件。','No devices match.':'沒有符合的裝置。','Device':'裝置','Waiting first':'等待核准優先',
 'Last seen':'最後連線','Shared':'已分享','Not shared':'未分享','Shared first':'已分享優先','Can use: {0}':'可使用：{0}',', ':'、',
 'No component is shared.':'尚未分享任何元件。',
 'Paired devices can\'t use it.':'配對的裝置無法使用。','Retis MAS Manager':'Retis MAS 管理員'});
// A paired device's details, and the owner's own name for it (devices.py: an iPhone tells only "localhost").
// This MAS Manager's own name, beside this computer's in the page's bar.
// Each labelled, with this MAS Manager's own version beside them (Alvin, 2026-12-15: "Label plus
// version"): a name such as a release's read as an old version.
Object.assign(MESSAGES,{'Set name':'設定名稱','MAS Manager name':'MAS 管理員名稱','MAS Manager name: {0}':'MAS 管理員名稱：{0}',
 'Version {0}':'版本 {0}','MAS Manager version {0}':'MAS 管理員版本 {0}','The version of this MAS Manager':'這個 MAS 管理員的版本',
 'Name this MAS Manager, so this computer\'s Terminals tell it from another MAS Manager here.':'為這個 MAS 管理員命名，讓這台電腦的 Terminal 能與這裡的其他 MAS 管理員區分。'});
Object.assign(MESSAGES,{'Rename':'重新命名','Rename {0}':'重新命名 {0}','Name':'名稱','Name it gave':'裝置提供的名稱',
 'Model':'型號','System':'系統','App version':'App 版本','Connection':'連線','Paired':'配對時間','Paired first':'最早配對優先',
 'Connected through':'連線方式','This network':'這個網路','Pipeline, through Plaza':'Pipeline，經由 Plaza','Address':'位址','Alert pushes':'警示推播','On, from this device':'開啟（由此裝置設定）','Off':'關閉',
 'Not seen for {0} days':'{0} 天未連線','Not seen for {0} days. Revoke it if this device is no longer used.':'已 {0} 天未連線。如果不再使用這台裝置，可以撤銷。',
 'A name you will recognise, such as Kitchen iPad.':'取一個認得出的名稱，例如「客廳 iPad」。','Give a name.':'請輸入名稱。'});
// A component's settings (its parts list declares them; their names and notes come in the viewer's language).
Object.assign(MESSAGES,{'Settings':'設定','Save':'儲存','Save and restart':'儲存並重新啟動','One per line':'每行一個',
 'Settings saved':'設定已儲存','{0} restarts with the new settings.':'{0} 已用新設定重新啟動。',
 'Found · {0} models':'已找到 · {0} 個模型','Found · no model ready':'已找到 · 尚無可用模型','Asks for a key':'需要金鑰',
 'Answers, but not as a model server':'有回應，但不是模型伺服器','Not running':'未執行','Found: choose…':'從已找到的選擇…','Usage':'用量'});
// Required settings, folders chosen in a browser and menus listed from this computer (Alvin, 2026-12-14: "it must
// prompt user about mandatory parameters before started, also browse the folder no manual input. also all text fields
// which can be selected").
Object.assign(MESSAGES,{'Needs settings':'需要設定','Choose its settings to start it':'選好設定後即可啟動','Save and start':'儲存並啟動',
 'Solve now?':'要現在處理嗎？','Solve now':'現在處理','Later':'稍後',
 'Ask again':'再請一次','Solving… {0} s':'處理中… {0} 秒','Done':'已處理','Solve now: {0}.':'現在處理會：{0}。',
 'All sites':'所有網站','Used before':'用過的網站','Filter by site':'依網站篩選','Other site…':'其他網站…','Site address':'網站位址','Connect':'連線',
 'None for {0}.':'{0} 沒有任何項目。','{0} is linked already.':'{0} 已經連結。',
 'Linked. Press Refresh to list what it offers.':'已連結。按「重新整理」列出它提供的項目。',
 'Give the site\'s address.':'請輸入網站位址。',
 'Add':'新增','Other':'其他','Choose the {0} first.':'請先選擇{0}。','They are listed while it runs.':'執行時才會列出。','None yet.':'目前沒有。','Filter':'篩選','New entry':'新項目','Not listed now':'目前未列出','Reading…':'讀取中…','None yet: Add one.':'尚無，請新增。','Nothing matches.':'沒有符合的項目。','At most {0}':'最多 {0} 個',
 'Required':'必填','Choose…':'選擇…','Change…':'變更…','Clear':'清除','Not chosen':'尚未選擇','Its own folder':'使用它自己的資料夾',
 'Choose a folder':'選擇資料夾','Use this folder':'使用這個資料夾','Back':'返回','Up':'上一層','Filter folders':'篩選資料夾',
 'No folders here.':'這裡沒有資料夾。','No folders match.':'沒有相符的資料夾。','Project':'專案','Opening… {0} s':'開啟中… {0} 秒',
 'Only the first {0} folders are listed: filter to find another.':'只列出前 {0} 個資料夾：請用篩選找其他資料夾。',
 'Choose {0} before {1} starts.':'{1} 啟動前請先選好：{0}。','Choose {0} first.':'請先選擇{0}。','Nothing to choose here yet.':'目前沒有可選的項目。',
 'Reading this computer… {0} s':'讀取這台電腦中… {0} 秒','Places':'位置','Default':'預設',
 // Hidden folders (Alvin, 2026-12-15: "Add a show-hidden box").
 'Show hidden folders':'顯示隱藏資料夾'});
// Both ways, and files between the owner's computers (Alvin, 2026-12-15: "Build, both ways preset, and make file transfer
// allowed").
Object.assign(MESSAGES,{'Pair both ways':'雙向配對','Allow it to send files here':'允許它傳送檔案到這裡',
 'This computer then pairs with {0} too, and {0} approves it by itself once you confirm there.':'這台電腦也會與 {0} 配對；你在那邊確認後，{0} 會自動核准。',
 'This computer asked {0} to pair both ways: it is approved by itself.':'這台電腦已請 {0} 雙向配對：會自動核准。',
 'Files':'檔案','Both ways':'雙向','Yes':'是','No':'否','Takes files from it':'接收它傳來的檔案','Kept in':'存放於',
'No AssetStorage runs here: install Local AssetStorage to take files.':'這裡沒有執行中的 AssetStorage：請安裝 Local AssetStorage 才能接收檔案。',
 'Pairing back failed: {0}':'反向配對失敗：{0}','Try again':'重試','Send a file':'傳送檔案','Choose a file':'選擇檔案','Send':'傳送',
 'No files or folders here.':'這裡沒有檔案或資料夾。','Takes files from this computer':'接收這台電腦傳來的檔案',
 'Sending {0}: {1} of {2}':'傳送 {0} 中：{1} / {2}','Sending {0}…':'傳送 {0} 中…','Sent {0}, kept in {1} on {2}':'已傳送 {0}，存放於 {2} 的 {1}',
 'Sending {0} failed: {1}':'傳送 {0} 失敗：{1}','{0} does not take files from this computer. Its owner can allow it there.':'{0} 不接收這台電腦的檔案；請在那台電腦上允許。',
 '{0} chose both ways: confirming also lets it in here.':'{0} 選擇了雙向：確認後它也能連到這台電腦。',
 'Files of up to 50 MB go into the AssetStorage {0}\'s owner chose there.':'50 MB 以內的檔案會存入 {0} 的擁有者在那邊選擇的 AssetStorage。'});
// What happened, as Recent events lists it (prompits.components state events, and the manager's own jobs). A kind not
// listed here is shown as it is.
const EVENTS={installed:'Installed',activated:'Version made current',adopted:'Already running: taken over',started:'Started',
 stopped:'Stopped',exited:'Exited',crashed:'Crashed',crash_loop:'Keeps crashing',start_failed:'Could not start',waiting:'Waiting for Retis Terminal',
 updated:'Updated',rolled_back:'Rolled back',removed:'Removed',settings_changed:'Settings changed',parts_list_accepted:'Parts list accepted',
 install_started:'Install started',install_done:'Install finished',install_failed:'Install failed',
 update_started:'Update started',update_done:'Update finished',update_failed:'Update failed',
 data_download_started:'Data download started',data_downloaded:'Data downloaded',data_download_failed:'Data download failed',
 report_written:'Problem report saved',included_refused:'The copy in the app was not used',tick_failed:'A routine check failed',
};
Object.assign(MESSAGES,{'Installed':'已安裝','Version made current':'已切換為此版本','Already running: taken over':'已在執行，改由管理員管理',
 'Started':'已啟動','Exited':'已結束','Crashed':'當機','Could not start':'無法啟動','Waiting for Retis Terminal':'等待 Retis Terminal',
 'Updated':'已更新','Rolled back':'已復原','Removed':'已移除','Settings changed':'設定已變更','Parts list accepted':'已接受元件清單',
 'Install started':'開始安裝','Install finished':'安裝完成','Install failed':'安裝失敗',
 'Update started':'開始更新','Update finished':'更新完成','Update failed':'更新失敗',
 'Data download started':'開始下載資料','Data downloaded':'資料已下載','Data download failed':'資料下載失敗',
 'Problem report saved':'已儲存問題回報','The copy in the app was not used':'未使用 App 內附的版本','A routine check failed':'例行檢查失敗',
});
// Why the manager refused settings (prompits.components.settings): it names the field by its id; the page names it as
// the form does and says the rest in the viewer's language.
const REFUSALS=[[/^at most (\d+) entries$/,'at most {0} entries'],[/^must be on or off$/,'must be on or off'],
 [/^must be a number$/,'must be a number'],[/^must be a whole number$/,'must be a whole number'],
 [/^must be from (\S+) to (\S+)$/,'must be from {0} to {1}'],[/^choose one of the offered values$/,'choose one of the offered values'],
 [/^must be text$/,'must be text'],[/^must be 1 to (\d+) characters$/,'must be 1 to {0} characters'],
 [/^(.+) is not allowed here$/,'{0} is not allowed here'],
 // A folder setting whose folder isn't on this computer (prompits.components.manager `_check_fields`, #915).
 [/^that folder is not on this computer$/,'that folder is not on this computer']];
Object.assign(MESSAGES,{'{0}: {1}':'{0}：{1}','at most {0} entries':'最多 {0} 項','must be on or off':'只能是開或關',
 'must be a number':'必須是數字','must be a whole number':'必須是整數','must be from {0} to {1}':'必須介於 {0} 到 {1}',
 'choose one of the offered values':'請從提供的選項中選擇','must be text':'必須是文字','must be 1 to {0} characters':'必須是 1 到 {0} 個字元',
 '{0} is not allowed here':'不接受 {0}','Unknown settings: {0}':'不明的設定：{0}','{0} has no settings.':'{0} 沒有設定。',
 'that folder is not on this computer':'這台電腦上找不到這個資料夾'});
// Why linking to a site failed (plaza_link.py plain_error), naming the site: said in the viewer's language.
const PLAZA_WORDS=[[/^Can't find (.+)\. Check the site's address\.$/,"Can't find {0}. Check the site's address."],
 [/^(.+)'s certificate couldn't be checked\.$/,"{0}'s certificate couldn't be checked."],
 [/^(.+) didn't answer\. Check the address, or try again later\.$/,"{0} didn't answer. Check the address, or try again later."],
 [/^This computer links to at most (\d+) Plazas\.$/,'This computer links to at most {0} Plazas.'],
 // Why a link still connecting hasn't registered (plaza_link.py _run): Plaza's refusal keeps its status and its own reason.
 [/^Registering with the site has not worked yet: registration failed with status (\d+): (.+)$/s,
  'Registering with the site has not worked yet: it refused with status {0}: {1}'],
 [/^Registering with the site has not worked yet: (.+)$/s,'Registering with the site has not worked yet: {0}'],
 [/^Renewing the site session failed: (.+)$/s,'Renewing the site session failed: {0}'],
 // Plaza's answers about the devices on Plaza (prompits/core/pipeline_access.py), said to the owner. Plaza says
 // "1 device" since 2026-12-08 and "1 devices" before; the owner's words carry no count noun, so neither reads wrong.
 [/^(.+) has no free seat: its owner allows (\d+) devices?\. Its owner can remove a device or raise the limit\.$/s,
  'No free seat on {0}: its limit is {1}. Remove a device or raise the limit.'],
 [/^.+'s owner has used every seat the account allows \((\d+)\)\..*$/s,'Every seat your account allows ({0}) is used. Remove a device from one of your agents first.'],
 [/^Your agents' limits would add up to (\d+) devices?; your account allows (\d+)\.$/,'Your agents\' limits would add up to {0}, more than your account allows ({1}).'],
 [/^Choose a limit from 0 to (\d+) devices\.$/,'Choose a limit from 0 to {0} devices.']];
Object.assign(MESSAGES,{'How to connect: {0}':'如何連線：{0}',
 'Components run on this computer. Install one, then start it.':'元件在這台電腦上執行。先安裝，再啟動。',
 'This computer\'s Retis Terminal finds each running component by itself and uses it at once: no sign-in, pairing or Plaza.':'這台電腦的 Retis Terminal 會自動找到執行中的元件並立即使用，不需登入、配對或 Plaza。',
 'If the Terminal doesn\'t list one yet, choose Discover under This device in its Settings.':'若 Terminal 還沒列出，請在它的「設定」中「這台設備」下選擇「探索」。',
 'Other devices use them through Local devices or Share through Plaza.':'其他裝置可透過「本地裝置」或「經由 Plaza 分享」使用。',
 'For a phone, tablet or another computer on this network.':'適用於這個網路上的手機、平板或其他電腦。',
 'Switch on Share with paired devices.':'開啟「與配對裝置分享」。',
 'On that device, open Retis Terminal\'s Settings, find this computer under Local computers and choose Pair. Name the device there: without a name it can\'t pair.':'在該裝置上開啟 Retis Terminal 的「設定」，在「本地電腦」找到這台電腦並選擇「配對」。在那裡為裝置命名，未命名就無法配對。',
 'Check that both screens show the same code, then approve the device here.':'確認兩邊畫面顯示相同代碼，再於此處核准該裝置。',
 'In Share through Plaza, switch on Share for each component it may use. A paired device uses all of each shared component; starting, stopping, logs, settings and installs stay on this computer.':
  '在「經由 Plaza 分享」為它可使用的每個元件開啟「分享」。配對裝置可使用每個分享元件的全部功能；啟動、停止、記錄、設定與安裝只能在這台電腦上操作。',
 'Away from this network, a paired device still reaches this computer through Plaza while this computer is linked to one.':'離開這個網路時，只要這台電腦已連結 Plaza，配對裝置仍可經由 Plaza 連到這台電腦。',
 'For your own devices anywhere, and people you let use this computer on a Plaza.':'供你在任何地方的裝置，以及你在 Plaza 上允許使用這台電腦的人使用。',
 'Name this computer: its components show as LLM@name everywhere.':'為這台電腦命名：各處會以「LLM@名稱」顯示它的元件。',
 'Check each Plaza to link to. If it asks, approve the link on that Plaza.':'勾選要連結的 Plaza。若 Plaza 要求，請在該 Plaza 上核准連結。',
 'Choose a component on the left and switch on Share on Plaza.':'在左側選擇元件，開啟「在 Plaza 分享」。',
 'Retis Terminal signed in to that Plaza with your account, on any device, then lists it with the agents and in pickers.':'在任何裝置上以你的帳號登入該 Plaza 的 Retis Terminal，就會在代理清單與選單中列出它。',
 'Share is for paired devices; Share on Plaza is for your Terminals on that Plaza.':'「分享」供配對裝置使用；「在 Plaza 分享」供登入該 Plaza 的 Terminal 使用。',
 'Calls come through Plaza\'s Pipeline, so keep this computer on.':'呼叫經由 Plaza 的 Pipeline 傳來，請讓這台電腦保持開機。'});
function language(locale){return /^zh(-|_)?(hant|tw|hk|mo)?/i.test(String(locale||''))?'zh-Hant':'en';}
function translate(lang,key,...values){
 let text=lang==='zh-Hant'&&MESSAGES[key]||key;
 values.forEach((value,index)=>{text=text.split('{'+index+'}').join(String(value));});
 return text;
}
/** The buttons a row offers, in order, for its state. */
function actions(row){
 const list=[];
 const licences=(row.notices||[]).length?['licences']:[];
 if(row.state==='not_installed'){if(row.available_here&&!busy(row))list.push('install');return [...list,...licences];}
 if(row.state==='installing'||busy(row))return list;
 // A component the app bundles (the Terminal) updates with the app: run it, never remove or replace it here.
 if(row.bundled){
  if(row.state==='stopped')list.push('start');
  // Only the app can start a waiting Terminal: it hands over the key.
  else if(row.state!=='waiting')list.push('stop','restart');
  list.push('logs');return list;
 }
 if(row.update&&row.available_here)list.push('update');
 // A component whose required settings are still empty offers them first; Start opens them too.
 if(row.state==='needs_settings')list.push('settings',row.process&&row.process.waiting?'stop':'start');
 if(['stopped'].includes(row.state))list.push('start');
 if(row.state==='waiting')list.push('stop');
 if(['running','starting','needs_data','needs_server','unhealthy','restarting'].includes(row.state))list.push('stop','restart');
 if(row.state==='unhealthy'&&row.process&&row.process.crash_loop)list.push('start');
 if(row.previous)list.push('rollback');
 // What the user may change for it (Local LLM's servers, AssetStorage's limits): only a component that declares some.
 if((row.settings||[]).length)list.push('settings');
 list.push('logs','remove',...licences);
 return [...new Set(list)];
}
function busy(row){return !!(row.job&&row.job.state==='running');}
/** What a running install or update does now, from its job's step and, while it fetches its files, the row's progress;
 * '' when the job says nothing more (#730, #904). */
function jobStep(row,t){
 const job=row.job||{},progress=row.state==='installing'&&row.progress||{};
 if(job.step==='waiting')return t('Waiting for another task…');
 if(job.step==='install')return t('Installing…');
 if(job.step==='start')return t('Starting…');
 if(progress.step==='download')return progress.total?t('Downloading {0}%',Math.floor(progress.received*100/progress.total)):t('Downloading…');
 if(progress.step==='libraries')return t('Installing its libraries…');
 if(progress.step)return t('Preparing its files…');
 return t('Pending');
}
// On a paired device (its status carries `device`), a row offers only what the Manager allows it there: nothing that
// manages the component (devices.py).
const ACTION_OPERATIONS={install:'mas_install',update:'mas_update',start:'mas_start',stop:'mas_stop',restart:'mas_restart',
 rollback:'mas_rollback',logs:'mas_logs',remove:'mas_remove',settings:'mas_settings',licences:'mas_notices',
 download:'mas_download_data',stop_download:'mas_stop_download'};
function allowedFor(device,id,kind){
 if(!device)return true;
 const operation=ACTION_OPERATIONS[kind];
 if(operation==='mas_notices')return true;
 return false;
}
// The actions the manager runs as a background job on a row (its status then says Install · Pending or Update · Pending).
const JOB_KINDS=new Set(['install','update']);
/** A row's state and job as the manager's status gives them: a pressed Install or Update waits for this to change. */
function jobMark(row){const job=row&&row.job||{};return JSON.stringify([row&&row.state,job.kind,job.state,job.started_at]);}
/** How soon to ask again: quickly while something is changing. */
function nextRefresh(rows){
 return rows.some(row=>busy(row)||row.operation||downloading(row)||['installing','starting','restarting'].includes(row.state))?3000:30000;
}
/** The terms a row still needs accepted: those not accepted before at their version. */
function unaccepted(row){return (row.terms||[]).filter(term=>!term.accepted);}
/** What the row says beside its state, or '' when the state says it all (a program starting has no port open yet). */
function reason(row,t){
 const text=String(row.reason||'');
 if(!text||(row.state==='starting'&&text==='port closed'))return '';
 // Starting, a health check that hasn't answered yet is checked again, not failed (#730).
 if(row.state==='starting'&&text.startsWith('health check'))return t('Checking…');
 const attempt=/^attempt (\d+)$/.exec(text);
 if(attempt)return t('Attempt {0}',attempt[1]);
 if(text.startsWith('health check failed'))return t('Health check failed');
 return REASONS[text]?t(REASONS[text]):text;
}
/** A refused settings save in the viewer's language, the field named as the form names it; anything else as it came. */
function refusal(message,row,t){
 const text=String(message||''),fields=new Map((row&&row.settings||[]).map(field=>[field.id,field.group?field.group.name+' · '+field.name:field.name]));
 const unknown=/^Unknown settings: (.+)$/.exec(text);if(unknown)return t('Unknown settings: {0}',unknown[1]);
 if(row&&text===row.id+' has no settings.')return t('{0} has no settings.',row.name||row.id);
 const named=/^([a-z][a-z0-9_]*): (.+)$/.exec(text);
 if(!named||!fields.has(named[1]))return text;
 for(const [pattern,key] of REFUSALS){const found=pattern.exec(named[2]);if(found)return t('{0}: {1}',fields.get(named[1])||named[1],t(key,...found.slice(1)));}
 return t('{0}: {1}',fields.get(named[1])||named[1],named[2]);
}
function downloading(row){return !!(row.data_job&&row.data_job.state==='running');}
/** The data sets a row may download now: those its parts list gives a download for, once it is installed. */
function downloads(row){
 if(row.state==='not_installed'||row.state==='installing'||downloading(row))return [];
 return (row.data||[]).filter(item=>Array.isArray(item.command)&&item.command.length);
}
function bytes(value){
 if(value==null)return '—';
 const units=['B','KB','MB','GB','TB'];let n=Number(value),i=0;
 while(n>=1024&&i<units.length-1){n/=1024;i++;}
 return (i?n.toFixed(n<10?1:0):String(n))+' '+units[i];
}
/* Each row action is an icon, with its name as the button's text for screen readers and as its hover text. */
const ICONS={
 install:[['path',{d:'M12 3v12M7 10l5 5 5-5M4 17v3h16v-3'}]],
 update:[['circle',{cx:'12',cy:'12',r:'8.5'}],['path',{d:'M12 16.5v-9M8 11l4-4 4 4'}]],
 start:[['path',{d:'M8 5.5v13l10.5-6.5z',fill:'currentColor'}]],
 stop:[['rect',{x:'6.5',y:'6.5',width:'11',height:'11',rx:'1.5',fill:'currentColor'}]],
 restart:[['path',{d:'M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4.5H15'}]],
 rollback:[['path',{d:'M9 14 4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11'}]],
 // A gear (Alvin, 2026-11-26: "use gear icon for setting").
 settings:[['path',{d:'M19.4 10.2L22.1 10.6L22.1 13.4L19.4 13.8A7.6 7.6 0 0 1 18.5 15.9L20.1 18.1L18.1 20.1L15.9 18.5A7.6 7.6 0 0 1 13.8 19.4L13.4 22.1L10.6 22.1L10.2 19.4A7.6 7.6 0 0 1 8.1 18.5L5.9 20.1L3.9 18.1L5.5 15.9A7.6 7.6 0 0 1 4.6 13.8L1.9 13.4L1.9 10.6L4.6 10.2A7.6 7.6 0 0 1 5.5 8.1L3.9 5.9L5.9 3.9L8.1 5.5A7.6 7.6 0 0 1 10.2 4.6L10.6 1.9L13.4 1.9L13.8 4.6A7.6 7.6 0 0 1 15.9 5.5L18.1 3.9L20.1 5.9L18.5 8.1A7.6 7.6 0 0 1 19.4 10.2Z'}],['circle',{cx:'12',cy:'12',r:'3'}]],
 logs:[['path',{d:'M6 3h9l4 4v14H6zM14.5 3v4.5H19M9 12h7M9 16h7'}]],
 remove:[['path',{d:'M4 7h16M10 7V4h4v3M6.5 7l1 13h9l1-13M10 11v5M14 11v5'}]],
 licences:[['circle',{cx:'12',cy:'9.5',r:'5.5'}],['path',{d:'M9 14.5 8 21l4-2 4 2-1-6.5'}]],
 download:[['path',{d:'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3'}]],
 stop_download:[['circle',{cx:'12',cy:'12',r:'8.5'}],['path',{d:'M9 9l6 6M15 9l-6 6'}]],
 close:[['path',{d:'M6 6l12 12M18 6 6 18'}]],
 info:[['circle',{cx:'12',cy:'12',r:'8.5'}],['path',{d:'M12 11v5.5M12 7.6v.4'}]],
 usage:[['path',{d:'M5 20v-8M12 20V5M19 20v-5'}]],
 // The page's own marks (Codex's design, 2026-12-22): the Manager's logo, the tabs' icons, ⋯, and each component's icon.
 logo:[['path',{d:'M3 8 12 3l9 5-9 5zM3 12.5l9 5 9-5M3 17l9 5 9-5'}]],
 cube:[['path',{d:'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10'}]],
 devices:[['path',{d:'M14 15H3V4h16v4M6 19h5M9 15v4M15 10h7v11h-7z'}]],
 share:[['circle',{cx:'5',cy:'12',r:'2.5'}],['circle',{cx:'19',cy:'5',r:'2.5'}],['circle',{cx:'19',cy:'19',r:'2.5'}],['path',{d:'M7.3 11 16.7 6M7.3 13l9.4 5'}]],
 more:[['path',{d:'M5 12h.01M12 12h.01M19 12h.01','stroke-width':'3'}]],
 rss:[['path',{d:'M4 4a16 16 0 0 1 16 16M4 10a10 10 0 0 1 10 10'}],['circle',{cx:'5.5',cy:'18.5',r:'1.5'}]],
 chip:[['path',{d:'M6 6h12v12H6zM9.5 9.5h5v5h-5zM9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4'}]],
 chart:[['path',{d:'M3 3v18h18M7 15l4-5 4 2 6-7'}]],
 disk:[['path',{d:'M3 14h18v6H3zM3 14l3-10h12l3 10M16 17h1'}]],
 bell:[['path',{d:'M4 17h16l-2-4V9a6 6 0 1 0-12 0v4zM10 21h4'}]],
 map:[['path',{d:'M2 6l7-3 6 3 7-3v15l-7 3-6-3-7 3zM9 3v15M15 6v15'}]],
 code:[['path',{d:'M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16'}]],
 screen:[['path',{d:'M3 4h18v12H3zM8 20h8M12 16v4'}]]};
// Each component's own icon over its detail (Codex's design, 2026-12-22); a component not named here shows a cube.
const COMPONENT_ICONS={'local-rss':'rss','local-llm':'chip','local-yfinance':'chart','local-asset-storage':'disk','local-alerts':'bell',
 'local-openstreetmap':'map','local-analyst':'chart','local-coding-consultant':'code','local-claude-consultant':'code','local-codex-consultant':'code',
 'terminal':'screen'};
// An update waiting is no alert: its row shows it (the version cell and the Update button).
const ALERTS={crash_loop:'{0} keeps crashing.',unhealthy:'{0} has been unhealthy for a while.',
 data_failed:'{0} could not download its data.'};
// States in which a component's program runs: saving its settings restarts it so it reads them.
const RUNNING_STATES=['running','starting','needs_data','needs_server','unhealthy','restarting'];
// What an AI app may ask this view to do (release.py VIEW_ACTIONS), and the only component settings it may change
// (release.py AI_SETTINGS): none decides a connection, a key, trust or where files go.
const AI_ACTION_IDS=Object.freeze(['describe','set_settings','check_updates','read_logs','read_licences','read_devices',
 'list_forum_sessions','set_forum_session','remove_forum_session']);
// The setting that lists a coding consultant's sessions in forums (scripts/build_components.py), which an AI app may read
// and change (AGENTS.md, Alvin, 2026-12-22: "All three modes", "Approve the wording", "Save and restart"), and what each
// session does in a channel.
const FORUM_SESSIONS='forum_sessions';
const FORUM_MODES=Object.freeze({read:'Read only',answer:'Answer when asked',respond:'Respond on its own'});
// How long set_forum_session and remove_forum_session wait for the consultant to finish the answers it is writing,
// since saving restarts it, and how often they look again.
const ANSWERS_WAIT_MS=60000,ANSWERS_LOOK_MS=3000;
const AI_SETTINGS=Object.freeze({'local-analyst':['name'],'local-llm':['answers_per_server','longest_answer','longest_wait','context_chars']});
// A paired device that hasn't connected for this many days is marked in the Devices list, so a copy left by a reinstall
// (a new key, a new device) is easy to find and revoke.
const STALE_DAYS=14;
function idleDays(row,now=Date.now()){
 const since=row&&!row.request&&(row.last_seen||row.approved);
 return since?Math.floor((now-since*1000)/86400000):0;
}

function mount(root,bridge){
 /* The Terminal's language may change while the page is open. `now` is the Terminal's latest context and `context` the one
  * the page is told in: once nothing is under way (follow, at the end) it is told again with what it already holds. */
 let now={...bridge.context},context=now,lang=language(context.locale),settle=null;
 const t=(key,...values)=>translate(lang,key,...values);
 const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!=null)node.textContent=text;return node;};
 const button=(label,onclick,className='')=>{const node=el('button',className,t(label));node.type='button';node.onclick=onclick;return node;};
 const SVG='http://www.w3.org/2000/svg';
 const icon=kind=>{
  const svg=document.createElementNS(SVG,'svg');svg.setAttribute('class','mm-svg');
  for(const [name,value] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'2','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',focusable:'false'}))svg.setAttribute(name,value);
  for(const [tag,attrs] of ICONS[kind]||[]){const part=document.createElementNS(SVG,tag);for(const [name,value] of Object.entries(attrs))part.setAttribute(name,value);svg.append(part);}
  return svg;
 };
 // An icon button: its name is its text (read aloud, hidden from sight) and its hover text.
 const nameIcon=(node,kind,name)=>{node.title=name;node.replaceChildren(icon(kind),el('span','mm-sr',name));};
 const iconButton=(kind,label,onclick,className='')=>{
  const node=el('button','mm-icon'+(className?' '+className:''));node.type='button';nameIcon(node,kind,t(label));node.onclick=onclick;return node;
 };
 const when=seconds=>seconds?new Intl.DateTimeFormat(context.locale||'en',{dateStyle:'short',timeStyle:'short',timeZone:context.timezone}).format(seconds*1000):'—';
 // Recent events to the second: an install's start, its end and the starts it made fall in the same minute (#392).
 const whenExact=seconds=>seconds?new Intl.DateTimeFormat(context.locale||'en',{dateStyle:'short',timeStyle:'medium',timeZone:context.timezone}).format(seconds*1000):'—';
 const day=seconds=>new Intl.DateTimeFormat(context.locale||'en',{dateStyle:'short',timeZone:context.timezone}).format(seconds*1000);
 root.className='mm';root.dataset.theme=context.theme||'light';
 const snapshot=!!(context.sourceMode&&context.sourceMode!=='parameters');
 // The Terminal also tells this view the Plazas it is on and authorized on (Sharing's Plaza checkboxes follow).
 const onContext=event=>{root.dataset.theme=event.detail.theme||'light';now={...now,...event.detail};
  if(!snapshot&&Array.isArray(event.detail.plazas)&&JSON.stringify(event.detail.plazas)!==JSON.stringify(terminalPlazas)){
   terminalPlazas=event.detail.plazas;if(devicesView)drawSharingTop(devicesView);}
  if(settle)settle();};
 document.addEventListener('phemacast:context',onContext);
 if(snapshot){
  const line=el('p','mm-status');settle=()=>{lang=language(now.locale);line.textContent=t('Open this Phema with parameters.');};
  settle();root.replaceChildren(line);return ()=>document.removeEventListener('phemacast:context',onContext);
 }
 /* The view's own name in the viewer's language: the frame's hover text, which is otherwise the view's id ("mas-manager").
  * Sent once for each language; a Terminal that is busy gets it again shortly, and one that refuses it keeps the name it had. */
 const presentTitle=(attempt=0)=>{
  if(typeof bridge.setPresentation!=='function')return;
  Promise.resolve().then(()=>bridge.setPresentation({title:t('Retis MAS Manager')})).catch(error=>{
   if(/Operation is unavailable/.test(error?.message||'')&&attempt<5)setTimeout(()=>presentTitle(attempt+1),300);
  });
 };
 presentTitle();

 // Every list on the page is a list beside the chosen item, drawn by phemacast's list-detail kit, which the release
 // puts before this script (AGENTS.md "Lists are list and detail"; Alvin, 2026-11-27).
 const kit=globalThis.phemacastListDetail;
 if(!kit||typeof kit.mountListDetail!=='function')throw Error('This view release lacks its list-detail kit.');
 const bar=el('div','mm-bar'),host=el('strong','mm-host',t('This computer')),note=el('p','mm-status'),parts=el('span','mm-parts');
 note.setAttribute('role','status');
 // A failed status read says so until a later one answers; what an action or a button reports stays until the next one.
 // What is said is a text as it came, or a function that words it, so the line can be said again in another language.
 let statusNote=false,saidNow='';
 // An error in the viewer's language when the page has words for it (the manager's and the channel's), else as it came.
 const errorText=message=>t(String(message??''));
 const say=(text,fromStatus=false)=>{saidNow=text;note.textContent=typeof text==='function'?text():errorText(text);statusNote=fromStatus&&!!text;};
 // This MAS Manager's own name (Alvin, 2026-12-13): with several MAS Managers on one computer, this computer's Terminals
 // show each by its name, with its own components. Only the owner names it, here; an empty name gives back the one its
 // launcher gives, if any. The field shows only while the owner names it, so a status read never wipes what is typed.
 const managerName=el('span','mm-manager-name'),nameForm=el('span','mm-name-form'),nameField=el('input');
 nameField.type='text';nameField.maxLength=40;
 // Each value after its label: the label in the viewer's language, the value as it is, in bold.
 const withLabel=(node,key,value)=>{const [before,after='']=t(key,'\u0001').split('\u0001');node.replaceChildren(before,el('strong',null,value),after);};
 // This MAS Manager's version (its status `version`, from the build it came with): "Version" after its name, else
 // named in full. None run from a checkout.
 const managerVersion=el('span','mm-manager-version');
 let shownVersion='';
 const showVersion=()=>{
  if(!shownVersion){managerVersion.replaceChildren();return;}
  withLabel(managerVersion,managerName.textContent?'Version {0}':'MAS Manager version {0}',shownVersion);
 };
 const showName=named=>{if(named&&named.name)withLabel(managerName,'MAS Manager name: {0}',named.name);else managerName.replaceChildren();showVersion();};
 const closeName=()=>{nameForm.hidden=true;nameButton.hidden=false;managerName.hidden=false;managerVersion.hidden=false;};
 const saveName=button('Save',async()=>{
  saveName.disabled=true;
  try{const named=await call('mas_manager_name',{name:nameField.value.trim()});if(latest)latest.manager=named;showName(named);closeName();say('');}
  catch(error){say(error.message);}
  finally{saveName.disabled=false;}
 });
 const cancelName=button('Cancel',closeName);
 nameField.onkeydown=event=>{if(event.key==='Enter')saveName.click();else if(event.key==='Escape')closeName();};
 nameForm.append(nameField,saveName,cancelName);nameForm.hidden=true;
 const nameButton=button('Set name',()=>{
  closeMenu();const named=latest&&latest.manager||{};
  nameField.value=named.owner?named.name||'':'';nameField.placeholder=named.default||t('MAS Manager name');
  nameForm.hidden=false;nameButton.hidden=true;managerName.hidden=true;managerVersion.hidden=true;nameField.focus();
 });
 // A message from the manager, in the viewer's language when the page knows it (a site's name stays as it is).
 const spoken=text=>{for(const [pattern,key] of PLAZA_WORDS){const found=pattern.exec(String(text||''));if(found)return t(key,...found.slice(1));}return t(String(text||''));};
 // How to use: the page's lines of help, in the popup, from the ⋯ menu.
 const showHelp=()=>{
  // list-detail: none, the help's lines of text, not items to choose
  const lines=el('ul','mm-guide');lines.replaceChildren(...HELP.map(line=>el('li',null,t(line))));
  openModal(t('How to use'),[lines],[button('Close',closeModal)],{again:showHelp});};
 const help=button('How to use',()=>{closeMenu();showHelp();},'mm-menu-item');
 // Where the report was saved: on its own line under the bar, since a long path would wrap into the bar.
 const savedLine=el('p','mm-saved');savedLine.hidden=true;savedLine.setAttribute('role','status');
 let savedAt='';const tellSaved=()=>{savedLine.textContent=t('Report saved on this computer: {0}',savedAt);};
 const report=button('Problem report',async()=>{
  closeMenu();say('');savedLine.hidden=true;
  try{const saved=await call('mas_report',{});savedAt=saved.path;tellSaved();savedLine.hidden=false;}
  catch(error){say(error.message);}
 });
 const space=el('span','mm-parts');
 // Check for updates: the manager reads its parts list again, which only says what each component offers (nothing
 // downloads or installs), then the page reads the status. Answers why it failed, if it did.
 async function checkUpdates(){
  say('');let failure=null;
  try{const result=await call('mas_check_updates',{});if(result&&result.configured===false)say(()=>t('Component updates come with new versions of this app.'));}
  catch(error){failure=error;say(error.message);}
  await load();
  return failure;
 }
 const check=el('button','mm-updates');check.type='button';check.append(icon('update'),t('Check for updates'));check.onclick=()=>checkUpdates();
 // Shown once the first status says there is a parts list to check: a manager without one never flashes it.
 check.hidden=true;
 // Components, Local devices (pairing) and Share through Plaza (which components): the owner's three views. A paired
 // device sees only Components.
 // Each tab's icon before its name (Codex's design, 2026-12-22); the tab still reads as its name.
 const tabButton=(kind,label,onclick)=>{const node=el('button','mm-tab');node.type='button';node.append(icon(kind),t(label));node.onclick=onclick;return node;};
 const tabs=el('div','mm-tabs'),componentsTab=tabButton('cube','Components',()=>showTab('components')),
  devicesTab=tabButton('devices','Local devices',()=>showTab('devices')),sharingTab=tabButton('share','Share through Plaza',()=>showTab('sharing'));
 // Beside each tab, its ⓘ opens how a device connects to what that tab offers. The Computers step shows only while a
 // coding consultant is installed, as the Computers view does. The steps are made each time the ⓘ opens them, and only
 // the open guide's Computers steps are kept, while they are on the page: a list made at the start and kept off the
 // page until opened is forgotten by the confined surface on a long-open page (surface.mjs sweep), and every status
 // read then failed on it.
 let consulting=false,guideSteps=[];
 const guides=[],guideName=id=>t('How to connect: {0}',t(TAB_GUIDES[id].title));
 const showGuide=id=>{
  // list-detail: none, a tab's steps of text, not items to choose
  const steps=el('ol','mm-guide'),computers=[];
  steps.append(...TAB_GUIDES[id].lines.map(line=>{const step=el('li',null,t(line));
   if(line.startsWith('Computers:')){step.hidden=!consulting;computers.push(step);}return step;}));
  openModal(guideName(id),[steps],[button('Close',closeModal)],{again:()=>showGuide(id)});guideSteps=computers;
 };
 const guideOf=id=>{const info=iconButton('info',guideName(id),()=>showGuide(id),'mm-tab-info');guides.push([info,id]);return info;};
 componentsTab.setAttribute('aria-pressed','true');
 tabs.append(componentsTab,guideOf('components'),devicesTab,guideOf('devices'),sharingTab,guideOf('sharing'));tabs.hidden=true;
 // The bar (Codex's design, 2026-12-22): the Manager's name, this MAS Manager's own name and version, this computer, and
 // the buttons used most; the others in the ⋯ menu; the tabs under it. What a read or an action reports has its own
 // line under the bar, and the parts list and free disk go to the footer.
 const top=el('div','mm-top'),title=el('span','mm-title'),nav=el('nav','mm-nav'),grow=el('span','mm-grow');
 const titleName=el('strong');title.append(icon('logo'),titleName);
 const menu=el('div','mm-menu');menu.hidden=true;menu.setAttribute('role','menu');
 const menuBack=el('div','mm-menu-back');menuBack.hidden=true;
 const closeMenu=()=>{menu.hidden=true;menuBack.hidden=true;more.setAttribute('aria-expanded','false');};
 const more=iconButton('more','More',()=>{
  if(!menu.hidden)return closeMenu();
  menu.hidden=false;menuBack.hidden=false;more.setAttribute('aria-expanded','true');
  const first=[nameButton,report,help].find(node=>!node.hidden);if(first&&typeof first.focus==='function')first.focus();
 },'mm-more');
 menuBack.onclick=closeMenu;
 more.setAttribute('aria-haspopup','menu');more.setAttribute('aria-expanded','false');
 const escapeMenu=event=>{if(event.key==='Escape'&&!menu.hidden){closeMenu();more.focus();}};
 if(typeof menu.addEventListener==='function')menu.addEventListener('keydown',escapeMenu);
 if(typeof more.addEventListener==='function')more.addEventListener('keydown',escapeMenu);
 nameButton.className='mm-menu-item';report.className='mm-menu-item';
 menu.append(nameButton,report,help);
 const refresh=iconButton('restart','Refresh',()=>{if(tab==='components')return refreshComponents();loadDevices();if(tab==='sharing'&&sharingMode==='relay')loadRelay();
  if(tab==='devices'&&deviceMode==='computers')loadComputers();},'mm-refresh');
 top.append(title,managerName,managerVersion,nameForm,grow,host,check,refresh,more,menuBack,menu);
 nav.append(tabs);
 bar.append(top,nav);
 const statusLine=el('div','mm-statusline');statusLine.append(note);
 // Over the components while the manager doesn't answer (#1067): what is below is from its last answer, and waits.
 const staleLine=el('p','mm-stale');staleLine.setAttribute('role','status');staleLine.hidden=true;
 const footer=el('footer','mm-footer'),counts=el('span','mm-counts');
 footer.append(counts,parts,space);
 // list-detail: none, a few alert lines over the page, each naming its component
 const alertBox=el('ul','mm-alerts');alertBox.hidden=true;
 // The one-time note about the open version (devices.py NOTICE): shown on the owner's page until the owner closes it.
 const noticeBox=el('div','mm-notice');noticeBox.hidden=true;noticeBox.setAttribute('role','status');
 const dialog=el('section','mm-dialog');dialog.hidden=true;
 // A popup over the page (the frame has no dialog element): a component's settings open here.
 const modal=el('div','mm-modal'),modalBox=el('section','mm-modal-box');modal.hidden=true;
 modalBox.setAttribute('role','dialog');modalBox.setAttribute('aria-modal','true');
 // It takes the focus when it opens, so Escape closes it however it was opened (a tab's guide opens from a button outside it).
 modalBox.setAttribute('tabindex','-1');modal.append(modalBox);
 modal.onclick=event=>{if(event&&event.target===modal)leaveModal();};
 // Escape in a menu or a box closes only that control's own list (#820: it closed the settings, and what was added was
 // lost); elsewhere it leaves the popup as its ✕ does, or, while asked whether to discard, keeps editing.
 if(typeof modalBox.addEventListener==='function')modalBox.addEventListener('keydown',event=>{
  if(event.key!=='Escape')return;
  if(['SELECT','INPUT','TEXTAREA'].includes(event.target&&event.target.tagName))return;
  const asking=modalBox.querySelector('.mm-leave');if(asking){asking.remove();modalBox.focus?.();return;}
  leaveModal();
 });
 // Each tab takes the window below the bar: its list on the left, the chosen item on the right.
 const componentsBox=el('section','mm-components');
 const devicesBox=el('section','mm-devices'),devicesTop=el('div','mm-share-top'),devicesList=el('div','mm-list-box');
 // Local devices shows the devices paired with this computer, or the owner's other computers this computer's Manager
 // pairs with (so their coding consultants and this computer's talk), by one switch.
 const devicesSwitch=el('div','mm-switch'),computersTop=el('div','mm-share-top'),computersList=el('div','mm-list-box');
 const ownDevicesMode=button('Devices',()=>showDevices('devices'),'mm-tab'),computersMode=button('Computers',()=>showDevices('computers'),'mm-tab');
 ownDevicesMode.setAttribute('aria-pressed','true');computersMode.setAttribute('aria-pressed','false');devicesSwitch.append(ownDevicesMode,computersMode);
 // Pairing with the owner's other computers is only for coding consultants to talk, so the switch shows only while one
 // is installed here (Alvin, 2026-12-13: "Only with a consultant"); the desktop app carries none.
 devicesSwitch.hidden=true;
 const computersNote=el('p','mm-note');computersTop.append(computersNote);
 computersTop.hidden=true;computersList.hidden=true;
 const sharingBox=el('section','mm-sharing'),sharingTop=el('div','mm-share-top'),sharingList=el('div','mm-list-box');
 // Share through Plaza shows its components or the devices that use this computer through Plaza, by one switch.
 const sharingSwitch=el('div','mm-switch'),relayTop=el('div','mm-share-top'),relayList=el('div','mm-list-box');
 const componentsMode=button('Components',()=>showSharing('components'),'mm-tab'),relayMode=button('Devices on Plaza',()=>showSharing('relay'),'mm-tab');
 componentsMode.setAttribute('aria-pressed','true');relayMode.setAttribute('aria-pressed','false');sharingSwitch.append(componentsMode,relayMode);
 relayTop.hidden=true;relayList.hidden=true;
 devicesBox.append(devicesSwitch,devicesTop,devicesList,computersTop,computersList);sharingBox.append(sharingSwitch,sharingTop,sharingList,relayTop,relayList);devicesBox.hidden=true;sharingBox.hidden=true;
 root.replaceChildren(bar,savedLine,statusLine,noticeBox,alertBox,dialog,staleLine,componentsBox,devicesBox,sharingBox,footer,modal);

 // Operations this page asked for and is waiting on, shown at once: the manager answers when they are done.
 let disposed=false,timer=null,rows=[],noticesShown=0;const asked=new Map();
 // The answers the page is waiting for, other than its regular reads: it is not told in another language meanwhile.
 let asking=0;
 const counted=promise=>{asking++;const done=()=>{asking--;};promise.then(done,done);return promise;};
 // While the page is told in another language (retelling), and whether the components' own names came in a language after
 // the page was told in it (renamed: they come with the regular status); the language of the last status and devices.
 let retelling=false,renamed=false,rowsIn='',devicesIn='';
 // What the Agents on Plaza part shows for the component chosen in Sharing (plazaAgents).
 let agentsHeld=null;
 // The last status the manager gave and why the last read failed ('' when it answered); the component whose settings
 // are open in the popup ('' when none is).
 let latest=null,statusError='',settingsOpen='';
 /* Whether the folder browser also lists hidden folders, whose names start with "." (Alvin,
  * 2026-12-15: "Add a show-hidden box"). Off until the owner ticks it; kept in the Terminal with this view's other kept
  * values (phemacastAgentView.kept, as the lists keep their places), never in browser storage. Read once: a browser
  * already open follows it when it arrives, unless the owner ticked the box first. */
 const HIDDEN_FOLDERS='mas-manager.folders.hidden';
 let showHidden=false,hiddenTouched=false,hiddenArrived=null;
 if(bridge.kept&&typeof bridge.kept.read==='function'){
  Promise.resolve().then(()=>bridge.kept.read(HIDDEN_FOLDERS)).then(value=>{
   if(disposed||hiddenTouched||value!==true)return;
   showHidden=true;if(hiddenArrived)hiddenArrived();
  }).catch(()=>{});
 }
 const keepHidden=()=>{
  if(!(bridge.kept&&typeof bridge.kept.write==='function'))return;
  try{Promise.resolve(bridge.kept.write(HIDDEN_FOLDERS,showHidden)).catch(()=>{});}catch{}
 };
 // Components the owner just installed: once installed, one that waits for its required settings opens them.
 const setUpAfter=new Set();
 // Installs and updates this page asked for, each with its row's mark when pressed: that row's Install or Update stays
 // disabled until the manager's status shows the row changed (its job running, done or failed), so a second press never
 // asks again. A refused request frees it at once.
 const pressed=new Map();
 let waitingWords='';const wordWaiting=()=>{waitingWords=t('Waiting for the manager… {0} s');};wordWaiting();
 /** What a component's state says: an operation this page waits on, a job pending, or its state (with an install's
  * progress). */
 function stateText(row){
  if(row.operation)return t(OPERATIONS[row.operation.kind]||'Pending');
  if(busy(row))return [t(row.job.kind==='update'?'Update':'Install'),jobStep(row,t),
   ...(Number.isFinite(row.job.seconds)?[t('{0} s',row.job.seconds)]:[])].join(' · ');
  let text=t(STATES[row.state]||row.state);
  if(row.state==='installing'&&row.progress&&row.progress.total)text+=' '+Math.floor(row.progress.received*100/row.progress.total)+'%';
  return text;
 }
 // An operation this page is waiting on shows before the manager's next status says so.
 const withAsked=shown=>shown.operation||!asked.has(shown.id)?shown:{...shown,operation:asked.get(shown.id)};
 // Each list is mounted by its function, again when the page is told in another language: with what the list held (its
 // filter, sort, choice, folds and widths), which then also answers its kept read.
 const keptOf=was=>({read:key=>was?Promise.resolve(was):counted(Promise.resolve(bridge.kept?.read?.(key))),write:(key,value)=>bridge.kept?.write?.(key,value)});
 const carried=(was,sort)=>({locale:context.locale,kept:keptOf(was),start:was,sort:was?was.sort:sort});
 // Components: each one's name and its state (Alvin, 2026-11-28: a row shows the one or two fields that matter most);
 // the chosen one's fields in groups, buttons and log beside it, and the recent events in a third pane that folds away.
 const mountComponents=was=>kit.mountListDetail(componentsBox,{name:'components',label:t('Components'),...carried(was),
  filter:t('Filter components'),
  columns:[{key:'name',label:t('Component')},{key:'state',label:t('Status'),align:'end',text:stateText},{key:'version',label:t('Version'),hidden:true}],
  key:row=>row.id,search:row=>[row.name,row.description,stateText(row),row.version].filter(Boolean).join(' '),
  state:row=>row.operation?'changing':row.state,redraw:'choice',waiting:waitingWords,
  empty:t('No components.'),none:t('No components match.'),detail:(row,pane)=>drawComponent(row,pane),
  secondary:{label:t('Recent events'),minWidth:180,draw:(row,pane)=>drawEvents(pane)}});
 let components=mountComponents();
 components.wait(waitingWords);
 /** One operation of MAS Manager's. `regular`: a read the page repeats by itself, which the page's language doesn't wait for. */
 async function call(operation,parameters,regular=false){
  const request=Promise.resolve(bridge.invoke({compositionReference:REFERENCE,sourceMode:'parameters',
   input:{operation,parameters,request_key:crypto.randomUUID()}}));
  const reply=await (regular?request:counted(request));
  if(reply&&reply.error)throw Error(reply.error);
  if(!reply||!reply.response)throw Error(NO_RESULT);
  if(reply.response.error)throw Error(reply.response.error);
  if(reply.response.response===undefined)return reply.response;
  return reply.response.response;
 }
 async function run(operation,parameters,label){
  const kind=operation.replace(/^mas_/,''),component=parameters.component,job=!!component&&JOB_KINDS.has(kind);
  if(job){
   if(pressed.has(component))return;
   pressed.set(component,jobMark(rows.find(row=>row.id===component)));render(rows);
  }
  say('');
  if(component&&OPERATIONS[kind]){asked.set(component,{kind});render(rows);}
  try{
   // A start, stop, restart, removal or roll back answers with the row as it is now: show it before the next status.
   // That row is in English (an action carries no language): its name and description stay as the last status gave them.
   const answer=await call(operation,parameters);
   if(answer&&answer.id===component&&answer.state)rows=rows.map(row=>row.id===component?{...answer,name:row.name,description:row.description}:row);
  }
  catch(error){
   if(job&&pressed.delete(component))render(rows);
   say(label?()=>t('{0} failed: {1}',t(label),errorText(error.message)):error.message);
  }
  finally{if(component&&asked.delete(component))render(rows);}
  await load();
 }
 function schedule(){clearTimeout(timer);if(!disposed)timer=setTimeout(load,nextRefresh(rows));}
 /* Whether the manager answers. The status reads waiting now (when each began), when it last
  * answered, and whether it is silent: its last read failed, or one has waited NO_ANSWER_MS. While it is, the components
  * stay as it last gave them, marked as earlier, and their buttons wait; Refresh while a read waits says the same rather
  * than asking again behind it. */
 const reading=new Set();let answeredAt=0,silent=false,staleTimer=null;
 const waitingSince=()=>reading.size?Math.min(...reading):0;
 const stale=()=>silent&&!!latest;
 function tellStale(){
  clearTimeout(staleTimer);staleTimer=null;if(disposed)return;
  const since=waitingSince();
  if(since&&!silent&&Date.now()-since>=NO_ANSWER_MS)markSilent(true);
  const time=answeredAt?new Intl.DateTimeFormat(context.locale||'en',{timeStyle:'medium',timeZone:context.timezone}).format(answeredAt):'—';
  const asking=since?' '+t('Asking it again… {0} s',Math.floor((Date.now()-since)/1000)):'';
  staleLine.textContent=stale()?t('Retis MAS Manager is not answering. The list below is from {0}; its buttons wait until it answers.',time)+asking:'';
  staleLine.hidden=!stale()||tab!=='components';
  if(since)staleTimer=setTimeout(tellStale,1000);
 }
 function markSilent(on){
  if(silent===on)return;silent=on;
  componentsBox.dataset.stale=on?'true':'false';
  fillComponent();
 }
 function refreshComponents(){
  if(waitingSince()){tellStale();return;}
  return load();
 }
 async function load(){
  const began=Date.now();reading.add(began);tellStale();
  try{
   const words=lang,status=await call('mas_status',{language:words},!!latest);reading.delete(began);if(disposed)return;
   answeredAt=Date.now();markSilent(false);tellStale();
   latest=status;statusError='';if(rowsIn&&rowsIn!==words)renamed=true;rowsIn=words;
   rows=status.components||[];
   consulting=rows.some(row=>CONSULTANTS.has(row.id)&&row.state!=='not_installed');
   devicesSwitch.hidden=!consulting;guideSteps.forEach(step=>{step.hidden=!consulting;});
   if(!consulting&&deviceMode==='computers')showDevices('devices');
   const list=status.parts_list||{};
   if(list.error)say(list.error,true);else if(statusNote)say('');
   tellStatus(status);renderNotice(status.device?null:status.notice);render(rows);renderEvents();
  }catch(error){reading.delete(began);if(!disposed){statusError=error.message;say(error.message,true);if(!latest)components.note(errorText(error.message),true);
   markSilent(true);tellStale();}}
  schedule();
  // The components' names came in the page's new language: what shows them is told again.
  if(renamed)follow();
 }
 /** What the status says in the bar, the footer and the alerts. */
 function tellStatus(status){
  const device=status.device||null;
  host.textContent=(device?t('Paired computer'):t('This computer'))+' · '+(status.host&&status.host.name||'');
  // Only the owner names this MAS Manager, on this computer; a paired device sees its name only.
  shownVersion=typeof status.version==='string'?status.version:'';
  showName(status.manager);if(device){nameButton.hidden=true;nameForm.hidden=true;}else if(nameForm.hidden)nameButton.hidden=false;
  // The owner's tabs and problem report are for this computer only; a device may check updates only where it installs.
  tabs.hidden=!!device;report.hidden=!!device;
  const list=status.parts_list||{};
  // Without a parts list (the desktop app), components come with the app: there is nothing to check.
  check.hidden=list.configured===false||!!(device&&!device.install);
  parts.textContent=list.configured===false?t('Component updates come with new versions of this app.')
   :list.sequence!=null?t('Parts list {0} · checked {1}',list.sequence,when(list.checked_at)):t('Updates not checked yet.');
  space.textContent=status.disk?t('Free disk: {0}',bytes(status.disk.free_bytes)):'';
  const installed=rows.filter(row=>row.state!=='not_installed');
  withLabel(counts,'Running {0}',installed.filter(row=>row.state==='running').length+' / '+installed.length);counts.hidden=!installed.length;
  renderAlerts(status.alerts||[]);
 }
 /** Asks before an action. `ask` makes the message, its buttons and, when one of them takes the focus, that one; it is
  * kept while the question is open, which is then asked again when the page is told in another language. */
 let asks=null;
 function confirmBox(ask){
  asks=ask;const [message,choices,first]=ask();
  dialog.replaceChildren(el('p',null,message),...choices);dialog.hidden=false;if(first)first.focus();
 }
 function closeDialog(){asks=null;dialog.hidden=true;dialog.replaceChildren();}
 // A component as its row is now: its name comes with the status, in the page's language.
 const current=row=>rows.find(item=>item.id===row.id)||row;
 /* Which popup the modal shows: each open and each close counts one. A popup that waits on a call compares the count it
  * opened with before it touches its own nodes, which are off the page (and may be forgotten) once it has closed. */
 let modalShown=0;
 // The popup shown: `again` opens it again as it is when the page is told in another language, and `holds` says that the
 // person has begun something in it, which the page waits for.
 let modalNow=null;
 function openModal(title,content,footer,how={}){
  const head=el('header','mm-modal-head');head.append(el('h3',null,title),iconButton('close','Close',leaveModal));
  const main=el('div','mm-modal-body');main.append(...content);
  const foot=el('footer','mm-modal-foot');foot.append(...footer);
  modalShown++;guideSteps=[];modalNow={again:how.again,holds:how.holds};
  // A coding consultant's settings take the whole page (Alvin, 2026-12-22: "it should be opened in coding consultant
  // settings in MAS Manager"); every other popup stays over the page.
  modal.setAttribute('data-page',how.page?'full':'popup');
  modalBox.setAttribute('aria-label',title);modalBox.replaceChildren(head,main,foot);modal.hidden=false;modalBox.focus?.();
  return foot;
 }
 /** Leaving the popup by its ✕, Escape or a click beside it: it closes at once, unless the person has begun something
  * in it (its `holds`, such as a setting changed and not saved); then it asks inside the popup first, as Solve now asks
  * (#820). Keep editing is the default. */
 function leaveModal(){
  if(modal.hidden)return;
  if(!(modalNow&&modalNow.holds&&modalNow.holds()))return closeModal();
  if(modalBox.querySelector('.mm-leave'))return;
  const cover=el('div','mm-ask mm-leave'),box=el('section','mm-ask-box');box.setAttribute('role','alertdialog');
  box.setAttribute('aria-label',t('Close without saving?'));
  const keep=button('Keep editing',()=>{cover.remove();modalBox.focus?.();},'mm-primary');
  const buttons=el('div','mm-ask-buttons');buttons.append(button('Discard changes',closeModal,'mm-danger'),keep);
  box.append(el('h4',null,t('Close without saving?')),el('p',null,t('Your changes are lost.')),buttons);
  cover.append(box);modalBox.append(cover);keep.focus?.();
 }
 function closeModal(){modalShown++;guideSteps=[];modalNow=null;modal.hidden=true;modal.setAttribute('data-page','popup');modalBox.replaceChildren();settingsOpen='';hiddenArrived=null;}
 /** Each term in full (a note's text in the viewer's language); for an install, also what it downloads and the licences. */
 function termParts(row,terms,installing){
  const parts=[],notices=row.notices||[];
  for(const term of terms){
   const text=term.texts&&(term.texts[lang]||term.texts.en);
   const title=el('strong',null,(term.names&&term.names[lang]||term.names&&term.names.en||term.id)+' ('+term.version+')');
   if(term.url)title.append(' ',el('code',null,term.url));
   parts.push(title);if(text)parts.push(el('p','mm-note',text));
  }
  if(installing&&notices.length){
   // list-detail: none, the first libraries an install downloads, named in its terms (Licences lists every one)
   const list=el('ul','mm-notices');
   for(const item of notices.slice(0,5))list.append(el('li',null,item.name+' '+item.version+(item.license?' ('+item.license+')':'')));
   if(notices.length>5)list.append(el('li',null,t('and {0} more',notices.length-5)));
   parts.push(el('p',null,t('Install downloads these from the Python Package Index (PyPI):')),list);
  }
  if(installing&&afterInstall(row))parts.push(el('p','mm-note',afterInstall(row)));
  if(notices.length)parts.push(button('Licences',()=>showNotices(row)));
  return parts;
 }
 /** The data sets a component downloads after it installs, by name (their names say how large), or ''. */
 function afterInstall(row){
  const names=(row.data||[]).filter(item=>Array.isArray(item.command)&&item.command.length)
   .map(item=>item.names&&(item.names[lang]||item.names.en)||item.id);
  return names.length?t('After it installs, Download data fetches: {0}',names.join(lang==='zh-Hant'?'、':', ')):'';
 }
 /** A data download under way: which data set, for how long, and how much its folder holds so far, in the viewer's
  * language. The download's own last line (often English) stays in its log (#1183). */
 function dataProgress(row,job){
  const item=(row.data||[]).find(one=>one.id===job.data),name=item&&item.names&&(item.names[lang]||item.names.en)||job.data||'…';
  const seconds=Number.isFinite(job.seconds)?job.seconds:0;
  return row.data_bytes?t('Downloading {0} · {1} s · {2} so far',name,seconds,bytes(row.data_bytes)):t('Downloading {0} · {1} s',name,seconds);
 }
 function update(row,terms){
  const component=row.id;
  if(ASK_BEFORE_RESTART.has(component)&&row.process&&row.process.running){
   confirmBox(()=>[t('Restart {0} now to finish the update?',current(row).name),[
    button('Restart now',()=>{closeDialog();run('mas_update',{component,restart:true,accept_terms:terms},'Update');}),
    button('At next start',()=>{closeDialog();run('mas_update',{component,restart:false,accept_terms:terms},'Update');}),
    button('Cancel',closeDialog)]]);
   return;
  }
  return run('mas_update',{component,restart:true,accept_terms:terms},'Update');
 }
 function act(row,kind){
  const component=row.id;
  if(kind==='install'){
   // Only terms not accepted before at their version: a removal that kept the data kept the acceptance too.
   const needed=unaccepted(row),terms=needed.map(term=>term.id+'@'+term.version);
   // Once it is installed, a component that can't start without its settings opens them (render, setUpAfter).
   const install=parameters=>{setUpAfter.add(component);return run('mas_install',parameters,'Install');};
   if(!terms.length)return install({component});
   confirmBox(()=>[t('Accept these terms first:'),[...termParts(row,needed,true),button('Accept and install',()=>{closeDialog();install({component,accept_terms:terms});}),button('Cancel',closeDialog)]]);
   return;
  }
  // Never started without what it requires: its settings open first, and saving them starts it.
  if(kind==='start'&&(row.missing_settings||[]).length)return showSettings(row,{start:true});
  if(kind==='update'){
   // A new version may come with new terms: they are shown and accepted before it installs, as for an install.
   const needed=unaccepted(row),terms=needed.map(term=>term.id+'@'+term.version);
   if(terms.length){
    confirmBox(()=>[t('Accept these terms first:'),[...termParts(row,needed,false),button('Accept and update',()=>{closeDialog();update(row,terms);}),button('Cancel',closeDialog)]]);
    return;
   }
   return update(row,terms);
  }
  if(kind==='remove'){
   let keep=null;
   confirmBox(()=>{
    const kept=keep?keep.checked:true,label=el('label');keep=el('input');keep.type='checkbox';keep.checked=kept;label.append(keep,' '+t('Keep data'));
    return [t('Remove {0}?',current(row).name),[label,button('Remove',()=>{const data=keep.checked;closeDialog();run('mas_remove',{component,keep_data:data},'Remove');},'mm-danger'),button('Cancel',closeDialog)]];
   });
   return;
  }
  if(kind==='rollback'){
   // ↶ sits beside ▶ on a stopped component: it asks first, naming the version it returns to, with Cancel the
   // default (focused, so Enter cancels) (#199).
   confirmBox(()=>{const cancel=button('Cancel',closeDialog);
    return [t('Roll {0} back to {1}?',current(row).name,row.previous),[button('Roll back',()=>{closeDialog();run('mas_rollback',{component},'Roll back');}),cancel],cancel];});
   return;
  }
  if(kind==='logs')return showLogs(row);
  if(kind==='settings')return showSettings(row);
  if(kind==='licences')return showNotices(row);
  return run('mas_'+kind,{component},{start:'Start',stop:'Stop',restart:'Restart',rollback:'Roll back'}[kind]);
 }
 /** The chosen component's log panel, under its buttons: the component is chosen first when it isn't. */
 function logsFor(row){
  if(!chosen||chosen.id!==row.id)components.select(row.id);
  return chosen&&chosen.id===row.id?chosen.logs:null;
 }
 async function showNotices(row){
  // The notices come in parts (a view takes at most 300,000 characters in one value or one drawing request); each
  // part is added to the text as it arrives, until the last, or until another component or view replaces it.
  const panel=logsFor(row);if(!panel)return;
  const shown=++noticesShown;
  try{
   let result=await call('mas_notices',{component:row.id}),text=null;if(disposed||shown!==noticesShown)return;
   const read=[result.text];
   showPanel(()=>{
    const name=current(row).name;
    text=el('pre',null,read[0]||t('No notices.'));for(const more of read.slice(1))text.append(more);
    // The licence texts stay as their authors published them; a line in the viewer's language says what they are.
    const about=el('p','mm-note',t('These are the licences of the open-source libraries {0} uses, as their authors published them (in English).',name));
    return [el('h3',null,t('Third-party notices')+' · '+name),about,text];
   });
   for(let part=1;result.next!=null&&part<200;part++){
    result=await call('mas_notices',{component:row.id,offset:result.next});
    if(disposed||shown!==noticesShown||panel.hidden)return;
    read.push(result.text);text.append(result.text);
   }
  }catch(error){say(error.message);}
 }
 /** Shows a log or the licences in the chosen component's panel. What makes its content is kept with the panel while it is
  * open, so it is told again in another language without reading it again. */
 function showPanel(make){
  const panel=chosen.logs;chosen.shown=make;
  panel.replaceChildren(...make(),button('Close',()=>{panel.hidden=true;if(chosen)chosen.shown=null;}));panel.hidden=false;
 }
 async function showLogs(row){
  const panel=logsFor(row);if(!panel)return;
  const shown=++noticesShown;  // the panel shows the logs now: notices still loading stop
  try{
   const result=await call('mas_logs',{component:row.id,lines:200});if(disposed||shown!==noticesShown)return;
   showPanel(()=>{
    const parts=[el('h3',null,t('Logs')+' · '+current(row).name)];
    if((result.lines||[]).length||!(result.data_lines||[]).length)parts.push(el('pre',null,(result.lines||[]).join('\n')||'—'));
    if((result.data_lines||[]).length)parts.push(el('h4',null,t('Data download')),el('pre',null,result.data_lines.join('\n')));
    return parts;
   });
  }catch(error){say(error.message);}
 }
 /** The component's settings as a form in a popup over the page: each field's own control, never JSON. Fields of
  * one thing (a group, such as one model server) share a row with what the component says about it now (its health
  * details), the ones it found first; an added entry shows its state under its list, and a field the component can
  * suggest values for offers them. Saving restarts a running component so it reads them; a refused value is said above
  * the buttons and nothing changes. A required field is marked, and Save waits until each is filled; a component
  * waiting for them starts once they are saved (`how.start`: Start or Install asked for it). A folder is chosen in the
  * folder browser, never typed, and a choice listed from this computer (a project's branches, the components here) is
  * read from the manager when the form opens and again when the folder it depends on changes. */
 function showSettings(row,how={}){
  noticesShown++;  // the panel shows the settings now: notices still loading stop
  // Whether this form is still the one in the popup. An answer that comes after it was closed touches none of its nodes:
  // they are off the page, and on a long-open page the confined surface has forgotten them (surface.mjs sweep).
  let shownAs=-1;const here=()=>modalShown===shownAs;
  /* Opened again for the page's new language (`how.was`), the form shows the tab, the agent, the entries and the filters
   * it showed, and its menus come from the answers they had: nothing is asked again. It is opened again only while the
   * person has changed nothing in it: the page waits until a form being filled in is closed. */
  const was=how.was||null,answers=was?was.answers:new Map(),fixAsked=new Set(was?was.fixAsked:[]),rowsShown=new Map(was?was.rowsShown:[]);
  let again=!!was,asOpened='',sectionAt=was?was.section:0,toolAt=was?was.tool:'',fixing=null,begun=false;
  if(again)setTimeout(()=>{again=false;},0);
  const optionsOf=asked=>{
   const key=JSON.stringify({...asked,language:'',refresh:false});
   if(!again||!answers.has(key))answers.set(key,call('mas_setting_options',asked));
   return answers.get(key);
  };
  const details=row.health&&row.health.details||{},found=details.groups||{},entries=details.items||{},suggested=details.suggestions||{};
  const form=el('div','mm-settings'),controls=[],browser=el('div','mm-browser');browser.hidden=true;
  // The fields of the form each listed entry shows among its own (`in_entry`), by the records' id: made once, so what is
  // typed in one stays while another entry is chosen, and saved with the form.
  const inEntry={};
  const fieldName=field=>field.name+(field.required?' *':'');
  const said=(detail,name)=>{
   if(!detail)return '';
   const text={ready:t('Found · {0} models',detail.count),empty:t('Found · no model ready'),key:t('Asks for a key'),
    error:t('Answers, but not as a model server'),off:t('Not running')}[detail.state]||'';
   return text&&detail.name&&detail.name!==name?text+' · '+detail.name:text;
  };
  const make=field=>{
   let control,read=null;
   if(field.type==='records')return makeRecords(field);
   if(field.type==='folder'){
    // A folder is chosen in the browser, never typed (Alvin, 2026-12-14: "browse the folder no manual input").
    control=el('div','mm-folder');
    const path=el('span','mm-folder-path'),choose=button('Choose…',()=>browse(item)),clear=button('Clear',()=>setFolder(item,''));
    const item={field,control,path,choose,clear,value:field.value||'',read:()=>item.value};
    control.append(path,choose);if(!field.required)control.append(clear);
    controls.push(item);showFolder(item);return control;
   }
   if(field.type==='boolean'){control=el('input');control.type='checkbox';control.checked=field.value===true;}
   else if(field.type==='list'){
    control=el('textarea');const lines=Array.isArray(field.value)?field.value:[];
    control.rows=Math.min(6,Math.max(2,lines.length+1));control.value=lines.join('\n');control.placeholder=t('One per line');
   }else if(field.type==='choice'){
    control=el('select');
    fillChoice(control,field,field.options||[],field.value);
    // A choice whose options follow this one (`options_from.by`) is listed again for the value chosen.
    control.onchange=()=>{checkRequired();for(const other of controls)if(other.field.options_from&&other.field.options_from.by===field.id)listChoice(other);};
   }else if(field.type==='secret'){
    // A key is never shown again: the box starts empty, and an empty box keeps the one saved.
    control=el('input');control.type='password';control.setAttribute('autocomplete','off');control.value='';
    control.placeholder=field.set?t('Set · type a new one to replace it'):t('Not set');
    if(field.max_length)control.maxLength=field.max_length;
   }else{
    control=el('input');control.type=field.type==='number'?'number':'text';control.value=field.value==null?'':String(field.value);
    if(field.type==='number'){if(field.minimum!=null)control.min=String(field.minimum);if(field.maximum!=null)control.max=String(field.maximum);control.step=field.integer?'1':'any';}
    else if(field.max_length)control.maxLength=field.max_length;
    control.oninput=checkRequired;
   }
   if(field.type==='list')control.oninput=checkRequired;
   controls.push({field,control,read});return control;
  };
  /** Fields in their places: a group's in one row of a table, the rest one under another. A section that can't be
   * used now (`unavailable`: its tool isn't installed) can't be switched on. */
  function layout(fields,into,state){
  const groups=new Map(),single=[];
  // A field that names its list's entry (a cloud vendor's key) is drawn in that entry's fields, never on its own: made
  // first, so the entry the list chooses at once already has it.
  for(const field of fields)if(field.in_entry)(inEntry[field.in_entry.records]||(inEntry[field.in_entry.records]=[])).push({field,label:labelled(field,state)});
  for(const field of fields){
   if(field.in_entry)continue;
   if(field.group){if(!groups.has(field.group.id))groups.set(field.group.id,{group:field.group,fields:[]});groups.get(field.group.id).fields.push(field);}
   else single.push(field);
  }
  if(groups.size){
   const answering=id=>found[id]&&found[id].state&&found[id].state!=='off'?0:1;
   // list-detail: none, one row of fields per model server in the component's settings form
   const table=el('table','mm-groups');
   for(const id of [...groups.keys()].sort((a,b)=>answering(a)-answering(b))){
    const {group,fields}=groups.get(id),tr=el('tr');tr.dataset.state=found[id]&&found[id].state||'';
    const cells=[el('td','mm-group-name',group.name)];
    for(const field of fields){
     const control=make(field),cell=el('td');control.setAttribute('aria-label',group.name+' · '+fieldName(field));
     if(field.type==='boolean'){const label=el('label','mm-check');label.append(control,el('span',null,field.name));cell.append(label);cells.unshift(cell);}
     else{control.title=field.name;cell.append(control);cells.push(cell);}
    }
    tr.append(...cells,el('td','mm-group-state',said(found[id],group.name)));table.append(tr);
   }
   into.append(table);
  }
  for(const field of single)into.append(labelled(field,state));
  // One whose entry isn't listed now (the component isn't running) stays on the tab, so it can still be set.
  for(const {field,label} of Object.values(inEntry).flat()){
   const listed=(details.records||{})[field.in_entry.records];
   if(fields.includes(field)&&!(Array.isArray(listed)&&listed.some(row=>Object.entries(field.in_entry.when)
     .every(([id,value])=>String(row&&row.values&&row.values[id]||'')===value))))into.append(label);
  }
  }
  /** One field of the form under its name, with its description, what the component found for it and the values it
   * suggests. */
  function labelled(field,state){
   // A folder's field holds buttons: a label around it would press the first one wherever it is clicked.
   // A folder's field and a list of entries hold buttons: a label around them would press the first one.
   const label=el(field.type==='folder'||field.type==='records'?'div':'label',field.type==='boolean'?'mm-field mm-check':field.type==='records'?'mm-records-field':'mm-field'),
    name=el('span',null,fieldName(field)),control=make(field);
   if(field.type==='records'&&field.section&&field.section.name===field.name)name.hidden=true;  // the tab names it
   if(field.required)name.title=t('Required');
   if(field.type==='boolean')label.append(control,name);else label.append(name,control);
   const hints=Array.isArray(suggested[field.id])?suggested[field.id]:[];
   if(field.type==='text'&&hints.length){
    // What the component found, to pick from; the box still takes any value.
    const pick=el('select');pick.setAttribute('aria-label',field.name);
    const first=el('option',null,t('Found: choose…'));first.value='';pick.append(first);
    for(const hint of hints){const node=el('option',null,hint);node.value=hint;pick.append(node);}
    pick.onchange=()=>{if(pick.value)control.value=pick.value;};label.append(pick);
   }
   if(field.description)label.append(el('small',null,field.description));
   const states=entries[field.id];
   if(field.type==='list'&&states&&Array.isArray(field.value)){
    // list-detail: none, what the component found at each address the field lists, under that field
    const list=el('ul','mm-entries');
    for(const value of field.value){const state=said(states[value],'');if(state)list.append(el('li',null,value+' · '+state));}
    if(list.children.length)label.append(list);
   }
   if(state&&state.state==='unavailable'&&field.type==='boolean'&&!control.checked){control.disabled=true;label.classList.add('mm-off');}
   return label;
  }
  // Tabs, when the fields name sections (General, a tab for each tool, Projects), each with what the component says of
  // it while it runs (its health details' `sections`).
  const sections=[];
  for(const field of row.settings||[])if(field.section&&!sections.some(item=>item.id===field.section.id))sections.push(field.section);
  if(sections.length){
   const bar=el('div','mm-tabs');bar.setAttribute('role','tablist');
   const states=details.sections||{};
   const panels=sections.map(section=>{
    const panel=el('div','mm-section'),state=states[section.id];panel.setAttribute('role','tabpanel');
    if(state&&(state.text||state.texts)){
     const line=el('p','mm-section-state',(state.texts&&state.texts[lang])||state.text||'');line.dataset.state=state.state||'';panel.append(line);
    }
    layout((row.settings||[]).filter(field=>field.section&&field.section.id===section.id),panel,state);
    return panel;
   });
   /* A coding consultant's settings (Codex's design, 2026-12-22): its tools (a section with its own On switch,
    * agent_environment) are its coding agents, chosen inside General under its own fields; the tabs are General,
    * Projects, Forum and Inbox. Every tool's controls stay on the page, so Save reads them all. */
   const panelOf=section=>panels[sections.indexOf(section)];
   const toolOf=section=>CONSULTANTS.has(row.id)&&(row.settings||[]).some(field=>field.id===section.id+'_on'&&field.type==='boolean');
   const tools=sections.filter(toolOf),tabbed=sections.filter(section=>!toolOf(section));
   const tabs=tabbed.map((section,index)=>{
    const node=el('button','mm-tab',section.name);node.type='button';node.setAttribute('role','tab');
    node.onclick=()=>showSection(index);return node;
   });
   function showSection(index){sectionAt=index;tabs.forEach((node,at)=>node.setAttribute('aria-selected',String(at===index)));tabbed.forEach((section,at)=>{panelOf(section).hidden=at!==index;});
    // A tab whose rows need fixing asks once it shows (after the form opens).
    Promise.resolve().then(()=>{for(const item of controls)if(item.askFix&&item.field.section&&item.field.section.id===tabbed[index].id)item.askFix();});}
   if(tools.length&&tabbed.length){
    const block=el('section','mm-agents'),picks=el('div','mm-agent-picks');picks.setAttribute('role','tablist');picks.setAttribute('aria-label',t('Coding agents'));
    // list-detail: none, the coding agents as a row of tabs over the chosen one's own settings, not a list of items
    const chips=tools.map(section=>{const node=el('button','mm-agent-pick'),dot=el('span','mm-dot'),state=el('small','mm-agent-state');
     node.type='button';node.setAttribute('role','tab');node.append(dot,el('span',null,section.name),state);node.onclick=()=>pickTool(section.id);return {section,node,dot,state};});
    picks.append(...chips.map(chip=>chip.node));
    block.append(el('h4',null,t('Coding agents')),picks,...tools.map(panelOf));
    panelOf(tabbed[0]).append(block);
    const pickTool=id=>{toolAt=id;chips.forEach(chip=>chip.node.setAttribute('aria-selected',String(chip.section.id===id)));tools.forEach(section=>{panelOf(section).hidden=section.id!==id;});};
    // Each agent says whether it's on, the default, or not installed, as its switches and the default menu say now.
    // One the component says can't answer here says why, as the Default environment menu does ("Antigravity · 尚未支援":
    // the words after its name, in the page's language), whatever its switch; a component that
    // doesn't say: Not installed while it is off.
    const cantAnswer=chip=>{
     const listed=((details.options||{}).default_environment||[]).find(option=>option&&option.value===chip.section.id&&option.disabled===true);
     if(!listed)return '';
     const said=String((listed.names&&listed.names[lang])||listed.name||'').trim(),named=chip.section.name+' · ';
     return said.startsWith(named)?said.slice(named.length):said;
    };
    const sayTools=()=>{
     const chosen=controls.find(item=>item.field.id==='default_environment');
     chips.forEach(chip=>{
      const on=controls.find(item=>item.field.id===chip.section.id+'_on'),now=(details.sections||{})[chip.section.id];
      const why=cantAnswer(chip),live=!why&&!!(on&&on.control.checked),word=now&&now.state==='unavailable'&&!live?'Not installed':!live?'Off'
       :chosen&&chosen.control.value===chip.section.id?'Default':'On';
      chip.state.textContent=why||t(word);chip.dot.setAttribute('data-state',live?'running':'stopped');
     });
    };
    if(typeof form.addEventListener==='function')form.addEventListener('change',sayTools);
    pickTool((tools.find(section=>section.id===toolAt)||tools[0]).id);sayTools();
   }
   bar.append(...tabs);form.append(bar,...tabbed.map(panelOf));form.classList.add('mm-sectioned');showSection(tabbed[sectionAt]?sectionAt:0);
  }else layout(row.settings||[],form);
  const valueOf=({field,control,read})=>read?read():field.type==='boolean'?control.checked
   :field.type==='list'?String(control.value||'').split('\n').map(line=>line.trim()).filter(Boolean)
   :field.type==='number'?(String(control.value).trim()===''?field.default:Number(control.value)):control.value;
  // What the form holds now, to tell whether the person changed something; an empty value and one never set are alike.
  const valuesNow=()=>JSON.stringify(controls.map(item=>item.entries?item.entries.map(entry=>entry.values):item.field.type==='secret'?item.control.value:valueOf(item)),
   (key,value)=>value===''||Array.isArray(value)&&!value.length?undefined:value);
  const running=RUNNING_STATES.includes(row.state);
  // Wanted and waiting for them (the manager starts it once they are saved), or Start or Install asked for it.
  const starting=!running&&(how.start||row.state==='needs_settings'&&!!(row.process&&row.process.waiting));
  const problem=el('p','mm-error');problem.setAttribute('role','alert');problem.hidden=true;
  const needed=el('p','mm-note mm-needed');needed.hidden=true;
  const save=button(running?'Save and restart':starting?'Save and start':'Save',async()=>{
   const values={};for(const item of controls)if(item.field.type!=='secret'||item.control.value)values[item.field.id]=valueOf(item);
   save.disabled=true;problem.hidden=true;begun=true;say('');
   if(running||starting){asked.set(row.id,{kind:running?'restart':'start'});render(rows);}
   try{
    const answer=await call('mas_settings',{component:row.id,values});
    // A stopped one Start asked for: the manager starts it only when it was already wanted.
    if(starting&&answer&&answer.state==='stopped')await call('mas_start',{component:row.id});
    if(here())closeModal();say(()=>running?t('{0} restarts with the new settings.',current(row).name):t('Settings saved'));
   }catch(error){
    // Closed while it waited: the form is gone, so the refusal shows on the status line.
    const refused=()=>refusal(errorText(error.message),row,t);
    if(here()){problem.textContent=refused();problem.hidden=false;}else say(refused,true);
   }
   finally{if(asked.delete(row.id))render(rows);if(here())checkRequired();}
   await load();
  });
  const cancel=button('Cancel',closeModal);
  // What is still empty of what it requires: Save waits until each is filled.
  /** A row of an entry's own list with none of its required choices made yet: it asks for nothing and isn't saved. */
  function blankRow(sub,one){
   const needs=sub.fields.filter(part=>part.required);
   return needs.length>0&&needs.every(part=>[undefined,null,''].includes(one&&one[part.id]));
  }
  function checkRequired(){
   const empty=controls.filter(item=>item.field.required&&[undefined,null,''].includes(Array.isArray(valueOf(item))?valueOf(item)[0]:valueOf(item)))
    .map(item=>item.field.name);
   for(const item of controls)if(item.entries)for(const entry of item.entries)for(const sub of item.field.fields){
    if(sub.required&&[undefined,null,''].includes(entry.values[sub.id]))empty.push(item.title(entry)+' · '+sub.name);
    if(sub.type==='records')(entry.values[sub.id]||[]).forEach((one,at)=>{if(!blankRow(sub,one))for(const part of sub.fields)
     if(part.required&&[undefined,null,''].includes(one[part.id]))empty.push(item.title(entry)+' · '+sub.name+' '+(at+1)+' · '+part.name);});
   }
   save.disabled=!!empty.length;
   needed.textContent=empty.length?t('Choose {0} before {1} starts.',empty.join(', '),row.name):'';
   needed.hidden=!empty.length;
  }
  /** A choice's options in its menu; a value saved before that isn't offered now still shows, so nothing changes by
   * itself: by its value, or, for one the component lists (an id behind a name), as not listed now. With no option at
   * all the menu says so. */
  function fillChoice(select,field,options,value){
   const shown=[...options];
   if(value&&!shown.some(option=>option.value===value))
    shown.unshift({value,name:field.options_from&&field.options_from.source==='component'?t('Not listed now'):value});
   // An option offered but not ready to choose (a session whose inbox watch is older) shows, greyed out, with why.
   // One with a `group` shows under that heading, the place it comes from (pickers choose the place first: one menu
   // in two layers); those with none come first.
   const loose=[],groups=new Map();
   for(const option of shown){
    const node=el('option',null,option.value===''&&!option.name?t('Default'):option.name);node.value=option.value;
    if(option.disabled===true&&option.value!==value)node.disabled=true;
    const heading=typeof option.group==='string'&&option.group?option.group:'';
    if(!heading){loose.push(node);continue;}
    if(!groups.has(heading)){const group=el('optgroup');group.label=heading;group.setAttribute('label',heading);groups.set(heading,group);}
    groups.get(heading).append(node);
   }
   select.replaceChildren(...loose,...groups.values());
   if(!shown.length){const none=el('option',null,t('Nothing to choose here yet.'));none.value='';select.append(none);}
   select.value=value==null?'':value;
   select.disabled=!shown.length;
  }
  /** The options a choice lists from this computer, for the values the form holds now (a project's branches follow
   * the folder chosen). The menu counts its seconds while it waits. */
  async function listChoice(item,refresh=false){
   // The value kept is the entry's own, or the menu's; while it waits the menu still holds it (its counting line's value).
   const {field,control}=item,keep=item.entry?String(item.entry.values[field.id]??''):control.value,started=Date.now();let timer=0;
   const tick=()=>{const line=el('option',null,t('Reading this computer… {0} s',Math.floor((Date.now()-started)/1000)));line.value=keep;
    control.replaceChildren(line);timer=setTimeout(tick,1000);};
   control.disabled=true;tick();
   const values={};
   if(item.entry)Object.assign(values,item.entry.values);  // an entry's choice: that entry's values
   else for(const other of controls)if(other.field.type!=='secret'&&other!==item&&!other.entries)values[other.field.id]=valueOf(other);
   // A row holding a choice (a channel) but not the one it follows (its forum, saved before that was asked): every option
   // is listed, and the one it holds says which it follows.
   const follows=field.options_from&&field.options_from.by,unfollowed=!!(item.rows&&follows&&!values[follows]&&keep);
   if(unfollowed)delete values[follows];
   let untouched=false;
   try{
    const asked=item.entry?{component:row.id,field:item.records.id,item:item.path||field.id,values,language:lang}:{component:row.id,field:field.id,values,language:lang};
    if(refresh)asked.refresh=true;  // Refresh: the component reads again now what it lists
    const answer=await optionsOf(asked);let options=answer.options||[];
    // Closed while it waited: the form is gone (off the page, and forgotten on a long-open page), so nothing of it is touched.
    if(!here()){clearTimeout(timer);return;}
    untouched=valuesNow()===asOpened;
    if(item.seen)item.seen(options);  // a rows table filtered by this column learns its options' groups
    const held=unfollowed&&options.find(option=>option.value===keep);
    if(held&&held.when&&held.when[follows]){
     item.entry.values[follows]=held.when[follows];
     const peer=item.peers&&item.peers.get(follows);if(peer&&!peer.control.disabled)peer.control.value=held.when[follows];
     options=options.filter(option=>!option.when||option.when[follows]===held.when[follows]);
    }
    if(item.entry&&item.records.title===field.id){const owner=controls.find(other=>other.field===item.records);
     if(owner&&owner.names){for(const option of options)owner.names[option.value]=option.name;owner.named=true;}
     // Each is listed once: an entry's menu leaves out what the other entries hold (a session already set up).
     if(owner&&owner.entries){const taken=new Set(owner.entries.filter(other=>other!==item.entry).map(other=>String(other.values[field.id]||'')));
      options=options.filter(option=>option.value===keep||!taken.has(option.value));}}
    // The entry's value now: another menu of the row may have filled it in meanwhile (its forum).
    clearTimeout(timer);fillChoice(control,field,options,item.entry?String(item.entry.values[field.id]??''):keep);
    // A row's menu following one not chosen yet says to choose that first (its forum).
    const first=item.peers&&follows&&!item.entry.values[follows]&&item.peers.get(follows);
    if(first&&!options.length&&control.children[0])control.children[0].textContent=t('Choose the {0} first.',first.field.name);
    // A row's menu with nothing chosen yet (a channel just added, or its forum unknown) says to choose one.
    if(item.rows&&options.length&&control.value===''&&!options.some(option=>option.value==='')){
     const pick=el('option',null,t('Choose…'));pick.value='';control.replaceChildren(pick,...control.children);control.value='';}
    // The branch saved for another project isn't one this project has: its first branch instead.
    if(keep&&field.options_from.source==='git_branches'&&!(answer.options||[]).some(option=>option.value===keep)&&(answer.options||[]).length)
     fillChoice(control,field,answer.options,answer.options[0].value);
   }catch(error){clearTimeout(timer);if(!here())return;untouched=untouched||valuesNow()===asOpened;fillChoice(control,field,field.options||[],keep);problem.textContent=errorText(error.message);problem.hidden=false;}
   if(item.entry)item.entry.values[field.id]=control.value;
   if(untouched)asOpened=valuesNow();  // what the listing filled in by itself is no change of the person's
   checkRequired();
  }
  function showFolder(item){
   const {field,path,choose,clear}=item;
   // The path's end shows when it is too long (right to left, with a left-to-right mark keeping its own order).
   path.textContent=item.value?'\u200e'+item.value:field.required?t('Not chosen'):t('Its own folder');
   path.title=item.value||'';path.className='mm-folder-path'+(item.value?'':' mm-unset');
   choose.textContent=t(item.value?'Change…':'Choose…');clear.hidden=!item.value;
  }
  function setFolder(item,value){
   // A refusal of the folder saved before is gone with it, as when Clear takes it away (#915).
   problem.hidden=true;
   item.value=value;if(item.entry)item.entry.values[item.field.id]=value;showFolder(item);checkRequired();
   if(item.changed)item.changed();
   // Choices listed from this folder (its project's branches) follow it.
   for(const other of item.siblings||controls)if(other.field.options_from&&other.field.options_from.folder===item.field.id)listChoice(other);
  }
  /** A list of entries of the same fields (a component's projects): the list beside the chosen entry's fields, with
   * Add and Remove. Each folder is chosen in the folder browser and each choice is a menu, as in the form. */
  function makeRecords(field){
   const control=el('div','mm-records');let made=0;
   // An entry's own list (a session's channels) is its own copy, never the default's or the saved value's.
   const copied=values=>Object.fromEntries(Object.entries(values).map(([id,value])=>[id,Array.isArray(value)?value.map(one=>(one&&typeof one==='object'?{...one}:one)):value]));
   const blank=()=>copied(Object.fromEntries(field.fields.map(sub=>[sub.id,sub.default])));
   // A listed records' entries are the ones the component lists while it runs (a consultant's inbox sessions): their
   // session and app stay, what they say of themselves shows above their fields, and only those changed are saved.
   const listing=field.listed?(Array.isArray((details.records||{})[field.id])?details.records[field.id]:null):undefined;
   const entries=listing?listing.map(row=>{const values=copied({...blank(),...(row&&row.values||{})});
     // One the component can fix when the owner asks (`fix`: a watch of an older version): what is wrong, what fixing
     // does, and whether it was asked before (prompits.components.health).
     const fix=row.fix&&typeof row.fix==='object'&&typeof row.fix.id==='string'&&typeof row.fix.key==='string'?
      {id:row.fix.id,key:row.fix.key,text:String(row.fix.texts&&row.fix.texts[lang]||row.fix.text||''),
       action:String(row.fix.actions&&row.fix.actions[lang]||row.fix.action||''),asked:Number(row.fix.asked)||0}:null;
     return {key:'e'+(made++),values,base:JSON.stringify(values),fixed:true,name:String(row.name||''),fix,
      state:String(row.states&&row.states[lang]||row.state||''),locked:Array.isArray(row.locked)?row.locked:[]};}):
    listing===null?[]:(Array.isArray(field.value)?field.value:[]).map(values=>({key:'e'+(made++),values:copied({...blank(),...values})}));
   // An entry's own row with nothing chosen yet (a channel just added) is left out when saved.
   const chosen=values=>Object.fromEntries(Object.entries(values).map(([id,value])=>{const sub=field.fields.find(one=>one.id===id);
    return [id,sub&&sub.type==='records'&&Array.isArray(value)?value.filter(one=>!blankRow(sub,one)):value];}));
   // An entry listed by a choice (a forum's channel) is listed by the choice's name, never by its value.
   const titled=field.fields.find(sub=>sub.id===field.title&&sub.type==='choice');
   const item={field,control,entries,names:Object.fromEntries(((titled&&titled.options)||[]).map(option=>[option.value,option.name])),
    read:()=>listing?item.entries.filter(entry=>JSON.stringify(entry.values)!==entry.base).map(entry=>copied(entry.values)):
     listing===null?(Array.isArray(field.value)?field.value:[]):item.entries.map(entry=>chosen(copied(entry.values))),
    // An entry with no name yet is listed by its folder's last part, else as a new one.
    title:entry=>{if(entry.fixed)return entry.name||t('Not listed now');const named=String(entry.values[field.title]||'').trim();
     if(named&&titled)return item.names[named]||t(item.named?'Not listed now':'Reading…');if(named)return named;
     const folder=field.fields.find(sub=>sub.type==='folder'&&entry.values[sub.id]);
     return folder?String(entry.values[folder.id]).replace(/[\\/]+$/,'').split(/[\\/]/).pop()||t('New entry'):t('New entry');},
    // Its folder under its name, where the name alone doesn't tell it apart: no name of its own, or another entry
    // listed the same (#820: two projects listed as consultant-demo).
    where:entry=>{const folder=field.fields.find(sub=>sub.type==='folder'&&entry.values[sub.id]);if(!folder||entry.fixed)return '';
     const named=String(entry.values[field.title]||'').trim(),title=item.title(entry);
     return !named||item.entries.some(other=>other!==entry&&item.title(other)===title)?String(entry.values[folder.id]):'';}};
   // A list grouped by one of its choices (forum sessions by app): a heading for each option, in the options' order.
   const grouping=field.group_by&&field.fields.find(sub=>sub.id===field.group_by&&sub.type==='choice');
   const group=grouping?entry=>{const value=String(entry.values[grouping.id]??''),options=grouping.options||[],
     at=options.findIndex(option=>option.value===value);
    return {key:value,label:at<0?(value||t('Other')):options[at].name,rank:at<0?options.length:at};}:undefined;
   const before=was&&was.records[field.id];
   const ld=kit.mountListDetail(control,{name:'settings-'+field.id,label:field.name,locale:context.locale,filter:t('Filter'),
    ...(before?{start:before.list,sort:before.list.sort}:{}),
    columns:[{key:'title',label:field.name,text:item.title},
     ...(field.fields.some(sub=>sub.type==='folder')?[{key:'where',label:t('Folder'),text:item.where,below:true}]:[])],key:entry=>entry.key,search:entry=>Object.values(entry.values).join(' '),group,
    empty:t(listing===null?'They are listed while it runs.':field.listed?'None yet.':'None yet: Add one.'),none:t('Nothing matches.'),
    detail:(entry,pane)=>drawEntry(item,entry,pane)});
   const add=button('Add',()=>{
    if(item.entries.length>=field.max_items)return;
    const entry={key:'e'+(made++),values:blank()};item.entries.push(entry);ld.update(item.entries);ld.select(entry.key);refresh();
   });
   function refresh(){add.disabled=item.entries.length>=field.max_items;add.title=add.disabled?t('At most {0}',field.max_items):'';checkRequired();}
   item.ld=ld;item.refresh=refresh;if(!field.listed)ld.panes.extra.append(add);ld.update(item.entries);
   // Rows it can fix that were never asked: the owner is asked once, when the tab that holds them shows.
   if(listing&&!fixAsked.has(field.id)&&item.entries.some(entry=>entry.fix&&!entry.fix.asked))
    item.askFix=()=>{item.askFix=null;fixAsked.add(field.id);askFix(item,item.entries.filter(entry=>entry.fix&&!entry.fix.asked));};
   const first=before&&item.entries.find(entry=>String(entry.values[field.title]??'')===before.title)||item.entries[0];
   if(first)ld.select(first.key);
   if(titled&&titled.options_from&&!titled.options_from.folder&&!field.listed)  // the names of the choices the entries are listed by
    optionsOf({component:row.id,field:field.id,item:titled.id,values:{},language:lang})
     .then(answer=>{for(const option of answer.options||[])item.names[option.value]=option.name;},()=>{})
     .finally(()=>{item.named=true;ld.update(item.entries,{detail:false});});
   controls.push(item);Promise.resolve().then(refresh);return control;
  }
  function drawEntry(item,entry,pane){
   const siblings=[],box=el('div','mm-entry');
   // Fields that name their part (Codex's design, 2026-12-22): the entry's name over them, its group (app) beside it,
   // and each part a card under its heading.
   const parted=item.field.fields.some(sub=>sub.part);let part=null,partBox=box,headName=null;
   const renamed=()=>{item.ld.update(item.entries,{detail:false});if(headName)headName.textContent=item.title(entry);checkRequired();};
   if(parted){
    const head=el('header','mm-entry-head');headName=el('h3',null,item.title(entry));head.append(headName);
    const grouping=item.field.group_by&&item.field.fields.find(sub=>sub.id===item.field.group_by);
    const option=grouping&&(grouping.options||[]).find(one=>one.value===entry.values[grouping.id]);
    if(option)head.append(el('span','mm-badge',option.name));
    box.append(head);
   }
   if(entry.fixed&&entry.state)box.append(el('p','mm-entry-state',entry.state));
   if(entry.fixed&&entry.fix){
    const line=el('div','mm-entry-fix');line.append(el('span',null,entry.fix.text));
    // The button says what fixing does; once asked, it asks again.
    const again=button(entry.fix.asked?'Ask again':'Solve now',()=>askFix(item,[entry]),entry.fix.asked?'':'mm-primary');
    if(!entry.fix.asked&&entry.fix.action)again.textContent=entry.fix.action;
    line.append(again);
    box.append(line);
   }
   // list-detail: none, one entry's own fields under their parts' headings, not items to choose
   for(const sub of item.field.fields){
    if(parted&&sub.part&&(!part||part.id!==sub.part.id)){part=sub.part;partBox=el('section','mm-part');partBox.append(el('h4',null,sub.part.name));box.append(partBox);}
    const holder=el(sub.type==='folder'||sub.type==='records'?'div':'label',sub.type==='boolean'?'mm-field mm-check':'mm-field'),name=el('span',null,fieldName(sub));
    if(parted&&sub.type==='records'&&sub.part)name.hidden=true;  // its part names it
    let control;
    if(entry.fixed&&(sub.id===item.field.title||sub.id===item.field.group_by)){
     // A listed entry's session and app are what the component listed: shown, never changed.
     const option=(sub.options||[]).find(one=>one.value===entry.values[sub.id]);name.textContent=sub.name;
     control=el('span','mm-fixed',sub.id===item.field.title?entry.name:option?option.name:String(entry.values[sub.id]||''));
    }else if(sub.type==='records'){
     control=drawRows(item,entry,sub,siblings);
    }else if(sub.type==='folder'){
     control=el('div','mm-folder');
     const path=el('span','mm-folder-path'),choose=button('Choose…',()=>browse(one)),clear=button('Clear',()=>setFolder(one,''));
     const one={field:sub,control,path,choose,clear,value:entry.values[sub.id]||'',entry,records:item.field,siblings,changed:renamed};
     control.append(path,choose);if(!sub.required)control.append(clear);siblings.push(one);showFolder(one);
    }else if(sub.type==='choice'){
     control=el('select');fillChoice(control,sub,sub.options||[],entry.values[sub.id]);
     const one={field:sub,control,entry,records:item.field};siblings.push(one);
     control.onchange=()=>{entry.values[sub.id]=control.value;if(sub.id===item.field.title)renamed();checkRequired();
      // A choice whose options follow this one (a session listed for the app chosen) is listed again.
      for(const other of siblings)if(other.field.options_from&&other.field.options_from.by===sub.id){
       if(!other.path){other.control.value='';entry.values[other.field.id]='';}listChoice(other);}
      if(item.field.fields.some(other=>other.options_from&&other.options_from.by===sub.id))renamed();};
    }else if(sub.type==='boolean'){
     control=el('input');control.type='checkbox';control.checked=entry.values[sub.id]===true;
     control.onchange=()=>{entry.values[sub.id]=control.checked;};
    }else{
     control=el('input');control.type=sub.type==='number'?'number':'text';control.value=entry.values[sub.id]==null?'':String(entry.values[sub.id]);
     if(sub.max_length)control.maxLength=sub.max_length;
     control.oninput=()=>{entry.values[sub.id]=sub.type==='number'?(control.value.trim()===''?sub.default:Number(control.value)):control.value;
      if(sub.id===item.field.title)renamed();else checkRequired();};
    }
    if(entry.fixed&&entry.locked.includes(sub.id)&&['INPUT','SELECT'].includes(control.tagName)){control.disabled=true;holder.classList.add('mm-off');}
    if(sub.type==='boolean')holder.append(control,name);else holder.append(name,control);
    if(sub.description)holder.append(el('small',null,sub.description));
    partBox.append(holder);
   }
   // The form's own fields that belong to this entry (its key), under its fields.
   for(const {field,label} of inEntry[item.field.id]||[])
    if(Object.entries(field.in_entry.when).every(([id,value])=>String(entry.values[id]??'')===value))box.append(label);
   if(entry.fixed){pane.replaceChildren(box);return;}  // a listed entry is neither added nor removed here
   const remove=button('Remove',()=>{
    item.entries=item.entries.filter(other=>other!==entry);item.ld.update(item.entries);
    if(item.entries.length)item.ld.select(item.entries[0].key);item.refresh();
   });
   const bar=el('div','mm-entry-bar');bar.append(remove);box.append(bar);
   pane.replaceChildren(box);
   // The entry's own list lists its menus as it draws them.
   for(const one of siblings)if(one.field.type==='choice'&&one.field.options_from&&!one.rows)listChoice(one);
  }
  /** An entry's own list (a session's channels, each with its mode): a small table in the entry's fields, a row for
   * each with a menu for each choice and Remove, and Add under it. */
  /** Asks the owner whether to fix these rows now (their `fix`): a box over the form naming each, what is wrong and
   * what fixing does. Solve now asks the component (`mas_setting_fix`), shows what it did and redraws the rows; Later
   * leaves them as they are (each row's own button asks again). Alvin, 2026-12-19: "it should popup a dialog to ask user
   * if want to solve now, not just display it". */
  function askFix(item,pending){
   if(!pending.length||modalBox.querySelector('.mm-ask'))return;
   fixing={field:item.field.id,keys:pending.map(entry=>entry.fix.key)};
   const cover=el('div','mm-ask'),box=el('section','mm-ask-box');box.setAttribute('role','alertdialog');
   box.setAttribute('aria-label',t('Solve now?'));
   const title=el('h4',null,t('Solve now?')),body=el('div','mm-ask-body');
   // Rows with the same thing wrong are named under it once, then what fixing does.
   const groups=new Map();
   for(const entry of pending){const key=entry.fix.text+'\n'+entry.fix.action;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(entry);}
   for(const entries of groups.values()){
    // list-detail: none, the few rows the owner is asked to fix now, by name under what is wrong with them
    const list=el('ul','mm-ask-list');for(const entry of entries)list.append(el('li',null,entry.name));
    body.append(el('p',null,entries[0].fix.text),list,el('p','mm-note',t('Solve now: {0}.',entries[0].fix.action)));
   }
   const note=el('p','mm-note');note.hidden=true;
   const close=()=>{fixing=null;cover.remove();};
   const later=button('Later',close),solve=button('Solve now',async()=>{
    begun=true;solve.disabled=true;later.disabled=true;note.hidden=false;note.classList.remove('mm-error');
    const started=Date.now();let ticking=0;
    const tick=()=>{note.textContent=t('Solving… {0} s',Math.floor((Date.now()-started)/1000));ticking=setTimeout(tick,1000);};tick();
    const said=[];
    try{
     for(const id of [...new Set(pending.map(entry=>entry.fix.id))]){
      const answer=await call('mas_setting_fix',{component:row.id,field:item.field.id,fix:id,
       rows:pending.filter(entry=>entry.fix.id===id).map(entry=>entry.fix.key),language:lang});
      said.push(...(answer&&Array.isArray(answer.said)?answer.said.map(String):[]));
     }
     const now=Date.now()/1000;
     for(const entry of pending){
      entry.fix.asked=now;
      // What it did for this row, said without the row's own name.
      const line=said.find(text=>text.startsWith(entry.name));
      if(line)entry.state+=' '+line.slice(entry.name.length).replace(/^[：:]\s*/,'');
     }
     clearTimeout(ticking);title.textContent=t('Done');note.hidden=true;
     // list-detail: none, a line for each row fixed, as the component said it
     const done=el('ul','mm-ask-list');for(const line of said)done.append(el('li',null,line));
     body.replaceChildren(done);buttons.replaceChildren(button('Close',close,'mm-primary'));
     item.ld.update(item.entries);
    }catch(error){clearTimeout(ticking);note.textContent=errorText(error.message);note.classList.add('mm-error');solve.disabled=false;later.disabled=false;}
   },'mm-primary');
   const buttons=el('div','mm-ask-buttons');buttons.append(solve,later);
   box.append(title,body,note,buttons);
   cover.append(box);modalBox.append(cover);
  }
  function drawRows(item,entry,sub,siblings){
   // list-detail: none, an entry's own short list of values (a channel and its mode), edited in place in its detail
   const box=el('div','mm-rows'),rows=entry.values[sub.id]=Array.isArray(entry.values[sub.id])?entry.values[sub.id]:[];
   const table=el('table','mm-rows-table'),head=el('tr');
   for(const part of sub.fields)head.append(el('th',null,fieldName(part)));
   head.append(el('th'));table.append(head);
   const add=button('Add',()=>{if(rows.length>=sub.max_items)return;
    rows.push(Object.fromEntries(sub.fields.map(part=>[part.id,part.default])));draw();checkRequired();});
   const none=el('p','mm-note',t('None yet: Add one.'));
   // Refresh: the component reads again now what these menus list (a forum's channel just added), then each is listed.
   const listedHere=sub.fields.filter(part=>part.type==='choice'&&part.options_from&&part.options_from.source==='component');
   const refresh=button('Refresh',async()=>{
    refresh.disabled=true;
    const mine=siblings.filter(one=>one.rows===rows&&one.field.options_from&&one.field.options_from.source==='component');
    try{
     if(mine.length){await listChoice(mine[0],true);await Promise.all(mine.slice(1).map(one=>listChoice(one)));}
     else await optionsOf({component:row.id,field:item.field.id,
      item:sub.id+'.'+listedHere[0].id,values:{},language:lang,refresh:true});
     await readGroups();
    }catch(error){problem.textContent=errorText(error.message);problem.hidden=false;}
    refresh.disabled=false;
   });
   // A filter above the rows by the heading (`group`) of one column's options, the place each comes from, when the
   // records name that column (`filter_by`). It is the form's own, never saved. With `filter_connect`, its last item,
   // Other site…, connects this computer to one more site, as Sharing's Plaza section does.
   const by=sub.filter_by?sub.fields.find(part=>part.id===sub.filter_by&&part.type==='choice'):null;
   const shownKey=item.field.id+'.'+sub.id+'.'+String(entry.values[item.field.title]??'');
   const OTHER='\u0000other',groupOf=new Map();let showing=again&&rowsShown.get(shownKey)||'',shownRows=[],polls=0,polling=0,typed='';
   const filter=by?el('select','mm-rows-filter'):null,filterBar=el('div','mm-rows-bar mm-rows-filterbar');
   const filtered=el('p','mm-note mm-rows-empty'),connect=el('div','mm-rows-connect');filtered.hidden=true;connect.hidden=true;
   function drawFilter(){
    if(!filter)return;
    const headings=[...new Set(groupOf.values())];
    if(showing&&showing!==OTHER&&!headings.includes(showing))headings.push(showing);
    const choices=[['',t('All sites')],...headings.map(heading=>[heading,heading]),...(sub.filter_connect?[[OTHER,t('Other site…')]]:[])];
    filter.replaceChildren(...choices.map(([value,name])=>{const node=el('option',null,name);node.value=value;return node;}));
    filter.value=showing;
   }
   // The rows of the heading chosen; a row not chosen yet shows under every heading, one whose value isn't listed now
   // (saved before) only under All.
   function applyFilter(){
    if(!by)return;
    let count=0;const heading=showing===OTHER?'':showing;
    for(const [one,tr] of shownRows){const value=String(one[by.id]??'');
     tr.hidden=!!heading&&!!value&&groupOf.get(value)!==heading;if(!tr.hidden)count++;}
    filtered.textContent=t('None for {0}.',heading);filtered.hidden=!(heading&&rows.length&&!count);
   }
   const learn=options=>{let changed=false;
    for(const option of options||[])if(option&&typeof option.group==='string'&&option.group&&groupOf.get(option.value)!==option.group){
     groupOf.set(option.value,option.group);changed=true;}
    if(changed){drawFilter();applyFilter();}};
   async function readGroups(){
    if(!by||!by.options_from||by.options_from.source!=='component')return;
    try{learn((await optionsOf({component:row.id,field:item.field.id,item:sub.id+'.'+by.id,values:{},language:lang})).options);}
    catch(error){/* the menus say why */}
   }
   if(filter){
    filter.setAttribute('aria-label',t('Filter by site'));
    filter.onchange=()=>{showing=filter.value;rowsShown.set(shownKey,showing);connect.hidden=showing!==OTHER;if(connect.hidden)clearTimeout(polling);else address.focus();applyFilter();};
    drawFilter();filterBar.append(filter);
   }
   const address=el('input');address.type='text';address.maxLength=200;address.placeholder='https://';
   address.setAttribute('aria-label',t('Site address'));
   const go=button('Connect',()=>linkSite()),linkState=el('div','mm-share-row'),linkLine=el('div','mm-share-row');
   address.onkeydown=event=>{if(event.key==='Enter')go.click();};
   linkLine.append(...usedSites(address),address,go);connect.append(linkLine,linkState);
   const withScheme=value=>/^[a-z][a-z0-9+.-]*:\/\//i.test(value)?value:'https://'+value;
   const linkFor=(view,site)=>((view&&view.plaza&&view.plaza.links)||[]).find(link=>siteKey(link.site)===siteKey(withScheme(site)))||null;
   async function linkSite(again=false){
    const site=address.value.trim();
    if(!site){linkState.replaceChildren(el('small','mm-error',t('Give the site\'s address.')));return;}
    typed=site;go.disabled=true;clearTimeout(polling);polls=0;
    try{
     const view=await call('mas_devices',{language:lang}),link=linkFor(view,site);
     // An address this computer links to already (or is linking to) is never connected again.
     if(link&&link.state==='connected'&&!again){linkState.replaceChildren(el('small','mm-note',t('{0} is linked already.',link.site)));return;}
     showLink(link&&(link.state==='connecting'||link.state==='waiting')&&!again?view:await call('mas_plaza_connect',{site}));
    }catch(error){linkState.replaceChildren(el('small','mm-error',spoken(error.message)));}
    finally{go.disabled=false;}
   }
   /** The link's state as Sharing's Plaza section says it: connecting, Approve at the site (its link), waiting for the
    * site's owner, linked, or why it failed with Try again; asked again while it is on its way. */
   function showLink(view){
    clearTimeout(polling);
    const link=linkFor(view,typed),waiting=link&&link.waiting||{};
    if(link&&link.state==='connected'){linkState.replaceChildren(el('small','mm-note',t('Linked. Press Refresh to list what it offers.')));return;}
    if(link&&link.state!=='connecting'&&link.state!=='waiting'){
     linkState.replaceChildren(el('small','mm-error',spoken(link.error||'')),button('Try again',()=>linkSite(true)));return;}
    const site=link?link.site:withScheme(typed);
    const parts=[el('small','mm-note',waiting.step==='signin'?t('Approve this computer at {0}.',site)
     :waiting.step==='trust'?t('Waiting for the site owner to approve this computer.'):t('Connecting to {0}…',site))];
    if(waiting.url){
     const open=button(waiting.step==='signin'?'Approve':'Open',()=>{
      Promise.resolve(typeof bridge.openLink==='function'?bridge.openLink(waiting.url):null).catch(error=>say(error.message));},'mm-primary');
     open.title=waiting.url;parts.push(open);
    }
    if(link&&link.error)parts.push(el('small','mm-error',spoken(link.error)));
    linkState.replaceChildren(...parts);
    // Asked again while it is on its way, until the form closes (at most ten minutes).
    if(polls++<200)polling=setTimeout(async()=>{
     if(connect.hidden||connect.isConnected===false)return;
     try{showLink(await call('mas_devices',{language:lang}));}catch(error){linkState.replaceChildren(el('small','mm-error',spoken(error.message)));}
    },3000);
   }
   function draw(){
    for(let at=siblings.length-1;at>=0;at--)if(siblings[at].rows===rows)siblings.splice(at,1);
    shownRows=[];
    // list-detail: none, the entry's own channels, each a row of menus edited in place
    table.replaceChildren(head,...rows.map(one=>{
     const tr=el('tr'),peers=new Map();
     for(const part of sub.fields){
      const td=el('td');let control;
      if(part.type==='choice'){
       control=el('select');fillChoice(control,part,part.options||[],one[part.id]);
       const listed={field:part,control,entry:{values:one},records:item.field,path:sub.id+'.'+part.id,rows,peers};
       if(by&&part.id===by.id)listed.seen=learn;  // its options' headings fill the filter
       peers.set(part.id,listed);siblings.push(listed);
       control.onchange=()=>{one[part.id]=control.value;
        // A menu following this one (a forum's channels) is listed again for the value chosen.
        for(const [id,other] of peers)if(other.field.options_from&&other.field.options_from.by===part.id){one[id]='';listChoice(other);}
        checkRequired();};
      }else if(part.type==='boolean'){
       control=el('input');control.type='checkbox';control.checked=one[part.id]===true;control.onchange=()=>{one[part.id]=control.checked;};
      }else{
       control=el('input');control.type=part.type==='number'?'number':'text';control.value=one[part.id]==null?'':String(one[part.id]);
       if(part.max_length)control.maxLength=part.max_length;
       control.oninput=()=>{one[part.id]=part.type==='number'?(control.value.trim()===''?part.default:Number(control.value)):control.value;checkRequired();};
      }
      control.setAttribute('aria-label',fieldName(part));td.append(control);tr.append(td);
     }
     // Each listed menu is listed once. One that holds a value but not the one it follows (a channel saved before its
     // forum was asked) is listed first, and says which it follows; the one it follows is listed after it.
     const later=new Map();
     for(const [id,other] of peers){const by=other.field.options_from&&other.field.options_from.by;
      if(by&&peers.has(by)&&!one[by]&&one[id])later.set(by,other);}
     for(const [id,listed] of peers){
      if(!listed.field.options_from||later.has(id))continue;
      const lead=[...later].find(([,other])=>other===listed);
      const asked=listChoice(listed);if(lead)asked.then(()=>listChoice(peers.get(lead[0])));
     }
     const drop=button('✕',()=>{rows.splice(rows.indexOf(one),1);draw();checkRequired();});
     drop.title=t('Remove');drop.setAttribute('aria-label',t('Remove'));drop.className='mm-row-drop';
     const td=el('td');td.append(drop);tr.append(td);shownRows.push([one,tr]);return tr;
    }));
    table.hidden=!rows.length;none.hidden=!!rows.length;
    add.disabled=rows.length>=sub.max_items;add.title=add.disabled?t('At most {0}',sub.max_items):'';
    applyFilter();
   }
   const bar=el('div','mm-rows-bar');bar.append(add);if(listedHere.length)bar.append(refresh);
   draw();if(filter){box.append(filterBar,connect);readGroups();}
   box.append(table,filtered,none,bar);return box;
  }
  /** The folder browser, in place of the form: one folder's subfolders (a git project marked), Up, the places to start
   * from, and Use this folder for the one open. Opening a folder asks the manager (`mas_folders`) and counts its
   * seconds while it waits. */
  function browse(item){
   let shown=null,filter='',reads=0,ticking=0;
   const where=el('div','mm-browser-where'),up=button('Up',()=>shown&&shown.parent&&open(shown.parent));
   const places=el('select');places.setAttribute('aria-label',t('Places'));
   places.onchange=()=>{if(places.value)open(places.value);};
   const find=el('input');find.type='search';find.placeholder=t('Filter folders');find.setAttribute('aria-label',t('Filter folders'));
   find.oninput=()=>{filter=find.value.trim().toLowerCase();draw();};
   // Hidden folders too: the open folder is read again with them, and the filter then finds them.
   const hiddenLine=el('label','mm-share mm-browser-hidden'),hiddenBox=el('input');hiddenBox.type='checkbox';hiddenBox.checked=showHidden;
   hiddenLine.append(hiddenBox,t('Show hidden folders'));
   hiddenBox.onchange=()=>{showHidden=hiddenBox.checked;hiddenTouched=true;keepHidden();again();};
   const again=()=>open(shown?shown.path:item.value||'',true);
   hiddenArrived=()=>{if(browser.hidden||hiddenBox.checked)return;hiddenBox.checked=true;again();};
   // list-detail: none, a folder browser: the open folder's subfolders, each opened by a click (no detail to show)
   const list=el('div','mm-browser-list');list.setAttribute('role','list');
   const note=el('p','mm-note');
   const bar=el('div','mm-browser-bar');bar.append(up,places,find,hiddenLine);
   const use=button('Use this folder',()=>{if(shown){setFolder(item,shown.path);done();}});
   const back=button('Back',done);
   browser.replaceChildren(el('h4',null,t('Choose a folder')+' · '+item.field.name),bar,where,list,note);
   // Where the form was scrolled to, so it comes back there and not at its top (#1056).
   const scrolledTo=['.mm-modal-body','.mm-section'].flatMap(selector=>[...root.querySelectorAll(selector)]).map(node=>[node,node.scrollTop]);
   form.hidden=true;needed.hidden=true;problem.hidden=true;browser.hidden=false;
   footer.replaceChildren(use,back);
   function done(){reads++;clearTimeout(ticking);hiddenArrived=null;browser.hidden=true;browser.replaceChildren();form.hidden=false;footer.replaceChildren(save,cancel);checkRequired();
    for(const [node,top] of scrolledTo)node.scrollTop=top;}
   function draw(){
    if(!shown)return;
    const rows=(shown.folders||[]).filter(entry=>!filter||entry.name.toLowerCase().includes(filter));
    // list-detail: none, a folder browser: the open folder's subfolders, each opened by a click (no detail to show)
    list.replaceChildren(...rows.map(entry=>{
     const node=el('button','mm-browser-row');node.type='button';node.setAttribute('role','listitem');
     node.append(el('span','mm-browser-name',entry.name));if(entry.project)node.append(el('span','mm-tag',t('Project')));
     node.onclick=()=>open(entry.path);return node;
    }));
    if(!rows.length)list.append(el('p','mm-note',t(filter?'No folders match.':'No folders here.')));
    note.textContent=shown.more?t('Only the first {0} folders are listed: filter to find another.',(shown.folders||[]).length):'';
   }
   /** Opens a folder; `same`: the one shown, read again (hidden folders shown or not), keeping the filter typed. Only
    * the last one asked is shown. */
   async function open(path,same=false){
    const started=Date.now(),mine=++reads;clearTimeout(ticking);
    const tick=()=>{where.textContent=t('Opening… {0} s',Math.floor((Date.now()-started)/1000));ticking=setTimeout(tick,1000);};
    use.disabled=true;up.disabled=true;tick();
    try{
     const answer=await call('mas_folders',{...(path?{path}:{}),...(showHidden?{hidden:true}:{})});
     if(mine!==reads)return;
     clearTimeout(ticking);if(!here()||browser.hidden)return;
     shown=answer;if(!same){find.value='';filter='';}
     where.textContent=answer.path+(answer.project?' · '+t('Project'):'');where.title=answer.path;
     places.replaceChildren(...[{name:t('Places'),path:''},...(answer.places||[])].map(place=>{const node=el('option',null,place.name);node.value=place.path;return node;}));
     places.value='';up.disabled=!answer.parent;use.disabled=false;draw();
    }catch(error){if(mine!==reads)return;clearTimeout(ticking);if(!here())return;where.textContent=shown?shown.path:'';up.disabled=!(shown&&shown.parent);use.disabled=!shown;note.textContent=errorText(error.message);}
   }
   open(item.value||'');
  }
  /** The form as it is, for the page's new language: what it shows now, and the answers its menus had. */
  const reopen=()=>showSettings(current(row),{...how,was:{answers,fixAsked:[...fixAsked],rowsShown:[...rowsShown],section:sectionAt,tool:toolAt,fixing,
   records:Object.fromEntries(controls.filter(item=>item.ld).map(item=>{
    const list=item.ld.state(),entry=item.entries.find(one=>one.key===list.selected);
    return [item.field.id,{list,title:entry&&String(entry.values[item.field.title]??'')}];}))}});
  // Begun: something changed, saved or solved, a folder being chosen, or another site being connected.
  const holds=()=>begun||!browser.hidden||[...form.querySelectorAll('.mm-rows-connect')].some(node=>!node.hidden)||valuesNow()!==asOpened;
  const footer=openModal(t('Settings')+' · '+row.name,[needed,form,browser,problem],[save,cancel],{page:CONSULTANTS.has(row.id),again:reopen,holds});
  settingsOpen=row.id;shownAs=modalShown;
  if(!sections.length)Promise.resolve().then(()=>{for(const item of controls)if(item.askFix)item.askFix();});
  checkRequired();asOpened=valuesNow();
  for(const item of controls)if(item.field.type==='choice'&&item.field.options_from)listChoice(item);
  // The question that stood over the form, for the same rows.
  const stood=was&&was.fixing&&controls.find(item=>item.field.id===was.fixing.field);
  if(stood)askFix(stood,stood.entries.filter(entry=>entry.fix&&was.fixing.keys.includes(entry.fix.key)));
 }
 /* A component's latest error (#916): its log's own line is English and often long, so the page says in the viewer's
  * language that it logged one and when (the time its record gives), with the line itself behind Details. The line
  * stays shown across the page's regular reads until Hide details, or until another error replaces it. */
 const errorsShown=new Map();
 function lastError(row){
  const text=String(row.last_error),at=/^(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)/.exec(text),name=current(row).name||row.id;
  const line=el('p','mm-error mm-last-error');
  const raw=el('code','mm-error-raw',text);raw.hidden=errorsShown.get(row.id)!==text;
  const toggle=button(raw.hidden?'Details':'Hide details',()=>{
   raw.hidden=!raw.hidden;if(raw.hidden)errorsShown.delete(row.id);else errorsShown.set(row.id,text);
   toggle.textContent=t(raw.hidden?'Details':'Hide details');toggle.setAttribute('aria-expanded',String(!raw.hidden));},'mm-error-more');
  toggle.setAttribute('aria-expanded',String(!raw.hidden));
  line.append(el('span',null,at?t('{0} logged an error at {1}',name,at[1].replace('T',' ')):t('{0} logged an error',name)),' ',toggle,raw);
  return line;
 }
 const LABELS={install:'Install',update:'Update',start:'Start',stop:'Stop',restart:'Restart',rollback:'Roll back',logs:'Logs',remove:'Remove',licences:'Licences',settings:'Settings'};
 function render(list){
  for(const shown of list)if(pressed.has(shown.id)&&pressed.get(shown.id)!==jobMark(shown))pressed.delete(shown.id);
  components.update(list.map(withAsked));
  fillComponent();
  for(const shown of list){
   if(!setUpAfter.has(shown.id)||pressed.has(shown.id)||busy(shown)||shown.state==='installing')continue;
   setUpAfter.delete(shown.id);
   // Just installed, and it waits for its required settings: ask for them now, unless another popup is open.
   if(shown.state==='needs_settings'&&modal.hidden&&dialog.hidden){components.select(shown.id);showSettings(shown,{start:true});}
  }
 }
 // An action of the chosen component: its icon, then its name, which is also its hover text.
 const labelled=(kind,label,onclick,className='')=>{
  const node=el('button','mm-act'+(className?' '+className:''));node.type='button';node.title=t(label);
  node.append(icon(kind),el('span','mm-label',t(label)));node.onclick=onclick;return node;
 };
 // The chosen component: its name and description, what it says now and its buttons (filled again at each status), and
 // its log or licences when asked for, which stay until another component is chosen.
 let chosen=null;
 // Codex's design (2026-12-22): its icon, name and a line with its state and version; what it does; what went wrong;
 // its buttons; then its use in large figures and the rest of its fields; its log or licences under them.
 function drawComponent(row,pane){
  const head=el('header','mm-head'),hero=el('span','mm-hero'),words=el('div','mm-head-words'),name=el('h3','mm-name',row.name),
   stateLine=el('p','mm-state-line'),about=el('p','mm-about',row.description||'');about.hidden=!row.description;
  hero.append(icon(COMPONENT_ICONS[row.id]||'cube'));words.append(name,stateLine);head.append(hero,words);
  const alerts=el('div','mm-alerts-here'),facts=el('div','mm-facts'),buttons=el('div','mm-actions'),logs=el('section','mm-logs');logs.hidden=true;
  pane.append(head,about,alerts,buttons,facts,logs);
  chosen={id:row.id,name,about,stateLine,alerts,facts,buttons,logs};
  fillComponent();
  return ()=>{noticesShown++;if(chosen&&chosen.logs===logs)chosen=null;};
 }
 function fillComponent(){
  if(!chosen)return;
  const shown=rows.find(item=>item.id===chosen.id);if(!shown)return;
  const row=withAsked(shown),device=latest&&latest.device;
  chosen.name.textContent=row.name;chosen.about.textContent=row.description||'';chosen.about.hidden=!row.description;
  // What went wrong stays a line of its own over the buttons; the fields are in groups, label over value.
  const alerts=[];
  if(!row.available_here&&row.state==='not_installed')alerts.push(el('p','mm-note',t('Not offered for this computer')));
  // What it still downloads once installed, said before Install is pressed (#1183: Local Voice's 480 MB model).
  else if(row.state==='not_installed'&&afterInstall(row))alerts.push(el('p','mm-note',afterInstall(row)));
  if(row.job&&row.job.state==='failed')alerts.push(el('p','mm-error',t('{0} failed: {1}',t(row.job.kind==='update'?'Update':'Install'),row.job.error)));
  else if(row.last_error)alerts.push(lastError(row));
  const job=row.data_job,why=row.operation?'':reason(row,t),e=kit.escapeHTML;
  const download=job&&job.state==='running'?dataProgress(row,job):job&&job.state==='failed'?t('Download failed'):job&&job.state==='done'?t('Download finished'):'';
  const dot=el('span','mm-dot');dot.setAttribute('data-state',row.operation?'changing':row.state);
  const line=[dot,el('span','mm-state',stateText(row))];
  if(row.version)line.push(el('span','mm-version',row.version));
  if(why)line.push(el('small','mm-why',why));
  chosen.stateLine.replaceChildren(...line);
  chosen.alerts.replaceChildren(...alerts);chosen.alerts.hidden=!alerts.length;
  // Its use in large figures (mm-usage), then its other fields.
  const usage=el('div','mm-fields mm-usage'),fields=el('div','mm-fields');
  usage.innerHTML=kit.fieldsMarkup([
   {label:t('Resource usage'),fields:[{label:'CPU',value:row.resources?row.resources.cpu_percent+'%':''},{label:t('Memory'),value:row.resources?bytes(row.resources.memory_bytes):''},
    {label:t('On disk'),value:row.disk_bytes?bytes(row.disk_bytes):''},{label:t('Settings and data'),value:row.data_bytes?bytes(row.data_bytes):''}]}],{locale:context.locale});
  fields.innerHTML=kit.fieldsMarkup([
   {label:t('Updates'),fields:[{label:t('Update'),value:row.update?t('Update to {0}',row.update):''},
    {label:t('Updates at next start'),value:row.pending||''},{label:t('Data download'),value:download}]}],{locale:context.locale});
  chosen.facts.replaceChildren(usage,fields);
  const nodes=[],offered=downloads(row);
  for(const item of offered.filter(()=>allowedFor(device,row.id,'download'))){
   const label=offered.length>1?t('Download {0}',item.names&&(item.names[lang]||item.names.en)||item.id):t('Download data');
   nodes.push(labelled('download',label,()=>run('mas_download_data',{component:row.id,data:item.id},'Download data')));
  }
  if(downloading(row)&&allowedFor(device,row.id,'stop_download'))nodes.push(labelled('stop_download','Stop download',()=>run('mas_stop_download',{component:row.id},'Stop download')));
  for(const kind of actions(row).filter(kind=>allowedFor(device,row.id,kind))){
   const node=labelled(kind,LABELS[kind],()=>act(row,kind),kind==='remove'?'mm-danger':JOB_KINDS.has(kind)?'mm-primary':'');
   if(kind==='update'&&row.update)node.title=t('Update to {0}',row.update);
   if(kind==='rollback'&&row.previous)node.title=t('Roll back to {0}',row.previous);
   // A pressed Install or Update waits until the manager's status shows it taken up.
   if(JOB_KINDS.has(kind)&&pressed.has(row.id))node.disabled=true;
   nodes.push(node);
  }
  // While a start, stop, restart, removal or roll back is under way, its buttons stay where they are but wait; so do
  // they all while the manager doesn't answer (#1067).
  if(row.operation||stale())for(const node of nodes)node.disabled=true;
  chosen.buttons.replaceChildren(...nodes);
 }
 // Devices (pairing requests first, then the paired devices) and Sharing (each component, and what this computer's
 // installs allow), both from one read of the manager's devices view.
 const WAITING_FIRST={key:'order',descending:false};
 const mountDevices=was=>kit.mountListDetail(devicesList,{name:'devices',label:t('Local devices'),...carried(was,WAITING_FIRST),filter:t('Filter devices'),
  columns:[{key:'name',label:t('Device')},{key:'role',label:t('Role'),align:'end',value:row=>row.request?t('Waiting for approval')
    :idleDays(row)>=STALE_DAYS?t('Not seen for {0} days',idleDays(row)):roleWords(row)},
   {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:row=>row.request?0:1},
   {key:'seen',label:t('Last seen'),hidden:true,sort:'time',value:row=>row.last_seen?row.last_seen*1000:null},
   {key:'paired',label:t('Paired first'),hidden:true,sort:'time',value:row=>row.approved?row.approved*1000:null}],
  key:row=>(row.request?'request:':'device:')+row.device,
  state:row=>row.request?'waiting':idleDays(row)>=STALE_DAYS?'stale':'paired',
  empty:t('No devices yet. On the device, open Retis Terminal and choose this computer to pair.'),none:t('No devices match.'),
  detail:(row,pane)=>drawDevice(row,pane)});
 const mountSharing=was=>kit.mountListDetail(sharingList,{name:'sharing',label:t('Share through Plaza'),...carried(was),filter:t('Filter components'),
  columns:[{key:'name',label:t('Component')},{key:'sharing',label:t('Share'),align:'end',
    value:row=>[row.shared&&t('Devices'),row.on_plaza&&t('On Plaza')].filter(Boolean).join(' · ')||t('Not shared')},
   {key:'shared',label:t('Shared first'),hidden:true,sort:'number',value:row=>row.shared||row.on_plaza?0:1}],
  key:row=>row.component,state:row=>row.shared||row.on_plaza?'shared':'off',
  empty:t('No components.'),none:t('No components match.'),detail:(row,pane)=>drawShared(row,pane)});
 let devices=mountDevices(),sharing=mountSharing();
 /* Devices on Plaza: each device that has used this computer through Plaza, by its name and whether it is allowed, the chosen
  * one decided beside the list. Plaza keeps and decides them (docs/spec/pipeline-access.md); the Manager reads them
  * through this computer's link on a site, as the owner. */
 const RELAY_ORDER={waiting:0,allowed:1,blocked:2},RELAY_REFRESH=20000;
 const access=row=>row.state==='waiting'?t('Waiting for you'):row.state==='blocked'?t('Blocked'):t('Allowed');
 const deviceName=row=>row.name||t('Unnamed device');
 const mountRelay=was=>kit.mountListDetail(relayList,{name:'relay',label:t('Devices on Plaza'),...carried(was,WAITING_FIRST),filter:t('Filter devices'),
  columns:[{key:'name',label:t('Device'),value:deviceName},{key:'access',label:t('Access'),align:'end',value:access},
   {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:row=>RELAY_ORDER[row.state]??3},
   {key:'used',label:t('Last used'),hidden:true,sort:'time',value:row=>row.used?row.used*1000:null},
   {key:'asked',label:t('Asked'),hidden:true,sort:'time',value:row=>row.asked?row.asked*1000:null}],
  shows:[{id:'',label:t('All'),test:()=>true},{id:'waiting',label:t('Waiting'),test:row=>row.state==='waiting'},
   {id:'allowed',label:t('Allowed'),test:row=>row.state==='allowed'},{id:'blocked',label:t('Blocked'),test:row=>row.state==='blocked'}],
  key:row=>row.device,state:row=>({waiting:'waiting',allowed:'paired',blocked:'blocked'})[row.state]||'',
  search:row=>[deviceName(row),row.computer,row.account&&row.account.display_name,row.account&&row.account.username,access(row)].filter(Boolean).join(' '),
  waiting:waitingWords,empty:t('No device has used this computer through Plaza yet.'),none:t('No devices match.'),
  detail:(row,pane)=>drawRelay(row,pane)});
 let relay=mountRelay();
 /* Computers: the owner's other computers' Retis MAS Managers on this network or through a Plaza this one is linked to
  * (docs/plans/agents-across-computers.md, P3), and those this one asked or is paired with (computers.py). Pair asks
  * that computer, on this network or through Pipeline, whose page shows the same code for the owner to approve there;
  * Forget ends it here. A coding consultant here then talks with one shared there (Alvin, 2026-12-11, "Pair the
  * Managers"). */
 const COMPUTER_ORDER={pending:0,approved:1,new:2},COMPUTERS_REFRESH=5000;
 // A pairing this computer asked for is used only once its owner confirms it here too, having compared the code and that
 // computer's pin with its page (P4 security review, finding 12). One from before that step has no mark: confirmed.
 const unconfirmed=row=>row.confirmed===false&&(row.state==='pending'||row.state==='approved');
 const toConfirm=row=>unconfirmed(row)&&row.state==='approved';
 const computerState=row=>toConfirm(row)?t('Approved there; confirm here'):({new:t('Not paired'),pending:t('Waiting for approval there'),approved:t('Paired with this computer'),
  denied:t('Denied there'),revoked:t('Removed there')})[row.state]||t('Unknown');
 const pinWords=pin=>String(pin||'').slice(0,16).toUpperCase().replace(/(.{4})(?!$)/g,'$1 ');
 const codeWords=code=>String(code||'').slice(0,3)+' '+String(code||'').slice(3);
 const mountComputers=was=>kit.mountListDetail(computersList,{name:'computers',label:t('Computers'),...carried(was,WAITING_FIRST),filter:t('Filter computers'),
  columns:[{key:'name',label:t('Computer')},{key:'state',label:t('State'),align:'end',value:computerState},
   {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:row=>toConfirm(row)?0:COMPUTER_ORDER[row.state]??3}],
  key:row=>row.id,
  state:row=>toConfirm(row)?'waiting':({pending:'waiting',approved:'paired',denied:'blocked',revoked:'blocked'})[row.state]||'',
  search:row=>[row.name,computerState(row)].join(' '),waiting:waitingWords,
  empty:t('No other Retis MAS Manager on this network or through Plaza. Open Retis MAS Manager on your other computer, on the same network or linked to the same Plaza under your account.'),
  none:t('No computers match.'),detail:(row,pane)=>drawComputer(row,pane)});
 let computers=mountComputers();
 // What each list showed last beside its rows' own read: why a read failed, the computers and the devices on Plaza as
 // listed, how many wait, and the line over Devices on Plaza (`words` makes it).
 let devicesError='',computersRows=null,computersError='',computersWaiting=0,relayRows=null,relayNote=null,relayWaiting=0;
 const noteRelay=(words,bad=false)=>{relayNote={words,bad};relay.note(words(),bad);};
 const tellModes=()=>{
  computersMode.textContent=t('Computers')+(computersWaiting?' · '+t('{0} waiting',computersWaiting):'');
  relayMode.textContent=t('Devices on Plaza')+(relayWaiting?' · '+t('{0} waiting',relayWaiting):'');
 };
 let tab='components',devicesTimer=null,devicesShown='',devicesView=null,deviceMode='devices',computersTimer=null,computersShown='';
 // The owner's choices on a waiting request from another computer's Manager (both ways, files), kept while the list redraws.
 const approveChoices=new Map();
 let sharingMode='components',relayView=null,relaySite='',relayShown='',relayTopShown='',relayDraft=null,relayTimer=null;
 function showTab(name){
  tab=name;
  for(const [node,id] of [[componentsTab,'components'],[devicesTab,'devices'],[sharingTab,'sharing']])node.setAttribute('aria-pressed',String(name===id));
  componentsBox.hidden=name!=='components';devicesBox.hidden=name!=='devices';sharingBox.hidden=name!=='sharing';
  staleLine.hidden=!stale()||name!=='components';
  clearTimeout(devicesTimer);clearTimeout(relayTimer);clearTimeout(computersTimer);
  if(name!=='components')loadDevices();
  if(name==='sharing'&&sharingMode==='relay')loadRelay();
  if(name==='devices'&&deviceMode==='computers')loadComputers();
 }
 function showDevices(mode){
  deviceMode=mode;ownDevicesMode.setAttribute('aria-pressed',String(mode==='devices'));computersMode.setAttribute('aria-pressed',String(mode==='computers'));
  devicesTop.hidden=mode!=='devices';devicesList.hidden=mode!=='devices';computersTop.hidden=mode!=='computers';computersList.hidden=mode!=='computers';
  clearTimeout(computersTimer);
  if(mode==='computers')loadComputers();
 }
 /** The Managers on this network and the computers asked or paired, read again every few seconds while shown (a computer
  * still waiting is asked whether its owner decided). The first read shows its waiting seconds in the list. */
 async function loadComputers(){
  clearTimeout(computersTimer);
  const regular=!!computersShown,stop=regular?()=>{}:computers.wait(waitingWords);
  try{const view=await call('mas_computers',{},regular);if(!disposed)showComputers(view);}
  catch(error){if(!disposed){computersShown='';computersError=error.message;computers.note(spoken(error.message),true);}}
  finally{stop();}
  if(!disposed&&tab==='devices'&&deviceMode==='computers')computersTimer=setTimeout(loadComputers,COMPUTERS_REFRESH);
 }
 function showComputers(view){
  // `here`: found on this network now; `plaza`: listed by a site this Manager is connected to, so reached through Pipeline.
  const known=new Map((view.computers||[]).map(row=>[row.id,{...row,here:false,plaza:false}]));
  for(const row of view.found||[]){const kept=known.get(row.id),where={here:row.network!==false,plaza:!!row.plaza};
   known.set(row.id,kept?{...kept,...where}:{id:row.id,name:row.name,state:'new',...where});}
  const list=[...known.values()];computersRows=list;computersError='';
  computersWaiting=list.filter(row=>row.state==='pending'||toConfirm(row)).length;tellModes();
  const mark=JSON.stringify(list);
  if(mark!==computersShown){computersShown=mark;computers.update(list);}
 }
 /** Pair or Forget: the controls wait, and the list shows the computers as they are after it. */
 async function computerDecide(operation,parameters){
  say('');
  for(const node of computers.panes.detail.querySelectorAll?.('button')||[])node.disabled=true;
  const stop=computers.wait(waitingWords);
  try{await call(operation,parameters);}
  catch(error){say(()=>spoken(error.message));}
  finally{stop();computersShown='';}
  await loadComputers();
  // Drawn again even when the computer's row didn't change, as after a pairing that failed: its buttons come back
  // (Pair used to stay grey until the panel was reloaded.)
  if(!disposed)computers.redraw();
 }
 /** One of the owner's other computers: whether it is paired, how it is reached now (this network first, else through
  * Plaza), and until the owner confirms here the code and that computer's pin to compare with its page; Pair (again),
  * Confirm and Forget. */
 function drawComputer(row,pane){
  pane.append(el('h3',null,row.name));
  const fields=el('div','mm-fields'),e=kit.escapeHTML,line=el('div','mm-device');
  const compare=row.state==='pending'||unconfirmed(row);
  const code=compare&&row.code?[{label:t('Code'),markup:`<strong class="mm-code">${e(codeWords(row.code))}</strong>`}]:[];
  const pin=unconfirmed(row)&&row.pin?[{label:t('Its pin'),markup:`<strong class="mm-code">${e(pinWords(row.pin))}</strong>`}]:[];
  const paired=row.state==='approved'&&!unconfirmed(row);
  fields.innerHTML=kit.fieldsMarkup([{label:t('Computer'),fields:[{label:t('State'),value:computerState(row)},
   {label:t('Reached'),value:row.here?t('On this network'):row.plaza?t('Through Plaza'):t('Not now')},...code,...pin,
   ...(paired?[{label:t('Both ways'),value:t(row.both?'Yes':'No')},{label:t('Takes files from this computer'),value:t(row.files?'Yes':'No')}]:[])]}],{locale:context.locale});
  pane.append(fields);
  // How the last file sent there from this page went.
  const sending=row.sending;
  if(sending){
   const words=sending.state==='sending'?(sending.parts?t('Sending {0}: {1} of {2}',sending.name,sending.sent,sending.parts):t('Sending {0}…',sending.name))
    :sending.state==='sent'?t('Sent {0}, kept in {1} on {2}',sending.name,(sending.file||{}).where||'AssetStorage',(sending.file||{}).computer||row.name)
    :t('Sending {0} failed: {1}',sending.name,spoken(sending.error||''));
   pane.append(el('p',sending.state==='failed'?'mm-error':'mm-note',words));
  }
  const hint=toConfirm(row)?t('{0} approved this computer. Confirm only if its page showed the same code and pin; until then nothing goes there.',row.name)
   +(row.both?' '+t('{0} chose both ways: confirming also lets it in here.',row.name):'')
   :row.state==='pending'&&unconfirmed(row)?t('On {0}, open Retis MAS Manager, Local devices, and approve this computer if it shows the same code and pin. Then confirm here.',row.name)
   :row.state==='pending'?t('On {0}, open Retis MAS Manager, Local devices, and approve this computer if it shows the same code.',row.name)
   :row.state==='approved'?t('Coding consultants {0} shares with paired devices can talk with this computer\'s.',row.name)
   :row.state==='denied'||row.state==='revoked'?t('{0} no longer lets this computer in. Pair again to ask once more.',row.name):'';
  if(hint)pane.append(el('p','mm-note',hint));
  if(unconfirmed(row)){
   const confirm=button('Confirm',()=>computerDecide('mas_computer_confirm',{manager:row.id}),'mm-primary');
   confirm.disabled=!row.code;line.append(confirm);
  }
  if(row.state!=='pending'&&row.state!=='approved'){
   const pair=button(row.state==='new'?'Pair':'Pair again',()=>computerDecide('mas_computer_pair',{manager:row.id}),'mm-primary');
   pair.disabled=!row.here&&!row.plaza;line.append(pair);
  }
  if(paired){
   // Its owner may allow files there at any time, so the button stays; that computer says so when it doesn't take them.
   const send=button('Send a file',()=>pickFile(row),'mm-primary');
   send.disabled=!!(sending&&sending.state==='sending');line.append(send);
  }
  if(row.state!=='new')line.append(button('Forget',()=>confirmBox(()=>[t('Forget {0}? Its coding consultants can\'t talk with this computer\'s until you pair again.',row.name),
   [button('Forget',()=>{closeDialog();computerDecide('mas_computer_forget',{manager:row.id});},'mm-danger'),button('Cancel',closeDialog)]]),'mm-danger'));
  if(line.children.length)pane.append(line);
  if(paired)pane.append(el('small','mm-note',row.files?t('Files of up to 50 MB go into the AssetStorage {0}\'s owner chose there.',row.name)
   :t('{0} does not take files from this computer. Its owner can allow it there.',row.name)));
 }
 /** Choose a file of this computer to send to that computer: a folder's folders (opened by a click) and files (chosen by
  * a click), Up and the places to start from; Send starts it, and the computer's row shows how far it got. Opening a
  * folder counts its seconds while it waits. `was`: what the chooser held, opened again for the page's new language. */
 function pickFile(row,was=null){
  let shown=null,filter='',picked='',failed='';
  const where=el('div','mm-browser-where'),up=button('Up',()=>shown&&shown.parent&&open(shown.parent));
  const places=el('select');places.setAttribute('aria-label',t('Places'));
  places.onchange=()=>{if(places.value)open(places.value);};
  const find=el('input');find.type='search';find.placeholder=t('Filter');find.setAttribute('aria-label',t('Filter'));
  find.oninput=()=>{filter=find.value.trim().toLowerCase();draw();};
  // list-detail: none, a file chooser: the open folder's folders and files, each opened or chosen by a click
  const list=el('div','mm-browser-list');list.setAttribute('role','list');
  const note=el('p','mm-note'),bar=el('div','mm-browser-bar');bar.append(up,places,find);
  const send=button('Send',()=>{if(!picked)return;closeModal();computerDecide('mas_computer_send_file',{manager:row.id,path:picked});},'mm-primary');
  send.disabled=true;
  openModal(t('Send a file')+' · '+row.name,[bar,where,list,note],[send,button('Cancel',closeModal)],
   {again:()=>pickFile(row,{shown,find:find.value,picked,off:send.disabled,failed})});
  const size=bytes=>bytes>=1048576?(bytes/1048576).toFixed(1)+' MB':Math.max(1,Math.round(bytes/1024))+' KB';
  function draw(){
   if(!shown)return;
   const match=entry=>!filter||entry.name.toLowerCase().includes(filter);
   const folders=(shown.folders||[]).filter(match),files=(shown.files||[]).filter(match);
   // list-detail: none, a file chooser: the open folder's folders and files, each opened or chosen by a click
   list.replaceChildren(...folders.map(entry=>{
    const node=el('button','mm-browser-row');node.type='button';node.setAttribute('role','listitem');
    node.append(el('span','mm-browser-name',entry.name+'/'));node.onclick=()=>open(entry.path);return node;
   }),
   // list-detail: none, a file chooser: the open folder's files, each chosen by a click (no detail to show)
   ...files.map(entry=>{
    const node=el('button','mm-browser-row');node.type='button';node.setAttribute('role','listitem');
    node.setAttribute('aria-pressed',String(entry.path===picked));
    node.append(el('span','mm-browser-name',entry.name),el('span','mm-tag',size(entry.size||0)));
    node.onclick=()=>{picked=entry.path;send.disabled=(entry.size||0)>52428800;draw();};return node;
   }));
   if(!folders.length&&!files.length)list.append(el('p','mm-note',t('No files or folders here.')));
   note.textContent=shown.more?t('Only the first {0} folders are listed: filter to find another.',(shown.folders||[]).length):'';
  }
  function place(){
   where.textContent=shown.path;where.title=shown.path;
   places.replaceChildren(...[{name:t('Places'),path:''},...(shown.places||[])].map(place=>{const node=el('option',null,place.name);node.value=place.path;return node;}));
   places.value='';up.disabled=!shown.parent;draw();
  }
  async function open(path){
   const started=Date.now();let timer=0;
   const tick=()=>{where.textContent=t('Opening… {0} s',Math.floor((Date.now()-started)/1000));timer=setTimeout(tick,1000);};
   up.disabled=true;tick();
   try{
    const answer=await call('mas_folders',{...(path?{path}:{}),files:true});
    clearTimeout(timer);if(modal.hidden)return;
    shown=answer;find.value='';filter='';picked='';failed='';send.disabled=true;place();
   }catch(error){clearTimeout(timer);failed=error.message;where.textContent=shown?shown.path:'';up.disabled=!(shown&&shown.parent);note.textContent=spoken(error.message);}
  }
  if(!was){open('');return;}
  ({shown,picked,failed}=was);find.value=was.find;filter=was.find.trim().toLowerCase();send.disabled=was.off;up.disabled=true;
  if(shown)place();if(failed)note.textContent=spoken(failed);
 }
 function showSharing(mode){
  sharingMode=mode;componentsMode.setAttribute('aria-pressed',String(mode==='components'));relayMode.setAttribute('aria-pressed',String(mode==='relay'));
  sharingTop.hidden=mode!=='components';sharingList.hidden=mode!=='components';relayTop.hidden=mode!=='relay';relayList.hidden=mode!=='relay';
  clearTimeout(relayTimer);
  if(mode==='relay')loadRelay();
 }
 /** The sites this computer is linked and registered on: the Plazas whose devices the list shows, one at a time. */
 const relaySites=()=>(devicesView&&devicesView.plaza&&devicesView.plaza.links||[]).filter(link=>link.state==='connected'&&link.registered).map(link=>link.site);
 /** Plaza's devices for this computer's link on the chosen site, its waiting seconds in the list at every read. */
 async function loadRelay(){
  clearTimeout(relayTimer);
  const sites=relaySites();
  if(!sites.includes(relaySite)){relaySite=sites[0]||'';relayView=null;relayShown='';}
  const again=()=>{if(!disposed&&tab==='sharing'&&sharingMode==='relay')relayTimer=setTimeout(loadRelay,relaySite?RELAY_REFRESH:5000);};
  if(!relaySite){drawRelayTop();relay.update(relayRows=[]);noteRelay(()=>t('Link this computer to a Plaza first: the devices that use it through Plaza show here.'));again();return;}
  const site=relaySite,stop=relay.wait(waitingWords);
  try{const view=await call('mas_relay_devices',{site});if(!disposed&&site===relaySite)showRelay(view);}
  catch(error){if(!disposed&&site===relaySite){relayView=null;relayShown='';drawRelayTop();noteRelay(()=>spoken(error.message),true);}}
  finally{stop();}
  again();
 }
 function showRelay(view){
  relayView=view;relayRows=view.devices||[];relayNote=null;drawRelayTop();
  relayWaiting=view.counts&&view.counts.waiting||0;tellModes();
  const mark=JSON.stringify(view.devices||[]);
  if(mark!==relayShown){relayShown=mark;relay.update(view.devices||[]);}
 }
 /** The site (a choice when this computer is linked to several), the seats used, the link's limit and the account's
  * allowance. Drawn again only when one of them changes, so a polling read never wipes a limit being typed. */
 function drawRelayTop(){
  const sites=relaySites(),view=relayView;
  const mark=JSON.stringify([sites,relaySite,view&&view.limit,view&&view.allowance]);
  if(mark===relayTopShown)return;
  relayTopShown=mark;
  const where=el('div','mm-share-row');
  if(sites.length>1){
   const select=el('select');select.setAttribute('aria-label',t('Plaza'));
   for(const site of sites){const option=el('option',null,site);option.value=site;select.append(option);}
   select.value=relaySite;select.onchange=()=>{relaySite=select.value;relayView=null;relayShown='';relayDraft=null;relayNote=null;relay.update(relayRows=[]);loadRelay();};
   where.append(el('strong',null,t('Plaza')),select);
  }else if(sites.length)where.append(el('strong',null,t('Plaza')),el('span','mm-plaza-site',sites[0]));
  const nodes=[where];
  if(view&&view.limit){
   const limit=el('input');limit.type='number';limit.min='0';limit.max='1000';limit.step='1';limit.className='mm-limit';
   limit.setAttribute('aria-label',t('Limit'));limit.value=String(relayDraft??view.limit.seats);limit.oninput=()=>{relayDraft=limit.value;};
   const save=button('Save',()=>{
    const seats=Number(limit.value);
    if(!Number.isInteger(seats)||seats<0||seats>1000){say(()=>t('Choose a limit from 0 to {0} devices.',1000));return;}
    relayDraft=null;relayDecide('mas_relay_limit',{site:relaySite,limit:seats});
   });
   limit.onkeydown=event=>{if(event.key==='Enter')save.click();};
   const seats=el('div','mm-share-row'),allowance=view.allowance||{};
   seats.append(el('span',null,t('Seats: {0} of {1} used',view.limit.used,view.limit.seats)),el('strong',null,t('Limit')),limit,save);
   if(allowance.seats!=null)seats.append(el('small','mm-note',t('Your account: {0} of {1} seats across your agents',allowance.used,allowance.seats)));
   nodes.push(seats);
  }
  relayTop.replaceChildren(...nodes);
 }
 /** One of the owner's decisions on Plaza: the controls wait, and the list shows Plaza's answer as it is after it. */
 async function relayDecide(operation,parameters){
  say('');
  for(const scope of [relay.panes.detail,relayTop])for(const node of scope.querySelectorAll?.('button,input,select')||[])node.disabled=true;
  const stop=relay.wait(waitingWords);
  try{const view=await call(operation,parameters);if(!disposed)showRelay(view);}
  catch(error){say(()=>spoken(error.message));relayShown='';}
  finally{stop();relayTopShown='';drawRelayTop();relay.redraw();}
 }
 /** A device on Plaza: who and where it is, whether it may use this computer and when it asked and was used; Allow,
  * Block and Remove. Allowed, it uses every component this computer shares (P6, 2026-12-06). */
 function drawRelay(row,pane){
  const site=relaySite,device=row.device;
  pane.append(el('h3',null,deviceName(row)));
  const who=row.account||{},account=who.display_name&&who.username&&who.display_name!==who.username?who.display_name+' ('+who.username+')':who.display_name||who.username||'';
  const fields=el('div','mm-fields');
  fields.innerHTML=kit.fieldsMarkup([
   {label:t('Device'),fields:[{label:t('Computer'),value:row.computer||''},{label:t('Account'),value:account},{label:t('Your own device'),value:row.own?t('Yes'):''}]},
   {label:t('Access'),fields:[{label:t('State'),value:access(row)}]},
   {label:t('Times'),fields:[{label:t('Asked'),value:row.asked?when(row.asked):''},{label:t('Allowed on'),value:row.state==='allowed'&&row.allowed?when(row.allowed):''},
    {label:t('Last used'),value:row.used?when(row.used):t('Not used yet')},{label:t('Request ends'),value:row.ends?when(row.ends):''},
    {label:t('Seat frees'),value:row.frees?when(row.frees):''}]}],{locale:context.locale});
  pane.append(fields);
  const allow=button('Allow',()=>relayDecide('mas_relay_device',{site,device,state:'allowed'}),'mm-primary');
  const block=button('Block',()=>relayDecide('mas_relay_device',{site,device,state:'blocked'}),'mm-danger');
  const remove=button('Remove',()=>confirmBox(()=>[t('Remove {0}? It asks again at its next call.',deviceName(row)),
   [button('Remove',()=>{closeDialog();relayDecide('mas_relay_device',{site,device,remove:true});},'mm-danger'),button('Cancel',closeDialog)]]),'mm-danger');
  const line=el('div','mm-device');
  line.append(...(row.state==='allowed'?[block]:row.state==='blocked'?[allow]:[allow,block]),remove);
  pane.append(line);
  if(row.state==='waiting'&&row.own)pane.append(el('p','mm-note',t('Your own device waits only when no seat is free: remove a device or raise the limit.')));
 }
 async function loadDevices(){
  clearTimeout(devicesTimer);
  // The first read shows its waiting seconds in both lists; later reads keep what they show.
  const regular=!!devicesView,words=lang,stops=regular?[]:[devices.wait(waitingWords),sharing.wait(waitingWords)];
  try{
   const view=await call('mas_devices',{language:words},regular);if(disposed)return;
   const mark=JSON.stringify(view),reworded=!!devicesIn&&devicesIn!==words;devicesIn=words;devicesError='';
   // The same view in the page's new language: Plaza isn't asked again for the agents shown with it.
   if(mark!==devicesShown){devicesShown=mark;retelling=reworded;if(reworded&&agentsHeld)agentsHeld.keep();try{renderDevices(view);}finally{retelling=false;}}
  }catch(error){if(!disposed){devicesError=error.message;noteDevices();devicesShown='';}}
  finally{for(const stop of stops)stop();}
  // New requests show while the tab is open.
  if(!disposed&&tab!=='components')devicesTimer=setTimeout(loadDevices,5000);
 }
 const noteDevices=()=>{devices.note(errorText(devicesError),true);sharing.note(errorText(devicesError),true);};
 async function decide(operation,parameters){
  say('');plazaShown='';
  // The controls wait while the manager decides; the lists' filters stay usable.
  for(const scope of [devices.panes.detail,sharing.panes.detail,devicesTop,sharingTop])
   for(const node of scope.querySelectorAll?.('button,input,select')||[])node.disabled=true;
  try{const view=await call(operation,parameters);devicesShown=JSON.stringify(view);devicesError='';renderDevices(view);}
  catch(error){say(()=>spoken(error.message));devicesShown='';await loadDevices();}
  finally{devices.redraw();sharing.redraw();}
 }
 /** What a paired device is here: Member (devices.py role_label). */
 function roleWords(row){
  return t('Member');
 }
 /** Whether paired devices may ask to pair and use what is shared, and where they reach this computer. */
 function shareRow(view,local=false){
  const share=el('label','mm-share'),toggle=el('input');toggle.type='checkbox';toggle.checked=!!view.sharing;
  toggle.onchange=()=>decide('mas_sharing',{on:toggle.checked});share.append(toggle,' '+t('Share with paired devices'));
  const door=view.door||{},where=(door.addresses||[]).map(address=>address+':'+door.port).join(', ');
  const doorLine=el('small','mm-note',!view.sharing?t('Not sharing.'):door.state==='listening'?t('Devices on this network can ask to pair: {0}',where)
   :door.state==='port-busy'?t('Port {0} is busy.',door.port):door.state==='no-network'?t('No network to share on.'):'');
  const top=el('div','mm-share-row');top.append(share,doorLine);
  // Sharing opens this computer's first socket on the network, so Windows may ask about its firewall now, and only
  // now: the line says why to allow it.
  if(view.sharing&&view.firewall==='windows')top.append(el('small','mm-note mm-firewall',t('Windows may ask whether Retis Terminal may use private networks. Allow it: paired devices reach this computer over this network, and nothing else listens there.')));
  return top;
 }
 /** This computer's name (one for every site, paired devices and Bonjour), and the Plazas it links to: a checkbox for
  * each Plaza this Terminal is on or authorized on (the Terminal tells this view their addresses) and each site the
  * Manager links to, and a box for another address. Checking links (approving at the site when it asks); unchecking
  * leaves, after a confirm, and forgets the approval there. Drawn again only when its state changes, so a polling read
  * never wipes what the owner is typing. A change draws a new box: one kept off the page is forgotten by the confined
  * surface on a long-open page, and touching it then fails (surface.mjs sweep), so the box is made only as it is put on
  * the page, and the one kept between reads is the one on it. */
 let plazaShown='',terminalPlazas=Array.isArray(context.plazas)?context.plazas:[],plazaBox=null;
 const plazaDraft={site:null,location:null};
 const siteKey=value=>String(value||'').trim().toLowerCase().replace(/\/+$/,'');
 /** The Plazas to offer: the Terminal's (its window's own first) and this computer's links, each once. */
 function plazaChoices(plaza){
  const rows=new Map();
  for(const item of terminalPlazas)if(item&&typeof item.url==='string')
   rows.set(siteKey(item.url),{site:item.url,current:!!item.current,authorized:!!item.authorized,link:null});
  for(const link of plaza&&plaza.links||[]){const key=siteKey(link.site);rows.set(key,{site:link.site,current:false,authorized:false,...rows.get(key),link});}
  return [...rows.values()];
 }
 /** The sites used before, from the Plazas this Terminal knows and this computer's links (which the MAS Manager keeps), as
  * a dropdown beside an address box that fills it in. None while there are none. */
 function usedSites(input){
  const sites=[...new Set(plazaChoices(devicesView&&devicesView.plaza).map(choice=>choice.site).filter(Boolean))];
  if(!sites.length)return [];
  const menu=el('select','mm-used-sites');menu.setAttribute('aria-label',t('Used before'));
  menu.append(...[['',t('Used before')],...sites.map(site=>[site,site.replace(/^https:\/\//,'')])].map(([value,name])=>{
   const node=el('option',null,name);node.value=value;return node;}));
  menu.onchange=()=>{if(!menu.value)return;input.value=menu.value;input.dispatchEvent(new Event('input'));menu.value='';input.focus();};
  return [menu];
 }
 function plazaRow(plaza){
  const mark=JSON.stringify([plaza||null,terminalPlazas]);
  if(mark===plazaShown&&plazaBox)return plazaBox;
  plazaShown=mark;plazaBox=el('div','mm-plaza');
  if(!plaza)return plazaBox;
  const name=el('input');name.type='text';name.maxLength=40;name.setAttribute('aria-label',t('Computer name'));
  name.title=t('Your other devices and the sites show this computer by this name.');
  name.value=plazaDraft.location??plaza.location??'';if(!plaza.location)name.placeholder=plaza.computer||'';
  name.oninput=()=>{plazaDraft.location=name.value;};
  const save=button('Save',()=>{plazaDraft.location=null;decide('mas_plaza_location',{location:name.value.trim()});});
  name.onkeydown=event=>{if(event.key==='Enter')save.click();};
  const nameLine=el('div','mm-share-row');nameLine.append(el('strong',null,t('Computer name')),name,save);
  // list-detail: none, a few checkboxes (the Plazas this Terminal knows and this computer's links), each its own decision
  const list=el('div','mm-plaza-list');for(const choice of plazaChoices(plaza))list.append(plazaChoice(choice));
  const other=el('input');other.type='text';other.maxLength=200;other.placeholder='https://';other.setAttribute('aria-label',t('Other site address'));
  other.value=plazaDraft.site??'';other.oninput=()=>{plazaDraft.site=other.value;};
  const add=button('Link',()=>{const site=other.value.trim();if(!site)return;plazaDraft.site=null;decide('mas_plaza_connect',{site});});
  other.onkeydown=event=>{if(event.key==='Enter')add.click();};
  const otherLine=el('div','mm-share-row');otherLine.append(...usedSites(other),other,add);
  const head=el('div','mm-share-row');head.append(el('strong',null,t('Plaza')));
  plazaBox.append(nameLine,head,list,otherLine);
  if(!list.children.length)plazaBox.append(el('small','mm-note',t('Connect to share the components you switch on with your other devices and the people you let use them.')));
  return plazaBox;
 }
 /** One Plaza: its checkbox and address (marked when it is this window's or the Terminal is authorized there), then
  * the link's state: linked, waiting for an approval (with its link), or why it failed (and Try again). */
 function plazaChoice({site,current,authorized,link}){
  const row=el('div','mm-plaza-choice'),line=el('label','mm-share'),box=el('input');box.type='checkbox';box.checked=!!link;
  line.title=site;line.append(box,el('span','mm-plaza-site',site));
  if(current)line.append(el('small','mm-tag',t('This window\'s Plaza')));
  if(authorized)line.append(el('small','mm-tag',t('Authorized')));
  box.onchange=()=>{
   if(box.checked){decide('mas_plaza_connect',{site});return;}
   box.checked=true;
   confirmBox(()=>[t('Leave {0}? This computer\'s approval there is forgotten.',site),
    [button('Leave',()=>{closeDialog();decide('mas_plaza_disconnect',{site});},'mm-danger'),button('Cancel',closeDialog)]]);
  };
  const state=el('div','mm-share-row');row.append(line,state);
  if(!link){state.append(el('small','mm-note',t('Not linked')));return row;}
  const waiting=link.waiting||{};
  if(link.state==='connected')state.append(el('small','mm-note',link.pipeline?t('Linked'):t('Waiting for the site\'s Pipeline…')));
  else if(link.state==='connecting'||link.state==='waiting'){
   state.append(el('small','mm-note',waiting.step==='signin'?t('Approve this computer at {0}.',site)
    :waiting.step==='trust'?t('Waiting for the site owner to approve this computer.'):t('Connecting to {0}…',site)));
   if(waiting.url){
    const open=button(waiting.step==='signin'?'Approve':'Open',()=>{
     Promise.resolve(typeof bridge.openLink==='function'?bridge.openLink(waiting.url):null).catch(error=>say(error.message));},'mm-primary');
    open.title=waiting.url;state.append(open);
   }
   // Still connecting, but the site refused or something failed on the way (plaza_link.py status error): say why.
   if(link.error)state.append(el('small','mm-error mm-plaza-reason',spoken(link.error)));
  }else state.append(el('small','mm-error',spoken(link.error||'')),button('Try again',()=>decide('mas_plaza_connect',{site})));
  return row;
 }
 /** Share through Plaza's top: sharing with paired devices, then this computer's name and its Plazas. */
 function drawSharingTop(view){sharingTop.replaceChildren(shareRow(view),plazaRow(view.plaza));}
 function renderDevices(view){
  drawDevices(view);
  if(tab==='sharing'&&sharingMode==='relay'&&!relayView&&relaySites().length)loadRelay();
 }
 function drawDevices(view){
  devicesView=view;
  devicesTop.replaceChildren(shareRow(view,true));drawSharingTop(view);
  devices.update([...(view.requests||[]).map(request=>({...request,request:true})),...(view.devices||[])]);
  const nameOf=id=>(rows.find(row=>row.id===id)||{}).name||id;
  sharing.update((view.components||[]).map(item=>({...item,name:nameOf(item.component)})));
 }
 /** A pairing request (its code to compare, Approve and Deny), or a paired device (what it told about itself, when it
  * paired and was last seen and how it came, Member, Rename, Revoke, and the components it may use). The open version
  * gives a device no role (Alvin, 2026-12-06); the role it had before is kept. */
 function drawDevice(row,pane){
  pane.append(el('h3',null,row.name));
  const line=el('div','mm-device'),fields=el('div','mm-fields'),e=kit.escapeHTML;
  // What the device told when it asked to pair; a field it left out isn't shown.
  const told=[{label:t('Platform'),value:row.platform||''},{label:t('Model'),value:row.model||''},
   {label:t('System'),value:row.system||''},{label:t('App version'),value:row.app_version||''}];
  if(row.request){
   // Another computer's Retis MAS Manager shows this computer's pin beside the code, for its owner to compare there too.
   const manager=row.platform==='Retis MAS Manager',pin=manager&&devicesView&&devicesView.door&&devicesView.door.pin;
   // For another computer's Manager: pair both ways (when it offers its door) and take its files, both on at first; the
   // choices stay while the list redraws. Approving is the owner's own decision: no AI action reaches it.
   const choice=approveChoices.get(row.device)||{both:!!row.both,files:manager};approveChoices.set(row.device,choice);
   const approve=button('Approve',()=>decide('mas_device_approve',{device:row.device,
    ...(manager?{both:!!(row.both&&choice.both),files:!!choice.files}:{})}),'mm-primary');
   approve.disabled=!row.code;
   fields.innerHTML=kit.fieldsMarkup([{label:t('Pairing request'),fields:[...told,
    {label:t('Connected through'),value:row.via==='pipeline'?t('Pipeline, through Plaza'):''},
    {label:t('Code'),markup:row.code?`<strong class="mm-code">${e(codeWords(row.code))}</strong>`:`<small>${e(t('Waiting for the device…'))}</small>`},
    ...(pin?[{label:t('This computer\'s pin'),markup:`<strong class="mm-code">${e(pinWords(pin))}</strong>`}]:[])]}],{locale:context.locale});
   line.append(approve,button('Deny',()=>decide('mas_device_deny',{device:row.device}),'mm-danger'));
   pane.append(fields,el('p','mm-note',t(pin?'Approve only if the code and pin match the ones that computer shows.':'Approve only if this code matches the one on the device.')));
   if(row.expected)pane.append(el('p','mm-note',t('This computer asked {0} to pair both ways: it is approved by itself.',row.name)));
   if(manager){
    // One that pairs back with this computer offers its door too; this computer already pairs with it.
    if(row.both&&!row.expected)pane.append(checkLine('Pair both ways',choice.both,on=>{choice.both=on;}),
     el('small','mm-note',t('This computer then pairs with {0} too, and {0} approves it by itself once you confirm there.',
      String(row.name||'').replace(/^Retis MAS Manager on /,''))));
    pane.append(checkLine('Allow it to send files here',choice.files,on=>{choice.files=on;}));
   }
   pane.append(line);
   return;
  }
  const nameOf=id=>(rows.find(item=>item.id===id)||{}).name||id;
  const shared=(devicesView&&devicesView.components||[]).filter(item=>item.shared).map(item=>nameOf(item.component));
  const via={network:t('This network'),pipeline:t('Pipeline, through Plaza')}[row.last_via]||'';
  let roles={label:t('Role'),value:t('Member')};
  fields.innerHTML=kit.fieldsMarkup([
   {label:t('Device'),fields:[{label:t('Name it gave'),value:row.reported_name||''},...told,roles,
    {label:t('Role before'),value:row.former_role?t(row.former_role):''}]},
   {label:t('Connection'),fields:[{label:t('Paired'),value:row.approved?when(row.approved):''},
    {label:t('Last seen'),value:row.last_seen?when(row.last_seen):t('Never connected')},{label:t('Connected through'),value:via},
    {label:t('Address'),value:row.last_via==='network'&&row.last_address||''},
    {label:t('Alert pushes'),value:t(row.push?'On, from this device':'Off')}]},
   {label:t('Can use'),fields:[{label:t('Can use'),markup:shared.length?kit.readableMarkup(shared):e(t('No component is shared.'))}]}],{locale:context.locale});
  const revoke=button('Revoke',()=>confirmBox(()=>[t('Revoke {0}?',row.name),[button('Revoke',()=>{closeDialog();decide('mas_device_revoke',{device:row.device});},'mm-danger'),button('Cancel',closeDialog)]]),'mm-danger');
  line.append(button('Rename',()=>renameDevice(row)),revoke);
  pane.append(fields);
  if(row.platform==='Retis MAS Manager')pane.append(filesSection(row));
  if(idleDays(row)>=STALE_DAYS)pane.append(el('p','mm-note',t('Not seen for {0} days. Revoke it if this device is no longer used.',idleDays(row))));
  pane.append(line);
 }
 /** A switch on its own line: a checkbox and its words. */
 function checkLine(label,checked,onchange){
  const node=el('label','mm-share'),box=el('input');box.type='checkbox';box.checked=!!checked;
  box.onchange=()=>onchange(box.checked);node.append(box,' '+t(label));return node;
 }
 /** Another computer's Manager, paired: whether the two are paired both ways (and why pairing back failed, with Try
  * again), whether this computer takes its files, and the AssetStorage here that keeps them. */
 function filesSection(row){
  const box=el('section','mm-connection'),fields=el('div','mm-fields');
  const stores=devicesView&&devicesView.fileStores||[],place=devicesView&&devicesView.filesTo;
  fields.innerHTML=kit.fieldsMarkup([{label:t('Files'),fields:[{label:t('Both ways'),value:t(row.both?'Yes':'No')}]}],{locale:context.locale});
  box.append(fields);
  if(row.back_error){
   box.append(el('p','mm-error',t('Pairing back failed: {0}',spoken(row.back_error))),
    button('Try again',()=>decide('mas_device_pair_back',{device:row.device})));
  }
  box.append(checkLine('Takes files from it',row.files,on=>decide('mas_device_files',{device:row.device,on})));
  if(row.files){
   const where=el('div','mm-share-row');
   if(!stores.length)where.append(el('p','mm-note',t('No AssetStorage runs here: install Local AssetStorage to take files.')));
   else{
    // One AssetStorage here keeps them by itself; with several, the owner chooses one, else files wait.
    const select=el('select');select.setAttribute('aria-label',t('Kept in'));
    if(stores.length>1&&!place){const first=el('option',null,t('Choose…'));first.value='';select.append(first);}
    for(const store of stores){const option=el('option',null,store.name);option.value=store.component;select.append(option);}
    select.value=place&&place.component||(stores.length===1?stores[0].component:'');
    select.onchange=()=>decide('mas_files_to',{component:select.value||null});
    where.append(el('strong',null,t('Kept in')),select);
   }
   box.append(where);
  }
  return box;
 }
 /** The owner's own name for a paired device, in a popup: the list redraws the detail while the device is in use.
  * `was`: what the popup held, opened again for the page's new language. */
 function renameDevice(row,was=null){
  const input=el('input');input.type='text';input.maxLength=80;input.value=was?was.name:row.name||'';input.setAttribute('aria-label',t('Name'));
  const label=el('label','mm-field');label.append(el('span',null,t('Name')),input);
  const problem=el('p','mm-error',t('Give a name.'));problem.hidden=!(was&&was.empty);
  const save=button('Save',()=>{
   const name=input.value.trim();
   if(!name){problem.hidden=false;return;}
   closeModal();if(name!==row.name)decide('mas_device_rename',{device:row.device,name});
  },'mm-primary');
  input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();save.click();}};
  openModal(t('Rename {0}',row.name),[label,el('small','mm-note',t('A name you will recognise, such as Kitchen iPad.')),problem],[save,button('Cancel',closeModal)],
   {again:()=>renameDevice(row,{name:input.value,empty:!problem.hidden})});
  input.focus();if(!was)input.select();
 }
 /** A component's Share switch (every paired device uses all of it) and its Plaza switch. */
 function drawShared(row,pane){
  // The agents this component's detail read from Plaza, when it is drawn again only for the page's language.
  const read=retelling?agentsHeld:null;agentsHeld=null;
  pane.append(el('h3',null,row.name));
  const label=el('label','mm-share'),box=el('input');box.type='checkbox';box.checked=!!row.shared;
  box.onchange=()=>decide('mas_component_share',{component:row.component,on:box.checked});
  label.append(box,' '+t('Share'));pane.append(label);
  let meaning=!row.shared?t('Paired devices can\'t use it.'):t('Every paired device uses all of it. Starting, stopping, logs and settings stay on this computer.');
  pane.append(el('p','mm-note',meaning));
  if(devicesView&&devicesView.plaza){
   const onPlaza=el('label','mm-share'),plazaBox=el('input');plazaBox.type='checkbox';plazaBox.checked=!!row.on_plaza;
   plazaBox.onchange=()=>decide('mas_plaza_share',{component:row.component,on:plazaBox.checked});
   onPlaza.append(plazaBox,' '+t('Share on Plaza'));
   pane.append(onPlaza,el('p','mm-note',row.on_plaza?t('Your own Terminals can use it through Plaza; other accounts once you let them there.'):t('Not on Plaza.')));
   // What it runs for itself that Plaza knows as its child agents, such as a coding consultant's apps (child_agents.py).
   if(row.on_plaza&&(row.children||[]).length)pane.append(el('p','mm-note',t('Its own agents: {0}',row.children.join(', '))));
  }
  if(row.on_plaza&&relaySites().length)pane.append(plazaAgents(row,read));
 }
 /** The Plaza agents the owner lets use this component (B1, Alvin, 2026-12-11), such as the site's Order Processor
  * sending orders to Local Virtual Venue: one role of the owner's on Plaza per component, which the Manager makes and
  * attaches to the component's groups on this computer's link (plaza_link.py let_agent_use). Find an agent by its name,
  * let it in, take it out. Letting an agent in is a trust decision, so no AI action reaches it.
  * A component shared on Plaza is on every Plaza this computer is linked to, so it is used there as any agent on that
  * Plaza is (Alvin, 2026-12-14: "local agent should be treated as the same as agents on plaza"): a find asks every
  * linked Plaza, the agents found are grouped under their Plaza (pickers choose the place first), and each agent is let
  * in on the Plaza it was found on. Each answer, and each error, shows beside the find box. */
 function plazaAgents(row,was=null){
  const sites=relaySites(),several=sites.length>1,box=el('div','mm-connection'),head=el('div','mm-share-row'),list=el('div','mm-agents');
  const waiting=el('small','mm-note'),findRow=el('div','mm-share-row'),pickRow=el('div','mm-share-row'),answer=el('p','mm-note');
  waiting.hidden=true;pickRow.hidden=true;answer.hidden=true;
  head.append(el('strong',null,t('Agents on Plaza')),waiting);
  const text=el('input');text.type='search';text.setAttribute('aria-label',t('Agent name'));text.placeholder=t('Agent name');
  const pick=el('select');pick.setAttribute('aria-label',t('Found agents'));
  // What this part shows: the agents let in on each Plaza and those found, with what is typed and chosen, and the line said last.
  const again=!!was&&was.component===row.component&&was.sites.join()===sites.join();
  const held=agentsHeld=again?was:{component:row.component,sites,admitted:new Map(sites.map(site=>[site,[]])),found:[],text:'',pick:'',told:()=>[]};
  held.keep=()=>{try{held.text=text.value;held.pick=pick.value;}catch{}};
  const letIn=button(t('Let it use {0}',row.name),()=>{const item=held.found[Number(pick.value)];if(item)change(item.site,item.agent,true);});
  findRow.append(text,button('Find',()=>find()));pickRow.append(pick,letIn);
  text.onkeydown=event=>{if(event.key==='Enter')find();};
  box.append(head,list,findRow,answer,pickRow,el('p','mm-note',t('An agent you let in also asks under Devices on Plaza at its first call: allow it there.')));
  const place=site=>String(site||'').replace(/^https?:\/\//,'').replace(/\/+$/,'');
  const tell=told=>{held.told=told;const words=told().filter(Boolean).join(' ');answer.textContent=words;answer.hidden=!words;};
  // Each query counts its seconds where its answer goes (setTimeout: the confined frame offers no setInterval). One
  // call per Plaza, side by side; a Plaza that fails names itself and leaves the others' answers.
  const run=async(words,operation,parameters,on=sites)=>{
   const started=Date.now();let timer=0;
   const tick=()=>{waiting.textContent=t(words,Math.floor((Date.now()-started)/1000));timer=setTimeout(tick,1000);};
   for(const node of box.querySelectorAll?.('button,input,select')||[])node.disabled=true;
   waiting.hidden=false;tick();tell(()=>[]);
   try{return await Promise.all(on.map(site=>call(operation,{site,...parameters}).then(view=>({site,view}),error=>({site,error}))));}
   finally{clearTimeout(timer);waiting.hidden=true;for(const node of box.querySelectorAll?.('button,input,select')||[])node.disabled=false;}
  };
  const failed=answers=>answers.filter(item=>item.error).map(item=>several?t('{0}: {1}',place(item.site),spoken(item.error.message)):spoken(item.error.message));
  const keep=answers=>{for(const {site,view} of answers)if(view)held.admitted.set(site,(view.agents||[]).filter(item=>item.component===row.component));};
  const draw=()=>{
   const mine=sites.flatMap(site=>(held.admitted.get(site)||[]).map(item=>({...item,site})));
   // list-detail: none, the agents let in are part of the chosen component's detail, as its permission groups are
   list.replaceChildren(...(mine.length?mine.map(item=>{
    const line=el('div','mm-share-row');
    line.append(el('span',null,item.name||t('Plaza agent')),el('small','mm-note',(item.levels||[]).map(level=>t({read:'Read',write:'Write'}[level]||level)).join(' · ')));
    if(several)line.append(el('small','mm-note',place(item.site)));
    line.append(button('Remove',()=>change(item.site,item.agent,false)));
    return line;}):[el('p','mm-note',t('No agent uses it through Plaza.'))]));
  };
  async function find(){
   const words=String(text.value||'').trim();
   if(words.length<2){tell(()=>[t('Type at least two letters of its name.')]);return;}
   const answers=await run('Finding… {0} s','mas_relay_agent_find',{text:words});
   held.found=answers.flatMap(({site,view})=>(view&&view.agents||[]).map(item=>({...item,site})));
   drawFound();
   const none=!held.found.length;tell(()=>[...(none?[t('No agent on Plaza matches.')]:[]),...failed(answers)]);
  }
  function drawFound(){
   const found=held.found,option=(item,index)=>{const node=el('option',null,item.type?item.name+' · '+item.type:item.name);node.value=String(index);return node;};
   pick.replaceChildren(...(several?sites.map(site=>{
    const rows=found.map((item,index)=>[item,index]).filter(([item])=>item.site===site);
    if(!rows.length)return null;
    const group=el('optgroup');group.setAttribute('label',place(site));group.label=place(site);
    group.append(...rows.map(([item,index])=>option(item,index)));return group;}).filter(Boolean):found.map(option)));
   pick.value=found.length?'0':'';pickRow.hidden=!found.length;
  }
  async function change(site,agent,on){
   const answers=await run('Saving… {0} s','mas_relay_agent',{component:row.component,agent,on},[site]);
   keep(answers);draw();tell(()=>failed(answers));
   if(on&&!answers[0].error){pickRow.hidden=true;text.value='';held.found=[];}
  }
  if(again){text.value=held.text;draw();drawFound();if(held.found.length&&held.pick)pick.value=held.pick;tell(held.told);}
  else run('Loading… {0} s','mas_relay_agents',{}).then(answers=>{keep(answers);draw();tell(()=>failed(answers));});
  return box;
 }
 /** The one-time note after the update to the open version, with a link to the Devices tab; OK closes it for good. */
 function renderNotice(notice,again=false){
  if(notice!=='open-version'){noticeBox.hidden=true;noticeBox.replaceChildren();return;}
  if(!noticeBox.hidden&&!again)return;
  const seen=async()=>{noticeBox.hidden=true;try{await call('mas_notice_seen',{});}catch(error){say(()=>spoken(error.message));}};
  const text='Paired devices no longer have roles. Each one now uses all of every component you share, and starting, stopping, logs and settings happen only on this computer.';
  noticeBox.replaceChildren(el('span',null,t(text)),
   button('Show devices',()=>showTab('devices')),button('OK',seen,'mm-primary'));
  noticeBox.hidden=false;
 }
 function renderAlerts(list){
  const name=id=>(rows.find(row=>row.id===id)||{}).name||id;
  // list-detail: none, a few alert lines over the page
  alertBox.replaceChildren(...list.map(alert=>{
   const item=el('li','mm-alert',t(ALERTS[alert.kind]||alert.kind,name(alert.component)));
   item.dataset.severity=alert.severity||'info';return item;
  }));
  alertBox.hidden=!list.length;
 }
 /** Recent events, newest first, each naming its component as its row does (one no longer listed by its id). */
 function drawEvents(pane){
  const name=id=>(rows.find(row=>row.id===id)||{}).name||id||'',list=latest&&latest.events||[];
  // list-detail: none, a log of what happened, newest first: lines to read, not items to choose
  const items=el('ul','mm-event-list');
  for(const event of list.slice().reverse())items.append(el('li',null,[whenExact(event.at),name(event.component),t(EVENTS[event.kind]||event.kind)].filter(Boolean).join(' · ')));
  if(!list.length)items.append(el('li','mm-none',t('No events in the last 3 days.')));
  pane.replaceChildren(items);
 }
 function renderEvents(){if(components.panes.secondary)drawEvents(components.panes.secondary);}
 /* What an AI app may ask for (release.py VIEW_ACTIONS), each with the steps a click takes, so the page shows the
  * outcome as after that click: describe reads the status again as Refresh does, and set_settings saves a stopped
  * component's settings as its form's Save does, only those AI_SETTINGS names. It refuses rather than restart a running
  * component or take over a settings popup the person has open. check_updates runs Check for updates (the parts list's
  * offers only: nothing downloads or installs). read_logs and read_licences read what Logs and Licences show, a part at a
  * time, and read_devices what the Devices and Sharing tabs list; they change nothing on the page. Components are named
  * as their rows name them (or by their id); answers are in English and carry no other ids. */
 function aiActions(){
  const en=(key,...values)=>translate('en',key,...values),quoted=text=>'“'+text+'”',short=(text,most=300)=>String(text??'').slice(0,most);
  const clean=value=>Object.fromEntries(Object.entries(value).filter(([,item])=>item!==undefined&&item!==null&&item!==''));
  const iso=seconds=>seconds?new Date(seconds*1000).toISOString():undefined;
  const nameOf=id=>(rows.find(row=>row.id===id)||{}).name||id||'';
  const settable=row=>(row.settings||[]).filter(field=>(AI_SETTINGS[row.id]||[]).includes(field.id));
  const named=text=>{const wanted=String(text||'').trim().toLowerCase();
   return rows.find(row=>String(row.name||'').trim().toLowerCase()===wanted)||rows.find(row=>row.id===wanted)||null;};
  // The manager's status read again, as Refresh reads it; a read that fails says why.
  async function fresh(){
   if(disposed)throw Error('The view is closed.');
   await load();
   if(disposed)throw Error('The view is closed.');
   if(statusError||!latest)throw Error(statusError||en('The manager returned no result.'));
  }
  // A component as its row names it (or its id); one not listed says so.
  function rowOf(component){
   const row=named(component);
   if(!row)throw Error('No component named '+quoted(component)+' on this computer; describe lists them.');
   return row;
  }
  // A read the page offers this component now, as its button: by its state, and on a paired device by its role.
  function offered(row,kind,what){
   if(!actions(row).includes(kind))throw Error(quoted(row.name||row.id)+' offers no '+what+' while it is '+(STATES[row.state]||row.state).toLowerCase()+'.');
   if(!allowedFor(latest&&latest.device,row.id,kind))throw Error('Only that computer reads '+quoted(row.name||row.id)+'\'s '+what+' here.');
  }
  async function ask(operation,parameters){
   let answer;
   try{answer=await call(operation,parameters);}catch(error){throw Error(error.message);}
   if(disposed)throw Error('The view is closed.');
   return answer||{};
  }
  // Licence texts come a part at a time: at most this many characters, cut at a line's end.
  const LICENCE_PART=20000;
  // A coding consultant's Sessions in forums (FORUM_SESSIONS): the components that have it, the one named (or the only one).
  const forumField=row=>(row.settings||[]).find(field=>field.id===FORUM_SESSIONS)||null;
  const forumValue=row=>{const field=forumField(row);return Array.isArray(field&&field.value)?field.value:[];};
  const answering=row=>{const count=row.health&&row.health.details&&row.health.details.answering;return Number.isInteger(count)?count:null;};
  function forumRows(component){
   if(component!=null&&component!==''){const row=rowOf(component);if(!forumField(row))throw Error(quoted(row.name||row.id)+' has no sessions in forums.');return [row];}
   const found=rows.filter(forumField);
   if(!found.length)throw Error('No component on this computer has sessions in forums; Local Coding Consultant does, once it is installed.');
   return found;
  }
  function oneForumRow(component){
   const found=forumRows(component);
   if(found.length>1)throw Error('Name the component: '+found.map(row=>quoted(row.name||row.id)).join(', ')+'.');
   return found[0];
  }
  // The names the form lists for the sessions, forums and channels, read as its menus read them.
  async function forumNames(row){
   const read=async(item,values={})=>{try{return (await ask('mas_setting_options',{component:row.id,field:FORUM_SESSIONS,item,values,language:'en'})).options||[];}
    catch(error){return [];}};
   const sessions=[],appOf=new Map();
   for(const app of ['claude-code','codex'])for(const option of await read('session',{app})){
    if(!option||option.value==null||sessions.some(one=>one.value===option.value))continue;
    sessions.push({value:String(option.value),name:String(option.name||option.value),app});appOf.set(String(option.value),app);}
   const forums=(await read('channels.forum')).filter(option=>option&&option.value!=null)
    .map(option=>({value:String(option.value),name:String(option.name||option.value),...(option.group?{site:String(option.group)}:{})}));
   const rooms=(await read('channels.room')).filter(option=>option&&option.value!=null)
    .map(option=>({value:String(option.value),name:String(option.name||option.value),forum:option.when&&option.when.forum||String(option.value).split('/')[0]}));
   const nameIn=list=>value=>(list.find(option=>option.value===value)||{}).name||value;
   return {sessions,forums,rooms,appOf,sessionName:nameIn(sessions),forumName:nameIn(forums),roomName:nameIn(rooms)};
  }
  function sessionFacts(entry,names){
   return clean({session:names.sessionName(entry.session),app:entry.app==='codex'?'Codex':'Claude Code',
    name_in_forums:entry.name||undefined,who_may_ask:entry.asks==='members'?"You and the forum's members":'Only you',
    channels:(entry.channels||[]).map(one=>({forum:names.forumName(one.forum||String(one.room).split('/')[0]),
     channel:names.roomName(one.room),does:FORUM_MODES[one.mode]||one.mode}))});
  }
  // One choice by its name or its value: exact first, then ignoring case; none or several says so.
  function pickSoft(options,given){
   const wanted=String(given??'').trim(),lower=wanted.toLowerCase();
   const exact=options.filter(option=>option.value===wanted||option.name===wanted);
   const loose=exact.length?exact:options.filter(option=>String(option.name).toLowerCase()===lower||String(option.value).toLowerCase()===lower);
   const unique=[...new Map(loose.map(option=>[option.value,option])).values()];
   return unique.length===1?unique[0].value:null;
  }
  function pick(options,given,what,hint){
   if(given==null||String(given).trim()==='')throw Error('Name the '+what+'. '+hint);
   const value=pickSoft(options,given);
   if(value!=null)return value;
   const lower=String(given).trim().toLowerCase();
   const several=options.filter(option=>String(option.name).toLowerCase()===lower);
   if(several.length>1)throw Error('More than one '+what+' is named '+quoted(given)+'; name it by '+several.map(option=>quoted(option.value)).join(' or ')+'.');
   throw Error('No '+what+' named '+quoted(given)+'. '+hint);
  }
  function modeOf(does){
   const wanted=String(does??'').trim().toLowerCase();
   for(const [value,label] of Object.entries(FORUM_MODES))if(wanted===value||wanted===label.toLowerCase())return value;
   throw Error('“does” is one of '+Object.values(FORUM_MODES).map(quoted).join(', ')+'.');
  }
  function appOf(app){
   if(app==null||app==='')return '';
   const wanted=String(app).trim().toLowerCase().replace(/\s+/g,'-');
   if(wanted==='claude-code'||wanted==='claude')return 'claude-code';
   if(wanted==='codex')return 'codex';
   throw Error('“app” is "Claude Code" or "Codex".');
  }
  // A new session row as the form starts one: each field's default.
  function defaults(row){
   const entry={};
   for(const field of forumField(row).fields||[])entry[field.id]=field.type==='records'?[]:field.default!==undefined?field.default:field.type==='boolean'?false:'';
   return entry;
  }
  // Saves the consultant's Sessions in forums as Save does, every other setting kept, after the answers it is writing are
  // done (saving restarts it). Refused while its settings are open in the window or it is being changed.
  async function saveForum(row,value){
   const label=quoted(row.name||row.id);
   if(settingsOpen===row.id)throw Error(label+'\'s settings are being edited in the window.');
   const until=Date.now()+ANSWERS_WAIT_MS;
   for(;;){
    const now=rows.find(item=>item.id===row.id)||row;
    if(now.operation||busy(now)||asked.has(now.id)||pressed.has(now.id))throw Error(label+' is being changed; try again in a moment.');
    const writing=answering(now);
    if(!writing||!RUNNING_STATES.includes(now.state))break;
    if(Date.now()>=until)throw Error(label+' is still writing '+writing+(writing===1?' answer':' answers')+', and saving restarts it; try again when it is done.');
    await new Promise(resolve=>setTimeout(resolve,ANSWERS_LOOK_MS));
    await fresh();
   }
   const now=rows.find(item=>item.id===row.id)||row,running=RUNNING_STATES.includes(now.state);
   const before=Object.fromEntries((now.settings||[]).filter(field=>field.type!=='secret').map(field=>[field.id,field.value]));
   try{await call('mas_settings',{component:now.id,values:{...before,[FORUM_SESSIONS]:value}});}
   catch(error){throw Error(refusal(error.message,now,en));}
   say(()=>t('Settings saved'));
   await load();
   return running;
  }
  function facts(row){
   const found={name:row.name||row.id,state:STATES[row.state]||row.state};
   if(row.version)found.version=row.version;
   if(row.bundled)found.comes_with_the_app=true;
   if(row.update)found.update=row.update;
   if(row.pending)found.updates_at_next_start=row.pending;
   if(row.operation)found.changing=OPERATIONS[row.operation.kind]||'Pending';
   else if(busy(row))found.changing=(row.job.kind==='update'?'Update':'Install')+' · Pending';
   const why=reason(row,en);if(why)found.note=short(why);
   if(row.job&&row.job.state==='failed')found.last_error=short(en('{0} failed: {1}',row.job.kind==='update'?'Update':'Install',row.job.error));
   else if(row.last_error)found.last_error=short(row.last_error);
   if(row.data_job&&row.data_job.state)found.data_download=row.data_job.state;
   if(row.resources)found.usage=en('CPU {0}% · memory {1}',row.resources.cpu_percent,bytes(row.resources.memory_bytes));
   if(row.disk_bytes)found.disk=row.data_bytes?en('{0} on disk ({1} data)',bytes(row.disk_bytes),bytes(row.data_bytes)):en('{0} on disk',bytes(row.disk_bytes));
   const offered=settable(row);if(offered.length)found.settings=Object.fromEntries(offered.map(field=>[field.id,field.value]));
   return found;
  }
  return {
   async describe(){
    await fresh();
    return {computer:latest.host&&latest.host.name||'',
     ...(latest.manager&&latest.manager.name?{mas_manager_name:latest.manager.name}:{}),
     ...(latest.version?{mas_manager_version:latest.version}:{}),components:rows.map(facts),
     ...(latest.disk?{free_disk:bytes(latest.disk.free_bytes)}:{}),
     alerts:(latest.alerts||[]).map(alert=>en(ALERTS[alert.kind]||alert.kind,nameOf(alert.component))),
     recent_events:(latest.events||[]).slice(-10).reverse().map(event=>({...(event.at?{at:new Date(event.at*1000).toISOString()}:{}),
      component:nameOf(event.component),event:EVENTS[event.kind]||event.kind}))};
   },
   async set_settings({component,values}={}){
    await fresh();
    const row=named(component);
    if(!row)throw Error('No component named '+quoted(component)+' on this computer; describe lists them.');
    const offered=settable(row),given=Object.keys(values||{});
    if(!offered.length)throw Error(quoted(row.name)+' has no settings an AI app may change; change them in the window.');
    const others=given.filter(id=>!offered.some(field=>field.id===id));
    if(!given.length||others.length)throw Error(quoted(row.name)+' takes only '+offered.map(field=>quoted(field.id)).join(', ')+' from an AI app.');
    if(settingsOpen===row.id)throw Error(quoted(row.name)+'\'s settings are being edited in the window.');
    if(row.operation||busy(row)||asked.has(row.id)||pressed.has(row.id))throw Error(quoted(row.name)+' is being changed; try again in a moment.');
    if(RUNNING_STATES.includes(row.state))throw Error(quoted(row.name)+' is running, and saving its settings restarts it. Stop it in the window first.');
    // Every field goes, as Save sends them: the ones not named keep their values.
    const before=Object.fromEntries((row.settings||[]).filter(field=>field.type!=='secret').map(field=>[field.id,field.value]));
    try{await call('mas_settings',{component:row.id,values:{...before,...values}});}
    catch(error){throw Error(refusal(error.message,row,en));}
    say(()=>t('Settings saved'));
    await load();
    // Undo: set_settings again with the values before, the component named as its row names it (by its id when that
    // name is shared or too long for the input).
    const earlier=Object.fromEntries(given.map(id=>[id,before[id]])),label=String(row.name||'').trim();
    const by=label&&label.length<=80&&rows.filter(item=>String(item.name||'').trim().toLowerCase()===label.toLowerCase()).length<=1?label:row.id;
    return {component:row.name,before:earlier,after:{...values},
     ...(given.every(id=>earlier[id]!=null)?{undo:{action:'set_settings',input:{component:by,values:earlier}}}:{})};
   },
   // Check for updates, as the button: refused where the page shows no button (no parts list, or a paired device).
   async check_updates(){
    await fresh();
    const list=latest.parts_list||{};
    if(list.configured===false)throw Error(en('Component updates come with new versions of this app.')+' There is nothing to check.');
    if(latest.device&&!latest.device.install)throw Error('Only that computer checks for updates: installs happen on it.');
    const failure=await checkUpdates();
    if(disposed)throw Error('The view is closed.');
    if(failure)throw Error(failure.message);
    if(statusError||!latest)throw Error(statusError||en('The manager returned no result.'));
    const checked=latest.parts_list||{};
    return clean({parts_list:checked.sequence,checked_at:iso(checked.checked_at),
     updates:rows.filter(row=>row.update).map(row=>clean({component:row.name||row.id,version:row.version,update:row.update,
      ...(row.available_here?{}:{note:en('Not offered for this computer')})}))});
   },
   // Logs: the newest lines of a component's log (and its data download's), oldest first; skip pages back.
   async read_logs({component,lines=50,skip=0}={}){
    await fresh();
    const row=rowOf(component);offered(row,'logs','log');
    const wanted=Math.min(1000,skip+lines),result=await ask('mas_logs',{component:row.id,lines:wanted});
    const all=Array.isArray(result.lines)?result.lines:[],data=Array.isArray(result.data_lines)?result.data_lines:[];
    const end=Math.max(0,all.length-skip),shown=all.slice(Math.max(0,end-lines),end).map(line=>short(line,500));
    // As many lines as asked for came back: older ones may be left.
    const more=all.length>=wanted&&wanted<1000;
    return {component:row.name||row.id,lines:shown,skipped_newest:skip,...(more?{next_skip:skip+lines}:{}),
     ...(data.length?{data_download:data.slice(-lines).map(line=>short(line,500))}:{})};
   },
   // Licences: the libraries a component uses, then their licence texts as their authors published them, a part at a time.
   async read_licences({component,offset=0}={}){
    await fresh();
    const row=rowOf(component),notices=row.notices||[];
    if(!notices.length)throw Error(quoted(row.name||row.id)+' lists no licences.');
    const result=await ask('mas_notices',{component:row.id,offset});
    const text=String(result.text||''),cut=text.length>LICENCE_PART?(text.lastIndexOf('\n',LICENCE_PART-1)+1||LICENCE_PART):text.length;
    const start=Number.isInteger(result.offset)?result.offset:offset,next=cut<text.length?start+cut:result.next;
    return {component:row.name||row.id,libraries:notices.slice(0,100).map(item=>clean({name:short(item.name,120),version:short(item.version,40),licence:short(item.license,120)})),
     ...(notices.length>100?{libraries_total:notices.length}:{}),offset:start,...(Number.isInteger(result.size)?{characters:result.size}:{}),
     text:text.slice(0,cut),...(next!=null?{next_offset:next}:{})};
   },
   // Devices and Sharing, as their lists show them, with Sharing's Plaza section: read only. Deciding about a device or
   // what is shared, and connecting, approving or leaving a site, stay the person's.
   // A coding consultant's sessions in forums (its Forum tab's Sessions in forums), read as the form lists them, with
   // each session, forum and channel by its name.
   async list_forum_sessions({component}={}){
    await fresh();
    const found=forumRows(component);
    const listed=[];
    for(const row of found){
     const names=await forumNames(row);
     listed.push(clean({component:row.name||row.id,...(answering(row)!=null?{answers_being_written:answering(row)}:{}),
      sessions:forumValue(row).map(entry=>sessionFacts(entry,names))}));
    }
    return {consultants:listed};
   },
   // Links a session to a channel, or changes what it does there, as adding a row on the Forum tab and Save do. Saving
   // restarts the consultant, so it waits until no answer is being written.
   async set_forum_session({component,app,agent:session,forum,channel,does}={}){
    await fresh();
    const row=oneForumRow(component),names=await forumNames(row);
    const mode=modeOf(does),kind=appOf(app);
    const sessionId=pick(names.sessions.filter(option=>!kind||!option.app||option.app===kind),session,'session',
     'list_forum_sessions names the sessions; a session is listed once its app has run it on this computer.');
    const forumId=pick(names.forums,forum,'forum','list_forum_sessions names the forums this computer is in.');
    const roomId=pick(names.rooms.filter(option=>!option.forum||option.forum===forumId),channel,'channel',
     'list_forum_sessions names each forum\'s channels.');
    const rows=forumValue(row).map(entry=>({...entry,channels:(entry.channels||[]).map(one=>({...one}))}));
    let entry=rows.find(item=>item.session===sessionId);
    const added=!entry;
    if(added){entry=defaults(row);entry.session=sessionId;entry.app=kind||names.appOf.get(sessionId)||entry.app;rows.push(entry);}
    const most=(forumField(row).max_items)||20;
    if(rows.length>most)throw Error(quoted(row.name)+' takes at most '+most+' sessions in forums; remove one first.');
    entry.channels=entry.channels||[];
    const at=entry.channels.findIndex(one=>one.room===roomId);
    const before=at<0?null:entry.channels[at].mode;
    if(at<0)entry.channels.push({forum:forumId,room:roomId,mode});else entry.channels[at]={...entry.channels[at],forum:forumId,mode};
    if(before===mode&&!added)return {component:row.name,session:names.sessionName(sessionId),forum:names.forumName(forumId),
     channel:names.roomName(roomId),does:FORUM_MODES[mode],changed:false};
    const restarted=await saveForum(row,rows);
    const by=row.name||row.id,link={component:by,agent:names.sessionName(sessionId),forum:names.forumName(forumId),channel:names.roomName(roomId)};
    return {component:row.name,session:names.sessionName(sessionId),forum:names.forumName(forumId),channel:names.roomName(roomId),
     does:FORUM_MODES[mode],...(before?{before:FORUM_MODES[before]}:{}),restarted,
     undo:before?{action:'set_forum_session',input:{...link,does:before}}:{action:'remove_forum_session',input:{...link,...(added?{channel:undefined}:{})}}};
   },
   // Takes a session off a channel, or out of forums altogether when no channel is named, as removing its row and Save do.
   async remove_forum_session({component,agent:session,forum,channel}={}){
    await fresh();
    const row=oneForumRow(component),names=await forumNames(row);
    const rows=forumValue(row).map(entry=>({...entry,channels:(entry.channels||[]).map(one=>({...one}))}));
    const sessionId=pick(names.sessions.filter(option=>rows.some(entry=>entry.session===option.value))
     .concat(rows.filter(entry=>!names.sessions.some(option=>option.value===entry.session)).map(entry=>({value:entry.session,name:entry.name||entry.session}))),
     session,'session','list_forum_sessions names the sessions in forums.');
    const entry=rows.find(item=>item.session===sessionId);
    let removed;
    if(channel==null||channel===''){
     rows.splice(rows.indexOf(entry),1);removed={session:names.sessionName(sessionId),out_of_forums:true};
    }else{
     const mine=(entry.channels||[]).map(one=>({value:one.room,name:names.roomName(one.room),forum:one.forum}))
      .filter(option=>forum==null||forum===''||option.forum===pickSoft(names.forums,forum));
     const roomId=pick(mine,channel,'channel','list_forum_sessions names the channels each session is in.');
     const gone=entry.channels.find(one=>one.room===roomId);
     entry.channels=entry.channels.filter(one=>one.room!==roomId);
     removed={session:names.sessionName(sessionId),forum:names.forumName(gone.forum||String(roomId).split('/')[0]),channel:names.roomName(roomId),was:FORUM_MODES[gone.mode]};
    }
    const restarted=await saveForum(row,rows);
    return {component:row.name,removed,restarted};
   },
   async read_devices(){
    await fresh();
    if(latest.device)throw Error('Devices and Sharing are on the Manager\'s own page on that computer.');
    const view=await ask('mas_devices',{language:lang});
    const door=view.door||{},most=50;
    const pairing=!view.sharing?'Not sharing.':door.state==='listening'?'Devices on this network can ask to pair.'
     :door.state==='port-busy'?'Its port is busy.':door.state==='no-network'?'No network to share on.':'';
    const requests=(view.requests||[]).map(request=>clean({name:short(request.name,80),platform:short(request.platform,40),
     waiting_for:request.code?'approval (the code shows in the window)':'the device'}));
    // Every paired device uses all of each shared component, and only this computer manages it.
    let roleOf=()=>'Member',access='every paired device uses all of each shared component; managing it stays on this computer',groupsOf=()=>({});
    const paired=(view.devices||[]).map(device=>clean({name:short(device.name,80),name_it_gave:short(device.reported_name,80),
     platform:short(device.platform,40),model:short(device.model,80),system:short(device.system,80),app_version:short(device.app_version,80),
     role:roleOf(device),
     role_before:device.former_role,paired:iso(device.approved),last_seen:iso(device.last_seen)||'never connected',
     connected_through:{network:'this network',pipeline:'Pipeline, through Plaza'}[device.last_via],
     alert_pushes:device.push?'on':'off',
     not_seen_for_days:idleDays(device)>=STALE_DAYS?idleDays(device):undefined}));
    // Sharing's Plaza section (plaza_link.py status) as plainly as it shows: this computer's name, each Plaza offered
    // (the Terminal's and this computer's links) with its state, and the components switched on for Plaza. Approval
    // links and agent ids stay out.
    const link=view.plaza,onPlaza=(view.components||[]).filter(item=>item.on_plaza);
    const plaza=link?clean({computer_name:short(link.computer,80),named_by_owner:!!link.location,
     plazas:plazaChoices(link).slice(0,most).map(({site,current,authorized,link:item})=>{
      const step=(item&&item.waiting||{}).step,connected=!!item&&item.state==='connected',
       linking=!!item&&(item.state==='connecting'||item.state==='waiting');
      return clean({site:short(site,200),this_window:current||undefined,terminal_authorized:authorized||undefined,
       state:!item?'not linked':connected?'linked':linking?(step?'waiting for approval':'connecting'):'failed',
       waiting_for:linking?(step==='signin'?'the person to approve this computer at the site, in a browser on this computer'
        :step==='trust'?'the site owner to approve this computer':undefined):connected&&!item.pipeline?'the site\'s Pipeline':undefined,
       error:item&&!connected?short(item.error,300):undefined});}),
     shared_on_plaza:onPlaza.slice(0,most).map(item=>nameOf(item.component))}):undefined;
    return clean({sharing:!!view.sharing,pairing,access,
     requests:{total:requests.length,items:requests.slice(0,most)},devices:{total:paired.length,items:paired.slice(0,most)},
     components:(view.components||[]).slice(0,most).map(item=>clean({component:nameOf(item.component),shared:!!item.shared,
      ...groupsOf(item),...(link?{on_plaza:!!item.on_plaza}:{})})),plaza});
   },
  };
 }
 // The Components list's own AI actions: find components by words and sort them, or open one (release.py, list_detail.ai_actions).
 const handleList=()=>{if(typeof bridge.actions?.handle==='function')components.handleActions(bridge.actions,{find:'find_components',open:'open_components'});};
 // An older host has no `actions`: the page works as before.
 if(typeof bridge.actions?.handle==='function'){const handlers=aiActions();for(const name of AI_ACTION_IDS)bridge.actions.handle(name,handlers[name]);}
 handleList();

 // --- the Terminal's language, while the page is open -----------------------------------------------------------------
 /** The words the bar and the tabs keep on the page: said when it opens, and again in another language. */
 function relabel(){
  for(const [node,label] of [[saveName,'Save'],[cancelName,'Cancel'],[nameButton,'Set name'],[help,'How to use'],[report,'Problem report'],
   [ownDevicesMode,'Devices'],[componentsMode,'Components']])node.textContent=t(label);
  for(const [node,kind,label] of [[check,'update','Check for updates'],[componentsTab,'cube','Components'],[devicesTab,'devices','Local devices'],
   [sharingTab,'share','Share through Plaza']])node.replaceChildren(icon(kind),t(label));
  nameIcon(more,'more',t('More'));nameIcon(refresh,'restart',t('Refresh'));for(const [node,id] of guides)nameIcon(node,'info',guideName(id));
  titleName.textContent=t('Retis MAS Manager');managerVersion.title=t('The version of this MAS Manager');
  nameField.setAttribute('aria-label',t('MAS Manager name'));if(!nameForm.hidden)nameField.placeholder=(latest&&latest.manager||{}).default||t('MAS Manager name');
  nameButton.title=t('Name this MAS Manager, so this computer\'s Terminals tell it from another MAS Manager here.');
  computersNote.textContent=t('Your other computers\' Managers, on this network or through Plaza. Paired, their coding consultants and this computer\'s can talk.');
  if(!latest)host.textContent=t('This computer');
  if(!savedLine.hidden)tellSaved();
  tellModes();
 }
 // The field being typed in: from its first input to its change, or until it is left.
 let typed=null,coming=null;
 const leftField=()=>{const field=typed;typed=null;try{field?.removeEventListener('blur',leftField);}catch{}};
 const heard={input:({target})=>{if(target===typed)return;leftField();typed=target;target.addEventListener('blur',leftField);},change:leftField};
 if(typeof root.addEventListener==='function')for(const [type,hear] of Object.entries(heard))root.addEventListener(type,hear);
 const typing=()=>{try{return !!typed&&typed.isConnected&&typed.value!=='';}catch{return false;}};
 /** Tells the page in the Terminal's language, once it waits for no answer, nothing is being typed and no popup has been
  * begun; until then it looks again each second. A locale with the same words changes nothing. */
 function follow(){
  clearTimeout(coming);coming=null;
  if(disposed||(language(now.locale)===lang&&!renamed))return;
  if(asking||typing()||(modalNow&&modalNow.holds&&modalNow.holds())){coming=setTimeout(follow,1000);return;}
  retell();
 }
 // Where everything that scrolls inside the page is scrolled to, put back once the same parts are drawn again.
 const SCROLLS=['.ld-rows','.ld-detail','.ld-secondary-body','.mm-logs pre','.mm-modal-body','.mm-section','.mm-browser-list','.mm-ask-box'];
 const scrolled=()=>SCROLLS.map(selector=>[...root.querySelectorAll(selector)].map(node=>[node.scrollTop,node.scrollLeft]));
 const scrollBack=places=>SCROLLS.forEach((selector,at)=>{
  const nodes=[...root.querySelectorAll(selector)];if(nodes.length!==places[at].length)return;
  nodes.forEach((node,index)=>{const [top,left]=places[at][index];if(top)node.scrollTop=top;if(left)node.scrollLeft=left;});
 });
 /** Draws the page's words again from what it holds: the status, the lists with their choices, filters and folds, the open
  * log, question and popup. Nothing is read again; the components' own names come with the next regular status. */
 function retell(){
  const places=scrolled(),top=root.scrollTop,popup=modalNow,panel=chosen&&chosen.shown?{id:chosen.id,make:chosen.shown}:null;
  if(agentsHeld)agentsHeld.keep();
  context=now;lang=language(context.locale);renamed=false;retelling=true;
  try{
   wordWaiting();relabel();presentTitle();
   const [inComponents,inDevices,inSharing,inRelay,inComputers]=[components,devices,sharing,relay,computers].map(list=>{const was=list.state();list.dispose();return was;});
   components=mountComponents(inComponents);devices=mountDevices(inDevices);sharing=mountSharing(inSharing);relay=mountRelay(inRelay);computers=mountComputers(inComputers);
   handleList();
   // Why a read failed, over the lists it fills. One never read yet has no empty line under that, as when the read failed:
   // it waits until its kept places are in, which would draw one.
   const explain=(lists,read,note)=>{if(read){note();return;}for(const list of lists)list.wait(waitingWords);Promise.resolve().then(note);};
   if(latest){tellStatus(latest);render(rows);renderEvents();}else if(statusError)explain([components],false,()=>components.note(errorText(statusError),true));
   if(panel&&chosen&&chosen.id===panel.id)showPanel(panel.make);
   plazaShown='';if(devicesView)drawDevices(devicesView);if(devicesError)explain([devices,sharing],!!devicesView,noteDevices);
   if(computersRows)computers.update(computersRows);if(computersError)explain([computers],!!computersRows,()=>computers.note(spoken(computersError),true));
   if(relayRows)relay.update(relayRows);if(relayNote)explain([relay],!!relayRows,()=>noteRelay(relayNote.words,relayNote.bad));
   if(relayTopShown){relayTopShown='';drawRelayTop();}
   if(!noticeBox.hidden)renderNotice('open-version',true);
   if(asks)confirmBox(asks);
   if(popup)popup.again();
   say(saidNow,statusNote);tellStale();
  }finally{retelling=false;}
  scrollBack(places);root.scrollTop=top;
 }
 relabel();settle=follow;
 load();
 return ()=>{disposed=true;clearTimeout(timer);clearTimeout(staleTimer);clearTimeout(devicesTimer);clearTimeout(relayTimer);clearTimeout(computersTimer);clearTimeout(coming);document.removeEventListener('phemacast:context',onContext);
  leftField();if(typeof root.removeEventListener==='function')for(const [type,hear] of Object.entries(heard))root.removeEventListener(type,hear);
  for(const list of [components,devices,sharing,relay,computers])list.dispose();root.replaceChildren();};
}

globalThis.MasManagerView=Object.freeze({mount,actions,allowedFor,downloads,bytes,nextRefresh,translate,language,unaccepted,reason,refusal,
 MESSAGES,HELP,ALERTS,OPERATIONS,REASONS,EVENTS,AI_ACTION_IDS,AI_SETTINGS});
const bridge=globalThis.phemacastAgentView;
if(bridge&&typeof document!=='undefined'){
 const root=document.querySelector('#mas-manager');
 try{if(root)globalThis.disposeMasManager=mount(root,bridge);}
 catch(error){const message=document.createElement('p');message.setAttribute('role','alert');message.textContent=error.message;root.replaceChildren(message);}
}
})();
