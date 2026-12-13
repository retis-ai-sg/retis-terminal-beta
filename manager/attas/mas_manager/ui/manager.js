/* Retis MAS Manager view. It runs in the Terminal's confined frame and reaches the manager on this computer
 * only through the Phema's one composition reference (bridge.invoke). The manager keeps no Terminal data. */
(()=>{
const REFERENCE='mas-manager';
const STATES={not_installed:'Not installed',installing:'Installing',stopped:'Stopped',starting:'Starting',running:'Running',
 needs_data:'Needs data',needs_server:'Needs its server',unhealthy:'Unhealthy',restarting:'Restarting',waiting:'Waiting'};
// What a row says while a start, stop, restart, removal or roll back it asked for is under way.
const OPERATIONS={start:'Starting…',stop:'Stopping…',restart:'Restarting…',remove:'Removing…',rollback:'Rolling back…'};
// The manager's own reasons beside a state, in the viewer's language. A reason a component gives is shown as it is.
// Only the app hands over what the bundled Terminal needs (its key): after a restart of this computer it waits for it.
const REASONS={'waiting for handover':'Starts when you open Retis Terminal','port closed':'Not answering','keeps crashing':'Keeps crashing','not ready':'Not ready','loading':'Loading',
 'health check answered in an unknown format':'Its health check answered in an unknown format'};
// Components the viewer depends on while this page is open: an update asks before restarting them.
const ASK_BEFORE_RESTART=new Set(['terminal']);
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
  'Computers: pair this computer with your other computers\' Managers on this network, then approve the code on the other computer. Coding consultants shared with paired devices there can then talk with this computer\'s.']},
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
 'No other Retis MAS Manager on this network. Open Retis MAS Manager on your other computer, on the same network.':
  '這個網路上沒有其他 Retis MAS 管理員。請在你的另一台電腦、同一個網路上開啟 Retis MAS 管理員。',
 'No computers match.':'沒有符合的電腦。','On this network':'在這個網路上','Not now':'目前不在','Pair':'配對','Pair again':'重新配對','Forget':'忘記',
 'On {0}, open Retis MAS Manager, Local devices, and approve this computer if it shows the same code.':
  '在 {0} 上開啟 Retis MAS 管理員的「本地裝置」，顯示相同的配對碼時核准這台電腦。',
 'Coding consultants {0} shares with paired devices can talk with this computer\'s.':'{0} 分享給已配對裝置的程式顧問，可以和這台電腦的程式顧問對話。',
 '{0} no longer lets this computer in. Pair again to ask once more.':'{0} 已不再讓這台電腦連線。重新配對即可再次要求。',
 'Forget {0}? Its coding consultants can\'t talk with this computer\'s until you pair again.':'要忘記 {0} 嗎？重新配對前，它的程式顧問無法和這台電腦的對話。',
 'Your other computers\' Managers on this network. Paired, their coding consultants and this computer\'s can talk.':
  '這個網路上你其他電腦的管理員。配對後，它們的程式顧問可以和這台電腦的程式顧問對話。',
 'Computers: pair this computer with your other computers\' Managers on this network, then approve the code on the other computer. Coding consultants shared with paired devices there can then talk with this computer\'s.':
  '電腦：將這台電腦與同一網路上你其他電腦的管理員配對，再到另一台電腦上核准配對碼。那台電腦分享給已配對裝置的程式顧問，就能和這台電腦的程式顧問對話。',
 'Refresh':'重新整理','Check for updates':'檢查更新','How to use':'使用說明','This computer':'這台電腦',
 'Component':'元件','Version':'版本','Status':'狀態','Actions':'操作','State':'目前狀態',
 'Memory':'記憶體','On disk':'磁碟用量','Data':'資料','Platform':'平台','Pairing request':'配對要求','Can use':'可使用',
 'Code':'配對碼','Updates at next start':'下次啟動時更新',
 'Not installed':'未安裝','Installing':'安裝中','Stopped':'已停止','Starting':'啟動中','Running':'執行中','Needs data':'需要資料','Needs its server':'需要伺服器',
 'Unhealthy':'異常','Restarting':'重新啟動中','Waiting':'等待中','Starts when you open Retis Terminal':'開啟 Retis Terminal 時啟動',
 'Starting…':'啟動中…','Stopping…':'停止中…','Restarting…':'重新啟動中…','Removing…':'移除中…','Rolling back…':'復原中…',
 'Loading':'載入中','Not answering':'沒有回應','Keeps crashing':'一再當機','Not ready':'尚未就緒','Attempt {0}':'第 {0} 次嘗試',
 'Health check failed':'健康檢查失敗','Its health check answered in an unknown format':'健康檢查的回應格式無法辨識',
 'Component updates come with new Retis Terminal versions.':'元件更新隨 Retis Terminal 新版本提供。',
 'Install':'安裝','Update':'更新','Start':'啟動','Stop':'停止','Restart':'重新啟動','Roll back':'復原','Logs':'記錄','Remove':'移除',
 'Update to {0}':'更新至 {0}','Not offered for this computer':'此電腦無可用版本',
 'Accept and install':'同意並安裝','Accept and update':'同意並更新','Accept these terms first:':'請先同意以下條款：','Cancel':'取消',
 'Licences':'授權條款','and {0} more':'以及另外 {0} 個','Third-party notices':'第三方授權聲明','No notices.':'沒有授權聲明。',
 'Install downloads these from the Python Package Index (PyPI):':'安裝時會從 Python 套件索引（PyPI）下載以下程式庫：',
 'Restart now':'立即重新啟動','At next start':'下次啟動時','Restart {0} now to finish the update?':'立即重新啟動 {0} 以完成更新？',
 'Remove {0}?':'移除 {0}？','Roll {0} back to {1}?':'要將 {0} 復原到 {1} 嗎？','Keep data':'保留資料','Close':'關閉','Recent events':'最近事件','No events in the last 3 days.':'最近 3 天沒有事件。',
 'Parts list {0} · checked {1}':'元件清單 {0} · 檢查於 {1}','Updates not checked yet.':'尚未檢查更新。',
 'These are the licences of the open-source libraries {0} uses, as their authors published them (in English).':
  '以下是 {0} 使用的開源程式庫授權條款，依作者發布的原文（英文）列出。',
 'Last error: {0}':'最近錯誤：{0}','Updates at next start: {0}':'下次啟動時更新：{0}','{0} failed: {1}':'{0} 失敗：{1}',
 'The manager returned no result.':'管理員沒有回應。','Pending':'待處理','Retis MAS Manager':'Retis MAS 管理員',
 'Problem report':'問題回報','Report saved on this computer: {0}':'回報已存於這台電腦：{0}','Download data':'下載資料','Download {0}':'下載 {0}',
 'Stop download':'停止下載','Downloading: {0}':'下載中：{0}','Download finished':'下載完成','Download failed':'下載失敗',
 'CPU {0}% · memory {1}':'CPU {0}% · 記憶體 {1}','{0} on disk':'磁碟用量 {0}','{0} on disk ({1} data)':'磁碟用量 {0}（資料 {1}）','Data download':'資料下載','Free disk: {0}':'可用磁碟：{0}',
 '{0} keeps crashing.':'{0} 一再當機。','{0} has been unhealthy for a while.':'{0} 已異常一段時間。',
 '{0} could not download its data.':'{0} 無法下載資料。',
 'Choose a Retis component on the left to see it on the right: install it, update it, start or stop it, or read its log.':'在左側選擇 Retis 元件，右側即顯示它：可安裝、更新、啟動、停止或查看記錄。',
 'Updates install beside the current version; Roll back returns to the previous one.':'更新會安裝在目前版本旁；「復原」可回到上一版。',
 'Large data never comes with a component: a component that says Needs data offers its own download.':'大型資料不隨元件安裝；顯示「需要資料」的元件會提供自己的下載。',
 'A component works in your Terminal as soon as it runs: no sign-in or pairing.':'元件一執行，終端即可使用，無需登入或配對。',
 'Remove keeps the component\'s data unless you untick Keep data.':'移除時會保留元件資料，除非取消勾選「保留資料」。'};
// Paired devices (the Devices tab, on this computer only) and a paired device's own view of this page.
Object.assign(MESSAGES,{'Components':'元件','Devices':'裝置','Share with paired devices':'與配對裝置分享',
 'Local devices: approve each device that asks to pair if its code matches, or revoke it later. A paired device uses all of each component you share; starting, stopping, logs and settings stay on this computer.':
  '本地裝置：要求配對的裝置代碼相符時予以核准，之後也可撤銷。配對裝置可使用你分享的每個元件的全部功能；啟動、停止、記錄與設定只能在這台電腦上操作。',
 'Share through Plaza: choose the components your paired devices may use.':
  '經由 Plaza 分享：選擇配對裝置可使用的元件。',
 'Not sharing.':'未分享。','Devices on this network can ask to pair: {0}':'這個網路上的裝置可要求配對：{0}','No network to share on.':'沒有可分享的網路。',
 'Port {0} is busy.':'連接埠 {0} 已被使用。','Waiting for approval':'等待核准','Approve only if this code matches the one on the device.':'只有在代碼與裝置上顯示的相同時才核准。',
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
 'Share on Plaza':'在 Plaza 分享','Not on Plaza.':'未在 Plaza 分享。',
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
Object.assign(MESSAGES,{'Set name':'設定名稱','MAS Manager name':'MAS 管理員名稱',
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
// What happened, as Recent events lists it (prompits.components state events, and the manager's own jobs). A kind not
// listed here is shown as it is.
const EVENTS={installed:'Installed',activated:'Version made current',adopted:'Already running: taken over',started:'Started',
 stopped:'Stopped',exited:'Exited',crashed:'Crashed',crash_loop:'Keeps crashing',start_failed:'Could not start',waiting:'Waiting for Retis Terminal',
 updated:'Updated',rolled_back:'Rolled back',removed:'Removed',settings_changed:'Settings changed',parts_list_accepted:'Parts list accepted',
 install_done:'Install finished',install_failed:'Install failed',update_done:'Update finished',update_failed:'Update failed',
 data_download_started:'Data download started',data_downloaded:'Data downloaded',data_download_failed:'Data download failed',
 report_written:'Problem report saved',included_refused:'The copy in the app was not used',tick_failed:'A routine check failed',
};
Object.assign(MESSAGES,{'Installed':'已安裝','Version made current':'已切換為此版本','Already running: taken over':'已在執行，改由管理員管理',
 'Started':'已啟動','Exited':'已結束','Crashed':'當機','Could not start':'無法啟動','Waiting for Retis Terminal':'等待 Retis Terminal',
 'Updated':'已更新','Rolled back':'已復原','Removed':'已移除','Settings changed':'設定已變更','Parts list accepted':'已接受元件清單',
 'Install finished':'安裝完成','Install failed':'安裝失敗','Update finished':'更新完成','Update failed':'更新失敗',
 'Data download started':'開始下載資料','Data downloaded':'資料已下載','Data download failed':'資料下載失敗',
 'Problem report saved':'已儲存問題回報','The copy in the app was not used':'未使用 App 內附的版本','A routine check failed':'例行檢查失敗',
});
// Why the manager refused settings (prompits.components.settings): it names the field by its id; the page names it as
// the form does and says the rest in the viewer's language.
const REFUSALS=[[/^at most (\d+) entries$/,'at most {0} entries'],[/^must be on or off$/,'must be on or off'],
 [/^must be a number$/,'must be a number'],[/^must be a whole number$/,'must be a whole number'],
 [/^must be from (\S+) to (\S+)$/,'must be from {0} to {1}'],[/^choose one of the offered values$/,'choose one of the offered values'],
 [/^must be text$/,'must be text'],[/^must be 1 to (\d+) characters$/,'must be 1 to {0} characters'],
 [/^(.+) is not allowed here$/,'{0} is not allowed here']];
Object.assign(MESSAGES,{'{0}: {1}':'{0}：{1}','at most {0} entries':'最多 {0} 項','must be on or off':'只能是開或關',
 'must be a number':'必須是數字','must be a whole number':'必須是整數','must be from {0} to {1}':'必須介於 {0} 到 {1}',
 'choose one of the offered values':'請從提供的選項中選擇','must be text':'必須是文字','must be 1 to {0} characters':'必須是 1 到 {0} 個字元',
 '{0} is not allowed here':'不接受 {0}','Unknown settings: {0}':'不明的設定：{0}','{0} has no settings.':'{0} 沒有設定。'});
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
 usage:[['path',{d:'M5 20v-8M12 20V5M19 20v-5'}]]};
// An update waiting is no alert: its row shows it (the version cell and the Update button).
const ALERTS={crash_loop:'{0} keeps crashing.',unhealthy:'{0} has been unhealthy for a while.',
 data_failed:'{0} could not download its data.'};
// States in which a component's program runs: saving its settings restarts it so it reads them.
const RUNNING_STATES=['running','starting','needs_data','needs_server','unhealthy','restarting'];
// What an AI app may ask this view to do (release.py VIEW_ACTIONS), and the only component settings it may change
// (release.py AI_SETTINGS): none decides a connection, a key, trust or where files go.
const AI_ACTION_IDS=Object.freeze(['describe','set_settings','check_updates','read_logs','read_licences','read_devices']);
const AI_SETTINGS=Object.freeze({'local-analyst':['name'],'local-llm':['answers_per_server','longest_answer','longest_wait','context_chars']});
// A paired device that hasn't connected for this many days is marked in the Devices list, so a copy left by a reinstall
// (a new key, a new device) is easy to find and revoke.
const STALE_DAYS=14;
function idleDays(row,now=Date.now()){
 const since=row&&!row.request&&(row.last_seen||row.approved);
 return since?Math.floor((now-since*1000)/86400000):0;
}

function mount(root,bridge){
 const context=bridge.context||{},lang=language(context.locale),t=(key,...values)=>translate(lang,key,...values);
 const el=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!=null)node.textContent=text;return node;};
 const button=(label,onclick,className='')=>{const node=el('button',className,t(label));node.type='button';node.onclick=onclick;return node;};
 const SVG='http://www.w3.org/2000/svg';
 const icon=kind=>{
  const svg=document.createElementNS(SVG,'svg');
  for(const [name,value] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'2','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',focusable:'false'}))svg.setAttribute(name,value);
  for(const [tag,attrs] of ICONS[kind]||[]){const part=document.createElementNS(SVG,tag);for(const [name,value] of Object.entries(attrs))part.setAttribute(name,value);svg.append(part);}
  return svg;
 };
 // An icon button: its name is its text (read aloud, hidden from sight) and its hover text.
 const iconButton=(kind,label,onclick,className='')=>{
  const node=el('button','mm-icon'+(className?' '+className:''));node.type='button';node.title=t(label);
  node.append(icon(kind),el('span','mm-sr',t(label)));node.onclick=onclick;return node;
 };
 const when=seconds=>seconds?new Intl.DateTimeFormat(context.locale||'en',{dateStyle:'short',timeStyle:'short',timeZone:context.timezone}).format(seconds*1000):'—';
 const day=seconds=>new Intl.DateTimeFormat(context.locale||'en',{dateStyle:'short',timeZone:context.timezone}).format(seconds*1000);
 root.className='mm';root.dataset.theme=context.theme||'light';
 // The Terminal also tells this view the Plazas it is on and authorized on (Sharing's Plaza checkboxes follow).
 const onContext=event=>{root.dataset.theme=event.detail.theme||'light';
  if(Array.isArray(event.detail.plazas)&&JSON.stringify(event.detail.plazas)!==JSON.stringify(terminalPlazas)){
   terminalPlazas=event.detail.plazas;if(devicesView)plazaRow(devicesView.plaza);}};
 document.addEventListener('phemacast:context',onContext);
 if(context.sourceMode&&context.sourceMode!=='parameters'){root.replaceChildren(el('p','mm-status','Open this Phema with parameters.'));return ()=>{};}
 /* The view's own name in the viewer's language: the frame's hover text, which is otherwise the view's id ("mas-manager").
  * Sent once; a Terminal that is busy gets it again shortly, and one that refuses it keeps the name it had. */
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
 let statusNote=false;
 const say=(text,fromStatus=false)=>{note.textContent=text;statusNote=fromStatus&&!!text;};
 // This MAS Manager's own name (Alvin, 2026-12-13): with several MAS Managers on one computer, this computer's Terminals
 // show each by its name, with its own components. Only the owner names it, here; an empty name gives back the one its
 // launcher gives, if any. The field shows only while the owner names it, so a status read never wipes what is typed.
 const managerName=el('span','mm-manager-name'),nameForm=el('span','mm-name-form'),nameField=el('input');
 nameField.type='text';nameField.maxLength=40;nameField.setAttribute('aria-label',t('MAS Manager name'));
 const showName=named=>{managerName.textContent=named&&named.name?'· '+named.name:'';};
 const closeName=()=>{nameForm.hidden=true;nameButton.hidden=false;managerName.hidden=false;};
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
  const named=latest&&latest.manager||{};
  nameField.value=named.owner?named.name||'':'';nameField.placeholder=named.default||t('MAS Manager name');
  nameForm.hidden=false;nameButton.hidden=true;managerName.hidden=true;nameField.focus();
 });
 nameButton.title=t('Name this MAS Manager, so this computer\'s Terminals tell it from another MAS Manager here.');
 // A message from the manager, in the viewer's language when the page knows it (a site's name stays as it is).
 const spoken=text=>{for(const [pattern,key] of PLAZA_WORDS){const found=pattern.exec(String(text||''));if(found)return t(key,...found.slice(1));}return t(String(text||''));};
 // list-detail: none, the help's lines of text, not items to choose
 const help=el('details','mm-help'),helpList=el('ul');
 help.append(el('summary',null,t('How to use')),helpList);helpList.replaceChildren(...HELP.map(line=>el('li',null,t(line))));
 // Where the report was saved: on its own line under the bar, since a long path would wrap into the bar.
 const savedLine=el('p','mm-saved');savedLine.hidden=true;savedLine.setAttribute('role','status');
 const report=button('Problem report',async()=>{
  say('');savedLine.hidden=true;
  try{const saved=await call('mas_report',{});savedLine.textContent=t('Report saved on this computer: {0}',saved.path);savedLine.hidden=false;}
  catch(error){say(error.message);}
 });
 const space=el('span','mm-parts');
 // Check for updates: the manager reads its parts list again, which only says what each component offers (nothing
 // downloads or installs), then the page reads the status. Answers why it failed, if it did.
 async function checkUpdates(){
  say('');let failure=null;
  try{const result=await call('mas_check_updates',{});if(result&&result.configured===false)say(t('Component updates come with new Retis Terminal versions.'));}
  catch(error){failure=error;say(error.message);}
  await load();
  return failure;
 }
 const check=button('Check for updates',()=>checkUpdates());
 // Shown once the first status says there is a parts list to check: a manager without one never flashes it.
 check.hidden=true;
 // Components, Local devices (pairing) and Share through Plaza (which components): the owner's three views. A paired
 // device sees only Components.
 const tabs=el('div','mm-tabs'),componentsTab=button('Components',()=>showTab('components'),'mm-tab'),
  devicesTab=button('Local devices',()=>showTab('devices'),'mm-tab'),sharingTab=button('Share through Plaza',()=>showTab('sharing'),'mm-tab');
 // Beside each tab, its ⓘ opens how a device connects to what that tab offers. The Computers step shows only while a
 // coding consultant is installed, as the Computers view does.
 const computersSteps=[];
 const guideOf=id=>{
  // list-detail: none, a tab's steps of text, not items to choose
  const name=t('How to connect: {0}',t(TAB_GUIDES[id].title)),steps=el('ol','mm-guide');
  steps.append(...TAB_GUIDES[id].lines.map(line=>{const step=el('li',null,t(line));
   if(line.startsWith('Computers:')){step.hidden=true;computersSteps.push(step);}return step;}));
  const info=iconButton('info',name,()=>openModal(name,[steps],[button('Close',closeModal)]),'mm-tab-info');return info;
 };
 componentsTab.setAttribute('aria-pressed','true');
 tabs.append(componentsTab,guideOf('components'),devicesTab,guideOf('devices'),sharingTab,guideOf('sharing'));tabs.hidden=true;
 bar.append(host,managerName,nameButton,nameForm,tabs,button('Refresh',()=>{if(tab==='components')return load();loadDevices();if(tab==='sharing'&&sharingMode==='relay')loadRelay();
  if(tab==='devices'&&deviceMode==='computers')loadComputers();}),
  check,report,parts,space,note,help);
 // list-detail: none, a few alert lines over the page, each naming its component
 const alertBox=el('ul','mm-alerts');alertBox.hidden=true;
 // The one-time note about the open version (devices.py NOTICE): shown on the owner's page until the owner closes it.
 const noticeBox=el('div','mm-notice');noticeBox.hidden=true;noticeBox.setAttribute('role','status');
 const dialog=el('section','mm-dialog');dialog.hidden=true;
 // A popup over the page (the frame has no dialog element): a component's settings open here.
 const modal=el('div','mm-modal'),modalBox=el('section','mm-modal-box');modal.hidden=true;
 modalBox.setAttribute('role','dialog');modalBox.setAttribute('aria-modal','true');modal.append(modalBox);
 modal.onclick=event=>{if(event&&event.target===modal)closeModal();};
 if(typeof modalBox.addEventListener==='function')modalBox.addEventListener('keydown',event=>{if(event.key==='Escape')closeModal();});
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
 computersTop.append(el('p','mm-note',t('Your other computers\' Managers on this network. Paired, their coding consultants and this computer\'s can talk.')));
 computersTop.hidden=true;computersList.hidden=true;
 const sharingBox=el('section','mm-sharing'),sharingTop=el('div','mm-share-top'),sharingList=el('div','mm-list-box');
 // Share through Plaza shows its components or the devices that use this computer through Plaza, by one switch.
 const sharingSwitch=el('div','mm-switch'),relayTop=el('div','mm-share-top'),relayList=el('div','mm-list-box');
 const componentsMode=button('Components',()=>showSharing('components'),'mm-tab'),relayMode=button('Devices on Plaza',()=>showSharing('relay'),'mm-tab');
 componentsMode.setAttribute('aria-pressed','true');relayMode.setAttribute('aria-pressed','false');sharingSwitch.append(componentsMode,relayMode);
 relayTop.hidden=true;relayList.hidden=true;
 devicesBox.append(devicesSwitch,devicesTop,devicesList,computersTop,computersList);sharingBox.append(sharingSwitch,sharingTop,sharingList,relayTop,relayList);devicesBox.hidden=true;sharingBox.hidden=true;
 root.replaceChildren(bar,savedLine,noticeBox,alertBox,dialog,componentsBox,devicesBox,sharingBox,modal);

 // Operations this page asked for and is waiting on, shown at once: the manager answers when they are done.
 let disposed=false,timer=null,rows=[],noticesShown=0;const asked=new Map();
 // The last status the manager gave and why the last read failed ('' when it answered); the component whose settings
 // are open in the popup ('' when none is).
 let latest=null,statusError='',settingsOpen='';
 // Installs and updates this page asked for, each with its row's mark when pressed: that row's Install or Update stays
 // disabled until the manager's status shows the row changed (its job running, done or failed), so a second press never
 // asks again. A refused request frees it at once.
 const pressed=new Map();
 const waitingWords=t('Waiting for the manager… {0} s');
 /** What a component's state says: an operation this page waits on, a job pending, or its state (with an install's
  * progress). */
 function stateText(row){
  if(row.operation)return t(OPERATIONS[row.operation.kind]||'Pending');
  if(busy(row))return t(row.job.kind==='update'?'Update':'Install')+' · '+t('Pending');
  let text=t(STATES[row.state]||row.state);
  if(row.state==='installing'&&row.progress&&row.progress.total)text+=' '+Math.floor(row.progress.received*100/row.progress.total)+'%';
  return text;
 }
 // An operation this page is waiting on shows before the manager's next status says so.
 const withAsked=shown=>shown.operation||!asked.has(shown.id)?shown:{...shown,operation:asked.get(shown.id)};
 // Components: each one's name and its state (Alvin, 2026-11-28: a row shows the one or two fields that matter most);
 // the chosen one's fields in groups, buttons and log beside it, and the recent events in a third pane that folds away.
 const components=kit.mountListDetail(componentsBox,{name:'components',label:t('Components'),locale:context.locale,kept:bridge.kept,
  filter:t('Filter components'),
  columns:[{key:'name',label:t('Component')},{key:'state',label:t('Status'),align:'end',text:stateText},{key:'version',label:t('Version'),hidden:true}],
  key:row=>row.id,search:row=>[row.name,row.description,stateText(row),row.version].filter(Boolean).join(' '),
  state:row=>row.operation?'changing':row.state,redraw:'choice',waiting:waitingWords,
  empty:t('No components.'),none:t('No components match.'),detail:(row,pane)=>drawComponent(row,pane),
  secondary:{label:t('Recent events'),minWidth:180,draw:(row,pane)=>drawEvents(pane)}});
 components.wait(waitingWords);
 async function call(operation,parameters){
  const reply=await bridge.invoke({compositionReference:REFERENCE,sourceMode:'parameters',
   input:{operation,parameters,request_key:crypto.randomUUID()}});
  if(reply&&reply.error)throw Error(reply.error);
  if(!reply||!reply.response)throw Error(t('The manager returned no result.'));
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
   say(label?t('{0} failed: {1}',t(label),error.message):error.message);
  }
  finally{if(component&&asked.delete(component))render(rows);}
  await load();
 }
 function schedule(){clearTimeout(timer);if(!disposed)timer=setTimeout(load,nextRefresh(rows));}
 async function load(){
  try{
   const status=await call('mas_status',{language:lang});if(disposed)return;
   latest=status;statusError='';
   rows=status.components||[];
   const consulting=rows.some(row=>CONSULTANTS.has(row.id)&&row.state!=='not_installed');
   devicesSwitch.hidden=!consulting;computersSteps.forEach(step=>{step.hidden=!consulting;});
   if(!consulting&&deviceMode==='computers')showDevices('devices');
   const device=status.device||null;
   host.textContent=(device?t('Paired computer'):t('This computer'))+' · '+(status.host&&status.host.name||'');
   // Only the owner names this MAS Manager, on this computer; a paired device sees its name only.
   showName(status.manager);if(device){nameButton.hidden=true;nameForm.hidden=true;}else if(nameForm.hidden)nameButton.hidden=false;
   // The owner's tabs and problem report are for this computer only; a device may check updates only where it installs.
   tabs.hidden=!!device;report.hidden=!!device;
   const list=status.parts_list||{};
   // Without a parts list (the desktop app), components come with the app: there is nothing to check.
   check.hidden=list.configured===false||!!(device&&!device.install);
   parts.textContent=list.configured===false?t('Component updates come with new Retis Terminal versions.')
    :list.sequence!=null?t('Parts list {0} · checked {1}',list.sequence,when(list.checked_at)):t('Updates not checked yet.');
   if(list.error)say(list.error,true);else if(statusNote)say('');
   space.textContent=status.disk?t('Free disk: {0}',bytes(status.disk.free_bytes)):'';
   renderAlerts(status.alerts||[]);renderNotice(device?null:status.notice);render(rows);renderEvents();
  }catch(error){if(!disposed){statusError=error.message;say(error.message,true);if(!latest)components.note(error.message,true);}}
  schedule();
 }
 function confirmBox(message,choices){
  dialog.replaceChildren(el('p',null,message),...choices);dialog.hidden=false;
 }
 function closeDialog(){dialog.hidden=true;dialog.replaceChildren();}
 function openModal(title,content,footer){
  const head=el('header','mm-modal-head');head.append(el('h3',null,title),iconButton('close','Close',closeModal));
  const main=el('div','mm-modal-body');main.append(...content);
  const foot=el('footer','mm-modal-foot');foot.append(...footer);
  modalBox.setAttribute('aria-label',title);modalBox.replaceChildren(head,main,foot);modal.hidden=false;
 }
 function closeModal(){modal.hidden=true;modalBox.replaceChildren();settingsOpen='';}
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
  if(notices.length)parts.push(button('Licences',()=>showNotices(row)));
  return parts;
 }
 function update(row,terms){
  const component=row.id;
  if(ASK_BEFORE_RESTART.has(component)&&row.process&&row.process.running){
   confirmBox(t('Restart {0} now to finish the update?',row.name),[
    button('Restart now',()=>{closeDialog();run('mas_update',{component,restart:true,accept_terms:terms},'Update');}),
    button('At next start',()=>{closeDialog();run('mas_update',{component,restart:false,accept_terms:terms},'Update');}),
    button('Cancel',closeDialog)]);
   return;
  }
  return run('mas_update',{component,restart:true,accept_terms:terms},'Update');
 }
 function act(row,kind){
  const component=row.id;
  if(kind==='install'){
   // Only terms not accepted before at their version: a removal that kept the data kept the acceptance too.
   const needed=unaccepted(row),terms=needed.map(term=>term.id+'@'+term.version);
   if(!terms.length)return run('mas_install',{component},'Install');
   confirmBox(t('Accept these terms first:'),[...termParts(row,needed,true),button('Accept and install',()=>{closeDialog();run('mas_install',{component,accept_terms:terms},'Install');}),button('Cancel',closeDialog)]);
   return;
  }
  if(kind==='update'){
   // A new version may come with new terms: they are shown and accepted before it installs, as for an install.
   const needed=unaccepted(row),terms=needed.map(term=>term.id+'@'+term.version);
   if(terms.length){
    confirmBox(t('Accept these terms first:'),[...termParts(row,needed,false),button('Accept and update',()=>{closeDialog();update(row,terms);}),button('Cancel',closeDialog)]);
    return;
   }
   return update(row,terms);
  }
  if(kind==='remove'){
   const keep=el('input');keep.type='checkbox';keep.checked=true;const label=el('label');label.append(keep,' '+t('Keep data'));
   confirmBox(t('Remove {0}?',row.name),[label,button('Remove',()=>{closeDialog();run('mas_remove',{component,keep_data:keep.checked},'Remove');},'mm-danger'),button('Cancel',closeDialog)]);
   return;
  }
  if(kind==='rollback'){
   // ↶ sits beside ▶ on a stopped component: it asks first, naming the version it returns to, with Cancel the
   // default (focused, so Enter cancels) (#199).
   const cancel=button('Cancel',closeDialog);
   confirmBox(t('Roll {0} back to {1}?',row.name,row.previous),[button('Roll back',()=>{closeDialog();run('mas_rollback',{component},'Roll back');}),cancel]);
   cancel.focus();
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
   let result=await call('mas_notices',{component:row.id});if(disposed||shown!==noticesShown)return;
   const text=el('pre',null,result.text||t('No notices.'));
   // The licence texts stay as their authors published them; a line in the viewer's language says what they are.
   const about=el('p','mm-note',t('These are the licences of the open-source libraries {0} uses, as their authors published them (in English).',row.name));
   panel.replaceChildren(el('h3',null,t('Third-party notices')+' · '+row.name),about,text,button('Close',()=>{panel.hidden=true;}));panel.hidden=false;
   for(let part=1;result.next!=null&&part<200;part++){
    result=await call('mas_notices',{component:row.id,offset:result.next});
    if(disposed||shown!==noticesShown||panel.hidden)return;
    text.append(result.text);
   }
  }catch(error){say(error.message);}
 }
 async function showLogs(row){
  const panel=logsFor(row);if(!panel)return;
  const shown=++noticesShown;  // the panel shows the logs now: notices still loading stop
  try{
   const result=await call('mas_logs',{component:row.id,lines:200});if(disposed||shown!==noticesShown)return;
   const parts=[el('h3',null,t('Logs')+' · '+row.name)];
   if((result.lines||[]).length||!(result.data_lines||[]).length)parts.push(el('pre',null,(result.lines||[]).join('\n')||'—'));
   if((result.data_lines||[]).length)parts.push(el('h4',null,t('Data download')),el('pre',null,result.data_lines.join('\n')));
   panel.replaceChildren(...parts,button('Close',()=>{panel.hidden=true;}));panel.hidden=false;
  }catch(error){say(error.message);}
 }
 /** The component's settings as a form in a popup over the page: each field's own control, never JSON. Fields of
  * one thing (a group, such as one model server) share a row with what the component says about it now (its health
  * details), the ones it found first; an added entry shows its state under its list, and a field the component can
  * suggest values for offers them. Saving restarts a running component so it reads them; a refused value is said above
  * the buttons and nothing changes. */
 function showSettings(row){
  noticesShown++;  // the panel shows the settings now: notices still loading stop
  const details=row.health&&row.health.details||{},found=details.groups||{},entries=details.items||{},suggested=details.suggestions||{};
  const form=el('div','mm-settings'),controls=[];
  const said=(detail,name)=>{
   if(!detail)return '';
   const text={ready:t('Found · {0} models',detail.count),empty:t('Found · no model ready'),key:t('Asks for a key'),
    error:t('Answers, but not as a model server'),off:t('Not running')}[detail.state]||'';
   return text&&detail.name&&detail.name!==name?text+' · '+detail.name:text;
  };
  const make=field=>{
   let control;
   if(field.type==='boolean'){control=el('input');control.type='checkbox';control.checked=field.value===true;}
   else if(field.type==='list'){
    control=el('textarea');const lines=Array.isArray(field.value)?field.value:[];
    control.rows=Math.min(6,Math.max(2,lines.length+1));control.value=lines.join('\n');control.placeholder=t('One per line');
   }else if(field.type==='choice'){
    control=el('select');
    for(const option of field.options||[]){const node=el('option',null,option.name);node.value=option.value;control.append(node);}
    control.value=field.value;
   }else if(field.type==='secret'){
    // A key is never shown again: the box starts empty, and an empty box keeps the one saved.
    control=el('input');control.type='password';control.setAttribute('autocomplete','off');control.value='';
    control.placeholder=field.set?t('Set · type a new one to replace it'):t('Not set');
    if(field.max_length)control.maxLength=field.max_length;
   }else{
    control=el('input');control.type=field.type==='number'?'number':'text';control.value=field.value==null?'':String(field.value);
    if(field.type==='number'){if(field.minimum!=null)control.min=String(field.minimum);if(field.maximum!=null)control.max=String(field.maximum);control.step=field.integer?'1':'any';}
    else if(field.max_length)control.maxLength=field.max_length;
   }
   controls.push({field,control});return control;
  };
  const groups=new Map(),single=[];
  for(const field of row.settings||[]){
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
     const control=make(field),cell=el('td');control.setAttribute('aria-label',group.name+' · '+field.name);
     if(field.type==='boolean'){const label=el('label','mm-check');label.append(control,el('span',null,field.name));cell.append(label);cells.unshift(cell);}
     else{control.title=field.name;cell.append(control);cells.push(cell);}
    }
    tr.append(...cells,el('td','mm-group-state',said(found[id],group.name)));table.append(tr);
   }
   form.append(table);
  }
  for(const field of single){
   const label=el('label',field.type==='boolean'?'mm-field mm-check':'mm-field'),name=el('span',null,field.name),control=make(field);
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
   form.append(label);
  }
  const valueOf=({field,control})=>field.type==='boolean'?control.checked
   :field.type==='list'?String(control.value||'').split('\n').map(line=>line.trim()).filter(Boolean)
   :field.type==='number'?(String(control.value).trim()===''?field.default:Number(control.value)):control.value;
  const running=RUNNING_STATES.includes(row.state);
  const problem=el('p','mm-error');problem.setAttribute('role','alert');problem.hidden=true;
  const save=button(running?'Save and restart':'Save',async()=>{
   const values={};for(const item of controls)if(item.field.type!=='secret'||item.control.value)values[item.field.id]=valueOf(item);
   save.disabled=true;problem.hidden=true;say('');
   if(running){asked.set(row.id,{kind:'restart'});render(rows);}
   try{
    await call('mas_settings',{component:row.id,values});
    closeModal();say(running?t('{0} restarts with the new settings.',row.name):t('Settings saved'));
   }catch(error){problem.textContent=refusal(error.message,row,t);problem.hidden=false;}
   finally{save.disabled=false;if(asked.delete(row.id))render(rows);}
   await load();
  });
  openModal(t('Settings')+' · '+row.name,[form,problem],[save,button('Cancel',closeModal)]);
  settingsOpen=row.id;
 }
 const LABELS={install:'Install',update:'Update',start:'Start',stop:'Stop',restart:'Restart',rollback:'Roll back',logs:'Logs',remove:'Remove',licences:'Licences',settings:'Settings'};
 function render(list){
  for(const shown of list)if(pressed.has(shown.id)&&pressed.get(shown.id)!==jobMark(shown))pressed.delete(shown.id);
  components.update(list.map(withAsked));
  fillComponent();
 }
 // An action of the chosen component: its icon, then its name, which is also its hover text.
 const labelled=(kind,label,onclick,className='')=>{
  const node=el('button','mm-act'+(className?' '+className:''));node.type='button';node.title=t(label);
  node.append(icon(kind),el('span','mm-label',t(label)));node.onclick=onclick;return node;
 };
 // The chosen component: its name and description, what it says now and its buttons (filled again at each status), and
 // its log or licences when asked for, which stay until another component is chosen.
 let chosen=null;
 function drawComponent(row,pane){
  const head=el('header','mm-head'),name=el('h3','mm-name',row.name),about=el('small','mm-note',row.description||'');about.hidden=!row.description;
  head.append(name,about);
  const facts=el('div','mm-facts'),buttons=el('div','mm-actions'),logs=el('section','mm-logs');logs.hidden=true;
  pane.append(head,facts,buttons,logs);
  chosen={id:row.id,name,about,facts,buttons,logs};
  fillComponent();
  return ()=>{noticesShown++;if(chosen&&chosen.logs===logs)chosen=null;};
 }
 function fillComponent(){
  if(!chosen)return;
  const shown=rows.find(item=>item.id===chosen.id);if(!shown)return;
  const row=withAsked(shown),device=latest&&latest.device;
  chosen.name.textContent=row.name;chosen.about.textContent=row.description||'';chosen.about.hidden=!row.description;
  // What went wrong stays a line of its own over the fields; the fields are in groups, label over value.
  const alerts=[];
  if(!row.available_here&&row.state==='not_installed')alerts.push(el('p','mm-note',t('Not offered for this computer')));
  if(row.job&&row.job.state==='failed')alerts.push(el('p','mm-error',t('{0} failed: {1}',t(row.job.kind==='update'?'Update':'Install'),row.job.error)));
  else if(row.last_error)alerts.push(el('p','mm-error',t('Last error: {0}',row.last_error)));
  const job=row.data_job,why=row.operation?'':reason(row,t),e=kit.escapeHTML;
  const download=job&&job.state==='running'?t('Downloading: {0}',job.last_line||'…'):job&&job.state==='failed'?t('Download failed'):job&&job.state==='done'?t('Download finished'):'';
  const fields=el('div','mm-fields');
  fields.innerHTML=kit.fieldsMarkup([
   {label:t('Status'),fields:[{label:t('State'),markup:`<span class="mm-dot" data-state="${e(row.operation?'changing':row.state)}"></span>${e(stateText(row))}${why?`<small class="mm-why">${e(why)}</small>`:''}`},
    {label:t('Version'),value:row.version||'—'},{label:t('Update'),value:row.update?t('Update to {0}',row.update):''},
    {label:t('Updates at next start'),value:row.pending||''},{label:t('Data download'),value:download}]},
   {label:t('Usage'),fields:[{label:'CPU',value:row.resources?row.resources.cpu_percent+'%':''},{label:t('Memory'),value:row.resources?bytes(row.resources.memory_bytes):''},
    {label:t('On disk'),value:row.disk_bytes?bytes(row.disk_bytes):''},{label:t('Data'),value:row.data_bytes?bytes(row.data_bytes):''}]}],{locale:context.locale});
  chosen.facts.replaceChildren(...alerts,fields);
  const nodes=[],offered=downloads(row);
  for(const item of offered.filter(()=>allowedFor(device,row.id,'download'))){
   const label=offered.length>1?t('Download {0}',item.names&&(item.names[lang]||item.names.en)||item.id):t('Download data');
   nodes.push(labelled('download',label,()=>run('mas_download_data',{component:row.id,data:item.id},'Download data')));
  }
  if(downloading(row)&&allowedFor(device,row.id,'stop_download'))nodes.push(labelled('stop_download','Stop download',()=>run('mas_stop_download',{component:row.id},'Stop download')));
  for(const kind of actions(row).filter(kind=>allowedFor(device,row.id,kind))){
   const node=labelled(kind,LABELS[kind],()=>act(row,kind),kind==='remove'?'mm-danger':JOB_KINDS.has(kind)?'mm-primary':'');
   if(kind==='update'&&row.update)node.title=t('Update to {0}',row.update);
   // A pressed Install or Update waits until the manager's status shows it taken up.
   if(JOB_KINDS.has(kind)&&pressed.has(row.id))node.disabled=true;
   nodes.push(node);
  }
  // While a start, stop, restart, removal or roll back is under way, its buttons stay where they are but wait.
  if(row.operation)for(const node of nodes)node.disabled=true;
  chosen.buttons.replaceChildren(...nodes);
 }
 // Devices (pairing requests first, then the paired devices) and Sharing (each component, and what this computer's
 // installs allow), both from one read of the manager's devices view.
 const devices=kit.mountListDetail(devicesList,{name:'devices',label:t('Local devices'),locale:context.locale,kept:bridge.kept,filter:t('Filter devices'),
  columns:[{key:'name',label:t('Device')},{key:'role',label:t('Role'),align:'end',value:row=>row.request?t('Waiting for approval')
    :idleDays(row)>=STALE_DAYS?t('Not seen for {0} days',idleDays(row)):roleWords(row)},
   {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:row=>row.request?0:1},
   {key:'seen',label:t('Last seen'),hidden:true,sort:'time',value:row=>row.last_seen?row.last_seen*1000:null},
   {key:'paired',label:t('Paired first'),hidden:true,sort:'time',value:row=>row.approved?row.approved*1000:null}],
  sort:{key:'order',descending:false},key:row=>(row.request?'request:':'device:')+row.device,
  state:row=>row.request?'waiting':idleDays(row)>=STALE_DAYS?'stale':'paired',
  empty:t('No devices yet. On the device, open Retis Terminal and choose this computer to pair.'),none:t('No devices match.'),
  detail:(row,pane)=>drawDevice(row,pane)});
 const sharing=kit.mountListDetail(sharingList,{name:'sharing',label:t('Share through Plaza'),locale:context.locale,kept:bridge.kept,filter:t('Filter components'),
  columns:[{key:'name',label:t('Component')},{key:'sharing',label:t('Share'),align:'end',
    value:row=>[row.shared&&t('Devices'),row.on_plaza&&t('On Plaza')].filter(Boolean).join(' · ')||t('Not shared')},
   {key:'shared',label:t('Shared first'),hidden:true,sort:'number',value:row=>row.shared||row.on_plaza?0:1}],
  key:row=>row.component,state:row=>row.shared||row.on_plaza?'shared':'off',
  empty:t('No components.'),none:t('No components match.'),detail:(row,pane)=>drawShared(row,pane)});
 /* Devices on Plaza: each device that has used this computer through Plaza, by its name and whether it is allowed, the chosen
  * one decided beside the list. Plaza keeps and decides them (docs/spec/pipeline-access.md); the Manager reads them
  * through this computer's link on a site, as the owner. */
 const RELAY_ORDER={waiting:0,allowed:1,blocked:2},RELAY_REFRESH=20000;
 const access=row=>row.state==='waiting'?t('Waiting for you'):row.state==='blocked'?t('Blocked'):t('Allowed');
 const deviceName=row=>row.name||t('Unnamed device');
 const relay=kit.mountListDetail(relayList,{name:'relay',label:t('Devices on Plaza'),locale:context.locale,kept:bridge.kept,filter:t('Filter devices'),
  columns:[{key:'name',label:t('Device'),value:deviceName},{key:'access',label:t('Access'),align:'end',value:access},
   {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:row=>RELAY_ORDER[row.state]??3},
   {key:'used',label:t('Last used'),hidden:true,sort:'time',value:row=>row.used?row.used*1000:null},
   {key:'asked',label:t('Asked'),hidden:true,sort:'time',value:row=>row.asked?row.asked*1000:null}],
  shows:[{id:'',label:t('All'),test:()=>true},{id:'waiting',label:t('Waiting'),test:row=>row.state==='waiting'},
   {id:'allowed',label:t('Allowed'),test:row=>row.state==='allowed'},{id:'blocked',label:t('Blocked'),test:row=>row.state==='blocked'}],
  sort:{key:'order',descending:false},key:row=>row.device,state:row=>({waiting:'waiting',allowed:'paired',blocked:'blocked'})[row.state]||'',
  search:row=>[deviceName(row),row.computer,row.account&&row.account.display_name,row.account&&row.account.username,access(row)].filter(Boolean).join(' '),
  waiting:waitingWords,empty:t('No device has used this computer through Plaza yet.'),none:t('No devices match.'),
  detail:(row,pane)=>drawRelay(row,pane)});
 /* Computers: the owner's other computers' Retis MAS Managers on this network, and those this one asked or is paired
  * with (computers.py). Pair asks that computer, whose page shows the same code for the owner to approve there; Forget
  * ends it here. A coding consultant here then talks with one shared there (Alvin, 2026-12-11, "Pair the Managers"). */
 const COMPUTER_ORDER={pending:0,approved:1,new:2},COMPUTERS_REFRESH=5000;
 const computerState=row=>({new:t('Not paired'),pending:t('Waiting for approval there'),approved:t('Paired with this computer'),
  denied:t('Denied there'),revoked:t('Removed there')})[row.state]||t('Unknown');
 const computers=kit.mountListDetail(computersList,{name:'computers',label:t('Computers'),locale:context.locale,kept:bridge.kept,filter:t('Filter computers'),
  columns:[{key:'name',label:t('Computer')},{key:'state',label:t('State'),align:'end',value:computerState},
   {key:'order',label:t('Waiting first'),hidden:true,sort:'number',value:row=>COMPUTER_ORDER[row.state]??3}],
  sort:{key:'order',descending:false},key:row=>row.id,
  state:row=>({pending:'waiting',approved:'paired',denied:'blocked',revoked:'blocked'})[row.state]||'',
  search:row=>[row.name,computerState(row)].join(' '),waiting:waitingWords,
  empty:t('No other Retis MAS Manager on this network. Open Retis MAS Manager on your other computer, on the same network.'),
  none:t('No computers match.'),detail:(row,pane)=>drawComputer(row,pane)});
 let tab='components',devicesTimer=null,devicesShown='',devicesView=null,deviceMode='devices',computersTimer=null,computersShown='';
 let sharingMode='components',relayView=null,relaySite='',relayShown='',relayTopShown='',relayDraft=null,relayTimer=null;
 function showTab(name){
  tab=name;
  for(const [node,id] of [[componentsTab,'components'],[devicesTab,'devices'],[sharingTab,'sharing']])node.setAttribute('aria-pressed',String(name===id));
  componentsBox.hidden=name!=='components';devicesBox.hidden=name!=='devices';sharingBox.hidden=name!=='sharing';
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
  const stop=computersShown?()=>{}:computers.wait(waitingWords);
  try{const view=await call('mas_computers',{});if(!disposed)showComputers(view);}
  catch(error){if(!disposed){computersShown='';computers.note(spoken(error.message),true);}}
  finally{stop();}
  if(!disposed&&tab==='devices'&&deviceMode==='computers')computersTimer=setTimeout(loadComputers,COMPUTERS_REFRESH);
 }
 function showComputers(view){
  const known=new Map((view.computers||[]).map(row=>[row.id,{...row,here:false}]));
  for(const row of view.found||[]){const kept=known.get(row.id);known.set(row.id,kept?{...kept,here:true}:{id:row.id,name:row.name,state:'new',here:true});}
  const list=[...known.values()],waiting=list.filter(row=>row.state==='pending').length;
  computersMode.textContent=t('Computers')+(waiting?' · '+t('{0} waiting',waiting):'');
  const mark=JSON.stringify(list);
  if(mark!==computersShown){computersShown=mark;computers.update(list);}
 }
 /** Pair or Forget: the controls wait, and the list shows the computers as they are after it. */
 async function computerDecide(operation,parameters){
  say('');
  for(const node of computers.panes.detail.querySelectorAll?.('button')||[])node.disabled=true;
  const stop=computers.wait(waitingWords);
  try{await call(operation,parameters);}
  catch(error){say(spoken(error.message));}
  finally{stop();computersShown='';}
  await loadComputers();
 }
 /** One of the owner's other computers: whether it is paired, on this network now, and while it waits the code to
  * compare there; Pair (again) and Forget. */
 function drawComputer(row,pane){
  pane.append(el('h3',null,row.name));
  const fields=el('div','mm-fields'),e=kit.escapeHTML,line=el('div','mm-device');
  const code=row.state==='pending'&&row.code?[{label:t('Code'),markup:`<strong class="mm-code">${e(row.code.slice(0,3)+' '+row.code.slice(3))}</strong>`}]:[];
  fields.innerHTML=kit.fieldsMarkup([{label:t('Computer'),fields:[{label:t('State'),value:computerState(row)},
   {label:t('On this network'),value:row.here?t('Yes'):t('Not now')},...code]}],{locale:context.locale});
  pane.append(fields);
  const hint=row.state==='pending'?t('On {0}, open Retis MAS Manager, Local devices, and approve this computer if it shows the same code.',row.name)
   :row.state==='approved'?t('Coding consultants {0} shares with paired devices can talk with this computer\'s.',row.name)
   :row.state==='denied'||row.state==='revoked'?t('{0} no longer lets this computer in. Pair again to ask once more.',row.name):'';
  if(hint)pane.append(el('p','mm-note',hint));
  if(row.state!=='pending'&&row.state!=='approved'){
   const pair=button(row.state==='new'?'Pair':'Pair again',()=>computerDecide('mas_computer_pair',{manager:row.id}),'mm-primary');
   pair.disabled=!row.here;line.append(pair);
  }
  if(row.state!=='new')line.append(button('Forget',()=>confirmBox(t('Forget {0}? Its coding consultants can\'t talk with this computer\'s until you pair again.',row.name),
   [button('Forget',()=>{closeDialog();computerDecide('mas_computer_forget',{manager:row.id});},'mm-danger'),button('Cancel',closeDialog)]),'mm-danger'));
  if(line.children.length)pane.append(line);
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
  if(!relaySite){drawRelayTop();relay.update([]);relay.note(t('Link this computer to a Plaza first: the devices that use it through Plaza show here.'));again();return;}
  const site=relaySite,stop=relay.wait(waitingWords);
  try{const view=await call('mas_relay_devices',{site});if(!disposed&&site===relaySite)showRelay(view);}
  catch(error){if(!disposed&&site===relaySite){relayView=null;relayShown='';drawRelayTop();relay.note(spoken(error.message),true);}}
  finally{stop();}
  again();
 }
 function showRelay(view){
  relayView=view;drawRelayTop();
  const waiting=view.counts&&view.counts.waiting||0;
  relayMode.textContent=t('Devices on Plaza')+(waiting?' · '+t('{0} waiting',waiting):'');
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
   select.value=relaySite;select.onchange=()=>{relaySite=select.value;relayView=null;relayShown='';relayDraft=null;relay.update([]);loadRelay();};
   where.append(el('strong',null,t('Plaza')),select);
  }else if(sites.length)where.append(el('strong',null,t('Plaza')),el('span','mm-plaza-site',sites[0]));
  const nodes=[where];
  if(view&&view.limit){
   const limit=el('input');limit.type='number';limit.min='0';limit.max='1000';limit.step='1';limit.className='mm-limit';
   limit.setAttribute('aria-label',t('Limit'));limit.value=String(relayDraft??view.limit.seats);limit.oninput=()=>{relayDraft=limit.value;};
   const save=button('Save',()=>{
    const seats=Number(limit.value);
    if(!Number.isInteger(seats)||seats<0||seats>1000){say(t('Choose a limit from 0 to {0} devices.',1000));return;}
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
  catch(error){say(spoken(error.message));relayShown='';}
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
  const remove=button('Remove',()=>confirmBox(t('Remove {0}? It asks again at its next call.',deviceName(row)),
   [button('Remove',()=>{closeDialog();relayDecide('mas_relay_device',{site,device,remove:true});},'mm-danger'),button('Cancel',closeDialog)]),'mm-danger');
  const line=el('div','mm-device');
  line.append(...(row.state==='allowed'?[block]:row.state==='blocked'?[allow]:[allow,block]),remove);
  pane.append(line);
  if(row.state==='waiting'&&row.own)pane.append(el('p','mm-note',t('Your own device waits only when no seat is free: remove a device or raise the limit.')));
 }
 async function loadDevices(){
  clearTimeout(devicesTimer);
  // The first read shows its waiting seconds in both lists; later reads keep what they show.
  const stops=devicesView?[]:[devices.wait(waitingWords),sharing.wait(waitingWords)];
  try{
   const view=await call('mas_devices',{language:lang});if(disposed)return;
   const mark=JSON.stringify(view);
   if(mark!==devicesShown){devicesShown=mark;renderDevices(view);}
  }catch(error){if(!disposed){devices.note(error.message,true);sharing.note(error.message,true);devicesShown='';}}
  finally{for(const stop of stops)stop();}
  // New requests show while the tab is open.
  if(!disposed&&tab!=='components')devicesTimer=setTimeout(loadDevices,5000);
 }
 async function decide(operation,parameters){
  say('');plazaShown='';
  // The controls wait while the manager decides; the lists' filters stay usable.
  for(const scope of [devices.panes.detail,sharing.panes.detail,devicesTop,sharingTop])
   for(const node of scope.querySelectorAll?.('button,input,select')||[])node.disabled=true;
  try{const view=await call(operation,parameters);devicesShown=JSON.stringify(view);renderDevices(view);}
  catch(error){say(spoken(error.message));devicesShown='';await loadDevices();}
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
  return top;
 }
 /** This computer's name (one for every site, paired devices and Bonjour), and the Plazas it links to: a checkbox for
  * each Plaza this Terminal is on or authorized on (the Terminal tells this view their addresses) and each site the
  * Manager links to, and a box for another address. Checking links (approving at the site when it asks); unchecking
  * leaves, after a confirm, and forgets the approval there. Drawn again only when its state changes, so a polling read
  * never wipes what the owner is typing. */
 let plazaShown='',terminalPlazas=Array.isArray(context.plazas)?context.plazas:[];
 const plazaBox=el('div','mm-plaza'),plazaDraft={site:null,location:null};
 const siteKey=value=>String(value||'').trim().toLowerCase().replace(/\/+$/,'');
 /** The Plazas to offer: the Terminal's (its window's own first) and this computer's links, each once. */
 function plazaChoices(plaza){
  const rows=new Map();
  for(const item of terminalPlazas)if(item&&typeof item.url==='string')
   rows.set(siteKey(item.url),{site:item.url,current:!!item.current,authorized:!!item.authorized,link:null});
  for(const link of plaza&&plaza.links||[]){const key=siteKey(link.site);rows.set(key,{site:link.site,current:false,authorized:false,...rows.get(key),link});}
  return [...rows.values()];
 }
 function plazaRow(plaza){
  const mark=JSON.stringify([plaza||null,terminalPlazas]);
  if(mark===plazaShown)return plazaBox;
  plazaShown=mark;plazaBox.replaceChildren();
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
  const otherLine=el('div','mm-share-row');otherLine.append(other,add);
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
   confirmBox(t('Leave {0}? This computer\'s approval there is forgotten.',site),
    [button('Leave',()=>{closeDialog();decide('mas_plaza_disconnect',{site});},'mm-danger'),button('Cancel',closeDialog)]);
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
 function renderDevices(view){
  devicesView=view;
  devicesTop.replaceChildren(shareRow(view,true));sharingTop.replaceChildren(shareRow(view),plazaRow(view.plaza));
  devices.update([...(view.requests||[]).map(request=>({...request,request:true})),...(view.devices||[])]);
  const nameOf=id=>(rows.find(row=>row.id===id)||{}).name||id;
  sharing.update((view.components||[]).map(item=>({...item,name:nameOf(item.component)})));
  if(tab==='sharing'&&sharingMode==='relay'&&!relayView&&relaySites().length)loadRelay();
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
   const approve=button('Approve',()=>decide('mas_device_approve',{device:row.device}),'mm-primary');
   approve.disabled=!row.code;
   fields.innerHTML=kit.fieldsMarkup([{label:t('Pairing request'),fields:[...told,
    {label:t('Code'),markup:row.code?`<strong class="mm-code">${e(row.code.slice(0,3)+' '+row.code.slice(3))}</strong>`:`<small>${e(t('Waiting for the device…'))}</small>`}]}],{locale:context.locale});
   line.append(approve,button('Deny',()=>decide('mas_device_deny',{device:row.device}),'mm-danger'));
   pane.append(fields,el('p','mm-note',t('Approve only if this code matches the one on the device.')),line);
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
  const revoke=button('Revoke',()=>confirmBox(t('Revoke {0}?',row.name),[button('Revoke',()=>{closeDialog();decide('mas_device_revoke',{device:row.device});},'mm-danger'),button('Cancel',closeDialog)]),'mm-danger');
  line.append(button('Rename',()=>renameDevice(row)),revoke);
  pane.append(fields);
  if(idleDays(row)>=STALE_DAYS)pane.append(el('p','mm-note',t('Not seen for {0} days. Revoke it if this device is no longer used.',idleDays(row))));
  pane.append(line);
 }
 /** The owner's own name for a paired device, in a popup: the list redraws the detail while the device is in use. */
 function renameDevice(row){
  const input=el('input');input.type='text';input.maxLength=80;input.value=row.name||'';input.setAttribute('aria-label',t('Name'));
  const label=el('label','mm-field');label.append(el('span',null,t('Name')),input);
  const problem=el('p','mm-error');problem.hidden=true;
  const save=button('Save',()=>{
   const name=input.value.trim();
   if(!name){problem.textContent=t('Give a name.');problem.hidden=false;return;}
   closeModal();if(name!==row.name)decide('mas_device_rename',{device:row.device,name});
  },'mm-primary');
  input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();save.click();}};
  openModal(t('Rename {0}',row.name),[label,el('small','mm-note',t('A name you will recognise, such as Kitchen iPad.')),problem],[save,button('Cancel',closeModal)]);
  input.focus();input.select();
 }
 /** A component's Share switch (every paired device uses all of it) and its Plaza switch. */
 function drawShared(row,pane){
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
  }
 }
 /** The one-time note after the update to the open version, with a link to the Devices tab; OK closes it for good. */
 function renderNotice(notice){
  if(notice!=='open-version'){noticeBox.hidden=true;noticeBox.replaceChildren();return;}
  if(!noticeBox.hidden)return;
  const seen=async()=>{noticeBox.hidden=true;try{await call('mas_notice_seen',{});}catch(error){say(spoken(error.message));}};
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
  for(const event of list.slice().reverse())items.append(el('li',null,[when(event.at),name(event.component),t(EVENTS[event.kind]||event.kind)].filter(Boolean).join(' · ')));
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
    return {computer:latest.host&&latest.host.name||'',components:rows.map(facts),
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
    say(t('Settings saved'));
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
    if(list.configured===false)throw Error(en('Component updates come with new Retis Terminal versions.')+' There is nothing to check.');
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
 // An older host has no `actions`: the page works as before.
 if(typeof bridge.actions?.handle==='function'){const handlers=aiActions();for(const name of AI_ACTION_IDS)bridge.actions.handle(name,handlers[name]);
  // The Components list's own: find components by words and sort them, or open one (release.py, list_detail.ai_actions).
  components.handleActions(bridge.actions,{find:'find_components',open:'open_components'});}
 load();
 return ()=>{disposed=true;clearTimeout(timer);clearTimeout(devicesTimer);clearTimeout(relayTimer);clearTimeout(computersTimer);document.removeEventListener('phemacast:context',onContext);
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
