"use strict";

const el = (id) => document.getElementById(id);
const formatters = Object.fromEntries(Object.entries({ro: "ro-RO", en: "en-GB"}).map(([lang, locale]) => [
  lang, {
    short: new Intl.DateTimeFormat(locale, {
      timeZone: "Europe/Bucharest", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
    }),
    long: new Intl.DateTimeFormat(locale, {
      timeZone: "Europe/Bucharest", dateStyle: "medium", timeStyle: "short",
    }),
  },
]));
const formatTime = (value, style = "short") => formatters[language][style].format(new Date(value));
const staticMode = document.body.dataset.mode === "static";
const snapshotPoll = 60_000;
const staleAfter = 20 * 60_000;
let dashboard, map, polygon, area, markers, counties, trackLayer;
let borderData, oblasts, oblastLayer, reportLayer, aircraftData, aircraftLayer;
let dashboardFailed = false;
let borderFailed = false;
const mapLabels = new Map();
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

function sourceError(row) {
  if (row.error_code) return t(row.error_code);
  const code = /\bHTTP (?:Error )?(\d{3})\b/.exec(row.error)?.[1];
  return code ? t("httpError", {code}) : t("sourceError");
}

function badge(status) {
  return node("span", t(status), "badge " + status);
}

function stamp(item) {
  return item.published ? t("published", {date: formatTime(item.published)})
    : t("observed", {date: formatTime(item.observed)});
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
    headline.append(badge(row.status), node("strong", localized(row, "text")));
    item.append(headline, node("p", localized(row, "reason")));
    const citations = node("ul");
    for (const evidence of row.evidence) {
      const li = node("li");
      li.append(sourceLink(placeName(evidence.source), evidence.url), node("span",
        " · " + t(evidence.position) + " · " + (evidence.role === "official" ? t("official") + " · " : "") + stamp(evidence)));
      citations.append(li);
    }
    item.append(citations);
    return item;
  });
  const articleNodes = articles.map((item) => {
    const article = node("article", "", "record");
    const heading = node("div", "", "article-head");
    heading.append(badge(item.status), sourceLink(localized(item, "title"), item.url));
    article.append(heading, node("p", placeName(item.source) + " · " + stamp(item), "fine"));
    if (!item.checks.length) {
      article.append(node("p", t("noCheck"), "fine"));
    } else {
      const checks = node("ul");
      for (const check of item.checks) {
        const row = byId.get(check.id);
        const line = node("li");
        line.append(claimLink(row, localized(row, "text")), node("span", " · " + t(check.position) + " · " + t(check.status)));
        checks.append(line);
      }
      article.append(checks);
    }
    return article;
  });
  el("claims").replaceChildren(...(claimNodes.length ? claimNodes : [node("p", t("noClaims"), "fine")]));
  el("articles").replaceChildren(...(articleNodes.length ? articleNodes : [node("p", t("noArticles"), "fine")]));
  el("article-count").textContent = articles.length + " / " + dashboard.articles.length;
}

function render() {
  const byId = new Map(dashboard.claims.map((row) => [row.id, row]));
  const facts = dashboard.narrative.map((row) => {
    const card = node("div", "", "fact");
    card.append(node("p", localized(row, "text")));
    const links = node("div", "", "chips");
    for (const id of row.claim_ids) {
      const claim = byId.get(id);
      links.append(claimLink(claim, claim.kind.startsWith("debris-")
        ? localized(claim, "text") : placeName(claim.name)));
    }
    card.append(links);
    return card;
  });
  if (dashboard.event_note) {
    const note = dashboard.event_note;
    const card = node("div", "", "fact");
    card.append(node("p", localized(note, "text")), sourceLink(note.source, note.url));
    facts.unshift(card);
  }
  el("narrative").replaceChildren(...(facts.length ? facts : [node("p", dashboard.updated
    ? t("noSummary")
    : t("collectingReports"), "fine")]));
  el("event-day").textContent = dashboard.day || t("unknownDay");
  if (dashboard.event) el("event-day").textContent = localized(dashboard.event, "title");
  el("border").replaceChildren(...dashboard.border.map((row) => {
    const li = node("li");
    li.append(sourceLink(placeName(row.name), row.url), node("small",
      (row.accessible ? t("pageReachable") : t("pageUnavailable")) + " · " + formatTime(row.checked)));
    return li;
  }));
  el("health").replaceChildren(...dashboard.health.map((row) => {
    const card = node("div", "", "health");
    const state = t(row.state);
    const name = placeName(row.name) + (row.archive ? " · " + t("archiveSearch") : "");
    card.append(sourceLink(name, row.url), node("span", state, "health-state " + row.state),
      node("small", t("results", {count: row.items, date: formatTime(row.checked)})));
    if (row.last_success && row.state !== "ok") {
      card.append(node("small", t("lastSuccess", {date: formatTime(row.last_success)})));
    }
    if (row.error) card.append(node("small", sourceError(row)));
    return card;
  }));
  renderRecords();
  renderDebris(byId);
  renderTimelines();
  renderMap();
}

function debrisDetails(find, byId) {
  const details = node("div");
  details.append(node("strong", find.name + " · " + find.county));
  for (const id of find.claim_ids) {
    const claim = byId.get(id);
    const row = node("p", "", "fine");
    row.append(badge(claim.status), " ", claimLink(claim, localized(claim, "text")));
    details.append(row);
  }
  return details;
}

function renderDebris(byId) {
  const finds = dashboard.debris_finds || [];
  el("debris-panel").hidden = el("debris-legend").hidden = !finds.length;
  el("debris-list").replaceChildren(...finds.map((find) => {
    const li = node("li");
    li.append(debrisDetails(find, byId));
    return li;
  }));
}

function layerVisibility() {
  el("border-live").hidden = !el("zones").checked;
  if (!map) return;
  for (const [box, layer] of [["pins", markers], ["tracks", trackLayer], ["zones", area], ["zones", oblastLayer], ["zones", reportLayer], ["planes", aircraftLayer]]) {
    if (!layer) continue;
    if (el(box).checked) layer.addTo(map);
    else map.removeLayer(layer);
  }
}

function trackDescription(waypoint) {
  const kind = {alert: "trackAlert", downed: "trackDowned", radarLoss: "trackRadarLoss"}[waypoint.kind];
  const county = counties?.features.find((feature) => feature.properties.code === waypoint.county);
  const place = localized(waypoint, "place") || county?.properties.name || waypoint.county;
  return [formatTime(waypoint.time), place, t(kind)].join(" · ");
}

function renderTimelines() {
  const tracks = dashboard.trajectories || [];
  el("event-tracks").hidden = !tracks.length;
  el("track-timelines").replaceChildren(...tracks.map((track) => {
    const section = node("section");
    const title = node("h4", t("balloonTrack", {number: track.object}), "track-title track-" + track.object);
    const list = node("ol", "", "track-list");
    list.append(...track.waypoints.map((waypoint) => {
      const li = node("li");
      li.append(node(waypoint.last ? "strong" : "span", trackDescription(waypoint)));
      return li;
    }));
    const source = node("p", "", "fine");
    source.append(sourceLink(track.source, track.url), " · " + t(track.role));
    section.append(title, list, source);
    return section;
  }));
}

function renderTracks() {
  trackLayer.clearLayers();
  for (const track of dashboard.trajectories || []) {
    const color = track.object === 1 ? "#175082" : "#743d80";
    const points = [];
    const stops = new Map();
    track.waypoints.forEach((waypoint, index) => {
      const county = counties.features.find((feature) => feature.properties.code === waypoint.county);
      const point = county?.properties.point;
      if (!point) return;
      if (!stops.has(waypoint.county)) stops.set(waypoint.county, {point, entries: []});
      stops.get(waypoint.county).entries.push({waypoint, index});
      const simultaneous = track.waypoints.filter((entry) => entry.time === waypoint.time).length > 1;
      if (!simultaneous) points.push(point);
    });
    L.polyline(points, {color, weight: 3, opacity: .85, dashArray: "6 6", interactive: false}).addTo(trackLayer);
    for (const {point, entries} of stops.values()) {
      const popup = node("div", "", "map-popup");
      popup.append(node("strong", t("balloonTrack", {number: track.object})));
      for (const {waypoint, index} of entries) popup.append(node("p", (index + 1) + ". " + trackDescription(waypoint)));
      popup.append(sourceLink(track.source, track.url), " · " + t(track.role));
      const last = entries.some(({waypoint}) => waypoint.last);
      const label = entries.map(({index}) => index + 1).join("/");
      const className = "track-marker track-" + track.object + (last ? " track-last" : "");
      L.marker(point, {
        icon: L.divIcon({className, html: label, iconSize: [30, 22], iconAnchor: [-12, 24]}),
        title: trackDescription(entries.at(-1).waypoint), zIndexOffset: 100,
      }).bindPopup(popup).addTo(trackLayer);
    }
  }
}

function oblastLabel(alert) {
  if (!alert) return t("unknown");
  if (!alert.active) return t("noActiveAlert");
  const start = alert.started ? t("alertStart", {date: formatTime(alert.started)}) : t("noAlertStart");
  return t("airRaid") + " · " + start;
}

function borderHealth(row) {
  const state = t(row.state);
  const content = node("span");
  content.append(sourceLink(placeName(row.name), row.url), node("span", " · " + state));
  if (row.updated) content.append(node("span", " · " + t("dataFrom", {date: formatTime(row.updated)})));
  if (row.checked) content.append(node("small", t("checked", {date: formatTime(row.checked)})));
  if (row.error || row.error_code) content.append(node("small", sourceError(row)));
  return content;
}

function renderBorder() {
  if (!borderData) {
    if (borderFailed) el("feed-health").textContent = t("cannotCheckAlerts");
    return;
  }
  const {alerts, feed, reports, sources} = borderData;
  el("oblast-status").replaceChildren(...Object.entries(oblastNames).map(([code, name]) => {
    const item = node("li");
    const alert = alerts[code];
    const dot = node("span", "●", "oblast-dot " + (alert ? alert.active ? "active" : "inactive" : ""));
    dot.setAttribute("aria-hidden", "true");
    item.append(dot, node("strong", placeName(name)), node("span", oblastLabel(alert)));
    return item;
  }));
  el("feed-health").replaceChildren(...(feed.name ? [borderHealth(feed)] : [node("span", t("checkingAlerts"))]));
  el("report-count").textContent = "(" + reports.length + ")";
  el("border-reports").replaceChildren(...(reports.length ? reports.map((report) => {
    const item = node("li");
    item.append(sourceLink(placeName(report.source), report.url), node("span", " · " + report.day + " · " +
      report.markers.map((spot) => spot.name).join(", ")));
    return item;
  }) : [node("li", sources.length ? t("noReports") : t("checkingArchives"))]));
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
      popup.append(node("strong", placeName(feature.properties.name)), node("p", oblastLabel(alert)));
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
    popup.append(node("strong", spot.name + " · " + t("closedIncidents")));
    for (const item of entries) {
      const line = node("p");
      line.append(sourceLink(localized(item, "title"), item.url), node("small", placeName(item.source) + " · " + item.day));
      popup.append(line);
    }
    L.marker(spot.point, {
      icon: L.divIcon({className: "marker history-marker", html: "i", iconSize: [23, 23], iconAnchor: [11, 11]}),
      title: t("reports") + " · " + spot.name,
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
      popup.append(node("p", row ? localized(row, "reason") : t("noAlertEvidence")));
      if (row) popup.append(claimLink(row, t("seeEvidence")));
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
    popup.append(node("strong", spot.label + " · " + (items.length === 1 ? t("oneSource") : t("manySources", {count: items.length}))));
    for (const item of items) {
      const line = node("p");
      line.append(sourceLink(placeName(item.source) + " — " + localized(item, "title"), item.url), node("small", stamp(item)));
      popup.append(line);
    }
    L.marker(spot.point, {
      icon: L.divIcon({className: "marker", html: String(items.length), iconSize: [26, 26], iconAnchor: [13, 13]}),
      title: spot.label, alt: t("articlesFor", {place: spot.label}),
    }).bindPopup(popup).addTo(markers);
  }
  const byId = new Map(dashboard.claims.map((row) => [row.id, row]));
  for (const find of dashboard.debris_finds || []) {
    L.marker(find.point, {
      icon: L.divIcon({html: '<div class="debris-marker"></div>',
        className: "", iconSize: [16, 16]}),
      title: t("debrisPin") + " · " + find.name, zIndexOffset: 200,
    }).bindPopup(debrisDetails(find, byId)).addTo(markers);
  }
  renderTracks();
}

async function geo(path) {
  const response = await fetch("./assets/" + path);
  if (!response.ok) throw new Error("Map geometry unavailable");
  return response.json();
}

function mapLabel(key) {
  return L.divIcon({className: "map-label", html: t(key), iconSize: [96, 14], iconAnchor: [48, 7]});
}

function translateMapControls() {
  for (const [selector, key] of [[".leaflet-control-zoom-in", "zoomIn"], [".leaflet-control-zoom-out", "zoomOut"],
    [".leaflet-popup-close-button", "closePopup"]]) {
    const control = el("map").querySelector(selector);
    if (control) {
      control.title = t(key);
      control.setAttribute("aria-label", t(key));
    }
  }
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
    translateMapControls();
    map.on("popupopen", translateMapControls);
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
    for (const [key, point] of [
      ["ukraine", [48.72, 25.70]], ["moldova", [47.10, 29.29]], ["hungary", [46.77, 20.62]],
      ["bulgaria", [43.30, 25.04]], ["serbia", [44.02, 21.96]], ["blackSea", [44.44, 30.24]],
    ]) {
      mapLabels.set(key, L.marker(point, {
        icon: mapLabel(key),
        interactive: false, keyboard: false, zIndexOffset: -1000,
      }).addTo(map));
    }
    area = L.geoJSON(border, {
      interactive: false, style: {color: "#268d91", weight: 1.1, dashArray: "6 5", fillOpacity: 0.12},
    });
    markers = L.layerGroup();
    trackLayer = L.layerGroup();
    reportLayer = L.layerGroup();
    aircraftLayer = L.layerGroup();
    layerVisibility();
    renderBorderMap();
    renderAircraft();
    if (dashboard) renderTimelines();
    renderMap();
  } catch {
    const message = el("map-empty") || node("span", "", "map-error");
    message.dataset.i18n = message.id === "map-empty" ? "mapUnavailable" : "mapError";
    message.textContent = t(message.dataset.i18n);
    if (!message.parentNode) el("map").prepend(message);
  }
}

async function fetchSnapshot(name) {
  const path = staticMode ? "./data/" + name + ".json" : "/api/" + name;
  const response = await fetch(path, {cache: "no-store"});
  if (!response.ok) throw new Error("Snapshot unavailable");
  return response.json();
}

function availableBorder(data) {
  if (!staticMode || !["ok", "partial"].includes(data.feed.state)) return data;
  if (data.valid_until && Date.now() < Date.parse(data.valid_until)) return data;
  return {
    ...data, alerts: {},
    feed: {...data.feed, state: "unavailable", error_code: "expired"},
  };
}

async function refreshBorder() {
  try {
    const data = availableBorder(await fetchSnapshot("border"));
    borderFailed = false;
    if (JSON.stringify(data) !== JSON.stringify(borderData)) {
      borderData = data;
      renderBorder();
    }
  } catch {
    borderFailed = true;
    if (borderData) {
      borderData = {
        ...borderData, alerts: {},
        feed: {...borderData.feed, state: "unavailable", error_code: "alertConnection"},
      };
    }
    renderBorder();
  } finally {
    window.setTimeout(refreshBorder, staticMode ? snapshotPoll : 30000);
  }
}

function renderTimestamp(failed = false) {
  const stamp = el("refreshed");
  const updated = dashboard?.updated ? new Date(dashboard.updated) : null;
  const stale = updated && Date.now() - updated.getTime() > staleAfter;
  if (!updated) {
    stamp.textContent = failed ? t("lostConnection") : t("collectingData");
  } else {
    const label = staticMode ? t("snapshotAt") : t("updated");
    stamp.textContent = label + " " + formatTime(updated, "long") + " (RO)" +
      (stale ? " · " + t("stale") : "") + (failed ? " · " + t("connectionLower") : "");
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
    dashboardFailed = false;
    renderTimestamp();
    tick = data.updated ? 30000 : 5000;
  } catch {
    dashboardFailed = true;
    renderTimestamp(true);
  } finally {
    window.setTimeout(refresh, staticMode ? snapshotPoll : tick);
  }
}

translateDocument();
renderTimestamp();
el("language").addEventListener("change", (event) => {
  selectLanguage(event.target.value);
  for (const [key, label] of mapLabels) label.setIcon(mapLabel(key));
  translateMapControls();
  if (dashboard) render();
  renderTimestamp(dashboardFailed);
  renderBorder();
  renderAircraft();
});
el("filter").addEventListener("change", renderRecords);
el("pins").addEventListener("change", layerVisibility);
el("tracks").addEventListener("change", layerVisibility);
el("zones").addEventListener("change", layerVisibility);
el("planes").addEventListener("change", layerVisibility);
refreshAircraft();
startMap();
refresh();
refreshBorder();

function aircraftLabel(ac) {
  const parts = [ac.type || t("unknownType")];
  if (ac.altitude_ft != null) parts.push(ac.altitude_ft === "ground" ? t("onGround") : ac.altitude_ft + " ft");
  if (ac.speed_kt != null) parts.push(Math.round(ac.speed_kt) + " kt");
  if (ac.track != null) parts.push(t("headingLabel", {degrees: Math.round(ac.track)}));
  parts.push(t("lastSeen", {date: formatTime(ac.last_seen)}));
  return parts.join(" · ");
}

function renderAircraft() {
  if (!aircraftData) return;
  const {aircraft, feed} = aircraftData;
  el("aircraft-list").replaceChildren(...(aircraft.length ? aircraft.map((ac) => {
    const item = node("li");
    item.append(node("strong", ac.callsign || ac.registration || ac.hex), node("span", aircraftLabel(ac)));
    return item;
  }) : [node("li", feed.state === "ok" ? t("noAircraft") : t("unknown"))]));
  const health = feed.name ? borderHealth(feed) : node("span", t("checkingAdsb"));
  if (staticMode && aircraftData.updated) health.prepend(node("strong", t("positionSnapshot", {date: formatTime(aircraftData.updated)}) + " · "));
  el("aircraft-health").replaceChildren(health);
  if (!map || !aircraftLayer) return;
  aircraftLayer.clearLayers();
  for (const ac of aircraft) {
    const popup = node("div", "", "map-popup");
    popup.append(node("strong", (ac.callsign || ac.hex) + (ac.registration ? " · " + ac.registration : "")),
      node("p", aircraftLabel(ac)), node("small", t("adsbSource", {source: ac.source})));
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
    aircraftData = {aircraft: [], feed: {name: "ADS-B", state: "unavailable", error_code: "connectionError"}};
  }
  renderAircraft();
  window.setTimeout(refreshAircraft, staticMode ? snapshotPoll : 30000);
}
