"""Matched monthly walk-forward comparison. Run: python phase8.py [--cache DIR]."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

import backtest
import forecasts
import market_context
import monitor
from opportunity import FACTORS, FIXED, calculate
from scoring import zone_series

MODELS = list("ABCDE")


def load(cache):
    if cache:
        def read(name):
            return pd.read_csv(cache / (name + ".csv"), index_col=0, parse_dates=True).iloc[:, 0]
        series = {k: read(v) for k, v in zip(monitor.MACRO, ("VIX", "TNX", "USD"))}
        series.update({k: read(v) for k, v in market_context.EXTRA.items()})
        for coin in monitor.COINS:
            p = read(coin)
            chain = read("BTCm") if coin == "BTC" else None
            rows = pd.read_csv(cache / (coin+"net.csv")).to_dict("records")
            yield coin, p, backtest.signals(coin, p, read("fng"), chain), series, rows
    else:
        tickers = {k: v[0] for k, v in monitor.MACRO.items()}
        series = {k: monitor.completed_closes(monitor.yf.Ticker(v).history(start="2018-01-01", interval="1d"))
                  for k, v in {**tickers, **market_context.EXTRA}.items()}
        for coin, p, frame in backtest.datasets():
            params = dict(assets=coin.lower(), metrics="AdrActCnt,TxCnt", frequency="1d",
                          start_time="2018-01-01", page_size=10000)
            rows = monitor.get_data(monitor.COINMETRICS_URL, params=params, timeout=30).json()["data"]
            yield coin, p, frame, series, rows


def fit_weights(history, day):
    # A row's 90-day outcome becomes observable only after the next-close entry + 90 days.
    mature = history.loc[:day-pd.Timedelta(days=91)].dropna(subset=[*FACTORS, "r90"])
    if len(mature) < 12:
        return None
    x = mature[list(FACTORS)].to_numpy() / 100
    y = mature.r90.clip(-1, 1).to_numpy()
    coef = Ridge(alpha=1., positive=True).fit(x, y).coef_
    if coef.sum() == 0:
        return np.array(FIXED)
    return .5 * np.array(FIXED) + .5 * coef / coef.sum()


def monthly_scores(coin, p, frame, series, rows):
    x = forecasts.features(p, frame.live)
    targets = {h: forecasts.outcomes(p, h) for h in (30, 90, 180, 365)}
    output = []
    for day in pd.date_range("2019-01-31", p.index[-1]-pd.Timedelta(days=1), freq="ME"):
        test = frame.loc[day].to_dict()
        if not np.isfinite(list(test.values())).all():
            continue
        test["forecasts"] = {str(h): forecasts.predict(x, targets[h], day, h) for h in (30, 90)}
        context = {"network": market_context.network(rows, coin, day),
                   "macro": market_context.macro(series, day)}
        score = calculate(test["live"], test, context)
        if not score or score["B"] is None:
            continue
        output.append(dict(day=day, A=test["live"], **{k: score[k] for k in "BCD"},
                           **score["factors"], **{f"r{h}": t.loc[day] for h,t in targets.items()}))
    if not output:
        raise ValueError(f"{coin}: keine gemeinsamen Daten")
    return pd.DataFrame(output).set_index("day")


def simulate(coin, p, frame, series, rows):
    df = monthly_scores(coin, p, frame, series, rows)
    df["E"] = np.nan
    for day in df.index:
        weights = fit_weights(df, day)
        if weights is not None:
            df.loc[day, "E"] = float(df.loc[day, list(FACTORS)].to_numpy() @ weights)
    return df.dropna(subset=MODELS)


def annual(coin, p, df):
    zones = df[MODELS].apply(zone_series).shift(freq="D")
    out = []
    for year, z in zones.groupby(zones.index.year):
        if len(z) != 12:
            continue
        prices = p.loc[z.index]
        base = backtest.units(prices, [1.] * 12, .001)
        for k in MODELS:
            weights = [monitor.multiplier(coin, v) for v in z[k]]
            units = backtest.units(prices, weights, .001)
            out.append(dict(coin=coin, year=year, model=k, excess=100*(units/base-1),
                            average_cost=12/units))
    return pd.DataFrame(out)


def diagnostics(p, df):
    """Monthly ranking and upper-score group. Forward windows overlap."""
    rows = []
    for h in (30, 90, 180, 365):
        low = p.rolling(h + 1).min().shift(-h-1) / p.shift(-1) - 1
        series = df.dropna(subset=[f"r{h}"])
        for k in MODELS:
            r = series[f"r{h}"]
            high = series[k] >= 75
            rows.append(dict(days=h, model=k, n=len(r), rank=backtest.rank(series[k], r),
                             signals=int(high.sum()), median_return=r[high].median(),
                             false_rate=(r[high] <= 0).mean(),
                             worst_entry_loss=low.reindex(r[high].index).min()))
    return pd.DataFrame(rows)


def risk_report(coin, p, df):
    """Prefunded account from first to last monthly purchase date each year."""
    zones = df[MODELS].apply(zone_series).shift(freq="D")
    records = []
    for year, z in zones.groupby(zones.index.year):
        if len(z) != 12:
            continue
        path = p.loc[z.index[0]:z.index[-1]]
        for k in [*MODELS, "DCA"]:
            cash, units = 12., 0.
            equity = []
            for day, close in path.items():
                if day in z.index:
                    weight = 1. if k == "DCA" else monitor.multiplier(coin, z.at[day, k])
                    spend = cash if day == z.index[-1] else min(weight, cash)
                    units += spend * .999 / close
                    cash -= spend
                equity.append(cash + units * close)
            nav = pd.Series([12., *equity])
            r = nav.pct_change().dropna()
            records.append(dict(year=year, model=k, drawdown=(nav / nav.cummax() - 1).min(),
                                sharpe=np.sqrt(365)*r.mean()/r.std() if r.std() else np.nan))
    return pd.DataFrame(records)


def lows(p, df):
    # Ex-post evaluation only. Within 10% of the local low over +/- 45 days.
    minimum = p.rolling(91, center=True).min()
    entry = df.index + pd.Timedelta(days=1)
    ratio = (p / minimum).reindex(entry).dropna()
    near = ratio[ratio <= 1.1].index - pd.Timedelta(days=1)
    return {k: (int((df.loc[near, k] >= 75).sum()), len(near)) for k in MODELS}


def results(coin, p, df):
    a = annual(coin, p, df)
    print(coin, len(df), df.index[0], df.index[-1])
    if not a.empty:
        print(a.pivot(index="year", columns="model", values="excess").round(2))
        print(a.groupby("model")[["excess", "average_cost"]].mean().round(2))
        print(risk_report(coin, p, df).groupby("model").mean()[["drawdown", "sharpe"]].round(3))
    print("Tiefpunkte", lows(p, df))
    print(diagnostics(p, df).round(3).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    for args in load(parser.parse_args().cache):
        coin, p = args[:2]
        df = simulate(*args)
        results(coin, p, df)
