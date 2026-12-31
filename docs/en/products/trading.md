# Trading workflow

The trading workflow runs a trading team as agents. Traders follow their strategies. A Portfolio agent keeps the book,
Risk and Compliance agents keep each order within the team's limits and rules, and an Order Processor sends orders to a
venue.

![The Organization Trading View: the team's agents and the orders that pass between them](../../images/products/trading-diagram.webp)

On tw-001 the team runs as paper trading, with a virtual venue on your own computer: see [Paper trading on tw-001](../paper-trading.md).

- **The whole team on one diagram.** The Organization Trading View draws each agent of an organization and every link
  between them: strategies, budgets, limits, order checks and trades.
- **Every step as it happens.** While the organization trades, on real time or on a test organization's virtual time, the diagram moves: each order travels from its Trader to the Order Processor, out to the Risk Controller and Compliance and back with their answers, on to the venue, and its fill back to the book. A **Steps** list under the diagram says each step in words, dated by the organization's clock. Choosing one shows its detail beside the chart; nothing there changes anything. **Motion** turns the movement off.
- **One trail, with alarms.** Each agent sends its own steps to the organization's Trail agent, which keeps them as one numbered trail, raises an alarm when a step that should follow doesn't come in time or two agents disagree, and clears it when the step comes. The rule book's **Keeping records** says how long each agent keeps the organization's records before they are archived in the site's AssetStorage. Compliance's and Settlement's parts are [Retis Enterprise](../enterprise.md#trading-organizations).
- **Orders checked on their way.** The Risk Controller and Compliance check the orders the Order Processor receives,
  against the team's risk rules and compliance rules.
- **One book.** The Portfolio book records each trade, so the team's positions, trades and cash are in one place.
- **Traders at work.** Trader View shows each Trader, its strategies, its positions and its results.

![The Order Processor chosen in the diagram](../../images/products/trading-processor.webp "Choose an agent to see what it connects to and every order link")
