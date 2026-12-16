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
    const points = key => test[key] == null ? "–" : Math.floor(test[key]);
    const note = document.createElement("p");
    note.textContent = "Test · " + (ticker === "BTC" ? "MVRV " : "Bewertung ") +
      points("candidate") + " · Trend " + points("trend") + " · Abwärtsrisiko " + points("risk");
    el(".quality").after(note);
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
