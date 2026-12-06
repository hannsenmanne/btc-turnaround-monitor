# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A BTC/ETH accumulation monitor for long-term buyers: a deterministic Python script (no LLM) that scores 0–100 how cheap each coin is versus its own history and sends a German Telegram report. It runs on GitHub Actions. User-facing text (Telegram messages, README, code comments) is German; keep it that way. `README.md` documents the score, the message lines, backtest and walk-forward results, and what is intentionally left out. `beschreibung.md` (gitignored) is the original, outdated spec.

## Commands

```bash
pip install -r requirements-dev.txt                    # Python 3.11 (CI); versions are pinned
pytest                                                 # offline test suite (pytest.ini sets pythonpath/testpaths)
pytest tests/test_monitor.py::test_slot_day -q         # single test
SCHEDULE="30 7 * * *" python monitor.py --dry-run      # live data, prints the message, sends nothing, writes no state
python backtest.py                                     # zone buckets + monthly DCA comparison (network)
python walkforward.py                                  # out-of-sample comparison of score variants (network, ~10 s)
gh workflow run btc_monitor.yml -f always_notify=true  # send a real test message via Actions
```

No linter is configured.

## Architecture

- **`scoring.py`**: pure functions, no I/O. `accumulation_score()` turns daily closes, plus Fear & Greed and an optional MVRV series, into a DataFrame:
  - Each metric is ranked against a rolling 4-year window (`_rolling_pct`). That ranking is how look-ahead is avoided, and `test_no_lookahead` guards it.
  - Weighting comes from `WEIGHTS`; Fear & Greed is averaged over `FNG_SMOOTH` days.
  - `complete` is True only when every weighted input exists. Gaps of up to `FNG_MAX_GAP` days are bridged.

  The same file also handles zones: `zone()` and `zone_series()` apply hysteresis, `zone_stats()` gives the historical outcome per zone, and `last_as_cheap()` gives the absolute "last this low" anchor.
- **`monitor.py`**: data fetching and the run itself.
  - Sources: yfinance closes (completed candles only), alternative.me Fear & Greed, cryptoetf.today ETF flows, Binance→Bybit→OKX funding fallback, yfinance macro tickers, Coin Metrics MVRV (`fetch_mvrv`, used by `walkforward.py` only).
  - `coin_score()` returns a `CoinData`; `main()` builds the message and handles `state.json`.
  - ETF flows, funding, macro and the recovery signal are info only and never enter the score.
- **`backtest.py`, `walkforward.py`**: offline evaluation. They import `COINS`, `HISTORY_START`, `BUY_MULTIPLIER` and the fetchers from `monitor.py`, so there is one source of truth. They evaluate only days where the score is `complete` (BTC from 02/2018, ETH from 10/2020).
- **`tests/`**: fully offline. `tests/test_monitor.py` has an `Env` helper that monkeypatches every fetcher, `send_telegram`, `macro_info`, `datetime` and `STATE_FILE`, then runs `main()` end to end. Any new network call in `main()` must be stubbed there, or the tests hit the network.

## Behaviour that spans files

- **Scheduling:** GitHub delays cron runs by hours, so the clock time is never used. The workflow passes the triggering cron as `SCHEDULE`. `slot_day()` maps a run to its scheduled day, and the daily report goes out once per day: whichever scheduled run first finds `state.json["last_report"]` older than that day sends it, and the date is stored only after a successful send. Manual runs (empty `SCHEDULE`) send only with `ALWAYS_NOTIFY=true`.
- **`state.json`:** stores each coin's zone as its score floor (`75/55/35/0`), not the label. Old label values are migrated, and unknown floors are dropped without an alarm. The zone is kept unchanged, with no alarm, when Fear & Greed is missing or the price data is stale (`MAX_PRICE_AGE_DAYS`).
- **Git:** the Actions bot commits `state.json` ("Update state [skip ci]") to `main`. Run `git pull --rebase` before pushing. Scheduled workflows run only from the default branch, so changes ship by pushing to `main`, and `tests.yml` runs on every push.
- **Telegram:** uses legacy Markdown. Pass dynamic text (e.g. exception messages) through `md_escape()`. `plain()` is the fallback when Telegram rejects the Markdown. The message must stay under 4096 characters.

## Changing the score

`ZONES`, `HYSTERESIS`, `WEIGHTS`, `FNG_SMOOTH` and `BUY_MULTIPLIER` (per coin; ETH is deliberately smaller) were chosen from `backtest.py` and `walkforward.py` results. The decisions and numbers are recorded in the README and in comments next to the constants. When changing any of them:
1. Rerun both scripts.
2. Compare out-of-sample results for BTC *and* ETH plus zone changes per year.
3. Update the figures quoted in `README.md`, which go stale otherwise.
