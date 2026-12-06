# Accumulation-Monitor für BTC & ETH

Für Langfrist-Käufer: Der Bot bewertet zweimal täglich (geplant 07:30 / 19:30 UTC), **wie günstig der Einstieg historisch gesehen ist**, und schickt dir einmal pro Tag einen Tagesbericht per Telegram (montags als Wochenbericht) sowie bei Zonenwechsel eine Warnung. Er sagt keine Kurse voraus.

## Score (0-100, je Coin)
- **Bewertung (70 %):** Preis/200-Wochen-SMA, Preis/200-Tage-SMA (Mayer-Multiple), Abstand zum ATH. Jede Kennzahl wird als rollierendes 4-Jahres-Perzentil gegen die eigene Historie gerankt (keine festen Preisgrenzen).
- **Stimmung (30 %):** 100 − Fear & Greed, und zwar der Wert vom Tag der letzten abgeschlossenen Tageskerze (die Nachricht zeigt ihn mit Datum). Lücken bis 3 Tage werden mit dem letzten Wert überbrückt. Fehlt er länger oder ist die API down, rechnet der Score nur mit der Bewertung, die Nachricht kennzeichnet das, und die Zone bleibt unverändert (kein Fehlalarm).
- **Zonen:** ≥75 🟢 Starker Kaufbereich (2,5x Sparbetrag), ≥55 🟡 Kaufbereich (1,5x), ≥35 ⚪ Neutral (1x), darunter 🔴 Teuer (0,5x). Multiplikatoren in `BUY_MULTIPLIER`.
- **Hysterese:** Eine Zone wechselt erst, wenn der Score 5 Punkte jenseits ihrer Grenze liegt, z. B. von 🟡 nach 🟢 erst ab 80, zurück erst unter 70 (`HYSTERESIS` in `scoring.py`). Der Kaufmultiplikator folgt der Zone. Ohne Hysterese gäbe es historisch ~30 Zonenwechsel pro Jahr, die meisten innerhalb einer Woche wieder zurück; mit 5 Punkten ~10.
- Nur zur Info (nicht im Score, da nicht historisch testbar): ETF-Flows der letzten 2 Handelstage, Funding-Rate.

## Backtest (`python backtest.py`, lokal)
Ausgewertet wird nur der Zeitraum, in dem der Score vollständig ist, also mit derselben Formel wie live: BTC ab 02/2018, ETH ab 10/2020. Davor fehlen Fear & Greed (erst ab 2018), der Vorlauf für den 200W-SMA und bei BTC das ATH von 2013 (yfinance-Kurse beginnen 09/2014).

- **Trefferquote steigt mit dem Score.** 1 Jahr halten, Anteil im Plus: BTC Score 75–100 → 88 % (Median +60 %, schlechtester Fall −56 %), Score <35 → 42 % (Median −10 %, −76 %). ETH: 85 % vs. 38 %.
- **Die Rendite steigt nicht durchgehend.** Bei BTC lag der Median in der gelben Zone (55–75) über dem der grünen. Bei ETH kommt der hohe Durchschnitt der roten Zone (+101 % nach 1 Jahr) von wenigen Ausreißern 2020/21; der Median dort ist −31 %.
- **Monatlich kaufen nach Zone** (mit Hysterese, wie live) gegenüber gleichem Betrag jeden Monat, Ø-Kaufpreis: BTC −23 % seit 2018, −16 % seit 2022. ETH +4 % seit 10/2020 (also *schlechter*), −7 % seit 2022.
- Die Zonen-Strategie setzt mehr Geld ein (BTC seit 2018 +39 %, ETH +19 %). Dafür braucht man einen Geldpuffer; Zinsen auf diesen Puffer sind nicht eingerechnet.
- Rechnet man die unvollständige Formel ab 2015 mit, war die Gewichtung bei BTC deutlich schlechter als normales Sparen (Ø-Kaufpreis 4.092 $ statt 2.709 $): BTC galt damals dauerhaft als „teuer“, stieg aber weiter um ein Vielfaches.
- **Grenzen:** Die Zonengrenzen wurden aus denselben Daten abgeleitet (in-sample, kein unabhängiger Test). Nur zwei bis drei Marktzyklen; die Zeiträume überlappen, „Tage“ sind also keine unabhängigen Fälle. Für ETH in der grünen Zone gibt es nur 80 Tage mit 1-Jahres-Ergebnis. Bewertungssignale können bei strukturellen Neubewertungen lange „zu teuer“ melden. Deshalb kauft man auch in der teuersten Zone mit 0,5x weiter.
- Kein Anlagerat. Der Score beschreibt historische Günstigkeit, keine Prognose.

## Einrichtung
1. **Telegram:** `@BotFather` → `/newbot` → Token. Dem Bot schreiben, dann `https://api.telegram.org/bot<TOKEN>/getUpdates` → `chat.id`.
2. **GitHub Secrets** (*Settings → Secrets and variables → Actions*): `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, optional `ETF_API_KEY` (cryptoetf.today).
3. *Actions → Run workflow* (`always_notify` für einen Test).

## Lokaler Test
```bash
pip install -r requirements-dev.txt
pytest                               # Tests ohne Netzwerk (laufen auch bei jedem Push auf GitHub)
python monitor.py --dry-run          # nur ausgeben
ALWAYS_NOTIFY=true TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python monitor.py
```
Die Paketversionen sind in `requirements.txt` festgelegt. Dependabot schlägt Updates wöchentlich als Pull Request vor; die Tests laufen dort automatisch mit. Da yfinance öfter bricht, vor dem Mergen zusätzlich `python monitor.py --dry-run` mit den neuen Versionen probieren.

## Betrieb
- GitHub startet geplante Läufe oft stundenlang verspätet. Deshalb zählt nicht die Uhrzeit: Der erste geplante Lauf eines Tages, der den Bericht erfolgreich sendet, trägt das Datum als `last_report` in `state.json` ein; fällt der Morgenlauf aus, holt der Abendlauf den Bericht nach. Manuelle Starts senden nur mit `always_notify`.
- Alarm (🚨) bei Zonenwechsel, Warnung bei fehlgeschlagenem Workflow. `state.json` speichert je Coin die Untergrenze der letzten Zone (z. B. `75`), nicht die Bezeichnung: Zonen umbenennen löst keinen Alarm aus. Werden die Grenzen selbst geändert, verwirft der nächste Lauf die alte Zone ohne Alarm.
- Fällt eine Datenquelle aus, steht das in der Nachricht. GitHub pausiert geplante Workflows nach 60 Tagen ohne Repo-Aktivität; der tägliche Commit von `state.json` sollte das verhindern. Falls doch: *Actions → Accumulation Monitor → Enable workflow*.
