"""Chronological research comparison with equal cash and next-close execution."""
import pandas as pd

from monitor import COINS, HISTORY_START, completed_closes, fetch_fng, fetch_mvrv, multiplier, yf
from scoring import accumulation_score, zone_series
from shadow import models


def datasets():
    fng = fetch_fng()
    for coin, (ticker, *_) in COINS.items():
        prices = completed_closes(yf.Ticker(ticker).history(start=HISTORY_START[coin], interval="1d"))
        if prices.asfreq("D").isna().any() or (prices <= 0).any():
            raise ValueError(f"{coin}: Kurslücke oder ungültiger Kurs")
        chain = fetch_mvrv(coin) if coin == "BTC" else None
        yield coin, prices, signals(coin, prices, fng, chain)


def signals(coin, prices, fng, chain):
    live = accumulation_score(prices, fng)
    frame = models(coin, prices, fng, chain)
    frame["live"] = live.score.where(live.complete)
    return frame


def samples(prices, frame, horizon, start="2022-01-01"):
    """Non-overlapping holding periods. Use only yesterday's signals at entry."""
    dates = pd.date_range(start, prices.index[-1] - pd.Timedelta(days=horizon), freq=f"{horizon}D")
    result = frame.shift(freq="D").reindex(dates).copy()
    result["return"] = (prices.shift(-horizon) / prices - 1).reindex(dates)
    low = prices.rolling(horizon + 1).min().shift(-horizon)
    result["loss"] = (1 - low / prices).reindex(dates)
    return result.dropna()


def rank(x, y):
    if len(x) < 3 or x.nunique() < 2 or y.nunique() < 2:
        return float("nan")
    return float(x.rank().corr(y.rank()))


def units(prices, multipliers, fee):
    """12 monthly contributions prefunded. No borrowing or interest."""
    if len(prices) != 12 or len(multipliers) != 12 or not 0 <= fee < 1:
        raise ValueError("Zwölf Monatskäufe und gültige Gebühren erforderlich")
    cash, total = 12., 0.
    for i, (price, weight) in enumerate(zip(prices, multipliers)):
        spend = cash if i == 11 else min(cash, weight)
        total += spend * (1 - fee) / price
        cash -= spend
    return total


def annual(coin, prices, frame, start=2022, fee=.001):
    """Fixed models evaluated chronologically without fitting thresholds on test years."""
    zones = pd.DataFrame({k: zone_series(frame[k]) for k in ("live", "candidate")})
    entries = zones.shift(freq="D")
    rows = []
    for year in range(start, prices.index[-1].year + 1):
        dates = pd.date_range(f"{year}-01-01", periods=12, freq="MS")
        buys = prices.reindex(dates)
        signals = entries.reindex(dates)
        if buys.isna().any() or signals.isna().any().any():
            continue
        baseline = units(buys, [1.] * 12, fee)
        row = {"year": year, "dca_units": baseline}
        for key in signals:
            weights = [multiplier(coin, v) for v in signals[key]]
            row[key] = units(buys, weights, fee) / baseline - 1
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    for coin, prices, frame in datasets():
        print(coin, "Mehr Coins relativ zu DCA (0.01 = 1 %)")
        print(annual(coin, prices, frame).to_string(index=False))
        for h in (30, 90, 180, 365):
            s = samples(prices, frame, h)
            print(f"{h} Tage, n={len(s)} | Spearman gegen Rendite",
                  {k: round(rank(s[k], s["return"]), 3) for k in ("live", "candidate", "trend")},
                  "Risiko gegen Verlust", round(rank(s.risk, s.loss), 3))


if __name__ == "__main__":
    main()
