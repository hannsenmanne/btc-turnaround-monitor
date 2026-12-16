"use strict";
const cards = document.querySelector("#cards");
const statusLine = document.querySelector("#status");
const refresh = document.querySelector("#refresh");
const ranges = document.querySelectorAll("[data-days]");
let days = 30;
let data;

function date(iso) {
  return iso.split("-").reverse().join(".");
}

function chart(svg, history, color, id) {
  const values = history.map(pair => pair[1]);
  const x = i => 3 + i * 301 / (values.length - 1);
  const y = score => 128 - score * 1.18;
  const gradient = id + "Fill";
  svg.setAttribute("aria-label", "Score der letzten " + days + " Tage. Einzelwerte in der Tabelle.");
  svg.innerHTML = `<defs><linearGradient id="${gradient}" x2="0" y2="1">
    <stop stop-color="${color}" stop-opacity=".3"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/>
    </linearGradient></defs>`;
  function add(tag, attrs, text = "") {
    const node = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    node.textContent = text;
    svg.append(node);
  }
  const label = {fill:"#adbed0", "font-size":11};
  for (const level of [0,25,50,75,100]) {
    add("path", {d:"M3 " + y(level) + "h301", stroke:"#314152", "stroke-dasharray":"3 4"});
    add("text", {...label, x:338, y:y(level)+4, "text-anchor":"end"}, level);
  }
  for (const i of [0, Math.floor(days/2), days]) {
    add("text", {...label, x:x(i), y:152, "text-anchor":i === 0 ? "start" : i === days ? "end" : "middle"},
        date(history[i][0]).slice(0,6));
  }
  // Draw contiguous runs separately so missing closes never become interpolated data.
  let start = 0;
  values.forEach((value, i) => {
    if (value === null) {
      start = i + 1;
      return;
    }
    if (values[i + 1] != null) return;
    const points = values.slice(start, i+1).map((v,j) => x(start+j) + "," + y(v)).join(" ");
    add("polygon", {points:x(start)+",128 "+points+" "+x(i)+",128", fill:"url(#"+gradient+")"});
    add("polyline", {points, stroke:color, "stroke-width":2.5, "stroke-linejoin":"round", fill:"none"});
    add("circle", {cx:x(i), cy:y(value), r:3.5, fill:color});
  });
  if (values.every(v => v === null)) {
    add("text", {...label, x:150, y:60, "text-anchor":"middle"}, "Keine vollständigen Scores");
  }
}

function render() {
  cards.replaceChildren();
  for (const [ticker,name,icon,color] of [["BTC","Bitcoin","₿","#ffb456"],["ETH","Ethereum","◆","#a8a2ff"]]) {
    const coin = data.coins[ticker];
    const card = document.querySelector("#coin").content.firstElementChild.cloneNode(true);
    const el = selector => card.querySelector(selector);
    cards.append(card);
    if (!coin) {
      card.textContent = name + " · Daten momentan nicht verfügbar";
      continue;
    }
    card.style.setProperty("--accent", color);
    el("i").textContent = icon;
    el(".name").textContent = name;
    el(".ticker").textContent = ticker + " / USD";
    el("strong").textContent = coin.price.toLocaleString("de-DE", {style:"currency",currency:"USD"});
    el(".close").textContent = "Schluss " + date(coin.close);
    const history = coin.history.slice(-days-1);
    const score = history.at(-1)[1];
    el("em").textContent = score ?? "–";
    el(".zone").textContent = coin.zone ?? "Keine Zone";
    el(".threshold").textContent = coin.threshold ?? "Kein vollständiger Score";
    el(".quality").textContent = coin.quality;
    chart(el(".chart"), history, color, ticker);
    for (const offset of [1,7,30]) {
      const previous = coin.history.at(-1-offset)[1];
      const tile = document.createElement("div");
      tile.textContent = offset === 1 ? "24 Std." : offset + " Tage";
      const delta = document.createElement("strong");
      delta.textContent = previous == null || score == null ? "–" :
        (score > previous ? "+" : "") + (score - previous);
      tile.append(delta);
      el(".deltas").append(tile);
    }
    const test = coin.shadow ?? {};
    renderResearch(card, ticker, test);
    renderPerformance(card, ticker, coin.performance);
    const [sma,mayer,drawdown] = coin.metrics;
    for (const [key,value] of [["Fear & Greed",coin.fng ?? "–"],["Preis / 200W-SMA",sma.toFixed(2)],
         ["Mayer",mayer.toFixed(2)],["Abstand zum ATH",(100*drawdown).toFixed(1)+" %"]]) {
      const row = document.createElement("div");
      row.append(document.createElement("dt"),document.createElement("dd"));
      row.firstChild.textContent = key;
      row.lastChild.textContent = String(value).replace(".",",");
      el("dl").append(row);
    }
    for (const [day,value] of history.reverse()) {
      const row = el("tbody").insertRow();
      row.insertCell().textContent = date(day);
      row.insertCell().textContent = value ?? "–";
    }
  }
}

function age() {
  const updated = new Date(data.updated);
  const stale = Date.now() - updated > 24 * 3600000;
  statusLine.classList.toggle("warn", stale);
  statusLine.textContent = (stale ? "⚠ Veraltete Daten · " : "Stand · ") +
    updated.toLocaleString("de-DE", {dateStyle:"medium", timeStyle:"short", timeZone:"Europe/Berlin"}) + " Uhr (Berlin)";
}

async function load() {
  refresh.disabled = true;
  try {
    const response = await fetch("./data.json", {cache:"no-store"});
    if (!response.ok) throw Error();
    data = await response.json();
    render();
    age();
  } catch {
    statusLine.classList.add("warn");
    statusLine.textContent = "Aktualisierung fehlgeschlagen. Bitte erneut versuchen.";
  } finally {
    refresh.disabled = false;
  }
}
ranges.forEach(button => button.onclick = () => {
  days = Number(button.dataset.days);
  ranges.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
  if (data) render();
});
refresh.onclick = load;
setInterval(() => { if (data && !statusLine.classList.contains("warn")) age(); }, 60000);
load();

function renderResearch(card, ticker, test) {
  const ctx = test.context;
  const panel = document.createElement("section");
  panel.className = "research";
  card.querySelector(".quality").after(panel);
  function add(tag, text, parent = panel) {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  const signed = n => n == null ? "–" : n.toLocaleString("de-DE",
    {maximumFractionDigits:1, signDisplay:"exceptZero"}) + " %";
  add("h2", "Gesamtscore · Test ohne Kaufsignal");
  const opportunity = test.opportunity;
  if (opportunity?.B != null) {
    const score = add("div", opportunity.phase);
    add("strong", Math.floor(opportunity.B) + " / 100", score);
    score.className = "opportunity";
    const band = opportunity.band;
    if (band) {
      const strip = add("div", "Testzone · " + ticker);
      add("strong", band.label, strip);
      const [mid, elevated, high] = band.cuts;
      add("p", "Niedrig unter " + mid + " · Mittel ab " + mid +
        " · Erhöht ab " + elevated + " · Hoch ab " + high);
      add("p", "Kalibriert bis " + date(band.as_of) + " · ohne Einfluss auf Käufe");
    }
    const factors = add("details", "");
    add("summary", "Beiträge in Punkten", factors);
    for (const [key,label,weight] of [
      ["valuation","Bewertung",40], ["trend","Trend",15], ["macro","Makro",15],
      ["safety","100 − Risiko",15], ["network","Netzwerk",10], ["ml","Prognosen",5]
    ]) {
      const row = add("div", label + " · " + weight + " %", factors);
      add("strong", (opportunity.factors[key] * weight / 100).toFixed(1).replace(".", ","), row);
    }
    add("p", "Nur der bisherige Live-Score steuert die Kaufzone.", factors);
  } else {
    add("p", "Gesamtscore fehlt · unvollständige Daten");
  }
  add("h2", "Einzelindikatoren");
  for (const [label, value] of [
    [ticker === "BTC" ? "MVRV-Modell" : "Bewertung", test.candidate],
    ["Trend", test.trend], ["Abwärtsrisiko", test.risk],
    ["Makroumfeld", ctx?.macro.breadth], ["Datenqualität", ctx?.confidence]
  ]) {
    const row = add("div", label);
    const meter = add("meter", "", row);
    meter.max = 100;
    meter.setAttribute("aria-label", label);
    if (value == null) meter.style.visibility = "hidden";
    else meter.value = value;
    add("strong", value == null ? "–" : Math.floor(value) + (label === "Datenqualität" ? "%" : ""), row);
  }
  const forecasts = add("details", "");
  add("summary", "Prognosetest · 30 und 90 Tage", forecasts);
  add("p", "Modellschätzung für ein Plus ab dem nächsten Schluss. Keine bestätigte Verbesserung gegenüber dem Live-Score.", forecasts);
  for (const days of [30, 90]) {
    const forecast = test.forecasts?.[days];
    add("p", days + " Tage · " + (forecast ? forecast.n + " Trainingswochen" : "nicht verfügbar"), forecasts);
    if (!forecast) continue;
    for (const [label, key] of [["Historischer Anteil", "base"], ["Nur Live-Score", "live_only"],
                               ["Logistische Regression", "logit"], ["Random Forest", "forest"]]) {
      add("strong", Math.round(forecast[key] * 100) + " %", add("div", label, forecasts));
    }
  }
  if (!ctx) return;
  const net = ctx.network;
  add("p", "Netz bis " + date(net.end) + " · 7 Tage vs. Vorwoche");
  add("strong", signed(net.AdrActCnt), add("div", "Aktive Adressen"));
  add("strong", signed(net.TxCnt), add("div", "Transaktionen"));
  if (ctx.missing.length) add("p", "Fehlend oder veraltet · " + ctx.missing.join(", ")).className = "warn";
  const details = add("details", "");
  add("summary", "Makrofaktoren · 30 Tage", details);
  for (const [key, change] of Object.entries(ctx.macro.changes)) {
    add("strong", signed(change.pct), add("div", key + " · " + date(change.date).slice(0,6), details));
  }
}

function renderPerformance(card, ticker, results) {
  const panel = document.createElement("section");
  panel.className = "performance";
  card.querySelector(".research").after(panel);
  function add(parent, tag, text = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  add(panel, "h2", "Prognosen im Rückblick");
  if (!results) {
    add(panel, "p", "Auswertung derzeit nicht verfügbar.");
    return;
  }
  const models = [
    ["live_score", "Live-Score"], ["live_only", "Nur Live-Score"],
    ["logit", "Logit"], ["forest", "Random Forest"], ["base", "Basisrate"]
  ];
  const pct = value => value == null ? "–" : Math.round(value * 100) + " %";
  const decimal = value => value == null ? "–" : value.toFixed(3).replace(".", ",");
  const controls = add(panel, "nav");
  controls.setAttribute("aria-label", ticker + " Prognosezeitraum");
  const body = add(panel, "aside");
  body.setAttribute("aria-live", "polite");
  const buttons = [30, 90].map(h => {
    const button = add(controls, "button", h + " Tage");
    button.onclick = () => show(h, button);
    return button;
  });

  function show(h, selected) {
    buttons.forEach(button => button.setAttribute("aria-pressed", String(button === selected)));
    body.replaceChildren();
    const result = results[h];
    add(body, "p", result.count + " ausgewertet · " + result.pending + " offen");
    if (result.next) add(body, "strong", "Nächster Schluss · " + date(result.next) + " UTC");
    if (result.missing || result.excluded) {
      add(body, "p", result.missing + " Kurslücken · " + result.excluded + " ausgeschlossen").className = "warn";
    }
    if (!result.count) {
      add(body, "p", "Noch keine abgeschlossenen Prognosen. Hier zählen nur tatsächlich protokollierte Werte.");
      return;
    }
    const table = add(body, "table");
    table.setAttribute("aria-label", ticker + " Modellvergleich über " + h + " Tage");
    const header = table.createTHead().insertRow();
    for (const title of ["Modell", "AUC", "Rang", "Treffer", "Brier"]) add(header, "th", title);
    const rows = table.createTBody();
    for (const [key, name] of models) {
      const m = result.metrics[key];
      const row = rows.insertRow();
      add(row, "th", name).scope = "row";
      for (const value of [decimal(m.auc), decimal(m.rho), pct(m.accuracy), decimal(m.brier)]) {
        row.insertCell().textContent = value;
      }
    }
    add(body, "p", "AUC (Richtung) und Rang (Rendite): höher ist besser. Brier (Prognosefehler): niedriger ist besser.");
    add(body, "p", "Nur Live-Score = Wahrscheinlichkeit aus dem Live-Score allein. Der Rohwert ist keine Wahrscheinlichkeit. Zeiträume überlappen.");
    const details = add(body, "details");
    add(details, "summary", "Letzte Ergebnisse · " + result.recent.length);
    for (const row of result.recent) {
      const change = row.realized.toLocaleString("de-DE", {style:"percent", signDisplay:"always", maximumFractionDigits:2});
      add(details, "p", date(row.entry) + " → " + date(row.exit));
      add(details, "strong", "Rendite " + change + " · Live " + Math.floor(row.live_score));
      add(details, "p", models.slice(1).map(([key,name]) => name + " " + pct(row[key])).join(" · "));
    }
  }
  show(30, buttons[0]);
}
