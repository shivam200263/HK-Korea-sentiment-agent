"""Daily price bars: yfinance with retries, then Yahoo's chart API directly, then last saved file.
Sample mode reads data/sample instead."""
import time

import pandas as pd
import requests

from .util import ROOT, log

COLS = ["ticker", "date", "open", "high", "low", "close", "volume"]
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0 Safari/537.36"}


def _via_yfinance(t, period, tries=3):
    import yfinance as yf

    for i in range(tries):
        try:
            h = yf.Ticker(t).history(period=period, interval="1d", auto_adjust=False)
            if not h.empty:
                h = h.reset_index()
                h["date"] = pd.to_datetime(h["Date"]).dt.tz_localize(None).dt.normalize()
                h = h.rename(columns=str.lower)
                h["ticker"] = t
                return h[COLS]
        except Exception as e:
            log.warning("prices: yfinance %s try %d failed (%s)", t, i + 1, e)
        time.sleep(15 * (i + 1))
    return None


def _via_chart_api(t, period):
    for host in ("query1", "query2"):
        try:
            r = requests.get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{t}",
                             params={"range": period, "interval": "1d"}, headers=UA, timeout=30)
            if r.status_code != 200:
                log.warning("prices: chart API %s %s -> HTTP %s", host, t, r.status_code)
                continue
            res = r.json()["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            off = res["meta"].get("gmtoffset", 0)
            d = pd.to_datetime(res["timestamp"], unit="s") + pd.to_timedelta(off, unit="s")
            df = pd.DataFrame({"ticker": t, "date": d.normalize(), "open": q["open"], "high": q["high"],
                               "low": q["low"], "close": q["close"], "volume": q["volume"]})
            return df.dropna(subset=["close"])[COLS]
        except Exception as e:
            log.warning("prices: chart API %s %s failed (%s)", host, t, e)
        time.sleep(5)
    return None


def fetch_live(tickers, period):
    frames = []
    for t in tickers:
        df = _via_chart_api(t, period)   # works from GitHub runners; yfinance is rate-limited there
        if df is None:
            df = _via_yfinance(t, period, tries=1)
        if df is None or df.empty:
            log.warning("prices: %s skipped (all sources failed)", t)
        else:
            frames.append(df)
            log.info("prices: %s %d bars", t, len(df))
        time.sleep(1)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS)


def get_prices(ex_key, ex_cfg, period, sample):
    tickers = [t["ticker"] for t in ex_cfg["tickers"]]
    if sample:
        df = pd.read_csv(ROOT / "data/sample/prices.csv", parse_dates=["date"])
        return df[df.ticker.isin(tickers)].reset_index(drop=True)
    df = fetch_live(tickers, period)
    cache = ROOT / f"data/live/{ex_key}_prices.csv"
    if df.empty and cache.exists():
        log.warning("prices: live download failed, using last saved %s", cache.name)
        return pd.read_csv(cache, parse_dates=["date"])
    if not df.empty:
        df.to_csv(cache, index=False)
    return df
