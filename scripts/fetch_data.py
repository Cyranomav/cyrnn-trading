"""
CYRNN TRADING - automatic market data fetcher.

Downloads Indian and global market data from Yahoo Finance (via yfinance)
and writes ../data.json, which index.html reads. Read-only data: this script
never places orders or touches any broker account.

Run locally:   pip install yfinance pandas requests && python scripts/fetch_data.py
On GitHub:     .github/workflows/update-data.yml runs it every 15 minutes in market hours.
"""
import io
import json
import math
import os
import sys
import time
from datetime import datetime, timezone, timedelta

import pandas as pd
import requests
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data.json")
IST = timezone(timedelta(hours=5, minutes=30))

INDICES = [
    ("NIFTY50", "NIFTY 50", "^NSEI"),
    ("SENSEX", "SENSEX", "^BSESN"),
    ("BANKNIFTY", "NIFTY BANK", "^NSEBANK"),
    ("NIFTYNEXT50", "NIFTY NEXT 50", "^NSMIDCP"),
    ("NIFTYIT", "NIFTY IT", "^CNXIT"),
    ("INDIAVIX", "INDIA VIX", "^INDIAVIX"),
]

SECTORS = [
    ("Bank", "^NSEBANK"),
    ("IT", "^CNXIT"),
    ("Auto", "^CNXAUTO"),
    ("Pharma", "^CNXPHARMA"),
    ("FMCG", "^CNXFMCG"),
    ("Metal", "^CNXMETAL"),
    ("Energy", "^CNXENERGY"),
    ("Realty", "^CNXREALTY"),
    ("PSU Bank", "^CNXPSUBANK"),
    ("Media", "^CNXMEDIA"),
    ("Infra", "^CNXINFRA"),
    ("Financial Services", "NIFTY_FIN_SERVICE.NS"),
]

GLOBAL = [
    ("S&P 500", "New York", 40.71, -74.01, "^GSPC"),
    ("Nasdaq", "New York", 40.71, -74.01, "^IXIC"),
    ("FTSE 100", "London", 51.51, -0.13, "^FTSE"),
    ("DAX", "Frankfurt", 50.11, 8.68, "^GDAXI"),
    ("Nikkei 225", "Tokyo", 35.68, 139.69, "^N225"),
    ("Hang Seng", "Hong Kong", 22.32, 114.17, "^HSI"),
    ("Shanghai Composite", "Shanghai", 31.23, 121.47, "000001.SS"),
    ("NIFTY 50", "Mumbai", 19.08, 72.88, "^NSEI"),
]

COMMODITIES = [
    ("US dollar", "₹ per $", "USDINR=X"),
    ("Euro", "₹ per €", "EURINR=X"),
    ("Gold", "$ per oz", "GC=F"),
    ("Silver", "$ per oz", "SI=F"),
    ("Brent crude", "$ per barrel", "BZ=F"),
]

# Used only if NSE's official list can't be downloaded. Symbols that no
# longer trade are skipped automatically.
FALLBACK_NIFTY50 = [
    ("ADANIENT", "Adani Enterprises", "Metals & Mining"), ("ADANIPORTS", "Adani Ports", "Services"),
    ("APOLLOHOSP", "Apollo Hospitals", "Healthcare"), ("ASIANPAINT", "Asian Paints", "Consumer Durables"),
    ("AXISBANK", "Axis Bank", "Financial Services"), ("BAJAJ-AUTO", "Bajaj Auto", "Automobile"),
    ("BAJFINANCE", "Bajaj Finance", "Financial Services"), ("BAJAJFINSV", "Bajaj Finserv", "Financial Services"),
    ("BEL", "Bharat Electronics", "Capital Goods"), ("BHARTIARTL", "Bharti Airtel", "Telecommunication"),
    ("CIPLA", "Cipla", "Healthcare"), ("COALINDIA", "Coal India", "Oil Gas & Fuels"),
    ("DRREDDY", "Dr. Reddy's", "Healthcare"), ("EICHERMOT", "Eicher Motors", "Automobile"),
    ("ETERNAL", "Eternal", "Consumer Services"), ("GRASIM", "Grasim", "Construction Materials"),
    ("HCLTECH", "HCL Tech", "Information Technology"), ("HDFCBANK", "HDFC Bank", "Financial Services"),
    ("HDFCLIFE", "HDFC Life", "Financial Services"), ("HINDALCO", "Hindalco", "Metals & Mining"),
    ("HINDUNILVR", "Hindustan Unilever", "FMCG"), ("ICICIBANK", "ICICI Bank", "Financial Services"),
    ("INDIGO", "InterGlobe Aviation", "Services"), ("INFY", "Infosys", "Information Technology"),
    ("ITC", "ITC", "FMCG"), ("JIOFIN", "Jio Financial", "Financial Services"),
    ("JSWSTEEL", "JSW Steel", "Metals & Mining"), ("KOTAKBANK", "Kotak Mahindra Bank", "Financial Services"),
    ("LT", "Larsen & Toubro", "Construction"), ("M&M", "Mahindra & Mahindra", "Automobile"),
    ("MARUTI", "Maruti Suzuki", "Automobile"), ("MAXHEALTH", "Max Healthcare", "Healthcare"),
    ("NESTLEIND", "Nestle India", "FMCG"), ("NTPC", "NTPC", "Power"),
    ("ONGC", "ONGC", "Oil Gas & Fuels"), ("POWERGRID", "Power Grid", "Power"),
    ("RELIANCE", "Reliance Industries", "Oil Gas & Fuels"), ("SBILIFE", "SBI Life", "Financial Services"),
    ("SBIN", "State Bank of India", "Financial Services"), ("SHRIRAMFIN", "Shriram Finance", "Financial Services"),
    ("SUNPHARMA", "Sun Pharma", "Healthcare"), ("TATACONSUM", "Tata Consumer", "FMCG"),
    ("TMPV", "Tata Motors PV", "Automobile"), ("TATASTEEL", "Tata Steel", "Metals & Mining"),
    ("TCS", "TCS", "Information Technology"), ("TECHM", "Tech Mahindra", "Information Technology"),
    ("TITAN", "Titan", "Consumer Durables"), ("TRENT", "Trent", "Consumer Services"),
    ("ULTRACEMCO", "UltraTech Cement", "Construction Materials"), ("WIPRO", "Wipro", "Information Technology"),
]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def nifty50_list():
    url = "https://archives.nseindia.com/content/indices/ind_nifty50list.csv"
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (CYRNN data bot)"})
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        rows = [(str(s).strip(), str(n).strip(), str(i).strip())
                for s, n, i in zip(df["Symbol"], df["Company Name"], df["Industry"])]
        if len(rows) >= 45:
            log(f"NIFTY 50 list from NSE: {len(rows)} stocks")
            return rows
    except Exception as e:  # noqa: BLE001
        log("NSE list unavailable, using built-in list:", e)
    return FALLBACK_NIFTY50


def num(x, d=2):
    try:
        x = float(x)
        return None if math.isnan(x) or math.isinf(x) else round(x, d)
    except Exception:  # noqa: BLE001
        return None


def download(tickers, period="1y"):
    """Return {ticker: DataFrame} with retries; missing tickers are left out."""
    out = {}
    for attempt in range(3):
        try:
            data = yf.download(tickers, period=period, interval="1d", group_by="ticker",
                               auto_adjust=False, threads=True, progress=False)
            break
        except Exception as e:  # noqa: BLE001
            log("download failed, retrying:", e)
            time.sleep(5 * (attempt + 1))
    else:
        return out
    for t in tickers:
        try:
            df = data[t] if isinstance(data.columns, pd.MultiIndex) else data
            df = df.dropna(subset=["Close"])
            if len(df) >= 2:
                out[t] = df
        except Exception:  # noqa: BLE001
            log("no data for", t)
    return out


def quote(df):
    close = df["Close"]
    price, prev = float(close.iloc[-1]), float(close.iloc[-2])
    return {
        "price": num(price),
        "prev": num(prev),
        "change": num(price - prev),
        "pct": num((price - prev) / prev * 100 if prev else 0),
        "high52": num(df["High"].max()),
        "low52": num(df["Low"].min()),
        "volume": int(df["Volume"].iloc[-1]) if "Volume" in df and not pd.isna(df["Volume"].iloc[-1]) else None,
    }


def patch_last_session(frames, tickers):
    """Yahoo sometimes leaves the latest daily bar of a stock empty while the
    session's price sits in the quote. If a stock ends a day behind NIFTY,
    add the missing session from the live quote so every number is for the same day."""
    ref = frames.get("^NSEI")
    if ref is None:
        return
    last = ref.index[-1].date()
    for t in tickers:
        df = frames.get(t)
        if df is None or df.index[-1].date() >= last:
            continue
        try:
            fi = yf.Ticker(t).fast_info
            price = float(fi["last_price"])
            row = {"Open": float(fi.get("open") or price), "High": float(fi.get("day_high") or price),
                   "Low": float(fi.get("day_low") or price), "Close": price, "Adj Close": price,
                   "Volume": float(fi.get("last_volume") or 0)}
            frames[t] = pd.concat([df, pd.DataFrame([row], index=[ref.index[-1]])])
            log("patched latest session for", t)
        except Exception as e:  # noqa: BLE001
            log("could not patch", t, e)


def main():
    stocks_meta = nifty50_list()
    stock_tickers = [s + ".NS" for s, _, _ in stocks_meta]
    other = sorted({t for *_, t in INDICES} | {t for _, t in SECTORS} | {g[4] for g in GLOBAL} | {t for *_, t in COMMODITIES})
    frames = download(other + stock_tickers)
    log(f"got {len(frames)} of {len(other) + len(stock_tickers)} tickers")
    patch_last_session(frames, stock_tickers)

    indices = []
    for key, name, t in INDICES:
        if t in frames:
            q = quote(frames[t])
            q.update(key=key, name=name, spark=[num(v) for v in frames[t]["Close"].tail(30)])
            indices.append(q)

    history = {}
    for key, _, t in INDICES:
        if t in frames:
            df = frames[t]
            history[key] = [[d.strftime("%Y-%m-%d"), num(r["Open"]), num(r["High"]), num(r["Low"]), num(r["Close"]),
                             int(r["Volume"]) if not pd.isna(r.get("Volume")) else 0]
                            for d, r in df.iterrows()]

    monthly = []
    try:
        long = download(["^NSEI"], period="6y").get("^NSEI")
        if long is not None:
            close = long["Close"]
            try:
                m = close.resample("ME").last()
            except ValueError:
                m = close.resample("M").last()
            monthly = [[d.strftime("%Y-%m"), num(v)] for d, v in m.dropna().items()]
    except Exception as e:  # noqa: BLE001
        log("monthly history failed:", e)

    sectors = [{"name": n, "pct": quote(frames[t])["pct"]} for n, t in SECTORS if t in frames]
    world = []
    for name, city, lat, lon, t in GLOBAL:
        if t in frames:
            q = quote(frames[t])
            world.append({"name": name, "city": city, "lat": lat, "lon": lon, "price": q["price"], "pct": q["pct"]})
    comm = []
    for name, unit, t in COMMODITIES:
        if t in frames:
            q = quote(frames[t])
            comm.append({"name": name, "unit": unit, "price": q["price"], "pct": q["pct"]})

    stocks = []
    for (sym, name, sector), t in zip(stocks_meta, stock_tickers):
        if t in frames:
            df = frames[t]
            q = quote(df)
            last = df.iloc[-1]
            q.update(sym=sym, name=name, sector=sector,
                     open=num(last["Open"]), dayHigh=num(last["High"]), dayLow=num(last["Low"]),
                     value=num((q["price"] or 0) * (q["volume"] or 0), 0),
                     spark=[num(v) for v in df["Close"].tail(60)])
            stocks.append(q)

    adv = sum(1 for s in stocks if (s["pct"] or 0) > 0)
    dec = sum(1 for s in stocks if (s["pct"] or 0) < 0)

    if not indices and not stocks:
        log("No data downloaded; keeping the previous data.json")
        sys.exit(1)

    payload = {
        "updated": datetime.now(IST).isoformat(timespec="minutes"),
        "sample": False,
        "source": "Yahoo Finance via yfinance; NIFTY 50 list from NSE. Exchange data may be delayed.",
        "indices": indices,
        "history": history,
        "monthly": monthly,
        "sectors": sectors,
        "global": world,
        "commodities": comm,
        "stocks": stocks,
        "breadth": {"adv": adv, "dec": dec, "unch": len(stocks) - adv - dec},
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    log(f"wrote {OUT}: {len(indices)} indices, {len(stocks)} stocks")


if __name__ == "__main__":
    main()
