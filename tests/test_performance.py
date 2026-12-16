import json

import pandas as pd
import pytest

from performance import compare, report


def forecast(day, probability=.8, live=80, coin="BTC"):
    values = {"base": .5, "live_only": .6, "logit": probability, "forest": 1-probability}
    return {"coin": coin, "version": "v3", "close": str(day.date()), "live": live,
            "observed": (day + pd.Timedelta(days=1, hours=20)).isoformat() + "Z",
            "forecasts": {"30": values, "90": values}}


def prices(n=100):
    return pd.Series(100., index=pd.date_range("2026-12-15", periods=n))


@pytest.mark.parametrize("horizon,expected", [(30, "2027-01-15"), (90, "2027-03-16")])
def test_exact_maturity_and_next_close(horizon, expected):
    p = prices(horizon + 2)
    p.iloc[0], p.iloc[1], p.iloc[-1] = 45, 80, 100
    records = [forecast(p.index[0])]
    waiting = compare(records, "BTC", p.iloc[:-1], horizon)
    assert waiting["next"] == expected and waiting["pending"] == 1
    assert waiting["count"] == 0 and not waiting["metrics"]
    result = compare(records, "BTC", p, horizon)
    assert result["count"] == 1 and result["next"] is None
    assert result["recent"][0]["realized"] == pytest.approx(.25)
    assert result["metrics"]["logit"]["auc"] is None
    assert result["metrics"]["logit"]["brier"] == pytest.approx(.04)
    json.dumps(result, allow_nan=False)


def test_paired_results_direction_tie_and_ranking():
    p = prices()
    p.iloc[31:34] = [120., 100., 80.]
    records = [forecast(p.index[i], prob, score) for i, (prob, score) in
               enumerate([(.9, 20), (.4, 50), (.1, 80)])]
    result = compare(records, "BTC", p, 30)
    stats = result["metrics"]
    assert stats["live_score"]["auc"] == 0 and stats["live_score"]["rho"] == -1
    assert stats["live_score"]["brier"] is None
    assert stats["logit"]["auc"] == stats["logit"]["rho"] == stats["logit"]["accuracy"] == 1
    assert stats["forest"]["accuracy"] == 0
    assert stats["live_only"]["accuracy"] == pytest.approx(1/3)
    assert result["recent"][0]["realized"] == pytest.approx(-.2)


def test_incomplete_pairs_missing_prices_late_logs_and_duplicates():
    p = prices()
    records = [forecast(day) for day in p.index[:5]]
    records[0]["observed"] = "2026-12-17T00:00:00+00:00"
    records[1]["forecasts"]["30"]["logit"] = float("nan")
    records.append(records[-1])
    result = compare(records, "BTC", p.drop(p.index[[3, 34]]), 30)
    assert (result["excluded"], result["missing"], result["count"]) == (2, 2, 1)


def test_log_filters_versions_and_assets(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = prices()
    row = forecast(p.index[0])
    rows = [dict(row, version="v2"), dict(row, coin="ETH"), forecast(p.index[1])]
    (tmp_path / "shadow.jsonl").write_text("bad line\n" + "\n".join(map(json.dumps, rows)))
    assert report("ETH", p)["30"]["recent"][0]["entry"] == "2026-12-16"
    assert report("BTC", p)["90"]["recent"][0]["entry"] == "2026-12-17"
