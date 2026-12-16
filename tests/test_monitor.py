"""Tests für monitor.py ohne Netzwerk: Datenquellen und Telegram sind ersetzt."""
import json
from datetime import date, datetime, timezone

import pandas as pd
import pytest

import monitor

U = timezone.utc
MORNING, EVENING = "30 7 * * *", "30 19 * * *"


@pytest.mark.parametrize("now, schedule, day", [
    (datetime(2026, 12, 6, 16, 29, tzinfo=U), MORNING, date(2026, 12, 6)),   # Morgenlauf 9 h zu spät
    (datetime(2026, 12, 6, 1, 4, tzinfo=U), EVENING, date(2026, 12, 5)),     # Abendlauf nach Mitternacht
    (datetime(2026, 12, 3, 20, 14, tzinfo=U), EVENING, date(2026, 12, 3)),
    (datetime(2026, 12, 1, 7, 30, tzinfo=U), MORNING, date(2026, 12, 1)),
])
def test_slot_day(now, schedule, day):
    assert monitor.slot_day(now, schedule) == day


def test_multiplier_per_coin():
    assert [monitor.multiplier("BTC", lo) for lo in (75, 55, 35, 0)] == [2.5, 1.5, 1.0, 0.5]
    assert [monitor.multiplier("ETH", lo) for lo in (75, 55, 35, 0)] == [1.5, 1.25, 1.0, 0.5]
    assert set(monitor.BUY_MULTIPLIER) == set(monitor.COINS)


@pytest.mark.parametrize("last, ok", [("2026-12-05", True), ("2026-12-04", True), ("2026-12-03", False)])
def test_check_fresh(last, ok):
    price = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-11-01", last]))
    if ok:
        monitor.check_fresh(price, date(2026, 12, 6))
    else:
        with pytest.raises(ValueError, match="veraltet"):
            monitor.check_fresh(price, date(2026, 12, 6))


ANCHORS = {"x200w": (None, pd.Timestamp("2016-08-01")), "mayer": (pd.Timestamp("2022-07-01"), pd.Timestamp("2015-04-01")),
           "drawdown": (pd.Timestamp("2023-03-01"), pd.Timestamp("2014-09-17"))}
STATS = {75: {"days": 682, "phases": 8, "since": 2018, "plus": 0.9, "median": 0.61, "worst": -0.56,
              "dip_median": -0.25, "dip_worst": -0.67}}


def test_history_line():
    line = monitor.history_line(STATS, 75)
    assert "90 % im Plus" in line and "Median +61 %" in line and "schlechtester Fall −56 %" in line
    assert "maximal −67 %" in line and "682 Tage in 8 Phasen seit 2018" in line and "wenig Daten" not in line
    thin = monitor.history_line({75: {**STATS[75], "phases": 1}}, 75)
    assert "in 1 Phase seit" in thin and "wenig Daten" in thin
    assert "keine Daten" in monitor.history_line(STATS, 55)


def test_markdown_escape_and_plain():
    raw = "HTTPError: bad_value *x* [y] `z`"
    msg = f"*BTC* _kursiv_ {monitor.md_escape(raw)}"
    assert monitor.plain(msg) == f"BTC kursiv {raw}"


class Env:
    """Steuert einen Lauf von monitor.main() mit festen Daten."""

    def __init__(self, monkeypatch, tmp_path):
        self.mp, self.sent, self.scores, self.fng_ok, self.telegram_ok = monkeypatch, [], {}, True, True
        self.state_file = tmp_path / "state.json"
        monkeypatch.setattr(monitor, "STATE_FILE", str(self.state_file))
        monkeypatch.setattr(monitor, "coin_score", self.coin_score)
        monkeypatch.setattr(monitor, "fetch_fng", self.fetch_fng)
        monkeypatch.setattr(monitor, "etf_info", lambda asset: "x")
        monkeypatch.setattr(monitor, "funding_info", lambda sym, inst: "x")
        monkeypatch.setattr(monitor, "market_inputs", lambda today: ({}, []))
        monkeypatch.setattr(monitor, "format_macro", lambda series: "🌍 Makro, nur Info: Test")
        monkeypatch.setattr(monitor, "send_telegram", self.send)
        monkeypatch.setattr(monitor.sys, "argv", ["monitor.py"])
        monkeypatch.delenv("ALWAYS_NOTIFY", raising=False)

    def coin_score(self, name, fng):
        row = {"score": self.scores[name], "x200w": .6, "mayer": .6, "drawdown": -.6,
               "pct_x200w": 0.995, "pct_mayer": 0.9, "pct_drawdown": 0.9}
        if fng is not None:
            row["fng"], row["sentiment"] = 8.0, 90.0
        index = pd.date_range(end="2026-12-05", periods=31)
        history = pd.DataFrame({"score": row["score"], "zone": 75}, index=index, dtype=float)
        if fng is None:
            history[:] = float("nan")
        forecast = {"base": .5, "live_only": .4, "logit": .61, "forest": .54,
                    "n": 100, "last_exit": "2026-12-01"}
        return monitor.CoinData(1.0, pd.Series(row, name=pd.Timestamp("2026-12-05")), STATS, ANCHORS,
                                "⏳ Noch kein Erholungssignal (Test)", {"candidate": 64., "trend": 50., "risk": 75.,
                                "forecasts": {"30": forecast, "90": forecast}}, history)

    def fetch_fng(self):
        if not self.fng_ok:
            raise ConnectionError
        return pd.Series({pd.Timestamp("2026-12-05"): 8})

    def send(self, text):
        self.sent.append(text)
        return self.telegram_ok

    def write_state(self, state):
        self.state_file.write_text(json.dumps(state))

    def run(self, now, schedule, btc=90, eth=90):
        class FakeDT(datetime):
            @classmethod
            def now(cls, tz=None):
                return now
        self.mp.setattr(monitor, "datetime", FakeDT)
        self.mp.setenv("SCHEDULE", schedule or "")
        self.scores.update(BTC=btc, ETH=eth)
        self.sent.clear()
        monitor.main()
        return list(self.sent), json.loads(self.state_file.read_text())


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    e = Env(monkeypatch, tmp_path)
    e.write_state({"zones": {"BTC": 75, "ETH": 75}, "last_report": "2026-12-04"})
    return e


def test_one_daily_report_despite_delays(env):
    # Abendlauf des 04.12. startet erst am 05.12. 01:57 -> Bericht des 04.12. ist schon raus
    sent, _ = env.run(datetime(2026, 12, 5, 1, 57, tzinfo=U), EVENING)
    assert sent == []
    sent, state = env.run(datetime(2026, 12, 5, 16, 28, tzinfo=U), MORNING)
    assert len(sent) == 1 and sent[0].startswith("📅 *Tagesbericht*")
    assert state["last_report"] == "2026-12-05"
    sent, _ = env.run(datetime(2026, 12, 6, 1, 4, tzinfo=U), EVENING)
    assert sent == []


def test_evening_run_catches_up_missing_morning_report(env):
    sent, state = env.run(datetime(2026, 12, 5, 22, 0, tzinfo=U), EVENING)
    assert len(sent) == 1 and state["last_report"] == "2026-12-05"


def test_weekly_report_on_monday(env):
    sent, _ = env.run(datetime(2026, 12, 7, 15, 0, tzinfo=U), MORNING)
    assert sent[0].startswith("📋 *Wochenbericht*")


def test_manual_run_sends_no_daily_report(env):
    sent, state = env.run(datetime(2026, 12, 5, 9, 0, tzinfo=U), None)
    assert sent == [] and state["last_report"] == "2026-12-04"


def test_failed_telegram_is_retried_next_run(env):
    env.telegram_ok = False
    with pytest.raises(SystemExit) as exc:
        env.run(datetime(2026, 12, 5, 9, 0, tzinfo=U), MORNING)
    assert exc.value.code == 1
    state = monitor.load_state()
    assert state["last_report"] == "2026-12-04"
    env.telegram_ok = True
    sent, state = env.run(datetime(2026, 12, 5, 20, 0, tzinfo=U), EVENING)
    assert len(sent) == 1 and state["last_report"] == "2026-12-05"


def test_hysteresis_suppresses_alarm_then_reports_real_change(env):
    env.write_state({"zones": {"BTC": 75, "ETH": 75}, "last_report": "2026-12-05"})
    sent, state = env.run(datetime(2026, 12, 5, 20, 0, tzinfo=U), EVENING, btc=72, eth=72)
    assert sent == [] and state["zones"] == {"BTC": 75, "ETH": 75}
    sent, state = env.run(datetime(2026, 12, 5, 21, 0, tzinfo=U), EVENING, btc=68, eth=72)
    assert len(sent) == 1 and sent[0].startswith("🚨")
    assert state["zones"] == {"BTC": 55, "ETH": 75}


def test_message_shows_data_date_sources_and_floored_score(env):
    sent, _ = env.run(datetime(2026, 12, 5, 9, 0, tzinfo=U), MORNING, btc=74.6, eth=90)
    msg = sent[0]
    assert "Fear & Greed: 8, 7-Tage-Ø 10 im Score (alternative.me, Stand 05.12.)" in msg
    assert "Preis/200W-SMA 0.60 (Tiefstwert seit 2016) | Mayer 0.60 (so tief zuletzt 07/22) | ATH −60 % (so tief zuletzt 03/23)" in msg
    assert msg.count("⚠️ Am Anschlag: Preis/200W-SMA so günstig") == 2
    assert "(Schluss 05.12., Yahoo Finance)" in msg
    assert "Score *74/100*" in msg
    assert "Kauf: *2.5x*" in msg and "Kauf: *1.5x*" in msg          # BTC grün 2,5x, ETH grün 1,5x
    assert msg.count("📊") == 2
    assert msg.count("Noch kein Erholungssignal (Test)") == 2 and msg.count("🌍 Makro, nur Info: Test") == 1


def test_missing_fng_keeps_zone_without_alarm(env):
    env.fng_ok = False
    sent, state = env.run(datetime(2026, 12, 5, 9, 0, tzinfo=U), MORNING, btc=30, eth=30)
    assert len(sent) == 1 and "🚨" not in sent[0]
    assert "Kein vergleichbarer Score-Verlauf" in sent[0] and "↑ ab" not in sent[0]
    assert "ohne Fear & Greed" in sent[0] and "Fear & Greed: N/A" in sent[0]
    assert state["zones"] == {"BTC": 75, "ETH": 75}


def test_old_label_state_is_migrated_without_alarm(env):
    env.write_state({"zones": {"BTC": "🟢 Starker Kaufbereich", "ETH": "⚪ Gelöschte Zone"},
                     "last_report": "2026-12-05"})
    sent, state = env.run(datetime(2026, 12, 5, 20, 0, tzinfo=U), EVENING, btc=96, eth=60)
    assert sent == [] and state["zones"] == {"BTC": 75, "ETH": 55}


def test_renaming_a_zone_raises_no_alarm(env, monkeypatch):
    env.write_state({"zones": {"BTC": 55, "ETH": 75}, "last_report": "2026-12-05"})
    monkeypatch.setitem(monitor.LABELS, 55, "🟡 Umbenannt")
    sent, _ = env.run(datetime(2026, 12, 5, 20, 0, tzinfo=U), EVENING, btc=60, eth=90)
    assert sent == []


def test_exit_code_when_all_coins_fail(env, monkeypatch):
    def boom(name, fng):
        raise ValueError("kaputt_*")
    monkeypatch.setattr(monitor, "coin_score", boom)
    with pytest.raises(SystemExit) as exc:
        env.run(datetime(2026, 12, 5, 9, 0, tzinfo=U), MORNING)
    assert exc.value.code == 1
    assert "kaputt\\_\\*" in env.sent[0]   # Fehlertext für Markdown maskiert


def test_saturation_line():
    r = pd.Series({"pct_x200w": 0.999, "pct_mayer": 0.995, "pct_drawdown": 0.5})
    assert "Am Anschlag: Preis/200W-SMA und Mayer so günstig" in monitor.saturation_line(r)
    r3 = pd.Series({"pct_x200w": 0.999, "pct_mayer": 0.995, "pct_drawdown": 0.991})
    assert "Preis/200W-SMA, Mayer und ATH so günstig" in monitor.saturation_line(r3)
    assert monitor.saturation_line(pd.Series({"pct_x200w": 0.98, "pct_mayer": 0.5, "pct_drawdown": 0.5})) is None


def test_fetch_mvrv_follows_pages(monkeypatch):
    pages = [{"data": [{"time": "2026-12-04T00:00:00.000000000Z", "CapMVRVCur": "0.83"}], "next_page_token": "t"},
             {"data": [{"time": "2026-12-05T00:00:00.000000000Z", "CapMVRVCur": "0.82"}]}]
    calls = []

    class Resp:
        def __init__(self, j):
            self.j = j

        def raise_for_status(self):
            pass

        def json(self):
            return self.j

    def get(url, params, timeout):
        calls.append(dict(params))
        return Resp(pages[len(calls) - 1])
    monkeypatch.setattr(monitor.requests, "get", get)
    s = monitor.fetch_mvrv("BTC")
    assert list(s) == [0.83, 0.82] and s.index[-1] == pd.Timestamp("2026-12-05")
    assert calls[0]["assets"] == "btc" and calls[1]["next_page_token"] == "t"


def _series(values, end="2026-12-05"):
    return pd.Series(values, index=pd.date_range(end=end, periods=len(values)), dtype=float)


def test_recovery_signal_on():
    # 100 Tage Seitwärts, dann 20 Tage steigend: Kurs über steigendem 50-Tage-Ø
    line = monitor.recovery_line(_series([100] * 100 + list(range(101, 121))))
    assert line.startswith("📈 Erholungssignal") and "über dem 90-Tage-Tief vom" in line


def test_recovery_signal_off_at_low():
    line = monitor.recovery_line(_series(list(range(200, 80, -1))))
    assert line.startswith("⏳ Noch kein Erholungssignal") and "auf dem 90-Tage-Tief" in line
    assert "Kurs −" in line


def test_recovery_needs_rising_average():
    # Kurs springt über einen noch fallenden 50-Tage-Ø -> noch kein Signal
    line = monitor.recovery_line(_series(list(range(200, 100, -1)) + [190]))
    assert line.startswith("⏳")


def test_format_macro():
    vix = _series([30.0] * 31 + [21.7])
    tnx = _series([4.89] * 31 + [5.02])
    line = monitor.format_macro({"VIX": vix, "US-Zins 10J": tnx})
    assert "VIX 21.7 (−8.3 in 1 Mon.)" in line and "US-Zins 10J 5.02 % (+0.13 in 1 Mon.)" in line
    assert "Dollar-Index N/A" in line and "(Schluss 05.12., Yahoo Finance)" in line
    assert monitor.format_macro({}).endswith("VIX N/A · US-Zins 10J N/A · Dollar-Index N/A")


def test_failed_zone_change_retried_once(env):
    now = datetime(2026, 12, 5, 20, tzinfo=U)
    before = env.state_file.read_bytes()
    env.telegram_ok = False
    with pytest.raises(SystemExit) as exc:
        env.run(now, None, btc=68)
    assert exc.value.code == 1
    assert env.state_file.read_bytes() == before
    env.telegram_ok = True
    sent, state = env.run(now, None, btc=68)
    assert len(sent) == 1 and sent[0].startswith("🚨")
    assert state["zones"]["BTC"] == 55
    assert env.run(now, None, btc=68)[0] == []


@pytest.mark.parametrize("raw", ["{", "[]", "{}", '{"zones":{"BTC":false}}',
                                 '{"zones":{},"last_report":"2026-02-31"}'])
def test_invalid_state_stops_before_delivery(env, raw):
    env.state_file.write_text(raw)
    with pytest.raises(ValueError):
        env.run(datetime(2026, 12, 5, 9, tzinfo=U), MORNING)
    assert env.state_file.read_text() == raw and not env.sent


def test_first_run_waits_for_sentiment(env):
    env.state_file.unlink()
    env.fng_ok = False
    now = datetime(2026, 12, 5, 9, tzinfo=U)
    sent, state = env.run(now, MORNING)
    assert not state["zones"] and "Kauf:" not in sent[0]
    env.fng_ok = True
    sent, state = env.run(now, None, btc=68)
    assert not sent and state["zones"]["BTC"] == 55


@pytest.mark.parametrize("status, delays", [(503, [1, 2]), (403, [])])
def test_http_retry_limits(monkeypatch, status, delays):
    waits = []
    response = monitor.requests.Response()
    response.status_code = status
    monkeypatch.setattr(monitor.requests, "get", lambda *a, **kw: response)
    monkeypatch.setattr(monitor.time, "sleep", waits.append)
    with pytest.raises(monitor.requests.HTTPError):
        monitor.fetch_fng()
    assert waits == delays


def test_timeout_then_invalid_sentiment(monkeypatch):
    waits = []
    response = monitor.requests.Response()
    response.status_code = 200
    response._content = b'{"data":[{"timestamp":"123","value":"101"}]}'

    def get(*args, **kwargs):
        if not waits:
            raise monitor.requests.Timeout()
        return response

    monkeypatch.setattr(monitor.requests, "get", get)
    monkeypatch.setattr(monitor.time, "sleep", waits.append)
    with pytest.raises(ValueError, match="Fear & Greed"):
        monitor.fetch_fng()
    assert waits == [1]


def test_telegram_rejected_payload(monkeypatch):
    response = monitor.requests.Response()
    response.status_code = 200
    response._content = b'{"ok":false}'
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test")
    monkeypatch.setattr(monitor.requests, "post", lambda *a, **kw: response)
    assert not monitor.send_telegram("Test")


def test_calendar_score_history(monkeypatch):
    end = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None) - pd.Timedelta(days=1)
    index = pd.date_range(end=end, periods=1600).delete(-8)
    prices = pd.DataFrame({"Close": range(100, 100 + len(index))}, index=index)

    class Ticker:
        def history(self, **kwargs):
            return prices

    monkeypatch.setattr(monitor.yf, "Ticker", lambda ticker: Ticker())

    def unavailable(name):
        raise TimeoutError

    def model_failure(*args):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(monitor.forecasts, "latest", model_failure)
    monkeypatch.setattr(monitor, "fetch_mvrv", unavailable)
    data = monitor.coin_score("BTC", pd.Series(40., index=index))
    assert data.shadow["forecasts"] == {}
    assert data.shadow["candidate"] is None and data.shadow["trend"] is None
    assert pd.notna(data.row["score"])
    assert len(data.history) == 31
    assert data.history.iloc[-1]["score"] == data.row["score"]
    assert pd.isna(data.history.iloc[-8]["score"])
    delta, chart, summary = monitor.score_lines(data.history, True)
    assert "7 T –" in delta and chart[-8] == "·"
    assert "unvollständige Daten" in summary


def test_score_lines_and_weekly_transitions():
    history = pd.DataFrame({"score": [0.] * 23 + [65., 80, 90, 60, 55, 60, 74.9, 100],
                            "zone": [0] * 23 + [55, 75, 75, 55, 55, 55, 55, 75]})
    delta, chart, summary = monitor.score_lines(history, True)
    assert delta == "Δ Punkte  24 h +26  |  7 T +35  |  30 T +100"
    assert chart.endswith("█") and chart.count("▁") == 23
    assert "Spanne 55–100" in summary and "3 Zonenwechsel" in summary
    history.loc[30, "score"] = float("nan")
    assert monitor.score_lines(history, False)[0].count("–") == 3


@pytest.mark.parametrize("score,z,expected", [
    (79.9, 55, "↑ ab 80 (+1) · ↓ unter 50 (−30)"),
    (70, 75, "↓ unter 70 (−1)"),
    (39, 0, "↑ ab 40 (+1)"),
])
def test_zone_distances(score, z, expected):
    assert monitor.threshold_line(score, z) == "Zonenwechsel: " + expected


def test_quality_reports_carried_sentiment():
    day = pd.Timestamp("2026-12-05")
    fng = pd.Series([20, 40], index=pd.to_datetime(["2026-12-04", "2026-12-06"]))
    line = monitor.quality_line(day, date(2026, 12, 7), fng)
    assert "Kurs 2 Tage alt" in line and "04.12. übernommen" in line


def test_weekly_alert_fits_telegram(env):
    sent, _ = env.run(datetime(2026, 12, 7, 9, tzinfo=U), MORNING, btc=68, eth=68)
    msg = sent[0]
    assert msg.startswith("🚨") and msg.count("📋 Woche") == 2
    assert msg.count("Δ Punkte") == 2 and msg.count("█" * 13 + "░" * 7) == 2
    assert msg.count("30T 61%/54%") == 2
    assert len(msg.encode("utf-16-le")) // 2 < 4096


def test_public_dashboard(env, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BUILD_DASHBOARD", "true")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "private-chat")
    env.run(datetime(2026, 12, 5, 9, tzinfo=U), MORNING, btc=74.6)
    site = tmp_path / "_site"
    assert {f.name for f in site.iterdir()} == {"index.html", "app.js", "style.css", "data.json"}
    raw = (site / "data.json").read_text()
    assert "private-chat" not in raw and "last_report" not in raw
    payload = json.loads(raw)
    btc = payload["coins"]["BTC"]
    assert len(btc["history"]) == 31
    assert btc["history"][-1] == ["2026-12-05", 74]
    assert btc["zone"] == monitor.LABELS[75]
    assert btc["threshold"] == monitor.threshold_line(74.6, 75)
    assert payload["updated"] == "2026-12-05T09:00:00+00:00"


def test_public_dashboard_missing_data(env, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BUILD_DASHBOARD", "true")
    env.fng_ok = False

    def partial(name, fng):
        if name == "ETH":
            raise ValueError("private-error")
        return env.coin_score(name, fng)

    monkeypatch.setattr(monitor, "coin_score", partial)
    env.run(datetime(2026, 12, 5, 9, tzinfo=U), MORNING)
    raw = (tmp_path / "_site/data.json").read_text()
    assert "private-error" not in raw
    coins = json.loads(raw)["coins"]
    assert coins["ETH"] is None
    assert coins["BTC"]["history"][-1][1] is None
    assert coins["BTC"]["threshold"] is None


def test_dashboard_failure_preserves_delivery(env, monkeypatch):
    def fail(*args):
        raise OSError("no space")

    monkeypatch.setenv("BUILD_DASHBOARD", "true")
    monkeypatch.setattr(monitor, "build_site", fail)
    sent, state = env.run(datetime(2026, 12, 5, 9, tzinfo=U), MORNING, btc=68)
    assert sent and state["zones"]["BTC"] == 55
    assert state["last_report"] == "2026-12-05"


@pytest.mark.parametrize("day,schedule,btc", [
    (5, MORNING, 90),  # Tagesbericht
    (7, MORNING, 90),  # Wochenbericht
    (5, None, 68),     # Zonenwechsel
    (5, None, 90),     # Manueller Test
])
def test_dashboard_link_in_every_report(env, monkeypatch, day, schedule, btc):
    if schedule is None and btc == 90:
        monkeypatch.setenv("ALWAYS_NOTIFY", "true")
    sent, _ = env.run(datetime(2026, 12, day, 9, tzinfo=U), schedule, btc=btc)
    assert len(sent) == 1
    url = "https://hannsenmanne.github.io/btc-turnaround-monitor/"
    for text in (sent[0], monitor.plain(sent[0])):
        assert text.count(url) == 1


def test_shadow_log_is_first_observation_only(env, monkeypatch, tmp_path):
    monkeypatch.setenv("BUILD_DASHBOARD", "true")
    sent, state = env.run(datetime(2026, 12, 5, 9, tzinfo=U), MORNING)
    assert "Test · MVRV 64" in sent[0] and "Test · Bewertung 64" in sent[0]
    assert state["zones"] == {"BTC": 75, "ETH": 75}
    log = tmp_path / "shadow.jsonl"
    original = log.read_text()
    rows = [json.loads(line) for line in original.splitlines()]
    assert len(rows) == 2 and rows[0]["live"] == 90 and rows[0]["candidate"] == 64
    payload = json.loads((tmp_path / "_site/data.json").read_text())
    assert payload["coins"]["BTC"]["shadow"]["risk"] == 75
    sent, _ = env.run(datetime(2026, 12, 5, 20, tzinfo=U), EVENING, btc=85)
    assert not sent and log.read_text() == original


def test_context_failure_isolated(env, monkeypatch):
    def broken(*args):
        raise ValueError("bad input")

    monkeypatch.setattr(monitor.market_context, "evaluate", broken)
    sent, state = env.run(datetime(2026, 12, 5, 9, tzinfo=U), MORNING, btc=68)
    assert sent[0].startswith("🚨") and "Kontext nicht verfügbar" in sent[0]
    assert state["zones"]["BTC"] == 55


def test_missing_context_logged_without_changing_live_score(env, monkeypatch, tmp_path):
    monkeypatch.setenv("BUILD_DASHBOARD", "true")
    sent, state = env.run(datetime(2026, 12, 6, 9, tzinfo=U), MORNING)
    assert "Datenqualität 46%" in sent[0] and "Makro –/100" in sent[0]
    payload = json.loads((tmp_path / "_site/data.json").read_text())
    context = payload["coins"]["BTC"]["shadow"]["context"]
    row = json.loads((tmp_path / "shadow.jsonl").read_text().splitlines()[0])
    assert context == row["context"]
    assert row["forecasts"] == payload["coins"]["BTC"]["shadow"]["forecasts"]
    assert row["version"] == "v5"
    assert row["live"] == 90 and row["candidate"] == 64
    assert len(context["missing"]) == 7 and state["zones"]["BTC"] == 75


def test_dashboard_compares_newly_logged_forecasts(env, monkeypatch, tmp_path):
    monkeypatch.setenv("BUILD_DASHBOARD", "true")

    def with_closes(name, fng):
        data = env.coin_score(name, fng)
        return data._replace(closes=pd.Series(1., index=data.history.index))

    monkeypatch.setattr(monitor, "coin_score", with_closes)
    env.run(datetime(2026, 12, 6, 9, tzinfo=U), MORNING)
    payload = json.loads((tmp_path / "_site/data.json").read_text())
    for coin in payload["coins"].values():
        assert coin["performance"]["30"]["pending"] == 1
        assert coin["performance"]["90"]["next"] == "2027-03-06"
        assert "closes" not in coin


def test_opportunity_is_informational(env, monkeypatch, tmp_path):
    monkeypatch.setenv("BUILD_DASHBOARD", "true")
    ctx = {"network": {"AdrActCnt": -25, "TxCnt": -25, "end": "2026-12-03"},
           "macro": {"breadth": 0}, "confidence": 100}
    monkeypatch.setattr(monitor.market_context, "evaluate", lambda *args: ctx)
    sent, state = env.run(datetime(2026, 12, 6, 9, tzinfo=U), MORNING)
    assert "Gesamtscore (Test)" in sent[0] and "Kauf: *2.5x*" in sent[0]
    assert state["zones"] == {"BTC": 75, "ETH": 75}
    payload = json.loads((tmp_path / "_site/data.json").read_text())
    score = payload["coins"]["BTC"]["shadow"]["opportunity"]
    assert "Testzone" in sent[0]
    assert score["band"]["cuts"] == [42, 53, 62]
    assert payload["coins"]["ETH"]["shadow"]["opportunity"]["band"]["cuts"] == [44, 53, 63]
    assert score["B"] < 55
    assert json.loads((tmp_path / "shadow.jsonl").read_text().splitlines()[0])["opportunity"] == score
