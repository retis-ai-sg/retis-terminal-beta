# Strategy Monitor basics

Build a strategy, watch its signals, backtest it and practise with paper trades. **Paper trading only: no real orders.**

For how each strategy template works, its parameters and worked backtests, and the full pairs trading settings, see the [Strategy Monitor handbook (PDF in Chinese, 2026-12-10)](https://github.com/retis-ai-sg/retis-terminal-beta/releases/download/v0.2.0-beta/Retis-Terminal-strategy-monitor-handbook.zh-TW.pdf).

**Pairs trading** watches two stocks that usually move together, such as TSMC (2330.TW) and UMC (2303.TW). When their spread is unusually small (a low **z-score**) the strategy enters; when it returns to normal it exits. **Entry/Exit z-score** set those levels, and the **Calculation period** is how many recent prices the average uses.

- **New strategy:** pick a template, two stocks and a price source, then **Create**. The price source is usually [Local yfinance](local-yfinance.md), which runs on your computer (free); with a Fugle key you can pick Fugle instead, which also covers index and stock futures such as TAIFEX contracts (a stock-versus-futures pair defaults the price field to close; keep it; [Fugle MarketData API plans](https://developer.fugle.tw/docs/pricing/?utm_source=attas&utm_medium=docs&utm_campaign=attas_pricing&utm_content=strategy_monitor_en), partner link).
- **Refresh:** latest prices and signals (free).
- **Backtest:** replay past prices; start with six months or less.
- **Delete:** pick a strategy you no longer need in the strategy list and choose **Delete strategy**; for a saved backtest, pick it in the Backtest tab and choose **Delete saved backtest** next to **Download report**. Both ask first and can't be undone. Each Strategy Monitor keeps about 40 to 50 strategies with their backtests, and up to 20 saved backtests per strategy; a note appears when it's nearly full.
- **Start (paper trading):** updates automatically, 10 points a step, about every 2 minutes by default (about 300 points an hour). **Stop** when you aren't watching (free).
- **Run state:** **Starting…** while the first step reads price history, which can take a while; **Stop** works meanwhile. **Running**, **Paused** (the Terminal paused the run after failed steps, or because the window signed out), **Scheduled · not started** (a start that never finished; **Stop** ends it), **Stopping…** and **Stopped**.
- **From Strategy Builder:** a strategy sent from the [Strategy Builder](strategy-builder.md) appears within about 15 seconds, stopped, with the note **Added {name} from a Strategy Builder.** It stays connected to the Builder until you disconnect it there.
- **Backtest chart:** the result stacks its panels (total, realized and unrealized P&L, return and any lines you add) on one time axis. Zoom, draw, **Reset view** and **Log scale** work as on other charts.
- Results are marked **Simulation only, not investment advice**.

**Price source.** Price history comes from Local yfinance on your computer, or from a source you added your own key for. With neither, Strategy Monitor says: pair a computer running Retis MAS Manager with Local yfinance in **Terminal settings → Connections**, or add your own Fugle key in **Terminal settings → Data sources**; if this computer runs Retis MAS Manager, start or install Local yfinance there. If a strategy's price source on this computer isn't running, it says so: start it in Retis MAS Manager, or add your own key for a price-history source, then try again.

More help is behind **How to use** in Strategy Monitor. This is for learning and research, not investment advice.

## Partner notes

- Futures history needs the Developer or Advanced plan of the Fugle MarketData API; Fugle's free plan has no futures history candles. Futures and options history on the Developer plan is a trial until 2026/12/31 and is marked BETA in Fugle's documentation.
- Fugle links marked "partner link" are promotional links from the Retis–Fugle partnership and carry a source tag; Retis Terminal does not need a Fugle account.
- Retis Terminal is developed and operated by Retis AI; Fugle only provides the market data API and is not responsible for Retis Terminal's content or features.
