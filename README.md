# CYRNN TRADING

Indian stock market dashboard and beginner's guide, with 3D scenes and market data that updates itself.

## What's in this folder

| File | What it does |
|---|---|
| `index.html` | The whole website |
| `data.json` | Market data the site reads. Starts as **sample numbers**; the updater replaces it with real data |
| `scripts/fetch_data.py` | Downloads real data (NIFTY, SENSEX, Bank NIFTY, India VIX, sectors, all NIFTY 50 stocks, world indices, gold, silver, crude, USD/INR) from Yahoo Finance and writes `data.json` |
| `.github/workflows/update-data.yml` | During Indian market hours (Mon–Fri) one run keeps refreshing the data every 15 minutes until the close, plus one run after the close |

The data is read-only. Nothing here logs in to a broker or places orders.

## Put it online free with GitHub Pages (about 10 minutes)

1. Create a free account at github.com and make a new **public** repository, e.g. `cyrnn-trading`.
2. Upload everything in this folder, keeping the folder structure (including the `.github` folder).
   Easiest way: on the repo page, click **Add file → Upload files** and drag the whole folder in.
3. Go to **Settings → Pages**. Under *Build and deployment*, choose **Deploy from a branch**, branch `main`, folder `/ (root)`, and save.
   Your site will be at `https://<your-username>.github.io/cyrnn-trading/`.
4. Go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions**, and save.
5. Go to the **Actions** tab, open **Update market data**, and click **Run workflow** once.
   When it turns green, `data.json` holds real data and the yellow "sample numbers" banner disappears.
   After that it runs automatically.

## Get it on Google

1. Open search.google.com/search-console and add your site's address as a property.
2. Verify ownership (the "HTML tag" method: paste the tag Google gives you into `<head>` in `index.html`).
3. Under **Sitemaps** or **URL inspection**, submit your home page and click **Request indexing**.

A custom domain such as `cyrnntrading.in` (from any domain seller) can be connected in **Settings → Pages → Custom domain**.

## Good to know

- Prices come from Yahoo Finance and can be delayed by about 15 minutes. GitHub runs scheduled jobs on a best-effort basis, so an update can sometimes be a few minutes late.
- GitHub pauses scheduled jobs in a repository with no activity for 60 days. If updates stop, open the Actions tab and re-enable the workflow.
- The "Interactive chart" section uses a free TradingView widget. It works on the hosted site but not in the Claude preview.
- To test the updater on your own computer: `pip install yfinance pandas requests`, then `python scripts/fetch_data.py`.
- Charges, tax rates and rules on the site were checked in December 2026. Review them after each Union Budget.


## CYRNN Terminal (terminal.html)

A Bloomberg-style command-bar terminal with 65+ functions, modelled on the functions taught in the Bloomberg training guides. Type `TICKER FUNCTION` (for example `RELIANCE FA`, `BTC GIP`, `GOLD TECH`) or a function on its own (`WEI`, `WECO`, `CBR`). `HELP` lists everything.

| Area | Functions |
|---|---|
| Markets | WEI, IND, MOST, MOV, HMAP, GIP (live intraday), MAP and CMAP (heatmaps), FXHM, SCRN (global screener), FXC, FXIP, FXCA (converter), FRD (FX forwards), GLCO, USEQ, WB, BTMM, CRYPTO |
| Company | DES, GP, FA (results and ratios), RV (peers), DVD, ANR (analysts), OWN, MGMT, CN, EQS (screener with P/E, ROE, debt and dividend filters), EVTS (earnings calendar) |
| Analytics | HP (price history), COMP (compare returns), CORR (correlation matrix), TECH (RSI, MACD, EMA 10/12/33/50, SMA 200, Bollinger), EQBT (paper back-test) |
| India | IND, MOST, MOV, LVI (largest volume), BI (sector analysis), HMAP |
| Economy and news | ECO, ECMX, ECST, ECFC (IMF 5-year forecasts), ECTR (exports and imports), CBR (central bank rates), FOMC / MPC (Fed and RBI meeting dates), WECO (economic calendar), TOP, N, NSE (news search), BRIEF (written market brief), NEWS (live wire), TV (live business TV), WRLD |
| Tools | SECF (security finder), PORT (paper portfolio), ALRT (price alerts), API (use the data in Excel or Python), CALC, YAS, LAST, FAVE, LAYOUT, BPS, LEARN (guided course, also BESS) |

Where the data comes from:

- **Live in the browser:** crypto (Binance), currency rates (ExchangeRate-API), earthquakes (USGS), weather (Open-Meteo), TradingView widgets (GIP, MAP, CMAP, FXHM, SCRN, WECO, NEWS) and the broadcasters' own YouTube live streams (TV). TradingView widgets only load on the published site, not in previews, and TradingView shows Indian stocks with end-of-day or delayed prices.
- `scripts/fetch_world.py` (run by `.github/workflows/update-world.yml` every 30 minutes) writes `world.json` (world indices, FX, commodities, US yields, global stocks, RSS headlines, World Bank and IMF data) and `hist.json` (one year of daily closes).
- `scripts/fetch_fund.py` (run by `.github/workflows/update-fund.yml` once a day at 5:17 pm IST) writes `fund.json`: NIFTY 50 ratios, quarterly and yearly results, dividends, analyst consensus, earnings dates, ownership and officers from Yahoo Finance, plus earnings-surprise history and shareholders' equity, plus 30 central bank policy rates from the BIS. Until its first run, the company functions show a short "appears after the first run" note.
- Information only: no orders, no broker access. The portfolio, alerts and back-test are paper tools that run in the visitor's browser. Not affiliated with Bloomberg L.P.

What a free site cannot do: true tick-by-tick NSE/BSE prices (exchanges license those for a fee), chat between users like Bloomberg's IB (needs a server), and options data (left out on purpose).
