/* Local Chat (本機對話; Alvin, 2026-12-05, Office LLM plan): ask the models on the computer that serves it, from that
   computer or from a phone paired with it or reaching it through Plaza. It talks to Local LLM through one reference,
   `local-chat`. Each person's conversations are a list beside the chosen conversation (phemacast's list-detail kit);
   the message box sits at the foot of the conversation, and the answer comes in piece by piece: the page reads it every
   0.4 s, with the place in line and the seconds while it waits, drawn as Markdown (markdown.js: elements and text only,
   never a model's HTML). It follows each of the person's answers on its own, so a second question may wait in line while
   the first is written (Local LLM allows one running and one waiting). The model picker is one menu with a heading for
   each model server of that computer ("MacMini · Ollama"), offering only the models its administrator allows, read again
   each time the menu opens. The message box is the page's own field (AGENTS.md, the Local Chat exception); an AI app reaches it through `ask`, and also
   `new_conversation` and `choose_model`. The admin page (admin.js) shows as a tab only for those its operations answer.
   Phases 1 to 3 (2026-12-09): each question and answer has its versions (‹1/2›), an answer can be asked again and a
   question edited and sent again, a message deleted (after a confirm); a conversation is renamed, pinned first, and
   exported as Markdown; each answer shows its tokens, speed and first token, and a reasoning model's thinking folded
   above it; a meter shows how much of the model's context the next question starts with. Each conversation may have its
   own system prompt and one of the administrators' presets, and each person writes instructions for all of theirs.
   Documents (PDF, Word, text) are attached through the Terminal's bounded file pick and sent in parts; answers cite
   them by number, with the office library's collections a conversation asks against. The new typing boxes (a name, an
   edited question, the system prompt, the instructions) are reached by AI actions too; deletes never are.
   Phase 4 (2026-12-09): up to four pictures go with a question (the Terminal's picture pick, at most 1024 px a side;
   pasted or dropped too where the Terminal offers it), shown as thumbnails drawn on the frame's own canvas, for a model
   the menu marks "pictures"; an AI app attaches one through `attach_image`. While it answers, a model may call tools:
   each call shows folded above the answer, like thinking, with Allow and Skip when the administrators' setting asks
   first (never an AI action), and the page carries a Terminal read to the person's Terminal as a data request. */
(()=>{
'use strict';
const bridge=globalThis.phemacastAgentView;
const root=document.querySelector('#local-chat');
if(!bridge||!root)return;
const kit=globalThis.phemacastListDetail;
if(!kit||typeof kit.mountListDetail!=='function'){root.textContent=String(bridge.context?.locale||'').startsWith('zh')?'這個檢視版本缺少清單元件。':'This view release lacks its list-detail kit.';return;}
const REF='local-chat',POLL_MS=400,CALL_SECONDS=60,FILE_SECONDS=120,ACTIVE=['waiting','writing'];
const ZH={'Something went wrong.':'發生錯誤。','Local Chat':'本機對話','Chat':'對話','Admin':'管理','New conversation':'新對話','How to Use':'使用說明','Conversations':'對話',
 'Conversation':'對話','Changed':'更新','Search conversations':'搜尋對話','No conversations yet.':'還沒有對話。','answering':'回答中',
 'Model':'模型','Choose a model':'選擇模型','No model':'沒有模型','Send':'送出','Stop':'停止','Copy':'複製','Copied':'已複製',
 'Delete':'刪除','Confirm delete':'確認刪除','Cancel':'取消','You':'您','Loading…':'載入中…','Loading… {0} s':'載入中… {0} 秒','Ask anything. The answer comes from {0} on {1}; nothing leaves that computer.':'問任何問題。回答來自 {1} 上的 {0}，內容不會離開那台電腦。',
 'Waiting · {0} ahead · {1} s':'排隊中 · 前面 {0} 位 · {1} 秒','Waiting · {0} s':'排隊中 · {0} 秒','Thinking… {0} s':'思考中… {0} 秒',
 'Writing… {0} s':'回答中… {0} 秒','Stopped':'已停止','Write a question first.':'請先輸入問題。','waiting':'排隊中',
 'Sending… {0} s':'送出中… {0} 秒','Waiting for Local LLM… {0} s':'等待本機 LLM… {0} 秒',
 'The administrator keeps a log of questions and answers on this computer.':'管理員會在這台電腦上記錄問題與回答。',
 'Select the text to copy it; this window cannot copy for you.':'請選取文字後複製；這個視窗無法替您複製。',
 'Local LLM did not answer in time.':'本機 LLM 未及時回應。','Local LLM returned no result.':'本機 LLM 沒有回傳結果。',
 'Ctrl+Enter or ⌘+Enter sends.':'按 Ctrl+Enter 或 ⌘+Enter 送出。','Ask a question':'輸入問題','The view closed.':'檢視已關閉。',
 'Deleted':'已刪除','Conversations are kept {0} days on that computer.':'對話在那台電腦上保留 {0} 天。',
 // Phases 1 to 3.
 'Edit':'編輯','Answer again':'重新回答','Save and send':'儲存並送出','Delete this message?':'要刪除這則訊息嗎？','Rename':'重新命名',
 'Pin':'釘選','Unpin':'取消釘選','Pinned':'已釘選','Export':'匯出','Settings':'設定','Save':'儲存','Close':'關閉','Name':'名稱',
 'Preset':'預設提示','No preset':'不使用預設提示','System prompt':'系統提示','Instructions for the model in this conversation':'這個對話給模型的指示',
 'My instructions':'我的指示','Instructions for all your conversations, such as how to answer. Nothing else is remembered.':'給您所有對話的指示，例如回答的方式。不會自動記住其他內容。',
 'Library':'文件庫','Ask against':'詢問的集合','No library collections yet.':'還沒有文件庫集合。','{0} files':'{0} 個檔案','1 file':'1 個檔案','{0} passages':'{0} 個段落','1 passage':'1 個段落',
 'Attach':'附加文件','Remove':'移除','Remove {0}?':'要移除 {0} 嗎？','Reading…':'讀取中…','Read whole only':'僅能整份讀取',
 'Sending {0} · part {1} of {2}':'傳送 {0} · 第 {1}/{2} 部分','Reading the documents… {0} s':'讀取文件中… {0} 秒','Attached {0}.':'已附加 {0}。',
 'Thinking':'思考過程','Sources: {0}':'來源：{0}','Not read: {0}':'未讀取：{0}','p. {0}':'第 {0} 頁',
 '{0} tokens':'{0} 個詞元','≈{0} tokens':'約 {0} 個詞元','{0} tokens/s':'每秒 {0} 個詞元','first token {0} s':'首個詞元 {0} 秒','{0} s':'{0} 秒',
 'Context {0} of {1} tokens':'上下文 {0} / {1} 詞元','older messages no longer fit':'較早的訊息已放不下','documents whole':'文件整份',
 'document passages':'文件段落','Previous version':'上一版','Next version':'下一版','Saved':'已儲存',
 'This window cannot save files: select the text and copy it into a file with this name.':'這個視窗無法儲存檔案：請選取文字，複製到以此命名的檔案。',
 'Previous part':'上一部分','Next part':'下一部分','{0} · part {1} of {2}':'{0} · 第 {1}/{2} 部分',
 'This Terminal cannot choose files yet. Update it to attach documents.':'這個終端機還不能選擇檔案。請更新後再附加文件。',
 'Settings apply to the new conversation once its first question is asked.':'設定會在新對話送出第一個問題時套用。',
 // Phase 4: pictures and tools.
 'Picture':'圖片','pictures':'可讀圖片','Remove picture':'移除圖片','Sending the picture… {0} s':'傳送圖片中… {0} 秒',
 'This Terminal cannot choose pictures yet. Update it to attach pictures.':'這個終端機還不能選擇圖片。請更新後再附加圖片。',
 'Allow':'允許','Skip':'略過','Allow this call?':'要允許這次呼叫嗎？','asking':'等待同意','running':'進行中','skipped':'已略過',
 'Waiting for your OK… {0} s':'等待您的同意… {0} 秒','Reading your Terminal… {0} s':'讀取您的終端機… {0} 秒',
 'Using tools… {0} s':'使用工具中… {0} 秒','Allowed':'已允許','Skipped':'已略過',
 'Tools in answers':'回答時使用工具','Use at once':'直接使用','Ask before each call':'每次呼叫前詢問','Ask once a conversation':'每個對話詢問一次',
 // The admin page's words (admin.js).
 'Models':'模型','Now':'目前','People':'使用者','Log':'紀錄','Refresh':'重新整理','Search models':'搜尋模型',
 'Server':'伺服器','default':'預設','offered':'提供中','not offered':'未提供','Offer every model':'提供所有模型','About':'概要',
 'Offered in Local Chat':'在本機對話中提供','Default model':'預設模型','Yes':'是','No':'否','Stop offering it':'停止提供','Offer it':'提供',
 'Make it the default':'設為預設','Offer at least one model.':'請至少提供一個模型。','Search':'搜尋','Who':'使用者',
 'State':'狀態','Nothing is running.':'目前沒有進行中的回答。','Answer':'回答','Came':'來源','Stop it':'停止',
 'Writing · {0} s':'回答中 · {0} 秒','This network':'這個網路','Through Plaza':'透過 Plaza','This computer':'這台電腦',
 'Paired device':'配對裝置','Plaza account':'Plaza 帳號','Search people':'搜尋使用者','Last used':'最後使用',
 'Questions this month':'本月提問數','Nobody has asked yet.':'還沒有人提問。','Kind':'類型','First used':'首次使用',
 'Conversations kept':'保存的對話','Delete history':'刪除對話紀錄',"Delete {0}'s {1} conversations? This can't be undone. The log keeps its entries.":'要刪除 {0} 的 {1} 個對話嗎？刪除後無法復原。紀錄中的項目會保留。',
 'Deleted {0} conversations.':'已刪除 {0} 個對話。','Search the log':'搜尋紀錄','When':'時間','The log is empty.':'紀錄是空的。',
 'Older entries':'較早的項目','Question':'問題','Seconds':'秒數','done':'完成','stopped':'已停止','error':'錯誤',
 '{0} entries · part {1} of {2}':'{0} 筆 · 第 {1} / {2} 部分','Search settings':'搜尋設定','Setting':'設定','Value':'值','On':'開啟',
 'Off':'關閉','Default':'預設','In effect at once. Model server addresses are set in Retis MAS Manager.':'立即生效。模型伺服器位址請在 Retis MAS Manager 設定。',
 'Turn the log off':'關閉紀錄','Turn the log on':'開啟紀錄','Keep':'保留','{0} days':'{0} 天',
 'On: every question and answer is kept {0} days on this computer.':'開啟：每個問題與回答都會在這台電腦上保留 {0} 天。',
 'Off: questions and answers are not kept, beyond each person’s own history.':'關閉：除了每個人自己的對話紀錄外，不保存問題與回答。',
 '{0} of {1} models offered.':'提供 {1} 個模型中的 {0} 個。','Every model found is offered.':'提供找到的所有模型。',
 'Every model was already offered.':'原本就已提供所有模型。','It was already offered.':'這個模型原本就已提供。',
 'It was already not offered.':'這個模型原本就未提供。','It was already the default.':'這個模型原本就是預設模型。',
 'The log was already on.':'紀錄原本就已開啟。','The log was already off.':'紀錄原本就已關閉。',
 'Which devices may use Local LLM is set in Retis MAS Manager (Sharing).':'哪些裝置可使用本機 LLM 由 Retis MAS Manager（共用）決定。',
 'No model server with models is running on this computer.':'這台電腦上沒有提供模型的模型伺服器在執行。',
 'Presets':'預設提示','Search presets':'搜尋預設提示','No presets yet.':'還沒有預設提示。','New preset':'新增預設提示','Prompt':'提示',
 'Temperature':'溫度','Answer length':'回答長度',"The model's own":'模型預設','As long as the model allows':'模型允許的最長長度',
 '{0} tokens at most':'最多 {0} 個詞元','Delete preset':'刪除預設提示','Delete the preset {0}? Conversations that use it keep their own system prompt.':'要刪除預設提示 {0} 嗎？使用它的對話會保留自己的系統提示。',
 '0 to 2; empty: the model’s own.':'0 到 2；留空則使用模型預設。','64 to 32768 tokens; empty: as long as the model allows.':'64 到 32768 個詞元；留空則為模型允許的最長長度。',
 'Collections':'集合','Search collections':'搜尋集合','Collection':'集合','Files':'檔案','Passages':'段落','Read again':'重新讀取',
 'Folder':'資料夾','Embedding model':'嵌入模型','Not set':'未設定','The folder and the embedding model are set in Retis MAS Manager (Local LLM settings).':'資料夾與嵌入模型請在 Retis MAS Manager（本機 LLM 設定）中設定。',
 'Reading {0}':'讀取中 {0}','Read':'讀取時間','ready':'已讀取','Ready':'已讀取','{0} ready':'已讀取 {0} 個','Waiting to be read':'等待讀取','No collections yet.':'還沒有集合。','Characters':'字元數',
 'Local AssetStorage':'本機資產儲存','Found':'已找到','Not found':'未找到'};
const SAID_ZH={'Local LLM could not check who asked. Restart Local LLM from Retis MAS Manager.':'本機 LLM 無法確認提問者。請從 Retis MAS Manager 重新啟動本機 LLM。',
 'Write a question first.':'請先輸入問題。','The administrator has not allowed that model.':'管理員未開放這個模型。',
 'That model is not on this computer now.':'這台電腦目前沒有這個模型。','You have an answer running and one waiting. Wait for one to finish.':'您已有一個回答進行中、一個在排隊。請等其中一個完成。',
 'Wait for the answer in this conversation to finish.':'請等這個對話的回答完成。','No such conversation.':'找不到這個對話。',
 'Stop the answer in this conversation first.':'請先停止這個對話的回答。','It waited too long in line. Ask again.':'排隊太久，請重新提問。',
 'It reached the longest answer.':'已達最長回答時間。','The model gave no answer.':'模型沒有回答。','The answer failed. Try again.':'回答失敗，請再試一次。',
 'Stopped by the administrator.':'已被管理員停止。','The administrator has not allowed any model here yet.':'管理員尚未開放任何模型。',
 'Model server addresses are set in Retis MAS Manager.':'模型伺服器位址請在 Retis MAS Manager 設定。','Confirm before deleting a history.':'刪除對話紀錄前請先確認。',
 'That log entry is gone.':'這筆紀錄已不存在。',
 'That question is too long for this model. Shorten it, or choose a model that reads more.':'這個問題對這個模型來說太長了。請縮短問題，或選擇能讀取更多內容的模型。',
 'That message is gone.':'這則訊息已不存在。','That question is gone.':'這個問題已不存在。','Give the conversation a name.':'請為對話命名。',
 'That preset is gone.':'這個預設提示已不存在。','Choose a PDF, Word (.docx), text, Markdown or CSV file.':'請選擇 PDF、Word（.docx）、文字、Markdown 或 CSV 檔案。',
 'Choose a file up to 10 MB.':'請選擇 10 MB 以內的檔案。','Wait for your other file to finish sending.':'請等另一個檔案傳送完成。',
 'That file is no longer on its way. Choose it again.':'這個檔案已不在傳送中，請重新選擇。','The file arrived incomplete. Choose it again.':'檔案未完整送達，請重新選擇。',
 'This PDF has no text to read; it may be scanned pictures.':'這個 PDF 沒有可讀取的文字，可能是掃描的圖片。','This PDF could not be read.':'無法讀取這個 PDF。',
 'This PDF is protected with a password. Save a copy without one.':'這個 PDF 有密碼保護。請另存一份沒有密碼的檔案。',
 'This Word document could not be read. Save it as .docx and try again.':'無法讀取這個 Word 文件。請另存為 .docx 後再試。',
 'That document is gone.':'這份文件已不存在。','Choose the file again.':'請重新選擇檔案。','Another preset has that name.':'已有同名的預設提示。',
 'Confirm before deleting a preset.':'刪除預設提示前請先確認。',
 'Local AssetStorage is not running on this computer. Install or start it in Retis MAS Manager.':'這台電腦上的本機資產儲存未在執行。請在 Retis MAS Manager 安裝或啟動它。',
 "No embedding model is chosen: the administrator chooses one in Local LLM's settings in Retis MAS Manager.":'尚未選擇嵌入模型：請管理員在 Retis MAS Manager 的本機 LLM 設定中選擇。',
 "No library folder is chosen: the administrator chooses one in Local LLM's settings in Retis MAS Manager.":'尚未選擇文件庫資料夾：請管理員在 Retis MAS Manager 的本機 LLM 設定中選擇。',
 'The library folder is not available. Connect its drive, or choose another in Retis MAS Manager.':'無法使用文件庫資料夾。請連接它所在的磁碟，或在 Retis MAS Manager 中選擇其他資料夾。',
 // The rest of what Local LLM may refuse with (F20): every refusal it sends has its words here or in SAID_PATTERNS.
 'Give the models people may use as a list.':'請以清單列出可使用的模型。',
 'Give an operation, its parameters and a request key.':'請提供操作、參數與請求金鑰。',
 'Name the conversation.':'請為對話命名。','Say whether it is pinned.':'請說明是否要釘選。',
 'Give a system prompt, a preset or library collections.':'請提供系統提示、預設提示或文件庫集合。',
 "The temperature is a number from 0 to 2, or empty for the model's own.":'溫度是 0 到 2 之間的數字；留空則使用模型自己的設定。',
 'Send the file in parts.':'請分段傳送檔案。','Send the parts in order.':'請依序傳送檔案的各部分。',
 'Local LLM is receiving other files. Try again in a moment.':'本機 LLM 正在接收其他檔案，請稍後再試。',
 'Give the text to attach.':'請提供要附加的文字。','Name the text as a .md, .txt or .csv file.':'請將文字命名為 .md、.txt 或 .csv 檔案。',
 // A document Local LLM could not read, and why.
 'Local LLM cannot read PDF files: its PDF library is missing. Install Local LLM again in Retis MAS Manager.':'本機 LLM 無法讀取 PDF 檔案：缺少 PDF 程式庫。請在 Retis MAS Manager 重新安裝本機 LLM。',
 'This Word document has no text to read.':'這個 Word 文件沒有可讀取的文字。','This Word document is too large to read.':'這個 Word 文件太大，無法讀取。',
 'This file has no text.':'這個檔案沒有文字。','This document has no text to read.':'這份文件沒有可讀取的文字。',
 'Its passages could not be kept.':'無法保存它的段落。','its passages are still being read':'它的段落仍在讀取中。',
 'its passages are not kept':'它的段落未保存。','The library could not be read. Try again.':'無法讀取文件庫，請再試一次。',
 'Larger than 50 MB; it is left out.':'超過 50 MB，已略過。','It could not be opened.':'無法開啟。',
 // The Terminal's file pick.
 'Select a file from an explicit user action.':'請親自點選來選擇檔案。','That part of the file does not exist.':'檔案沒有這個部分。',
 // Phase 4: pictures, and the tools a model calls (each call's result shows folded under its name).
 'Local LLM is holding many pictures. Try again in a moment.':'本機 LLM 目前保留了許多圖片，請稍後再試。',
 'That picture is gone.':'這張圖片已不存在。','That picture is no longer here. Choose it again.':'這張圖片已不在，請重新選擇。',
 'Choose a PNG, JPEG or WebP picture.':'請選擇 PNG、JPEG 或 WebP 圖片。',
 'Choose a picture up to 1024 pixels on its longest side.':'請選擇長邊不超過 1024 像素的圖片。',
 'This picture is too large to send. Choose a smaller one.':'這張圖片太大，無法傳送。請選擇較小的圖片。',
 'Select an image from an explicit user action.':'請親自點選來選擇圖片。',
 'Choose a PNG, JPEG or WebP image up to 10 MB.':'請選擇 10 MB 以內的 PNG、JPEG 或 WebP 圖片。',
 'Choose an image up to 40 megapixels.':'請選擇 4000 萬像素以內的圖片。',
 'This picture is still too large after shrinking. Choose a simpler one.':'這張圖片縮小後仍然太大，請選擇較簡單的圖片。',
 'Say whether the call may run.':'請說明是否允許這次呼叫。','That answer has ended.':'這個回答已結束。',
 'That call is not waiting for your Terminal.':'這次呼叫並未等待您的終端機。','That call is not waiting for your OK.':'這次呼叫並未等待您的同意。',
 'The person did not allow this call.':'您未允許這次呼叫。',
 'The person did not answer in time, so this call did not run.':'您未及時回應，這次呼叫沒有執行。',
 "No room is left in this model's window for that result.":'這個模型的上下文已放不下這個結果。',
 'Your Terminal did not answer. Keep the Local Chat page open while the answer is written.':'您的終端機沒有回應。回答撰寫期間請保持本機對話頁面開啟。',
 'Only an answer the Local Chat page follows may read your Terminal.':'只有本機對話頁面正在追蹤的回答可以讀取您的終端機。',
 'This Terminal offers agents no tools.':'這個終端機不提供工具給代理程式。','Your Terminal did not answer.':'您的終端機沒有回應。',
 'Your Terminal could not run it.':'您的終端機無法執行。','The tool failed.':'工具執行失敗。',
 'This conversation has no documents.':'這個對話沒有文件。','The library has no collections to search yet.':'文件庫還沒有可搜尋的集合。',
 'No passage of the documents is near that.':'文件中沒有相關的段落。',
 'None of your other conversations holds those words.':'您的其他對話中沒有這些字詞。',
 'That is not an arithmetic expression.':'這不是算式。','It divides by zero.':'除以零。'};
const HELP={en:['Ask in the box at the foot of the conversation; Ctrl+Enter or ⌘+Enter sends. The answer comes in as it is written; Stop ends it. If the model server is busy, your question waits in line and the page shows how many are ahead.',
  'Each conversation is yours alone and stays on the computer that runs the models. Choose a model from the menu at the top; New conversation starts afresh.',
  'Edit a question to send it again, or answer it again: each makes another version, and ‹ › moves between them. Settings gives a conversation its own system prompt, a preset and library collections; My instructions apply to all of yours.',
  'Attach a PDF, Word or text file (up to 10 MB): the model reads it whole when it fits, else the passages nearest your question, and cites them by number.',
  'Picture adds up to four pictures (PNG, JPEG or WebP) to a question, for a model marked “pictures” in the menu. While it answers, a model may search the library, this conversation’s documents and your other conversations, check the time, calculate, and read your Terminal windows; each call shows folded above the answer, and the administrator decides whether you are asked first.'],
 zh:['在對話下方的輸入框提問；按 Ctrl+Enter 或 ⌘+Enter 送出。回答會邊寫邊顯示；按「停止」可結束。模型伺服器忙碌時，您的問題會排隊，頁面會顯示前面還有幾位。',
  '每個對話只屬於您，並保存在執行模型的那台電腦上。從上方選單選擇模型；「新對話」會重新開始。',
  '可編輯問題後重新送出，或讓模型重新回答：每次都會產生新版本，用 ‹ › 切換。「設定」可為對話指定系統提示、預設提示與文件庫集合；「我的指示」會套用到您所有的對話。',
  '可附加 PDF、Word 或文字檔（10 MB 以內）：放得下時模型會讀取整份文件，否則讀取與問題最相關的段落，並以編號標示出處。',
  '「圖片」可為問題附加最多四張圖片（PNG、JPEG 或 WebP），給選單中標示「可讀圖片」的模型讀取。回答時，模型可以搜尋文件庫、這個對話的文件與您的其他對話，查看時間、計算，以及讀取您的終端機視窗；每次呼叫都摺疊顯示在回答上方，是否先詢問您由管理員決定。']};
const context=bridge.context||{};
let locale=String(context.locale||'en'),disposed=false;
const zh=()=>/^zh/i.test(locale);
const t=s=>(zh()&&ZH[s])||s;
// Local LLM's refusals and notes that carry a number or a name, each with its Chinese (F20).
const SAID_PATTERNS=[
 [/^A question may be at most (\d+) characters\.$/,'問題最多 {0} 個字元。'],
 [/^Could not reach (.+)\.$/,'無法連線到 {0}。'],
 [/^(.+) answered (\d+): (.*)$/s,'{0} 回應 {1}：{2}'],
 [/^Unknown settings: (.+)$/,'未知的設定：{0}'],
 [/^([a-z0-9_]+): must be on or off$/,'{0}：必須是開啟或關閉。'],
 [/^([a-z0-9_]+): must be a number$/,'{0}：必須是數字。'],
 [/^([a-z0-9_]+): must be a whole number$/,'{0}：必須是整數。'],
 [/^([a-z0-9_]+): must be from (\S+) to (\S+)$/,'{0}：必須介於 {1} 到 {2}。'],
 [/^([a-z0-9_]+): choose one of the offered values$/,'{0}：請選擇提供的選項之一。'],
 [/^([a-z0-9_]+): must be text$/,'{0}：必須是文字。'],
 [/^([a-z0-9_]+): must be 1 to (\d+) characters$/,'{0}：必須是 1 到 {1} 個字元。'],
 [/^([a-z0-9_]+): at most (\d+) entries$/,'{0}：最多 {1} 項。'],
 [/^([a-z0-9_]+): (?:.+ )?is not allowed here$/,'{0}：不接受這個值。'],
 [/^Choose up to (\d+) library collections\.$/,'最多選擇 {0} 個文件庫集合。'],
 [/^A system prompt may be at most (\d+) characters\.$/,'系統提示最多 {0} 個字元。'],
 [/^A name may be at most (\d+) characters\.$/,'名稱最多 {0} 個字元。'],
 [/^Instructions may be at most (\d+) characters\.$/,'指示最多 {0} 個字元。'],
 [/^Attach at most (\d+) characters at a time\.$/,'每次最多附加 {0} 個字元。'],
 [/^A conversation holds at most (\d+) documents\.$/,'每個對話最多 {0} 份文件。'],
 [/^There may be at most (\d+) presets\.$/,'預設提示最多 {0} 個。'],
 [/^Give the preset a name of up to (\d+) characters\.$/,'請為預設提示命名，最多 {0} 個字元。'],
 [/^Write the preset's prompt, up to (\d+) characters\.$/,'請輸入預設提示的內容，最多 {0} 個字元。'],
 [/^The answer length is (\d+) to (\d+) tokens, or empty for as long as the model allows\.$/,'回答長度為 {0} 到 {1} 個詞元；留空則以模型允許的長度為準。'],
 [/^The embedding model (.+) is not on a model server on this computer now\. Load it in its server, or choose another in Local LLM's settings\.$/,'嵌入模型 {0} 目前不在這台電腦的模型伺服器上。請在它的伺服器載入，或在本機 LLM 的設定中選擇其他模型。'],
 [/^(.+) gave embeddings of different lengths\.$/,'{0} 產生的嵌入長度不一致。'],
 [/^(.+) gave no embeddings for (.+)\.$/,'{0} 沒有為 {1} 產生嵌入。'],
 [/^(.+) did not answer the embedding model\.$/,'{0} 沒有回應嵌入模型。'],
 [/^Local AssetStorage: (.*)$/s,'本機資產儲存：{0}'],
 // A document the model did not read, by name, with why (an answer's sources): the why is Local LLM's own words too.
 [/^(.+): too long for this model to read whole, and (.+)$/s,'{0}：太長，這個模型無法整份讀取；{1}',[1]],
 [/^(.+): its passages could not be read\.$/s,'{0}：無法讀取它的段落。'],
 [/^(.+\.(?:pdf|docx|txt|md|csv)): (.+)$/is,'{0}：{1}',[1]],
 // Phase 4.
 [/^Attach up to (\d+) pictures to a question\.$/,'每個問題最多附加 {0} 張圖片。'],
 [/^A conversation keeps at most (\d+) pictures\. Start a new one\.$/,'每個對話最多保存 {0} 張圖片。請開始新對話。'],
 [/^(.+) can't read pictures\. Choose a model marked “pictures”, or ask without them\.$/,'{0} 無法讀取圖片。請選擇標示「可讀圖片」的模型，或不附圖片提問。'],
 [/^(.+) is not allowed to use this Terminal window yet: allow it on the card in the window, then ask again\.$/,'{0} 尚未獲准使用這個終端機視窗：請在視窗中的卡片上允許後，再問一次。'],
 [/^(.+) may not use the Terminal tool (\S+)\.$/,'{0} 不能使用終端機工具 {1}。'],
 [/^There is no tool named (.+)\.$/,'沒有名為 {0} 的工具。'],
 [/^Error: (.+)$/s,'錯誤：{0}',[0]],
];
// What Local LLM said, in the page's language: its own words, the reason no model can answer as Local LLM gave it in
// each language (llm_chat_models), a refusal with a number or a name in it, and a refusal the Terminal hands back
// wrapped in its own words (its reason is shown alone).
function say(m){
 const text=String(m??'');
 if(!zh()||!text)return t(text);
 if(SAID_ZH[text])return SAID_ZH[text];
 if(ZH[text])return ZH[text];
 if(text===state.models?.reason&&state.models?.reasons?.['zh-Hant'])return state.models.reasons['zh-Hant'];
 for(const [pattern,words,own=[]] of SAID_PATTERNS){
  const found=text.match(pattern);if(!found)continue;
  const parts=found.slice(1).map((part,i)=>own.includes(i)?say(part):part);
  // A part that is Local LLM's own words but has no Chinese here: the pattern is not this one's.
  if(own.some(i=>parts[i]===found[i+1]))continue;
  return kit.format(words,...parts);
 }
 const known=Object.keys(SAID_ZH).find(key=>text.endsWith(' '+key));
 return known?SAID_ZH[known]:text;
}
const f=(s,...a)=>kit.format(t(s),...a);
// "1 file", "2 files": a count with its noun, one or many.
const count=(n,noun)=>n===1?t('1 '+noun):f('{0} '+noun+'s',n);
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined&&text!==null)n.textContent=String(text);return n;};
const btn=(label,cls,fn)=>{const b=el('button',cls,t(label));b.type='button';if(fn)b.onclick=fn;return b;};
const iso=seconds=>seconds?new Date(seconds*1000).toISOString():null;
const when=seconds=>seconds?kit.timeText(iso(seconds),{locale}):'';
const state={tab:'chat',models:null,model:'',draft:false,help:false,mine:false,menu:false,admin:null,rows:[],log:false,
 presets:null,library:null,setup:{system:'',preset:'',library:[]}};
const md=globalThis.phemacastLocalChatMarkdown;
// A link in an answer opens only through the Terminal, which takes http and https alone.
const openLink=typeof bridge.openLink==='function'?url=>{Promise.resolve(bridge.openLink(url)).catch(error=>note(said(error),true));}:undefined;
// An answer the Markdown can't draw shows as its plain text: a drawing never stops the answer coming in (F17).
function drawText(node,text){if(md)try{md.draw(node,text,{openLink});return;}catch{}node.textContent=text;}
const drafts={};
// The tokens a text takes, counted as Local LLM counts them (local_chat.py tokens): for the context meter only.
function tokens(text){let wide=0,narrow=0,ascii=0;for(const ch of String(text||'')){const c=ch.codePointAt(0);if(c<0x80)ascii++;else if(c<0x2E80)narrow++;else wide++;}
 return wide+Math.ceil(narrow/2)+Math.ceil(ascii/3)+4;}
const short=n=>n>=1000?(Math.round(n/100)/10)+'k':String(n);

// ---- calls: one at a time (the Terminal takes one interaction of a reference at a time), each within a time limit -----
const requestKey=()=>{try{return String(bridge.requestKey());}catch{return 'r'+Date.now().toString(36)+Math.floor(Math.random()*1e12).toString(36);}};
function limited(promise,seconds){
 // The frame's timers wait at most 30 s each, so a longer limit waits in steps.
 return new Promise((resolve,reject)=>{
  let left=seconds*1000,timer=null,done=false;
  const step=()=>{if(done)return;if(left<=0){done=true;reject(Error(t('Local LLM did not answer in time.')));return;}const wait=Math.min(left,25000);left-=wait;timer=setTimeout(step,wait);};
  step();
  promise.then(value=>{done=true;clearTimeout(timer);resolve(value);},error=>{done=true;clearTimeout(timer);reject(error);});
 });
}
let chain=Promise.resolve();
function call(operation,parameters={},seconds=CALL_SECONDS){
 const next=chain.then(async()=>{
  if(disposed)throw Error(t('The view closed.'));
  let reply;
  // A refusal comes back as an `error` in the answer, or, through the Terminal, as a failed call: either way its reason
  // shows in the page's language (F20).
  try{reply=await limited(Promise.resolve(bridge.invoke({compositionReference:REF,sourceMode:'parameters',
   input:{operation,parameters,request_key:requestKey()}})),seconds);}
  catch(error){throw Error(say(said(error)));}
  if(reply?.error)throw Error(say(String(reply.error)));
  if(!reply||!('response' in reply))throw Error(t('Local LLM returned no result.'));
  return reply.response;
 });
 chain=next.catch(()=>{});return next;
}
// A click's work: its error shows in the status line; an AI app's action gets the error back.
const said=error=>String(error?.message||error||t('Something went wrong.'));
function run(fn,raise=false){return Promise.resolve().then(async()=>{note('');try{return await fn();}catch(error){note(said(error),true);if(raise)throw error;}});}

// ---- the frame ------------------------------------------------------------------------------------------------------
const bar=el('header','lc-bar'),title=el('h2','lc-title'),tabs=el('nav','lc-tabs');
const chatTab=btn('Chat','',()=>setTab('chat')),adminTab=btn('Admin','',()=>setTab('admin'));adminTab.hidden=true;
const picker=el('div','lc-picker'),pickerButton=btn('','lc-picker-button',()=>toggleMenu()),menu=el('div','lc-menu');
menu.hidden=true;picker.append(pickerButton,menu);
const newButton=btn('New conversation','',()=>newConversation()),helpButton=btn('How to Use','lc-ghost',()=>{state.help=!state.help;drawHelp();});
const mineButton=btn('My instructions','lc-ghost',()=>run(()=>toggleMine()));
const status=el('p','lc-status'),help=el('section','lc-help'),mineBox=el('section','lc-help');status.setAttribute('role','status');mineBox.hidden=true;
const chatBox=el('section','lc-pane'),adminBox=el('section','lc-pane');adminBox.hidden=true;
const listBox=el('div','lc-fill');chatBox.append(listBox);
tabs.append(chatTab,adminTab);bar.append(title,tabs,picker,newButton,el('span','lc-spacer'),mineButton,helpButton);
root.replaceChildren(bar,status,help,mineBox,chatBox,adminBox);
const note=(text,error=false)=>{status.textContent=text?String(text):'';status.className='lc-status'+(error?' lc-error':'');};
function drawBar(){
 title.textContent=t('Local Chat');chatTab.textContent=t('Chat');adminTab.textContent=t('Admin');
 newButton.textContent=t('New conversation');helpButton.textContent=t('How to Use');mineButton.textContent=t('My instructions');
 chatTab.className=state.tab==='chat'?'lc-on':'';adminTab.className=state.tab==='admin'?'lc-on':'';
 picker.hidden=state.tab!=='chat';newButton.hidden=state.tab!=='chat';mineButton.hidden=state.tab!=='chat';
 drawPicker();
}
function drawHelp(){
 help.hidden=!state.help;helpButton.className=state.help?'lc-on':'lc-ghost';
 help.replaceChildren(...(HELP[zh()?'zh':'en']).map(text=>el('p',null,text)));
}

// ---- my instructions: for all of the person's conversations ----------------------------------------------------------
const mineInput=el('textarea','lc-input');mineInput.rows=3;mineInput.maxLength=2000;
async function toggleMine(){
 state.mine=!state.mine;mineButton.className=state.mine?'lc-on':'lc-ghost';mineBox.hidden=!state.mine;
 if(!state.mine)return;
 const line=kit.waitingLine(mineBox,t('Loading… {0} s'),locale);
 let got;try{got=await call('llm_chat_instructions',{});}finally{line.stop();}
 drawMine(got.text);
}
function drawMine(text){
 mineInput.value=text||'';mineInput.placeholder=t('Instructions for all your conversations, such as how to answer. Nothing else is remembered.');
 mineInput.setAttribute('aria-label',t('My instructions'));
 const steps=el('div','lc-steps');
 steps.append(btn('Save','lc-primary',()=>run(()=>saveMine(mineInput.value))),btn('Close','lc-ghost',()=>run(()=>toggleMine())));
 mineBox.replaceChildren(el('div','lc-label',t('My instructions')),mineInput,steps);
}
async function saveMine(text){
 const got=await call('llm_chat_instructions',{text:String(text??'')});
 mineInput.value=got.text;note(t('Saved'));
 if(thread?.conversation)await reloadThread();
 return {instructions:got.text};
}

// ---- the model picker: one menu, a heading for each server of that computer ------------------------------------------
const servers=()=>state.models?.servers||[];
const offered=model=>servers().some(s=>s.models.includes(model));
function serverOf(model){return servers().find(s=>s.models.includes(model));}
// Whether a model's server says it can't read pictures (it says nothing for some servers: then Local LLM tries).
const blind=model=>!!model&&servers().some(s=>(s.blind||[]).includes(model));
function drawPicker(){
 const model=state.model&&offered(state.model)?state.model:'';
 pickerButton.textContent=(model||(servers().length?t('Choose a model'):t('No model')))+' ▾';
 pickerButton.title=model?(state.models.computer+' · '+(serverOf(model)?.name||'')):'';
 pickerButton.disabled=!servers().length;
}
function drawMenu(){
 menu.hidden=!state.menu;
 if(!state.menu)return;
 const parts=[];
 for(const server of servers()){
  parts.push(el('h4',null,state.models.computer+' · '+server.name));
  for(const model of server.models){const b=btn('',model===state.model?'lc-chosen':'',()=>{choose(model);state.menu=false;drawMenu();});b.textContent=model;
   if((server.pictures||[]).includes(model))b.append(el('span','lc-tag',t('pictures')));parts.push(b);}
 }
 menu.replaceChildren(...parts);
}
function toggleMenu(){
 state.menu=!state.menu;drawMenu();
 if(!state.menu)return;
 // Read again each time it opens: a model loaded since, or one the administrator stopped offering (F12).
 const line=kit.waitingLine(menu,t('Loading… {0} s'),locale);
 run(async()=>{try{await loadModels(true);}finally{line.stop();}if(state.menu)drawMenu();});
}
// A new conversation's opening line names the model that will answer.
const emptyLine=model=>model?f('Ask anything. The answer comes from {0} on {1}; nothing leaves that computer.',model,state.models?.computer||''):'';
function choose(model){
 if(!offered(model))throw Error(t('Choose a model')+': '+servers().flatMap(s=>s.models).join(', '));
 const changed=model!==state.model;
 state.model=model;drawPicker();
 try{Promise.resolve(bridge.kept?.write?.('local-chat.model',model)).catch(()=>{});}catch{}
 // The context meter counts the chosen model's window.
 if(changed&&thread?.conversation)run(()=>reloadThread());
 if(changed&&thread)drawPending(thread);
 if(changed&&thread&&!thread.conversation&&thread.messages.querySelector('.lc-empty'))thread.messages.replaceChildren(el('p','lc-empty',emptyLine(model)));
 return {model,server:serverOf(model)?.name||'',computer:state.models.computer};
}
async function loadModels(refresh=false){
 state.models=await call('llm_chat_models',refresh?{refresh:true}:{});
 if(typeof state.models.log==='boolean'){state.log=state.models.log;drawLogged();}
 if(!state.model||!offered(state.model))state.model=state.models.default?.model||servers()[0]?.models[0]||'';
 drawPicker();drawControls();
 if(!servers().length)note(say(state.models.reasons?.[zh()?'zh-Hant':'en']||state.models.reason||''),true);
}

// ---- the conversations: a list beside the chosen one, the pinned ones first --------------------------------------------
const DRAFT='new';
const list=kit.mountListDetail(listBox,{name:'conversations',label:t('Conversations'),locale,kept:bridge.kept,filter:t('Search conversations'),
 columns:[{key:'title',label:t('Conversation'),value:c=>c.draft?t('New conversation'):c.title},
  {key:'updated',label:t('Changed'),sort:'time',below:true,value:c=>iso(c.updated),
   text:c=>c.draft?'':when(c.updated)+(c.busy?' · '+t(c.answer==='waiting'?'waiting':'answering'):'')}],
 sort:{key:'updated',descending:true},key:c=>c.draft?DRAFT:c.id,itemName:c=>c.draft?t('New conversation'):c.title,
 search:c=>c.draft?t('New conversation'):c.title+' '+c.model,redraw:'choice',empty:t('No conversations yet.'),
 group:c=>c.pinned?{key:'pinned',label:t('Pinned'),rank:0}:{key:'all',label:t('Conversations'),rank:1},
 minDetail:300,detail:(c,pane)=>openThread(c,pane)});
function rows(){
 const kept=state.rows.slice();
 // A new conversation shows first until its first question is asked.
 if(state.draft||!kept.length)kept.unshift({draft:true,updated:Date.now()/1000+86400,title:'',pinned:false});
 return kept;
}
async function loadConversations(select=null){
 const stop=list.wait(t('Loading… {0} s'));
 let got;try{got=await call('llm_chat_conversations',{});}finally{stop();}
 state.rows=got.conversations;state.log=got.log;state.days=got.days;
 list.update(rows());drawLogged();
 if(select)list.select(select);
}
// One row's marks (busy, waiting in line (F7), pinned, its name) as the page sees them change.
function markRow(conversation,changes){
 let changed=false;
 state.rows=state.rows.map(row=>{if(row.id!==conversation)return row;const next={...row,...changes};
  if(Object.keys(changes).some(key=>next[key]!==row[key]))changed=true;return next;});
 if(changed)list.update(rows(),{detail:false});
}
function newConversation(){
 state.draft=true;state.setup={system:'',preset:'',library:[]};list.update(rows());list.select(DRAFT);
 return {conversation:t('New conversation'),model:state.model};
}
async function loadPresets(){if(!state.presets)state.presets=(await call('llm_chat_presets',{})).presets;return state.presets;}
async function loadLibrary(){if(!state.library)state.library=await call('llm_chat_library',{});return state.library;}

// ---- one conversation: its head, messages, documents, the answers coming in, and the message box ----------------------
// Each answer the page follows, by its run: {id, conversation, text, length, thought, state, ahead, seconds, model,
// thinking, reading, note}. A person has at most one running and one waiting, each in its own conversation.
const runs=new Map();
const activeIn=conversation=>{for(const r of runs.values())if(r.conversation===conversation&&ACTIVE.includes(r.state))return r;return null;};
// The open conversation: {key, conversation, data (Local LLM's answer), head, panel, messages, files, input, send, stop,
// attach, meter, logged, answer, sending, editing, confirming, panelKind}.
let thread=null;
function openThread(c,pane){
 const key=c.draft?DRAFT:c.id;
 const box=el('div','lc-thread'),head=el('div','lc-head'),panel=el('div','lc-panel'),messages=el('div','lc-messages'),
  files=el('div','lc-files'),composer=el('div','lc-composer'),actions=el('div','lc-actions'),meter=el('div','lc-meter');
 panel.hidden=true;
 const input=el('textarea','lc-input');input.rows=2;input.maxLength=20000;input.placeholder=t('Ask a question');
 input.value=drafts[key]||'';input.setAttribute('aria-label',t('Ask a question'));
 input.addEventListener('input',()=>{drafts[key]=input.value;drawMeter();});
 input.addEventListener('keydown',event=>{if(event.key==='Enter'&&(event.ctrlKey||event.metaKey))run(()=>send());});
 const sendButton=btn('Send','lc-primary',()=>run(()=>send()));sendButton.title=t('Ctrl+Enter or ⌘+Enter sends.');
 const stopButton=btn('Stop','lc-danger',()=>run(()=>stopRun()));
 const attachButton=btn('Attach','lc-ghost',()=>run(()=>attachFile()));
 const pictureButton=btn('Picture','lc-ghost',()=>run(()=>attachPicture()));
 actions.append(sendButton,stopButton,attachButton,pictureButton);composer.append(input,actions);
 const pics=el('div','lc-pics lc-pending');pics.hidden=true;
 // Pictures pasted or dropped: only where the Terminal hands the view picture files from those events (readImage).
 if(typeof bridge.readImage==='function')for(const [node,type] of [[input,'paste'],[input,'drop'],[messages,'drop']])
  try{node.addEventListener(type,event=>takePictures(event));}catch{}
 const logged=el('p','lc-logged');
 box.append(head,panel,messages,files,pics,composer,meter,logged);pane.replaceChildren(box);
 thread={key,conversation:c.draft?null:c.id,title:c.draft?'':c.title,pinned:!!c.pinned,data:null,head,panel,messages,files,input,
  send:sendButton,stop:stopButton,attach:attachButton,picture:pictureButton,pics,meter,logged,answer:null,sending:false,editing:null,
  confirming:null,panelKind:null};
 drawHead();drawLogged();drawControls();drawMeter();drawPending(thread);
 if(c.draft){
  const model=state.model||'';
  messages.replaceChildren(el('p','lc-empty',emptyLine(model)));
  return ()=>{if(thread?.key===key)thread=null;};
 }
 const line=kit.waitingLine(messages,t('Loading… {0} s'),locale);
 // A failure while drawing it shows here too, never an empty conversation (F17). An AI action waits for this read
 // (`ready`), so it never acts on a conversation whose messages aren't here yet (F22).
 thread.ready=call('llm_chat_conversation',{conversation:c.id,...(state.model?{model:state.model}:{})}).then(got=>{
  line.stop();
  if(thread?.key!==key)return;
  showConversation(got,true);
 }).catch(error=>{line.stop();if(thread?.key===key)messages.replaceChildren(el('p','lc-note lc-error',said(error)));});
 return ()=>{if(thread?.key===key)thread=null;};
}
// Local LLM's answer for the open conversation: its messages along the versions shown, its documents and its context.
function showConversation(got,first=false){
 if(!thread||thread.conversation!==got.id)return;
 const bottom=first||nearBottom(thread.messages);
 thread.data=got;thread.title=got.title;thread.pinned=!!got.pinned;thread.answer=null;
 // Its row too: a conversation a document started takes its first question's name (O4).
 markRow(got.id,{title:got.title,pinned:!!got.pinned});
 if(typeof got.log==='boolean'){state.log=got.log;drawLogged();}
 // list-detail: none, the chosen conversation's messages in the order they were written
 thread.messages.replaceChildren(...got.messages.map(message=>bubble(message)));
 const mine=activeIn(got.id),last=got.messages[got.messages.length-1];
 if(got.running)follow(got.running);
 else if(mine){
  // It ended after the page last read it: its answer is in the history now, so it isn't drawn a second time (F1),
  // and it is over here too, without waiting for the next read to say so: no 停止 or 排隊中 left beside it (O3).
  if(last?.role==='assistant'){
   mine.inHistory=true;mine.state=last.state==='stopped'?'stopped':'done';mine.text=last.content||'';
   clearTimeout(mine.timer);clearTimeout(mine.tick);runs.delete(mine.id);markRow(got.id,{busy:false,answer:undefined});
  }else showRun(mine);
 }
 drawHead();drawFiles();drawMeter();drawControls();
 if(thread.panelKind==='settings')drawSettings();
 if(bottom)scrollDown(true);
}
// A question sent while the conversation was being read isn't in what came back: drawn, it would take the question's
// row away (walk round 7, R7.13). It is read again once that question has gone to Local LLM.
async function reloadThread(){
 const own=thread;if(!own?.conversation)return null;
 for(let tries=0;;tries++){
  const asked=own.asked||0;
  const got=await call('llm_chat_conversation',{conversation:own.conversation,...(state.model?{model:state.model}:{})});
  if(thread!==own)return got;
  if((own.asked||0)===asked&&!own.sending){showConversation(got);return got;}
  if(tries>=3)return got;  // the answer's own end reads it again
  while(own.sending&&!disposed)await new Promise(resolve=>setTimeout(resolve,200));
 }
}

// The head: the conversation's name, and Rename, Pin, Settings and Export.
function drawHead(){
 if(!thread)return;
 const own=thread,draft=!own.conversation,name=el('h3','lc-name',draft?t('New conversation'):own.title);
 const tools=el('div','lc-tools');
 if(!draft)tools.append(btn('Rename','lc-ghost',()=>togglePanel('rename')),
  btn(own.pinned?'Unpin':'Pin',own.pinned?'lc-on':'lc-ghost',()=>run(()=>setPinned(!own.pinned))));
 tools.append(btn('Settings',own.panelKind==='settings'?'lc-on':'lc-ghost',()=>togglePanel('settings')));
 if(!draft)tools.append(btn('Export',own.panelKind==='export'?'lc-on':'lc-ghost',()=>togglePanel('export')));
 own.head.replaceChildren(name,tools);
}
function togglePanel(kind){
 if(!thread)return;
 thread.panelKind=thread.panelKind===kind?null:kind;thread.panel.hidden=!thread.panelKind;thread.panel.replaceChildren();drawHead();
 if(kind==='rename'&&thread.panelKind)drawRename();
 if(kind==='settings'&&thread.panelKind)run(()=>drawSettings(true));
 if(kind==='export'&&thread.panelKind)run(()=>exportPart(0));
}
function closePanel(){if(thread){thread.panelKind=null;thread.panel.hidden=true;thread.panel.replaceChildren();drawHead();}}
function drawRename(){
 const own=thread,field=el('input','lc-box');field.type='text';field.maxLength=80;field.value=own.title||'';field.setAttribute('aria-label',t('Name'));
 field.addEventListener('keydown',event=>{if(event.key==='Enter')run(()=>rename(field.value));});
 const steps=el('div','lc-steps');steps.append(btn('Save','lc-primary',()=>run(()=>rename(field.value))),btn('Cancel','lc-ghost',closePanel));
 own.panel.replaceChildren(el('label','lc-label',t('Name')),field,steps);
}
async function rename(name){
 const own=thread;if(!own?.conversation)throw Error(say('No such conversation.'));
 const got=await call('llm_chat_rename',{conversation:own.conversation,title:String(name??'')});
 own.title=got.title;markRow(own.conversation,{title:got.title});if(thread===own){closePanel();drawHead();}
 note(t('Saved'));return {conversation:got.title};
}
async function setPinned(on){
 const own=thread;if(!own?.conversation)throw Error(say('No such conversation.'));
 await call('llm_chat_pin',{conversation:own.conversation,pinned:!!on});
 // The list moves it under Pinned (or back by date) and keeps it in view (O6).
 own.pinned=!!on;markRow(own.conversation,{pinned:!!on});if(thread===own){drawHead();list.select(own.conversation);}
 return {conversation:own.title,pinned:!!on};
}
// Settings: the conversation's preset, its own system prompt and the library collections it asks against. A new
// conversation keeps them here until its first question or document.
async function drawSettings(load=false){
 const own=thread;if(!own)return;
 if(load){const line=kit.waitingLine(own.panel,t('Loading… {0} s'),locale);try{await loadPresets();await loadLibrary();}finally{line.stop();}}
 if(thread!==own||own.panelKind!=='settings')return;
 const chosen=own.conversation?{system:own.data?.system||'',preset:own.data?.preset||'',library:own.data?.library||[]}:state.setup;
 const presetBox=el('select','lc-box');presetBox.setAttribute('aria-label',t('Preset'));
 const none=el('option',null,t('No preset'));none.value='';presetBox.append(none);
 for(const preset of state.presets||[]){const option=el('option',null,preset.name);option.value=preset.id;option.selected=preset.id===chosen.preset;presetBox.append(option);}
 presetBox.value=chosen.preset||'';
 const system=el('textarea','lc-input');system.rows=3;system.maxLength=4000;system.value=chosen.system||'';
 system.placeholder=t('Instructions for the model in this conversation');system.setAttribute('aria-label',t('System prompt'));
 const shelf=el('div','lc-shelf'),boxes=[];
 for(const item of state.library?.collections||[]){
  const row=el('label','lc-check'),box=el('input');box.type='checkbox';box.checked=chosen.library.includes(item.collection);
  boxes.push([item.collection,box]);row.append(box,el('span',null,item.collection+' · '+count(item.files,'file')));shelf.append(row);
 }
 if(!boxes.length)shelf.append(el('span','lc-note',t('No library collections yet.')));
 const steps=el('div','lc-steps');
 steps.append(btn('Save','lc-primary',()=>run(()=>saveSettings({preset:presetBox.value,system:system.value,
  library:boxes.filter(([,box])=>box.checked).map(([name])=>name)}))),btn('Close','lc-ghost',closePanel));
 const grid=el('div','lc-setup');
 const left=el('div','lc-field-group');left.append(el('label','lc-label',t('Preset')),presetBox,el('label','lc-label',t('System prompt')),system);
 const right=el('div','lc-field-group');right.append(el('span','lc-label',t('Library')+' · '+t('Ask against')),shelf);
 grid.append(left,right);
 own.panel.replaceChildren(grid,steps,...(own.conversation?[]:[el('p','lc-note',t('Settings apply to the new conversation once its first question is asked.'))]));
}
async function saveSettings(values){
 const own=thread;if(!own)throw Error(say('No such conversation.'));
 const changes={};
 for(const key of ['preset','system','library'])if(values[key]!==undefined)changes[key]=values[key];
 if(!own.conversation){state.setup={...state.setup,...changes};note(t('Saved'));closePanel();return {...state.setup,conversation:t('New conversation')};}
 const got=await call('llm_chat_setup',{conversation:own.conversation,...changes,...(state.model?{model:state.model}:{})});
 if(thread===own){showConversation(got);closePanel();}
 note(t('Saved'));
 return {conversation:got.title,preset:(state.presets||[]).find(p=>p.id===got.preset)?.name||'',system:got.system,library:got.library};
}
// Export: the conversation as Markdown, to select and copy (the window can't save files).
async function exportPart(part){
 const own=thread;if(!own?.conversation)throw Error(say('No such conversation.'));
 const line=kit.waitingLine(own.panel,t('Loading… {0} s'),locale);
 let got;try{got=await call('llm_chat_export',{conversation:own.conversation,part,language:locale});}finally{line.stop();}
 if(thread!==own||own.panelKind!=='export')return got;
 const steps=el('div','lc-steps');
 if(got.part>0)steps.append(btn('Previous part','',()=>run(()=>exportPart(got.part-1))));
 if(got.part+1<got.parts)steps.append(btn('Next part','',()=>run(()=>exportPart(got.part+1))));
 steps.append(btn('Close','lc-ghost',closePanel));
 // original-format: the export is a Markdown file, which is what the person keeps
 own.panel.replaceChildren(el('div','lc-label',got.parts>1?f('{0} · part {1} of {2}',got.filename,got.part+1,got.parts):got.filename),
  el('p','lc-note',t('This window cannot save files: select the text and copy it into a file with this name.')),el('div','lc-original lc-export',got.text),steps);
 return got;
}

// A message: who and when, its versions, its tools; an answer's thinking (folded), text, sources and how it went.
function bubble(message){
 const mine=message.role==='user',node=el('div','lc-msg'+(mine?' lc-mine':''));
 const who=el('div','lc-who');who.append(el('span',null,mine?t('You'):(message.model||'')),el('span',null,when(message.at)));
 if(message.versions)who.append(versions(message));
 node.append(who);
 if(!mine&&message.thinking)node.append(thought(message.thinking,t('Thinking')));
 if(!mine&&message.tools?.length)node.append(callsBox(message.tools));
 if(mine&&message.images?.length)node.append(picturesRow(message.images));
 // A question shows as it was typed; an answer is drawn from its Markdown.
 const text=el('div',mine?'lc-text':'lc-text lc-md');
 if(mine)text.textContent=message.content||'';else drawText(text,message.content||'');
 node.append(text);
 if(!mine){
  if(message.state&&message.state!=='done')node.append(el('p','lc-note'+(message.state==='error'?' lc-error':''),
   say(message.note||'')||t(message.state==='stopped'?'Stopped':message.state)));
  node.append(...sourcesOf(message.sources));
  if(message.stats)node.append(el('p','lc-stats',statsText(message.stats)));
 }
 const tools=el('span','lc-msg-tools');
 if(mine)tools.append(btn('Edit','lc-ghost',()=>startEdit(message,node,text)));
 else tools.append(btn('Copy','lc-ghost',()=>copyText(message.content||'')),btn('Answer again','lc-ghost',()=>run(()=>regenerate(message.id))));
 tools.append(btn('Delete','lc-ghost',()=>confirmDelete(message,node)));
 who.append(tools);
 return node;
}
function versions(message){
 const v=message.versions,box=el('span','lc-versions');
 const back=btn('‹','lc-ghost',()=>run(()=>showVersion(v.ids[v.index-2]))),ahead=btn('›','lc-ghost',()=>run(()=>showVersion(v.ids[v.index])));
 back.title=t('Previous version');ahead.title=t('Next version');back.disabled=v.index<=1;ahead.disabled=v.index>=v.count;
 box.append(back,el('span',null,v.index+'/'+v.count),ahead);return box;
}
function thought(text,label){const box=el('details','lc-think'),summary=el('summary',null,label),body=el('div','lc-think-text',text);box.append(summary,body);return box;}
function sourcesOf(value){
 const out=[];
 const sources=value?.sources||[],unread=value?.unread||[];
 if(sources.length)out.push(el('p','lc-sources',f('Sources: {0}',sources.map(s=>'['+s.n+'] '+s.name+(s.page?' '+f('p. {0}',s.page):'')).join(' · '))));
 if(unread.length)out.push(el('p','lc-note lc-error',f('Not read: {0}',unread.map(say).join(' · '))));
 return out;
}
function statsText(s){
 return [f(s.estimated?'≈{0} tokens':'{0} tokens',s.tokens),...(s.rate?[f('{0} tokens/s',s.rate)]:[]),
  ...(s.first!=null?[f('first token {0} s',s.first)]:[]),f('{0} s',s.seconds)].join(' · ');
}
async function showVersion(id){
 const own=thread;if(!own?.conversation||!id)return null;
 const got=await call('llm_chat_version',{conversation:own.conversation,message:id,...(state.model?{model:state.model}:{})});
 if(thread===own)showConversation(got);
 return got;
}
function startEdit(message,node,text){
 if(!thread||activeIn(thread.conversation))return note(say('Wait for the answer in this conversation to finish.'),true);
 const field=el('textarea','lc-input');field.rows=3;field.maxLength=20000;field.value=message.content||'';field.setAttribute('aria-label',t('Edit'));
 const steps=el('div','lc-steps');
 steps.append(btn('Save and send','lc-primary',()=>run(()=>editQuestion(message.id,field.value))),
  btn('Cancel','lc-ghost',()=>{field.replaceWith(text);steps.remove();}));
 text.replaceWith(field);node.append(steps);
}
async function editQuestion(id,text){
 const own=thread,message=String(text??'').trim();
 if(!own?.conversation)throw Error(say('No such conversation.'));
 if(!message)throw Error(t('Write a question first.'));
 const started=await call('llm_chat_start',{edit:id,message,conversation:own.conversation,...(state.model?{model:state.model}:{})});
 return begin(started,own);
}
async function regenerate(id){
 const own=thread;if(!own?.conversation)throw Error(say('No such conversation.'));
 const started=await call('llm_chat_start',{regenerate:id,conversation:own.conversation,...(state.model?{model:state.model}:{})});
 return begin(started,own);
}
// An edited question or an answer asked again: the conversation shows its new version, and the answer comes in there.
async function begin(started,own){
 const r={id:started.run,conversation:started.conversation,text:'',length:0,thought:'',thoughtLength:0,state:started.state,
  ahead:started.ahead,seconds:0,model:started.model};noteSeconds(r,0);
 runs.set(r.id,r);markRow(started.conversation,{busy:true,answer:r.state==='writing'?'writing':'waiting',updated:Date.now()/1000});
 poll(r);
 if(thread===own)await reloadThread();
 return started;
}
function confirmDelete(message,node){
 if(node.querySelector('.lc-confirm'))return;
 const row=el('div','lc-confirm');
 row.append(el('span',null,t('Delete this message?')),btn('Delete','lc-danger',()=>run(async()=>{
  const own=thread;if(!own?.conversation)return;
  const got=await call('llm_chat_delete_message',{conversation:own.conversation,message:message.id,...(state.model?{model:state.model}:{})});
  if(thread===own)showConversation(got);note(t('Deleted'));})),btn('Cancel','lc-ghost',()=>row.remove()));
 node.append(row);
}
function copyText(text){
 const clipboard=globalThis.navigator?.clipboard;
 if(clipboard&&typeof clipboard.writeText==='function')return Promise.resolve(clipboard.writeText(text)).then(()=>note(t('Copied')),()=>note(t('Select the text to copy it; this window cannot copy for you.')));
 note(t('Select the text to copy it; this window cannot copy for you.'));
}
function drawControls(){
 if(!thread)return;
 // Only this conversation's own answer holds its Send; another conversation's never does (F13).
 const r=thread.conversation?activeIn(thread.conversation):null;
 thread.stop.hidden=!r;thread.stop.disabled=!!r?.stopping;
 thread.send.disabled=!!r||thread.sending||!state.model;
 thread.attach.disabled=!!thread.attaching;
 thread.picture.disabled=!!thread.picturing||pendingOf(thread.key).length>=MAX_PICTURES;
}
function drawLogged(){if(thread)thread.logged.textContent=state.log?t('The administrator keeps a log of questions and answers on this computer.'):'';}
// The context meter: what the next question starts with (Local LLM's count) and the question being typed, of the window.
function drawMeter(){
 if(!thread)return;
 const c=thread.data?.context;
 thread.meter.hidden=!c;
 if(!c)return;
 const used=c.used+(thread.input.value.trim()?tokens(thread.input.value):0),share=Math.min(1,used/Math.max(1,c.window));
 const bar=el('span','lc-meter-bar'),fill=el('span','lc-meter-fill'+(share>0.9?' lc-meter-full':''));
 fill.style.width=Math.round(share*100)+'%';bar.append(fill);
 const notes=[f('Context {0} of {1} tokens',short(used),short(c.window))];
 if(c.documents==='whole')notes.push(t('documents whole'));else if(c.documents==='passages')notes.push(t('document passages'));
 if(c.dropped)notes.push(t('older messages no longer fit'));
 thread.meter.replaceChildren(bar,el('span','lc-meter-text',notes.join(' · ')));
}
function nearBottom(node){try{return node.scrollHeight-node.scrollTop-node.clientHeight<80;}catch{return true;}}
function scrollDown(force=false){const node=thread?.messages;if(node&&(force||nearBottom(node)))try{node.scrollTop=node.scrollHeight;}catch{}}

// ---- documents: attached through the Terminal's bounded file pick, sent in parts ---------------------------------------
function drawFiles(){
 if(!thread)return;
 const documents=thread.data?.documents||[];
 thread.files.hidden=!documents.length;
 thread.files.replaceChildren(...documents.map(d=>{
  const chip=el('span','lc-chip'+(d.state==='whole'?' lc-chip-note':''));
  const said=d.state==='reading'?t('Reading…'):d.state==='whole'?t('Read whole only'):'';
  chip.title=d.note?say(d.note):'';
  if(thread.confirming===d.id){
   chip.append(el('span',null,f('Remove {0}?',d.name)),btn('Remove','lc-danger',()=>run(()=>detach(d.id))),btn('Cancel','lc-ghost',()=>{thread.confirming=null;drawFiles();}));
  }else chip.append(el('span','lc-chip-name',d.name+(said?' · '+said:'')),btn('×','lc-ghost',()=>{thread.confirming=d.id;drawFiles();}));
  return chip;
 }));
 // A document still being read is read again in a moment.
 clearTimeout(thread.filesTimer);
 if(documents.some(d=>d.state==='reading')){const own=thread;own.filesTimer=setTimeout(()=>{if(thread===own&&!own.sending)run(()=>reloadThread());},2000);}
}
async function detach(id){
 const own=thread;await call('llm_chat_detach',{document:id});
 if(thread===own){own.confirming=null;await reloadThread();}
}
async function attachFile(){
 if(typeof bridge.pickDocument!=='function'||typeof bridge.readDocument!=='function')throw Error(t('This Terminal cannot choose files yet. Update it to attach documents.'));
 const own=thread;if(!own)return null;
 let picked=null;
 try{picked=await bridge.pickDocument();}catch(error){throw Error(say(said(error)));}
 if(!picked)return null;
 own.attaching=true;drawControls();
 let line=null,upload=null,got=null;
 try{
  for(let part=0;part<picked.parts;part++){
   line?.stop();line=kit.waitingLine(own.files.hidden?own.meter:own.files,f('Sending {0} · part {1} of {2}',picked.name,part+1,picked.parts)+' · '+t('{0} s'),locale);
   let piece=null;
   try{piece=await bridge.readDocument(picked.file,part);}catch(error){throw Error(say(said(error)));}
   got=await call('llm_chat_attach',{...(upload?{upload}:{name:picked.name,size:picked.size,
    ...(own.conversation?{conversation:own.conversation}:{...state.setup,...(state.model?{model:state.model}:{})})}),
    part,data:piece.content_base64},FILE_SECONDS);
   upload=got.upload;
  }
 }finally{line?.stop();own.attaching=false;drawControls();try{Promise.resolve(bridge.dropDocument?.(picked.file)).catch(()=>{});}catch{}}
 return attached(own,got,picked.name);
}
// A new conversation's box keeps what was typed in it while its first question or document was on its way: the text
// goes with the conversation the draft became (O11, walk round 8).
function keepDraft(conversation){
 if(drafts[DRAFT])drafts[conversation]=drafts[DRAFT];
 delete drafts[DRAFT];
 if(pending[DRAFT]?.length)pending[conversation]=pending[DRAFT];
 delete pending[DRAFT];
}
async function attached(own,got,name){
 if(!own.conversation){
  // The new conversation took the settings kept for it.
  keepDraft(got.conversation);
  state.draft=false;state.setup={system:'',preset:'',library:[]};
  if(thread===own){own.conversation=got.conversation;own.key=got.conversation;}
  await loadConversations(thread===own?got.conversation:null);
 }else if(thread===own)await reloadThread();
 note(f('Attached {0}.',name));
 return {conversation:got.conversation,document:got.document?.name||name,state:got.document?.state||''};
}

// ---- pictures: up to four with a question, held by Local LLM until it is asked ---------------------------------------
const MAX_PICTURES=4,PICTURE_EDGE=1024,THUMB=72,LARGE=420,TOOL_SECONDS=120;
// The pictures waiting for each conversation's next question, by the conversation's key: {id, width, height, data, type}.
const pending={};
const pendingOf=key=>pending[key]||(pending[key]=[]);
// A picture's type from the kind Local LLM names (`image/png`, read from its first bytes), or a bare `png`.
const typeOf=kind=>({png:'image/png',jpeg:'image/jpeg',webp:'image/webp'})[String(kind||'').replace(/^image\//,'')]||'image/jpeg';
// Each picture as the frame holds it (images.put), by Local LLM's id: drawn again without asking for it twice.
const framed=new Map();
async function frameImage(picture,again=false){
 if(!again&&framed.has(picture.id))return framed.get(picture.id);
 let data=picture.data,type=picture.type;
 if(!data){const got=await call('llm_chat_image',{picture:picture.id});data=got.data;type=typeOf(got.kind);}
 const put=await bridge.images.put({data,type});
 framed.set(picture.id,put.id);return put.id;
}
// A picture on the frame's own canvas, its whole stretched over the canvas (the view never reads its pixels).
function drawPicture(canvas,picture,image){
 const w=picture.width||1,h=picture.height||1;
 const got=canvas.drawMesh({items:[{image,cols:1,rows:1,points:[0,0,w,0,0,h,w,h]}],space:[w,h]});
 return !got?.missing?.length;
}
function sizePicture(canvas,picture,edge){
 const w=picture.width||edge,h=picture.height||edge,scale=Math.min(1,edge/Math.max(w,h));
 canvas.style.width=Math.max(8,Math.round(w*scale))+'px';canvas.style.height=Math.max(8,Math.round(h*scale))+'px';
}
// A thumbnail; a click shows it larger, and again smaller.
function thumbnail(picture){
 const canvas=el('canvas','lc-pic');canvas.setAttribute('role','img');canvas.setAttribute('aria-label',t('Picture'));
 let large=false;sizePicture(canvas,picture,THUMB);
 const draw=()=>{if(!bridge.images||disposed)return;
  frameImage(picture).then(image=>{if(!drawPicture(canvas,picture,image))return frameImage(picture,true).then(again=>drawPicture(canvas,picture,again));})
   .catch(()=>{canvas.classList.add('lc-pic-gone');});};
 canvas.onclick=()=>{large=!large;sizePicture(canvas,picture,large?LARGE:THUMB);canvas.classList.toggle('lc-pic-large',large);draw();};
 setTimeout(draw,0);
 return canvas;
}
function picturesRow(pictures){
 // list-detail: none, a question's pictures in the order they were attached
 const row=el('div','lc-pics');row.append(...pictures.map(thumbnail));return row;
}
// The pictures waiting for the next question, each with ×, and why a model that can't read them won't take them.
function drawPending(own){
 if(!own?.pics)return;
 const waiting=pendingOf(own.key);
 own.pics.hidden=!waiting.length&&!own.picturing;
 const items=waiting.map(picture=>{
  const chip=el('span','lc-pic-chip'),drop=btn('×','lc-ghost',()=>run(()=>dropPicture(own,picture)));
  drop.title=t('Remove picture');drop.setAttribute('aria-label',t('Remove picture'));chip.append(thumbnail(picture),drop);return chip;
 });
 if(waiting.length&&blind(state.model))items.push(el('p','lc-note lc-error',say(`${state.model} can't read pictures. Choose a model marked “pictures”, or ask without them.`)));
 own.pics.replaceChildren(...items);
}
async function addPicture(own,picked){
 if(pendingOf(own.key).length>=MAX_PICTURES)throw Error(say(`Attach up to ${MAX_PICTURES} pictures to a question.`));
 own.picturing=true;own.pics.hidden=false;drawControls();
 const line=kit.waitingLine(own.pics,t('Sending the picture… {0} s'),locale);
 let got;try{got=await call('llm_chat_attach_image',{data:String(picked?.content_base64||'')});}
 finally{line.stop();own.picturing=false;}
 const picture={...got.picture,data:picked.content_base64,type:typeOf(got.picture.kind)};
 pendingOf(own.key).push(picture);
 if(thread===own){drawPending(own);drawControls();}
 return {pictures:pendingOf(own.key).length,width:picture.width,height:picture.height};
}
async function attachPicture(){
 if(typeof bridge.pickImage!=='function')throw Error(t('This Terminal cannot choose pictures yet. Update it to attach pictures.'));
 const own=thread;if(!own)return null;
 if(pendingOf(own.key).length>=MAX_PICTURES)throw Error(say(`Attach up to ${MAX_PICTURES} pictures to a question.`));
 let picked=null;
 try{picked=await bridge.pickImage({maxEdge:PICTURE_EDGE});}catch(error){throw Error(say(said(error)));}
 if(!picked)return null;
 try{return await addPicture(own,picked);}finally{if(thread===own){drawPending(own);drawControls();}}
}
// Pictures the Terminal hands over from a paste or a drop (each a file it holds, read at most 1024 px a side).
function takePictures(event){
 const own=thread,files=(Array.isArray(event?.files)?event.files:[]).filter(file=>/^image\/(png|jpeg|webp)$/.test(String(file?.type||'')));
 if(!own||!files.length)return;
 run(async()=>{
  try{for(const file of files){
   let picked=null;
   try{picked=await bridge.readImage(file.file,{maxEdge:PICTURE_EDGE});}catch(error){throw Error(say(said(error)));}
   if(picked)await addPicture(own,picked);
  }}finally{if(thread===own){drawPending(own);drawControls();}}
 });
}
async function dropPicture(own,picture){
 pending[own.key]=pendingOf(own.key).filter(p=>p!==picture);
 if(thread===own){drawPending(own);drawControls();}
 await call('llm_chat_drop_image',{picture:picture.id});
}

// ---- tools: each call a model makes, folded above its answer --------------------------------------------------------
const TOOL_LABELS={search_library:['Library search','文件庫搜尋'],search_documents:['Document search','文件搜尋'],
 read_document:['Document reading','讀取文件'],search_conversations:['Conversation search','對話搜尋'],current_time:['Time','時間'],
 calculate:['Calculator','計算機'],list_terminal_windows:['Terminal windows','終端機視窗'],read_terminal_window:['Terminal window','讀取終端機視窗'],
 read_terminal_panel:['Terminal panel','讀取終端機面板']};
const toolLabel=tool=>(TOOL_LABELS[tool]||[tool,tool])[zh()?1:0];
// One call: its tool, what it asked, how it went and a short part of its answer (folded); Allow and Skip while it waits.
function callItem(step,r){
 const row=el('div','lc-call'+(step.state==='error'?' lc-call-error':''));
 const states={asking:'asking',running:'running',skipped:'skipped',error:'error'};
 const head=[toolLabel(step.tool),...(step.input?['“'+step.input+'”']:[]),
  ...(states[step.state]?[t(states[step.state])]:[]),...(step.seconds!=null&&step.state==='done'?[f('{0} s',step.seconds)]:[])].join(' · ');
 const item=thought(step.result?say(step.result):'',head);item.classList.add('lc-call-item');row.append(item);
 if(step.state==='asking'&&r?.pending?.kind==='ok'&&r.pending.step===step.id){
  const ask=el('div','lc-confirm');
  ask.append(el('span',null,t('Allow this call?')),btn('Allow','lc-primary',()=>run(()=>decide(r,step.id,true))),
   btn('Skip','lc-ghost',()=>run(()=>decide(r,step.id,false))));
  row.append(ask);
 }
 return row;
}
function callsBox(steps){
 // list-detail: none, an answer's tool calls in the order the model made them
 const box=el('div','lc-calls');box.append(...steps.map(step=>callItem(step)));return box;
}
// While an answer is written: each call changes in place, and only the ones that changed are drawn again.
function drawCalls(a,r){
 if(!a.calls){a.calls=el('div','lc-calls');a.text.before(a.calls);}
 for(const step of r.steps){
  const key=[step.state,step.input||'',step.result||'',step.seconds??'',r.pending?.step===step.id?r.pending.kind:''].join('\u0001');
  const kept=a.items.get(step.id);
  if(kept?.key===key)continue;
  const node=callItem(step,r);
  if(kept)kept.node.replaceWith(node);else a.calls.append(node);
  a.items.set(step.id,{key,node});
 }
}
// The person's OK for one call (never an AI action).
async function decide(r,step,allow){
 const got=await call('llm_chat_tool_ok',{run:r.id,step,allow:!!allow});
 r.pending=null;if(got?.steps)r.steps=got.steps;if(got?.version!=null)r.version=got.version;
 showRun(r);note(t(allow?'Allowed':'Skipped'));
 return {allowed:!!allow};
}
// A Terminal read for the answer: Local LLM answers this call with a data request, which the person's Terminal runs under
// its own rules before it calls Local LLM again with its answer.
function carry(r,step){
 call('llm_chat_tool',{run:r.id,step},TOOL_SECONDS).catch(error=>note(said(error),true));
}

async function send(text){
 const message=String(text??thread?.input?.value??'').trim();
 if(!message)throw Error(t('Write a question first.'));
 const own=thread;
 if(own?.sending)throw Error(say('Wait for the answer in this conversation to finish.'));
 const conversation=own?.conversation||null,fromDraft=!conversation;
 // The pictures waiting go with it (phase 4).
 const pictures=own?pendingOf(own.key).slice():[];
 // The question shows at once, with the seconds until Local LLM has taken it (F2); a refusal puts it back in the box.
 let mine=null,line=null;
 if(own){
  own.messages.querySelector('.lc-empty')?.remove();
  mine=bubble({role:'user',content:message,at:Date.now()/1000,images:pictures});own.messages.append(mine);own.asked=(own.asked||0)+1;
  line=kit.waitingLine(own.messages,t('Sending… {0} s'),locale);
  own.sending=true;own.input.value='';drafts[own.key]='';drawControls();drawMeter();scrollDown(true);
 }
 let started;
 try{started=await call('llm_chat_start',{message,...(state.model?{model:state.model}:{}),...(conversation?{conversation}:state.setup),
  ...(pictures.length?{images:pictures.map(p=>p.id)}:{})});}
 catch(error){
  mine?.remove();
  if(own){own.sending=false;if(!own.input.value)own.input.value=message;drafts[own.key]=own.input.value;drawControls();drawMeter();}
  throw error;
 }
 finally{line?.stop();}
 if(own&&pictures.length){pending[own.key]=pendingOf(own.key).filter(p=>!pictures.includes(p));drawPending(own);drawControls();}
 if(typeof started.log==='boolean'){state.log=started.log;drawLogged();}
 const r={id:started.run,conversation:started.conversation,text:'',length:0,thought:'',thoughtLength:0,state:started.state,ahead:started.ahead,seconds:0,model:started.model};noteSeconds(r,0);
 runs.set(r.id,r);
 if(fromDraft){
  // The new conversation opens in its place, unless the person has gone to another meanwhile.
  keepDraft(started.conversation);
  state.draft=false;state.setup={system:'',preset:'',library:[]};
  try{await loadConversations(thread===own?started.conversation:null);}
  finally{if(own)own.sending=false;drawControls();}
 }else{
  if(own)own.sending=false;
  markRow(conversation,{busy:true,answer:r.state==='writing'?'writing':'waiting',updated:Date.now()/1000});
  showRun(r);scrollDown(true);
 }
 poll(r);
 return started;
}
function follow(running){
 let r=runs.get(running.run);
 if(!r){r={id:running.run,conversation:running.conversation,text:'',length:0,thought:'',thoughtLength:0,state:running.state,ahead:running.ahead,
  seconds:running.seconds,model:running.model};noteSeconds(r,running.seconds);runs.set(r.id,r);poll(r);}
 showRun(r);
}
// An answer being written, in the open conversation: its thinking (folded) and text so far, and how it is going.
function showRun(r){
 if(!thread||!r||thread.conversation!==r.conversation||r.inHistory)return drawControls();
 let a=thread.answer;
 if(!a||a.run!==r.id||!a.node.isConnected){
  const node=el('div','lc-msg'),who=el('div','lc-who'),text=el('div','lc-text lc-md'),line=el('p','lc-note');
  who.append(el('span',null,r.model||''));node.append(who,text,line);thread.messages.append(node);
  a=thread.answer={run:r.id,node,who,text,line,drawn:null,think:null,thought:null,calls:null,items:new Map()};
 }
 const bottom=nearBottom(thread.messages);
 if(r.thought&&a.thought!==r.thought){
  // The confined frame's elements have before() but no insertBefore() (F24).
  if(!a.think){a.think=thought('',t('Thinking'));a.text.before(a.think);}
  a.think.querySelector('.lc-think-text').textContent=r.thought;a.thought=r.thought;
 }
 if(r.steps?.length)drawCalls(a,r);
 if(a.drawn!==r.text){drawText(a.text,r.text);a.drawn=r.text;}
 a.line.textContent=runLine(r);
 a.line.className='lc-note'+(r.state==='error'?' lc-error':'');
 tick(r);
 if(!ACTIVE.includes(r.state)){
  a.who.append(btn('Copy','lc-ghost',()=>copyText(r.text)));
  a.node.append(...sourcesOf(r.sources));if(r.stats)a.node.append(el('p','lc-stats',statsText(r.stats)));
  thread.answer=null;
 }
 if(bottom)scrollDown(true);
 drawControls();
}
// The waiting line counts on by itself, every quarter second, from the earliest start the reads allow: a read says how
// many whole seconds the run has been in its state, rounded down and a round trip old, so the run began no later than
// when the read came back less those seconds (O9, O10, walk rounds 7 and 8). It never goes back, and shows each second
// in turn: after the page was busy or its window hidden for a moment it catches up a second at each step, or at once
// when it is more than a few seconds behind. Writing counts from its own start, so the count starts again when waiting
// ends.
function noteSeconds(r,seconds){
 const start=Date.now()-(Number(seconds)||0)*1000;
 if(r.startState!==r.state){r.startState=r.state;r.start=start;r.shown=null;}
 else r.start=Math.min(r.start,start);
}
function runSeconds(r){
 if(r.startState!==r.state)return r.seconds||0;
 const now=Date.now(),target=Math.max(0,Math.floor((now-r.start)/1000));
 if(r.shown==null||target-r.shown>3){r.shown=target;r.shownAt=now;}
 else if(target>r.shown&&now-r.shownAt>=200){r.shown+=1;r.shownAt=now;}  // each second stays long enough to be read
 return r.shown;
}
function runLine(r){
 const seconds=ACTIVE.includes(r.state)?runSeconds(r):0;
 return r.state==='waiting'?(r.ahead?f('Waiting · {0} ahead · {1} s',r.ahead,seconds):f('Waiting · {0} s',seconds))
  :r.state==='writing'?(r.pending?.kind==='ok'?f('Waiting for your OK… {0} s',seconds):r.pending?.kind==='terminal'?f('Reading your Terminal… {0} s',seconds)
   :r.reading?f('Reading the documents… {0} s',seconds):r.steps?.some(s=>s.state==='running')?f('Using tools… {0} s',seconds)
   :r.thinking&&!r.text?f('Thinking… {0} s',seconds):f('Writing… {0} s',seconds))
  :r.state==='done'?'':say(r.note||'')||t(r.state==='stopped'?'Stopped':r.state);
}
function tick(r){
 if(r.tick||disposed||runs.get(r.id)!==r||!ACTIVE.includes(r.state))return;
 r.tick=setTimeout(()=>{
  r.tick=null;
  const a=thread?.answer;
  if(a&&a.run===r.id&&a.node.isConnected&&ACTIVE.includes(r.state)){const text=runLine(r);if(a.line.textContent!==text)a.line.textContent=text;}
  tick(r);
 },250);
}
function poll(r){
 clearTimeout(r.timer);
 if(disposed||runs.get(r.id)!==r)return;
 r.timer=setTimeout(()=>{
  call('llm_chat_read',{run:r.id,after:r.length,thought:r.thoughtLength,...(r.version!=null?{version:r.version}:{})},20).then(got=>{
   if(runs.get(r.id)!==r)return;
   if(got.state==='gone'){r.state='gone';finished(r);return;}
   const before=r.state;
   r.text+=got.text||'';r.length=got.length??r.length;r.state=got.state;r.ahead=got.ahead;r.seconds=got.seconds;noteSeconds(r,got.seconds);r.thinking=!!got.thinking;r.note=got.note||'';
   r.reading=!!got.reading;r.thought+=got.thought||'';r.thoughtLength=got.thought_length??r.thoughtLength;
   if(got.stats)r.stats=got.stats;if(got.sources)r.sources=got.sources;
   if(got.steps)r.steps=got.steps;if(got.version!=null)r.version=got.version;r.pending=got.pending||null;
   // A Terminal read waits for this page: it carries the call to the person's Terminal once.
   if(r.pending?.kind==='terminal'&&r.carried!==r.pending.step){r.carried=r.pending.step;carry(r,r.pending.step);}
   // Drawing it can't stop the page following the answer (F17).
   try{
    if(before!==r.state&&ACTIVE.includes(r.state))markRow(r.conversation,{busy:true,answer:r.state});
    showRun(r);
   }catch(error){note(said(error),true);}
   if(ACTIVE.includes(got.state))poll(r);else finished(r);
  },error=>{note(said(error),true);r.timer=setTimeout(()=>poll(r),2000);});
 },POLL_MS);
}
function finished(r){
 clearTimeout(r.timer);clearTimeout(r.tick);runs.delete(r.id);
 markRow(r.conversation,{busy:false,answer:undefined,updated:Date.now()/1000});
 drawControls();
 // The answer is in the history now: the open conversation is read again for its versions, tools and context.
 if(thread?.conversation===r.conversation)run(()=>reloadThread());
}
async function stopRun(){
 const r=thread?.conversation?activeIn(thread.conversation):null;
 if(!r)return {stopped:false};
 r.stopping=true;drawControls();
 try{await call('llm_chat_stop',{run:r.id});}finally{r.stopping=false;drawControls();}
 return {stopped:true};
}

// ---- the admin page, for those its operations answer ------------------------------------------------------------------
const admin=globalThis.phemacastLocalChatAdmin?.mount(adminBox,{kit,t,say,count,el,btn,call,run,note,when,bridge,locale:()=>locale,
 // The log switched on the admin page: the chat page's notice follows at once (F3).
 logChanged:on=>{state.log=!!on;drawLogged();},
 // A preset changed on the admin page: the chat page reads them again when it next needs them.
 presetsChanged:()=>{state.presets=null;},libraryChanged:()=>{state.library=null;}});
async function checkAdmin(){
 try{await admin.load();state.admin=true;}catch{state.admin=false;}
 adminTab.hidden=!state.admin;if(!state.admin&&state.tab==='admin')setTab('chat');
}
function setTab(tab){
 state.tab=tab==='admin'&&state.admin?'admin':'chat';
 chatBox.hidden=state.tab!=='chat';adminBox.hidden=state.tab!=='admin';mineBox.hidden=state.tab!=='chat'||!state.mine;
 admin?.shown(state.tab==='admin');
 state.menu=false;drawMenu();drawBar();
}

// ---- what an AI app may do here (phemacast:ai-actions, declared in release.py) --------------------------------------
// Waits for an answer as the page follows it, and says how it ended.
async function answerOf(started){
 const r=runs.get(started.run)||{state:'done',text:''};
 while(ACTIVE.includes(r.state)&&!disposed)await new Promise(resolve=>setTimeout(resolve,500));
 return {conversation:state.rows.find(row=>row.id===started.conversation)?.title||'',model:started.model,
  state:r.state==='gone'?'done':r.state,answer:(r.text||'').slice(0,20000),...(r.note?{note:r.note}:{})};
}
function openOnly(){if(!thread?.conversation)throw Error(say('No such conversation.'));return thread;}
// Until the open conversation's messages are read, also when another one opens meanwhile (F22).
async function ready(){let own;while((own=thread)?.ready){await own.ready;if(thread===own)return;}}
// The files an AI app is sending part by part (attach_file), by upload: the conversation each is for and its name.
const sending=new Map();
const questions=()=>(thread?.data?.messages||[]).filter(m=>m.role==='user');
const ACTIONS={
 // As typing a question and pressing Send: the answer comes back when it is written.
 ask:input=>run(async()=>{
  setTab('chat');
  if(input?.new_conversation===true||!thread)newConversation();
  if(input?.model)choose(String(input.model));
  return answerOf(await send(String(input?.message||'')));
 },true),
 new_conversation:()=>run(async()=>{setTab('chat');return newConversation();},true),
 choose_model:input=>run(async()=>{if(!state.models)await loadModels();return choose(String(input?.model||''));},true),
 // As Answer again on the open conversation's last answer.
 answer_again:()=>run(async()=>{
  setTab('chat');const own=openOnly();
  const last=[...(own.data?.messages||[])].reverse().find(m=>m.role==='assistant')||questions().slice(-1)[0];
  if(!last)throw Error(t('Write a question first.'));
  return answerOf(await regenerate(last.id));
 },true),
 // As Edit, then Save and send, on one of the open conversation's questions (the last unless `question` says which).
 edit_question:input=>run(async()=>{
  setTab('chat');openOnly();
  const asked=questions(),number=Number.isInteger(input?.question)?input.question:asked.length,target=asked[number-1];
  if(!target)throw Error(say('That question is gone.'));
  return answerOf(await editQuestion(target.id,String(input?.text||'')));
 },true),
 // As ‹ and › on one message: `message` is its place in the conversation as shown (1 is the first).
 choose_version:input=>run(async()=>{
  setTab('chat');const own=openOnly();
  const message=(own.data?.messages||[])[Number(input?.message)-1];
  if(!message?.versions)throw Error(say('That message is gone.'));
  const id=message.versions.ids[Number(input?.version)-1];
  if(!id)throw Error(say('That message is gone.'));
  const got=await showVersion(id);
  return {messages:got.messages.length,version:Number(input.version),of:message.versions.count};
 },true),
 rename_conversation:input=>run(async()=>{setTab('chat');openOnly();return rename(String(input?.title||''));},true),
 pin_conversation:input=>run(async()=>{setTab('chat');openOnly();return setPinned(input?.pinned!==false);},true),
 export_conversation:()=>run(async()=>{
  setTab('chat');const own=openOnly();
  const got=await call('llm_chat_export',{conversation:own.conversation,language:locale});
  return {filename:got.filename,parts:got.parts,text:got.text.slice(0,200000)};
 },true),
 // The settings of the open conversation (or of the new one, until its first question).
 set_system_prompt:input=>run(async()=>{setTab('chat');if(!thread)newConversation();return saveSettings({system:String(input?.text||'')});},true),
 choose_preset:input=>run(async()=>{
  setTab('chat');if(!thread)newConversation();state.presets=null;
  const name=String(input?.preset||'').trim(),preset=name?(await loadPresets()).find(p=>p.name===name):null;
  if(name&&!preset)throw Error(say('That preset is gone.')+' '+(state.presets||[]).map(p=>p.name).join(', '));
  return saveSettings({preset:preset?.id||''});
 },true),
 use_library:input=>run(async()=>{setTab('chat');if(!thread)newConversation();state.library=null;await loadLibrary();
  return saveSettings({library:Array.isArray(input?.collections)?input.collections.map(String):[]});},true),
 set_instructions:input=>run(async()=>{setTab('chat');return saveMine(String(input?.text||''));},true),
 // As Stop beside the open conversation's answer while it is written: what is written so far stays.
 stop_answer:()=>run(async()=>{setTab('chat');openOnly();return stopRun();},true),
 // As choosing a file and attaching it, for a file the AI app sends: one part a call, in order, as the file pick reads
 // it (180000 bytes each, base64). The first names the file and its size; each later one the upload the answer before
 // it gave. Until the last, the answer names the next part; the last answers as attaching a file does.
 attach_file:input=>run(async()=>{
  setTab('chat');
  const upload=typeof input?.upload==='string'?input.upload:'',earlier=upload?sending.get(upload):null;
  if(!upload&&!thread)newConversation();
  const own=earlier?.own||thread,name=earlier?.name||String(input?.name||'').replace(/[\\/]/g,'_').slice(0,200);
  if(!own)throw Error(say('No such conversation.'));
  own.attaching=true;drawControls();
  let got;
  try{got=await call('llm_chat_attach',{...(upload?{upload}:{name,size:input?.size,
   ...(own.conversation?{conversation:own.conversation}:{...state.setup,...(state.model?{model:state.model}:{})})}),
   part:input?.part,data:String(input?.data||'')},FILE_SECONDS);}
  finally{own.attaching=false;drawControls();}
  sending.delete(upload);
  if(!got.conversation){sending.set(got.upload,{own,name});return {upload:got.upload,received:got.received,parts:got.parts,next_part:got.received};}
  return attached(own,got,name);
 },true),
 // As Picture: a picture the AI app gives (PNG, JPEG or WebP, at most 1024 px a side), waiting for the next question,
 // which `ask` sends with it. Removing a picture is never an action, nor is a tool call's OK.
 attach_image:input=>run(async()=>{
  setTab('chat');if(!thread)newConversation();const own=thread;
  return addPicture(own,{content_base64:String(input?.data||'')});
 },true),
 // As attaching a file: text the AI app gives, kept as a Markdown document of the open conversation (or a new one).
 attach_text:input=>run(async()=>{
  setTab('chat');if(!thread)newConversation();const own=thread;
  const name=String(input?.name||'Notes').replace(/[\\/]/g,'_').slice(0,120),file=/\.(md|txt|csv)$/i.test(name)?name:name+'.md';
  const got=await call('llm_chat_attach',{name:file,text:String(input?.text||''),
   ...(own.conversation?{conversation:own.conversation}:{...state.setup,...(state.model?{model:state.model}:{})})},FILE_SECONDS);
  return attached(own,got,file);
 },true),
};
for(const [name,fn] of Object.entries(ACTIONS))try{bridge.actions?.handle?.(name,async input=>{await ready();return fn(input);});}catch{}
// The kit's find and open for the conversations list, on the chat page; open answers once the conversation is read.
const onChat=actions=>actions&&typeof actions.handle==='function'?{handle:(name,fn)=>actions.handle(name,async input=>{
 setTab('chat');const got=await fn(input);await ready();return got;})}:null;
list.handleActions(onChat(bridge.actions),{find:'find_conversations',open:'open_conversations'});

// ---- start ----------------------------------------------------------------------------------------------------------
function applyContext(detail){
 locale=String(detail?.locale||locale);root.dataset.theme=detail?.theme==='light'?'light':'dark';
 drawBar();drawHelp();drawLogged();drawHead();drawMeter();admin?.relabel();
}
document.addEventListener('phemacast:context',event=>applyContext(event.detail||{}));
root.dataset.theme=context.theme==='light'?'light':'dark';
try{Promise.resolve(bridge.kept?.read?.('local-chat.model')).then(answer=>{const value=answer&&typeof answer==='object'&&'value' in answer?answer.value:answer;
 if(typeof value==='string'&&value&&!state.model)state.model=value;drawPicker();}).catch(()=>{});}catch{}
setTab('chat');drawHelp();
run(async()=>{await loadModels();await loadConversations();await checkAdmin();});
globalThis.disposeLocalChat=()=>{disposed=true;for(const r of runs.values()){clearTimeout(r.timer);clearTimeout(r.tick);}if(thread)clearTimeout(thread.filesTimer);list.dispose();admin?.dispose();};
})();
