"""
CYRNN TERMINAL - fundamentals and central-bank fetcher (runs once a day).

Writes fund.json, which terminal.html reads for these functions:
  FA    financial statements and ratios      RV    peer comparison
  DVD   dividends                            ANR   analyst consensus
  EVTS  earnings calendar                    OWN   ownership
  MGMT  company officers                     EQS   fundamental screen filters
  CBR   central bank policy rates

Sources: Yahoo Finance via yfinance (company data for the NIFTY 50) and the
BIS central bank policy rate dataset (WS_CBPOL). Read-only: this script never
logs in to a broker and never places orders.

Run locally:  pip install yfinance pandas requests && python scripts/fetch_fund.py
"""
import csv
import io
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta

import requests
import yfinance as yf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_data import num, nifty50_list, log  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (CYRNN data bot; +https://cyranomav.github.io/cyrnn-trading/)"}

# BIS country codes -> display name (policy rate dataset)
CB_NAMES = {
    "IN": ("India", "Reserve Bank of India"), "US": ("United States", "Federal Reserve"),
    "XM": ("Euro area", "European Central Bank"), "GB": ("United Kingdom", "Bank of England"),
    "JP": ("Japan", "Bank of Japan"), "CN": ("China", "People's Bank of China"),
    "CA": ("Canada", "Bank of Canada"), "AU": ("Australia", "Reserve Bank of Australia"),
    "CH": ("Switzerland", "Swiss National Bank"), "KR": ("South Korea", "Bank of Korea"),
    "BR": ("Brazil", "Central Bank of Brazil"), "RU": ("Russia", "Bank of Russia"),
    "MX": ("Mexico", "Bank of Mexico"), "ID": ("Indonesia", "Bank Indonesia"),
    "TR": ("Turkey", "Central Bank of Turkey"), "SA": ("Saudi Arabia", "Saudi Central Bank"),
    "ZA": ("South Africa", "South African Reserve Bank"), "SE": ("Sweden", "Riksbank"),
    "NO": ("Norway", "Norges Bank"), "NZ": ("New Zealand", "Reserve Bank of New Zealand"),
    "PL": ("Poland", "National Bank of Poland"), "TH": ("Thailand", "Bank of Thailand"),
    "MY": ("Malaysia", "Bank Negara Malaysia"), "PH": ("Philippines", "Bangko Sentral ng Pilipinas"),
    "AR": ("Argentina", "Central Bank of Argentina"), "CL": ("Chile", "Central Bank of Chile"),
    "CO": ("Colombia", "Bank of the Republic"), "IL": ("Israel", "Bank of Israel"),
    "HK": ("Hong Kong", "Hong Kong Monetary Authority"), "DK": ("Denmark", "Danmarks Nationalbank"),
}


def pick(info, key, d=2, scale=1.0):
    v = info.get(key)
    return num(v * scale, d) if isinstance(v, (int, float)) else None


def series_rows(df, rows, cols=8):
    """Turn a yfinance statement (rows x dates) into {"d": [...], row: [...]}."""
    out = {"d": []}
    if df is None or getattr(df, "empty", True):
        return out
    df = df.iloc[:, :cols].iloc[:, ::-1]  # oldest first
    out["d"] = [c.strftime("%Y-%m-%d") for c in df.columns]
    for names, key in rows:
        # Yahoo labels rows differently for some companies, so try each name in turn
        for name in ([names] if isinstance(names, str) else names):
            if name in df.index and df.loc[name].notna().any():
                out[key] = [num(v, 2) for v in df.loc[name].tolist()]
                break
    return out


def company(sym):
    t = yf.Ticker(sym + ".NS")
    info = {}
    try:
        info = t.info or {}
    except Exception as e:  # noqa: BLE001
        log(sym, "info failed:", e)
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    rec = {
        "mcap": pick(info, "marketCap", 0),
        "pe": pick(info, "trailingPE"), "fpe": pick(info, "forwardPE"),
        "pb": pick(info, "priceToBook"), "eps": pick(info, "trailingEps"),
        "bv": pick(info, "bookValue"), "beta": pick(info, "beta"),
        "roe": pick(info, "returnOnEquity", 2, 100), "roa": pick(info, "returnOnAssets", 2, 100),
        # Yahoo gives debt/equity as a percentage (35 = 0.35x); store it as a ratio
        "de": pick(info, "debtToEquity", 2, 0.01),
        "npm": pick(info, "profitMargins", 2, 100), "opm": pick(info, "operatingMargins", 2, 100),
        "revg": pick(info, "revenueGrowth", 2, 100), "epsg": pick(info, "earningsGrowth", 2, 100),
        "cr": pick(info, "currentRatio"), "evebitda": pick(info, "enterpriseToEbitda"),
        "rev": pick(info, "totalRevenue", 0), "ebitda": pick(info, "ebitda", 0),
        "debt": pick(info, "totalDebt", 0), "cash": pick(info, "totalCash", 0),
        "fcf": pick(info, "freeCashflow", 0),
        "ins": pick(info, "heldPercentInsiders", 2, 100), "inst": pick(info, "heldPercentInstitutions", 2, 100),
        "rk": info.get("recommendationKey"), "rm": pick(info, "recommendationMean"),
        "na": info.get("numberOfAnalystOpinions"),
        "tmean": pick(info, "targetMeanPrice"), "thigh": pick(info, "targetHighPrice"),
        "tlow": pick(info, "targetLowPrice"),
        "about": (info.get("longBusinessSummary") or "")[:900],
        "web": info.get("website"), "emp": info.get("fullTimeEmployees"),
        "city": info.get("city"), "ind": info.get("industry"),
        "officers": [{"n": o.get("name"), "t": o.get("title"), "a": o.get("age")}
                     for o in (info.get("companyOfficers") or [])[:10] if o.get("name")],
    }
    try:
        rec["q"] = series_rows(t.quarterly_income_stmt,
                               [(["Total Revenue", "Operating Revenue", "Total Revenues"], "rev"), (["Net Income", "Net Income Common Stockholders"], "ni"), (["Diluted EPS", "Basic EPS"], "eps")])
    except Exception as e:  # noqa: BLE001
        log(sym, "quarterly failed:", e)
    try:
        rec["a"] = series_rows(t.income_stmt,
                               [(["Total Revenue", "Operating Revenue", "Total Revenues"], "rev"), (["Net Income", "Net Income Common Stockholders"], "ni"), (["Diluted EPS", "Basic EPS"], "eps")], 4)
    except Exception as e:  # noqa: BLE001
        log(sym, "annual failed:", e)
    try:
        # Earnings surprises: analysts' EPS estimate vs reported EPS, last 8 results
        ed = t.get_earnings_dates(limit=12)
        if ed is not None and len(ed):
            rows = []
            for i, r in ed.iterrows():
                rep = r.get("Reported EPS")
                if rep is None or rep != rep:  # skip future dates (NaN)
                    continue
                rows.append([i.strftime("%Y-%m-%d"), num(r.get("EPS Estimate"), 2), num(rep, 2),
                             num(r.get("Surprise(%)"), 2)])
            rec["ern"] = rows[:8]
    except Exception as e:  # noqa: BLE001
        log(sym, "earnings dates failed:", e)
    try:
        bs = t.balance_sheet
        if bs is not None and not bs.empty and "Stockholders Equity" in bs.index:
            rec["eq"] = num(bs.loc["Stockholders Equity"].iloc[0], 0)
    except Exception as e:  # noqa: BLE001
        log(sym, "balance sheet failed:", e)
    try:
        dv = t.dividends
        if dv is not None and len(dv):
            rec["div"] = [[i.strftime("%Y-%m-%d"), num(v, 2)] for i, v in dv.iloc[-16:].items()]
            cut = dv.index[-1] - timedelta(days=365)
            last12 = float(dv[dv.index > cut].sum())
            if price:
                rec["dy"] = num(last12 / price * 100, 2)
            rec["dps"] = num(last12, 2)
    except Exception as e:  # noqa: BLE001
        log(sym, "dividends failed:", e)
    try:
        cal = t.calendar or {}
        ed = cal.get("Earnings Date") or []
        if ed:
            rec["next"] = str(ed[0])[:10]
        if cal.get("Ex-Dividend Date"):
            rec["exdiv"] = str(cal["Ex-Dividend Date"])[:10]
    except Exception as e:  # noqa: BLE001
        log(sym, "calendar failed:", e)
    return rec


def policy_rates():
    """Latest policy rate for each central bank, plus the value a year earlier."""
    start = (datetime.now(IST) - timedelta(days=430)).strftime("%Y-%m")
    url = f"https://stats.bis.org/api/v1/data/WS_CBPOL/M.?startPeriod={start}&format=csv"
    try:
        r = requests.get(url, timeout=40, headers=UA)
        r.raise_for_status()
    except Exception as e:  # noqa: BLE001
        log("BIS policy rates failed:", e)
        return []
    rows = list(csv.DictReader(io.StringIO(r.text)))
    if not rows:
        return []
    keys = {k.upper(): k for k in rows[0]}
    ka, kt, kv = keys.get("REF_AREA"), keys.get("TIME_PERIOD"), keys.get("OBS_VALUE")
    if not (ka and kt and kv):
        log("BIS: unexpected columns", list(rows[0])[:12])
        return []
    by = {}
    for row in rows:
        a = (row[ka] or "").split(":")[0].strip()
        try:
            by.setdefault(a, []).append((row[kt], float(row[kv])))
        except (TypeError, ValueError):
            continue
    out = []
    for a, obs in by.items():
        if a not in CB_NAMES or not obs:
            continue
        obs.sort()
        last_t, last_v = obs[-1]
        yr = [v for t, v in obs if t <= f"{int(last_t[:4]) - 1}{last_t[4:]}"]
        prev = [v for t, v in obs if t < last_t and v != last_v]
        country, bank = CB_NAMES[a]
        out.append({"c": a, "n": country, "b": bank, "r": num(last_v, 2), "t": last_t,
                    "y1": num(yr[-1], 2) if yr else None,
                    "chg": num(last_v - prev[-1], 2) if prev else 0,
                    "h": [num(v, 2) for _, v in obs[-13:]]})
    out.sort(key=lambda x: (x["c"] != "IN", x["n"]))
    log(f"BIS policy rates: {len(out)} central banks")
    return out


def main():
    path = os.path.join(ROOT, "fund.json")
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    stocks = {}
    for sym, name, ind in nifty50_list():
        try:
            rec = company(sym)
            rec["name"], rec["sector"] = name, ind
            stocks[sym] = rec
        except Exception as e:  # noqa: BLE001
            log(sym, "failed:", e)
            if sym in old.get("stocks", {}):
                stocks[sym] = old["stocks"][sym]
        time.sleep(0.6)
    log(f"fundamentals: {len(stocks)} companies")
    cb = policy_rates() or old.get("cb", [])
    fund = {
        "updated": datetime.now(IST).strftime("%Y-%m-%dT%H:%M+05:30"),
        "source": "Company data: Yahoo Finance via yfinance. Policy rates: BIS (WS_CBPOL).",
        "stocks": stocks if len(stocks) >= 10 else old.get("stocks", stocks),
        "cb": cb,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fund, f, ensure_ascii=False, separators=(",", ":"))
    log("wrote fund.json")


if __name__ == "__main__":
    main()
