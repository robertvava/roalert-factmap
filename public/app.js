"use strict";

const el = (id) => document.getElementById(id);
const labels = {
  confirmed: "Confirmat", disputed: "Contestat", contradicted: "Contrazis oficial", unverified: "Neverificat",
};
const stances = {support: "Susține", deny: "Dezminte", mention: "Menționează"};
const time = new Intl.DateTimeFormat("ro-RO", {
  timeZone: "Europe/Bucharest", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
});
const snapshotTime = new Intl.DateTimeFormat("ro-RO", {
  timeZone: "Europe/Bucharest", dateStyle: "medium", timeStyle: "short",
});
const staticMode = document.body.dataset.mode === "static";
const snapshotPoll = 60_000;
const staleAfter = 20 * 60_000;
let dashboard, map, polygon, area, markers, counties;
let borderData, oblasts, oblastLayer, reportLayer, aircraftData, aircraftLayer;
let tick = 30000;
const oblastNames = {
  "UA-51": "Odesa", "UA-77": "Cernăuți", "UA-21": "Transcarpatia",
  "UA-26": "Ivano-Frankivsk", "UA-05": "Vinița",
};

function node(tag, content = "", className = "") {
  const n = document.createElement(tag);
  if (content) n.textContent = content;
  if (className) n.className = className;
  return n;
}

function sourceLink(text, url) {
  const a = node("a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function badge(status) {
  return node("span", labels[status], "badge " + status);
}

function stamp(item) {
  return item.published ? "Publicat: " + time.format(new Date(item.published))
    : "Consultat: " + time.format(new Date(item.observed));
}

function claimLink(row, text) {
  const a = node("a", text);
  a.href = "#claim-" + row.id;
  a.addEventListener("click", () => {
    if (el("filter").value !== "all") {
      el("filter").value = "all";
      renderRecords();
    }
    const detail = el("claim-" + row.id);
    if (detail) detail.open = true;
  });
  return a;
}

function renderRecords() {
  if (!dashboard) return;
  const status = el("filter").value;
  const claims = dashboard.claims.filter((row) => status === "all" || row.status === status);
  const articles = dashboard.articles.filter((row) => status === "all" || row.status === status);
  const byId = new Map(dashboard.claims.map((row) => [row.id, row]));
  const claimNodes = claims.map((row) => {
    const item = node("details", "", "record");
    item.id = "claim-" + row.id;
    const headline = node("summary");
    headline.append(badge(row.status), node("strong", row.text));
    item.append(headline, node("p", row.reason));
    const citations = node("ul");
    for (const evidence of row.evidence) {
      const li = node("li");
      li.append(sourceLink(evidence.source, evidence.url), node("span",
        " · " + stances[evidence.position] + " · " + (evidence.role === "official" ? "Oficial · " : "") + stamp(evidence)));
      citations.append(li);
    }
    item.append(citations);
    return item;
  });
  const articleNodes = articles.map((item) => {
    const article = node("article", "", "record");
    const heading = node("div", "", "article-head");
    heading.append(badge(item.status), sourceLink(item.title, item.url));
    article.append(heading, node("p", item.source + " · " + stamp(item), "fine"));
    if (!item.checks.length) {
      article.append(node("p", "Nu am identificat o afirmație verificabilă de tipul urmărit.", "fine"));
    } else {
      const checks = node("ul");
      for (const check of item.checks) {
        const row = byId.get(check.id);
        const line = node("li");
        line.append(claimLink(row, row.text), node("span", " · " + stances[check.position] + " · " + labels[check.status]));
        checks.append(line);
      }
      article.append(checks);
    }
    return article;
  });
  el("claims").replaceChildren(...(claimNodes.length ? claimNodes : [node("p", "Nicio afirmație în această selecție.", "fine")]));
  el("articles").replaceChildren(...(articleNodes.length ? articleNodes : [node("p", "Niciun articol în această selecție.", "fine")]));
  el("article-count").textContent = articles.length + " / " + dashboard.articles.length;
}

function render() {
  const byId = new Map(dashboard.claims.map((row) => [row.id, row]));
  const facts = dashboard.narrative.map((row) => {
    const card = node("div", "", "fact");
    card.append(node("p", row.text));
    const links = node("div", "", "chips");
    for (const id of row.claim_ids) links.append(claimLink(byId.get(id), byId.get(id).name));
    card.append(links);
    return card;
  });
  el("narrative").replaceChildren(...(facts.length ? facts : [node("p", dashboard.updated
    ? "Nu sunt încă suficiente dovezi pentru o sinteză confirmată."
    : "Se colectează primele relatări.", "fine")]));
  el("event-day").textContent = dashboard.day || "Dată neconfirmată";
  el("border").replaceChildren(...dashboard.border.map((row) => {
    const li = node("li");
    li.append(sourceLink(row.name, row.url), node("small",
      (row.accessible ? "Pagină accesibilă" : "Pagină indisponibilă la colectare") + " · " + time.format(new Date(row.checked))));
    return li;
  }));
  el("health").replaceChildren(...dashboard.health.map((row) => {
    const card = node("div", "", "health");
    const state = {ok: "Accesibilă", cached: "Date din cache", unavailable: "Indisponibilă"}[row.state];
    card.append(sourceLink(row.name, row.url), node("span", state, "health-state " + row.state),
      node("small", row.items + " rezultate · verificat " + time.format(new Date(row.checked))));
    if (row.last_success && row.state !== "ok") {
      card.append(node("small", "Ultimul succes: " + time.format(new Date(row.last_success))));
    }
    if (row.error) card.append(node("small", row.error));
    return card;
  }));
  renderRecords();
  renderMap();
}

function layerVisibility() {
  el("border-live").hidden = !el("zones").checked;
  if (!map) return;
  for (const [box, layer] of [["pins", markers], ["zones", area], ["zones", oblastLayer], ["zones", reportLayer], ["planes", aircraftLayer]]) {
    if (!layer) continue;
    if (el(box).checked) layer.addTo(map);
    else map.removeLayer(layer);
  }
}

function oblastLabel(alert) {
  if (!alert) return "Stare necunoscută";
  if (!alert.active) return "Nicio alertă activă în flux";
  return alert.type + (alert.started ? " · început raportat " + time.format(new Date(alert.started)) : " · oră de început indisponibilă");
}

function borderHealth(row) {
  const state = {
    ok: "Accesibilă", partial: "Date parțiale", cached: "Date din cache", unavailable: "Indisponibilă",
  }[row.state];
  const content = node("span");
  content.append(sourceLink(row.name, row.url), node("span", " · " + state));
  if (row.updated) content.append(node("span", " · date din " + time.format(new Date(row.updated))));
  if (row.checked) content.append(node("small", "Verificat " + time.format(new Date(row.checked)) + (row.error ? " · " + row.error : "")));
  return content;
}

function renderBorder() {
  if (!borderData) return;
  const {alerts, feed, reports, sources} = borderData;
  el("oblast-status").replaceChildren(...Object.entries(oblastNames).map(([code, name]) => {
    const item = node("li");
    const alert = alerts[code];
    const dot = node("span", "●", "oblast-dot " + (alert ? alert.active ? "active" : "inactive" : ""));
    dot.setAttribute("aria-hidden", "true");
    item.append(dot, node("strong", name), node("span", oblastLabel(alert)));
    return item;
  }));
  el("feed-health").replaceChildren(...(feed.name ? [borderHealth(feed)] : [node("span", "Se verifică sursa alertelor.")]));
  el("report-count").textContent = "(" + reports.length + ")";
  el("border-reports").replaceChildren(...(reports.length ? reports.map((report) => {
    const item = node("li");
    item.append(sourceLink(report.source, report.url), node("span", " · " + report.day + " · " +
      report.markers.map((spot) => spot.name).join(", ")));
    return item;
  }) : [node("li", sources.length ? "Niciun comunicat eligibil disponibil." : "Se verifică arhivele oficiale.")]));
  el("border-health").replaceChildren(...sources.map((row) => {
    const item = node("li");
    item.append(borderHealth(row));
    return item;
  }));
  renderBorderMap();
}

function renderBorderMap() {
  if (!map || !borderData) return;
  oblastLayer?.remove();
  oblastLayer = L.geoJSON(oblasts, {
    style: (feature) => {
      const alert = borderData.alerts[feature.properties.code];
      const color = !alert ? "#636a68" : alert.active ? "#99286c" : "#226b63";
      return {color, weight: 1.1, fillOpacity: alert?.active ? 0.48 : 0.16, dashArray: alert ? null : "4 4"};
    },
    onEachFeature: (feature, layer) => {
      const popup = node("div");
      const alert = borderData.alerts[feature.properties.code];
      popup.append(node("strong", feature.properties.name), node("p", oblastLabel(alert)));
      if (borderData.feed.name) popup.append(borderHealth(borderData.feed));
      layer.bindPopup(popup);
    },
  });
  reportLayer.clearLayers();
  const nearby = new Map();
  for (const report of borderData.reports) {
    for (const spot of report.markers) {
      const key = spot.point.join(",");
      if (!nearby.has(key)) nearby.set(key, {spot, entries: []});
      nearby.get(key).entries.push(report);
    }
  }
  for (const {spot, entries} of nearby.values()) {
    const popup = node("div", "", "map-popup");
    popup.append(node("strong", spot.name + " · incidente încheiate"));
    for (const item of entries) {
      const line = node("p");
      line.append(sourceLink(item.title, item.url), node("small", item.source + " · " + item.day));
      popup.append(line);
    }
    L.marker(spot.point, {
      icon: L.divIcon({className: "marker history-marker", html: "i", iconSize: [23, 23], iconAnchor: [11, 11]}),
      title: "Comunicate · " + spot.name,
    }).bindPopup(popup).addTo(reportLayer);
  }
  layerVisibility();
}

function renderMap() {
  if (!map || !counties || !dashboard) return;
  polygon?.remove();
  const active = new Map(dashboard.alert_counties.map((row) => [row.county, row]));
  polygon = L.geoJSON(counties, {
    style: (feature) => {
      const row = active.get(feature.properties.code);
      const color = !row ? "#4e675e" : row.status === "confirmed" ? "#b83828" : "#9d6018";
      return {color, weight: row ? 1.5 : 0.65, opacity: 0.78, fillColor: color, fillOpacity: row ? 0.37 : 0.025};
    },
    onEachFeature: (feature, layer) => {
      const row = active.get(feature.properties.code);
      const popup = node("div");
      popup.append(node("strong", row?.name || feature.properties.name));
      popup.append(node("p", row ? row.reason : "Nu avem dovezi de transmitere pentru această dată."));
      if (row) popup.append(claimLink(row, "Verifică dovezile"));
      layer.bindPopup(popup);
    },
  }).addTo(map);
  markers.clearLayers();
  const seen = new Map();
  for (const item of dashboard.articles) {
    for (const spot of item.markers) {
      const key = spot.point.join(",");
      if (!seen.has(key)) seen.set(key, {spot, items: []});
      seen.get(key).items.push(item);
    }
  }
  for (const {spot, items} of seen.values()) {
    const popup = node("div", "", "map-popup");
    popup.append(node("strong", spot.label + " · " + items.length + (items.length === 1 ? " sursă" : " surse")));
    for (const item of items) {
      const line = node("p");
      line.append(sourceLink(item.source + " — " + item.title, item.url), node("small", stamp(item)));
      popup.append(line);
    }
    L.marker(spot.point, {
      icon: L.divIcon({className: "marker", html: String(items.length), iconSize: [26, 26], iconAnchor: [13, 13]}),
      title: spot.label, alt: "Articole pentru " + spot.label,
    }).bindPopup(popup).addTo(markers);
  }
}

async function geo(path) {
  const response = await fetch("./assets/" + path);
  if (!response.ok) throw new Error("Geometrie indisponibilă");
  return response.json();
}

async function startMap() {
  try {
    if (!window.L) throw new Error("Leaflet indisponibil");
    const [judete, border, context, provinces, bulgaria] = await Promise.all([
      geo("counties.geojson"), geo("border-zone.geojson"), geo("region.geojson"), geo("oblasts.geojson"),
      geo("bulgaria-oblasts.geojson"),
    ]);
    counties = judete;
    oblasts = provinces;
    el("map-empty").remove();
    map = L.map("map", {scrollWheelZoom: false, zoomSnap: 0.25, minZoom: 5, maxZoom: 10, maxBounds: [[37, 13], [53, 37]]});
    map.fitBounds([[41.2, 19.8], [48.85, 30.95]], {padding: [16, 12]});
    L.geoJSON(context, {
      attribution: "Natural Earth",
      interactive: false,
      style: {color: "#b5b8a6", weight: 1, fillColor: "#f1efe4", fillOpacity: 1},
    }).addTo(map);
    L.geoJSON(bulgaria, {
      attribution: "Natural Earth",
      interactive: false,
      style: {color: "#6a766f", weight: 0.8, fill: false},
    }).addTo(map);
    for (const [name, point] of [
      ["UCRAINA", [48.72, 25.70]], ["R. MOLDOVA", [47.10, 29.29]], ["UNGARIA", [46.77, 20.62]],
      ["BULGARIA", [43.30, 25.04]], ["SERBIA", [44.02, 21.96]], ["MAREA NEAGRĂ", [44.44, 30.24]],
    ]) {
      L.marker(point, {
        icon: L.divIcon({className: "map-label", html: name, iconSize: [96, 14], iconAnchor: [48, 7]}),
        interactive: false, keyboard: false, zIndexOffset: -1000,
      }).addTo(map);
    }
    area = L.geoJSON(border, {
      interactive: false, style: {color: "#268d91", weight: 1.1, dashArray: "6 5", fillOpacity: 0.12},
    });
    markers = L.layerGroup();
    reportLayer = L.layerGroup();
    aircraftLayer = L.layerGroup();
    layerVisibility();
    renderBorderMap();
    renderAircraft();
    renderMap();
  } catch {
    if (el("map-empty")) el("map-empty").textContent = "Harta este momentan indisponibilă; verificările rămân accesibile.";
    else el("map").prepend(node("span", "Harta este momentan indisponibilă.", "map-error"));
  }
}

async function fetchSnapshot(name) {
  const path = staticMode ? "./data/" + name + ".json" : "/api/" + name;
  const response = await fetch(path, {cache: "no-store"});
  if (!response.ok) throw new Error("Date indisponibile");
  return response.json();
}

function availableBorder(data) {
  if (!staticMode || !["ok", "partial"].includes(data.feed.state)) return data;
  if (data.valid_until && Date.now() < Date.parse(data.valid_until)) return data;
  return {
    ...data, alerts: {},
    feed: {...data.feed, state: "unavailable", error: "Datele au expirat; consultați canalele oficiale."},
  };
}

async function refreshBorder() {
  try {
    const data = availableBorder(await fetchSnapshot("border"));
    if (JSON.stringify(data) !== JSON.stringify(borderData)) {
      borderData = data;
      renderBorder();
    }
  } catch {
    if (borderData) {
      borderData = {
        ...borderData, alerts: {},
        feed: {...borderData.feed, state: "unavailable", error: "Conexiune întreruptă; starea alertelor este necunoscută."},
      };
      renderBorder();
    } else {
      el("feed-health").textContent = "Nu se poate verifica starea alertelor.";
    }
  } finally {
    window.setTimeout(refreshBorder, staticMode ? snapshotPoll : 30000);
  }
}

function renderTimestamp(failed = false) {
  const stamp = el("refreshed");
  const updated = dashboard?.updated ? new Date(dashboard.updated) : null;
  const stale = updated && Date.now() - updated.getTime() > staleAfter;
  if (!updated) {
    stamp.textContent = failed ? "Conexiune întreruptă" : "Se colectează datele";
  } else {
    const label = staticMode ? "Instantaneu colectat" : "Actualizat";
    stamp.textContent = label + " " + snapshotTime.format(updated) + " (RO)" +
      (stale ? " · date vechi" : "") + (failed ? " · conexiune întreruptă" : "");
  }
  stamp.classList.toggle("stale", Boolean(stale || failed));
}

async function refresh() {
  try {
    const data = await fetchSnapshot("dashboard");
    if (!dashboard || dashboard.updated !== data.updated) {
      dashboard = data;
      render();
    }
    renderTimestamp();
    tick = data.updated ? 30000 : 5000;
  } catch {
    renderTimestamp(true);
  } finally {
    window.setTimeout(refresh, staticMode ? snapshotPoll : tick);
  }
}

el("filter").addEventListener("change", renderRecords);
el("pins").addEventListener("change", layerVisibility);
el("zones").addEventListener("change", layerVisibility);
el("planes").addEventListener("change", layerVisibility);
refreshAircraft();
startMap();
refresh();
refreshBorder();

function aircraftLabel(ac) {
  const parts = [ac.type || "tip necunoscut"];
  if (ac.altitude_ft != null) parts.push(ac.altitude_ft === "ground" ? "la sol" : ac.altitude_ft + " ft");
  if (ac.speed_kt != null) parts.push(Math.round(ac.speed_kt) + " kt");
  if (ac.track != null) parts.push("direcție " + Math.round(ac.track) + "°");
  parts.push("văzut " + time.format(new Date(ac.last_seen)));
  return parts.join(" · ");
}

function renderAircraft() {
  if (!aircraftData) return;
  const {aircraft, feed} = aircraftData;
  el("aircraft-list").replaceChildren(...(aircraft.length ? aircraft.map((ac) => {
    const item = node("li");
    item.append(node("strong", ac.callsign || ac.registration || ac.hex), node("span", aircraftLabel(ac)));
    return item;
  }) : [node("li", feed.state === "ok" ? "Nicio aeronavă militară cu ADS-B public în zonă acum." : "Stare necunoscută.")]));
  const health = feed.name ? borderHealth(feed) : node("span", "Se verifică sursa ADS-B.");
  if (staticMode && aircraftData.updated) health.prepend(node("strong", "Poziții din instantaneul de la " + time.format(new Date(aircraftData.updated)) + ", nu în timp real · "));
  el("aircraft-health").replaceChildren(health);
  if (!map || !aircraftLayer) return;
  aircraftLayer.clearLayers();
  for (const ac of aircraft) {
    const popup = node("div", "", "map-popup");
    popup.append(node("strong", (ac.callsign || ac.hex) + (ac.registration ? " · " + ac.registration : "")),
      node("p", aircraftLabel(ac)), node("small", "Sursă: " + ac.source + " (ADS-B public)"));
    L.marker([ac.lat, ac.lon], {
      icon: L.divIcon({className: "aircraft-marker",
        html: `<span style="transform:rotate(${ac.track || 0}deg)">✈</span>`, iconSize: [22, 22], iconAnchor: [11, 11]}),
      title: ac.callsign || ac.hex,
    }).bindPopup(popup).addTo(aircraftLayer);
  }
}

async function refreshAircraft() {
  try {
    aircraftData = await fetchSnapshot("aircraft");
  } catch {
    aircraftData = {aircraft: [], feed: {name: "ADS-B", state: "unavailable", error: "Conexiune întreruptă."}};
  }
  renderAircraft();
  window.setTimeout(refreshAircraft, staticMode ? snapshotPoll : 30000);
}
