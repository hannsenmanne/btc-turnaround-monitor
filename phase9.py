"""Monthly, expanding calibration. No realized returns used to fit thresholds."""
import argparse
from pathlib import Path

import pandas as pd

import backtest
import calibration
import monitor
import phase8
from scoring import zone, zone_series

FIXED = (35, 55, 75)
FLOORS = (0, 35, 55, 75)


def walk(scores):
    """Freeze boundaries for each purchase year before its first signal."""
    fixed = zone_series(scores.B)
    live = zone_series(scores.A)
    entries = scores.index + pd.Timedelta(days=1)
    records = []
    previous_level = None
    for year in entries.year.unique():
        cutoff = pd.Timestamp(year, 1, 1) - pd.Timedelta(days=1)
        cuts = calibration.fit(scores.B, cutoff)
        if cuts is None:
            continue
        for day in scores.index[entries.year == year]:
            value = scores.at[day, "B"]
            # Carry the ordinal tier across year boundaries, not last year's numeric cut.
            floors = [*reversed(cuts), 0]
            prev = floors[3 - previous_level] if previous_level is not None else None
            previous_level = 3 - floors.index(zone(value, prev, floors))
            records.append(dict(adaptive_buffered=FLOORS[previous_level], entry=day + pd.Timedelta(days=1), cuts=cuts,
                                live=live.loc[day], buffered=fixed.loc[day],
                                fixed=FLOORS[calibration.level(value, FIXED)],
                                calibrated=FLOORS[calibration.level(value, cuts)]))
    return pd.DataFrame(records).set_index("entry") if records else pd.DataFrame()


def compare(coin, price, scores):
    decisions = walk(scores)
    if decisions.empty:
        return pd.DataFrame()
    near_low = price / price.rolling(91, center=True).min()
    future = price.shift(-90) / price - 1
    records = []
    for year, group in decisions.groupby(decisions.index.year):
        if not group.index.equals(pd.date_range(f"{year}-01-01", periods=12, freq="MS")):
            continue
        prices = price.reindex(group.index)
        if prices.isna().any() or (prices <= 0).any():
            continue
        baseline = backtest.units(prices, [1.] * 12, .001)
        near = near_low.reindex(group.index) <= 1.10
        for key in ("live", "buffered", "fixed", "calibrated", "adaptive_buffered"):
            tiers = group[key]
            weights = [monitor.multiplier(coin, tier) for tier in tiers]
            amount = backtest.units(prices, weights, .001)
            high = tiers == 75
            outcomes = future.reindex(group.index)[high].dropna()
            records.append(dict(coin=coin, year=year, model=key,
                                cuts="/".join(map(str, group.cuts.iloc[0])) if key in ("calibrated", "adaptive_buffered") else "35/55/75",
                                excess_pct=100*(amount / baseline - 1), cost=12 / amount,
                                highs=int(high.sum()), lows=int(near.sum()), caught=int((high & near).sum()),
                                matured=len(outcomes), nonpositive=int((outcomes <= 0).sum())))
    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    for args in phase8.load(parser.parse_args().cache):
        coin, price = args[:2]
        scores = phase8.monthly_scores(*args)
        print(coin, "Grenzen bis", scores.index[-1].date(),
              calibration.fit(scores.B, scores.index[-1] + pd.Timedelta(days=1)))
        results = compare(coin, price, scores)
        if results.empty:
            print("Keine vollständigen Testjahre")
            continue
        print(results.round(3).to_string(index=False))
        print(results.groupby("model").excess_pct.mean().round(3))


if __name__ == "__main__":
    main()
