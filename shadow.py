"""Frozen research models. Never used to size purchases or trigger notifications."""
import json
from pathlib import Path

import pandas as pd

from scoring import accumulation_score

VERSION = "v1"
NAMES = {"BTC": "MVRV", "ETH": "Bewertung"}


def models(coin, price, fng, mvrv=None):
    """Scores as of each close. Missing inputs stay missing, including warm-up."""
    p = price.asfreq("D")
    ma = p.rolling(50).mean()
    trend = 50 * ((p > ma).astype(int) + (ma.diff(10) > 0).astype(int))
    trend = trend.where(p.notna() & ma.notna() & ma.shift(10).notna())
    # Historical percentile of 30-day downside deviation, including zero on up days.
    losses = p.pct_change(fill_method=None).clip(upper=0)
    deviation = losses.pow(2).rolling(30).mean().pow(.5)
    risk = 100 * deviation.rolling(730, min_periods=365).rank(pct=True)
    candidate = pd.Series(float("nan"), index=p.index)
    if coin == "ETH":
        weights = {"x200w": 1/3, "mayer": 1/3, "drawdown": 1/3}
        out = accumulation_score(p, None, weights=weights)
        candidate = out.score.where(out.complete)
    elif coin == "BTC" and mvrv is not None:
        delayed = mvrv.where((mvrv > 0) & (mvrv < float("inf"))).shift(freq="2D")
        weights = {"x200w": .7/3, "drawdown": .7/3, "mvrv": .7/3, "sentiment": .3}
        out = accumulation_score(p, fng, delayed, weights)
        candidate = out.score.where(out.complete & delayed.reindex(p.index).notna())
    return pd.DataFrame({"candidate": candidate, "trend": trend, "risk": risk})


def latest(frame):
    return {k: float(v) if pd.notna(v) else None for k, v in frame.iloc[-1].items()}


def summary(coin, values):
    def fmt(key):
        value = values.get(key)
        return "–" if value is None else str(int(value))
    return (f"Test · {NAMES[coin]} {fmt('candidate')} · Trend {fmt('trend')} · "
            f"Abwärtsrisiko {fmt('risk')} (0–100)")


def record(now, public, path=Path("shadow.jsonl")):
    seen = set()
    if path.exists():
        for line in path.read_text().splitlines():
            item = json.loads(line)
            seen.add((item["version"], item["coin"], item["close"]))
    for coin, entry in public.items():
        if entry is None:
            continue
        data, zone, _, _ = entry
        day = data.row.name.date().isoformat()
        if (VERSION, coin, day) in seen:
            continue
        score = data.history.score.iloc[-1]
        item = dict(version=VERSION, coin=coin, close=day, observed=now.isoformat(),
                    price=data.price, live=None if pd.isna(score) else float(score),
                    live_zone=zone, **data.shadow)
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(item, allow_nan=False) + "\n")
