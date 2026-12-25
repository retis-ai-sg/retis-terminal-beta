# Briefings

A briefing is a message at set times that sums up your analysts' sentiment on the stocks you name. You say what you want in plain words, check what was understood, and create it. It is sent from your own computer, also while Retis Terminal is closed, and costs no points.

## Before you start

Install these in [Retis MAS Manager](local-components.md#retis-mas-manager), on the same computer:

| Component | Why |
| --- | --- |
| **Local Alerts & Briefings** | Keeps your briefings and sends them. |
| [Local Analyst](local-components.md#local-analyst) | Scores the news on your stocks. A briefing reads the scores it already has; it never starts scoring. |
| [Local LLM](local-chat.md) (optional) | Writes the short summary with a model on this computer. Without it you get a plain list of the scores. |

The top of the page shows whether Local Analyst and Local LLM are running.

## Make a briefing

1. In **New Data Browser**, open **Local Alerts & Briefings** and choose the **Briefings** tab.
2. Choose **New briefing** at the top of the list.
3. In **Say it**, write what you want, such as "Every trading day at 08:30, sentiment on 2330 and 2454". Choose **Read my words**.
4. A **Draft** shows what was understood and the next three times. The form under it is filled in. If a part couldn't be read, it says which; fill it in yourself.
5. Check the form, and choose where it goes in **Send to**.
6. Choose **Create briefing**. Nothing is made before that.

![A new briefing: the sentence, the draft with its next three times, the filled form and Create briefing](../images/briefings-new.webp)

You can also skip **Say it** and fill in the form yourself.

| Field | What it means |
| --- | --- |
| **Stocks** | Up to 20, separated by commas. |
| **Times** | Up to 4 a day, such as `08:30, 18:00`. |
| **Days** | Every day, weekdays, trading days, chosen days of the week or chosen dates. |
| **Until** | The last day it runs. Leave it empty to keep going. |
| **Time zone** | The briefing keeps its own time zone, even when your computer moves. |
| **Window** | How far back it reads scores. |
| **AI summary** | On: a model on this computer writes a short summary. Off: the plain list. |
| **Send to** | See [where it goes](#where-it-goes). |

You can keep up to 20 briefings.

## Trading days

Trading days follow the Taiwan Stock Exchange's market schedule. Your Terminal brings it when you open the **Briefings** tab, so open the tab now and then. When the schedule doesn't cover a day yet, the briefing runs on weekdays, and both the page and the message say so.

## What a briefing says

- For each stock: its average score and how many scores there are. A stock nobody scored says it has none.
- With **AI summary** on, a short text written from the scores alone. It ends with "AI-written from your analysts' scores. Not investment advice."
- Never a headline. A message sent off this computer carries only the summary and the scores.

## Where it goes

**Send to** offers **This computer** and the email addresses you linked in [Retis Notify](notify.md). **Off this computer** sets how much those messages say; see [Send an alert to your email](local-components.md#send-an-alert-to-your-email).

## If the computer was asleep

The newest briefing you missed is sent late when it is less than 12 hours old. Older ones are listed as **Missed**. The computer must be on for a briefing to go out.

## Change, pause or stop one

Choose a briefing in the list:

- **Run now** sends it at once.
- **Pause** stops it for a while, and **Resume** starts it again.
- **Change** opens its form. **Save changes** keeps what you changed.
- **Remove** takes it away with its history. It asks first.
- **Last run** and **Earlier runs** show what was sent, when, and why if it was a plain list. They are kept for 90 days.

## What an AI app may do

An AI app you have allowed ([connected through MCP](mcp.md)) may fill in a draft for you. Creating, changing, sending and removing a briefing stay your own clicks.
