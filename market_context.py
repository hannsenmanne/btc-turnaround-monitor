"""Descriptive network and macro signals. No purchase or alert decisions."""
import math

import pandas as pd

EXTRA = {"S&P 500": "^GSPC", "HYG": "HYG", "IEF": "IEF"}
DIRECTION = {"S&P 500": 1, "HYG/IEF": 1, "VIX": -1, "US-Zins 10J": -1, "Dollar-Index": -1}


def network(rows, coin, close):
    end = close - pd.Timedelta(days=2)
    days = pd.date_range(end=end, periods=14)
    records = {row["time"][:10]: row for row in rows
               if isinstance(row, dict) and row.get("asset") == coin.lower()
               and isinstance(row.get("time"), str)}
    changes = {}
    for key in ("AdrActCnt", "TxCnt"):
        values = pd.to_numeric(pd.Series([records.get(d.date().isoformat(), {}).get(key)
                                          for d in days]), errors="coerce")
        changes[key] = None
        if values.between(1, 1e12).all():
            changes[key] = 100 * (values.iloc[7:].sum() / values.iloc[:7].sum() - 1)
    return {"end": end.date().isoformat(), **changes}


def macro(series, close):
    """Compare completed closes with 30 calendar days earlier; allow market holidays."""
    inputs = dict(series)
    if "HYG" in inputs and "IEF" in inputs:
        inputs["HYG/IEF"] = (inputs["HYG"] / inputs["IEF"]).dropna()
    changes = {}
    for key in DIRECTION:
        s = inputs.get(key)
        if s is None:
            continue
        recent = s.loc[close - pd.Timedelta(days=4):close]
        if recent.empty:
            continue
        day = recent.index[-1]
        base = day - pd.Timedelta(days=30)
        previous = s.loc[base - pd.Timedelta(days=4):base]
        if previous.empty:
            continue
        a, b = float(previous.iloc[-1]), float(recent.iloc[-1])
        if math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0:
            changes[key] = {"date": day.date().isoformat(), "pct": 100 * (b / a - 1)}
    positive = sum(v["pct"] * DIRECTION[k] > 0 for k, v in changes.items())
    return {"changes": changes, "breadth": 20 * positive if len(changes) == 5 else None}


def evaluate(coin, data, today, fng, rows, series):
    close = data.row.name
    chain = network(rows, coin, close)
    environment = macro(series, close)
    checks = {
        "Kurs aktuell": (today - close.date()).days == 1,
        "Stimmung vom Kurstag": fng is not None and close in fng.index and pd.notna(data.row.get("sentiment")),
        "Live-Score": pd.notna(data.history.score.iloc[-1]),
        "Testmodell": data.shadow["candidate"] is not None,
        "Trend": data.shadow["trend"] is not None,
        "Risiko": data.shadow["risk"] is not None,
        "Adressen": chain["AdrActCnt"] is not None,
        "Transaktionen": chain["TxCnt"] is not None,
        **{k: k in environment["changes"] for k in DIRECTION},
    }
    missing = [k for k, ok in checks.items() if not ok]
    return {"network": chain, "macro": environment, "missing": missing,
            "confidence": round(100 * (1 - len(missing) / len(checks)))}


def summary(context):
    if not context:
        return "Kontext nicht verfügbar"
    net = context["network"]

    def fmt(key):
        return "–" if net[key] is None else f"{net[key]:+.1f}%"

    breadth = context["macro"]["breadth"]
    return (f"Netz 7T bis {net['end'][8:10]}.{net['end'][5:7]}. · Adressen {fmt('AdrActCnt')} · Tx {fmt('TxCnt')}\n"
            f"Makro {breadth if breadth is not None else '–'}/100 · Datenqualität {context['confidence']}%")
