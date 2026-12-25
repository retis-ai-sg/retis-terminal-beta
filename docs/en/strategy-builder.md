# Build your first strategy with Strategy Builder

Strategy Builder is a Phema you can open in Retis Terminal. Its blocks describe where data comes from, how to calculate a signal, and when to enter or exit a position. In this tutorial, you’ll build a moving-average crossover for Taiwan Semiconductor (`2330.TW`), inspect it one bar at a time, and send it to Strategy Monitor for a backtest.

## 1. Open Strategy Builder

1. Open Retis Terminal and sign in to Plaza. If this is your first time, see [First run](first-run.md).
2. In the sidebar, choose **New Data Browser**, search for **Strategy Builder**, select it, and choose **Open**. If you see **Approval required**, open the Phema’s permissions and review them before approving.
3. Find **Blocks** on the left, the **Canvas** in the middle, and the **Inspector** on the right. Select a block on the canvas to see and edit its settings in the Inspector.

If Strategy Builder is missing, check that your Terminal is signed in and that you have the [latest beta](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest). Plaza and the App Consultant determine which Phemas appear in the catalog, so availability can vary by site.

## 2. Start with a template and check it

1. Choose **New… → Templates → Moving-average crossover**. Give the draft a name, such as `TSMC EMA crossover`.
2. Follow the wires from **Start** through **Data source**, the moving averages and crossover conditions, and on to **Position** and **End**. The template compares a fast 20-period exponential moving average (EMA) with a slow 50-period EMA. The rule enters a long position when the fast EMA crosses above the slow EMA, and exits when it crosses back below.
3. Select **Data source**. The Inspector shows the data model, available sources, and endpoint. Choose **Reload sources** if the list needs refreshing.
4. Choose **Check**. **Checked ✓** means the strategy can be built. If a block is missing an input, select it and inspect its connections, then check again. Checking is free.

A **block** reads data, calculates a value, tests a condition, or sets a position. A **wire** carries an output into another block’s input. Drag from a right-hand output to a matching left-hand input when connecting blocks. A **bar** is one price observation at the interval you choose, such as one trading day.

```mermaid
flowchart LR
    Start --> Data["Data source"]
    Data --> Fast["Fast EMA"]
    Data --> Slow["Slow EMA"]
    Fast --> Cross["Crossover conditions"]
    Slow --> Cross
    Cross --> Position
    Position --> End
```

To practice editing, select the fast EMA block, change its period to 10 in the **Inspector**, and choose **Check** again. This changes how quickly the fast EMA responds to price movements.

## 3. Follow the strategy one bar at a time

1. Open **Walk**. Under **Start**, enter `2330.TW` as the **Ticker** and select **History**. Choose daily bars and select **From – to** under **Period**. Use roughly six months of recent data so both averages have time to warm up.
2. Under **Data for each input**, choose an available source for price history. If needed, install [Local yfinance](local-yfinance.md) in Retis MAS Manager, then return to the Builder and reload sources.
3. Check the points shown on the **Walk** button before running: a history walk costs what a backtest does. When it finishes, use **Next step** to follow the closing price, the two averages, the crossover conditions, and the resulting position. The record under the canvas shows the values bar by bar. You can step through or replay the completed run for free.
4. Choose **Save record** to keep this run in the Terminal and find it again under **Records**.

**Warm-up** is the history a calculation needs before it can give a usable value. If no crossover happens in your chosen period, the strategy can remain flat. Look at the crossover values in the record to see what happened.

## 4. Save it and open it in Strategy Monitor

1. Choose **Save as…** and, under **Keep it in**, choose **Local AssetStorage** (on your computer; install it in [Retis MAS Manager](local-components.md#local-assetstorage) first if it isn't there). Until you save it, a draft is kept in this window only. **Open…** finds it again; it also opens strategies from this window, the Strategy Producer, the Calculator, a Strategy Monitor or a template. **Save record** keeps one run’s values, while **Save as…** keeps the reusable strategy.
2. Open **Strategy Monitor** from **New Data Browser** in the same Terminal.
3. Return to Strategy Builder and choose **Send to Strategy Monitor**. Select a destination if asked. If the Builder asks for access to other panels, open its **♧** permissions control, allow that access, and send again.
4. Switch to Strategy Monitor. The strategy appears within about 15 seconds, stopped. Start a backtest there when ready. [Strategy Monitor basics](strategy-monitor.md)

A sent draft stays connected (**⇄**): each change in the Builder goes to Strategy Monitor, and a change made in Strategy Monitor's settings is drawn in the Builder. A running strategy takes the change when it stops. **Disconnect** ends the link. **Open from Monitor** brings a Strategy Monitor strategy back as blocks, connected the same way.

The Builder’s **Walk** is for inspecting how the rules behave on individual bars. Strategy Monitor is where you run backtests and paper trading.

## Exits

An **Exits** block closes a position by itself. Wire it into **Position**:

| Exit | What it does |
| --- | --- |
| **Take profit** | Sells at a gain you set. |
| **Stop loss** | Sells at a loss you set. |
| **Trailing stop** | Follows the best price and sells when it falls back by the amount you set. |
| **Break-even move** | Moves the stop loss to the entry price once the gain is large enough. |
| **Time exit** | Sells after a number of bars, or at the session's end (13:25). |

Set each distance as **% of entry**, **Points** or **× ATR**, or leave it **Off**.

![An Exits block wired into Position, with its take profit, stop loss and trailing stop in the Inspector](../images/strategy-builder-exits.webp)

## More tools

- **Arrange** lays the blocks out along the wires, or snaps them to the grid.
- **Assemble…** turns the chosen blocks into one block; **Disassemble one level** opens it up again.
- **Save as reusable block…** keeps an assembled block or a Data source block in **My blocks**, to use in other strategies.
- **New → Blank calculation** starts a calculation instead of a strategy: the values wired into **End** are its outputs, and **Add as block** puts it into a strategy as one block.
- **👁 Watch** on a chosen block keeps its value in the watch line above the record.
- **Live walk:** choose **Live** under **Start** to walk the newest bars as they come. It spends points at each update, so stop it when you are done.
- Results are marked **Simulation only, not investment advice**.
- If you close the Builder or quit Retis Terminal with an unsaved draft, it asks whether to save first.

[Connect an AI app to Retis Terminal with MCP](mcp.md)
