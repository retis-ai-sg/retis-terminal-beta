# Retis Terminal 公開測試版

Retis Terminal 是在您自己電腦上執行的投資研究工具。安裝後登入，就能看台股的個股頁與每日盤勢、用「策略建構器」與「策略監看」建立策略、做回測與模擬交易，並用您自己電腦上的 AI 模型、新聞與警示。不需要寫程式，也不需要打任何指令。您的工作區、設定與 API 金鑰都留在您的電腦上。

**免費測試中。** 這是測試版，只做模擬交易，不會真的下單，也不是投資建議。

## 三個步驟開始

1. **下載**：到 [最新版本](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest) 頁面，Mac 下載 `Retis-Terminal-<版本>.dmg`，Windows 下載 `Retis-Terminal-Setup-<版本>.exe`。
2. **安裝**：照著 [Mac 安裝](docs/zh-TW/install-mac.md) 或 [Windows 安裝](docs/zh-TW/install-windows.md) 做，約 3 分鐘，不需要命令列。
3. **開啟並登入**：打開 Retis Terminal，在登入畫面輸入 tw-001 的帳號與密碼（tw-001 是 Retis 的測試網站，Retis Terminal 透過它取得資料與計算；帳號就在 Retis Terminal 裡建立，不用另外註冊）；還沒有帳號就按 **建立新帳戶**，再到信箱點確認連結。第一次登入後，「個股頁」、「台灣半導體觀察」與「策略監看」會自動開啟，最前面的個股頁可以查股票。詳見 [第一次使用](docs/zh-TW/first-run.md)。

**本機 yfinance：** 歷史價格、新聞與公司資料來自您電腦上的 [本機 yfinance](docs/zh-TW/local-yfinance.md)，請在 Retis MAS 管理員安裝它一次。

**系統需求：** macOS 12 以上（Apple 晶片或 Intel），或 Windows 10、11（64 位元）。請只從本儲存庫的 [Releases](https://github.com/retis-ai-sg/retis-terminal-beta/releases) 下載安裝檔。

選單列（Mac）或系統匣（Windows）的 Retis Terminal 圖示可以 **開啟**、**檢查更新** 或 **結束** Retis Terminal（Mac 另有 **在瀏覽器開啟**）。新版本發布後 13 小時內，Retis Terminal 會顯示 **有新版本**，可以按 **下載**；它的選單也會出現 **有新版本 … → 下載**。遇到問題時，在 Retis Terminal 裡開啟 Retis MAS 管理員，按 **問題回報**，把它存下的檔案附加到 [Issue](https://github.com/retis-ai-sg/retis-terminal-beta/issues/new/choose)；報告不含密碼與金鑰。詳見 [回報問題](docs/zh-TW/report-a-problem.md)。

## 說明文件

| 繁體中文 | English |
| --- | --- |
| [使用指南（PDF）](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest/download/Retis-Terminal-beta-user-guide.zh-TW.pdf) | [User guide (PDF)](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest/download/Retis-Terminal-beta-user-guide.en.pdf) |
| [策略監看手冊（PDF）](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest/download/Retis-Terminal-strategy-monitor-handbook.zh-TW.pdf) | [Strategy Monitor handbook (PDF in Chinese)](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest/download/Retis-Terminal-strategy-monitor-handbook.zh-TW.pdf) |
| [關於 Retis Terminal 與 Attas](docs/zh-TW/about.md) | [About Retis Terminal and Attas](docs/en/about.md) |
| [Mac 安裝](docs/zh-TW/install-mac.md) | [Install on Mac](docs/en/install-mac.md) |
| [Windows 安裝](docs/zh-TW/install-windows.md) | [Install on Windows](docs/en/install-windows.md) |
| [第一次使用](docs/zh-TW/first-run.md) | [First run](docs/en/first-run.md) |
| [本機 yfinance](docs/zh-TW/local-yfinance.md) | [Local yfinance](docs/en/local-yfinance.md) |
| [本機 OpenStreetMap](docs/zh-TW/local-openstreetmap.md) | [Local OpenStreetMap](docs/en/local-openstreetmap.md) |
| [本機元件與 Retis MAS 管理員](docs/zh-TW/local-components.md) | [Local components and Retis MAS Manager](docs/en/local-components.md) |
| [定時摘要](docs/zh-TW/briefings.md) | [Briefings](docs/en/briefings.md) |
| [本機 LLM 與本機對話](docs/zh-TW/local-chat.md) | [Local LLM and Local Chat](docs/en/local-chat.md) |
| [工作區、視窗與搜尋](docs/zh-TW/workspace.md) | [Workspaces, windows and search](docs/en/workspace.md) |
| [網站上的頁面與 AI 功能](docs/zh-TW/pages.md) | [Pages on the site and AI features](docs/en/pages.md) |
| [論壇](docs/zh-TW/forum.md) | [Forum](docs/en/forum.md) |
| [Retis 通知](docs/zh-TW/notify.md) | [Retis Notify](docs/en/notify.md) |
| [市集](docs/zh-TW/marketplace.md) | [Marketplace](docs/en/marketplace.md) |
| [個股頁、台股每日盤勢與交易台](docs/zh-TW/market-pages.md) | [Stock page, Taiwan Market Watch and Market Desk](docs/en/market-pages.md) |
| [策略監看入門](docs/zh-TW/strategy-monitor.md) | [Strategy Monitor basics](docs/en/strategy-monitor.md) |
| [策略建構器教學](docs/zh-TW/strategy-builder.md) | [Strategy Builder tutorial](docs/en/strategy-builder.md) |
| [在 tw-001 模擬交易](docs/zh-TW/paper-trading.md) | [Paper trading on tw-001](docs/en/paper-trading.md) |
| [透過 MCP 連接 AI 應用程式](docs/zh-TW/mcp.md) | [Connect AI apps with MCP](docs/en/mcp.md) |
| [點數說明](docs/zh-TW/points.md) | [Points](docs/en/points.md) |
| [常見問題](docs/zh-TW/faq.md) | [FAQ](docs/en/faq.md) |
| [已知限制](docs/zh-TW/known-limits.md) | [Known limits](docs/en/known-limits.md) |
| [Retis 企業版功能](docs/zh-TW/enterprise.md) | [Retis Enterprise features](docs/en/enterprise.md) |
| [AI 控管與金管會 AI 指引對照](docs/zh-TW/fsc-ai-controls.md) | [AI controls and the FSC's AI guidance](docs/en/fsc-ai-controls.md) |
| [隱私](legal/PRIVACY.zh-TW.md) | [Privacy](legal/PRIVACY.en.md) |
| [使用條款](legal/TERMS.zh-TW.md) | [Terms of use](legal/TERMS.en.md) |
| [回報問題](docs/zh-TW/report-a-problem.md) | [Report a problem](docs/en/report-a-problem.md) |

## 開放原始碼

一般使用者不需要看這一段。這個儲存庫包含每個版本實際附帶的 Retis Terminal 原始碼（`attas/`、`phemacast/`、`prompits/`、`scripts/`）與桌面程式（`desktop/`），以 [MIT 授權](LICENSE) 釋出；附帶的第三方軟體與授權列在安裝後程式裡的 `THIRD_PARTY_NOTICES.txt`（Mac：`Retis Terminal.app/Contents/Resources/`；Windows：`%LOCALAPPDATA%\Programs\Retis Terminal\`）。Retis Terminal 連線使用的 tw-001 服務及其上的代理程式不在此授權範圍內，使用 tw-001 適用[使用條款](legal/TERMS.zh-TW.md)。「Retis」與「Attas」名稱及標誌不在 MIT 授權範圍內，請見 [TRADEMARKS.md](TRADEMARKS.md)。[Retis 企業版功能](docs/zh-TW/enterprise.md) 不是開放原始碼，不在這個儲存庫裡。想從原始碼自行建置 Mac 或 Windows 安裝檔，請見 [BUILDING.md](BUILDING.md)。參與貢獻請見 [CONTRIBUTING.md](CONTRIBUTING.md)，安全性問題請見 [SECURITY.md](SECURITY.md)。

---

# Retis Terminal public beta

Retis Terminal is an investment research app that runs on your own computer. Install it, sign in, and look at Taiwan stocks on the Stock page and Taiwan Market Watch, build strategies with Strategy Builder and Strategy Monitor, backtest and paper trade, and use AI models, news and alerts on your own computer. No coding and no command line. Your workspaces, settings and API keys stay on your computer.

**Free while in beta.** It paper trades only, never places real orders, and nothing in it is investment advice.

1. **Download** from the [latest release](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest): `Retis-Terminal-<version>.dmg` for Mac or `Retis-Terminal-Setup-<version>.exe` for Windows.
2. **Install** with the [Mac](docs/en/install-mac.md) or [Windows](docs/en/install-windows.md) guide (about 3 minutes, no command line).
3. **Open and sign in**: open Retis Terminal and type your tw-001 account and password on its sign-in screen (tw-001 is Retis's test site, where Retis Terminal gets its data and calculations; you create the account in Retis Terminal itself, nowhere else). New here? Choose **Create an account**, then open the link in the confirmation email. After your first sign-in, the Stock page, Taiwan Semiconductor Watch and Strategy Monitor open by themselves, with the Stock page in front for looking up a stock. See [First run](docs/en/first-run.md).

**Local yfinance:** price history, news and company data come from [Local yfinance](docs/en/local-yfinance.md) on your computer; install it once in Retis MAS Manager.

**Requirements:** macOS 12 or later (Apple silicon or Intel), or Windows 10 or 11 (64-bit). Download the installers only from this repository's [Releases](https://github.com/retis-ai-sg/retis-terminal-beta/releases).

The Retis Terminal icon in the menu bar (Mac) or system tray (Windows) offers **Open**, **Check for Updates** and **Quit** (and **Open in Browser** on Mac). Within 13 hours of a new version, Retis Terminal shows **New version** with **Download**; its menu also shows **New version … → Download**. When something goes wrong, open Retis MAS Manager in Retis Terminal, choose **Problem report** and attach the file it saves to a [new issue](https://github.com/retis-ai-sg/retis-terminal-beta/issues/new/choose); the report contains no passwords or keys. See [Report a problem](docs/en/report-a-problem.md).

## Open source

Most people can skip this part. This repository holds the Retis Terminal source each version ships (`attas/`, `phemacast/`, `prompits/`, `scripts/`) and the desktop app (`desktop/`) under the [MIT license](LICENSE); bundled third-party software and its licenses are listed in `THIRD_PARTY_NOTICES.txt` inside the installed app (Mac: `Retis Terminal.app/Contents/Resources/`; Windows: `%LOCALAPPDATA%\Programs\Retis Terminal\`). The tw-001 service and its agents are not covered by it; using tw-001 is governed by the [Terms of use](legal/TERMS.en.md). The Retis and Attas names and logos are not licensed; see [TRADEMARKS.md](TRADEMARKS.md). [Retis Enterprise features](docs/en/enterprise.md) are not open source and are not in this repository. To build the Mac or Windows app yourself from this source, see [BUILDING.md](BUILDING.md). See also [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
