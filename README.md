# Accumulation-Monitor für BTC & ETH

Für Langfrist-Käufer: Der Bot bewertet zweimal täglich (geplant 07:30 / 19:30 UTC), **wie günstig der Einstieg historisch gesehen ist**, und schickt dir einmal pro Tag einen Tagesbericht per Telegram (montags als Wochenbericht) sowie bei Zonenwechsel eine Warnung. Er sagt keine Kurse voraus.

## Score (0-100, je Coin)
- **Bewertung (70 %):** Preis/200-Wochen-SMA, Preis/200-Tage-SMA (Mayer-Multiple), Abstand zum ATH. Jede Kennzahl wird als rollierendes 4-Jahres-Perzentil gegen die eigene Historie gerankt (keine festen Preisgrenzen).
- **Stimmung (30 %):** 100 − Fear & Greed als 7-Tage-Durchschnitt bis zum Tag der letzten abgeschlossenen Tageskerze (die Nachricht zeigt Tageswert, Durchschnitt und Datum). Der Durchschnitt glättet Tagessprünge. Lücken bis 3 Tage werden mit dem letzten Wert überbrückt. Fehlt er länger oder ist die API down, rechnet der Score nur mit der Bewertung, die Nachricht kennzeichnet das, und die Zone bleibt unverändert (kein Fehlalarm).
- **Zonen und Kaufmultiplikator (BTC / ETH):** ≥75 🟢 Starker Kaufbereich (2,5x / 1,5x Sparbetrag), ≥55 🟡 Kaufbereich (1,5x / 1,25x), ≥35 ⚪ Neutral (1x / 1x), darunter 🔴 Teuer (0,5x / 0,5x). Einstellbar in `BUY_MULTIPLIER`. ETH bekommt kleinere Multiplikatoren: höheres Risiko, und die Gewichtung brachte bei ETH im Backtest keinen besseren Ø-Kaufpreis (siehe unten).
- **Hysterese:** Eine Zone wechselt erst, wenn der Score 5 Punkte jenseits ihrer Grenze liegt, z. B. von 🟡 nach 🟢 erst ab 80, zurück erst unter 70 (`HYSTERESIS` in `scoring.py`). Der Kaufmultiplikator folgt der Zone. Ohne Hysterese gäbe es historisch ~30 Zonenwechsel pro Jahr, die meisten innerhalb einer Woche wieder zurück; mit 5 Punkten und dem 7-Tage-Durchschnitt etwa 6 (BTC) bzw. 9 (ETH, 2024–26).
- Nur zur Info (nicht im Score, da nicht historisch testbar): ETF-Flows der letzten 2 Handelstage, Funding-Rate.
- **Geprüft und nicht übernommen**: andere Gewichte (200W 35 %, Mayer 20 %, Drawdown 15 %) gegen die Korrelation der Kursindikatoren, und MVRV statt Mayer (Coin Metrics, frei verfügbar). Beide brachten außerhalb der Trainingsdaten nicht für BTC *und* ETH einen Vorteil.

## Nachricht
- **Datenstand und Quelle** stehen an jeder Zahl: Schlusskurs mit Kerzendatum (Yahoo Finance), Fear & Greed mit Datum (alternative.me), ETF-Flows (cryptoetf.today), Funding mit der Börse, die geantwortet hat (Binance, sonst Bybit oder OKX). Ist die letzte Tageskerze älter als 2 Tage (`MAX_PRICE_AGE_DAYS`), gibt es für den Coin keinen Score, sondern eine Warnung; die Zone bleibt unverändert.
- **📊 Historische Einordnung:** Einstieg am nächsten Schluss nach dem Zonensignal. Die Tagesbeispiele überlappen und sind keine unabhängigen Fälle. Phasen zählen getrennte Zeitabschnitte.
- **Absolute Einordnung** jeder Kennzahl über die ganze Historie, nicht nur 4 Jahre: „so tief zuletzt 07/22“ oder „Tiefstwert seit 2016“.
- **📈 Erholungssignal / ⏳ noch keins** (nur Info, nicht im Score): Kurs über einem steigenden 50-Tage-Durchschnitt (höher als vor 10 Tagen), dazu Abstand zum 50-Tage-Ø und zum 90-Tage-Tief. Einstellbar: `RECOVERY_*` in `monitor.py`.
- **🌍 Makro** (nur Info, einmal pro Nachricht): VIX, US-Zins 10 Jahre und Dollar-Index mit Veränderung gegenüber dem Stand vor einem Monat (Yahoo Finance, `MACRO` in `monitor.py`). Nicht im Score: Für Krypto-Tiefs ist der Zusammenhang schwach belegt und hängt stark von der Marktphase ab; bei nur zwei bis drei Zyklen wäre jede Gewichtung geraten.
- **⚠️ Am Anschlag:** Steht eine Kennzahl am günstigsten Rand des 4-Jahres-Vergleichs (`SATURATION` = 99 %), kann der Score weitere Kursrückgänge kaum noch abbilden. Dann hilft die absolute Einordnung weiter.

## Parallelbetrieb (v5)

Nur der bisherige Score steuert Käufe, Zonen und Telegram-Auslöser. Telegram und Dashboard zeigen folgende Testwerte von 0 bis 100. Fehlende Werte erscheinen als Strich.

- **BTC:** Coin Metrics CapMVRVCur (Marktwert geteilt durch realisierten Wert) ersetzt Mayer. Der Wert muss genau zwei Kalendertage vor dem Kurstag vorliegen. Sonst bleibt der Kandidat leer. Das ist eine angenommene Veröffentlichungsverzögerung. Gewichte und Stimmung bleiben gleich.
- **ETH:** Die drei Bewertungsgrößen zählen gleich viel, die Stimmung entfällt.
- **Trend:** 50 Punkte für einen Schlusskurs über dem 50-Tage-Mittel und 50 für ein höheres Mittel als vor zehn Tagen.
- **Abwärtsrisiko:** Perzentil der Abwärtsabweichung über 30 Tage im Vergleich der letzten 730 Tage (mindestens 365 Werte). Berechnung als quadratisches Mittel der negativen Tagesrenditen, positive Tage zählen als null. 99 bedeutet ungewöhnlich starke jüngste Verluste, keine 99-prozentige Verlustwahrscheinlichkeit.

Auf main speichert der Workflow pro Modellversion, Coin und Kurstag die erste Beobachtung eines erfolgreichen Laufs in shadow.jsonl. Der Eintrag enthält UTC-Zeit, Kurs, vollständigen Live-Score, Live-Zone und Testwerte. Auch fehlende Testwerte bleiben im Protokoll erhalten. Alle Daten im Repository sind öffentlich. Ein Probelauf mit --dry-run schreibt nichts. Änderungen am Modell benötigen eine neue Versionskennung.

### Netzwerk, Makroumfeld und Datenqualität

Ab v2 enthält jeder neue Eintrag in `shadow.jsonl` zusätzlich `context`. Alte Einträge bleiben unverändert. Die Kennzahlen sind beschreibend und werden weder in die Live-Zone noch in die beiden Testbewertungen eingerechnet.

- **Netzwerk:** Coin Metrics Community liefert aktive Adressen und Transaktionen. Angezeigt wird die Veränderung der Summe von sieben Tageswerten gegenüber den sieben Tagen davor. Das Fenster endet zwei Tage vor dem jeweiligen Kurstag. Ein fehlender oder ungültiger Tag sperrt nur die betroffene Reihe. Adressen können mehrfach vorkommen und sind keine Nutzerzahlen.
- **Makroumfeld:** Yahoo Finance liefert fünf Vergleiche. Je 20 Punkte gibt es für einen steigenden S&P 500, ein steigendes Verhältnis der ETFs HYG zu IEF sowie für fallenden VIX, US-Zehnjahreszins und Dollar-Index. HYG/IEF ist ein Näherungswert für die relative Entwicklung von Hochzins- und Staatsanleihen. Vergleich mit dem Stand 30 Kalendertage zuvor, jeweils höchstens vier Tage Rückgriff für Feiertage. Das Dashboard zeigt relative Änderungen, auch beim Zins. Bei fehlenden Faktoren bleibt der Gesamtwert leer.
- **Datenqualität:** Anteil bestandener Prüfungen, auf ganze Prozent gerundet. Je ein Punkt für Vortagsschluss, verfügbare Stimmung vom Kurstag, vollständigen Live-Score, Testbewertung, Trend, Abwärtsrisiko, beide Netzwerkreihen einzeln und jeden der fünf Makrofaktoren (13 insgesamt). Das Dashboard benennt Lücken. 100 % bedeutet vollständige Abdeckung. Die Kennzahl misst weder Trefferwahrscheinlichkeit noch die Güte der Datenquelle.
- **Ausfall:** Fehlende Daten erscheinen als Strich. Ein Ausfall der Zusatzquellen ändert keine Kaufbeträge oder Alarme. Die zusätzlichen API-Aufrufe können die Laufzeit erhöhen.

### Phase 7 · Prognosetest

Mit `python forecasts.py` lassen sich beide Modelle auf aktuellen historischen Daten nachrechnen. Die Frage lautet, ob der Schlusskurs 30 bzw. 90 Kalendertage **nach dem nächsten Schlusskurs** höher liegt als dieser Einstiegskurs. Die Schätzungen sind experimentell. Sie ändern weder Score noch Kaufsumme, Alarm oder Datenqualitätswert.

Je Coin und Horizont verwenden wir den vollständigen Live-Score, 7- und 90-Tage-Momentum, Abstand zum 50-Tage-Mittel, 30-Tage-Volatilität und Abstand zum 365-Tage-Hoch. Die neueren Kontextdaten haben noch kein ausreichend langes Protokoll und werden nicht rückwirkend ergänzt.

- Logistische Regression mit L2-Regularisierung (C=0,1), Standardisierung ausschließlich auf den Trainingsdaten.
- Random Forest mit 100 Bäumen, Tiefe 3, mindestens 15 Beispielen je Blatt und festem Zufallsstart.
- Vergleiche mit dem bisherigen Anteil positiver Ergebnisse und einer logistischen Regression nur auf dem Live-Score. Den ursprünglichen Score selbst vergleichen wir nur nach Rang (AUC), da er keine Wahrscheinlichkeit ist.
- Wöchentliche Trainingsstichtage mit bekanntem Ausstieg bis einschließlich Prognosetag. Mindestens 78 vollständige Wochen und zehn Fälle je Klasse. Trainingsfenster überlappen, die Testintervalle je Horizont nicht. Fehlende Eingaben führen zur Enthaltung. Die Schätzung wird je Teststichtag neu trainiert.
- Ab v3 speichert `shadow.jsonl` unter `forecasts` die vier Schätzungen je Horizont, Trainingsgröße und letzten bekannten Ausstieg. Im Dashboard stehen alle vier Werte. Telegram zeigt Logit und Random Forest in dieser Reihenfolge.

**Rückblick mit Testbeginn 01.01.2022 und Daten bis 15.12.2026.** AUC misst die Trennung positiver und übriger Ergebnisse (höher ist besser). Der Brier-Wert ist der mittlere quadratische Fehler der Schätzung (niedriger ist besser).

| Coin | Tage | n | AUC Live / Logit / Forest | Brier Basis / nur Live / Logit / Forest |
|---|---:|---:|---|---|
| BTC | 30 | 60 | 0,579 / 0,378 / 0,446 | 0,252 / 0,254 / 0,258 / 0,261 |
| BTC | 90 | 20 | 0,573 / 0,344 / 0,417 | 0,269 / 0,281 / 0,291 / 0,312 |
| ETH | 30 | 55 | 0,622 / 0,512 / 0,541 | 0,260 / 0,268 / 0,258 / 0,258 |
| ETH | 90 | 17 | 0,667 / 0,417 / 0,528 | 0,258 / 0,265 / 0,296 / 0,263 |

Der Live-Score trennte die Richtungen in allen vier Stichproben besser. Der kleine Brier-Vorteil bei ETH über 30 Tage belegt keine robuste Verbesserung. Wenige Marktphasen, die Wahl des Starttags und nachträglich revidierte Daten begrenzen die Aussagekraft. Die Prozentwerte sind keine nachgewiesen kalibrierten Wahrscheinlichkeiten.

## Backtest und Walk-forward

- python backtest.py vergleicht ab 2022 am ersten UTC-Schluss jedes Monats anhand der Werte des Vortags. Zwölf Raten stehen am Jahresanfang bereit, kein Kredit, keine Verzinsung, 0,1 % Gebühr pro Kauf, Rest im Dezember. Das Ergebnis ist die relative Menge erworbener Coins gegenüber gleichmäßigen Käufen. Jahre ohne zwölf vergleichbare Termine entfallen.
- Für 30, 90, 180 und 365 Tage werden ab 1. Januar 2022 je Horizont getrennte, nicht überlappende Fenster ausgewertet. Spearman misst den Rangzusammenhang mit der folgenden Rendite bzw. beim Risiko mit dem größten Verlust gegenüber dem Einstieg zum Tagesschluss. Fehlende gemeinsame Beobachtungen entfallen. Der Starttag beeinflusst das Ergebnis.
- python walkforward.py verwendet ab 2018 nur verfügbare Jahrespläne. Nach mindestens zwei gemeinsamen Jahren wird für jedes weitere Jahr das Modell mit der höheren mittleren relativen Coin-Menge der Vorjahre ausgewählt. Gleichstand bevorzugt den Live-Score. Diese Auswahl dient ausschließlich der Auswertung.
- Beide Skripte rechnen mit heutigen historischen Daten. Frühere Datenrevisionen, Slippage und Steuern sind nicht abgebildet. Die Modellauswahl kennt diese Historie bereits. Wenige Marktzyklen und nur vier volle Jahresfenster bis Dezember 2026 erlauben keine belastbare Prognose. Das getrennte Protokoll dient der späteren Prüfung mit echten Erstbeobachtungen.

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

## Prognosen im Rückblick

Das Dashboard prüft je Coin die ersten tatsächlich protokollierten v3-, v4- und v5-Prognosen aus `shadow.jsonl`. Die Schalter für 30 und 90 Tage sind unabhängig vom Kursdiagramm. Jeder erfolgreiche Export berechnet die Ergebnisse neu aus den abgeschlossenen Yahoo-Finance-Tageskursen. Nachträgliche Kurskorrekturen können die Renditen ändern. Es gibt keine nachträglich erzeugten Vorhersagen.

- **Zeitraum:** Für das Signal vom Tag D muss die Beobachtung am UTC-Tag D+1 vor dessen Schluss vorliegen. Einstieg zum Schluss D+1, Ausstieg genau 30 bzw. 90 Kalendertage später. Rendite = Ausstieg / Einstieg − 1, ohne Kosten. Ein unveränderter Kurs zählt als kein Plus.
- **Vergleich:** Alle Modelle verwenden dieselben Fälle. Zu späte oder unvollständige Prognosen und fehlende Schlusskurse werden separat gezählt. Offene Fälle warten auf den Ausstiegskurs. Die Übersicht zeigt alle abgeschlossenen Fälle und die letzten zehn Einzelergebnisse.
- **AUC** misst die Trennung von Plus und keinem Plus und benötigt beide Gruppen. **Rang** ist die Spearman-Korrelation mit der tatsächlichen Rendite ab drei Fällen mit Rangvariation. Der ursprüngliche Live-Score lässt sich direkt nach beiden Maßen vergleichen.
- **Treffer** zählt richtige Richtungen ab einer Plus-Schätzung von 50 %. **Brier** ist der mittlere quadrierte Fehler der Wahrscheinlichkeit. Beide Werte gelten nur für Wahrscheinlichkeitsmodelle. „Nur Live-Score“ verwendet die zum Prognosezeitpunkt gespeicherte logistische Regression mit dem Live-Score als einzigem Merkmal. Die Basisrate ist der damalige historische Plus-Anteil.
- Die täglichen Prognosezeiträume überlappen sich. Die Fallzahl entspricht daher keiner unabhängigen Stichprobe. Ein Strich steht für einen nicht definierten Wert. Die Auswertung hat keinen Einfluss auf Score, Kaufbeträge oder Alarme.

## Phase 8 · Gesamtscore

`python phase8.py` lädt öffentliche Historien und vergleicht fünf Modelle. Auf dem Dashboard und in Telegram steht **B** als paralleler Testwert neben A. Die Kaufzone und alle Auslöser bleiben bei A. Ab v4 protokolliert shadow.jsonl zusätzlich die Faktoren, Phase und B/C/D. E ist ausschließlich ein Backtest. Die Datenqualität fließt nicht als Bonus ein.

| Variante | Berechnung |
|---|---|
| A | Bisheriger Live-Score |
| B | 40 % Bewertung, 15 % Trend, 15 % Makro, 15 % invertiertes Risiko, 10 % Netzwerk, 5 % ML |
| C | Wie B, ML entfällt und Bewertung steigt auf 45 % |
| D | Gewichte nach heuristischer Phase, siehe opportunity.py |
| E | Nichtnegative Ridge-Regression auf 90-Tage-Renditen, Gewichte zur Hälfte mit B gemischt |

Bewertung mittelt Live- und Testbewertung. Für Adressen und Transaktionen gilt jeweils 50 plus zweimal die prozentuale Wochenänderung, begrenzt auf 0–100. Netzwerk ist der Mittelwert beider Größen. ML mittelt Logit und Random Forest über 30 und 90 Tage. Fehlende Faktoren führen zum Aussetzen der betroffenen Variante. „Kapitulation“ bezeichnet hier ausschließlich die Kombination Bewertung ≥75, Risiko ≥80 und Trend 0. Die Phasen sind keine bestätigten Marktwenden.

### Versuchsaufbau und Grenzen

Stichtage sind Monatsenden. Alle fünf Varianten werden nur an gemeinsamen Stichtagen verglichen. E benötigt mindestens zwölf bekannte 90-Tage-Renditen nach Einstieg am Folgeschluss, begrenzt die Zielwerte auf ±100 % und schätzt die Gewichte monatlich neu. Bei ausschließlich nullwertigen Koeffizienten gilt B. ML wird je Stichtag mit bereits bekannten Ergebnissen trainiert. Das Netzwerk hat zwei Tage Verzögerung.

Monatliche Hysterese für alle Varianten mit identischen Zonengrenzen. Der Vergleich von A simuliert deshalb nicht jeden täglichen Zonenwechsel. Kauf am Folgeschluss, zwölf vorab verfügbare Raten pro Kalenderjahr, 0,1 % Gebühr, kein Kredit, Restkauf im Dezember. Die mittlere Mehrmenge gegenüber gleichmäßigen Käufen ist keine Jahresrendite. Drawdown und annualisierte Sharpe (Zins 0) nutzen das tägliche Depot inklusive Restgeld vom ersten bis zum letzten Kauf je Jahr.

Die Horizontauswertung zählt Scores ab 75 separat, inklusive Medianrendite, Anteil nichtpositiver Ergebnisse und tiefstem zwischenzeitlichen Verlust. „Tiefpunkte“ zählt Kaufstichtage höchstens 10 % über dem niedrigsten Schlusskurs im Fenster ±45 Tage. Zukunftskurse dienen hier nur der nachträglichen Auswertung. Zeiträume überlappen. Historische Daten können revidiert werden und wurden bereits für die Modellentwicklung verwendet.

### Mittlere Mehrmenge gegenüber gleichmäßigen Käufen (Daten bis 15.12.2026)

| Coin | Kaufjahre | A | B | C | D | E |
|---|---|---:|---:|---:|---:|---:|
| BTC | 2021–26 | −0,05 % | +0,64 % | +1,09 % | +0,38 % | +1,25 % |
| ETH | 2024–26 | +4,69 % | +0,43 % | +0,23 % | +1,88 % | +1,66 % |

B erreichte bei keinem der 17 BTC- und 9 ETH-Stichtage nahe einem lokalen Tief 75 Punkte. A erreichte diese Schwelle bei 7 bzw. 2. B hatte bei beiden Coins höhere mittlere maximale Depotverluste als A. Die kurze Stichprobe und unterschiedliche Score-Verteilungen sprechen gegen eine automatische Übernahme der bisherigen Schwellen.

## Phase 9 · Kalibrierung der Testzonen

Die Testzone ordnet den ungerundeten Gesamtscore B relativ zur bisherigen Verteilung des jeweiligen Coins ein. Sie hat keinen Einfluss auf den Live-Score A, Kaufbeträge, Alarme oder die 13 Datenprüfungen. Ohne B gibt es keine Testzone. Seit v5 wird die Einordnung zusammen mit Grenzen und Stichtag protokolliert. Die Prognoseauswertung behält v3 und v4 bei.

| Coin | Niedrig | Mittel | Erhöht | Hoch | Monatswerte bis 30.11.2026 |
|---|---:|---:|---:|---:|---:|
| BTC | <42 | 42 bis <53 | 53 bis <62 | ≥62 | 86 |
| ETH | <44 | 44 bis <53 | 53 bis <63 | ≥63 | 54 |

Die Grenzen sind die auf ganze Punkte gerundeten 20., 50. und 80. Perzentile der vollständigen Monatsendwerte von B. Sie werden ohne Renditeziel je Coin berechnet. „Hoch“ bedeutet historisch oberes Fünftel der Scoreverteilung, keine Erfolgswahrscheinlichkeit. Die Anzeige nutzt feste, geprüfte Werte aus calibration.py ohne Puffer. Zur Aktualisierung `python phase9.py` ausführen und die neu berechneten Grenzen samt Stichtag vor Übernahme prüfen.

### Walk-forward-Test

Vor dem ersten Signal jedes Kaufjahres werden die Grenzen aus mindestens 24 früheren Monatswerten berechnet. Für das Kaufjahr 2026 zählt also die Historie bis November 2025. Die heute angezeigten Grenzen werden nicht rückwirkend eingesetzt. Verglichen werden gemeinsame vollständige Kaufjahre mit den Budget- und Gebührenregeln aus Phase 8. Alle Strategien entscheiden monatlich. Die Varianten mit Puffer verwenden die bestehende Hysterese von fünf Punkten und übertragen beim Jahreswechsel die bisherige Zonenstufe. Schwellenwerte ohne Puffer reagieren sofort.

Mittlere prozentuale Mehrmenge gegenüber gleichmäßigen Monatskäufen, Stand 15.12.2026:

| Variante | BTC 2022–26 | ETH 2025–26 |
|---|---:|---:|
| A, Live-Formel mit Puffer | +0,22 % | +6,39 % |
| B, 35/55/75 mit Puffer | +0,51 % | −0,25 % |
| B, kalibriert mit Puffer | +0,77 % | +0,41 % |
| B, 35/55/75 ohne Puffer | +0,34 % | +0,30 % |
| B, kalibriert ohne Puffer | +0,59 % | +2,08 % |

Die ungepufferte Kalibrierung markierte nur 1 von 17 BTC- und 0 von 4 ETH-Stichtagen nahe einem lokalen Tief als hoch (Definition wie Phase 8). Bei 4 von 14 hohen BTC- und 2 von 5 hohen ETH-Signalen war die folgende 90-Tage-Rendite nicht positiv. Die wenigen Jahre, überlappende Renditen und mögliche historische Datenrevisionen erlauben keine belastbare Aussage über zukünftige Vorteile. Die Mehrmenge ist keine Jahresrendite.
