"""Shared helpers: config, env, logging, safe parsing."""
import logging
import os
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("pipeline")
KEY_NAMES = ("APIFY_TOKEN", "EXA_API_KEY", "GEMINI_API_KEY")


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def load_env(path=None):
    """Tiny .env loader (no extra dependency). Real environment variables win."""
    path = Path(path or ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_config(path=None):
    return yaml.safe_load(Path(path or ROOT / "config.yaml").read_text())


def missing_keys():
    return [k for k in KEY_NAMES if not os.environ.get(k)]


def dig(obj, path):
    """Dotted-path lookup in nested dict/list. None path or missing -> None."""
    if path is None:
        return None
    cur = obj
    for part in str(path).split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
        if cur is None:
            return None
    return cur


def to_utc(value, naive_tz="UTC"):
    """Parse str/epoch/datetime to a UTC Timestamp. Naive values are read in naive_tz."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return pd.NaT
    try:
        if isinstance(value, (int, float)) or (
            isinstance(value, str) and value.replace(".", "", 1).isdigit()
        ):
            x = float(value)
            return pd.to_datetime(x, unit="ms" if x > 1e11 else "s", utc=True)
        ts = pd.Timestamp(value)
        if ts.tzinfo is None:
            ts = ts.tz_localize(naive_tz)
        return ts.tz_convert("UTC")
    except Exception:
        return pd.NaT


def num(value):
    """Number or None (never 0 for missing)."""
    try:
        if value is None:
            return None
        if isinstance(value, str):
            value = value.replace(",", "").strip()
        f = float(value)
        return None if f != f else f
    except Exception:
        return None
