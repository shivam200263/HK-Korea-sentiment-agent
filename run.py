"""CrowdWisdom HK/Korea sentiment pipeline.  Usage: python run.py --exchange HK --days 10"""
import argparse
import json
import re
import sys

import numpy as np
import pandas as pd

from src import levels, model, report
from src.prices import get_prices
from src.util import ROOT, load_config, load_env, log, missing_keys, setup_logging

DIR_SCORE = {"up": 1, "neutral": 0, "down": -1}
POST_COLS = ["post_id", "exchange", "source", "ticker", "ts_utc", "text", "likes", "reposts", "views",
             "author", "author_followers", "sentiment", "direction", "position", "levels", "language"]


def _read(path, **kw):
    return pd.read_csv(path, parse_dates=["ts_utc"], **kw) if path.exists() else None


def _utc(df):
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return df


def load_items(ex_key, ex_cfg, cfg, days, sample):
    """Return (posts, news, per-source stats) with sentiment columns attached."""
    names = {t["ticker"]: t["name"] for t in ex_cfg["tickers"]}
    tickers = list(names)
    if sample:
        posts = _utc(pd.read_csv(ROOT / "data/sample/posts.csv"))
        news = _utc(pd.read_csv(ROOT / "data/sample/news.csv"))
        posts = posts[(posts.exchange == ex_key) & posts.ticker.isin(tickers)]
        news = news[news.ticker.isin(tickers)]
        stats = posts.groupby("source").size().to_dict()
        return posts.reset_index(drop=True), news.reset_index(drop=True), stats

    from src.news_exa import fetch_news
    from src.sentiment import classify
    from src.social_apify import fetch_social
    import os

    live = ROOT / "data/live"
    # social: fetch, classify only unseen posts, accumulate history
    new_posts, stats = fetch_social(ex_key, ex_cfg, os.environ["APIFY_TOKEN"], days)
    old = pd.read_csv(live / f"{ex_key}_posts.csv") if (live / f"{ex_key}_posts.csv").exists() else pd.DataFrame(columns=POST_COLS)
    if len(old):
        old = _utc(old)
    if len(new_posts):
        seen = set(zip(old["post_id"], old["ticker"]))
        new_posts = new_posts[[k not in seen for k in zip(new_posts["post_id"], new_posts["ticker"])]]
    if len(new_posts):
        new_posts = classify(new_posts, "text", names, cfg["sentiment"], os.environ["GEMINI_API_KEY"])
    posts = pd.concat([old, new_posts], ignore_index=True) if len(new_posts) else old
    if len(posts):
        _utc(posts).to_csv(live / f"{ex_key}_posts.csv", index=False)
    # news
    fresh = fetch_news(ex_cfg["tickers"], os.environ["EXA_API_KEY"], cfg["news"]["lookback_days"], cfg["news"]["per_ticker"])
    oldn = pd.read_csv(live / f"{ex_key}_news.csv") if (live / f"{ex_key}_news.csv").exists() else pd.DataFrame()
    if len(oldn):
        oldn = _utc(oldn)
        fresh = fresh[[k not in set(zip(oldn["ticker"], oldn["url"])) for k in zip(fresh["ticker"], fresh["url"])]]
    if len(fresh):
        fresh["body"] = fresh["title"] + ". " + fresh["text"]
        fresh = classify(fresh, "body", names, cfg["sentiment"], os.environ["GEMINI_API_KEY"]).drop(columns="body")
    news = pd.concat([oldn, fresh], ignore_index=True) if len(fresh) else oldn
    if len(news):
        _utc(news).to_csv(live / f"{ex_key}_news.csv", index=False)
    return posts, news, stats


def build_rows(ex_cfg, prices, posts, news, preds, window_start, lcfg):
    rows = []
    for t in ex_cfg["tickers"]:
        tk = t["ticker"]
        px = prices[prices.ticker == tk].sort_values("date")
        if px.empty:
            continue
        price = float(px.iloc[-1].close)
        p = posts[(posts.ticker == tk) & (posts.ts_utc >= window_start)] if len(posts) else posts
        n = news[(news.ticker == tk) & (news.ts_utc >= window_start)] if len(news) else news
        items = pd.concat([p[["sentiment", "direction", "position", "levels"]],
                           n[["sentiment", "direction", "position", "levels"]]]) if len(p) + len(n) else pd.DataFrame(
            columns=["sentiment", "direction", "position", "levels"])
        items = items.dropna(subset=["sentiment"])
        sent = float(items.sentiment.mean()) if len(items) else None
        dscore = float(items.direction.map(DIR_SCORE).mean()) if len(items) else 0.0
        direction = "up" if dscore > 0.15 else "down" if dscore < -0.15 else "neutral"
        lng, sht = int((items.position == "long").sum()), int((items.position == "short").sum())
        position = "long" if lng > sht else "short" if sht > lng else "none"
        lv = levels.computed_levels(px, lcfg["window"])
        cs, cr, _, _ = levels.crowd_levels(items["levels"], price)
        pr = preds.loc[tk] if preds is not None and tk in preds.index else None
        rows.append({
            "ticker": tk, "name": t["name"], "price": price, "mentions": int(len(p)), "news_n": int(len(n)),
            "sentiment": sent, "direction": direction, "position": position, "long_posts": lng, "short_posts": sht,
            **lv, "crowd_support": cs, "crowd_resistance": cr,
            "sup_cmp": levels.compare(cs, lv["support_20d"], lcfg["crowd_agree_pct"]),
            "res_cmp": levels.compare(cr, lv["resistance_20d"], lcfg["crowd_agree_pct"]),
            "pred_price": float(pr.pred_price) if pr is not None else None,
            "pred_dir": pr.pred_dir if pr is not None else None,
            "p_up": float(pr.p_up) if pr is not None else None,
            "model_used": pr.model_used if pr is not None else None,
        })
    return rows


def process(ex_key, cfg, days, sample):
    ex_cfg = cfg["exchanges"][ex_key]
    prices = get_prices(ex_key, ex_cfg, cfg["price_period"], sample)
    if prices.empty:
        log.error("%s: no prices, skipping exchange", ex_key)
        return None
    posts, news, stats = load_items(ex_key, ex_cfg, cfg, days, sample)
    tz, close = ex_cfg["timezone"], ex_cfg["close_time"]
    news_d = model.daily_sentiment(news, prices, tz, close, "news") if len(news) else pd.DataFrame(columns=["ticker", "date", "news_sent", "news_n"])
    soc_d = model.daily_sentiment(posts, prices, tz, close, "social") if len(posts) else pd.DataFrame(columns=["ticker", "date", "social_sent", "social_n"])
    df = model.build_dataset(prices, news_d, soc_d)
    out = model.run_model(df, cfg["model"], cfg["seed"])
    ref = posts.ts_utc.max() if sample and len(posts) else pd.Timestamp.now(tz="UTC")
    rows = build_rows(ex_cfg, prices, posts, news, out["preds"], ref - pd.Timedelta(days=days), cfg["levels"])
    asof = str(prices.date.max().date())
    tag = "_SAMPLE" if sample else ""
    rep = ROOT / "reports"
    rep.mkdir(exist_ok=True)
    report.render(ex_key, ex_cfg, rows, prices, out, stats, sample, asof, rep / f"{ex_key}{tag}.html")
    (rep / f"{ex_key}{tag}.json").write_text(json.dumps(
        {"exchange": ex_key, "sample_data": sample, "as_of": asof, "tickers": rows,
         "validation": {"metrics": out["metrics"], "verdict": out["verdict"], "info": out["info"]},
         "source_post_counts": stats}, indent=2, default=lambda o: None if pd.isna(o) else float(o)))
    log.info("%s: report written (%d tickers). %s", ex_key, len(rows), out["verdict"])
    return report.validation_md(ex_key, out, sample)


def update_readme(blocks):
    p = ROOT / "README.md"
    txt = p.read_text(encoding="utf-8")
    new = "<!-- VALIDATION:START -->\n" + "\n".join(blocks) + "\n<!-- VALIDATION:END -->"
    p.write_text(re.sub(r"<!-- VALIDATION:START -->.*?<!-- VALIDATION:END -->", lambda _: new, txt, flags=re.S), encoding="utf-8")


def main():
    setup_logging()
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--exchange", default="ALL", help="HK, KR or ALL")
    ap.add_argument("--days", type=int, default=None, help="social window in days (default from config)")
    ap.add_argument("--sample", action="store_true", help="force sample data")
    ap.add_argument("--require-live", action="store_true", help="fail instead of falling back to sample data")
    a = ap.parse_args()
    cfg = load_config()
    days = a.days or cfg["social_days"]
    miss = missing_keys()
    sample = a.sample or bool(miss)
    if miss and not a.sample:
        if a.require_live:
            sys.exit(f"Missing environment variables: {', '.join(miss)}")
        log.warning("Missing keys %s: running on SAMPLE DATA (reports are labelled SAMPLE).", miss)
    ex = {"KOREA": "KR"}.get(a.exchange.upper(), a.exchange.upper())
    keys = list(cfg["exchanges"]) if ex == "ALL" else [ex]
    blocks = []
    for k in keys:
        if k not in cfg["exchanges"]:
            sys.exit(f"Unknown exchange {k}")
        try:
            md = process(k, cfg, days, sample)
            if md:
                blocks.append(md)
        except Exception:
            log.exception("%s failed", k)
    if blocks:
        (ROOT / "reports" / f"VALIDATION{'_SAMPLE' if sample else ''}.md").write_text("\n".join(blocks), encoding="utf-8")
        if not sample:
            update_readme(blocks)


if __name__ == "__main__":
    main()
