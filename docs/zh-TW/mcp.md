# 透過 MCP 將 Codex 或 Claude Code 連到 Retis Terminal

MCP 是 **Model Context Protocol（模型情境協定）**。AI 應用程式透過它找到並呼叫其他應用程式提供的工具。Retis Terminal 在你的電腦上提供 MCP 服務。授權後，就能請 Codex 或 Claude Code 讀取工作區、搜尋 Phema，或在 Terminal 執行支援的操作。

這篇教學會設定一個 AI 應用程式，再用唯讀指令測試。請使用 [Retis Terminal 0.1.9-beta 或更新版本](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest)，並在同一台電腦執行 AI 應用程式。

## 1. 從 Retis Terminal 複製 MCP 位址

1. 開啟 Retis Terminal，登入 Plaza。讓 Terminal 視窗或分頁保持開啟。
2. 在 Retis Terminal 開啟 **終端設定 → AI 應用程式 → 如何連線**。
3. 複製畫面上的位址。下文使用 `http://127.0.0.1:28410/mcp` 當範例。如果連接埠不同，請以畫面顯示的位址為準。`127.0.0.1` 代表這台電腦。
4. 本教學可將 **AI 應用程式每天可花費的點數** 維持在 **0**。如果有修改數值，請按 **儲存**。

## 2. 選擇一個 AI 應用程式來設定

### Codex 桌面版

1. 在桌面版開啟 **Settings → MCP servers → Add server**。
2. 名稱填 `retis-terminal`，選 **Streamable HTTP**，把剛複製的位址貼到 URL 欄位。
3. 儲存後，在 MCP 設定中按 **Restart**，讓 Codex 重新載入連線。
4. 在 `retis-terminal` 旁按 **Authenticate**，接著照下方步驟 3 授權。使用桌面版設定時不用另外安裝 Codex CLI。[Codex MCP 官方文件](https://learn.chatgpt.com/docs/extend/mcp?surface=cli#configure-in-the-chatgpt-desktop-app)

### Claude Code

1. 在系統終端機切換到平常開啟 Claude Code 的專案資料夾，執行：

   ```bash
   claude mcp add --transport http retis-terminal http://127.0.0.1:28410/mcp
   ```

   如果你複製到不同位址，請換成 Retis Terminal 顯示的位址。Claude Code 預設將這個連線加到目前專案。
2. 在同一個專案開啟 Claude Code，輸入 `/mcp`。
3. 選 **retis-terminal → Authenticate**，接著照下方步驟授權。[Claude Code MCP 官方文件](https://code.claude.com/docs/en/mcp)

## 3. 回到 Retis Terminal 按「允許」

1. 驗證會打開瀏覽器頁面，提示你切回 Retis Terminal。保留這個頁面，切回已登入的 Retis Terminal 視窗。
2. 查看授權提示裡的 AI 應用程式名稱、存取範圍與點數預算。確認後按 **允許**。在 0.1.9-beta，提示會說明應用程式要操作這個視窗。如果你使用的版本顯示「此帳戶的終端視窗」，授權範圍涵蓋那些視窗。
3. 回到瀏覽器頁面完成驗證，再切回 AI 應用程式。連線會出現在 **MCP servers** 或 `/mcp`。

如果瀏覽器停在等待畫面，卻沒看到 **允許**，請把已登入的 **Retis Terminal** 視窗切到前景，稍等一下。還是沒出現時，確認 AI 應用程式裡的位址與 **如何連線** 一致，再保持 Terminal 視窗開啟並重試 **Authenticate**。使用 Codex 時，請在本機工作階段連線。

## 4. 用唯讀指令確認連線

在 AI 應用程式輸入：

> 請用 retis-terminal 的 MCP 工具告訴我目前的工作區，並列出已開啟的 Phema。這次只讀取資料。如果無法連線，請告訴我看到的錯誤。

拿回覆與 Retis Terminal 畫面核對。如果你使用支援多視窗授權的版本，且 AI 選錯工作區，可以在指令裡寫明 Terminal 視窗名稱。連線成功後，也可以請它在 Phema 目錄中搜尋 **策略建構器**。[策略建構器教學](strategy-builder.md)

## 管理存取權與點數

- **點數**。每日預算為 0 時，AI 應用程式可執行免費操作。要讓某次指令只讀取資料，請在指令中寫清楚。付費操作可能跳出加用點數的詢問，請先查看用途與點數再決定是否允許。AI 應用程式本身的模型費用和 Plaza 點數分開計算。
- **撤銷**。到 **終端設定 → AI 應用程式 → 已核准的 AI 應用程式**，在要收回權限的應用程式旁按 **撤銷**。它要再次驗證才能連線。

<img src="../images/mcp-approved.zh-TW.jpg" width="594" alt="Retis Terminal 已核准的 AI 應用程式清單，Codex 和 Claude Code 兩列各有撤銷按鈕">
