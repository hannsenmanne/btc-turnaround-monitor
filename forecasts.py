"""Experimental direction forecasts. Prices and signals are dated by UTC close."""
import pandas as pd

HORIZONS = (30, 90)
METHODS = ("base", "live_only", "logit", "forest")
MIN_WEEKS = 78


def features(price, live):
    p = price.asfreq("D")
    changes = p.pct_change(fill_method=None)
    return pd.DataFrame({
        "live": live.reindex(p.index),
        "momentum7": p / p.shift(7) - 1,
        "momentum90": p / p.shift(90) - 1,
        "trend": p / p.rolling(50).mean() - 1,
        "volatility": changes.rolling(30).std(),
        "drawdown": p / p.rolling(365).max() - 1,
    }).replace([float("inf"), -float("inf")], float("nan"))


def outcomes(price, horizon):
    """Signal t, buy close t+1, exit close t+1+h. Never label an unknown exit as down."""
    p = price.asfreq("D")
    return p.shift(-1-horizon) / p.shift(-1) - 1


def predict(x, returns, day, horizon):
    if day not in x.index or x.loc[day].isna().any():
        return None
    cutoff = day - pd.Timedelta(days=horizon + 1)
    # Weekly training anchors reduce dependence. Labels can overlap within training.
    train = x.loc[:cutoff:7].dropna()
    y = returns.reindex(train.index).dropna().gt(0).astype(int)
    if len(y) < MIN_WEEKS or y.nunique() != 2 or y.value_counts().min() < 10:
        return None

    # Lazy imports keep an unavailable research dependency outside the live path.
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    train, current = train.loc[y.index], x.loc[[day]]

    def logistic(columns):
        model = make_pipeline(StandardScaler(), LogisticRegression(C=.1, max_iter=500))
        model.fit(train[columns], y)
        return float(model.predict_proba(current[columns])[0, 1])

    forest = RandomForestClassifier(n_estimators=100, max_depth=3, min_samples_leaf=15,
                                    random_state=42, n_jobs=1)
    forest.fit(train, y)
    return {"base": float(y.mean()), "live_only": logistic(["live"]),
            "logit": logistic(list(x.columns)), "forest": float(forest.predict_proba(current)[0, 1]),
            "n": len(y), "last_exit": (y.index[-1] + pd.Timedelta(days=horizon+1)).date().isoformat()}


def latest(price, live):
    x = features(price, live)
    return {str(h): predict(x, outcomes(price, h), x.index[-1], h) for h in HORIZONS}


def summary(results):
    parts = []
    for h in HORIZONS:
        row = results.get(str(h))
        if row:
            parts.append(f"{h}T {row['logit']:.0%}/{row['forest']:.0%}")
    return "Test: Plus ab nächstem Schluss (Logit/Random Forest) · " + " · ".join(parts) if parts else "Prognosetest: –"


def evaluate(price, live, horizon, start="2022-01-01"):
    """Disjoint test windows, refitting at each origin with only matured outcomes."""
    x = features(price, live)
    returns = outcomes(price, horizon)
    last_entry = x.index[-1] - pd.Timedelta(days=horizon)
    rows = []
    for entry in pd.date_range(start, last_entry, freq=f"{horizon}D"):
        day = entry - pd.Timedelta(days=1)
        if day not in returns.index or pd.isna(returns.loc[day]):
            continue
        result = predict(x, returns, day, horizon)
        if result:
            rows.append(dict(signal=day, realized=returns.loc[day], live_score=x.at[day, "live"], **result))
    return pd.DataFrame(rows)


def metrics(table):
    from sklearn.metrics import roc_auc_score

    up = table.realized.gt(0).astype(int)
    rows = {}
    for key in (*METHODS, "live_score"):
        values = table[key]
        row = {"auc": roc_auc_score(up, values) if up.nunique() == 2 else None}
        if key != "live_score":  # A valuation percentile is not a probability.
            row["brier"] = ((values - up) ** 2).mean()
            row["accuracy"] = (values.ge(.5) == up).mean()
        rows[key] = row
    return pd.DataFrame.from_dict(rows, orient="index")


if __name__ == "__main__":
    from monitor import COINS, HISTORY_START, completed_closes, fetch_fng, yf
    from scoring import accumulation_score

    sentiment = fetch_fng()
    for coin, (ticker, *_) in COINS.items():
        p = completed_closes(yf.Ticker(ticker).history(start=HISTORY_START[coin], interval="1d"))
        frame = accumulation_score(p, sentiment)
        score = frame.score.where(frame.complete)
        for h in HORIZONS:
            sample = evaluate(p, score, h)
            print(coin, h, "days, n =", len(sample))
            if not sample.empty:
                print(metrics(sample).round(3))
