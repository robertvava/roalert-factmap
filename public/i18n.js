"use strict";

const messages = {
  pageTitle: ["RO-ALERT FactMap · Monitor de informare publică","RO-ALERT FactMap · Public information monitor"],
  home: ["RO-ALERT FactMap, pagina principală","RO-ALERT FactMap, home"],
  navigation: ["Navigare","Navigation"],
  mapNav: ["Hartă","Map"],
  checksNav: ["Verificări","Fact checks"],
  sourcesNav: ["Surse","Sources"],
  language: ["Limba","Language"],
  eyebrow: ["OBSERVATOR DE INFORMARE PUBLICĂ","PUBLIC INFORMATION MONITOR"],
  heading: ["Alerte și fapte verificate","Alerts and verified facts"],
  intro: ["Comparăm relatările din România și Bulgaria cu informările autorităților și arătăm unde au fost raportate mesaje RO-ALERT.","We compare reporting from Romania and Bulgaria with official statements and show where RO-ALERT messages were reported."],
  warning: ["Nu este un canal oficial de avertizare. Respectați mesajele primite pe telefon și indicațiile autorităților.","This is not an official warning channel. Follow alerts sent to your phone and instructions from the authorities."],
  geography: ["01 / GEOGRAFIE","01 / GEOGRAPHY"],
  alertMap: ["Harta alertelor","Alert map"],
  articles: ["Articole","Articles"],
  zone: ["Zonă de frontieră · 100 km","Border zone · 100 km"],
  planes: ["Aeronave militare (ADS-B)","Military aircraft (ADS-B)"],
  mapAria: ["Hartă a județelor și a alertelor","Map of counties and alerts"],
  mapLoading: ["Se încarcă harta…","Loading map…"],
  alertConfirmed: ["Alertă confirmată","Confirmed alert"],
  reportedDisputed: ["Raportată / contestată","Reported / disputed"],
  locality: ["Localitate / punct reprezentativ al județului sau al regiunii","Town / representative county or regional point"],
  mapExplanation: ["Colorarea unui județ nu indică aria exactă sau starea actuală a avertizării.","County shading does not show the exact area or current status of a warning."],
  summaryEyebrow: ["02 / SINTEZĂ","02 / SUMMARY"],
  whatWeKnow: ["Ce știm","What we know"],
  eventTracks: ["Cronologia incidentului", "Incident timeline"],
  debrisFinds: ["Descoperiri de fragmente", "Debris finds"],
  debrisPin: ["Locul raportat al descoperirii · reper de localitate", "Reported find · locality marker"],
  trackExplanation: ["Liniile leagă zone raportate, nu poziții radar sau trasee exacte. Marcajele sunt la nivel de județ.", "Lines connect reported regions, not radar positions or exact flight paths. Markers are at county level."],
  balloonTrack: ["Balonul {number}", "Balloon {number}"],
  trackAlert: ["Mesaj RO-ALERT", "RO-ALERT issued"],
  trackDowned: ["Ultima poziție raportată: doborât", "Last reported position: brought down"],
  trackRadarLoss: ["Ultima poziție raportată: contact radar pierdut", "Last reported position: radar contact lost"],
  collectingReports: ["Se colectează primele relatări.","Collecting initial reports."],
  borderInfo: ["Informare civilă la frontieră","Civilian border information"],
  borderExplanation: ["Banda de 100 km este orientativă. Alertele civile sunt afișate la nivel de regiune.","The 100 km buffer is approximate. Civilian alerts are shown by region."],
  aircraftExplanation: ["Aeronavele militare apar doar dacă își transmit public poziția prin ADS-B; dronele și majoritatea aeronavelor militare nu o transmit.","Military aircraft appear only if they publicly broadcast their position via ADS-B; drones and most military aircraft do not."],
  staticExplanation: ["Datele sunt publicate periodic, nu în timp real.","Data is published periodically, not in real time."],
  civilAlerts: ["Alerte aeriene civile · Ucraina","Civilian air raid alerts · Ukraine"],
  collectingAlerts: ["Se colectează stările alertelor.","Collecting alert status."],
  aircraftHeading: ["Aeronave militare · România, Bulgaria și zona de 100 km · ADS-B public","Military aircraft · Romania, Bulgaria and the 100 km zone · Public ADS-B"],
  collectingAircraft: ["Se colectează pozițiile.","Collecting positions."],
  closedReports: ["Comunicate oficiale · incidente încheiate","Official statements · concluded incidents"],
  archiveExplanation: ["Arhivă pe 30 de zile, cu întârziere de cel puțin 24 de ore de la data publicării. Punctele sunt aproximative, la nivel de județ sau raion.","30-day archive with a delay of at least 24 hours from the publication date. Pins are approximate and represent a county or district."],
  civilChannels: ["Canale oficiale de informare civilă","Official civilian information channels"],
  evidenceEyebrow: ["03 / DOVEZI","03 / EVIDENCE"],
  checksHeading: ["Verificări și articole","Fact checks and articles"],
  verdict: ["Verdict","Verdict"],
  all: ["Toate","All"],
  confirmed: ["Confirmat","Confirmed"],
  disputed: ["Contestat","Disputed"],
  contradicted: ["Contrazis oficial","Officially contradicted"],
  unverified: ["Neverificat","Unverified"],
  verdictExplanation: ["Verdictele automate se referă doar la afirmațiile listate, nu la întregul articol. Absența unei confirmări nu este o dezmințire.","Automated verdicts apply only to the claims listed, not to the entire article. Lack of confirmation is not a denial."],
  reviewed: ["Articole analizate","Articles reviewed"],
  monitorEyebrow: ["04 / MONITORIZARE","04 / MONITORING"],
  sourceHealth: ["Starea surselor","Source status"],
  sourceExplanation: ["„Accesibilă” nu înseamnă că sursa publică informații despre incident. Dacă accesul eșuează, afișăm ultima colectare disponibilă.","“Reachable” does not mean a source has published information about the incident. If collection fails, we show the most recent available results."],
  officialChannel: ["Canal oficial RO-ALERT","Official RO-ALERT channel"],
  support: ["Susține","Supports"],
  deny: ["Dezminte","Denies"],
  mention: ["Menționează","Mentions"],
  published: ["Publicat: {date}","Published: {date}"],
  observed: ["Consultat: {date}","Checked: {date}"],
  official: ["Oficial","Official"],
  noCheck: ["Nu am identificat o afirmație verificabilă de tipul urmărit.","We did not identify a verifiable claim of the kind monitored."],
  noClaims: ["Nicio afirmație în această selecție.","No claims match this filter."],
  noArticles: ["Niciun articol în această selecție.","No articles match this filter."],
  noSummary: ["Nu sunt încă suficiente dovezi pentru o sinteză confirmată.","There is not yet enough evidence for a verified summary."],
  unknownDay: ["Dată neconfirmată","Date not confirmed"],
  pageReachable: ["Pagină accesibilă","Page reachable"],
  pageUnavailable: ["Pagină indisponibilă la colectare","Page unavailable at collection time"],
  ok: ["Accesibilă","Reachable"],
  partial: ["Date parțiale","Partial data"],
  cached: ["Date din cache","Cached data"],
  unavailable: ["Indisponibilă","Unavailable"],
  pending: ["În așteptare","Pending"],
  results: ["{count} rezultate · verificat {date}","{count} results · checked {date}"],
  archiveSearch: ["arhivă", "archive"],
  lastSuccess: ["Ultimul succes: {date}","Last successful check: {date}"],
  checked: ["Verificat {date}","Checked {date}"],
  dataFrom: ["date din {date}","data from {date}"],
  sourceError: ["Colectarea a întâmpinat o eroare.","Collection encountered an error."],
  httpError: ["Cererea a eșuat (HTTP {code}).","Request failed (HTTP {code})."],
  expired: ["Datele au expirat; consultați canalele oficiale.","Data has expired; consult official channels."],
  alertConnection: ["Conexiune întreruptă; starea alertelor este necunoscută.","Connection lost; alert status is unknown."],
  connectionError: ["Conexiune întreruptă.","Connection lost."],
  unknown: ["Stare necunoscută","Status unknown"],
  noActiveAlert: ["Nicio alertă activă în flux","No active alert in the feed"],
  airRaid: ["Alertă aeriană civilă","Civilian air raid alert"],
  alertStart: ["început raportat {date}","reported start {date}"],
  noAlertStart: ["oră de început indisponibilă","start time unavailable"],
  checkingAlerts: ["Se verifică sursa alertelor.","Checking the alert feed."],
  cannotCheckAlerts: ["Nu se poate verifica starea alertelor.","Unable to check alert status."],
  noReports: ["Niciun comunicat eligibil disponibil.","No eligible statements available."],
  checkingArchives: ["Se verifică arhivele oficiale.","Checking the official archives."],
  closedIncidents: ["incidente încheiate","concluded incidents"],
  reports: ["Comunicate","Statements"],
  noAlertEvidence: ["Nu avem dovezi de transmitere pentru această dată.","We have no evidence that an alert was issued on this date."],
  seeEvidence: ["Verifică dovezile","See the evidence"],
  oneSource: ["1 sursă","1 source"],
  manySources: ["{count} surse","{count} sources"],
  articlesFor: ["Articole pentru {place}","Articles for {place}"],
  mapUnavailable: ["Harta este momentan indisponibilă; verificările rămân accesibile.","The map is currently unavailable; fact checks are still accessible."],
  mapError: ["Harta este momentan indisponibilă.","The map is currently unavailable."],
  zoomIn: ["Mărește","Zoom in"],
  zoomOut: ["Micșorează","Zoom out"],
  closePopup: ["Închide fereastra","Close popup"],
  ukraine: ["UCRAINA","UKRAINE"],
  moldova: ["R. MOLDOVA","MOLDOVA"],
  hungary: ["UNGARIA","HUNGARY"],
  bulgaria: ["BULGARIA","BULGARIA"],
  serbia: ["SERBIA","SERBIA"],
  blackSea: ["MAREA NEAGRĂ","BLACK SEA"],
  lostConnection: ["Conexiune întreruptă","Connection lost"],
  collectingData: ["Se colectează datele","Collecting data"],
  snapshotAt: ["Instantaneu colectat","Snapshot collected"],
  updated: ["Actualizat","Updated"],
  stale: ["date vechi","stale data"],
  connectionLower: ["conexiune întreruptă","connection lost"],
  unknownType: ["tip necunoscut","unknown type"],
  onGround: ["la sol","on ground"],
  headingLabel: ["direcție {degrees}°","heading {degrees}°"],
  lastSeen: ["văzut {date}","seen {date}"],
  noAircraft: ["Nicio aeronavă militară cu ADS-B public în zonă acum.","No military aircraft broadcasting public ADS-B in the area now."],
  checkingAdsb: ["Se verifică sursa ADS-B.","Checking the ADS-B source."],
  positionSnapshot: ["Poziții din instantaneul de la {date}, nu în timp real","Positions from the {date} snapshot, not in real time"],
  adsbSource: ["Sursă: {source} (ADS-B public)","Source: {source} (public ADS-B)"],
};

const englishNames = new Map([
  ["România","Romania"],
  ["Cernăuți","Chernivtsi"],
  ["Transcarpatia","Zakarpattia"],
  ["Vinița","Vinnytsia"],
  ["Guvernul României","Government of Romania"],
  ["Ministerul Apărării · Bulgaria","Ministry of Defence · Bulgaria"],
  ["Guvernul Bulgariei","Government of Bulgaria"],
  ["MApN România","MApN Romania"],
  ["Ministerul Apărării · Republica Moldova","Ministry of Defence · Republic of Moldova"],
  ["Ukraine Alarm · harta publică a alertelor civile","Ukraine Alarm · public civilian alert map"],
  ["IGSU Republica Moldova · informări pentru populație","IGSU Republic of Moldova · public advisories"],
  ["uBilling · alerte civile","uBilling · civilian alerts"],
]);

const languageKey = "roalert-language";
const supportedLanguage = (value) => ["ro", "en"].includes(value);
let language = initialLanguage();

function initialLanguage() {
  const query = new URLSearchParams(window.location.search).get("lang");
  if (supportedLanguage(query)) return query;
  try {
    const stored = window.localStorage.getItem(languageKey);
    if (supportedLanguage(stored)) return stored;
  } catch {}
  return navigator.language.toLowerCase().split("-")[0] === "en" ? "en" : "ro";
}

function t(key, values = {}) {
  return (messages[key]?.[language === "en" ? 1 : 0] ?? key)
    .replace(/\{(\w+)\}/g, (_, name) => values[name]);
}

function localized(row, field) {
  return (language === "en" && row[field + "_en"]) || row[field];
}

function placeName(name) {
  return language === "en" ? englishNames.get(name) ?? name : name;
}

function translateDocument() {
  document.documentElement.lang = language;
  document.querySelectorAll("[data-i18n]").forEach((item) => {
    item.textContent = t(item.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-label]").forEach((item) => {
    item.setAttribute("aria-label", t(item.dataset.i18nLabel));
  });
  document.getElementById("language").value = language;
}

function selectLanguage(value) {
  if (!supportedLanguage(value)) return;
  language = value;
  try {
    window.localStorage.setItem(languageKey, language);
  } catch {}
  const url = new URL(window.location.href);
  url.searchParams.set("lang", language);
  window.history.replaceState(null, "", url);
  translateDocument();
}
