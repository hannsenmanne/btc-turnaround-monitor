"""Research bands only. Never feed their labels to the live multiplier."""
import math

MIN_MONTHS = 24
# Frozen at the last completed month. Reproduce with python phase9.py.
BANDS = {"BTC": (42, 53, 62), "ETH": (44, 53, 63)}
AS_OF = "2026-11-30"
LABELS = ("Niedrig", "Mittel", "Erhöht", "Hoch")


def fit(scores, before):
    """One historical observation per month, excluding the signal being classified."""
    history = scores.loc[scores.index < before].dropna()
    if history.index.to_period("M").has_duplicates:
        raise ValueError("Mehrere Beobachtungen pro Monat")
    if len(history) < MIN_MONTHS:
        return None
    cuts = tuple(int(round(x)) for x in history.quantile([.2, .5, .8]))
    if not (0 < cuts[0] < cuts[1] < cuts[2] < 100):
        return None
    return cuts


def level(score, cuts):
    return sum(score >= threshold for threshold in cuts)


def describe(coin, score):
    if coin not in BANDS or score is None or not math.isfinite(score):
        return None
    cuts = BANDS[coin]
    return {"label": LABELS[level(score, cuts)], "cuts": list(cuts), "as_of": AS_OF}
