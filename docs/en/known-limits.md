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
- **No shared storage on the site.** Saving a Strategy Builder strategy, a chart's indicator set, a note on a story or Analyst Sentiment records needs [Local AssetStorage](local-components.md#local-assetstorage) on your computer.
- **Your designs stay yours.** Sharing your own pages and blocks with other accounts is off. A page or block of yours kept in the App Consultant is removed when nobody has opened it for 7 days; keep it in **This Terminal** to keep it longer.
- **Stock page drawings aren't kept.** Drawings and chart choices last until the page closes.
- **Market Desk:** its notes are in English. Bond valuation and US Treasury data aren't offered on this site yet.
- **Alerts on a phone aren't offered yet.** Local Alerts notifies you on the computer it runs on.
- **Snapshots aren't in My Files.** Open a snapshot from **New Data Browser** in **Snapshot** source mode.
- **Separate windows in a browser need pop-ups.** Allow pop-ups for the Terminal's address. The Windows app doesn't ask about unsaved work when you close the browser; the browser's own leave-page box does.
- **"The site is busy" is in English.** When the site refuses a request because it is busy, the message names the limit and the seconds to wait, in English.
- **Standard encryption only.** This version uses standard encryption between Retis's own parts. Post-quantum connections are a [Retis Enterprise feature](enterprise.md), which is not open source.
- **Local Chat reads your Terminal only while its page is open.** Its tools only read: no web search, and nothing changes in your windows.
- **One site at a time.** Retis Terminal connects to tw-001 by default.
