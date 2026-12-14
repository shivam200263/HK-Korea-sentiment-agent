"""Support/resistance from price, compared with levels the crowd mentions."""
import json

import numpy as np


def computed_levels(px, window=20):
    """px: one ticker's bars sorted by date."""
    w = px.tail(window)
    last = px.iloc[-1]
    h, l, c = float(last.high), float(last.low), float(last.close)
    p = (h + l + c) / 3
    return {"support_20d": float(w.low.min()), "resistance_20d": float(w.high.max()),
            "pivot": p, "s1": 2 * p - h, "r1": 2 * p - l}


def crowd_levels(levels_json_series, price):
    """Median crowd support (mentioned levels 25% below..price) and resistance (price..25% above)."""
    vals = []
    for s in levels_json_series.dropna():
        try:
            vals += [float(x) for x in json.loads(s)]
        except Exception:
            pass
    sup = [v for v in vals if 0.75 * price <= v < price]
    res = [v for v in vals if price < v <= 1.25 * price]
    return (float(np.median(sup)) if sup else None, float(np.median(res)) if res else None,
            len(sup), len(res))


def compare(crowd, computed, tol_pct):
    if crowd is None:
        return "no crowd level"
    return "agrees" if abs(crowd - computed) / computed * 100 <= tol_pct else "differs"
