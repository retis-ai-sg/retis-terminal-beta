# Connect Codex, Claude Code or Hermes to Retis Terminal with MCP

MCP stands for **Model Context Protocol**. It lets an AI app discover and call the tools another app exposes. Retis Terminal runs an MCP server on your computer. After you approve the connection, you can ask Codex, Claude Code or Hermes Agent to read your workspace, look up Phemas, or perform supported actions in Terminal.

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
5. Optional: to have Codex use one Terminal window unless a request names another, give that window a name no other window of yours uses (**Terminal settings → Terminal window name**). Then add an `http_headers` line under the server's table in `~/.codex/config.toml` and select **Restart** in the MCP settings. **How to connect** shows these lines with the window's own name.

   ```toml
   [mcp_servers.retis-terminal]
   url = "http://127.0.0.1:<port>/mcp"
   http_headers = { "X-Retis-Window" = "<Terminal window name>" }
   ```

   Use a name of A–Z letters, digits and spaces: AI apps can't send other letters, such as Chinese, in a header.

### Claude Code

1. In your system shell, from the project directory where you use Claude Code, run:

   ```bash
   claude mcp add --transport http retis-terminal http://127.0.0.1:<port>/mcp
   ```

   Replace the address with the one you copied from Retis Terminal. Claude Code adds the server for the current project by default.
2. Open Claude Code in that project and enter `/mcp`.
3. Select **retis-terminal → Authenticate** and continue below. [Claude Code MCP documentation](https://code.claude.com/docs/en/mcp)

### Hermes Agent

These steps were tested with Hermes Agent v1.0.0. Later versions may change them. [Hermes MCP documentation](https://hermesagent.com/docs/user-guide/features/mcp)

1. In your system shell, run:

   ```bash
   hermes mcp add retis-terminal --url http://127.0.0.1:<port>/mcp --auth oauth
   ```

   Replace the address with the one you copied from Retis Terminal. Hermes opens your browser to sign in and waits about five minutes. Continue with step 3 below.
2. After you choose **Allow**, Hermes lists the Terminal's tools and asks **Enable all … tools?** Press Enter to enable them all, or type `select` to choose some.
3. If the sign-in timed out, run `hermes mcp login retis-terminal` and allow it again.
4. Optional: to have Hermes use one Terminal window unless a request names another, give that window a name of A–Z letters, digits and spaces that no other window of yours uses (**Terminal settings → Terminal window name**). Then add the name under the server in `~/.hermes/config.yaml`. Keep `auth: oauth`; without it, Hermes doesn't sign in.

   ```yaml
   mcp_servers:
     retis-terminal:
       url: http://127.0.0.1:<port>/mcp
       auth: oauth
       headers:
         X-Retis-Window: <Terminal window name>
   ```
5. Optional: install the [Retis Terminal skill](../../skills/retis-terminal/SKILL.md), so Hermes knows the Terminal's tools and rules:

   ```bash
   hermes skills install retis-ai-sg/retis-terminal-beta/skills/retis-terminal
   ```

   Hermes scans it before installing, as it does every skill from GitHub.

## 3. Approve the connection in Retis Terminal

1. Authentication opens a browser page asking you to switch to Retis Terminal. Leave that page open and switch to the already signed-in Retis Terminal window. In **Separate windows**, the card appears on the **Retis Terminal toolbar** and in the window you're working in.
2. Read the approval card: **{app} wants to control this account's Terminal windows.** It says that one Allow covers every window of this account in this Terminal, and lists some of what the app can do: read and open Phemas, set parameters, arrange or close windows, click and fill page controls, change the settings of the windows it works in, and ask Personas. It can't read keys, approve access, change its points budget, or take an agent view's delete, send or schedule actions. It also says how points work: each window sets how many points AI apps may spend per day while working there, and the card shows this window's figure; the app may work in any of this account's windows, and spending in all of them counts together. Last, it says that you can revoke access in **Terminal settings › AI apps**. In a short window, scroll the card's text; **Allow** and **Deny** stay at its foot. Check the AI app name, then choose **Allow** if it matches what you intend. If another account on this Terminal already allowed the app, the card offers **Allow for this account**.
3. Return to the browser page so it can complete the sign-in, then return to your AI app. The connected server should appear in **MCP servers**, `/mcp` or `hermes mcp list`.

If the browser is waiting and the approval card is missing, bring the signed-in **Retis Terminal** window, or one of its page windows, to the front and give it a moment to check. If it still does not appear, confirm the client URL matches **How to connect**, and retry **Authenticate** (in Hermes, `hermes mcp login retis-terminal`) with that window open. A sign-in request ends after 15 minutes if nobody allows it. Use a local Codex session when connecting to a loopback address, and run Hermes on this computer, not in a cloud service.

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

When an AI app changes a window, the window says what it did and on which page, such as **{app} opened Stock page · 2330.TW.** The notification center keeps the notice. For a changed field, its detail names the field, with the value before and after. It never shows a key, a password or an identifier.

**Unsaved work:** when an AI app closes a window that has unsaved changes, the window stays open, and the app gets a list of what is unsaved. It may save it first, as **Save** would, and close it then. **Don't Save** is only yours.

It can't read keys, approve access, change its own points budget, or take an agent view's delete, send or schedule actions.

Some things it can only read, or can't reach at all:

- **A trading organization's moving chart:** it reads the Agents chart and its **Steps** list, but can't turn **Motion** off, filter, sort or choose a step there. In the rule book, it can fill in a draft's **Keeping records**, as any other part of a draft; a person saves the draft and an admin applies it.
- **Persona Ask:** its cancel is refused once a Steps answer is ready and being fetched, with the reason, as the page's own **Cancel** is gone then.
- **Phone pushes:** it can't turn **Also from Retis's servers** on or off. That switch is in the phone's own Settings.

Local LLM on your computer asks for the same approval when a model in Local Chat first uses your Terminal windows. After that it may read them; each change it asks for, such as opening a page, waits for your **Allow** on a card of its own. See [Let a model act in your Terminal](local-chat.md#let-a-model-act-in-your-terminal).

## Manage access and points

- **Points.** Each window sets how many points AI apps may spend per day while working there (**Points AI apps may spend per day**); 0 allows only free actions in that window. An app may work in any of the account's windows, and spending in all of them counts together. To keep a request read-only, say so in your prompt. A paid action can prompt for extra points. Review the purpose and amount before approving. Any model usage charges from the AI app are billed separately from Plaza points.
- **Revoke.** Open **Terminal settings → AI apps → Approved AI apps** and choose **Revoke** next to the client. In **Separate windows**, the toolbar's **Settings** opens the same tab in a window of its own. The client must authenticate again to regain access.

<img src="../images/mcp-approved.zh-TW.jpg" width="594" alt="Retis Terminal’s Approved AI apps list in Traditional Chinese, with Codex and Claude Code entries and a Revoke action for each">

