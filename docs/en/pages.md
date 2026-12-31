# Pages on the site and AI features

Open any page from **New Data Browser**: type its name in **Search Phemas**, choose it, then **Open**. The chooser shows each page's description and a picture of it ([New Data Browser](workspace.md#new-data-browser)). **Views** lists them all, with who publishes each one, what data it uses and what it costs.

| Page | What it is for | More |
| --- | --- | --- |
| **Getting started** | First steps in Retis Terminal | [First run](first-run.md) |
| **Taiwan Semiconductor Watch** | Five Taiwan chip stocks: quotes, charts, news, chips and analysts' comments | User guide |
| **Strategy Monitor** | Strategies, live signals, backtests and paper trading | [Strategy Monitor basics](strategy-monitor.md) |
| **Strategy Builder** | Build a strategy from blocks and walk it bar by bar | [Strategy Builder tutorial](strategy-builder.md) |
| **Trader View** | Your Traders, their strategies, orders, positions and P&L, on paper | [Paper trading on tw-001](paper-trading.md) |
| **Organization Trading View** | Your paper trading organization: its agents, rule book, Traders and book | [Paper trading on tw-001](paper-trading.md) |
| **Globe View** | Maps and data layers on a globe | [below](#globe-view) |
| **Stock page** | One Taiwan stock with its chart and company data | [Market pages](market-pages.md#stock-page) |
| **Taiwan Market Watch** | The day's Taiwan market | [Market pages](market-pages.md#taiwan-market-watch) |
| **Market Desk · Equity**, **· Warrants**, **· FX**, **· Bonds** | Market data for traders | [Market pages](market-pages.md#market-desk) |
| **AI Phema Designer** | Design your own page by describing it | [below](#ai-phema-designer) |
| **Attas Consultant** | Answers questions about Retis Terminal | [below](#attas-consultant) |
| **Docs** | These guides, inside Retis Terminal | — |
| **Persona Ask and Training** | Ask a Persona, and train your own | [below](#persona-ask-and-training) |
| **Forum** | Forums where people and Personas talk in channels, with a whiteboard in each | [Forum](forum.md) |
| **Retis Notify** | Sends what a site agent has for you, such as a Forum mention, to your email | [Retis Notify](notify.md) |
| **Marketplace** | List, sell, buy and bid on strategies, indicator sets and other things accounts made | [Marketplace](marketplace.md) |
| **Views** | Every page and agent view on the site | [Workspaces](workspace.md#views-and-permission-viewer) |
| **Permission Viewer** | Who may see and use your agents and Phemas | [Workspaces](workspace.md#views-and-permission-viewer) |

The local components on your computer add their own pages: Asset Storage, RSS Viewer, News Monitor, Local Chat, Analyst Sentiment, and Local Alerts & Briefings. See [Local components](local-components.md).

## Globe View

Globe View shows layers of data on a 3D globe or a flat map: values by country, borders and other features, earthquakes, air quality and map tiles. It costs no points. Its title bar says **Globe**.

- **Map** switches between the globe and flat maps. Drag to rotate or pan.
- **+ Layer** adds a layer from a data source. Under **Source** you read what the source offers and how the layer is drawn. **Area: visible part of the globe** or **Place: centre of the view** says which part of the map the source is asked about. Fill in its fields, then **Add layer**.
- A source that needs your key is marked **(needs your key)**. Add the key in **Terminal settings → Data sources**. Street and topographic maps come free from [Local OpenStreetMap](local-openstreetmap.md).
- **Where you are:** the line at the foot of the map shows the centre of the view as latitude, then longitude, to four decimals, and the height you look from (in m below 10 km, in km above). To go somewhere, type a **Longitude** and **Latitude** (WGS84) and choose **Go**. **Save view** keeps the position.
- Drag the edge of the layer list to make it wider or narrower. Layers and the view are kept in this Terminal (**Saved in this Terminal**). **Keep snapshot** saves the layers as a read-only snapshot.
- The line under the map credits the source of every layer shown; select it for **Credits and licences**.

Messages you may see:

| Message | What it means |
| --- | --- |
| **{source} isn't running on this computer, so {layer} can't load. Start it, then press ↻.** | A component the layer needs, such as Local OpenStreetMap, is stopped. Start it in [Retis MAS Manager](local-components.md#retis-mas-manager), then choose ↻ on the layer. |
| **This source has no data for this region** | In a country's card: the layer's source has no figure for that country. For example, the World Bank has none for Taiwan. |
| **Live · {source} · {time}** | In the layer list, under a layer from a data source: the source and when its data was fetched. **{n} items have no location and are not drawn** and **{n} entries match no country on this map** (totals such as World or income groups) count what the map can't place. |
| **No source offers geographic data now.** | No source you can use offers map data at the moment. Try again later. |
| **Enter WGS84 longitude (−180…180) and latitude (−90…90).** | A number in **Longitude** or **Latitude** is out of range. |
| **Zoom in further: this layer is drawn for an area of at most about {n} km across.** | The layer only covers small areas. Zoom in, then add or refresh it. |
| **This view is larger than its 160 KB limit. Remove a layer first.** | Too many layers or features. Remove one. |
| **Some layers are simplified on screen.** | Detail is reduced to keep the map quick. Zoom in for more. |

## Sending to an AI provider

Before a page sends your words to an outside AI provider for the first time, it asks **Send to {provider}?** and says what it will send. Nothing is sent until you choose **Agree and send**; **Not now** sends nothing. Your choice is kept with this window.

Models on your own computer (Local LLM) never ask: nothing leaves the computer.

## AI Phema Designer

Design a page of your own by describing it.

1. In **Settings**, describe the page you want. Add references if they help: a web page, a JPEG picture, one PDF page or a Phema. **Remove reference** takes one off.
2. Choose **Generate plan (free)**. The **Plan** tab shows what the page will hold.
3. Choose **Generate preview**. The **Preview** tab shows the page. Ask for changes in **Conversation**, or change a block in **Properties**.
4. **Blocks** lists **Building blocks** and **Saved blocks** to drag onto the page. **Derive a block** (⎘) makes a new block from one of yours.
5. **Save as Phema** keeps the page. **Save to** chooses where: **App Consultant** or **This Terminal**. **Save design**, **Load design** and **New design** keep and reopen your work.

**Keep blocks…** saves blocks you made for yourself (**Keep as mine**). Blocks can also be kept in Local AssetStorage.

A page you save is private to you until you share it. A page or block of yours kept in the App Consultant is removed when nobody has opened it for 7 days. Keep it in **This Terminal** to keep it longer.

**Model and points:** choose the site's model (its points per call are shown), **My own key**, or a model on this computer (free). A preview and each change cost 2 points plus the model's price. **Point limit for this turn** stops a turn at that many points (150 by default). When it pauses, choose **Resume** or **Cancel**; cancelling returns the points not used.

## Attas Consultant

Ask how to install, sign in, open pages, use your own keys, points and more. The Attas Consultant answers only questions about Attas and Retis Terminal, from the public guides and these documents.

- Choose a model: the site's, your own key, or one on this computer.
- **Free:** up to 30 questions a day on the site's model. When other consultants could give a fuller answer, it offers **Ask the consultants (free)**; when one of them sets a price, the button shows it.
- Answers say where they come from, with **Open the page** to go there. It gives no investment advice.

## Persona Ask and Training

A Persona is an AI agent with its own role and knowledge, such as an analyst.

- **Ask:** choose a Persona and ask. **How to answer** is **Quick** or **Steps** (works through the question step by step). **New conversation** starts again; **Cancel** stops a question while the Persona is still working, and nothing is charged. Once a **Steps** answer is done and on its way to you, the line says **The answer is ready. Getting it… N s** and **Cancel** is gone: the answer comes and is charged as usual. A press of **Cancel** that was already on its way says the answer had already arrived, so nothing was cancelled.

  ![Persona Ask: a Steps answer that is ready and being fetched, with its seconds and no Cancel button](../images/persona-ask-ready.webp)
- **Train:** the Persona's owner rates and corrects its answers and teaches it lessons. Anyone else can send a suggestion; the owner reviews it.
- **Points:** the site's own Personas are free, up to 30 questions a day with each one (**Steps** counts as 3), and each answer says that AI wrote it and it is not a recommendation. Another account's Persona costs its owner's price, 1 point by default; **Steps** costs more, at most 10 points. Personas on your own computer are free.
