"""Generate SYNTHETIC sample data (data/sample/). Not real market data. Run: python -m src.sample_data
Sentiment is random and independent of prices by construction, so sample results never imply sentiment works."""
import json

import numpy as np
import pandas as pd

from .util import ROOT, load_config

REF = pd.Timestamp("2026-12-11 23:00", tz="UTC")  # fixed reference "now" for sample data
START = {"0700.HK": 500, "9988.HK": 90, "0005.HK": 95, "1299.HK": 80, "3690.HK": 120,
         "005930.KS": 80000, "000660.KS": 190000, "035420.KS": 200000, "005380.KS": 220000, "035720.KS": 45000}
# which fields each (assumed) source can provide; None-able fields are left null
CAPS = {"lihkg": ("likes",), "aastocks_forum": ("likes", "views"), "naver_finance_board": ("likes", "views"),
        "telegram_public": ("reposts", "views", "followers")}
TEXTS = ["[sample] bullish on {n}", "[sample] bearish on {n}, expect pullback", "[sample] {n} looks range-bound",
         "[sample] holding {n}, target {lv}", "[sample] shorting {n} below {lv}"]


def _classify(rng, price):
    s = float(np.clip(rng.normal(0, 0.5), -1, 1))
    d = "up" if s > 0.2 else "down" if s < -0.2 else "neutral"
    pos = rng.choice(["long", "short", "none"], p=[0.2, 0.1, 0.7])
    lv = [round(price * rng.uniform(0.93, 1.07), 2)] if rng.random() < 0.3 else []
    return s, d, str(pos), json.dumps(lv)


def main():
    cfg = load_config()
    rng = np.random.default_rng(cfg["seed"])
    days = pd.bdate_range(end=REF.tz_localize(None).normalize(), periods=520)
    prices, posts, news = [], [], []
    for ex_key, ex in cfg["exchanges"].items():
        for t in ex["tickers"]:
            tk = t["ticker"]
            r = rng.normal(0.0003, 0.018, len(days))
            close = START[tk] * np.exp(np.cumsum(r))
            open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.003, len(days)))
            hi = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, len(days))))
            lo = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, len(days))))
            vol = rng.lognormal(15, 0.4, len(days)).astype(int)
            prices.append(pd.DataFrame({"ticker": tk, "date": days, "open": open_, "high": hi,
                                        "low": lo, "close": close, "volume": vol}))
            last = float(close[-1])
            for _ in range(30):  # news over ~90 days
                ts = REF - pd.Timedelta(minutes=int(rng.integers(0, 90 * 24 * 60)))
                s, d, p, lv = _classify(rng, last)
                news.append({"ticker": tk, "ts_utc": ts, "title": f"[sample] headline about {t['name']}",
                             "text": "[sample] synthetic article text", "url": f"https://example.com/sample/{tk}/{len(news)}",
                             "sentiment": s, "direction": d, "position": "none", "levels": lv, "language": "en"})
            for src in ex["social"]:
                caps = CAPS.get(src["name"], ())
                for _ in range(int(rng.integers(10, 25))):
                    ts = REF - pd.Timedelta(minutes=int(rng.integers(0, 10 * 24 * 60)))
                    s, d, p, lv = _classify(rng, last)
                    lvl = json.loads(lv)
                    text = TEXTS[int(rng.integers(len(TEXTS)))].format(n=t["name"], lv=lvl[0] if lvl else "n/a")
                    posts.append({"post_id": f"s{len(posts)}", "exchange": ex_key, "source": src["name"], "ticker": tk,
                                  "ts_utc": ts, "text": text,
                                  "likes": int(rng.integers(0, 200)) if "likes" in caps else None,
                                  "reposts": int(rng.integers(0, 30)) if "reposts" in caps else None,
                                  "views": int(rng.integers(50, 5000)) if "views" in caps else None,
                                  "author": f"user{int(rng.integers(1, 400))}",
                                  "author_followers": int(rng.integers(100, 90000)) if "followers" in caps else None,
                                  "sentiment": s, "direction": d, "position": p, "levels": lv, "language": "en"})
    out = ROOT / "data/sample"
    pd.concat(prices).to_csv(out / "prices.csv", index=False)
    pd.DataFrame(posts).to_csv(out / "posts.csv", index=False)
    pd.DataFrame(news).to_csv(out / "news.csv", index=False)
    print("sample data written:", len(posts), "posts,", len(news), "news")


if __name__ == "__main__":
    main()
