"""Accumulation-Score (0-100) für BTC/ETH: wie günstig ist der Einstieg historisch gesehen?

Bewertung (70 %): Preis/200-Wochen-SMA, Preis/200-Tage-SMA (Mayer), Abstand zum ATH.
  Jede Kennzahl wird als *rollierendes Perzentil* (4 Jahre ≈ ein Halving-Zyklus) gegen die eigene
  Historie gerankt (kein Look-ahead, keine festen Preisgrenzen) -> niedrig = günstig.
Stimmung (30 %): 100 - Fear&Greed.
"""
import pandas as pd

W_VALUATION = 0.70
W_SENTIMENT = 0.30
MIN_HISTORY = 365            # Tage Historie, bevor ein Perzentil gilt
PCT_WINDOW = 1460            # Perzentil-Fenster in Tagen (4 Jahre)
SMA_WEEKS200 = 1400          # 200 Wochen in Tagen
SMA_DAYS200 = 200

# Zonen (Untergrenzen des Scores) – aus dem Backtest abgeleitet, siehe backtest.py
ZONES = [(75, "🟢 Starker Kaufbereich"), (55, "🟡 Kaufbereich"),
         (35, "⚪ Neutral"), (0, "🔴 Teuer – zurückhalten")]
HYSTERESIS = 5               # Puffer in Punkten an den Zonengrenzen gegen Hin-und-her-Wechsel


def zone_name(score, prev=None):
    """Zone zum Score. Mit `prev` (letzte Zone) gilt eine Hysterese: Die alte Zone bleibt, solange
    der Score weniger als HYSTERESIS Punkte außerhalb ihrer Grenzen liegt (z. B. Gelb 55-75:
    nach Grün erst ab 80, nach Neutral erst unter 50). Verhindert Hin-und-her-Alarme."""
    for i, (lo, name) in enumerate(ZONES):
        if name == prev:
            hi = ZONES[i - 1][0] if i else float("inf")
            if lo - HYSTERESIS <= score < hi + HYSTERESIS:
                return prev
            break
    return next(name for lo, name in ZONES if score >= lo)


def zone_floor(zone):
    """Untergrenze des Scores einer Zone."""
    return next(lo for lo, name in ZONES if name == zone)


def _expanding_pct(s):
    """Anteil der Werte im Fenster (inkl. heute), die <= heutigem Wert sind."""
    return s.rolling(PCT_WINDOW, min_periods=MIN_HISTORY).apply(lambda x: (x <= x[-1]).mean(), raw=True)


def metrics(price: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({
        "x200w": price / price.rolling(SMA_WEEKS200, min_periods=SMA_WEEKS200 // 2).mean(),
        "mayer": price / price.rolling(SMA_DAYS200).mean(),
        "drawdown": price / price.cummax() - 1,
    })


def accumulation_score(price: pd.Series, fng: pd.Series | None = None) -> pd.DataFrame:
    m = metrics(price)
    cheap = pd.DataFrame({c: 1 - _expanding_pct(m[c].dropna()).reindex(m.index) for c in m})
    valuation = cheap.mean(axis=1, skipna=True) * 100
    out = m.copy()
    out["valuation"] = valuation
    if fng is not None:
        sent = (100 - fng.reindex(price.index))
        out["sentiment"] = sent
        score = (W_VALUATION * valuation + W_SENTIMENT * sent).where(sent.notna(), valuation)
    else:
        score = valuation
    out["score"] = score
    return out
