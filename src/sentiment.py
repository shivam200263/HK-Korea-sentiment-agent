"""Batch-classify posts/news with Gemini (free tier) into structured JSON."""
import json
import time

import pandas as pd
import requests

from .util import log

CLASS_COLS = ["sentiment", "direction", "position", "levels", "language"]
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PROMPT = (
    "You classify short finance texts (Chinese, Korean or English) about a named stock. "
    "Return a JSON array with one object per input item, same ids: "
    '{"id": int, "sentiment": float -1..1 (bullish positive), '
    '"direction": "up"|"down"|"neutral" (price move the author expects), '
    '"position": "long"|"short"|"none" (only if the author says they hold or are taking that position), '
    '"levels": [numbers] (price levels mentioned as support, resistance or targets; [] if none), '
    '"language": ISO 639-1 code}. Output JSON only.\n\nItems:\n'
)


def _call(payload, cfg, key):
    body = {"contents": [{"parts": [{"text": PROMPT + json.dumps(payload, ensure_ascii=False)}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    for attempt in range(4):
        try:
            r = requests.post(URL.format(model=cfg["model"]), json=body,
                              headers={"x-goog-api-key": key}, timeout=90)
            if r.status_code in (429, 500, 503):
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(text)
            return data.get("results", []) if isinstance(data, dict) else data
        except Exception as e:
            log.warning("gemini: attempt %d failed (%s)", attempt + 1, e)
            time.sleep(3)
    return []


def _clean(o):
    try:
        s = max(-1.0, min(1.0, float(o.get("sentiment"))))
    except Exception:
        s = None
    d = o.get("direction") if o.get("direction") in ("up", "down", "neutral") else "neutral"
    p = o.get("position") if o.get("position") in ("long", "short", "none") else "none"
    lv = [float(x) for x in (o.get("levels") or []) if isinstance(x, (int, float))]
    return s, d, p, json.dumps(lv), str(o.get("language") or "")[:5]


def classify(df, text_col, names, cfg, key):
    """df needs a 'ticker' column and text_col. Returns df + CLASS_COLS (NaN sentiment if a batch failed)."""
    out = df.reset_index(drop=True).copy()
    for c in CLASS_COLS:
        out[c] = None
    bs, ok = cfg["batch_size"], 0
    for i in range(0, len(out), bs):
        idx = list(range(i, min(i + bs, len(out))))
        payload = [{"id": j, "stock": names.get(out.at[j, "ticker"], out.at[j, "ticker"]),
                    "text": str(out.at[j, text_col])[:500]} for j in idx]
        for o in _call(payload, cfg, key):
            try:
                j = int(o["id"])
                if j in idx:
                    out.loc[j, CLASS_COLS] = _clean(o)
                    ok += 1
            except Exception:
                continue
        time.sleep(cfg.get("sleep_seconds", 4))
    out["sentiment"] = pd.to_numeric(out["sentiment"], errors="coerce")
    log.info("gemini: classified %d/%d items", ok, len(out))
    return out
