# Connect Codex or Claude Code to Retis Terminal with MCP

MCP stands for **Model Context Protocol**. It lets an AI app discover and call the tools another app exposes. Retis Terminal runs an MCP server on your computer. After you approve the connection, you can ask Codex or Claude Code to read your workspace, look up Phemas, or perform supported actions in Terminal.

This walkthrough connects one AI app and verifies access with a read-only request. Use the [latest Retis Terminal](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest) and run the AI app on the same computer.

## 1. Copy the MCP address from Retis Terminal

1. Open Retis Terminal and sign in to Plaza. Keep the Terminal window or tab open.
2. In Retis Terminal, open **Terminal settings → AI apps → How to connect**.
3. Copy the address shown there. It looks like `http://127.0.0.1:<port>/mcp`, where `<port>` is the number your Terminal uses. `127.0.0.1` refers to this computer.
4. Leave **Points AI apps may spend per day** at **0** for this tutorial. If you change the value, choose **Save**.

## 2. Configure one client

### Codex desktop

1. In the desktop app, open **Settings → MCP servers → Add server**.
2. Name the server `retis-terminal`, select **Streamable HTTP**, and paste the copied address into the URL field.
3. Save the server, then select **Restart** in the MCP settings to reload the Codex connection.
4. Select **Authenticate** beside `retis-terminal` and continue to step 3 below. The desktop setup works without installing the Codex CLI. [Codex MCP documentation](https://learn.chatgpt.com/docs/extend/mcp?surface=cli#configure-in-the-chatgpt-desktop-app)

### Claude Code

1. In your system shell, from the project directory where you use Claude Code, run:

   ```bash
   claude mcp add --transport http retis-terminal http://127.0.0.1:<port>/mcp
   ```

   Replace the address with the one you copied from Retis Terminal. Claude Code adds the server for the current project by default.
2. Open Claude Code in that project and enter `/mcp`.
3. Select **retis-terminal → Authenticate** and continue below. [Claude Code MCP documentation](https://code.claude.com/docs/en/mcp)

## 3. Approve the connection in Retis Terminal

1. Authentication opens a browser page asking you to switch to Retis Terminal. Leave that page open and switch to the already signed-in Retis Terminal window.
2. Read the approval card: **{app} wants to control this account's Terminal windows.** Check the AI app name and the points budget, then choose **Allow** if it matches what you intend. One approval covers every Terminal window of this account. If another account on this Terminal already allowed the app, the card offers **Allow for this account**.
3. Return to the browser page so it can complete the sign-in, then return to your AI app. The connected server should appear in **MCP servers** or `/mcp`.

If the browser is waiting and the approval card is missing, bring the signed-in **Retis Terminal** window to the front and give it a moment to check. If it still does not appear, confirm the client URL matches **How to connect**, and retry **Authenticate** with that window open. Use a local Codex session when connecting to a loopback address.

## 4. Verify with a read-only request

Paste this into the AI app:

> Use the retis-terminal MCP tools to report the current workspace and list the Phemas already open. Keep this request read-only. If the connection is unavailable, tell me what error you see.

Compare the result with the workspace visible in Retis Terminal. If the app picks the wrong window, name the Terminal window in your request; otherwise it uses the window you used last. Once connected, you can also ask it to search the Phema catalog for **Strategy Builder**. [Strategy Builder tutorial](strategy-builder.md)

## What an AI app can do

Once allowed, the app can:

- **Read:** the status, workspaces and their history, open windows and panels, Phemas in the catalog, sources, agents, your computers, snapshots, scheduled runs, quotes and your points history.
- **Search:** the same search as **⌘K**: pages, stocks, agents, workspaces and actions, with **Open in** for a stock. It can open a result, but never sign-in or **Send feedback**.
- **Arrange:** open, show, rename, arrange and close windows; open, save and restore workspaces; refresh a panel; take a picture of a window; save a window as a snapshot, as the camera button does (it copies no picture).
- **My Files:** list **Favourites**, **Recent** and **My Files**, star or unstar an item, open an item or a group (here or in a new workspace), and save up to 12 open pages as a group.
- **Notifications:** list the bell's notices and how many are unread, mark them read or unread, and set how long they are kept.
- **Work in pages:** set a page's parameters; choose a page's **Default sources**, one panel's own source, and **Show source on blocks**; and use the controls and actions a page offers to AI apps, as a click would.
- **Ask:** ask a Persona a question.
- **Settings:** read and change this window's language, theme, time zone, number formats, window layout, workspace history and notification settings.

When an AI app changes a window, the window says **{app} changed this window.**

**Unsaved work:** an AI app never closes a window that has unsaved changes. It gets a list of what is unsaved, and may save it first, as **Save** would, before closing. **Don't Save** is only yours.

It can't delete your work (notifications and My Files items included), close a window without saving, send messages or feedback, change keys or sign-in, approve access or trust, change its points budget, or trade.

Local LLM on your computer asks for the same approval when a model in Local Chat first reads your Terminal windows. It only reads. See [Local Chat: Tools](local-chat.md#local-chat).

## Manage access and points

- **Points.** A daily budget of 0 allows free actions. To keep a request read-only, say so in your prompt. A paid action can prompt for extra points. Review the purpose and amount before approving. Any model usage charges from the AI app are billed separately from Plaza points.
- **Revoke.** Open **Terminal settings → AI apps → Approved AI apps** and choose **Revoke** next to the client. In **Separate windows**, the toolbar's **Settings** opens the same tab in a window of its own. The client must authenticate again to regain access.

<img src="../images/mcp-approved.zh-TW.jpg" width="594" alt="Retis Terminal’s Approved AI apps list in Traditional Chinese, with Codex and Claude Code entries and a Revoke action for each">
