"""Social posts from Apify actors. Actor IDs, inputs and field names come from config.yaml."""
import hashlib
import time

import pandas as pd
import requests

from .util import dig, log, num, to_utc

COLS = ["post_id", "exchange", "source", "ticker", "ts_utc", "text",
        "likes", "reposts", "views", "author", "author_followers"]


API = "https://api.apify.com/v2"


def _run_actor(actor_id, run_input, token, timeout_secs, limit, max_cost):
    """Start an actor run via the Apify REST API, wait for it, return its dataset items."""
    h = {"Authorization": f"Bearer {token}"}
    r = requests.post(f"{API}/acts/{actor_id.replace('/', '~')}/runs", json=run_input, headers=h,
                      params={"timeout": timeout_secs, "maxTotalChargeUsd": max_cost}, timeout=60)
    r.raise_for_status()
    run = r.json()["data"]
    deadline = time.time() + timeout_secs + 60
    while run["status"] in ("READY", "RUNNING") and time.time() < deadline:
        time.sleep(5)
        run = requests.get(f"{API}/actor-runs/{run['id']}", headers=h, timeout=60).json()["data"]
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"run {run['id']} ended with status {run['status']}")
    it = requests.get(f"{API}/datasets/{run['defaultDatasetId']}/items", headers=h,
                      params={"format": "json", "clean": "true", "limit": limit}, timeout=120)
    it.raise_for_status()
    return it.json()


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
                    items = _run_actor(src["actor_id"], run_input, token, src.get("timeout_secs", 300),
                                       src.get("max_items", 300), src.get("max_cost_usd", 1.0))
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
