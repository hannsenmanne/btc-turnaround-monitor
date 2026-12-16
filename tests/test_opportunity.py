import pandas as pd
import pytest

import opportunity as o
import phase8


def example():
    test = dict(candidate=96, trend=0, risk=99,
                forecasts={h: dict(logit=.6, forest=.4) for h in ("30", "90")})
    context = dict(network=dict(AdrActCnt=-10, TxCnt=10), macro=dict(breadth=20))
    return test, context


def test_weights_and_direction():
    for weights in [o.FIXED, o.NO_ML, *o.REGIMES.values()]:
        assert sum(weights) == pytest.approx(1) and min(weights) >= 0
    test, ctx = example()
    result = o.calculate(96, test, ctx)
    assert result["phase"] == "Kapitulation"
    assert result["B"] == pytest.approx(49.05)
    assert result["factors"]["network"] == 50
    assert result["C"] == pytest.approx(51.35)
    test["risk"] = 0
    assert o.calculate(96, test, ctx)["B"] > result["B"]


def test_missing_values_never_reweighted():
    test, ctx = example()
    del test["forecasts"]["90"]
    score = o.calculate(96, test, ctx)
    assert score["B"] is None and score["C"] is not None
    ctx["network"]["TxCnt"] = None
    assert o.calculate(96, test, ctx) is None
    assert o.calculate(96, test, None) is None


def test_optimized_weights_ignore_unmatured_labels():
    dates = pd.date_range("2020-01-31", periods=24, freq="ME")
    history = pd.DataFrame({key: range(24) for key in o.FACTORS}, index=dates)
    history["r90"] = history.trend / 100
    day = dates[-1]
    assert phase8.fit_weights(history, dates[10]) is None
    before = phase8.fit_weights(history, day)
    history.loc[day-pd.Timedelta(days=90):, "r90"] = -1
    assert phase8.fit_weights(history, day) == pytest.approx(before)
    assert sum(before) == pytest.approx(1)


def test_next_close_and_shared_annual_budget():
    dates = pd.date_range("2021-12-31", periods=12, freq="ME")
    frame = pd.DataFrame(80., index=dates, columns=phase8.MODELS)
    p = pd.Series(100., index=pd.date_range("2021-12-31", "2022-12-01"))
    p.iloc[0] = 50
    result = phase8.annual("BTC", p, frame)
    assert len(result) == 5 and result.excess.abs().max() < 1e-10
    assert phase8.annual("BTC", p, frame.iloc[1:]).empty
