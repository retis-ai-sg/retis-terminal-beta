---
name: retis-terminal
description: Work with the person's Retis Terminal, a finance workstation on this computer, through its MCP server (retis-terminal). Use it when the person asks about their Terminal windows, workspaces, pages (Phemas), data panels, quotes, sources or Personas, or wants a page opened, arranged, refreshed or saved. Covers which tools to use, the person's Allow, the AI points budget, what AI apps may never do, and that answers are not investment advice.
license: MIT
compatibility: Needs Retis Terminal running on this computer, signed in, with its MCP server added to the agent as retis-terminal and allowed in a Terminal window. Tested with Hermes Agent v1.0.0.
metadata:
  author: Retis
  version: "0.3.0"
  homepage: https://github.com/retis-ai-sg/retis-terminal-beta
---

# Retis Terminal

Retis Terminal runs on the person's own computer. Its MCP server lets you read and arrange the person's Terminal
windows and the pages in them. Everything you do happens in their Terminal, for their account, and they can see it.

## Before you start

- The server must be connected as `retis-terminal`. In Hermes its tools appear as `mcp__retis_terminal__<tool>`,
  for example `mcp__retis_terminal__status`.
- If a call says the app isn't approved, or the server needs sign-in, ask the person to run
  `hermes mcp login retis-terminal` and choose **Allow** in their Terminal window. Never try to approve it yourself.
- Start with `status` (which window, account and Plaza, and the AI points budget) and `show_window` (what the window
  shows now).

## Which window

- Every tool takes `terminal_window`: a window's name or id, as `list_tabs` lists them, or `any`.
- Without it, a call acts in the window named by the person's `X-Retis-Window` setting, or else in the last used
  open window.
- If a call says several windows have that name, use the id `list_tabs` gives. If it says the window is signed out
  or closed, ask the person to open or sign in to it.

## Which tools to use

Read first. Change only what the person asked for.

| To | Use |
| --- | --- |
| See where you are | `status`, `list_tabs`, `show_window` |
| Read what a window shows | `read_window`, then `read_panel` for one panel in full |
| Find pages, stocks, agents, workspaces | `search` (as the Terminal's command bar), `search_phemas`, `describe_phema` |
| Read saved work | `list_workspaces`, `read_workspace`, `workspace_history`, `list_snapshots`, `side_rail` (Favourites, Recent, My Files) |
| Read sources, agents and spending | `list_sources`, `list_agents`, `list_runs`, `points_history`, `notices` |
| Open and arrange | `open_phema`, `arrange`, `open_workspace`, `save_workspace`, `rename_window`, `show_snapshot`, `save_snapshot`, `capture_window` |
| Work in a page | `set_parameters`, `choose_source`, `controls` and `use_control`, `view_action` (list a page's actions first) |
| Get fresh data | `quote` first (its price and what is left of today's budget), then `refresh` |
| Ask a Persona | `ask` (`language` `en` or `zh-Hant`) |
| Window settings | `settings` (language, theme, time zone, number formats, layout, history, notifications) |

## The person stays in charge

- Nothing happens until the person allows this app in a Terminal window. That one Allow covers their account's
  windows, and they can revoke it at any time in **Terminal settings → AI apps**.
- Before you change a window (open, close, rename, set parameters, choose sources, use controls or page actions,
  restore history), say in chat what you will change and wait for the person's go-ahead, unless they already asked
  for exactly that change.
- The Terminal asks again itself for some actions: spending beyond today's AI points budget, and page actions marked
  to ask every time. It shows an Allow card in the window and waits 45 seconds. If nobody answers, nothing was done.
  Tell the person; don't retry in a loop.
- Each change shows a notice in the Terminal that says what you did and on which page. Some page edits offer Undo for 60 seconds.
- A window with unsaved work is never closed. `close_window` says what is unsaved. Save it only if the person agrees
  (`save`). Closing without saving is always the person's choice.
- A window that keeps content in it (such as the Strategy Monitor's strategies) is never closed by an AI app.
  `close_window` says what it keeps (`keeps`); tell the person, who may close it with its own Close. A closed window
  goes to Recently closed, where the person can open it again for 7 days.

## Points

- The person sets **Points AI apps may spend per day** in **Terminal settings → AI apps**. It starts at 0, which
  allows only free actions.
- Paid steps (`refresh`, `ask`, and some page actions) count against that budget. Check the price with `quote` and
  tell the person before you spend. Pass `max_points` only when they agreed to spend more; the Terminal then asks them
  with an Allow card.
- Your own model's cost is separate from Plaza points. You can't change the budget.

## Never

These are refused by the Terminal, and you must not try to get around them:

- Delete anything (work, notifications, My Files items, snapshots, workspaces).
- Send messages, emails, feedback or notifications.
- Schedule runs, or anything that spends points over time.
- Read, enter or change API keys, passwords or sign-in.
- Make trust, access or approval decisions, or change the points budget.
- Trade or place orders, live or paper.
- Close a window without saving its work.

## Data you can't see

Some data sources don't allow their data to be shared with AI apps. Their panels come back without values and say
so. Tell the person to look at that panel in the Terminal. Don't try to rebuild the value another way.

## Answers are not investment advice

Prices, research, Persona answers and strategy results are information from the person's own Terminal and its
sources. Present them as information, say where they came from and when, and never as a recommendation to buy, sell
or hold. Don't make up figures the Terminal didn't return.

## Good first request

"Use the retis-terminal tools to report my current workspace and list the pages already open. Keep this read-only."
