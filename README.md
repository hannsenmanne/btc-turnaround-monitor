# Accumulation-Monitor für BTC & ETH

Für Langfrist-Käufer: Der Bot bewertet zweimal täglich (geplant 07:30 / 19:30 UTC), **wie günstig der Einstieg historisch gesehen ist**, und schickt dir einmal pro Tag einen Tagesbericht per Telegram (montags als Wochenbericht) sowie bei Zonenwechsel eine Warnung. Er sagt keine Kurse voraus.

## Score (0-100, je Coin)
- **Bewertung (70 %):** Preis/200-Wochen-SMA, Preis/200-Tage-SMA (Mayer-Multiple), Abstand zum ATH. Jede Kennzahl wird als rollierendes 4-Jahres-Perzentil gegen die eigene Historie gerankt (keine festen Preisgrenzen).
- **Stimmung (30 %):** 100 − Fear & Greed als 7-Tage-Durchschnitt bis zum Tag der letzten abgeschlossenen Tageskerze (die Nachricht zeigt Tageswert, Durchschnitt und Datum). Der Durchschnitt glättet die Tagessprünge und senkt die Zonenwechsel, ohne den Ø-Kaufpreis zu verschlechtern (siehe Walk-forward). Lücken bis 3 Tage werden mit dem letzten Wert überbrückt. Fehlt er länger oder ist die API down, rechnet der Score nur mit der Bewertung, die Nachricht kennzeichnet das, und die Zone bleibt unverändert (kein Fehlalarm).
- **Zonen und Kaufmultiplikator (BTC / ETH):** ≥75 🟢 Starker Kaufbereich (2,5x / 1,5x Sparbetrag), ≥55 🟡 Kaufbereich (1,5x / 1,25x), ≥35 ⚪ Neutral (1x / 1x), darunter 🔴 Teuer (0,5x / 0,5x). Einstellbar in `BUY_MULTIPLIER`. ETH bekommt kleinere Multiplikatoren: höheres Risiko, und die Gewichtung brachte bei ETH im Backtest keinen besseren Ø-Kaufpreis (siehe unten).
- **Hysterese:** Eine Zone wechselt erst, wenn der Score 5 Punkte jenseits ihrer Grenze liegt, z. B. von 🟡 nach 🟢 erst ab 80, zurück erst unter 70 (`HYSTERESIS` in `scoring.py`). Der Kaufmultiplikator folgt der Zone. Ohne Hysterese gäbe es historisch ~30 Zonenwechsel pro Jahr, die meisten innerhalb einer Woche wieder zurück; mit 5 Punkten und dem 7-Tage-Durchschnitt etwa 6 (BTC) bzw. 9 (ETH, 2024–26).
- Nur zur Info (nicht im Score, da nicht historisch testbar): ETF-Flows der letzten 2 Handelstage, Funding-Rate.
- **Geprüft und nicht übernommen** (Details unter Walk-forward): andere Gewichte (200W 35 %, Mayer 20 %, Drawdown 15 %) gegen die Korrelation der Kursindikatoren, und MVRV statt Mayer (Coin Metrics, frei verfügbar). Beide brachten außerhalb der Trainingsdaten nicht für BTC *und* ETH einen Vorteil.

## Nachricht
- **Datenstand und Quelle** stehen an jeder Zahl: Schlusskurs mit Kerzendatum (Yahoo Finance), Fear & Greed mit Datum (alternative.me), ETF-Flows (cryptoetf.today), Funding mit der Börse, die geantwortet hat (Binance, sonst Bybit oder OKX). Ist die letzte Tageskerze älter als 2 Tage (`MAX_PRICE_AGE_DAYS`), gibt es für den Coin keinen Score, sondern eine Warnung; die Zone bleibt unverändert.
- **📊 Historische Einordnung** der aktuellen Zone, live aus denselben Daten berechnet wie der Backtest: Anteil der Käufe in dieser Zone, die nach 1 Jahr im Plus waren, Median und schlechtester Fall, und wie weit der Kurs danach zwischendurch noch fiel. Die Zeile zeigt, dass „günstig“ nicht „Boden“ heißt: Bei BTC fiel der Kurs nach einem Kauf in 🟢 im Median noch um 25 %, maximal um 67 %. „Phasen“ zählt getrennte Zeitabschnitte in der Zone; unter 2 Phasen steht „⚠️ wenig Daten“ (aktuell ETH in 🟢: eine Phase).
- **Absolute Einordnung** jeder Kennzahl über die ganze Historie, nicht nur 4 Jahre: „so tief zuletzt 07/22“ oder „Tiefstwert seit 2016“.
- **📈 Erholungssignal / ⏳ noch keins** (nur Info, nicht im Score): Kurs über einem steigenden 50-Tage-Durchschnitt (höher als vor 10 Tagen), dazu Abstand zum 50-Tage-Ø und zum 90-Tage-Tief. Historisch bei BTC, Monatsanfänge in 🟡: mit Signal waren 7 von 7 Käufen nach 1 Jahr im Plus (Zwischentief Median −15 %), ohne Signal 9 von 18 (−43 %). In 🟢: 3 Monate mit Signal, 19 ohne. Das sind zu wenige Fälle für den Score; das Signal hilft aber einzuschätzen, ob der Kurs noch fällt. Bei ETH gab es in 🟢/🟡 bisher kein Signal-Monat. Einstellbar: `RECOVERY_*` in `monitor.py`.
- **🌍 Makro** (nur Info, einmal pro Nachricht): VIX, US-Zins 10 Jahre und Dollar-Index mit Veränderung gegenüber dem Stand vor einem Monat (Yahoo Finance, `MACRO` in `monitor.py`). Nicht im Score: Für Krypto-Tiefs ist der Zusammenhang schwach belegt und hängt stark von der Marktphase ab; bei nur zwei bis drei Zyklen wäre jede Gewichtung geraten.
- **⚠️ Am Anschlag:** Steht eine Kennzahl am günstigsten Rand des 4-Jahres-Vergleichs (`SATURATION` = 99 %), kann der Score weitere Kursrückgänge kaum noch abbilden. Dann hilft die absolute Einordnung weiter.

## Backtest (`python backtest.py`, lokal)
Ausgewertet wird nur der Zeitraum, in dem der Score vollständig ist, also mit derselben Formel wie live: BTC ab 02/2018, ETH ab 10/2020. Davor fehlen Fear & Greed (erst ab 2018), der Vorlauf für den 200W-SMA und bei BTC das ATH von 2013 (yfinance-Kurse beginnen 09/2014).

- **Trefferquote steigt mit dem Score.** 1 Jahr halten, Anteil im Plus: BTC Score 75–100 → 89 % (Median +61 %, schlechtester Fall −56 %), Score <35 → 41 % (Median −11 %, −76 %). ETH: 88 % vs. 38 %.
- **Die Rendite steigt nicht durchgehend.** Bei BTC lag der Median in der gelben Zone (55–75) über dem der grünen. Bei ETH kommt der hohe Durchschnitt der roten Zone (+102 % nach 1 Jahr) von wenigen Ausreißern 2020/21; der Median dort ist −31 %.
- **Monatlich kaufen nach Zone** (mit Hysterese, wie live) gegenüber gleichem Betrag jeden Monat, Ø-Kaufpreis: BTC −22 % seit 2018, −15 % seit 2022. ETH +4 % seit 10/2020 (also *schlechter*), −5 % seit 2022.
- Die Zonen-Strategie setzt bei BTC mehr Geld ein (seit 2018 +42 %); dafür braucht man einen Geldpuffer, Zinsen darauf sind nicht eingerechnet. ETH mit den kleineren Multiplikatoren: insgesamt etwa gleich viel Geld wie gleichmäßiges Sparen, seit 2022 +7 %. Mit den BTC-Multiplikatoren (2,5x) wären es bei gleichem Ø-Kaufpreis rund +19 % gewesen.
- Rechnet man die unvollständige Formel ab 2015 mit, war die Gewichtung bei BTC deutlich schlechter als normales Sparen (Ø-Kaufpreis 4.092 $ statt 2.709 $): BTC galt damals dauerhaft als „teuer“, stieg aber weiter um ein Vielfaches.
- **Grenzen:** Die Zonengrenzen wurden aus denselben Daten abgeleitet (in-sample, kein unabhängiger Test). Nur zwei bis drei Marktzyklen; die Zeiträume überlappen, „Tage“ sind also keine unabhängigen Fälle. Für ETH in der grünen Zone gibt es nur 84 Tage mit 1-Jahres-Ergebnis. Bewertungssignale können bei strukturellen Neubewertungen lange „zu teuer“ melden. Deshalb kauft man auch in der teuersten Zone mit 0,5x weiter.
- Kein Anlagerat. Der Score beschreibt historische Günstigkeit, keine Prognose.

## Walk-forward (`python walkforward.py`, lokal)
Prüft Score-Varianten außerhalb der Daten, auf denen sie eingestellt wurden. Zyklen: 2018–21, 2022–25, 2026–heute. Die Zonengrenzen werden nur auf den Zyklen *vor* dem Testzyklus gewählt (Gitter, Ziel: niedrigster Ø-Kaufpreis) und dann im Testzyklus gemessen. Dazu: Ergebnisse je Zyklus mit festen Grenzen, Trefferquote aus monatlichen, nicht überlappenden Stichproben, Zonenwechsel pro Jahr.

Ergebnis (Stand 12/2026), Testzyklus 2022–25, Ø-Kaufpreis gegenüber gleichmäßigem Sparen, feste Grenzen / im Training gewählte Grenzen:

| Variante | BTC | ETH | Wechsel/Jahr BTC / ETH |
|---|---|---|---|
| A: bisher (Fear & Greed Tageswert) | −21,1 % / −23,4 % | −5,6 % / −8,7 % | 9,2 / 7,9 |
| **A7: Fear & Greed 7-Tage-Ø (übernommen)** | −20,5 % / −23,4 % | −6,0 % / −9,4 % | 6,4 / 6,3 |
| B: Gewichte 35/20/15/30 + 7-Tage-Ø | −20,5 % / −23,1 % | −5,2 % / −8,9 % | 5,8 / 6,3 |
| C: wie B, MVRV statt Mayer | −22,2 % / −26,1 % | −4,9 % / −4,7 % | 5,3 / 6,0 |
| D: wie A, MVRV statt Mayer | −22,8 % / −25,8 % | −5,3 % / −5,2 % | 7,6 / 7,0 |

- **Der Ansatz trägt auch außerhalb der Trainingsdaten:** Mit Grenzen, die nur bis 2021 gewählt wurden, kaufte BTC 2022–25 im Schnitt 23 % günstiger, ETH 9 %.
- **A7 übernommen:** Der Ø-Kaufpreis bleibt gleich (Abweichungen bis 0,6 Punkte in beide Richtungen, im Rauschen von 48 Monatskäufen), die Zonenwechsel sinken um 20–30 %.
- **B nicht übernommen:** Die Gewichte gegen die Korrelation der Kursindikatoren waren fast überall leicht schlechter als A7.
- **MVRV (C, D) nicht übernommen:** besser für BTC, schlechter für ETH. MVRV nur für BTC zu nutzen, wäre bei einem einzigen Testzyklus Rosinenpicken. Quelle wäre die Coin-Metrics-Community-API (`CapMVRVCur`, BTC ab 2010, ETH ab 2015, ohne Key; Realized Cap selbst ist gesperrt); `fetch_mvrv` in `monitor.py` ist dafür vorhanden.
- **Grenzen:** Gewählt wurden für BTC 75/65/45 statt 75/55/35, für ETH 65/55/45; sie schlugen die festen Grenzen im Test um 1–3 Punkte. Das ist ein einzelner Testzyklus, deshalb bleiben die Grenzen vorerst unverändert. Der Zyklus 2026 läuft noch (11 Monate). Die Varianten B–D wurden nach Sichtung der Korrelationen über den ganzen Zeitraum vorgeschlagen, sind also nicht völlig unabhängig.

## Bewusst nicht enthalten
- **Deckel-Regeln** (z. B. keine grüne Zone, solange der Kurs unter dem 200W-SMA stark fällt): im Backtest ohne messbaren Effekt auf den Ø-Kaufpreis (BTC −23 % ohne vs. −24 % mit Deckel, ETH +4 % vs. +4 %; getestet 12/2026, noch mit Fear & Greed als Tageswert).
- **ETF-Flows und Funding im Score:** ETF-Daten gibt es erst seit 01/2024, also nicht testbar; beide bleiben Info.
- **Stablecoin-Angebot, Coinbase-Premium, Liquidationen:** kurzfristige Signale, keine Bewertungsmaße; Gefahr der Überanpassung.
- **Puell Multiple, STH-MVRV, Anteil der Coins im Gewinn:** Puell ist durch Halvings und ETFs strukturell verzerrt; die anderen sind meist nur kostenpflichtig verfügbar (z. B. Glassnode).
- **MVRV im Score:** getestet, siehe Walk-forward (besser für BTC, schlechter für ETH).
- **Ausstiegs- oder Verkaufsregeln:** Der Bot dient dem Ansammeln; die Zone 🔴 kauft schon nur 0,5x weiter.
- **Hebel:** Die Multiplikatoren beziehen sich auf einen festen Sparbetrag; der Bot empfiehlt keinen Hebel.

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

## Score-Verlauf in Telegram

Für BTC und ETH zeigt der Balken den aktuellen Score. Die kleine Kurve darunter zeigt die letzten 30 Tage vom ältesten bis zum jüngsten Schlusskurs (31 Tageswerte, feste Skala 0–100). Ein Punkt (·) markiert einen fehlenden oder unvollständigen Tageswert. Die Änderungen über 24 Stunden, 7 und 30 Tage vergleichen die angezeigten ganzen Punkte mit dem jeweiligen Kalendertag. Fehlt ein Vergleichswert, erscheint ein Strich.

Die Abstände zum Zonenwechsel berücksichtigen den Puffer von fünf Punkten. Beispiel bei 70 Punkten in Grün: Erst unter 70 wechselt die Zone, also beim angezeigten Wert 69 (−1). Bei fehlender Stimmung entfallen die Abstände. Warnungen kennzeichnen ältere Schlusskurse und übernommene oder fehlende Stimmungsdaten.

Montags zeigt der Rückblick Start- und Endwert, Spanne und Zahl der Zonenwechsel über sieben Tagesintervalle. Der Monitor rekonstruiert den Verlauf aus den aktuellen historischen Quelldaten, auch wenn ein Lauf ausgefallen ist. Das ist kein Protokoll zugestellter Meldungen. Bei Lücken entfällt die Wochenstatistik. Der Verlauf benötigt keine zusätzlichen API-Aufrufe oder Änderungen an `state.json`.

## Mobiles Dashboard auf GitHub Pages

In den Repository-Einstellungen unter **Pages → Build and deployment → Source** einmalig **GitHub Actions** auswählen. Danach veröffentlicht der nächste erfolgreiche Lauf von **Accumulation Monitor** auf `main` die [Übersicht](https://hannsenmanne.github.io/btc-turnaround-monitor/). Solange Pages deaktiviert ist, entfällt die Veröffentlichung. Ein manueller Lauf kann wie bisher eine Telegram-Meldung bei Zonenwechsel auslösen.

Die Seite zeigt BTC und ETH mit 7- oder 30-Tage-Kurve, Punktveränderungen, Zonengrenzen und ausklappbaren Tageswerten. „Aktualisieren“ lädt den letzten veröffentlichten Stand. Nach 24 Stunden erscheint eine Warnung. Bei einem Teilausfall fehlt die betroffene Karte oder ihr Score. Ohne vollständigen Score kann die zuletzt bestätigte Zone stehen bleiben.

Nur die drei statischen Dateien aus `dashboard/` und die ausgewählten öffentlichen Marktdaten in `data.json` gelangen ins Pages-Artefakt. Der Export verwendet dieselben Daten wie Telegram. Er benötigt keine weiteren Kursabfragen. Der Browser lädt keine externen Skripte oder Schriftarten.
