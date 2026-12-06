"""Accumulation-Score (0-100) für BTC/ETH: wie günstig ist der Einstieg historisch gesehen?

Bewertung: Preis/200-Wochen-SMA, Preis/200-Tage-SMA (Mayer), Abstand zum ATH, optional MVRV.
  Jede Kennzahl wird als *rollierendes Perzentil* (4 Jahre ≈ ein Halving-Zyklus) gegen die eigene
  Historie gerankt (kein Look-ahead, keine festen Preisgrenzen) -> niedrig = günstig.
Stimmung: 100 - Fear&Greed (optional als gleitender Durchschnitt).
Gewichte in WEIGHTS (Summe 1); welche Variante gilt, entscheidet walkforward.py.
"""
import pandas as pd

# Gewichte und Glättung nach walkforward.py (Stand 12/2026): Gewichte B und MVRV statt Mayer
# brachten außerhalb der Trainingsdaten keinen Vorteil für beide Coins; der 7-Tage-Schnitt von
# Fear&Greed hielt den Ø-Kaufpreis (±0,6 Punkte) und senkte die Zonenwechsel um ~20-30 %.
WEIGHTS = {"x200w": 0.7 / 3, "mayer": 0.7 / 3, "drawdown": 0.7 / 3, "sentiment": 0.30}
FNG_SMOOTH = 7               # Tage gleitender Durchschnitt für Fear&Greed (1 = Tageswert)
SATURATION = 0.99            # Günstigkeit im 4-Jahres-Vergleich, ab der eine Kennzahl "am Anschlag" ist
MIN_HISTORY = 365            # Tage Historie, bevor ein Perzentil gilt
PCT_WINDOW = 1460            # Perzentil-Fenster in Tagen (4 Jahre)
SMA_WEEKS200 = 1400          # 200 Wochen in Tagen
SMA_DAYS200 = 200

# Zonen (Untergrenzen des Scores) – aus dem Backtest abgeleitet, siehe backtest.py.
# Gespeichert (state.json) wird nur die Untergrenze; die Bezeichnung lässt sich gefahrlos ändern.
ZONES = [(75, "🟢 Starker Kaufbereich"), (55, "🟡 Kaufbereich"),
         (35, "⚪ Neutral"), (0, "🔴 Teuer – zurückhalten")]
HYSTERESIS = 5               # Puffer in Punkten an den Zonengrenzen gegen Hin-und-her-Wechsel
FNG_MAX_GAP = 3              # Tage, die ein fehlender Fear&Greed-/MVRV-Wert mit dem letzten überbrückt wird
LABELS = dict(ZONES)


def zone(score, prev=None, floors=None):
    """Zone (= ihre Score-Untergrenze) zum Score. Mit `prev` (letzte Zone) gilt eine Hysterese: Die
    alte Zone bleibt, solange der Score weniger als HYSTERESIS Punkte außerhalb ihrer Grenzen liegt
    (z. B. Gelb 55-75: nach Grün erst ab 80, nach Neutral erst unter 50).
    `floors` (absteigend, letzte = 0) ersetzt die Grenzen aus ZONES, z. B. für den Walk-forward-Test."""
    floors = floors or [lo for lo, _ in ZONES]
    if prev in floors:
        i = floors.index(prev)
        hi = floors[i - 1] if i else float("inf")
        if prev - HYSTERESIS <= score < hi + HYSTERESIS:
            return prev
    return next(lo for lo in floors if score >= lo)


def zone_series(score: pd.Series, floors=None) -> pd.Series:
    """Zonen eines Score-Verlaufs mit Hysterese, so wie der Live-Monitor sie Tag für Tag bilden würde."""
    out, prev = {}, None
    for day, value in score.dropna().items():
        out[day] = prev = zone(value, prev, floors)
    return pd.Series(out, dtype=float)


def _rolling_pct(s):
    """Anteil der Werte im Fenster (inkl. heute), die <= heutigem Wert sind."""
    return s.rolling(PCT_WINDOW, min_periods=MIN_HISTORY).apply(lambda x: (x <= x[-1]).mean(), raw=True)


def metrics(price: pd.Series, mvrv: pd.Series | None = None) -> pd.DataFrame:
    m = pd.DataFrame({
        "x200w": price / price.rolling(SMA_WEEKS200, min_periods=SMA_WEEKS200 // 2).mean(),
        "mayer": price / price.rolling(SMA_DAYS200).mean(),
        "drawdown": price / price.cummax() - 1,
    })
    if mvrv is not None:
        m["mvrv"] = mvrv.reindex(price.index, method="ffill", limit=FNG_MAX_GAP)
    return m


def accumulation_score(price: pd.Series, fng: pd.Series | None = None, mvrv: pd.Series | None = None,
                       weights: dict | None = None, fng_smooth: int | None = None) -> pd.DataFrame:
    """Score je Tag. Spalten: Kennzahlen, `pct_<kennzahl>` (Günstigkeit 0..1 im 4-Jahres-Vergleich),
    `valuation` (gewichtete Bewertung 0..100), `fng`/`sentiment`, `score` und `complete`
    (alle gewichteten Bausteine vorhanden). Fehlt Fear&Greed, ist der Score nur die Bewertung."""
    weights = weights or WEIGHTS
    fng_smooth = fng_smooth or FNG_SMOOTH
    m = metrics(price, mvrv)
    w_val = {c: w for c, w in weights.items() if c != "sentiment" and w}
    cheap = pd.DataFrame({c: 1 - _rolling_pct(m[c].dropna()).reindex(m.index) if c in m else float("nan")
                          for c in w_val}, index=m.index)
    w = pd.Series(w_val)
    valuation = cheap.mul(w).sum(axis=1, min_count=1) / cheap.notna().mul(w).sum(axis=1) * 100
    out = m.copy()
    for c in cheap:
        out[f"pct_{c}"] = cheap[c]
    out["valuation"] = valuation
    out["complete"] = cheap.notna().all(axis=1)
    w_sent = weights.get("sentiment", 0)
    if fng is not None and w_sent:
        daily = fng.reindex(price.index, method="ffill", limit=FNG_MAX_GAP)
        # Schnitt nur, wenn der heutige (ggf. überbrückte) Wert existiert: max. FNG_MAX_GAP Tage alt
        sent = (100 - daily.rolling(fng_smooth, min_periods=fng_smooth // 2 + 1).mean()).where(daily.notna())
        out["fng"] = daily
        out["sentiment"] = sent
        out["complete"] &= sent.notna()
        score = ((1 - w_sent) * valuation + w_sent * sent).where(sent.notna(), valuation)
    else:
        out["complete"] &= not w_sent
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


def last_as_cheap(values: pd.Series):
    """Absolute Einordnung des heutigen Werts über die ganze Historie (nicht nur 4 Jahre):
    (Datum, an dem die Kennzahl zuletzt mindestens so niedrig war, oder None = noch nie; Datenbeginn)."""
    v = values.dropna()
    earlier = v.iloc[:-1]
    hit = earlier[earlier <= v.iloc[-1]]
    return (hit.index[-1] if len(hit) else None), v.index[0]
