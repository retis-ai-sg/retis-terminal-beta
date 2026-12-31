# Known limits

Things the beta doesn't do yet, or does differently from what you might expect. No need to report these again, but please tell us if one gets in your way.

- **No price history without Local yfinance or a key.** Charts, backtests and paper trading need [Local yfinance](local-yfinance.md) on your computer, or your own key for a price-history source such as Fugle. News needs a source that provides news, such as Local RSS or Local yfinance.
- **Local components run only on Macs with Apple silicon and on Windows.** On a Mac with an Intel chip, Retis MAS Manager shows **Not offered for this computer**, and Retis Terminal on iPhone or iPad can't run them. Use your own key there, or pair with a computer that runs them.
- **Installing Local yfinance needs PyPI.** Install downloads its libraries from PyPI; behind a proxy that blocks it, or offline, Install fails.
- **Yahoo may limit or change access.** Local yfinance can stop working when Yahoo changes its site. A fix comes with a new Retis Terminal version.
- **Street maps need Local OpenStreetMap or a key.** Globe View's street and topographic maps come from [Local OpenStreetMap](local-openstreetmap.md) on your computer (Macs with Apple silicon and Windows), or from a map tile provider you add your own key for. Its free tile servers ask for light use: moving around the globe very quickly can pause new tiles for a moment.
- **A pair's first signal needs about seven months of daily prices.** With the default settings a pair fits its hedge ratio over 120 days and its z-score over 20 spreads, so its first signal comes on the 139th day in a row on which both stocks have a price. A six-month backtest gives no trades: backtest a year, shorten **Fit window (bars)**, or set **Hedge ratio method** to **Fixed ratio**.
- **Download report saves no file.** Expand the content under the report and copy it instead.
- **Both stocks need a price at the same time.** Markets with different trading hours (for example a Taiwan stock paired with a US stock) may give no spread. With the default **Rolling regression**, a day without a price in either stock leaves the next 120 days without a hedge ratio; choose **Fixed ratio** for such pairs.
- **Data may be delayed or incomplete.** tw-001 is a test site: data may be delayed, missing, or reset after notice.
- **Notes on stories and Analyst Sentiment records stay on your computer.** They need [Local AssetStorage](local-components.md#local-assetstorage). Strategy Builder strategies and chart indicator sets can be kept there or in this site's AssetStorage.
- **Your designs stay yours until you share them.** **Permissions** beside one of your Phemas in **New Data Browser** sets who may see, open and change it, and the Marketplace lists one for others. A page or block of yours kept in the App Consultant is removed when nobody has opened it for 7 days; keep it in **This Terminal** to keep it longer.
- **Stock page drawings aren't kept.** Drawings and chart choices last until the page closes.
- **Market Desk:** US Treasury data isn't offered on this site yet. Valuing a bond needs [Local QuantLib](local-components.md#local-quantlib) on your computer.
- **Local QuantLib:** a bond that matures on the last day of a month shorter than 31 days can be valued one coupon too low just before a coupon is paid. A bond whose first or last coupon period has an irregular length can't be valued.
- **Alerts on a phone aren't offered yet.** Local Alerts & Briefings shows them on the computer it runs on, and can [email you](local-components.md#send-an-alert-to-your-email).
- **Alerts and briefings need the computer on.** They run with Retis Terminal closed, but not while the computer is off or asleep.
- **Snapshots aren't in My Files.** Open a snapshot from **New Data Browser** in **Snapshot** source mode.
- **Separate windows in a browser need pop-ups.** With **Open in Browser**, allow pop-ups for the Terminal's address. Closing the browser doesn't ask about unsaved work there; only the browser's own leave-page box does. Retis Terminal's own windows ask.
- **A reopened window may sit a little high.** In Chrome with **Separate windows**, a page reopened from **Recently closed** can open somewhat higher and taller than it was. Drag it back; nothing in the page changes.
- **An AI app can lose its approval.** While Plaza is slow or restarting, your Terminal can end an AI app's approval by mistake. [Connect the app](mcp.md) again and choose **Allow**.
- **"The site is busy" is in English.** When the site refuses a request because it is busy, the message names the limit and the seconds to wait, in English.
- **Standard encryption only.** This version uses standard encryption between Retis's own parts. Post-quantum connections are a [Retis Enterprise feature](enterprise.md), which is not open source.
- **Local Chat works in your Terminal only while its page is open.** A model changes nothing there until the administrator lets it act, and you allow each change on a card. It never deletes, sends, schedules or trades.
- **Local Chat can't import from other apps on Windows yet.**
- **Forum:** no direct messages yet. Guests come in only where a forum's owner lets them.
- **Retis Forum on iPad:** the microphone and speaker lists, the keyboard shortcuts, dragging and **Draw on iPad** have been tried in Apple's simulator only, not yet on an iPad.
- **The Forum in a Retis Terminal window asks at every join** before it connects to a call. The Retis Forum app for Mac and Windows and forum.retis.ai keep your **Allow**.
- **Your assistant:** answers were tried on a site; the points it takes, what it does when you have none, and removing it with your account were tried by automatic tests only.
- **Retis Forum for Mac and Windows:** the Windows installer isn't signed, and the app doesn't check for updates. It takes no guests, and Claude Code and Codex follow a forum from the Mac app only. No Linux version yet.
- **Retis Notify sends email, and pushes to iPhone and iPad, on tw-001.** LINE isn't offered on this site yet. Pushes start with release 0.3.5: if one doesn't come, the notice still goes by email and is listed under **Sent**.
- **An AI app can only read a trading organization's moving chart.** On a site that runs trading organizations, an AI app reads the Agents chart and its **Steps** list, but can't turn **Motion** off, filter, sort or choose a step there, or change how often an older Terminal reads the trail.
- **Points can't be bought during the beta.**
- **One site at a time.** Retis Terminal connects to tw-001 by default.
- **Paper orders are held while your Venue's quote source keeps its prices on your computer.** To fill them, set the Venue's **Quote source** to **Local Alerts & Briefings** with your own key and **Results may leave this computer** on. Local Virtual Data, which also fills them, isn't in the beta apps. See [Why an order is held](paper-trading.md#why-an-order-is-held).
