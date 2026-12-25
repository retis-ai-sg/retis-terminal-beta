# Trading workflow

**The trading team isn't part of this version yet.** The trading workflow runs a trading team as agents. Traders follow their strategies. A Portfolio agent keeps the book,
Risk and Compliance agents keep each order within the team's limits and rules, and an Order Processor sends orders to a
venue.

![The Organization Trading View: the team's agents and the orders that pass between them](../../images/products/trading-diagram.webp)

- **The whole team on one diagram.** The Organization Trading View draws each agent of an organization and every link
  between them: strategies, budgets, limits, order checks and trades.
- **Orders checked on their way.** The Risk Controller and Compliance check the orders the Order Processor receives,
  against the team's risk rules and compliance rules.
- **One book.** The Portfolio book records each trade, so the team's positions, trades and cash are in one place.
- **Traders at work.** Trader View shows each Trader, its strategies, its positions and its results.

![The Order Processor chosen in the diagram](../../images/products/trading-processor.webp "Choose an agent to see what it connects to and every order link")
