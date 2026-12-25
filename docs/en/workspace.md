# Workspaces, windows and search

How to find pages, keep them in order and get back to them. Everything here works the same on every page.

## New Data Browser

**New Data Browser** opens the **Phema layouts** window, where you choose a page.

1. Type in **Search Phemas** to narrow the list. Pages marked **Local** are on your computer; **Catalog** lists the pages the site offers. **Update available** beside a name means a newer version is offered. Each row gives the page's description on one line; point at it to read it all.
2. Choose a page. Beside the list you see its description, its **Owner** and a picture:
   - **Last known preview**: the page as you last saw it in this Terminal (**Saved image, not live data**).
   - **Picture from its publisher**: a sample picture from the page's publisher (**Sample data, not live data**). Click it to enlarge it.
   - **No saved screenshot yet**: neither picture exists. **Layout structure** shows how the page is laid out.
3. Leave **Source mode** on **Parameters** for live data, or choose **Snapshot** to open content kept earlier (**View Content** shows it first).
4. Under **Open layout in**, choose **New Data Browser** or **Current Data Browser**, then **Open**.

## Search (⌘K)

1. Click **⌘** (**Terminal commands · ⌘/Ctrl K**) in the top bar, or press **⌘K** on a Mac or **Ctrl+K** on Windows. In **Separate windows** the same **⌘** is on the Retis Terminal toolbar.
2. Type. Results come in groups: **Pages**, **Instruments**, **Agents**, **Workspaces**, **Recent** and **Actions**. A group that is still searching counts its seconds.
3. Use **↑↓** to choose, **Enter** to open, **Tab** for the pages that open on it, and **Esc** to close.

- **A stock:** choose it, then **Open in** to pick a page that opens on it, such as **Stock page**, **Market Desk · Equity** or **Taiwan Semiconductor Watch**. Finding stocks needs a source that searches them, such as [Local yfinance](local-yfinance.md).
- **An agent:** opens **Agent workspaces** filtered by its name. **Enter** with nothing chosen searches agent workspaces for what you typed.
- **Actions:** New Data Browser, Workspaces, Terminal settings, Plaza account, Agent workspaces, Save current workspace and Send feedback.

## My Files: Favourites, Recent and page groups

In **One window**, the sidebar's **MY FILES** section has **Favourites**, **Recent** and **My Files**. In **Separate windows**, **My Files** is a toolbar button. Sign in first.

- **My Files** lists the pages this Terminal keeps, your saved groups and this window's workspaces.
- **Recent** keeps the last 30 items. A library page reopens from the library it came from.
- **Favourites:** choose an item, then **Star** in its detail. **Remove star** takes it off. Up to 200.
- **Save a group:** choose **Save group**, give it a **Name**, pick a **Link group** colour and up to 12 open pages, then **Save group**.
- **Open a group:** **Open here**, or **Open in a new workspace**, which is named after the group. **Rename** and **Delete** are there too; Delete asks first.

## Notifications

The bell (**Notifications**) in the top bar or on the toolbar shows how many are unread.

- It keeps the Terminal's own messages and notices from programs on this computer, such as [Local Alerts & Briefings](local-components.md#local-alerts--briefings). It checks for new ones every minute.
- Opening a notice marks it read. Each one has **Mark read** or **Mark unread** and **Delete**. **Mark all read** and **Clear all** (asks first) act on all of them.
- **Keep for** 1, 7, 30 or 90 days (30 by default). At most 500 are kept.

## First-open guide

Some pages show a short guide the first time you open them: **Step 1 of 4** and so on, with **Skip**, **Back**, **Next** and **Done**. Open it again from the window's **?** (**How to Use**).

## Save a snapshot and copy a picture

Each window's title bar has a camera button, **Save and copy picture**.

1. Click it. It saves what the window shows as a snapshot of the page and copies a picture of the window.
2. The message says **Saved as a snapshot of this page. The picture is copied.** Paste the picture into an email, chat or document.
3. To see the snapshot again, open the page from **New Data Browser** in **Snapshot** source mode.

Nothing is sent anywhere. If the browser can't copy pictures, the message says so and the snapshot is still saved.

## One window or Separate windows

Choose in **Terminal settings → Terminal window → Layout**: **One window** or **Separate windows**.

- **One window:** every page is a panel inside the Terminal page.
- **Separate windows:** every page opens in a window of its own, and the Terminal page becomes the **Retis Terminal toolbar**. The toolbar has the workspace name, **New Data Browser**, **Agent workspaces**, **My Files**, **Windows**, **Arrange**, **Recently closed**, the bell, **Settings** and your account.
  - **Arrange** offers **Tile on this screen**, **Tile on every screen** (with more than one screen), **Gather here**, **Use all screens…**, **One window** and, in a browser tab, **Make the toolbar small**.
  - **Settings** opens Terminal settings in a window of its own. Its **AI apps** tab lists the AI apps this account allowed, each with **Revoke** ([Connect AI apps with MCP](mcp.md#manage-access-and-points)). The card that asks you to allow a new AI app appears on the toolbar and in the window you're working in.
  - In the Mac app each page is a real window and the toolbar stays on top. In a browser, and on Windows, pages open as pop-up windows: if your browser blocks them, allow pop-ups for the Terminal's address, then open them from the toolbar.

When you open Retis Terminal again, its windows come back where they were. If pop-ups were blocked, choose **Restore {n} windows**. A page opens where you last left it, at its last size.

In **One window**, **New Data Browser** has **Arrange windows**, which re-tiles the open windows; it is on by default. Opening a page from search, My Files or an AI app never moves your windows.

## Closing with unsaved work

When you close a page or quit Retis Terminal with changes not saved (for example a Strategy Builder draft), it asks **Save changes before closing?** with **Cancel**, **Don't Save** and **Save**. A row that can't be saved from there says **Open it to save**.

- The Mac app asks the same when you quit, in your Mac's language.
- When you close the browser tab itself, the browser shows its own leave-page box instead.

## Closing a page that keeps content

Some pages keep what you make in their own window, such as the Strategy Monitor's strategies and saved backtests. Closing that page removes them, so the Terminal first asks **Close {page}?**, says what it keeps, and offers **Cancel** and **Close**. **Cancel** is selected, so pressing Enter keeps everything.

- It asks when you press the window's ×, its own window's **Close**, or close its window in the Mac app. Reloading the page or quitting Retis Terminal doesn't ask: your windows stay in the workspace.
- AI apps never close such a page. They tell you what it keeps.

## Recently closed

Every page you close goes to **Recently closed**: in **One window** it is in the sidebar, under **New Data Browser**, and in **Separate windows** it is on the toolbar. It keeps the newest 10 pages for 7 days, for your account and this Terminal window, also after a reload. Choose one to reopen it as it was, with what it kept.

In a browser, closing a page's pop-up window with the browser's own × doesn't ask first. The page still goes to **Recently closed**.

## Phema content and default sources

The **▣** button (**Phema content**) on a window opens the page's content.

- **Default sources:** one list per kind of data the page reads: **Automatic**, or a source you choose. **Show source on blocks** shows each block's source.
- In **Phema Edit**, **Default sources…** sets the same lists, and each block has its own source menu, starting with **Phema default**.
- **Save Phema**, in Phema Edit, keeps the page you changed in this Terminal under a name. **Change layout** and **New Data Browser** open it again. If the original page opens without asking you, so does one where you only moved, resized, renamed or removed blocks. Anything new in it still asks.
- Outside Phema Edit, drag the border between two panels to resize them, or double-click it to hide or show a panel.

## Workspace history

**Workspaces → Workspace history** lists earlier versions of this workspace, newest first, each with a picture. **Restore revision** brings one back and reloads the window; the version it replaces stays in the history.

It keeps every minute for the last 10 minutes and every hour for the last day, plus the last 6 ten-minute, 7 daily, 4 weekly and 6 monthly versions. Change these numbers in **Terminal settings → Terminal window → Workspace history**.

## Views and Permission Viewer

- **Views** lists every page and agent view this site offers. Choose one to see who publishes it, what data it uses, its cost, any outside AI provider and its age rating, with **Open** and **Copy link**.
- **Permission Viewer** shows the roles you belong to and who may see, open and change your own agents and Phemas. Your own Phemas stay yours until you share them with **Permissions** in **New Data Browser**. Its **Forums** tab lists the [forums](forum.md) you own or are an admin of: choose one to say who may find it (**See**) and who may join it (**Open**), including [agents](forum.md#agents-in-a-channel). Its **Connections** tab shows the level of the connections between Retis's own parts: **This Plaza**, **Your account** and **Applies to you**. This version uses standard encryption; post-quantum levels are a [Retis Enterprise feature](enterprise.md), which is not open source.

## Send feedback

Open **⌘** (Terminal commands) and choose **Send feedback**, or find it in search. Choose **Bug**, **Idea** or **Question**, check **Reply to**, write your message (up to 5,000 characters), and choose whether to **Include technical details** (Terminal version, language, Plaza host, current Phema). Keys, tokens and access links are removed before sending. It goes to Retis support through Plaza.

## Delete your account

**Terminal settings → Plaza account → Delete account…** opens Plaza's deletion page. Confirm with your password there. Closing that page without deleting changes nothing; the link works for 15 minutes.

Once the account is deleted, the window signs out and this device removes the account's sign-ins, workspaces, settings, keys, scheduled runs, saved results and AI app approvals.
