# Local components and Retis MAS Manager

Local components are programs that run on your own computer. **Retis MAS Manager**, which comes with Retis Terminal, installs, starts and stops them. Your Retis Terminal on the same computer finds each running component by itself and uses it at once: no sign-in, pairing or key. Their data stays on your computer.

| Component | What it does | Its page |
| --- | --- | --- |
| [Local yfinance](local-yfinance.md) | Price history, news and company data from Yahoo Finance | none |
| [Local OpenStreetMap](local-openstreetmap.md) | Map tiles for Globe View | none |
| [Local AssetStorage](#local-assetstorage) | Keeps your files, saved strategies, indicator sets, notes and records | **Asset Storage** |
| [Local RSS](#local-rss) | Reads the news feeds you subscribe to | **RSS Viewer**, **News Monitor** |
| [Local LLM](local-chat.md) | Uses the AI models on this computer | **Local Chat** |
| [Local Analyst](#local-analyst) | Tags and scores news with the analysts you choose | **Analyst Sentiment** |
| [Local Calculator](#local-calculator) | Runs calculations on this computer | none |
| [Local Alerts](#local-alerts) | Watches prices and your analysts' sentiment and tags, and tells you when your conditions are met | **Local Alerts** |

All of them run on Macs with Apple silicon and on Windows. On a Mac with an Intel chip, Retis MAS Manager shows **Not offered for this computer**.

**Open a component's page:** in **New Data Browser**, search for the page's name (for example `RSS`) and pick the one marked **Local**. A component's own page opens without waiting for the site.

**See which ones your Terminal found:** **Terminal settings → Connections → This device** lists each running component as **Running**. A component that is slow to answer once stays listed; it leaves the list only when it misses twice in a row or stops.

## Retis MAS Manager

In **New Data Browser**, type `MAS` in **Search Phemas**, pick **Retis MAS Manager** (marked **Local**), then choose **Open Retis MAS Manager**.

The top bar names this computer and has **Refresh**, **Check for updates**, **Problem report**, the free disk space and **How to use**. The **Components** tab lists every component with its state:

| State | Meaning |
| --- | --- |
| **Not installed** | Choose **Install**. Local yfinance and Local OpenStreetMap show their terms first. |
| **Installing**, **Starting**, **Restarting** | Wait a moment. |
| **Running** | Ready to use. |
| **Stopped** | Choose **Start**. |
| **Needs data** | It needs a download it offers before it is ready; the row says what. |
| **Needs its server** | Local LLM found no model server running on this computer. See [Local Chat](local-chat.md). |
| **Unhealthy** | It started but isn't answering. **Restart** it, or send a **Problem report**. |
| **Waiting** | It starts when you open Retis Terminal. |

Each row also has:

- **Update**, when a newer version is ready, and **Roll back**, to go back to the version before. Roll back asks first.
- **Settings** (the gear): the component's own settings. **Save and restart** applies them at once.
- **Logs**: what the component did recently.
- **Remove**: uninstalls it. Its data stays unless you untick **Keep data**.
- **Licences**: the licences of what its Install downloads.

**Problem report** saves a file on this computer and tells you where. Attach it to your report; it has no passwords or keys. See [Report a problem](report-a-problem.md).

### Use your components from a phone or tablet

You can pair a phone, tablet or another computer on the same network with this computer, and use its components from there (for example Local Chat).

1. In Retis MAS Manager, open **Local devices** and switch on **Share with paired devices**.
2. On the other device, open Retis Terminal's **Terminal settings → Connections**, find this computer under **Local computers** and choose **Pair**. Give that device a name.
3. Check that both screens show the same **Code**, then choose **Approve** in Retis MAS Manager (or **Deny**).
4. In **Share through Plaza**, switch on **Share** for each component the paired devices may use.

A paired device uses all of each shared component. Starting, stopping, logs, settings and installs stay on this computer. **Revoke** removes a paired device.

Roles for paired devices, post-quantum device keys and a component's own connection level are [Retis Enterprise features](enterprise.md), which are not open source and not in this version.

## Local AssetStorage

Local AssetStorage keeps your own things on this computer: Strategy Builder strategies, chart indicator sets, notes on news, Analyst Sentiment records and Local Chat's document library. This site has no shared storage, so these features need Local AssetStorage.

Its page, **Asset Storage**, has two tabs:

- **Assets:** everything it keeps, with filters **All**, **Files**, **Media**, **Tables**, **Vectors** and **Graphs**. Choose one to see its details. **Find similar** finds related items; **Delete** removes one.
- **Stores:** where it keeps them. **Add a store** creates another; **Make default** chooses where new items go.

Its settings in Retis MAS Manager: **Location**, **Storage limit (GB)** and **Keep free on this disk (GB)**.

## Local RSS

Local RSS reads RSS and Atom news feeds on this computer. A new **RSS Viewer** starts with a set of feeds, each read every 15 minutes.

**RSS Viewer** has three tabs:

- **Articles:** the latest stories. Filter by time (**Any time** and shorter), sort **Newest first** or **Oldest first**, or **Search articles**. A story opens beside the list, with **Open article**.
- **Subscriptions:** your feeds. **Add feed**, choose a **Default frequency**, or **Import OPML** and **Export OPML**.
- **Browse groups:** groups of checked public feeds by language and topic. **Follow** a group to subscribe to its feeds.

Inside a story:

- **Translate to** a language, then **Translate**. Choose the model: one on this computer (free), your own key, or a model on the site (up to 20 points).
- **My note** keeps a note on the story. Choose the **Note store** (Local AssetStorage), then **Save note**.

**News Monitor** finds news across your feeds. Fill in **Stock**, **Topic**, **Source**, words and the time span. With a topic or words chosen, **Alert on this** adds a tag alert in [Local Alerts](#local-alerts).

## Local Analyst

Local Analyst tags and scores recent news with the analysts you choose. Its page is **Analyst Sentiment**.

- **Named lists:** lists of stocks or tags to score, such as all Taiwan stocks, currencies or Taiwan industries.
- **Rules:** **Tagging** tags each new news item, **Sentiment** scores a tag's news per period, and **Stock** scores each listed stock a news item names. Choose the analyst and news source for each rule.
- **Run now** runs a rule once. **Run automatically** runs it on a schedule, as one of your Terminal's scheduled runs.
- The records are kept in Local AssetStorage.

Analysts are Personas: one on the site costs its points, and one on this computer is free. Strategy Monitor's sentiment templates and RSS Viewer's tags can use Local Analyst's results.

## Local Calculator

Local Calculator runs calculations on this computer, over the data your Terminal sends it. It fetches no data and keeps no results. It has no page of its own; **Terminal settings → Connections** lists it under **This device**. Its only setting is its **Name**.

## Local Alerts

Local Alerts watches prices and your analysts' sentiment and tags on this computer, even while Retis Terminal is closed, and tells you when a condition is met.

**Add a price alert** on the **Local Alerts** page: fill in **Symbol**, **Condition**, **Value**, **Repeat** and an optional **Note**, then **Add alert**. You can also add one from a chart's **⏰ Alert** on the [Stock page](market-pages.md#the-chart).

| Condition | Fires when |
| --- | --- |
| Crosses above, Crosses below, Crosses | The price moves through the value |
| At or above, At or below | The price is there |
| Up by %, Down by %, Moves by % | The price has moved that much from the previous close (or from when the alert was set) |
| Indicator conditions | RSI, SMA, EMA, MACD or Bollinger bands cross or reach a value (needs this computer linked to a Plaza) |
| Line alerts | The price crosses a line drawn on a chart |

**Analyst alerts** read what [Local Analyst](#local-analyst) keeps on this computer, every 3 minutes:

- **Sentiment at or above** and **Sentiment at or below** fire when a stock's average sentiment over the **Window** (1 hour to 7 days), from -100 to +100, reaches the **Value**.
- **Analyst tag or words** fires when an analyst tags a new story with the **Tag**, or a story an analyst tagged has the **Words** in its headline or summary, for the **Symbol** if you give one. **Alert on this** in **News Monitor** fills one in for you.

News alerts that matched any story's text are retired: one that named a topic or words became a tag alert, and any other is paused.

- You can keep up to 200 alerts, of which up to 20 indicator alerts and 20 analyst alerts.
- When an alert fires, Retis MAS Manager shows a desktop notification and Retis Terminal's **Notifications** bell lists it. The **Fired** tab keeps the history. **Test notification** shows what a notice looks like.
- Prices come from a source on this computer, such as Local yfinance.
- Alerts on a phone are not offered yet.

If Local Alerts isn't running, the chart says so and offers to look for it again.
