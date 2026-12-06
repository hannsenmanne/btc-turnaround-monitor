import numpy as np
import pandas as pd
import pytest

from scoring import HYSTERESIS, ZONES, accumulation_score, last_as_cheap, zone, zone_series, zone_stats

DAYS = pd.date_range("2015-01-01", periods=3000)


@pytest.mark.parametrize("score, floor", [(0, 0), (34.9, 0), (35, 35), (54.9, 35), (55, 55), (75, 75), (100, 75)])
def test_zone_without_previous(score, floor):
    assert zone(score) == floor


@pytest.mark.parametrize("score, prev, expected", [
    (71, 75, 75), (70, 75, 75), (69.9, 75, 55),     # aus Grün erst unter 70
    (79.9, 55, 55), (80, 55, 75),                   # nach Grün erst ab 80
    (50, 55, 55), (49.9, 55, 35),
    (39.9, 0, 0), (40, 0, 35),
    (30, 75, 0),                                    # großer Sprung über mehrere Zonen
    (50, 60, 35), (50, "🟢 alte Bezeichnung", 35),   # unbekannte Zone -> ohne Hysterese
])
def test_zone_hysteresis(score, prev, expected):
    assert zone(score, prev) == expected


def test_hysteresis_band_matches_constant():
    lo = ZONES[0][0]
    assert zone(lo - HYSTERESIS, lo) == lo
    assert zone(lo - HYSTERESIS - 0.01, lo) != lo


def test_zone_series_follows_hysteresis():
    s = pd.Series([76, 72, 69, 78, 81.0, None], index=DAYS[:6])
    assert list(zone_series(s)) == [75, 75, 55, 55, 75]


def test_score_complete_and_bounded():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    out = accumulation_score(price, pd.Series(50, index=DAYS))
    assert not out["complete"].iloc[0] and out["complete"].iloc[-1]
    assert out["score"].dropna().between(0, 100).all()


def _trend():
    t = np.arange(3000)
    return 1.002 ** t * (1 + 0.1 * np.sin(t / 30))   # Aufwärtstrend mit Wellen


def test_crash_is_cheap():
    p = _trend()
    p[-120:] = p[-121] * np.linspace(1, 0.4, 120)    # −60 % in 120 Tagen
    assert accumulation_score(pd.Series(p, index=DAYS))["valuation"].iloc[-1] > 80


def test_rally_to_new_high_is_expensive():
    p = _trend()
    p[-60:] = p[-61] * np.linspace(1, 1.5, 60)       # +50 % auf neues Hoch
    assert accumulation_score(pd.Series(p, index=DAYS))["valuation"].iloc[-1] < 10


def test_no_lookahead():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    full = accumulation_score(price)["score"]
    cut = accumulation_score(price.iloc[:2500])["score"]
    pd.testing.assert_series_equal(full.iloc[:2500], cut)


def test_fng_gap_up_to_3_days_is_bridged():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    out = accumulation_score(price, pd.Series(50, index=DAYS[:-1]).drop(DAYS[-10:-7]))
    assert out["sentiment"].iloc[-11:].notna().all() and out["complete"].iloc[-1]


def test_fng_gap_longer_than_3_days_is_not_bridged():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    out = accumulation_score(price, pd.Series(50, index=DAYS).drop(DAYS[-10:-6]))
    assert out["sentiment"].iloc[-11:].isna().sum() == 1


def test_missing_fng_falls_back_to_valuation_and_marks_incomplete():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    out = accumulation_score(price, pd.Series(50, index=DAYS[:-5]))
    last = out.iloc[-1]
    assert not last["complete"] and last["score"] == last["valuation"]


def test_zone_stats():
    idx = pd.date_range("2020-01-01", periods=10)
    price = pd.Series([100, 50, 80, 120, 60, 90, 150, 200, 100, 300.0], index=idx)
    zones = pd.Series([75, 75, 55, 55, 75, 75, 55, 55, 35, 35.0], index=idx)
    st = zone_stats(price, zones, horizon=2)
    # Zone 75 an Tagen 0,1,4,5: Rendite nach 2 Tagen −20 %, +140 %, +150 %, +122 %
    g = st[75]
    assert g["days"] == 4 and g["phases"] == 2 and g["since"] == 2020
    assert g["plus"] == 0.75 and g["worst"] == pytest.approx(-0.2)
    # tiefster Kurs in den 2 Folgetagen (inkl. heute): Tag 0 -> 50 (−50 %), Tag 1 -> 50 (0 %)
    assert g["dip_worst"] == pytest.approx(-0.5)
    # die letzten 2 Tage haben noch keine Zukunft -> Zone 35 fehlt
    assert 35 not in st and st[55]["days"] == 4


def test_zone_stats_uses_only_known_future():
    idx = pd.date_range("2020-01-01", periods=400)
    price = pd.Series(np.linspace(100, 200, 400), index=idx)
    st = zone_stats(price, pd.Series(75.0, index=idx), horizon=365)
    assert st[75]["days"] == 35


def test_last_as_cheap():
    idx = pd.date_range("2020-01-01", periods=5)
    assert last_as_cheap(pd.Series([None, 3, 1, 2, 1.5], index=idx)) == (idx[2], idx[1])
    assert last_as_cheap(pd.Series([None, 3, 2, 2, 1.0], index=idx)) == (None, idx[1])


def test_fng_smoothing_uses_past_days_only():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    fng = pd.Series(50.0, index=DAYS)
    fng.iloc[-1] = 10                                   # heute extreme Angst
    out = accumulation_score(price, fng, fng_smooth=7)
    assert out["fng"].iloc[-1] == 10
    assert out["sentiment"].iloc[-1] == pytest.approx(100 - (6 * 50 + 10) / 7)
    assert out["sentiment"].iloc[-2] == 50              # gestern noch unbeeinflusst


def test_weights_and_mvrv():
    price = pd.Series(range(1, 3001), index=DAYS, dtype=float)
    mvrv = pd.Series(np.linspace(3, 1, 3000), index=DAYS)
    w = {"x200w": .35, "mvrv": .35, "sentiment": .30}
    out = accumulation_score(price, pd.Series(50.0, index=DAYS), mvrv, w)
    assert out["pct_mvrv"].iloc[-1] > 0.99 and out["complete"].iloc[-1]
    expect = (.35 * out["pct_x200w"].iloc[-1] + .35 * out["pct_mvrv"].iloc[-1]) / .70 * 100
    assert out["valuation"].iloc[-1] == pytest.approx(expect)
    # MVRV gewichtet, aber nicht geliefert -> unvollständig
    assert not accumulation_score(price, pd.Series(50.0, index=DAYS), None, w)["complete"].iloc[-1]
