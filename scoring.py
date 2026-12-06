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

# Zonen (Untergrenzen des Scores) – aus dem Backtest abgeleitet, siehe backtest.py.
# Gespeichert (state.json) wird nur die Untergrenze; die Bezeichnung lässt sich gefahrlos ändern.
ZONES = [(75, "🟢 Starker Kaufbereich"), (55, "🟡 Kaufbereich"),
         (35, "⚪ Neutral"), (0, "🔴 Teuer – zurückhalten")]
HYSTERESIS = 5               # Puffer in Punkten an den Zonengrenzen gegen Hin-und-her-Wechsel
FNG_MAX_GAP = 3              # Tage, die ein fehlender Fear&Greed-Wert mit dem letzten überbrückt wird
LABELS = dict(ZONES)


def zone(score, prev=None):
    """Zone (= ihre Score-Untergrenze) zum Score. Mit `prev` (letzte Zone) gilt eine Hysterese: Die
    alte Zone bleibt, solange der Score weniger als HYSTERESIS Punkte außerhalb ihrer Grenzen liegt
    (z. B. Gelb 55-75: nach Grün erst ab 80, nach Neutral erst unter 50)."""
    floors = [lo for lo, _ in ZONES]
    if prev in floors:
        i = floors.index(prev)
        hi = floors[i - 1] if i else float("inf")
        if prev - HYSTERESIS <= score < hi + HYSTERESIS:
            return prev
    return next(lo for lo in floors if score >= lo)


def zone_series(score: pd.Series) -> pd.Series:
    """Zonen eines Score-Verlaufs mit Hysterese, so wie der Live-Monitor sie Tag für Tag bilden würde."""
    out, prev = {}, None
    for day, value in score.dropna().items():
        out[day] = prev = zone(value, prev)
    return pd.Series(out, dtype=float)


def _rolling_pct(s):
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
    cheap = pd.DataFrame({c: 1 - _rolling_pct(m[c].dropna()).reindex(m.index) for c in m})
    valuation = cheap.mean(axis=1, skipna=True) * 100
    out = m.copy()
    out["valuation"] = valuation
    # vollständig = alle drei Bewertungs-Perzentile vorhanden (+ Fear&Greed, falls übergeben)
    out["complete"] = cheap.notna().all(axis=1)
    if fng is not None:
        sent = 100 - fng.reindex(price.index, method="ffill", limit=FNG_MAX_GAP)
        out["sentiment"] = sent
        out["complete"] &= sent.notna()
        # Ohne Fear&Greed nur Bewertung; `complete` = False zeigt an, dass der Score unvollständig ist
        score = (W_VALUATION * valuation + W_SENTIMENT * sent).where(sent.notna(), valuation)
    else:
        score = valuation
    out["score"] = score
    return out


def zone_stats(price: pd.Series, zones: pd.Series, horizon: int = 365) -> dict:
    """Was ein Kauf je Zone historisch brachte, je Zonen-Untergrenze:
    Rendite nach `horizon` Tagen (Anteil im Plus, Median, schlechtester Fall) und wie weit der Kurs
    zwischendurch noch fiel (tiefster Kurs der folgenden `horizon` Tage). Nur Tage, deren Zukunft
    schon bekannt ist; `phases` = Anzahl getrennter Zeitabschnitte (ehrlichere Stichprobengröße)."""
    fwd = price.shift(-horizon) / price - 1
    dip = price.rolling(horizon + 1).min().shift(-horizon) / price - 1
    phase = (zones != zones.shift()).cumsum()
    df = pd.DataFrame({"zone": zones, "phase": phase,
                       "fwd": fwd.reindex(zones.index), "dip": dip.reindex(zones.index)}).dropna()
    return {int(z): {"days": len(g), "phases": g["phase"].nunique(), "since": zones.index[0].year,
                     "plus": (g["fwd"] > 0).mean(), "median": g["fwd"].median(), "worst": g["fwd"].min(),
                     "dip_median": g["dip"].median(), "dip_worst": g["dip"].min()}
            for z, g in df.groupby("zone")}
