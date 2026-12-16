"""Phase 8. Descriptive research scores, isolated from trading rules."""
import math

FACTORS = ("valuation", "trend", "macro", "safety", "network", "ml")
FIXED = (.40, .15, .15, .15, .10, .05)
NO_ML = (.45, .15, .15, .15, .10, 0)
REGIMES = {
    "Kapitulation": (.45, .05, .15, .20, .10, .05),
    "Überhitzung": (.45, .05, .10, .25, .10, .05),
    "Aufwärtstrend": (.30, .30, .15, .10, .10, .05),
    "Abwärtstrend": (.35, .10, .20, .20, .10, .05),
    "Erholung": (.30, .25, .20, .10, .10, .05),
    "Seitwärts": FIXED,
}


def regime(v):
    if v["valuation"] >= 75 and v["safety"] <= 20 and v["trend"] == 0:
        return "Kapitulation"
    if v["valuation"] < 25 and v["trend"] == 100:
        return "Überhitzung"
    if v["trend"] == 100:
        return "Aufwärtstrend"
    if v["trend"] == 0:
        return "Abwärtstrend"
    return "Erholung" if v["valuation"] >= 55 else "Seitwärts"


def weighted(values, weights):
    return sum(values[key] * w for key, w in zip(FACTORS, weights) if w)


def calculate(live, test, context):
    if not context:
        return None
    net = context["network"]
    changes = [net.get(k) for k in ("AdrActCnt", "TxCnt")]
    core = [live, test["candidate"], test["trend"], context["macro"]["breadth"], test["risk"]]
    if not all(x is not None and math.isfinite(x) for x in core + changes):
        return None
    # Zero growth = 50; limit the influence of a single activity series.
    network = sum(min(100, max(0, 50 + 2*x)) for x in changes) / 2
    probs = [(test.get("forecasts", {}).get(h) or {}).get(k)
             for h in ("30", "90") for k in ("logit", "forest")]
    ml = 25 * sum(probs) if all(p is not None and 0 <= p <= 1 for p in probs) else None
    values = dict(valuation=(live + test["candidate"])/2, trend=test["trend"],
                  macro=context["macro"]["breadth"], safety=100-test["risk"],
                  network=network, ml=ml)
    phase = regime(values)
    return {"factors": values, "phase": phase, "B": weighted(values, FIXED) if ml is not None else None,
            "C": weighted(values, NO_ML), "D": weighted(values, REGIMES[phase]) if ml is not None else None}


def summary(result):
    if not result or result["B"] is None:
        return "Gesamtscore (Test): –"
    band = result.get("band")
    label = f" · Testzone {band['label']}" if band else ""
    return f"Gesamtscore (Test): {int(result['B'])}/100{label} · {result['phase']}"
