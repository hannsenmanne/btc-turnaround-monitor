"""Forward results only. Never retrain or reconstruct a missing forecast."""
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from forecasts import HORIZONS, METHODS, metrics


def logged(path=Path("shadow.jsonl")):
    with path.open(encoding="utf-8") as file:
        for line in file:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict) and row.get("version") in ("v3", "v4", "v5"):
                yield row


def valid(value, maximum):
    return type(value) in (float, int) and math.isfinite(value) and 0 <= value <= maximum


def compare(records, coin, prices, horizon):
    """Use matched pairs and exact UTC closes. No interpolation or late forecasts."""
    completed, pending = [], []
    missing = excluded = 0
    seen = set()
    for row in records:
        if row.get("coin") != coin:
            continue
        forecasts = row.get("forecasts")
        values = forecasts.get(str(horizon)) if isinstance(forecasts, dict) else None
        if not values:
            continue
        try:
            signal = date.fromisoformat(row["close"])
            observed = datetime.fromisoformat(row["observed"])
        except (KeyError, ValueError, TypeError):
            excluded += 1
            continue
        if signal in seen:
            continue
        seen.add(signal)
        entry = signal + timedelta(days=1)
        exit_day = entry + timedelta(days=horizon)
        # A stale signal received after the intended entry close cannot be scored.
        if (observed.tzinfo is None or observed.astimezone(timezone.utc).date() != entry
                or not valid(row.get("live"), 100) or not isinstance(values, dict)
                or not all(valid(values.get(k), 1) for k in METHODS)):
            excluded += 1
            continue
        if exit_day > prices.index[-1].date():
            pending.append(exit_day)
            continue
        start = prices.get(pd.Timestamp(entry))
        end = prices.get(pd.Timestamp(exit_day))
        if any(pd.isna(v) or not math.isfinite(v) or v <= 0 for v in (start, end)):
            missing += 1
            continue
        completed.append({"entry": entry.isoformat(), "exit": exit_day.isoformat(),
                          "realized": float(end / start - 1), "live_score": row["live"],
                          **{k: values[k] for k in METHODS}})
    completed.sort(key=lambda item: item["exit"], reverse=True)
    stats = {}
    if completed:
        table = pd.DataFrame(completed)
        scores = metrics(table)
        # Compare all rankings to realized return magnitude as well as direction.
        if len(table) >= 3 and table.realized.nunique() > 1:
            for key in scores.index:
                if table[key].nunique() > 1:
                    scores.loc[key, "rho"] = table[key].rank().corr(table.realized.rank())
        stats = json.loads(scores.to_json(orient="index"))
    return {"count": len(completed), "pending": len(pending), "missing": missing,
            "excluded": excluded, "next": min(pending).isoformat() if pending else None,
            "metrics": stats, "recent": completed[:10]}


def report(coin, prices):
    records = list(logged())
    return {str(h): compare(records, coin, prices, h) for h in HORIZONS}
