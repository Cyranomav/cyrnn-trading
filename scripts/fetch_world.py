"""
CYRNN TERMINAL - world data fetcher.

Writes two files that terminal.html reads:
  world.json  quotes for world indices, currencies, commodities, bond yields and
              big global stocks, plus news headlines and country economy data
  hist.json   one year of daily closes for every quote above and the NIFTY 50
              stocks, used by the GP (price chart) function

Sources: Yahoo Finance (via yfinance), World Bank API, IMF DataMapper API and
public RSS feeds (headline, link and time only). Read-only data: this script
never places orders or touches any broker account.

Run locally:  pip install yfinance pandas requests && python scripts/fetch_world.py
"""
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_data import download, num, nifty50_list, log  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (CYRNN data bot; +https://cyranomav.github.io/cyrnn-trading/)"}

# (group, code, name, region, yahoo ticker)
ASSETS = [
    ("idx", "SPX", "S&P 500", "Americas", "^GSPC"),
    ("idx", "INDU", "Dow Jones", "Americas", "^DJI"),
    ("idx", "CCMP", "Nasdaq Composite", "Americas", "^IXIC"),
    ("idx", "RTY", "Russell 2000", "Americas", "^RUT"),
    ("idx", "SPTSX", "S&P/TSX (Canada)", "Americas", "^GSPTSE"),
    ("idx", "IBOV", "Bovespa (Brazil)", "Americas", "^BVSP"),
    ("idx", "MEXBOL", "IPC (Mexico)", "Americas", "^MXX"),
    ("idx", "VIX", "VIX volatility", "Americas", "^VIX"),
    ("idx", "SX5E", "Euro Stoxx 50", "Europe", "^STOXX50E"),
    ("idx", "UKX", "FTSE 100 (UK)", "Europe", "^FTSE"),
    ("idx", "DAX", "DAX (Germany)", "Europe", "^GDAXI"),
    ("idx", "CAC", "CAC 40 (France)", "Europe", "^FCHI"),
    ("idx", "FTSEMIB", "FTSE MIB (Italy)", "Europe", "FTSEMIB.MI"),
    ("idx", "IBEX", "IBEX 35 (Spain)", "Europe", "^IBEX"),
    ("idx", "AEX", "AEX (Netherlands)", "Europe", "^AEX"),
    ("idx", "SMI", "SMI (Switzerland)", "Europe", "^SSMI"),
    ("idx", "NIFTY", "NIFTY 50 (India)", "Asia-Pacific", "^NSEI"),
    ("idx", "SENSEX", "SENSEX (India)", "Asia-Pacific", "^BSESN"),
    ("idx", "NKY", "Nikkei 225 (Japan)", "Asia-Pacific", "^N225"),
    ("idx", "HSI", "Hang Seng (Hong Kong)", "Asia-Pacific", "^HSI"),
    ("idx", "SHCOMP", "Shanghai Composite", "Asia-Pacific", "000001.SS"),
    ("idx", "KOSPI", "KOSPI (Korea)", "Asia-Pacific", "^KS11"),
    ("idx", "TWSE", "Taiwan Weighted", "Asia-Pacific", "^TWII"),
    ("idx", "AS51", "ASX 200 (Australia)", "Asia-Pacific", "^AXJO"),
    ("idx", "STI", "Straits Times (Singapore)", "Asia-Pacific", "^STI"),
    ("idx", "JCI", "Jakarta Composite", "Asia-Pacific", "^JKSE"),
    ("idx", "TA125", "TA-125 (Israel)", "Middle East & Africa", "^TA125.TA"),
    ("fx", "DXY", "US dollar index", "", "DX-Y.NYB"),
    ("fx", "EURUSD", "EUR/USD", "", "EURUSD=X"),
    ("fx", "GBPUSD", "GBP/USD", "", "GBPUSD=X"),
    ("fx", "USDJPY", "USD/JPY", "", "USDJPY=X"),
    ("fx", "USDCNY", "USD/CNY", "", "USDCNY=X"),
    ("fx", "USDINR", "USD/INR", "", "USDINR=X"),
    ("fx", "EURINR", "EUR/INR", "", "EURINR=X"),
    ("fx", "GBPINR", "GBP/INR", "", "GBPINR=X"),
    ("fx", "AUDUSD", "AUD/USD", "", "AUDUSD=X"),
    ("fx", "USDCAD", "USD/CAD", "", "USDCAD=X"),
    ("fx", "USDCHF", "USD/CHF", "", "USDCHF=X"),
    ("cmd", "GOLD", "Gold", "$ per oz", "GC=F"),
    ("cmd", "SILVER", "Silver", "$ per oz", "SI=F"),
    ("cmd", "PLAT", "Platinum", "$ per oz", "PL=F"),
    ("cmd", "COPPER", "Copper", "$ per lb", "HG=F"),
    ("cmd", "WTI", "WTI crude oil", "$ per barrel", "CL=F"),
    ("cmd", "BRENT", "Brent crude oil", "$ per barrel", "BZ=F"),
    ("cmd", "NATGAS", "Natural gas", "$ per MMBtu", "NG=F"),
    ("cmd", "WHEAT", "Wheat", "US cents per bushel", "ZW=F"),
    ("cmd", "CORN", "Corn", "US cents per bushel", "ZC=F"),
    ("cmd", "SOY", "Soybeans", "US cents per bushel", "ZS=F"),
    ("cmd", "COFFEE", "Coffee", "US cents per lb", "KC=F"),
    ("cmd", "SUGAR", "Sugar", "US cents per lb", "SB=F"),
    ("cmd", "COTTON", "Cotton", "US cents per lb", "CT=F"),
    ("rate", "US3M", "US 13-week T-bill", "yield %", "^IRX"),
    ("rate", "US5Y", "US 5-year Treasury", "yield %", "^FVX"),
    ("rate", "US10Y", "US 10-year Treasury", "yield %", "^TNX"),
    ("rate", "US30Y", "US 30-year Treasury", "yield %", "^TYX"),
    ("stk", "AAPL", "Apple", "US", "AAPL"),
    ("stk", "MSFT", "Microsoft", "US", "MSFT"),
    ("stk", "NVDA", "Nvidia", "US", "NVDA"),
    ("stk", "GOOGL", "Alphabet", "US", "GOOGL"),
    ("stk", "AMZN", "Amazon", "US", "AMZN"),
    ("stk", "META", "Meta Platforms", "US", "META"),
    ("stk", "TSLA", "Tesla", "US", "TSLA"),
    ("stk", "BRK-B", "Berkshire Hathaway", "US", "BRK-B"),
    ("stk", "JPM", "JPMorgan Chase", "US", "JPM"),
    ("stk", "TSM", "TSMC", "Taiwan (US listing)", "TSM"),
    ("stk", "ASML", "ASML", "Netherlands (US listing)", "ASML"),
    ("stk", "INFY", "Infosys", "India (US listing)", "INFY"),
]

# ISO2 -> (ISO3, name). ISO3 is used by the IMF API.
COUNTRIES = {
    "IN": ("IND", "India"), "US": ("USA", "United States"), "CN": ("CHN", "China"),
    "JP": ("JPN", "Japan"), "DE": ("DEU", "Germany"), "GB": ("GBR", "United Kingdom"),
    "FR": ("FRA", "France"), "IT": ("ITA", "Italy"), "CA": ("CAN", "Canada"),
    "BR": ("BRA", "Brazil"), "RU": ("RUS", "Russia"), "KR": ("KOR", "South Korea"),
    "AU": ("AUS", "Australia"), "ES": ("ESP", "Spain"), "MX": ("MEX", "Mexico"),
    "ID": ("IDN", "Indonesia"), "TR": ("TUR", "Turkey"), "SA": ("SAU", "Saudi Arabia"),
    "AR": ("ARG", "Argentina"), "ZA": ("ZAF", "South Africa"), "NG": ("NGA", "Nigeria"),
    "EG": ("EGY", "Egypt"), "PK": ("PAK", "Pakistan"), "BD": ("BGD", "Bangladesh"),
    "VN": ("VNM", "Vietnam"), "TH": ("THA", "Thailand"), "MY": ("MYS", "Malaysia"),
    "PH": ("PHL", "Philippines"), "SG": ("SGP", "Singapore"), "AE": ("ARE", "United Arab Emirates"),
    "CH": ("CHE", "Switzerland"), "NL": ("NLD", "Netherlands"), "SE": ("SWE", "Sweden"),
    "PL": ("POL", "Poland"), "LK": ("LKA", "Sri Lanka"), "NP": ("NPL", "Nepal"),
}

WB_INDICATORS = {
    "gdp": "NY.GDP.MKTP.CD",          # GDP, current US$
    "growth": "NY.GDP.MKTP.KD.ZG",    # real GDP growth, %
    "pcap": "NY.GDP.PCAP.CD",         # GDP per person, US$
    "infl": "FP.CPI.TOTL.ZG",         # consumer price inflation, %
    "unemp": "SL.UEM.TOTL.ZS",        # unemployment, % of labour force
    "pop": "SP.POP.TOTL",             # population
    "ca": "BN.CAB.XOKA.GD.ZS",        # current account balance, % of GDP
    "trade": "NE.TRD.GNFS.ZS",        # trade, % of GDP
    "exp": "NE.EXP.GNFS.CD",          # exports of goods and services, US$
    "imp": "NE.IMP.GNFS.CD",          # imports of goods and services, US$
}

# IMF World Economic Outlook forecasts, kept for this year and the next four (used by ECMX and ECFC)
IMF_INDICATORS = {"fgrowth": "NGDP_RPCH", "finfl": "PCPIPCH", "fdebt": "GGXWDG_NGDP",
                  "funemp": "LUR", "fca": "BCA_NGDPD"}

FEEDS = [
    ("india", "Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("india", "Mint Markets", "https://www.livemint.com/rss/markets"),
    ("india", "Moneycontrol", "https://www.moneycontrol.com/rss/marketreports.xml"),
    ("india", "Business Standard Markets", "https://www.business-standard.com/rss/markets-106.rss"),
    ("india", "Google News: Sensex & Nifty", "https://news.google.com/rss/search?q=sensex+OR+nifty+when:1d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("world", "BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("world", "CNBC Top News", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("world", "CNBC Markets", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("world", "WSJ Markets", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"),
    ("world", "Google News: Business", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-IN&gl=IN&ceid=IN:en"),
    ("economy", "Google News: Economy", "https://news.google.com/rss/search?q=economy+inflation+central+bank+when:1d&hl=en&gl=US&ceid=US:en"),
    ("crypto", "CoinTelegraph", "https://cointelegraph.com/rss"),
    ("crypto", "CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
]


def get(url, **kw):
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=25, headers=UA, **kw)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            log("fetch failed", url[:80], e)
            time.sleep(3 * (attempt + 1))
    return None


def quotes_and_history():
    nifty = nifty50_list()
    stock_t = [s + ".NS" for s, _, _ in nifty]
    tickers = [a[4] for a in ASSETS]
    frames = download(tickers + stock_t)
    log(f"world quotes: got {len(frames)} of {len(tickers) + len(stock_t)}")
    quotes, hist = [], {}

    def series(df):
        c = df["Close"].dropna()
        return {"d": [int(i.strftime("%y%m%d")) for i in c.index], "c": [num(x, 4 if x < 20 else 2) for x in c]}

    for group, code, name, extra, t in ASSETS:
        df = frames.get(t)
        if df is None:
            continue
        c = df["Close"].dropna()
        if len(c) < 2:
            continue
        price, prev = float(c.iloc[-1]), float(c.iloc[-2])
        first = float(c.iloc[0])
        ytd = c[c.index.year == c.index[-1].year]
        y0 = float(ytd.iloc[0]) if len(ytd) else first
        d = 4 if price < 20 else 2
        quotes.append({
            "g": group, "code": code, "name": name, "x": extra,
            "price": num(price, d), "change": num(price - prev, d),
            "pct": num((price - prev) / prev * 100 if prev else 0),
            "ytd": num((price - y0) / y0 * 100 if y0 else 0),
            "y1": num((price - first) / first * 100 if first else 0),
            "hi": num(df["High"].max(), d), "lo": num(df["Low"].min(), d),
            "asof": c.index[-1].strftime("%Y-%m-%d"),
            "spark": [num(x, d) for x in c.iloc[-30:]],
        })
        hist[code] = series(df)
    for sym, _, _ in nifty:
        df = frames.get(sym + ".NS")
        if df is not None:
            hist[sym] = series(df)
    return quotes, hist


def news():
    items, seen = [], set()
    for cat, src, url in FEEDS:
        r = get(url)
        if r is None:
            continue
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError as e:
            log("bad feed", src, e)
            continue
        n = 0
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = it.findtext("pubDate") or ""
            if not title or not link.startswith("http"):
                continue
            key = title.lower()[:70]
            if key in seen:
                continue
            seen.add(key)
            try:
                ts = int(parsedate_to_datetime(pub).timestamp())
            except Exception:  # noqa: BLE001
                ts = int(time.time())
            source = src
            s = it.find("source")
            if s is not None and s.text and src.startswith("Google News"):
                source = s.text.strip()
                if title.endswith(" - " + source):
                    title = title[: -len(" - " + source)]
            items.append({"cat": cat, "src": source, "t": title[:220], "url": link, "ts": ts})
            n += 1
            if n >= 25:
                break
        log(f"news {src}: {n}")
    cutoff = time.time() - 3 * 86400
    items = [i for i in items if i["ts"] >= cutoff]
    items.sort(key=lambda i: -i["ts"])
    return items[:250]


def macro():
    out = {c: {"name": n, "iso3": i3} for c, (i3, n) in COUNTRIES.items()}
    codes = ";".join(COUNTRIES)
    for key, ind in WB_INDICATORS.items():
        # The World Bank API sometimes answers with an error body, so try again
        # until at least one country comes back.
        for attempt in range(3):
            got = 0
            r = get(f"https://api.worldbank.org/v2/country/{codes}/indicator/{ind}",
                    params={"format": "json", "mrnev": 1, "per_page": 400})
            try:
                for row in r.json()[1] or []:
                    c = row["country"]["id"]
                    if c in out and row.get("value") is not None:
                        out[c][key] = num(row["value"], 2)
                        out[c][key + "_y"] = int(row["date"])
                        got += 1
            except Exception as e:  # noqa: BLE001
                log("world bank failed", key, e)
            if got:
                break
            time.sleep(5)
    year = datetime.now(IST).year
    for key, ind in IMF_INDICATORS.items():
        r = get(f"https://www.imf.org/external/datamapper/api/v1/{ind}")
        try:
            vals = r.json()["values"][ind]
            for c, (i3, _) in COUNTRIES.items():
                v = vals.get(i3, {})
                for y in range(year, year + 5):
                    if str(y) in v:
                        out[c][f"{key}{y}"] = num(v[str(y)], 1)
        except Exception as e:  # noqa: BLE001
            log("imf failed", key, e)
    return {"year": year, "countries": out}


def main():
    old = {}
    path = os.path.join(ROOT, "world.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    quotes, hist = quotes_and_history()
    feed = news()
    # Economy data changes a few times a year: refresh it once a day.
    eco = old.get("macro")
    # Refetch once a day, or sooner if any indicator came back empty last time
    gaps = bool(eco) and any(not any(v.get(k) is not None for v in eco["countries"].values())
                             for k in list(WB_INDICATORS) + [f"fgrowth{eco['year'] + 4}"])
    if not eco or gaps or old.get("macro_day") != datetime.now(IST).strftime("%Y-%m-%d"):
        eco = macro() or eco
    world = {
        "updated": datetime.now(IST).strftime("%Y-%m-%dT%H:%M+05:30"),
        "source": "Yahoo Finance (via yfinance), World Bank, IMF, public RSS headlines. Prices may be delayed.",
        "quotes": quotes or old.get("quotes", []),
        "news": feed or old.get("news", []),
        "macro": eco,
        "macro_day": datetime.now(IST).strftime("%Y-%m-%d"),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(world, f, ensure_ascii=False, separators=(",", ":"))
    if hist:
        with open(os.path.join(ROOT, "hist.json"), "w", encoding="utf-8") as f:
            json.dump({"updated": world["updated"], "s": hist}, f, separators=(",", ":"))
    log(f"wrote world.json: {len(world['quotes'])} quotes, {len(world['news'])} headlines; hist {len(hist)} series")


if __name__ == "__main__":
    main()
