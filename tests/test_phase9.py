import pandas as pd
import pytest

import calibration
import phase9


def monthly():
    return pd.DataFrame({"A": 60., "B": list(range(35, 71))},
                        index=pd.date_range("2020-12-31", periods=36, freq="ME"))


def test_cutoff_and_minimum_history():
    scores = monthly()
    cutoff = scores.index[24]
    assert calibration.fit(scores.B, scores.index[23]) is None
    assert calibration.fit(scores.B, cutoff) == (40, 46, 53)
    expected = phase9.walk(scores).cuts
    scores.loc[cutoff:, "B"] = 1
    assert phase9.walk(scores).cuts.equals(expected)
    assert calibration.fit(scores.B * 0, cutoff) is None


def test_invalid_duplicate_month():
    s = monthly().B
    with pytest.raises(ValueError):
        calibration.fit(pd.concat([s, s]), s.index[-1])


@pytest.mark.parametrize("coin,cuts", [("BTC", (42, 53, 62)), ("ETH", (44, 53, 63))])
def test_thresholds_and_missing(coin, cuts):
    assert calibration.describe(coin, None) is None
    assert calibration.describe(coin, float("nan")) is None
    for i, cut in enumerate(cuts):
        assert calibration.describe(coin, cut)["label"] == calibration.LABELS[i+1]
        assert calibration.describe(coin, cut-.01)["label"] == calibration.LABELS[i]


def test_walk_forward_equal_cash_and_hysteresis():
    scores = monthly()
    scores.iloc[24:27, 1] = [52, 54, 59]
    decisions = phase9.walk(scores)
    assert decisions.index[0] == pd.Timestamp("2023-01-01")
    assert decisions.calibrated.iloc[:3].tolist() == [55, 75, 75]
    assert decisions.adaptive_buffered.iloc[:3].tolist() == [55, 55, 75]
    prices = pd.Series(100., index=pd.date_range("2022-12-31", "2023-12-01"))
    prices.iloc[0] = 50
    result = phase9.compare("BTC", prices, scores)
    assert len(result) == 5 and result.excess_pct.abs().max() < 1e-10
    assert phase9.compare("BTC", prices.iloc[:-1], scores).empty
