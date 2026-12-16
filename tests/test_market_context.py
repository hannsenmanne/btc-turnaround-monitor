import pandas as pd
import pytest

from market_context import macro, network

DAY = pd.Timestamp("2026-12-15")


def records():
    return [{"asset": "btc", "time": str(day), "AdrActCnt": "100",
             "TxCnt": "10" if i < 7 else "12"}
            for i, day in enumerate(pd.date_range(end=DAY, periods=16))]


def test_two_completed_weeks_and_publication_lag():
    rows = records()
    rows[-1]["TxCnt"] = "5000000"
    result = network(rows, "BTC", DAY)
    assert result["end"] == "2026-12-13"
    assert result["AdrActCnt"] == 0
    assert result["TxCnt"] == pytest.approx(20)
    assert network(rows, "ETH", DAY)["TxCnt"] is None


def test_bad_chain_data_is_not_zero():
    rows = records()
    rows[2]["AdrActCnt"] = "NaN"
    result = network(rows, "BTC", DAY)
    assert result["AdrActCnt"] is None and result["TxCnt"] is not None
    assert network(rows[1:], "BTC", DAY)["TxCnt"] is None


def markets():
    dates = pd.date_range(end=DAY + pd.Timedelta(days=1), periods=32)
    return {k: pd.Series([100.] * 30 + [v, 9999.], index=dates)
            for k, v in {"S&P 500": 110, "HYG": 98, "IEF": 96, "VIX": 90,
                         "Dollar-Index": 95, "US-Zins 10J": 101}.items()}


def test_macro_directions_and_ratio_ignore_future():
    result = macro(markets(), DAY)
    assert result["breadth"] == 80
    assert result["changes"]["HYG/IEF"]["pct"] == pytest.approx((98/96-1)*100)


def test_partial_or_stale_macro_never_rescaled():
    series = markets()
    series["HYG"] = series["HYG"].iloc[:-6]
    del series["VIX"]
    result = macro(series, DAY)
    assert result["breadth"] is None
    assert len(result["changes"]) == 3
