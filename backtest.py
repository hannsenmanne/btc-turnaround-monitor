#!/usr/bin/env python3
"""Backtest des Accumulation-Scores für BTC und ETH (lokal ausführen: python backtest.py).

Ausgewertet wird nur der Zeitraum, in dem der Score vollständig ist (alle drei Bewertungs-Perzentile
und Fear&Greed vorhanden), also mit derselben Formel wie live. Davor fehlen Daten: Fear&Greed erst ab
2018, der 200W-SMA braucht Jahre Vorlauf, und die BTC-Kurse von yfinance beginnen erst nach dem ATH 2013.
Die Zonengrenzen wurden aus diesen Daten abgeleitet: Ergebnisse sind in-sample, kein unabhängiger Test.
"""
import pandas as pd
import requests
import yfinance as yf

from monitor import COINS, HISTORY_START, multiplier
from scoring import ZONES, accumulation_score, zone_series


def prices(ticker, start):
    s = yf.Ticker(ticker).history(start=start, interval="1d")["Close"].dropna()
    s.index = s.index.tz_localize(None).normalize()
    return s


def fng():
    j = requests.get("https://api.alternative.me/fng/?limit=0", timeout=30).json()["data"]
    return pd.Series({pd.Timestamp(int(d["timestamp"]), unit="s").normalize(): int(d["value"])
                      for d in j}).sort_index()


def fmt(r):
    return (f"{r.mean()*100:>5.0f}% / {r.median()*100:>5.0f}% / {r.gt(0).mean()*100:>3.0f}% / "
            f"{r.min()*100:>5.0f}%  (n={len(r)})") if len(r) else "n/a"


def buckets(name, p, sc):
    print(f"\n===== {name}  (vollständiger Score {sc.index[0].date()} – {sc.index[-1].date()}) =====")
    fw = {h: p.shift(-h) / p - 1 for h in (365, 730)}
    edges = [z[0] for z in ZONES][::-1] + [101]
    print("Rendite nach 1/2 Jahren: Ø / Median / Anteil im Plus / schlechtester Fall")
    print(f"{'Score':<9}{'Tage':>6} | " + " | ".join(f"{h//365} Jahr(e)".ljust(42) for h in fw))
    for lo, hi in zip(edges[:-1], edges[1:]):
        days = sc.index[(sc >= lo) & (sc < hi)]
        print(f"{lo:>3}-{min(hi, 100):<5}{len(days):>6} | "
              + " | ".join(fmt(fw[h].reindex(days).dropna()) for h in fw))
    print(f"{'Alle':<9}{len(sc):>6} | " + " | ".join(fmt(fw[h].reindex(sc.index).dropna()) for h in fw))


def dca(coin, label, p, zones):
    """Monatlicher Kauf: Standard-DCA (1x) vs. nach Zone gewichtet (mit Hysterese, wie live).
    Vergleich von Ø-Kaufpreis und Rendite auf das eingesetzte Kapital."""
    buys = p.reindex(zones.index).resample("MS").first()
    amounts = {"Plain DCA": pd.Series(1.0, index=buys.index),
               "Zonen-DCA": zones.resample("MS").first().map(lambda z: multiplier(coin, z))}
    print(f"\n{label} monatlich {buys.index[0].date()} – {buys.index[-1].date()}:")
    for kind, amt in amounts.items():
        coins, spent = (amt / buys).sum(), amt.sum()
        print(f"  {kind:<10} Ø-Kaufpreis {spent / coins:>9,.0f} $ | "
              f"Rendite auf eingesetztes Kapital {(coins * p.iloc[-1] / spent - 1) * 100:>6.0f}% | "
              f"eingesetzt {spent:.0f} Monatsraten")


def main():
    f = fng()
    for name, (ticker, *_) in COINS.items():
        p = prices(ticker, HISTORY_START[name])
        out = accumulation_score(p, f)
        sc = out["score"][out["complete"]]
        buckets(name, p, sc)
        zones = zone_series(sc)
        dca(name, name, p, zones)
        dca(name, name + " (ab 2022)", p, zones["2022":])


if __name__ == "__main__":
    main()
