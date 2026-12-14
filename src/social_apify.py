"""Social posts from Apify actors. Actor IDs, inputs and field names come from config.yaml."""
import hashlib

import pandas as pd

from .util import dig, log, num, to_utc

COLS = ["post_id", "exchange", "source", "ticker", "ts_utc", "text",
        "likes", "reposts", "views", "author", "author_followers"]


def _subst(obj, mapping):
    if isinstance(obj, str):
        for k, v in mapping.items():
            obj = obj.replace("{" + k + "}", str(v))
        return obj
    if isinstance(obj, list):
        return [_subst(x, mapping) for x in obj]
    if isinstance(obj, dict):
        return {k: _subst(v, mapping) for k, v in obj.items()}
    return obj


def _normalize(item, src, tz):
    fm = src["field_map"]
    text = dig(item, fm.get("text"))
    ts = to_utc(dig(item, fm.get("timestamp")), naive_tz=src.get("naive_tz", tz))
    if not text or pd.isna(ts):
        return None
    author = dig(item, fm.get("author"))
    return {  # only public handle + follower count are kept; null where the site gives nothing
        "ts_utc": ts, "text": str(text),
        "likes": num(dig(item, fm.get("likes"))), "reposts": num(dig(item, fm.get("reposts"))),
        "views": num(dig(item, fm.get("views"))),
        "author": str(author) if author is not None else None,
        "author_followers": num(dig(item, fm.get("followers"))),
    }


def _match(text, tickers_cfg):
    low = text.lower()
    return [t["ticker"] for t in tickers_cfg
            if any(a.lower() in low for a in t.get("aliases", []) + [t["name"], t["code"]])]


def fetch_social(ex_key, ex_cfg, token, days):
    from apify_client import ApifyClient

    client = ApifyClient(token)
    tz, tickers = ex_cfg["timezone"], ex_cfg["tickers"]
    cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
    rows, stats = [], {}
    for src in ex_cfg["social"]:
        name, got = src["name"], 0
        try:
            if "TODO" in str(src["actor_id"]):
                raise RuntimeError("actor_id not set in config.yaml")
            if src.get("scope", "ticker") == "ticker":
                jobs = [(t, _subst(src["run_input"], {"name": t["name"], "ticker": t["ticker"],
                                                      "code": t["code"], "query": t["query"]})) for t in tickers]
            else:
                jobs = [(None, src["run_input"])]
            for t, run_input in jobs:
                try:
                    run = client.actor(src["actor_id"]).call(run_input=run_input,
                                                             timeout_secs=src.get("timeout_secs", 300))
                    if not run:
                        continue
                    items = list(client.dataset(run["defaultDatasetId"]).iterate_items(limit=src.get("max_items", 300)))
                except Exception as e:
                    log.warning("social: %s %s run failed (%s)", name, t["ticker"] if t else "", e)
                    continue
                for it in items:
                    p = _normalize(it, src, tz)
                    if p is None or p["ts_utc"] < cutoff:
                        continue
                    for tk in ([t["ticker"]] if t else _match(p["text"], tickers)):
                        pid = hashlib.sha1(f"{name}|{p['ts_utc']}|{p['text'][:200]}".encode()).hexdigest()[:16]
                        rows.append({**p, "post_id": pid, "exchange": ex_key, "source": name, "ticker": tk})
                        got += 1
        except Exception as e:  # source skipped and logged, never fatal
            log.warning("social: source %s skipped (%s)", name, e)
        stats[name] = got
        log.info("social: source %s returned %d posts", name, got)
    df = pd.DataFrame(rows, columns=COLS).drop_duplicates(["post_id", "ticker"]).reset_index(drop=True)
    return df, stats
