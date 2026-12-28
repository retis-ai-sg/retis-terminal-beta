# FAQ

## Mac says it can't verify the developer

Retis Terminal for Mac is signed by Retis AI Pte Ltd and checked by Apple, so macOS shouldn't say this. The download may be incomplete or changed. Move it to the Trash, download it again from [Releases](https://github.com/retis-ai-sg/retis-terminal-beta/releases/latest), and [check it](install-mac.md#check-the-download-optional) before you install. If macOS still says so, [report it](report-a-problem.md).

## Windows protected your PC

Choose **More info** → **Run anyway**. Only the first time.

## No confirmation email

Check your spam folder. If it still hasn't arrived after a few minutes, choose **Send the confirmation email again** on Retis Terminal's sign-in screen.

## I closed the Retis Terminal window

Choose **Open** from the Retis Terminal icon in the menu bar (Mac) or system tray (Windows); on a Mac the Dock icon opens it too. If you use it in a browser (**Open in Browser**), the same menu opens it again after you close the tab.

## A tab says "This Terminal has stopped."

Retis Terminal has quit. Open it again from Applications (Mac) or the Start menu (Windows); it opens in a new tab with your workspace and strategies.

## An old tab says "Retis Terminal restarted and opened this window in a new tab."

Carry on in the new tab and close the old one.

## A page says "The site is busy (its … limit). Try again in … s."

The site is handling many requests at once, for example when a workspace opens many pages together. Wait the seconds it names, then choose ↻ on that window or open the page again. Your sign-in and your work are kept. The message is in English.

## Is my connection post-quantum?

Not in this version. Its connections between Retis's own parts use standard encryption. Post-quantum connections are a Retis Enterprise feature, which is not open source. See [Retis Enterprise features](enterprise.md).

## Where is my data?

Workspaces, layouts and kept results stay on your computer. So does what local components keep, such as Local Chat conversations and Local AssetStorage files. tw-001 keeps only your account, points and access records, and pages you save in the App Consultant. See [Privacy](../../legal/PRIVACY.en.md).

## Where do the prices come from?

- **Taiwan stock quotes** in Taiwan Semiconductor Watch come from TWSE and TPEx through tw-001. Free.
- **Price history** (charts, backtests, paper trading) and **company data** come from [Local yfinance](local-yfinance.md), which runs on your computer, or from another source you add your own key for.
- **News** comes from [Local RSS](local-components.md#local-rss), Local yfinance or another source that provides news.
- **Street maps** in Globe View come from [Local OpenStreetMap](local-openstreetmap.md), which also runs on your computer, or from a map tile provider you add your own key for.

## How do I find a page or a stock quickly?

Press **⌘K** (Mac) or **Ctrl+K** (Windows), or click **⌘** in the top bar, and type. See [Search](workspace.md#search-k).

## Can I use AI without my words leaving my computer?

Yes. Run a model server such as Ollama on your computer and install [Local LLM](local-chat.md). Local Chat and the model pickers of other pages then offer this computer's models, free.

## Do I need to enter a broker or data-provider password?

No. The beta paper trades on public data. If you have a data provider's API key, add it under **Terminal settings → Data sources**. Many sources are already on the list, such as Fugle ([Fugle MarketData API plans](https://developer.fugle.tw/docs/pricing/?utm_source=attas&utm_medium=docs&utm_campaign=attas_pricing&utm_content=faq_en), partner link), and you can ask for one that isn't (see the next question). The key stays on your computer and goes only to that provider.

## The data source I want isn't listed

You can request any data source: a provider with an API, such as Bloomberg, LSEG, Alpha Vantage or FinMind, or a package installed on your computer like yfinance. If the one you want isn't listed under **Terminal settings → Data sources**, email [datasources@retis.ai](mailto:datasources@retis.ai) with the provider's name and the data you need (for example markets, instruments or fields). Don't include your key in the email.

## Does it place real orders?

No. The beta paper trades only.

## Partner notes

- Futures history needs the Developer or Advanced plan of the Fugle MarketData API; Fugle's free plan has no futures history candles. Futures and options history on the Developer plan is a trial until 2026/12/31 and is marked BETA in Fugle's documentation.
- Fugle links marked "partner link" are promotional links from the Retis–Fugle partnership and carry a source tag; Retis Terminal does not need a Fugle account.
- Retis Terminal is developed and operated by Retis AI; Fugle only provides the market data API and is not responsible for Retis Terminal's content or features.
