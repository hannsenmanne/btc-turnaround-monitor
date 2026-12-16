import numpy as np
import pandas as pd
import pytest

from backtest import annual, samples, units
from scoring import accumulation_score
from shadow import latest, models
from walkforward import walk_forward


def history():
    dates = pd.date_range("2018-01-01", periods=1600)
    return pd.Series(np.linspace(100., 500., len(dates)), index=dates)


def test_eth_has_no_sentiment_dependency():
    p = history()
    a = models("ETH", p, None)
    b = models("ETH", p, pd.Series(100., index=p.index))
    pd.testing.assert_frame_equal(a, b)
    assert a.candidate.iloc[-1] == pytest.approx(accumulation_score(p).valuation.iloc[-1])
    assert pd.isna(a.candidate.iloc[0])


def test_chain_lag_and_missing_observation():
    p = history()
    f = pd.Series(50., index=p.index)
    m = p.copy()
    before = models("BTC", p, f, m)
    m.iloc[-2:] = .1
    pd.testing.assert_frame_equal(before, models("BTC", p, f, m))
    m.iloc[-3] = .1
    assert models("BTC", p, f, m).candidate.iloc[-1] > before.candidate.iloc[-1]
    assert latest(models("BTC", p, f, m.drop(m.index[-3])))["candidate"] is None
    assert latest(models("BTC", p, None, m))["candidate"] is None


def test_independent_risk_and_trend():
    p = history()
    p.iloc[-1] *= .2
    frame = models("BTC", p, None)
    assert frame.trend.iloc[-2] == 100
    assert frame.trend.iloc[-1] == 0
    assert frame.risk.iloc[-1] == 100
    assert frame.candidate.isna().all()
    pd.testing.assert_frame_equal(frame.iloc[:-1], models("BTC", p.iloc[:-1], None))


def test_execution_and_nonoverlap():
    p = history()
    frame = pd.DataFrame({"live": p})
    s = samples(p, frame, 90, start=p.index[1])
    assert s.live.iloc[0] == p.iloc[0]
    assert s["return"].iloc[0] == pytest.approx(p.iloc[91] / p.iloc[1] - 1)
    assert (s.index.to_series().diff().dropna().dt.days == 90).all()
    assert s.index[-1] + pd.Timedelta(days=90) <= p.index[-1]
    assert s.loss.eq(0).all()


@pytest.mark.parametrize("weight", [.5, 1, 2.5])
def test_equal_capital(weight):
    assert units([2.] * 12, [weight] * 12, .001) == pytest.approx(6 * .999)


def test_monthly_entry_uses_prior_close_and_skips_partial_years():
    p = pd.Series(1., index=pd.date_range("2021-12-31", "2023-02-01"))
    p.iloc[1] = .5
    frame = pd.DataFrame({"live": 0., "candidate": 0.}, index=p.index)
    frame.iloc[0] = 100
    a = annual("BTC", p, frame, fee=0)
    assert list(a.year) == [2022]
    assert a.live.iloc[0] == pytest.approx(14.5 / 13 - 1)
    assert annual("BTC", p, frame.iloc[1:]).empty


def test_selection_excludes_test_year():
    data = pd.DataFrame({"year": [2022, 2023, 2024], "live": [.1, .2, -.8],
                         "candidate": [.0, .1, .9]})
    assert walk_forward(data)[0][:3] == (2024, "live", -.8)
