# Known limits

Things the beta doesn't do yet, or does differently from what you might expect. No need to report these again, but please tell us if one gets in your way.

- **No price history without Local yfinance or a key.** Charts, backtests and paper trading need [Local yfinance](local-yfinance.md) on your computer, or your own key for a price-history source such as Fugle. News needs a source that provides news, such as Local RSS or Local yfinance.
- **Local components run only on Macs with Apple silicon and on Windows.** On a Mac with an Intel chip, Retis MAS Manager shows **Not offered for this computer**, and Retis Terminal on iPhone or iPad can't run them. Use your own key there, or pair with a computer that runs them.
- **Installing Local yfinance needs PyPI.** Install downloads its libraries from PyPI; behind a proxy that blocks it, or offline, Install fails.
- **Yahoo may limit or change access.** Local yfinance can stop working when Yahoo changes its site. A fix comes with a new Retis Terminal version.
- **Street maps need Local OpenStreetMap or a key.** Globe View's street and topographic maps come from [Local OpenStreetMap](local-openstreetmap.md) on your computer (Macs with Apple silicon and Windows), or from a map tile provider you add your own key for. Its free tile servers ask for light use: moving around the globe very quickly can pause new tiles for a moment.
- **Long backtests may not finish.** A 12-month pairs backtest can stay on "Fetching history and replaying calculations…". Start with six months or less.
- **Download report saves no file.** Expand the content under the report and copy it instead.
- **Paper orders are manual.** Signals light up; you place and close the paper orders yourself.
- **Both stocks need a price at the same time.** Markets with different trading hours (for example a Taiwan stock paired with a US stock) may give no spread.
- **Data may be delayed or incomplete.** tw-001 is a test site: data may be delayed, missing, or reset after notice.
- **Notes on stories and Analyst Sentiment records stay on your computer.** They need [Local AssetStorage](local-components.md#local-assetstorage). Strategy Builder strategies and chart indicator sets can be kept there or in this site's AssetStorage.
- **Your designs stay yours until you share them.** **Permissions** beside one of your Phemas in **New Data Browser** sets who may see, open and change it, and the Marketplace lists one for others. A page or block of yours kept in the App Consultant is removed when nobody has opened it for 7 days; keep it in **This Terminal** to keep it longer.
- **Stock page drawings aren't kept.** Drawings and chart choices last until the page closes.
- **Market Desk:** its notes are in English. Bond valuation and US Treasury data aren't offered on this site yet.
- **Alerts on a phone aren't offered yet.** Local Alerts notifies you on the computer it runs on.
- **Snapshots aren't in My Files.** Open a snapshot from **New Data Browser** in **Snapshot** source mode.
- **Separate windows in a browser need pop-ups.** Allow pop-ups for the Terminal's address. The Windows app doesn't ask about unsaved work when you close the browser; the browser's own leave-page box does.
- **"The site is busy" is in English.** When the site refuses a request because it is busy, the message names the limit and the seconds to wait, in English.
- **Standard encryption only.** This version uses standard encryption between Retis's own parts. Post-quantum connections are a [Retis Enterprise feature](enterprise.md), which is not open source.
- **Local Chat reads your Terminal only while its page is open.** Its tools only read: no web search, and nothing changes in your windows.
- **Forum:** no guests on tw-001 and no direct messages yet. Only accounts on tw-001 take part. An older Terminal that can't hold calls shows who is in a voice room, stage or meeting, with the chat; join at forum.retis.ai or in the Retis Forum app instead. A file attached to a message, other than a picture, can't be opened in the view yet. Mentions show in the Forum itself, and through Retis Notify; the bell of Retis Terminal 0.2.2 and earlier doesn't show them.
- **Retis Notify sends email only on tw-001.** Telegram and LINE aren't offered on this site yet.
- **No Marketplace bidding in this version.** In an auction, **Bid** says "Bidding needs a Terminal that can hold points. Update the Terminal." Buying at a fixed price, getting free listings and selling work. Points can't be bought during the beta.
- **An AI app outside this computer can open any of your Phemas.** It is refused trading, paper trading included, in a page's actions, refreshes, controls and parameters, but opening a Phema isn't checked: its panels run as they do when you open it. See [AI apps outside this computer](mcp.md#ai-apps-outside-this-computer).
- **One site at a time.** Retis Terminal connects to tw-001 by default.
