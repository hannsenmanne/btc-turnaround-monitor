#!/usr/bin/env python3
"""Walk-forward-Test der Score-Varianten (lokal: python walkforward.py).

Je Variante werden die Zonengrenzen nur auf den Zyklen *vor* dem Testzyklus gewählt (Gitter, Ziel:
niedrigster Ø-Kaufpreis gegenüber gleichmäßigem Sparen) und dann auf dem Testzyklus gemessen.
Zusätzlich: Ergebnisse je Zyklus mit den festen Grenzen 75/55/35, Trefferquote mit monatlichen,
nicht überlappenden Stichproben und Zonenwechsel pro Jahr.
Grenzen: Nur zwei abgeschlossene Zyklen mit vollständigen Daten (Fear&Greed ab 2018); die Varianten
B/C wurden nach Sichtung der Korrelationen über den ganzen Zeitraum vorgeschlagen.
"""
import itertools

import pandas as pd

from backtest import fng as fetch_fng, prices
from monitor import BUY_MULTIPLIER, COINS, HISTORY_START, fetch_mvrv
from scoring import accumulation_score, zone_series

T = 0.7 / 3
VARIANTS = {
    "A  bisher, F&G Tageswert":  ({"x200w": T, "mayer": T, "drawdown": T, "sentiment": .30}, 1),
    "A7 aktuell, F&G 7 Tage":    ({"x200w": T, "mayer": T, "drawdown": T, "sentiment": .30}, 7),
    "B  35/20/15/30, F&G 7T":   ({"x200w": .35, "mayer": .20, "drawdown": .15, "sentiment": .30}, 7),
    "C  wie B, MVRV statt Mayer": ({"x200w": .35, "mvrv": .20, "drawdown": .15, "sentiment": .30}, 7),
    "D  wie A, MVRV statt Mayer": ({"x200w": T, "mvrv": T, "drawdown": T, "sentiment": .30}, 1),
}
CYCLES = [("2018", "2021"), ("2022", "2025"), ("2026", None)]
DEFAULT = [75, 55, 35, 0]
GRID = [[g, y, n, 0] for g, y, n in itertools.product(range(65, 90, 5), range(45, 70, 5), range(25, 50, 5))
        if g - y >= 10 and y - n >= 10]


def dca(p, zones, coin, floors):
    """Ø-Kaufpreis Zonen-DCA ggü. gleichmäßigem Sparen (−0,10 = 10 % günstiger) und Kapitalfaktor."""
    mult = dict(zip(floors, (m for _, m in BUY_MULTIPLIER[coin])))
    z = zones.resample("MS").first()
    buys = p.reindex(z.index)
    amt = z.map(mult)
    return (amt.sum() / (amt / buys).sum()) / (len(buys) / (1 / buys).sum()) - 1, amt.mean()


def hit_rate(p, zones, floor):
    """Anteil Monatsanfänge in der Zone mit Plus nach 1 Jahr (nicht überlappend)."""
    z = zones.resample("MS").first()
    fwd = (p.shift(-365) / p - 1).reindex(z.index)
    r = fwd[(z == floor) & fwd.notna()]
    return (r > 0).mean() if len(r) else float("nan"), len(r)


def flips_per_year(zones):
    return (zones != zones.shift()).iloc[1:].sum() / (len(zones) / 365)


def main():
    f = fetch_fng()
    for coin, (ticker, *_) in COINS.items():
        p = prices(ticker, HISTORY_START[coin])
        mvrv = fetch_mvrv(coin)
        scores = {v: accumulation_score(p, f, mvrv, w, s) for v, (w, s) in VARIANTS.items()}
        common = pd.concat([o["complete"] for o in scores.values()], axis=1).all(axis=1)
        common = common[common].index
        print(f"\n######## {coin}  (alle Varianten vollständig ab {common[0].date()})")

        print("\nJe Zyklus, feste Grenzen 75/55/35: Ø-Kaufpreis ggü. gleichmäßigem Sparen | Kapital | "
              "🟢 im Plus nach 1 J. (Monate)")
        zones = {v: zone_series(o["score"].reindex(common)) for v, o in scores.items()}
        for v, z in zones.items():
            cells = []
            for a, b in CYCLES:
                zz = z[a:b]
                if len(zz) < 60:
                    continue
                imp, cap = dca(p, zz, coin, DEFAULT)
                hr, n = hit_rate(p, zz, 75)
                start = f"{zz.index[0]:%m/%y}"
                cells.append(f"{start}–{(b or 'heute')[-2:]}: {imp:+6.1%} {cap:.2f}x {hr:4.0%}({n:>2})")
            print(f"  {v:<27} " + " | ".join(cells) + f" | Wechsel/Jahr {flips_per_year(z):4.1f}")

        print("\nWalk-forward: Grenzen auf Trainingszyklen gewählt, gemessen im Testzyklus "
              "(Ø-Kaufpreis ggü. gleichmäßigem Sparen)")
        for v, o in scores.items():
            sc = o["score"].reindex(common)
            cells = []
            for k in (1, 2):
                train_end, (test_a, test_b) = CYCLES[k - 1][1], CYCLES[k]
                best = min(GRID, key=lambda fl: dca(p, zone_series(sc, fl)[:train_end], coin, fl)[0])
                z_best = zone_series(sc, best)
                test, _ = dca(p, z_best[test_a:test_b], coin, best)
                fixed, _ = dca(p, zone_series(sc)[test_a:test_b], coin, DEFAULT)
                cells.append(f"Test {test_a}–{(test_b or 'heute')[-2:]}: gewählt {best[:3]} → {test:+6.1%} "
                             f"(fest 75/55/35: {fixed:+6.1%})")
            print(f"  {v:<27} " + " | ".join(cells))


if __name__ == "__main__":
    main()
