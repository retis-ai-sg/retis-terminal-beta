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
| [Local QuantLib](#local-quantlib) | Works out bond and option prices on this computer | none |
| [Local Alerts & Briefings](#local-alerts--briefings) | Watches prices, calculations and your analysts' sentiment and tags, tells you when your conditions are met, and sends you briefings at set times | **Local Alerts & Briefings** |
| [Local Graph](#local-graph) | Opens graph files and graphs you keep, to explore their nodes and links | **Graph View** |
| [Local Voice](#local-voice) | Turns a question you speak in a Forum room into text | none |
| [Local Trader](#local-trader) | Keeps your Traders, their profiles and strategies | **Trader View** |
| [Local Virtual Venue](#local-virtual-venue) | A virtual venue where your paper orders rest and fill | none |

All of them run on Macs with Apple silicon and on Windows. On a Mac with an Intel chip, Retis MAS Manager shows **Not offered for this computer**.

**Open a component's page:** in **New Data Browser**, search for the page's name (for example `RSS`) and pick the one marked **Local**. A component's own page opens without waiting for the site.

**See which ones your Terminal found:** **Terminal settings → Connections → This device** lists each running component as **Running**. A component that is slow to answer once stays listed; it leaves the list only when it misses twice in a row or stops.

## Retis MAS Manager

In **New Data Browser**, type `MAS` in **Search Phemas**, pick **Retis MAS Manager** (marked **Local**), then choose **Open Retis MAS Manager**.

The top bar names this computer and has **Check for updates**, **Refresh** (the round arrow) and the **⋯** (**More**) menu, which holds **Set name**, **Problem report** and **How to use**. The footer shows the parts list and the free disk space. Under the bar are the **Components**, **Local devices** and **Share through Plaza** tabs, each with an ⓘ that explains it. The **Components** tab lists every component with its state; choose one in the list and its detail opens on the right:

| State | Meaning |
| --- | --- |
| **Not installed** | Choose **Install**. Local yfinance and Local OpenStreetMap show their terms first. |
| **Installing**, **Starting**, **Restarting** | Wait a moment. |
| **Running** | Ready to use. |
| **Stopped** | Choose **Start**. |
| **Needs data** | It needs a download it offers before it is ready; its detail says what. |
| **Needs its server** | Local LLM found no model server running on this computer. See [Local Chat](local-chat.md). |
| **Unhealthy** | It started but isn't answering. **Restart** it, or send a **Problem report**. |
| **Waiting** | It starts when you open Retis Terminal. |

The chosen component's detail also has:

- **Update**, when a newer version is ready, and **Roll back**, to go back to the version before. Roll back asks first.
- **Settings** (the gear): the component's own settings. **Save and restart** applies them at once. A folder is chosen with **Choose…**, which opens a folder browser; it can't be typed.
- **Logs**: what the component did recently.
- **Remove**: uninstalls it. Its data stays unless you untick **Keep data**.
- **Licences**: the licences of what its Install downloads.

**⋯** → **Problem report** saves a file on this computer and shows where on its own line under the top bar. Attach it to your report; it has no passwords or keys. See [Report a problem](report-a-problem.md).

### Use your components from a phone or tablet

You can pair a phone, tablet or another computer on the same network with this computer, and use its components from there (for example Local Chat).

1. In Retis MAS Manager, open **Local devices** and switch on **Share with paired devices**.
2. On the other device, open Retis Terminal's **Terminal settings → Connections**, find this computer under **Local computers** and choose **Pair**. Give that device a name.
3. Check that both screens show the same **Code**, then choose **Approve** in Retis MAS Manager (or **Deny**).
4. In **Share through Plaza**, switch on **Share** for each component the paired devices may use.

A paired device uses all of each shared component. Starting, stopping, logs, settings and installs stay on this computer. **Revoke** removes a paired device.

Roles for paired devices, post-quantum device keys and a component's own connection level are [Retis Enterprise features](enterprise.md), which are not open source and not in this version.

## Local AssetStorage

Local AssetStorage keeps your own things on this computer: Strategy Builder strategies, chart indicator sets, notes on news, Analyst Sentiment records and Local Chat's document library. Notes and Analyst Sentiment records need it; strategies and indicator sets can also be kept in this site's AssetStorage.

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

**News Monitor** finds news across your feeds. Fill in **Stock**, **Topic**, **Source**, words and the time span. With a topic or words chosen, **Alert on this** adds a tag alert in [Local Alerts & Briefings](#local-alerts--briefings).

## Local Analyst

Local Analyst tags and scores recent news with the analysts you choose. Its page is **Analyst Sentiment**.

- **Named lists:** lists of stocks or tags to score, such as all Taiwan stocks, currencies or Taiwan industries.
- **Rules:** **Tagging** tags each new news item, **Sentiment** scores a tag's news per period, and **Stock** scores each listed stock a news item names. Choose the analyst and news source for each rule.
- **Run now** runs a rule once. **Run automatically** runs it on a schedule, as one of your Terminal's scheduled runs.
- The records are kept in Local AssetStorage.

Analysts are Personas: the site's own are free, up to 30 calls a day with each one; another account's costs its points; and one on this computer is free. Strategy Monitor's sentiment templates and RSS Viewer's tags can use Local Analyst's results.

## Local Calculator

Local Calculator runs calculations on this computer, over the data your Terminal sends it. It fetches no data and keeps no results. It has no page of its own; **Terminal settings → Connections** lists it under **This device**. Its only setting is its **Name**.

## Local QuantLib

Local QuantLib works out what a bond or an option is worth, from the figures your Terminal sends it. It fetches no data, keeps no results and costs no points. It has no page of its own; **Terminal settings → Connections** lists it under **This device**. Its only setting is its **Name**.

**Value a bond:** open [**Market Desk · Bonds**](market-pages.md#market-desk), choose a bond in the list, then **Value**. You get its price, accrued interest, duration, convexity and DV01, which is how much the value moves when the yield moves by 0.01%. **Yield used** says where the yield came from. When it says **Its market's curve (a model price)**, the price is worked out, not quoted by anyone.

## Local Alerts & Briefings

Local Alerts & Briefings watches prices, calculations and your analysts' sentiment and tags on this computer, even while Retis Terminal is closed, and tells you when a condition is met. It also sends you [briefings](briefings.md) at times you set.

**Add a price alert** on its page: choose **New alert** at the top of the list, fill in **Symbol**, leave **Condition** on **Prices and indicators**, write each condition as a row, choose **Repeat**, then **Add alert**. You can also add one from a chart's **⏰ Alert** on the [Stock page](market-pages.md#the-chart).

A condition is a row: left, comparison, right.

| Part | What you can choose |
| --- | --- |
| Left and right | **Price**, **Change %**, **Volume**, or a calculation on daily bars: moving averages, RSI, MACD, KD, Bollinger bands, ATR, ADX and more, with its settings beside it. The right side may also be a number |
| Comparison | **Crosses above**, **Crosses below** and **Crosses** fire when the left side moves through the right. **>**, **≥**, **<**, **≤** fire while that holds, and **=** within the **Margin** you give |
| **Add condition** | Another row, up to 5. **Match** says whether all of them must hold, or any one |

So "the 5-day average crosses above the 20-day average, and the volume is above 10,000,000" is one alert with two rows. Calculations need this computer linked to a Plaza. An alert on a line comes from a chart: it fires when the price crosses the line.

While no new price comes, an alert can't fire. Its state then says **No new prices**, and the page says why.

**Analyst alerts** read what [Local Analyst](#local-analyst) keeps on this computer, every 3 minutes:

- **Sentiment at or above** and **Sentiment at or below** fire when a stock's average sentiment over the **Window** (1 hour to 7 days), from -100 to +100, reaches the **Value**.
- **Analyst tag or words** fires when an analyst tags a new story with the **Tag**, or a story an analyst tagged has the **Words** in its headline or summary, for the **Symbol** if you give one. **Alert on this** in **News Monitor** fills one in for you.

- You can keep up to 200 alerts, of which up to 20 with calculations and 20 analyst alerts.
- When an alert fires, Retis MAS Manager shows a desktop notification and Retis Terminal's **Notifications** bell lists it. The **Fired** tab keeps the history. **Test notification** shows what a notice looks like.
- Prices come from a source on this computer, such as Local yfinance. For real-time prices, open Retis MAS Manager → **Local Alerts & Briefings** → **Settings**, type your own **Data-provider key** and choose, in **Key's source**, the source it is for: one on this computer, or one a site this computer is linked to lists. The symbols that source streams then come from it; the key goes only to that source's vendor. Each alert's **Source** picks where its prices come from: **Automatic**, the key's source, or a source on this computer.
- **Results may leave this computer**, beside the key, is off at first. Off, what other components here make from the prices read with your key, such as [paper fills](paper-trading.md), stays on this computer unless the source allows more. Turn it on only if your contract with the vendor lets those results leave.
- Alerts on a phone are not offered yet: **Paired phone** in **Send to** shows **Not linked**.

If Local Alerts & Briefings isn't running, the chart says so and offers to look for it again.

### Send an alert to your email

A firing always shows on this computer unless you turn that off. It can also go to your email:

1. Link the address in [Retis Notify](notify.md#link-your-email) first. This computer must be linked to the same site in Retis MAS Manager.
2. In the alert's form, tick the address under **Send to**. For an alert you already have, choose it, then **Change**.
3. **Off this computer** sets how much the message says: **Full text**, **What fired, no values**, or **Content-free**, which only says "open Retis".

![A new alert: its condition, Send to with an email address ticked, and Off this computer](../images/local-alerts-send-to.webp)

The price source's own terms may allow less than you chose. The message passes through Retis's servers and your email service's. Each firing in **Fired** says whether it was shown and sent.


### Briefings

A briefing is a message at set times that sums up your analysts' sentiment on the stocks you name. Write what you want in plain words, such as "Every trading day at 08:30, sentiment on 2330 and 2454". See [Briefings](briefings.md).

## Local Graph

Local Graph opens graphs on this computer in **Graph View**. Install and start it in Retis MAS Manager; **Graph View** shows in **New Data Browser** once it runs.

- **Open file** opens a Neo4j JSON or Cypher result, GraphML, GEXF, GML, DOT, CSV or d3 JSON file of up to 10 MB; **Add file** merges another file into the open graph, and **Stored graphs** opens one kept in your AssetStorage. **Samples** draws an example.
- Drag nodes, expand a node to see its neighbours, and choose one to read its properties. The find box finds nodes by name.
- A graph with more nodes than the page's limit (its **Settings**) draws the first ones; find or expand nodes to see the rest.
- Files stay on your computer, and Local Graph keeps nothing.

## Local Voice

Local Voice turns a question you speak in a Forum voice room into text on this computer, so you can [ask a Persona by voice](forum.md#voice-rooms-and-video) in Retis Terminal. It keeps no audio and no text.

- Install it in Retis MAS Manager, then click **Download data** to fetch the Whisper speech model. In its **Settings**, **Model** is **Small** (about 480 MB, better at Chinese; the default) or **Base** (about 145 MB, faster), and **Language** is the one you speak: **Automatic**, **Chinese (Taiwan)** or **English**. After changing the model, click **Download data** again.
- A question can be up to 30 seconds. Check the text it heard, then **Send**.
- It runs on the computer's processor. The first question after it starts takes longer while the model loads; later ones take about a second.
- Install downloads faster-whisper and the libraries it needs. One of them, PyAV, includes FFmpeg, x264 and x265, which are under the GNU General Public License; the component's third-party notices list them.

## Local Trader

Local Trader keeps the Traders you make on this computer: their profile, style, Strategy Producer and strategies. You edit them in **Trader View**: choose **New Trader**, then **On this computer** and **Create**. A Trader runs its strategies through your Terminal, and its orders go to the Order Processor you choose. See [Paper trading on tw-001](paper-trading.md). Its only setting is its **Name**.

## Local Virtual Venue

Local Virtual Venue is a virtual venue on this computer. Paper orders rest here and fill against quotes from a source on this computer, with Taiwan's trading rules, fees and tax. Every fill is a signed virtual ticket that names its source and says whether its quote was live or delayed. It has no page of its own; you set it up in Retis MAS Manager → **Local Virtual Venue** → **Settings**:

| Setting | What it does |
| --- | --- |
| **Quote source**, **Order book source** | Where its quotes and order book come from: **First one running**, or a source streaming here now. An Order Processor that isn't on this computer, such as the one on tw-001, gets fills only from a source whose terms let results leave |
| **Oldest quote (seconds)** | Nothing fills on a quote older than this; 30 at first. 0 takes any age |
| **Taiwan market rules** | On at first: Taiwan listings fill only 09:00–13:30 on trading days, at their tick sizes, within ±10%, and odd lots are limit orders only |
| Fees and taxes | **Fee rate**, **Fee discount**, **Minimum fee (NT$)** and the transaction taxes each fill pays |

An Order Processor on a site reaches it through Plaza once you share it there: **Share through Plaza** → **Local Virtual Venue** → **Share on Plaza**, then let that Order Processor in under **Agents on Plaza**. See [Paper trading on tw-001](paper-trading.md#4-link-its-agents).
