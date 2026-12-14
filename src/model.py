"""Next-day (n+1) return/direction model with expanding-window walk-forward validation."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

PRICE_FEATS = ["ret_1", "ret_2", "ret_3", "vol_chg"]
SENT_FEATS = ["news_sent", "social_sent", "social_n_log"]


def _align_dates(ts_utc, dates, tz, close_time):
    """Map each timestamp to the first daily bar whose close it precedes (no look-ahead).
    Items after the last bar's close are attached to the last bar (usable for the live prediction only)."""
    local = ts_utc.dt.tz_convert(tz)
    h, m = map(int, close_time.split(":"))
    after = (local.dt.hour * 60 + local.dt.minute) > (h * 60 + m)
    d = local.dt.tz_localize(None).dt.normalize() + pd.to_timedelta(after.astype(int), unit="D")
    pos = np.searchsorted(dates.values, d.values.astype("datetime64[ns]"), side="left")
    return pd.DatetimeIndex(dates.values[np.clip(pos, 0, len(dates) - 1)])


def daily_sentiment(items, prices, tz, close_time, prefix):
    """Aggregate classified items to (ticker, date): mean sentiment and count."""
    out = []
    items = items.dropna(subset=["sentiment"])
    for t, g in items.groupby("ticker"):
        dates = pd.DatetimeIndex(sorted(prices.loc[prices.ticker == t, "date"].unique()))
        if len(dates) == 0:
            continue
        a = g.assign(date=_align_dates(g["ts_utc"], dates, tz, close_time))
        agg = a.groupby("date")["sentiment"].agg(["mean", "count"]).reset_index()
        agg.columns = ["date", f"{prefix}_sent", f"{prefix}_n"]
        agg["ticker"] = t
        out.append(agg)
    cols = ["ticker", "date", f"{prefix}_sent", f"{prefix}_n"]
    return pd.concat(out)[cols] if out else pd.DataFrame(columns=cols)


def build_dataset(prices, news_d, social_d):
    frames = []
    for t, g in prices.groupby("ticker"):
        g = g.sort_values("date").reset_index(drop=True).copy()
        r = g["close"].pct_change()
        g["ret_1"], g["ret_2"], g["ret_3"] = r, r.shift(1), r.shift(2)
        g["vol_chg"] = np.log(g["volume"].replace(0, np.nan)).diff().clip(-2, 2)
        g["y_ret"] = g["close"].shift(-1) / g["close"] - 1
        frames.append(g)
    df = pd.concat(frames, ignore_index=True)
    df = df.merge(news_d, on=["ticker", "date"], how="left").merge(social_d, on=["ticker", "date"], how="left")
    for c in ("news_sent", "social_sent", "news_n", "social_n"):
        if c not in df:
            df[c] = 0.0
        df[c] = df[c].fillna(0.0)  # no items that day = neutral, zero count
    df["social_n_log"] = np.log1p(df["social_n"])
    df["y_dir"] = np.where(df["y_ret"].notna(), (df["y_ret"] > 0).astype(float), np.nan)
    return df.dropna(subset=["ret_3", "vol_chg"]).reset_index(drop=True)


def _fit_predict(tr, te, feats, cfg, seed):
    sc = StandardScaler().fit(tr[feats])
    xtr, xte = sc.transform(tr[feats]), sc.transform(te[feats])
    ret = Ridge(alpha=cfg["ridge_alpha"], random_state=seed).fit(xtr, tr["y_ret"]).predict(xte)
    if tr["y_dir"].nunique() < 2:
        return ret, np.full(len(te), 0.5)
    clf = LogisticRegression(C=cfg["logistic_C"], max_iter=1000, random_state=seed).fit(xtr, tr["y_dir"])
    return ret, clf.predict_proba(xte)[:, 1]


def _wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def _metrics(p, label):
    rows = []
    d = p[p["y_ret"] != 0]
    methods = {
        "naive (tomorrow = today)": (np.zeros(len(p)), None),
        "momentum (last return)": (p["ret_1"].values, (d["ret_1"] > 0).values),
        "ridge/logistic, price only": (p["price_only_ret"].values, (d["price_only_pup"] > 0.5).values),
        "ridge/logistic, price + sentiment": (p["price_sentiment_ret"].values, (d["price_sentiment_pup"] > 0.5).values),
    }
    for name, (pred, dirp) in methods.items():
        mae = float(np.mean(np.abs(p["y_ret"].values - pred)) * 100)
        if dirp is None:
            acc, lo, hi = np.nan, np.nan, np.nan
        else:
            k = int((dirp == (d["y_ret"] > 0).values).sum())
            acc = k / len(d) if len(d) else np.nan
            lo, hi = _wilson(k, len(d))
        rows.append({"sample": label, "method": name, "n": len(p), "mae_pct": mae,
                     "dir_acc": acc, "dir_lo": lo, "dir_hi": hi})
    return rows


def _verdict(p):
    d = p[p["y_ret"] != 0]
    mae_p = np.abs(p["y_ret"] - p["price_only_ret"]).mean()
    mae_s = np.abs(p["y_ret"] - p["price_sentiment_ret"]).mean()
    cs = ((d["price_sentiment_pup"] > 0.5) == (d["y_ret"] > 0)).astype(float)
    cp = ((d["price_only_pup"] > 0.5) == (d["y_ret"] > 0)).astype(float)
    diff = (cs - cp).values
    z = diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 2 and diff.std() > 0 else 0.0
    helps = bool(mae_s < mae_p and z > 1.96)
    if helps:
        text = "Sentiment features lowered MAE and raised directional accuracy significantly (z=%.2f)." % z
    elif mae_s < mae_p or z > 0:
        text = ("Sentiment looks slightly better on some metrics but the gain is NOT statistically "
                "significant (direction z=%.2f). Do not claim sentiment helps." % z)
    else:
        text = "Sentiment does NOT help: no improvement over price-only features (direction z=%.2f)." % z
    text += (" Rows from the same day are correlated across tickers, so the effective sample is smaller "
             "than n; social history is only a few days long.")
    return helps, text


def run_model(df, cfg, seed):
    lab = df.dropna(subset=["y_ret"])
    cover = lab[(lab["news_n"] > 0) | (lab["social_n"] > 0)]
    dates = sorted(cover["date"].unique()) or sorted(lab["date"].unique())[-cfg["fallback_test_days"]:]
    dates = dates[-cfg["max_test_days"]:]
    recs = []
    for d in dates:
        tr, te = lab[lab["date"] < d], lab[lab["date"] == d]  # train only on labels known by d
        if len(tr) < cfg["min_train_rows"] or te.empty:
            continue
        rec = te[["date", "ticker", "close", "y_ret", "ret_1", "social_n", "news_n"]].copy()
        for name, feats in (("price_only", PRICE_FEATS), ("price_sentiment", PRICE_FEATS + SENT_FEATS)):
            rec[f"{name}_ret"], rec[f"{name}_pup"] = _fit_predict(tr, te, feats, cfg, seed)
        recs.append(rec)
    preds = pd.concat(recs, ignore_index=True) if recs else pd.DataFrame()
    out = {"metrics": [], "verdict": "Not enough data for walk-forward validation.", "helps": False,
           "info": {"test_days": 0, "rows": 0, "social_rows": 0, "up_rate": None, "from": None, "to": None},
           "preds": None}
    if not preds.empty:
        out["metrics"] += _metrics(preds, "all test rows")
        soc = preds[preds["social_n"] > 0]
        if len(soc) >= 5:
            out["metrics"] += _metrics(soc, "rows with social posts")
        out["helps"], out["verdict"] = _verdict(preds)
        out["info"] = {"test_days": int(preds["date"].nunique()), "rows": len(preds),
                       "social_rows": int((preds["social_n"] > 0).sum()),
                       "up_rate": float((preds.loc[preds["y_ret"] != 0, "y_ret"] > 0).mean()),
                       "from": str(preds["date"].min().date()), "to": str(preds["date"].max().date())}
        out["walk_forward"] = preds
    # final n+1 prediction: fit on all labelled rows; use sentiment only if validation says it helps
    used = "price_sentiment" if out["helps"] else "price_only"
    feats = PRICE_FEATS + SENT_FEATS if out["helps"] else PRICE_FEATS
    latest = df.sort_values("date").groupby("ticker").tail(1)
    latest = latest[latest["y_ret"].isna()]
    if not latest.empty and len(lab) >= cfg["min_train_rows"]:
        r, pu = _fit_predict(lab, latest, feats, cfg, seed)
        fin = latest[["ticker", "close", "date"]].copy()
        fin["pred_ret"], fin["p_up"] = r, pu
        fin["pred_price"] = fin["close"] * (1 + fin["pred_ret"])
        fin["pred_dir"] = np.where(pu > 0.55, "up", np.where(pu < 0.45, "down", "neutral"))
        fin["model_used"] = used
        out["preds"] = fin.set_index("ticker")
    return out
