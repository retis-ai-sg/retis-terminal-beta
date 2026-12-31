# Paper trading on tw-001

On tw-001 you can run a small trading team of your own, on paper. The site's agents take your orders, check them and keep the book. A virtual venue on your own computer fills them against real quotes, with Taiwan's trading rules, fees and tax. No money moves, and nothing here is investment advice.

| Part | Runs on | What it does |
| --- | --- | --- |
| [Local Trader](local-components.md#local-trader) | Your computer | Keeps your Traders and their strategies, which you edit in **Trader View** |
| [Local Virtual Venue](local-components.md#local-virtual-venue) | Your computer | Holds your orders and fills them on quotes from a source on your computer |
| [Local Alerts & Briefings](local-components.md#local-alerts--briefings) | Your computer | Streams real-time quotes with your own data-provider key |
| Order Processor, Risk Controller, Risk Consultant, Compliance, Portfolio | tw-001 | Take your orders, check them, send them to your venue and book the fills |

The Order Processor on tw-001 reaches your Local Virtual Venue through Plaza. Keep the computer on, with Retis MAS Manager linked to tw-001, while your orders work.

## Before you start

- Retis Terminal 0.3.5 or later, signed in to tw-001. See [Install on a Mac](install-mac.md) or [on Windows](install-windows.md).
- Your own key for a data source that streams real-time prices, from a vendor whose contract with you lets results made from its data leave your computer. Without it, your orders are [held](#why-an-order-is-held).
- Points: each step of a running strategy costs 1 point. See [Points](points.md).

## 1. Install the components

1. Open [Retis MAS Manager](local-components.md#retis-mas-manager). In the **Components** tab, install **Local Trader**, **Local Virtual Venue** and **Local Alerts & Briefings**, and wait until each shows **Running**.
2. Choose **Local Alerts & Briefings**, then **Settings**. Type your **Data-provider key** and choose its source in **Key's source**. Turn on **Results may leave this computer** only if your contract with the vendor allows it.
3. Choose **Local Virtual Venue**, then **Settings**. In **Quote source**, choose **Local Alerts & Briefings**. **First one running** may pick a source whose prices stay on your computer.

## 2. Link Retis MAS Manager to tw-001

1. Open the **Share through Plaza** tab. Under **Plaza**, tick tw-001, or type its address in **Other site address** and choose **Link**.
2. When it says **Approve this computer at …**, choose **Approve** and approve it on the page that opens. Wait for **Linked**.
3. Choose **Local Virtual Venue** in the list and tick **Share on Plaza**.

## 3. Make an organization

1. In **New Data Browser**, search for `Organization Trading View` and open it.
2. Above the **Organizations** list, choose **New organization**. Type a **Name**, and a **Description** if you like.
3. Read the line above the button: "Retis keeps this organization’s paper trading records on tw-001-olive-canyon.retis.ai: organizations, Traders, orders, rules and limits, and the steps each order took. You can delete them at any time." Choose **Agree and create**.

The new organization's book starts empty.

## 4. Link its agents

Open the **Agents** tab and turn on **Edit**. **Available agents**, at the side, lists the agents you can link, under **This computer** and **This Plaza**.

1. Under **This Plaza**, choose the **Order Processor**, then **Add**. Do the same for the **Risk Controller**, the **Risk Consultant**, **Compliance** and the **Strategy Producer**.
2. Under **This computer**, choose your Local Trader, then **Add**. It becomes a member of the organization.
3. Drag from the Order Processor's **+** onto the Risk Controller and onto Compliance (**Checks orders**), then onto the Portfolio book (**Records trades**).
4. Your Local Virtual Venue now shows under **Available agents**, as on a computer of yours. Drag it onto the Order Processor. The link reads **Places orders**.
5. In Retis MAS Manager, open **Share through Plaza**, choose **Local Virtual Venue**, and under **Agents on Plaza** type the Order Processor's name in **Agent name**. Choose **Find**, then **Let it use Local Virtual Venue**. At its first call, the Order Processor also asks under **Devices on Plaza**: choose **Allow** there.
6. In the **Traders** tab, choose your Trader, then **Set capital**. Without capital, its buys are refused unless an approved budget covers them.
7. Choose **Check**. It says "Every required socket is plugged and every member is set up." when nothing is missing, and otherwise marks what is.

## 5. Save its Compliance rules

Compliance blocks every order until the organization's rules are saved. A rule book template brings a set of them:

1. Open the **Rule book** tab and choose a template, such as **Investment trust (Small)**.
2. Choose **Use this template**, then **Apply Compliance rules**. The page then says how many rules it applied.

For paper orders on tw-001, leave the template's two other parts:

- **Apply to this organization** applies its rule book, which needs a Settlement agent. tw-001 has none, so every order would be blocked. If you have applied it, choose the applied rule book, then **Remove this organization's rule book**.
- **Apply limit set** is for the organizations under yours, such as a firm's funds.

Each template is marked **No outside review**: "No outside compliance professional has reviewed this template. Retis checked the figures it takes from regulations against the regulations' text. It is a starting point: your organization's own compliance officer decides what it applies." Only an organization's admins apply a template.

## 6. Send a paper order

Trader View has no order ticket. Orders come from your Trader's strategies, once trading is on.

1. In **New Data Browser**, open **Trader View** and choose your Trader.
2. On **Profile**, choose **Add strategy**. In **From**, choose **Template** or **Saved strategy**, and pick one.
3. Choose **Settings**. In **Trades**, choose **These tickers** and type `2330.TW` in **Tickers**. Set **Position size** to **Shares a trade** and `1`, **Order type** to **Limit at the signal's price**, and **Order Processor (venue)** to the site's Order Processor. **Save**.
4. Choose **Start**, then **Turn trading on**, and confirm. Each running strategy then sends its orders to its Order Processor, which routes them to its venue.

The order goes out at the strategy's next entry signal. A buy of fewer than 1,000 shares must be a limit order: a market order for an odd lot is refused with "An odd lot (below 1,000 shares) is a limit order." A Trader's whole lots, 1,000 shares or more, may go at market.

## 7. Watch it go through

**Trader View** shows the order on the **Orders** tab, with its state and, while it waits, **Why**. Once it fills, **Positions** and **P&L** show the trade, with its fee and tax.

On the **Agents** tab, with **Edit** off and **Motion** on, each step of the order moves along the chart as a dot: from your Trader to the Order Processor, through the Risk Controller and Compliance, to your Venue and back as a fill, and on to the Portfolio book.

The **Steps** list under the chart says each step in words, newest last: for example "Sent to …", then "… filled …" and "… recorded the trade".

## When an order fills

Local Virtual Venue fills an order on the quotes its **Quote source** streams, with these rules while **Taiwan market rules** is on in its settings:

- It fills only from 09:00 to 13:30 Taipei time on trading days. An order sent outside that waits, and fills once the session opens and a fresh quote comes.
- No order fills on a quote older than **Oldest quote (seconds)**, 30 by default.
- Prices keep to the market's ticks and the day's ±10% limits, and odd lots are limit orders only.
- Every fill is a signed ticket that names its source and says whether its quote was live or delayed.

An order stays working until it fills or you cancel it. While no Venue is linked to the Order Processor, working orders wait until one is.

## Why an order is held

The Order Processor runs on tw-001, not on your computer. Local Virtual Venue fills its orders only on quotes from a source whose terms let results leave your computer. Local yfinance's terms don't, and nor do those of a key's source unless you turn on **Results may leave this computer** in Local Alerts & Briefings. Any other source holds the order: it stays working and doesn't fill.

While an order is held, you see why in four places:

- **Trader View**, **Orders** tab, under **Why**: "Held: this Venue's prices stay on its computer (…). To fill it, set the Venue's Quote source to Local Alerts & Briefings with your own key and "Results may leave this computer" on, or to Local Virtual Data."
- **Organization Trading View**, **Agents** tab: choose the **Places orders** link between the Order Processor and your Venue. Its **Note** says "1 order is held: this Venue's prices stay on its computer (…). To fill it, set the Venue's Quote source to Local Alerts & Briefings with your own key and “Results may leave this computer” on, or to Local Virtual Data." For more than one, it begins "… orders are held:" and says "To fill them".
- **Organization Trading View**, **Agents** tab, the **Steps** list under the chart, where a Trail agent serves the organization: "<Venue> holds the order: its prices stay on its computer", then "To fill it, set the venue’s Quote source to Local Alerts & Briefings with your own key and “Results may leave this computer” on, or to Local Virtual Data."
- **Retis MAS Manager**, Local Virtual Venue's **Settings**: in **Quote source**, a source that keeps its prices on your computer says "(holds orders from outside this computer)" beside its name.

The brackets name the source. Local Virtual Data is a test component that Retis Terminal doesn't include. To let a held order fill, choose **Local Alerts & Briefings** in **Quote source**, with your key typed and **Results may leave this computer** on. The Order Processor asks the Venue again about 10 seconds after an order rests without a fill, then every 30 seconds, and the note goes once the order can fill.

## Delete the organization's records

Open the **Organizations** tab and choose the organization. **Records**, last in its detail, says "Retis keeps this organization’s paper trading records on tw-001-olive-canyon.retis.ai."

1. Cancel its working orders first. While any work, deleting is refused with "… still working. Cancel these orders first."
2. Choose **Delete this organization’s records…**. Read what goes: "The organization, its Traders, orders, trades, cash, limits and rules are deleted, here and in the agents linked to it. Nobody can bring them back."
3. Choose **Delete the records**. Each agent then says what it deleted, and the page says "The records of … are deleted."

Only the organization's admins delete its records. No AI app can.

## Paper only

Everything here is paper trading: no order reaches an exchange or a broker, and no money moves. Its results aren't a forecast and aren't investment advice. Live trading never runs on tw-001.
