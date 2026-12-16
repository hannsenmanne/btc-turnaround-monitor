import numpy as np
import pandas as pd
import pytest

import forecasts as f


def series():
    dates = pd.date_range("2019-01-01", periods=1500)
    rng = np.random.default_rng(42)
    price = pd.Series(100 * np.exp(rng.normal(0, .02, len(dates)).cumsum()), index=dates)
    return price, pd.Series(rng.uniform(0, 100, len(dates)), index=dates)


def test_next_close_and_unknown_outcomes():
    price, _ = series()
    ret = f.outcomes(price, 30)
    assert ret.iloc[0] == pytest.approx(price.iloc[31] / price.iloc[1] - 1)
    assert ret.tail(31).isna().all()
    assert pd.isna(f.outcomes(price.drop(price.index[1]), 30).iloc[0])


@pytest.mark.parametrize("h", f.HORIZONS)
def test_forecast_does_not_see_future_prices_or_scores(h):
    price, score = series()
    day = price.index[-200]
    a = f.predict(f.features(price, score), f.outcomes(price, h), day, h)
    b = f.predict(f.features(price.loc[:day], score.loc[:day]),
                  f.outcomes(price.loc[:day], h), day, h)
    assert a == b
    assert pd.Timestamp(a["last_exit"]) <= day
    assert all(0 <= a[key] <= 1 for key in f.METHODS)


def test_missing_features_and_single_class_abstain():
    p, score = series()
    assert f.latest(p.iloc[:450], score) == {"30": None, "90": None}
    assert f.latest(p, score.iloc[:-1]) == {"30": None, "90": None}
    assert f.latest(p.sort_values().reset_index(drop=True).set_axis(p.index), score) == {"30": None, "90": None}
    assert f.summary({}).endswith("–")


def test_common_windows_and_baselines():
    p, score = series()
    table = f.evaluate(p, score, 90)
    assert len(table) >= 3
    assert (table.signal.diff().dropna().dt.days >= 90).all()
    assert (pd.to_datetime(table.last_exit) <= table.signal).all()
    result = f.metrics(table)
    assert set(result.index) == {*f.METHODS, "live_score"}
    assert pd.isna(result.loc["live_score", "brier"])
    assert result.loc["base", "brier"] == pytest.approx(
        np.mean((table.base - (table.realized > 0).astype(float)) ** 2))
