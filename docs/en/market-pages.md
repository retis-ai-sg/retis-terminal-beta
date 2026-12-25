# Stock page, Taiwan Market Watch and Market Desk

Pages for Taiwan market data. Open any of them from **New Data Browser**: type its name in **Search Phemas**, choose it, then **Open**. To open a stock straight away, search for it with **⌘K** and choose **Open in → Stock page** ([Search](workspace.md#search-k)).

They show market data only. None of them places, changes or sends an order.

## Stock page

One page for one Taiwan stock. Under **Settings**, type one code in **Stock**, such as `2330.TW` (listed) or `6488.TWO` (OTC), then **Apply**. The page also follows its link group: a stock chosen in another linked page opens here, and the stock you choose here goes to the linked pages. Taiwan Semiconductor Watch sends its chosen stock the same way.

| Panel | What it shows |
| --- | --- |
| Candles | The price chart, with MA5, MA20 and MA60 and a Volume panel |
| Quote | The latest quote, marked closed, live or stale |
| Company | Company data |
| Monthly revenue | Monthly revenue |
| EPS | The last 8 periods |
| Margin | Margin balances |
| Institutional net (shares) | Foreign investors, investment trusts and dealers, last 10 days |
| Dividends | Dividends |
| Announcements | The 20 most recent material announcements |
| ESG | Sustainability figures |
| News | The 20 most recent news items |

**Where the data comes from**

- Quotes, company data, revenue, EPS, margin, dividends, announcements and ESG come from TWSE and TPEx open data, with no key.
- Price history comes from a source on your side: [Local yfinance](local-yfinance.md), or your own Fugle or FinMind key.
- Institutional figures come from TPEx for OTC listings, or from Fugle with your own key (Developer plan or above).
- News comes from a news source you have, such as Local RSS or Local yfinance.
- Each panel has a **Source** menu. **Automatic** picks for you.

### The chart

Across the top of the chart (on a narrow chart, some of these are under **More**):

- **Timeframe**, **Range** and **Chart type** (**Candles** or **Heikin-Ashi**) are dropdowns. Only the bar sizes and ranges the source can give are listed. Indicators stay on the real prices with Heikin-Ashi.
- **ƒx Indicators:** up to 8 indicators, each **On the prices** or **In its own panel**. Filters: **All**, **On this chart**, **Pairs** and **Chips**.
- **⇄ Compare:** up to 4 more codes, as **Percent** or **Indexed to 100**.
- **⊞ Layout:** after Compare, show 1, 2 or 4 charts side by side with linked crosshairs.
- **📅 Events:** marks ex-dividend dates, EPS and monthly revenue on the price panel.
- **± Position:** plan a trade with **Side** (Long or Short), **Entry**, **Stop**, **Target** and **Quantity**. It draws risk and reward. Nothing places an order.
- **⏰ Alert:** set a price alert that [Local Alerts & Briefings](local-components.md#local-alerts--briefings) on your computer watches.
- **★ Indicator sets:** save the chart's indicators as a set under a name, and use it on another chart. Sets are kept in Local AssetStorage on your computer.

Drawing tools sit beside the chart: **Trend line**, **Ray**, **Horizontal line**, **Vertical line**, **Parallel channel**, **Rectangle**, **Fibonacci retracement**, **Measure** and **Text**, with colour, line style and width, **Magnet**, **Undo**, **Redo** and **Delete drawing**. A chart holds up to 100 drawings. On a narrow chart they fold behind **✎ Drawing tools**; on a narrower one, buttons such as Compare, Sets and Events fold in with them, behind **⋯ More**.

- **⏮ Bar replay:** replays the chart bar by bar with **Play**, **Pause**, **Next bar** and **Replay speed** (1×, 3×, 10×). **Stop replay** ends it.
- **⟲ Reset view** and **log** (log scale).
- Click the chart and type a code, then **Enter**, to switch stock.

Drawings and chart choices stay until the page closes.

**Points:** the chart itself is free, and the page is free with keyless sources. A source that charges points says so before it is used. Each panel spends at most 30 points.

## Taiwan Market Watch

The day's Taiwan market on one page. It has no settings.

| Panel | What it shows |
| --- | --- |
| TAIEX, TPEx index | Index level and change |
| TWSE breadth, TPEx breadth | Advancers, decliners and unchanged among the 500 most traded stocks |
| Top gainers, top losers | Top 10 common stocks, for TWSE and TPEx |
| Turnover leaders | Top 10 by turnover, ETFs included, for TWSE and TPEx |
| TWSE sector indices | 32 industry indices, best day first |
| Market news | The 30 most recent items |

Market figures come from TWSE and TPEx open data, with no key. News comes from your news source, such as Local RSS. It is free with these sources.

## Market Desk

Four pages of market data: **Market Desk · Equity**, **Market Desk · Warrants**, **Market Desk · FX** and **Market Desk · Bonds**. Fill in the form at the top, then **Load**. They cost no points. The notes these pages show are in English.

| Page | Form | Shows | Data |
| --- | --- | --- | --- |
| Equity | **Ticker** (2330.TW) | Order book (5 levels), time and sales, liquidity (volume against its 20-session average, VWAP from 1-minute bars), margin trading | Order book and trades need your own Fugle key. Price history from Fugle, Local yfinance or FinMind. Margin from TWSE and TPEx. Block trades are not shown |
| Warrants | **Underlying** (6510.TWO) | TPEx warrants on that stock: issuer, terms, the day's prices, moneyness, premium and simple gearing. Filters: All, Calls, Puts, Traded today | TPEx open data, no key. Up to 600 warrants. Warrants listed on TWSE are not covered |
| FX | **Days** (1 to 180), **Notional (USD)** | Spot rates, a 10-day heatmap of daily changes, TWD cross rates, USD/TWD forwards (10 to 180 days) and a forward calculator | TAIFEX and Central Bank reference rates, no key. The calculator is arithmetic only |
| Bonds | **Yield (%)** (0 uses each bond's own), **Face amount** | Yield curves, spreads and a bond list | Central Bank interbank rates and government yields, and TPEx government bonds (terms only, no prices). **Value** on a bond works out its price; it needs [Local QuantLib](local-components.md#local-quantlib) on your computer. US Treasury data isn't offered on this site yet; the page says so |

Drag the border between two panels to resize them (**Drag to resize**), or use the arrow keys on it; the page keeps the sizes. To choose where a kind of data comes from, use **▣ Phema content → Default sources** ([Phema content and default sources](workspace.md#phema-content-and-default-sources)).
