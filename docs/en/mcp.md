# Connect Codex or Claude Code to Retis Terminal with MCP

MCP stands for **Model Context Protocol**. It lets an AI app discover and call the tools another app exposes. Retis Terminal runs an MCP server on your computer. After you approve the connection, you can ask Codex or Claude Code to read your workspace, look up Phemas, or perform supported actions in Terminal.

This walkthrough connects one AI app and verifies access with a read-only request. Start with [Retis Terminal 0.1.9-beta or later](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest) and run the AI app on the same computer.

## 1. Copy the MCP address from Retis Terminal

1. Open Retis Terminal and sign in to Plaza. Keep the Terminal window or tab open.
2. In Retis Terminal, open **Terminal settings → AI apps → How to connect**.
3. Copy the address shown there. The example used below is `http://127.0.0.1:28410/mcp`. Use the address Retis shows if your port differs. `127.0.0.1` refers to this computer.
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
   claude mcp add --transport http retis-terminal http://127.0.0.1:28410/mcp
   ```

   Substitute the address copied from Retis Terminal if it differs. Claude Code adds the server for the current project by default.
2. Open Claude Code in that project and enter `/mcp`.
3. Select **retis-terminal → Authenticate** and continue below. [Claude Code MCP documentation](https://code.claude.com/docs/en/mcp)

## 3. Approve the connection in Retis Terminal

1. Authentication opens a browser page asking you to switch to Retis Terminal. Leave that page open and switch to the already signed-in Retis Terminal window.
2. Read the approval card. Check the AI app name, the access scope shown for your version, and the points budget. Choose **Allow** if it matches what you intend. In 0.1.9-beta the card describes access to this window. In versions where it names the account’s Terminal windows, approval covers those windows.
3. Return to the browser page so it can complete the sign-in, then return to your AI app. The connected server should appear in **MCP servers** or `/mcp`.

If the browser is waiting and the approval card is missing, bring the signed-in **Retis Terminal** window to the front and give it a moment to check. If it still does not appear, confirm the client URL matches **How to connect**, and retry **Authenticate** with that window open. Use a local Codex session when connecting to a loopback address.

## 4. Verify with a read-only request

Paste this into the AI app:

> Use the retis-terminal MCP tools to report the current workspace and list the Phemas already open. Keep this request read-only. If the connection is unavailable, tell me what error you see.

Compare the result with the workspace visible in Retis Terminal. If the app selects the wrong workspace in a version supporting multiple approved windows, name the Terminal window explicitly in your request. Once connected, you can also ask it to search the Phema catalog for **Strategy Builder**. [Strategy Builder tutorial](strategy-builder.md)

## Manage access and points

- **Points.** A daily budget of 0 allows free actions. To keep a request read-only, say so in your prompt. A paid action can prompt for extra points. Review the purpose and amount before approving. Any model usage charges from the AI app are billed separately from Plaza points.
- **Revoke.** Open **Terminal settings → AI apps → Approved AI apps** and choose **Revoke** next to the client. The client must authenticate again to regain access.

<img src="../images/mcp-approved.zh-TW.jpg" width="594" alt="Retis Terminal’s Approved AI apps list in Traditional Chinese, with Codex and Claude Code entries and a Revoke action for each">
