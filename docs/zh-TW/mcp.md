# 透過 MCP 將 Codex、Claude Code 或 Hermes 連到 Retis Terminal

MCP 是 **Model Context Protocol（模型情境協定）**。AI 應用程式透過它找到並呼叫其他應用程式提供的工具。Retis Terminal 在你的電腦上提供 MCP 服務。授權後，就能請 Codex、Claude Code 或 Hermes Agent 讀取工作區、搜尋 Phema，或在 Terminal 執行支援的操作。

這篇教學會設定一個 AI 應用程式，再用唯讀指令測試。請使用 [最新版 Retis Terminal](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest)，並在同一台電腦執行 AI 應用程式。

## 1. 從 Retis Terminal 複製 MCP 位址

1. 開啟 Retis Terminal，登入 Plaza。讓 Terminal 視窗或分頁保持開啟。
2. 在 Retis Terminal 開啟 **終端設定 → AI 應用程式 → 如何連線**。
3. 複製畫面上的位址，格式像 `http://127.0.0.1:<連接埠>/mcp`，其中 `<連接埠>` 是您的 Terminal 使用的號碼。`127.0.0.1` 代表這台電腦。
4. 本教學可將 **AI 應用程式每天可花費的點數** 維持在 **0**。如果有修改數值，請按 **儲存**。

## 2. 選擇一個 AI 應用程式來設定

### Codex 桌面版

1. 在桌面版開啟 **Settings → MCP servers → Add server**。
2. 名稱填 `retis-terminal`，選 **Streamable HTTP**，把剛複製的位址貼到 URL 欄位。
3. 儲存後，在 MCP 設定中按 **Restart**，讓 Codex 重新載入連線。
4. 在 `retis-terminal` 旁按 **Authenticate**，接著照下方步驟 3 授權。使用桌面版設定時不用另外安裝 Codex CLI。[Codex MCP 官方文件](https://learn.chatgpt.com/docs/extend/mcp?surface=cli#configure-in-the-chatgpt-desktop-app)
5. 選用：若要讓 Codex 在指令未指定其他視窗時都使用同一個終端視窗，先替那個視窗取一個你其他視窗都沒用過的名稱（**終端設定 → 終端視窗名稱**），再到 `~/.codex/config.toml` 這個伺服器的設定下加入一行 `http_headers`，然後在 MCP 設定中按 **Restart**。**如何連線** 會用這個視窗的名稱顯示這幾行。

   ```toml
   [mcp_servers.retis-terminal]
   url = "http://127.0.0.1:<連接埠>/mcp"
   http_headers = { "X-Retis-Window" = "<終端視窗名稱>" }
   ```

   名稱請只用 A–Z 英文字母、數字和空格：AI 應用程式無法在標頭中傳送中文等其他文字。

### Claude Code

1. 在系統終端機切換到平常開啟 Claude Code 的專案資料夾，執行：

   ```bash
   claude mcp add --transport http retis-terminal http://127.0.0.1:<連接埠>/mcp
   ```

   請把位址換成你從 Retis Terminal 複製的位址。Claude Code 預設將這個連線加到目前專案。
2. 在同一個專案開啟 Claude Code，輸入 `/mcp`。
3. 選 **retis-terminal → Authenticate**，接著照下方步驟授權。[Claude Code MCP 官方文件](https://code.claude.com/docs/en/mcp)

### Hermes Agent

以下步驟以 Hermes Agent v1.0.0 測試，之後的版本可能會改變。[Hermes MCP 官方文件](https://hermesagent.com/docs/user-guide/features/mcp)

1. 在系統終端機執行：

   ```bash
   hermes mcp add retis-terminal --url http://127.0.0.1:<連接埠>/mcp --auth oauth
   ```

   請把位址換成你從 Retis Terminal 複製的位址。Hermes 會打開瀏覽器登入，並等候約五分鐘。接著照下方步驟 3 授權。
2. 按 **允許** 後，Hermes 會列出 Terminal 的工具，並詢問 **Enable all … tools?**。按 Enter 全部啟用，或輸入 `select` 自行挑選。
3. 如果登入逾時，請執行 `hermes mcp login retis-terminal`，再按一次 **允許**。
4. 選用：若要讓 Hermes 在指令未指定其他視窗時都使用同一個終端視窗，先替那個視窗取一個由 A–Z 英文字母、數字和空格組成、你其他視窗都沒用過的名稱（**終端設定 → 終端視窗名稱**），再把名稱加到 `~/.hermes/config.yaml` 的這個伺服器底下。請保留 `auth: oauth`，少了它 Hermes 不會登入。

   ```yaml
   mcp_servers:
     retis-terminal:
       url: http://127.0.0.1:<連接埠>/mcp
       auth: oauth
       headers:
         X-Retis-Window: <終端視窗名稱>
   ```
5. 選用：安裝 [Retis Terminal 技能](../../skills/retis-terminal/SKILL.md)，讓 Hermes 了解 Terminal 的工具與規則：

   ```bash
   hermes skills install retis-ai-sg/retis-terminal-beta/skills/retis-terminal
   ```

   Hermes 會先掃描再安裝，GitHub 上的每個技能都一樣。

## 3. 回到 Retis Terminal 按「允許」

1. 驗證會打開瀏覽器頁面，提示你切回 Retis Terminal。保留這個頁面，切回已登入的 Retis Terminal 視窗。在 **獨立視窗** 模式，授權提示會出現在 **Retis Terminal 工具列** 和你正在使用的視窗。
2. 查看授權提示：**{應用程式} 想要操作此帳戶的終端視窗。** 提示會說明：按一次 **允許**，即適用於此帳戶在這個 Terminal 的所有視窗；並列出它可以做的部分事項：讀取與開啟 Phema、設定參數、排列或關閉視窗、點按與填寫頁面上的控制項、變更它所操作視窗的設定，以及詢問 Persona。它不能讀取金鑰、核准存取、變更自己的點數預算，也不能執行代理檢視的刪除、傳送或排程動作。提示也會說明點數的算法：每個視窗各自設定 AI 應用程式在該視窗操作時每天可花費的點數，提示會顯示此視窗的設定；它可以在此帳戶的任何視窗操作，所有視窗的花費會合併計算。最後也會說明可在 **終端設定 › AI 應用程式** 撤銷。視窗較矮時，請捲動提示的文字；**允許** 與 **拒絕** 一直留在底部。確認 AI 應用程式名稱後，按 **允許**。如果這台終端上的另一個帳戶已經允許過這個應用程式，提示會提供 **也允許此帳戶**。
3. 回到瀏覽器頁面完成驗證，再切回 AI 應用程式。連線會出現在 **MCP servers**、`/mcp` 或 `hermes mcp list`。

如果瀏覽器停在等待畫面，卻沒看到 **允許**，請把已登入的 **Retis Terminal** 視窗，或它的任一個頁面視窗，切到前景，稍等一下。還是沒出現時，確認 AI 應用程式裡的位址與 **如何連線** 一致，再保持 Terminal 視窗開啟並重試 **Authenticate**（Hermes 請執行 `hermes mcp login retis-terminal`）。登入要求若 15 分鐘內沒人允許就會結束。使用 Codex 時，請在本機工作階段連線；Hermes 也請在這台電腦上執行，不要用雲端服務。

## 4. 用唯讀指令確認連線

在 AI 應用程式輸入：

> 請用 retis-terminal 的 MCP 工具告訴我目前的工作區，並列出已開啟的 Phema。這次只讀取資料。如果無法連線，請告訴我看到的錯誤。

拿回覆與 Retis Terminal 畫面核對。如果 AI 選錯視窗，可以在指令裡寫明 Terminal 視窗名稱；沒寫時，它會使用你最後使用的視窗。連線成功後，也可以請它在 Phema 目錄中搜尋 **策略建構器**。[策略建構器教學](strategy-builder.md)

## AI 應用程式可以做什麼

允許之後，應用程式可以：

- **讀取：**狀態、工作區與工作區歷史、開著的視窗與面板、目錄中的 Phema、資料來源、代理、你的電腦、快照、排程執行、報價與點數紀錄。
- **搜尋：**和 **⌘K** 相同的搜尋：頁面、股票、代理、工作區與操作，股票也有 **開啟於**。它可以開啟搜尋結果，但不會開啟登入或 **傳送意見回饋**。
- **整理：**開啟、顯示、重新命名、排列與關閉視窗；開啟、儲存與還原工作區；重新整理面板；擷取視窗畫面；像相機按鈕一樣把視窗存成快照（不會複製圖片）。
- **我的檔案：**列出 **我的最愛**、**最近** 與 **我的檔案**，加上或取消星號，開啟項目或群組（在此開啟或在新工作區開啟），以及把最多 12 個開著的頁面存成群組。
- **通知：**列出鈴鐺裡的通知與未讀數量，標為已讀或未讀，以及設定通知保留多久。
- **操作頁面：**設定頁面參數；選擇頁面的 **預設來源**、單一面板自己的來源，以及 **在區塊上顯示來源**；使用頁面開放給 AI 應用程式的控制項與動作，效果和點擊一樣。
- **詢問：**向 Persona 提問。
- **設定：**讀取與變更這個視窗的語言、主題、時區、數字格式、視窗版面配置、工作區歷史與通知設定。

AI 應用程式變更視窗後，視窗會說明它做了什麼、在哪個頁面，例如 **{應用程式} 開啟了「個股 · 2330.TW」。** 通知中心會保留這則通知。變更欄位時，通知的詳細內容寫出欄位名稱，以及變更前後的值。金鑰、密碼與識別碼一律不顯示。

**未儲存的變更：**AI 應用程式關閉有未儲存變更的視窗時，視窗會保持開啟，它會收到還沒儲存的項目清單，可以先像按 **儲存** 一樣儲存，再關閉。**不儲存** 只有你能選。

它不能讀取金鑰、核准存取、變更自己的點數預算，也不能執行代理檢視的刪除、傳送或排程動作。

有些地方它只能讀取，或完全無法使用：

- **交易組織會動的關係圖：** 它可以讀取代理關係圖與 **步驟** 清單，但不能關閉 **動態**、篩選、排序或選取步驟。在規則手冊中，它可以像草稿的其他部分一樣填寫草稿的 **保存紀錄**；由人儲存草稿，再由管理員套用。
- **Persona 詢問：** 分步回答完成、正在取回時，它的取消會被拒絕並說明原因，因為頁面自己的 **取消** 那時也已經消失。
- **手機推播：** 它不能開啟或關閉 **也從 Retis 的伺服器**。那個開關在手機自己的設定裡。

你電腦上的本機 LLM，在本機對話的模型第一次使用終端視窗時，也會請你同樣按 **允許**。之後它可以讀取視窗；每次要變更時，例如開啟頁面，都會另外顯示卡片等你按 **允許**。見 [讓模型在您的終端機中操作](local-chat.md#讓模型在您的終端機中操作)。

## 管理存取權與點數

- **點數**。每個視窗各自設定 AI 應用程式在該視窗操作時每天可花費的點數（**AI 應用程式每天可花費的點數**）；設為 0 時，在該視窗只能執行免費操作。應用程式可以在帳戶的任何視窗操作，所有視窗的花費會合併計算。要讓某次指令只讀取資料，請在指令中寫清楚。付費操作可能跳出加用點數的詢問，請先查看用途與點數再決定是否允許。AI 應用程式本身的模型費用和 Plaza 點數分開計算。
- **撤銷**。到 **終端設定 → AI 應用程式 → 已核准的 AI 應用程式**，在要收回權限的應用程式旁按 **撤銷**。在 **獨立視窗** 模式，工具列的 **設定** 會在獨立的視窗打開同一個分頁。它要再次驗證才能連線。

<img src="../images/mcp-approved.zh-TW.jpg" width="594" alt="Retis Terminal 已核准的 AI 應用程式清單，Codex 和 Claude Code 兩列各有撤銷按鈕">

