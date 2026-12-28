# Strategy Monitor basics

Build a strategy, watch its signals, backtest it and practise with paper trades. **Paper trading only: no real orders.**

For how each strategy template works, its parameters and worked backtests, and the full pairs trading settings, see the [Strategy Monitor handbook (PDF in Chinese)](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest/download/Retis-Terminal-strategy-monitor-handbook.zh-TW.pdf).

## What is pairs trading?

It watches two stocks that usually move together, such as TSMC (2330.TW) and UMC (2303.TW). Their spread sometimes widens and comes back. The strategy buys the spread when it is much smaller than usual, and exits when it returns to normal.

- **Primary stock, Reference stock:** the two stocks to compare.
- **Z-score:** how many standard deviations the spread is from its recent average. The lower the number, the more unusually small the spread.
- **Entry z-score / Exit z-score:** below the entry value is an entry signal, above the exit value is an exit signal.
- **Calculation period:** how many recent prices the average and standard deviation use.

## What you can do

- **New strategy:** pick a template, two stocks and a price source, then **Create**. The price source is usually [Local yfinance](local-yfinance.md), which runs on your computer (free); with a Fugle key you can pick Fugle instead, which also covers index and stock futures such as TAIFEX contracts (a stock-versus-futures pair defaults the price field to close; keep it; [Fugle MarketData API plans](https://developer.fugle.tw/docs/pricing/?utm_source=attas&utm_medium=docs&utm_campaign=attas_pricing&utm_content=strategy_monitor_en), partner link).
- **Refresh:** latest prices and signals (free).
- **Backtest:** replay past prices. Give a pair with the default settings at least a year: its first signal needs 139 days of prices ([Known limits](known-limits.md)).
- **Delete:** pick a strategy you no longer need in the strategy list and choose **Delete strategy**; for a saved backtest, pick it in the Backtest tab and choose **Delete saved backtest** next to **Download report**. Both ask first and can't be undone. Each Strategy Monitor keeps about 40 to 50 strategies with their backtests, and up to 20 saved backtests per strategy; a note appears when it's nearly full.
- **Start (paper trading):** updates automatically, 1 point a step, about every 2 minutes by default (about 30 points an hour). **Stop** when you aren't watching (free).
- **Paper orders:** while the ticker is stopped, choose **Manual orders** or **Automatic orders** beside **Paper orders**. Manual orders wait for you. Automatic orders are placed and squared as the In and Out signals fire.
- **Exits:** a strategy built with an [Exits block](strategy-builder.md#exits) also checks its stop loss, take profit and other exits on its paper positions here.
- **Send signals to…**, beside **Start**, sends this strategy's entry and exit signals, and its automatic paper fills, while it runs in this Terminal. Choose **This computer**, or an email address you linked in [Retis Notify](notify.md). **Off this computer** sets how much an email says: **Full text**, **What happened, no values**, or **Only “open Retis”**.
- **Run state:** **Starting…** while the first step reads price history, which can take a while; **Stop** works meanwhile. **Running**, **Paused** (the Terminal paused the run after three failed updates in a row, or because the window signed out; the page says why), **Scheduled · not started** (a start that never finished; **Stop** ends it), **Stopping…** and **Stopped**.
- **From Strategy Builder:** a strategy sent from the [Strategy Builder](strategy-builder.md) appears within about 15 seconds, stopped, with the note **Added {name} from a Strategy Builder.** It stays connected to the Builder until you disconnect it there.
- **Backtest chart:** the result stacks its panels (total, realized and unrealized P&L, return and any lines you add) on one time axis. Zoom, draw, **Reset view** and **Log scale** work as on other charts.
- Results are marked **Simulation only, not investment advice**.

## Price source

Price history comes from Local yfinance on your computer, or from a source you added your own key for. With neither, Strategy Monitor says: pair a computer running Retis MAS Manager with Local yfinance in **Terminal settings → Connections**, or add your own Fugle key in **Terminal settings → Data sources**; if this computer runs Retis MAS Manager, start or install Local yfinance there. If a strategy's price source on this computer isn't running, it says so: start it in Retis MAS Manager, or add your own key for a price-history source, then try again.

More help is behind **How to use** in Strategy Monitor. This is for learning and research, not investment advice.

## Partner notes

- Futures history needs the Developer or Advanced plan of the Fugle MarketData API; Fugle's free plan has no futures history candles. Futures and options history on the Developer plan is a trial until 2026/12/31 and is marked BETA in Fugle's documentation.
- Fugle links marked "partner link" are promotional links from the Retis–Fugle partnership and carry a source tag; Retis Terminal does not need a Fugle account.
- Retis Terminal is developed and operated by Retis AI; Fugle only provides the market data API and is not responsible for Retis Terminal's content or features.
