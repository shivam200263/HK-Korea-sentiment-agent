"""Daily price bars from yfinance (live) or data/sample (sample mode)."""
import pandas as pd

from .util import ROOT, log

COLS = ["ticker", "date", "open", "high", "low", "close", "volume"]


def fetch_live(tickers, period):
    import yfinance as yf

    frames = []
    for t in tickers:
        try:
            h = yf.Ticker(t).history(period=period, interval="1d", auto_adjust=False)
            if h.empty:
                log.warning("prices: no data for %s", t)
                continue
            h = h.reset_index()
            h["date"] = pd.to_datetime(h["Date"]).dt.tz_localize(None).dt.normalize()
            h = h.rename(columns=str.lower)
            h["ticker"] = t
            frames.append(h[COLS].dropna(subset=["close"]))
            log.info("prices: %s %d bars", t, len(frames[-1]))
        except Exception as e:  # a failing ticker is skipped, never fatal
            log.warning("prices: %s skipped (%s)", t, e)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS)


def get_prices(ex_key, ex_cfg, period, sample):
    tickers = [t["ticker"] for t in ex_cfg["tickers"]]
    if sample:
        df = pd.read_csv(ROOT / "data/sample/prices.csv", parse_dates=["date"])
        return df[df.ticker.isin(tickers)].reset_index(drop=True)
    df = fetch_live(tickers, period)
    if not df.empty:
        df.to_csv(ROOT / f"data/live/{ex_key}_prices.csv", index=False)
    return df
