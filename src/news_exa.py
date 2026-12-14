"""Recent news per asset via the Exa search API."""
import pandas as pd
import requests

from .util import log, to_utc

URL = "https://api.exa.ai/search"
COLS = ["ticker", "ts_utc", "title", "text", "url"]


def fetch_news(tickers_cfg, api_key, lookback_days, per_ticker):
    start = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    rows = []
    for t in tickers_cfg:
        body = {
            "query": f"{t['name']} ({t['ticker']}) stock news",
            "numResults": per_ticker,
            "type": "auto",
            "category": "news",
            "startPublishedDate": start,
            "contents": {"text": {"maxCharacters": 800}},
        }
        try:
            r = requests.post(URL, json=body, headers={"x-api-key": api_key}, timeout=60)
            r.raise_for_status()
            res = r.json().get("results", [])
        except Exception as e:  # skipped + logged, never fatal
            log.warning("exa: %s skipped (%s)", t["ticker"], e)
            continue
        n = 0
        for it in res:
            ts = to_utc(it.get("publishedDate"))
            if pd.isna(ts) or not it.get("url"):
                continue
            rows.append({"ticker": t["ticker"], "ts_utc": ts, "title": it.get("title") or "",
                         "text": (it.get("text") or "")[:800], "url": it["url"]})
            n += 1
        log.info("exa: %s returned %d articles", t["ticker"], n)
    return pd.DataFrame(rows, columns=COLS).drop_duplicates(["ticker", "url"]).reset_index(drop=True)
