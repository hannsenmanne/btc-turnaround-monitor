#!/usr/bin/env python3
"""Accumulation-Monitor für BTC & ETH: Wie gut ist der Einstieg heute? (Langfrist-Käufer)

Score 0-100 aus Bewertung (200W-SMA, Mayer, ATH-Abstand) + Stimmung, siehe scoring.py.
Telegram bei Zonenwechsel, einmal täglich als Tagesbericht (montags als Wochenbericht), oder mit
ALWAYS_NOTIFY=true. Den Tagesbericht sendet der erste geplante Lauf (Env SCHEDULE = Cron-Ausdruck
aus dem Workflow), der für seinen Tag noch keinen gesendet hat – auch wenn GitHub ihn stundenlang
verzögert. `--dry-run` gibt die Nachricht nur aus.
"""
import json
import os
import re
import sys
import time
from datetime import date
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import shadow
import market_context
import forecasts
import performance
import opportunity
import calibration
import pandas as pd
import requests
import yfinance as yf

from dashboard_export import build_site, snapshot
from scoring import HYSTERESIS, LABELS, SATURATION, accumulation_score, last_as_cheap, zone, zone_series, zone_stats

# ====================== KONFIGURATION ======================
COINS = {   # Name: (yfinance-Ticker, ETF-API-Asset, Futures-Symbol, OKX-Instrument)
    "BTC": ("BTC-USD", "btc", "BTCUSDT", "BTC-USDT-SWAP"),
    "ETH": ("ETH-USD", "eth", "ETHUSDT", "ETH-USDT-SWAP"),
}
HISTORY_START = {"BTC": "2014-09-17", "ETH": "2017-11-09"}
# Kaufmultiplikator auf deinen normalen Sparbetrag je Zone (Untergrenze des Scores).
# ETH kleiner: höheres Risiko, und die Gewichtung brachte im Backtest keinen besseren Ø-Kaufpreis
# (2,5x-Variante wie BTC: gleicher Kaufpreis, aber 19 % mehr Kapital eingesetzt), siehe README.
BUY_MULTIPLIER = {
    "BTC": [(75, 2.5), (55, 1.5), (35, 1.0), (0, 0.5)],
    "ETH": [(75, 1.5), (55, 1.25), (35, 1.0), (0, 0.5)],
}
MAX_PRICE_AGE_DAYS = 2          # ältere letzte Tageskerze = Kursdaten veraltet, kein Score
STATS_HORIZON = 365             # Tage für die historische Einordnung der Zone
STATS_MIN_PHASES = 2            # weniger getrennte Phasen in der Historie -> Hinweis "wenig Daten"
# Erholungssignal (nur Info, nicht im Score): Kurs über einem steigenden 50-Tage-Durchschnitt
RECOVERY_SMA = 50
RECOVERY_SLOPE_DAYS = 10        # "steigend" = höher als vor 10 Tagen
RECOVERY_LOW_DAYS = 90          # Abstand zum Tief der letzten 90 Tage
# Makro (nur Info): Anzeigename -> (yfinance-Ticker, Einheit, Nachkommastellen)
MACRO = {"VIX": ("^VIX", "", 1), "US-Zins 10J": ("^TNX", " %", 2), "Dollar-Index": ("DX-Y.NYB", "", 1)}
ETF_CONSECUTIVE_INFLOW_DAYS = 2
FUNDING_FLUSH_MAX = 0.03        # Info: Ø-Funding in % pro 8h (neutral ≈ 0,01); darüber = Longs überhitzt
HEARTBEAT_WEEKDAY = 0           # Wochenbericht: 0 = Montag (Berichtstag, UTC)
HTTP_TIMEOUT = 15
DASHBOARD_URL = "https://hannsenmanne.github.io/btc-turnaround-monitor/"
ETF_API_URL = "https://api.cryptoetf.today/v1"
COINMETRICS_URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"  # MVRV, frei
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
# ===========================================================


def multiplier(coin, score):
    return next(m for lo, m in BUY_MULTIPLIER[coin] if score >= lo)


def slot_day(now, schedule):
    """Tag, zu dem ein (evtl. stark verspäteter) geplanter Lauf gehört: der Tag des letzten
    Zeitpunkts <= now, der zum Cron-Ausdruck "M H * * *" passt."""
    minute, hour = (int(x) for x in schedule.split()[:2])
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return (slot if slot <= now else slot - timedelta(days=1)).date()


def completed_closes(df):
    """Schlusskurse ohne die heutige, noch laufende Tageskerze."""
    close = df["Close"].dropna()
    close.index = close.index.tz_localize(None).normalize()
    if len(close) and close.index[-1].date() >= datetime.now(timezone.utc).date():
        close = close.iloc[:-1]
    return close


def get_data(url, **kwargs):
    """Nur lesende Anfragen bei vorübergehenden Fehlern wiederholen."""
    for attempt in range(3):
        try:
            response = requests.get(url, **kwargs)
            response.raise_for_status()
            return response
        except requests.HTTPError as exc:
            if exc.response is None or exc.response.status_code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def fetch_fng():
    r = get_data("https://api.alternative.me/fng/?limit=0", timeout=30)
    values = pd.Series({pd.Timestamp(int(d["timestamp"]), unit="s").normalize(): int(d["value"])
                      for d in r.json()["data"]}).sort_index()
    if values.empty or not values.between(0, 100).all():
        raise ValueError("Ungültige Fear & Greed-Daten")
    return values


def check_fresh(price, today):
    """Bricht ab, wenn die letzte abgeschlossene Tageskerze zu alt ist."""
    last = price.index[-1].date()
    if (today - last).days > MAX_PRICE_AGE_DAYS:
        raise ValueError(f"Kursdaten veraltet, letzte Kerze {last:%d.%m.%Y}")


def fetch_mvrv(name):
    """MVRV (Marktkapitalisierung / Realized Cap) je Tag aus der Coin-Metrics-Community-API."""
    params = {"assets": name.lower(), "metrics": "CapMVRVCur", "frequency": "1d",
              "start_time": "2010-01-01", "page_size": 10000}
    values = {}
    while True:
        r = get_data(COINMETRICS_URL, params=params, timeout=30)
        j = r.json()
        values.update({pd.Timestamp(d["time"][:10]): float(d["CapMVRVCur"]) for d in j["data"]})
        if not j.get("next_page_token"):
            return pd.Series(values).sort_index()
        params["next_page_token"] = j["next_page_token"]


class CoinData(NamedTuple):
    price: float        # letzter Schlusskurs
    row: pd.Series      # Score-Zeile des letzten Tages (Index = Kerzendatum)
    stats: dict         # historische Einordnung je Zone (zone_stats)
    anchors: dict       # absolute Einordnung je Kennzahl (last_as_cheap)
    recovery: str       # Zeile zum Erholungssignal
    shadow: dict
    history: pd.DataFrame  # 31 Kalendertage mit vollständigen Scores und rekonstruierten Zonen
    closes: pd.Series | None = None


def recovery_line(price):
    """Erholungssignal: Kurs über steigendem 50-Tage-Ø, dazu Abstand zum 50-Tage-Ø und zum 90-Tage-Tief."""
    sma = price.rolling(RECOVERY_SMA).mean()
    now, avg = price.iloc[-1], sma.iloc[-1]
    signal = now > avg and avg > sma.iloc[-1 - RECOVERY_SLOPE_DAYS]
    window = price.iloc[-RECOVERY_LOW_DAYS:]
    status = "📈 Erholungssignal: Kurs über steigendem 50-Tage-Ø" if signal else "⏳ Noch kein Erholungssignal"
    low = ("auf dem 90-Tage-Tief" if window.idxmin() == price.index[-1]
           else f"{pct(now / window.min() - 1)} über dem 90-Tage-Tief vom {window.idxmin():%d.%m.}")
    return f"{status} (Kurs {pct(now / avg - 1)} zum 50-Tage-Ø, {low})"


def format_macro(series):
    """Makro-Zeile aus {Anzeigename: Schlusskurse}; Veränderung gegenüber dem Stand vor ~1 Monat."""
    parts, last = [], None
    for label, (_, unit, digits) in MACRO.items():
        h = series.get(label)
        if h is None or len(h) == 0:
            parts.append(f"{label} N/A")
            continue
        before = h[h.index <= h.index[-1] - timedelta(days=30)]
        change = (f" ({h.iloc[-1] - before.iloc[-1]:+.{digits}f} in 1 Mon.)".replace("-", "−")
                  if len(before) else "")
        parts.append(f"{label} {h.iloc[-1]:.{digits}f}{unit}{change}")
        last = max(last, h.index[-1]) if last is not None else h.index[-1]
    source = f" (Schluss {last:%d.%m.}, Yahoo Finance)" if last is not None else ""
    return "🌍 Makro, nur Info: " + " · ".join(parts) + source


def market_inputs(today):
    series = {}
    tickers = {k: v[0] for k, v in MACRO.items()}
    for label, ticker in {**tickers, **market_context.EXTRA}.items():
        try:
            series[label] = completed_closes(yf.Ticker(ticker).history(
                period="3mo", interval="1d", timeout=10))
        except Exception as e:
            print(f"Makro {label} nicht verfügbar: {type(e).__name__}", file=sys.stderr)
    try:
        params = {"assets": "btc,eth", "metrics": "AdrActCnt,TxCnt", "frequency": "1d",
                  "start_time": (today - timedelta(days=20)).isoformat(), "page_size": 100}
        rows = get_data(COINMETRICS_URL, params=params, timeout=8).json()["data"]
    except Exception as exc:
        print(f"Netzwerkdaten fehlen: {type(exc).__name__}", file=sys.stderr)
        rows = []
    return series, rows


def coin_score(name, fng):
    """Letzter Schlusskurs, Score-Zeile (Index = Kerzendatum) und Statistik je Zone."""
    ticker = COINS[name][0]
    df = yf.Ticker(ticker).history(start=HISTORY_START[name], interval="1d", timeout=30)
    price = completed_closes(df)
    check_fresh(price, datetime.now(timezone.utc).date())
    out = accumulation_score(price, fng)
    res = out.iloc[-1]
    if pd.isna(res["score"]):
        raise ValueError("zu wenig Historie")
    scores = out["score"].where(out["complete"])
    modeled = zone_series(scores)
    stats = zone_stats(price.asfreq("D"), modeled.reindex(price.index).shift(freq="D").dropna(), STATS_HORIZON)
    history = pd.DataFrame({"score": scores, "zone": modeled}).reindex(
        pd.date_range(end=res.name, periods=31))
    anchors = {c: last_as_cheap(out[c]) for c in VALUATION_LABELS}
    chain = None
    if name == "BTC":
        try:
            chain = fetch_mvrv(name)
        except Exception as exc:
            print(f"MVRV fehlt: {type(exc).__name__}", file=sys.stderr)
    try:
        extra = shadow.latest(shadow.models(name, price, fng, chain))
    except Exception as exc:
        print(f"Testmodell fehlt: {type(exc).__name__}", file=sys.stderr)
        extra = dict.fromkeys(("candidate", "trend", "risk"))
    try:
        extra["forecasts"] = forecasts.latest(price, scores)
    except Exception as exc:
        print(f"Prognosetest fehlt: {type(exc).__name__}", file=sys.stderr)
        extra["forecasts"] = {}
    return CoinData(float(price.iloc[-1]), res, stats, anchors, recovery_line(price), extra, history, price)


VALUATION_LABELS = {"x200w": "Preis/200W-SMA", "mayer": "Mayer", "drawdown": "ATH"}


def score_lines(history, weekly):
    """Veränderungen beziehen sich auf die angezeigten ganzen Score-Punkte."""
    scores = history["score"]
    current = scores.iloc[-1]
    if scores.isna().all():
        return ["Kein vergleichbarer Score-Verlauf" + (" · Wochenrückblick entfällt" if weekly else "")]
    bars = "▁▂▃▄▅▆▇█"
    chart = "".join("·" if pd.isna(v) else bars[min(7, int(v * 8 / 100))] for v in scores)
    changes = []
    for days, label in ((1, "24 h"), (7, "7 T"), (30, "30 T")):
        old = scores.iloc[-1 - days]
        delta = "–" if pd.isna(old) or pd.isna(current) else f"{int(current) - int(old):+d}"
        changes.append(f"{label} {delta}")
    lines = ["Δ Punkte  " + "  |  ".join(changes), f"30 T  {chart}"]
    if weekly:
        week = history.tail(8)
        if week.isna().any().any():
            lines.append("📋 Wochenrückblick: unvollständige Daten")
        else:
            count = int(week["zone"].diff().iloc[1:].ne(0).sum())
            values = week["score"]
            lines.append(f"📋 Woche: {int(values.iloc[0])} → {int(current)} Punkte · "
                         f"Spanne {int(values.min())}–{int(values.max())} · "
                         f"{count} Zonenwechsel (rekonstruiert)")
    return lines


def threshold_line(score, z):
    floors = sorted(LABELS)
    i = floors.index(z)
    limits = []
    if i + 1 < len(floors):
        upper = floors[i + 1] + HYSTERESIS
        limits.append(f"↑ ab {upper} (+{upper - int(score)})")
    if i:
        lower = z - HYSTERESIS
        limits.append(f"↓ unter {lower} (−{int(score) - lower + 1})")
    return "Zonenwechsel: " + " · ".join(limits)


def quality_line(day, today, fng):
    age = (today - day.date()).days
    price = "Kurs aktuell" if age <= 1 else f"Kurs {age} Tage alt"
    if fng is None or fng.empty:
        return f"⚠️ {price} · Stimmung fehlt"
    source = fng.index.asof(day)
    if pd.isna(source):
        return f"⚠️ {price} · Stimmung fehlt"
    if source != day:
        return f"⚠️ {price} · Stimmung vom {source:%d.%m.} übernommen"
    return ("✅" if age <= 1 else "⚠️") + f" {price} · Stimmung vom Kurstag"


def metric_line(r, anchors):
    """Kennzahlen mit absoluter Einordnung, z. B. 'Mayer 0.61 (so tief zuletzt 11/22)'."""
    parts = []
    for c, label in VALUATION_LABELS.items():
        value = f"{r[c] * 100:.0f} %".replace("-", "−") if c == "drawdown" else f"{r[c]:.2f}"
        when, since = anchors.get(c, (None, None))
        note = (f" (Tiefstwert seit {since:%Y})" if when is None and since is not None
                else f" (so tief zuletzt {when:%m/%y})" if when is not None else "")
        parts.append(f"{label} {value}{note}")
    return " | ".join(parts)


def saturation_line(r):
    """Hinweis, wenn Kennzahlen am günstigsten Rand des 4-Jahres-Vergleichs stehen."""
    edge = [VALUATION_LABELS[c] for c in VALUATION_LABELS if r.get(f"pct_{c}", 0) >= SATURATION]
    if not edge:
        return None
    names = " und ".join([", ".join(edge[:-1]), edge[-1]] if len(edge) > 1 else edge)
    return (f"⚠️ Am Anschlag: {names} so günstig wie nie in den letzten 4 Jahren. Fällt der Kurs "
            f"weiter, steigt der Score kaum noch. Die absolute Einordnung steht in der Zeile darunter.")


def pct(x):
    return f"{x * 100:+.0f} %".replace("-", "−")


def history_line(stats, z):
    """Historische Einordnung eines Kaufs in Zone z (aus zone_stats)."""
    st = stats.get(z)
    if not st:
        return "📊 Historie: für diese Zone noch keine Daten"
    thin = "  ⚠️ wenig Daten" if st["phases"] < STATS_MIN_PHASES else ""
    return (f"📊 Kauf in dieser Zone, nach 1 Jahr: {st['plus'] * 100:.0f} % im Plus, Median {pct(st['median'])}, "
            f"schlechtester Fall {pct(st['worst'])}\n"
            f"     Zwischendurch fiel der Kurs noch: Median {pct(st['dip_median'])}, maximal {pct(st['dip_worst'])} "
            f"({st['days']} Tage in {st['phases']} Phase{'n' if st['phases'] != 1 else ''} seit {st['since']}){thin}")


def etf_info(asset):
    key = os.getenv("ETF_API_KEY")
    if not key:
        return "N/A (kein ETF-Key)"
    try:
        r = get_data(f"{ETF_API_URL}/flows/{asset}", headers={"Authorization": f"Bearer {key}"},
                         timeout=HTTP_TIMEOUT)
        days = sorted(r.json()["days"], key=lambda d: d["date"])
        days = [d for d in days if d["netFlowUsdM"] != 0][-ETF_CONSECUTIVE_INFLOW_DAYS:]  # nur Handelstage
        icon = "↗️" if days and all(d["netFlowUsdM"] > 0 for d in days) else "↘️"
        return f"{icon} " + ", ".join(f"{d['netFlowUsdM']:+,.0f} Mio $" for d in days) + " (cryptoetf.today)"
    except Exception as e:
        return f"N/A ({type(e).__name__})"


def funding_info(binance_sym, okx_inst):
    """Ø der letzten 3 Funding-Raten in % pro 8h. Binance blockt US-Server -> Bybit/OKX-Fallback."""
    sources = [
        ("Binance", "https://fapi.binance.com/fapi/v1/fundingRate", {"symbol": binance_sym, "limit": 3},
         lambda j: [float(x["fundingRate"]) for x in j]),
        ("Bybit", "https://api.bybit.com/v5/market/funding/history",
         {"category": "linear", "symbol": binance_sym, "limit": 3},
         lambda j: [float(x["fundingRate"]) for x in j["result"]["list"]]),
        ("OKX", "https://www.okx.com/api/v5/public/funding-rate-history", {"instId": okx_inst, "limit": 3},
         lambda j: [float(x["fundingRate"]) for x in j["data"]]),
    ]
    for source, url, params, parse in sources:
        try:
            r = get_data(url, params=params, timeout=HTTP_TIMEOUT)
            rates = [x * 100 for x in parse(r.json())]
            avg = sum(rates) / len(rates)
            return f"{avg:+.4f} %/8h (" + ("erhöht" if avg > FUNDING_FLUSH_MAX else "entspannt") + f", {source})"
        except Exception:
            continue
    return "N/A"


def md_escape(text):
    """Text für Telegram-Markdown (Legacy) maskieren."""
    return "".join("\\" + c if c in "_*`[" else c for c in str(text))


def plain(text):
    """Markdown-Nachricht als Klartext (Formatierungszeichen entfernt, Maskierung aufgehoben)."""
    return re.sub(r"\\(.)|[*_]", lambda m: m.group(1) or "", text)


def send_telegram(text):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram-Variablen fehlen – keine Nachricht gesendet.", file=sys.stderr)
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": chat, "text": text, "parse_mode": "Markdown"},
                          timeout=HTTP_TIMEOUT)
        if r.status_code == 400:  # Markdown-Parsing-Fehler -> Klartext ohne Formatierungszeichen
            r = requests.post(url, json={"chat_id": chat, "text": plain(text)}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        return r.json().get("ok") is True
    except Exception as e:
        print(f"Telegram-Fehler: {type(e).__name__}", file=sys.stderr)  # Token nie loggen
        return False


def load_state():
    try:
        with open(STATE_FILE) as f:
            state = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(state, dict) or not isinstance(state.get("zones"), dict):
        raise ValueError("state.json: zones fehlt oder ist ungültig")
    if any(type(v) not in (int, str) for v in state["zones"].values()):
        raise ValueError("state.json: ungültiger Zonentyp")
    if "last_report" in state:
        day = state["last_report"]
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError("state.json: ungültiges Berichtsdatum")
    # Zonen werden als Score-Untergrenze gespeichert. Ältere Stände (Bezeichnung als Text) umrechnen;
    # unbekannte Werte (z. B. nach geänderten Grenzen) verwerfen, statt einen Fehlalarm auszulösen.
    by_label = {label: lo for lo, label in LABELS.items()}
    zones = {k: by_label.get(v, v) for k, v in state.get("zones", {}).items()}
    state["zones"] = {k: v for k, v in zones.items() if v in LABELS}
    return state


def main():
    now_dt = datetime.now(timezone.utc)
    now = now_dt.strftime("%d.%m.%Y %H:%M UTC")
    state = load_state()
    last_zones = state.get("zones", {})

    try:
        fng = fetch_fng()
    except Exception as e:
        print(f"Fear&Greed nicht verfügbar: {type(e).__name__}", file=sys.stderr)
        fng = None

    schedule = os.getenv("SCHEDULE", "").strip()  # leer bei manuellem Start
    report_day = slot_day(now_dt, schedule) if schedule else None
    daily = report_day is not None and state.get("last_report", "") < report_day.isoformat()
    weekly = daily and report_day.weekday() == HEARTBEAT_WEEKDAY

    series, rows = market_inputs(now_dt.date())
    public = dict.fromkeys(COINS)
    blocks, changes, zones, failed, fng_used = [], [], {}, [], None
    for name, (_, etf_asset, fsym, okx) in COINS.items():
        try:
            data = coin_score(name, fng)
            price, r, stats, anchors = data.price, data.row, data.stats, data.anchors
        except Exception as e:
            failed.append(name)
            blocks.append(f"⚠️ *{name}*: Fehler/N/A ({md_escape(f'{type(e).__name__}: {e}')})")
            continue
        try:
            context = market_context.evaluate(name, data, now_dt.date(), fng, rows, series)
        except Exception as exc:
            print(f"Kontext fehlt: {type(exc).__name__}", file=sys.stderr)
            context = None
        try:
            combined = opportunity.calculate(data.history.score.iloc[-1], data.shadow, context)
            if combined is not None:
                combined["band"] = calibration.describe(name, combined["B"])
        except Exception as exc:
            print(f"Gesamtscore fehlt: {type(exc).__name__}", file=sys.stderr)
            combined = None
        data = data._replace(shadow={**data.shadow, "context": context, "opportunity": combined})
        score = float(r["score"])
        prev = last_zones.get(name)
        has_fng = not pd.isna(r.get("sentiment"))
        if has_fng and fng_used is None:
            fng_used = (f"{r['fng']:.0f}, 7-Tage-Ø {100 - r['sentiment']:.0f} im Score "
                        f"(alternative.me, Stand {fng.index.asof(r.name):%d.%m.})")
        quality = quality_line(r.name, now_dt.date(), fng if has_fng else None)
        if not has_fng and prev is None:
            public[name] = (data, None, quality, None)
            blocks.append(f"*{name}*  {price:,.0f} $  ⚠️ Ohne Fear & Greed noch keine Zone\n"
                          + shadow.summary(name, data.shadow) + "\n" + market_context.summary(context))
            continue
        if has_fng:
            z = zone(score, prev)
            zones[name] = z
            if prev is not None and prev != z:
                changes.append(f"{name}: {LABELS[prev]} → {LABELS[z]}")
            note = ""
        else:  # Score nur aus Bewertung -> nicht vergleichbar, Zone nicht ändern
            z = prev
            note = "  ⚠️ ohne Fear & Greed, Zone unverändert"
        threshold = threshold_line(score, z) if has_fng else None
        public[name] = (data, z, quality, threshold)
        blocks.append("\n".join([
            f"*{name}*  {price:,.0f} $  (Schluss {r.name:%d.%m.}, Yahoo Finance)",
            f"{LABELS[z]}  |  Score *{int(score)}/100*{note}  |  Kauf: *{multiplier(name, z)}x* Sparbetrag",
            "█" * (int(score) // 5) + "░" * (20 - int(score) // 5),
            *score_lines(data.history, weekly),
            *([threshold] if threshold else []),
            quality,
            opportunity.summary(combined),
            shadow.summary(name, data.shadow),
            market_context.summary(context),
            forecasts.summary(data.shadow.get("forecasts", {})),
            history_line(stats, z),
            data.recovery,
            *filter(None, [saturation_line(r)]),
            metric_line(r, anchors),
            f"ETF-Flows: {etf_info(etf_asset)} | Funding: {funding_info(fsym, okx)}",
        ]))

    always = os.getenv("ALWAYS_NOTIFY", "").strip().lower() == "true"
    title = "🚨 *Zonenwechsel*" if changes else "📋 *Wochenbericht*" if weekly else "📅 *Tagesbericht*" if daily else "*Accumulation-Monitor*"
    lines = [title, f"📅 {now}"]
    lines.append(f"😱 Fear & Greed: {fng_used or 'N/A'}")
    lines.append(format_macro(series))
    if changes:
        lines += ["", *changes]
    lines += ["", *[b + "\n" for b in blocks]]
    lines.append("Verlauf von links nach rechts · Skala 0–100 (· = Datenlücke)")
    lines.append(f"🔗 Dashboard: {DASHBOARD_URL}")
    lines.append("_Kein Anlagerat. Score = historische Günstigkeit, keine Prognose._")
    message = "\n".join(lines)

    print(f"=== Accumulation-Monitor | {now} ===")
    print(plain(message))

    if "--dry-run" in sys.argv:
        return
    new_state = dict(state)
    if changes or daily or always:
        sent = send_telegram(message)
        print("Sende Telegram-Nachricht …", "OK" if sent else "FEHLGESCHLAGEN")
        if not sent:
            sys.exit(1)  # Letzten bestätigten Stand für den nächsten Lauf behalten
        if daily:
            new_state["last_report"] = report_day.isoformat()
    else:
        print("Keine Nachricht (kein Zonenwechsel, Tagesbericht schon gesendet).")
    # Ausgefallene Coins behalten ihre letzte Zone, damit der nächste Lauf korrekt vergleicht
    new_state["zones"] = {**last_zones, **zones}
    if new_state != state:
        new_state["updated"] = now
        with open(STATE_FILE, "w") as f:
            json.dump(new_state, f, indent=2)
    if failed and len(failed) == len(COINS):
        sys.exit(1)
    if os.getenv("BUILD_DASHBOARD") == "true":
        try:
            shadow.record(now_dt, public)
        except Exception as exc:
            print(f"::warning::Testprotokoll fehlt: {type(exc).__name__}", file=sys.stderr)
        try:
            coins = {k: snapshot(*v) if v else None for k, v in public.items()}
            for coin, entry in public.items():
                if entry is None or entry[0].closes is None:
                    continue
                try:
                    coins[coin]["performance"] = performance.report(coin, entry[0].closes)
                except Exception as exc:
                    print(f"::warning::Prognosevergleich {coin} fehlt: {type(exc).__name__}", file=sys.stderr)
            build_site(now_dt, coins)
        except Exception as exc:
            # Let the workflow persist successful Telegram deliveries before failing the upload.
            print(f"Dashboard-Export fehlgeschlagen: {type(exc).__name__}", file=sys.stderr)


if __name__ == "__main__":
    main()
