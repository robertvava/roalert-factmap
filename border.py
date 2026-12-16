import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from fusion import NAMES
from sources import LOCAL, UTC, clean_url, dates, normalize, request, website

FEED = "https://ubilling.net.ua/aerialalerts/"
KYIV = ZoneInfo("Europe/Kyiv")
FRESH_FOR = timedelta(minutes=3)
CIVIL_REFRESH = 60
HISTORY_REFRESH = 300
HISTORY_WINDOW = timedelta(days=30)
PUBLICATION_DELAY = timedelta(hours=24)
OBLASTS = {
    "UA-51": "Одеська область",
    "UA-77": "Чернівецька область",
    "UA-21": "Закарпатська область",
    "UA-26": "Івано-Франківська область",
    "UA-05": "Вінницька область",
}
ROOT = Path(__file__).parent / "public"
INCIDENT = re.compile(r"\b(?:dron\w*|fara pilot|spatiul aerian|resturi|fragmente)\b")
CLOSED = re.compile(
    r"\b(?:cazut\w*|recuperat\w*|aterizat\w*|detonat\w*|explodat\w*"
    r"|prabusit\w*|inlaturat\w*)\b"
)
EXCLUDE = re.compile(
    r"\b(?:posibil\w*|presupus\w*|daca|in curs|nu (?:a|au|s-a|s-au)|vor fi|ar fi|simular\w*"
    r"|exercitiu|antrenament)\b"
)


@dataclass(frozen=True)
class PressSource:
    name: str
    urls: tuple[str, ...]
    link_pattern: str
    body: str
    day: str
    country: str


PRESS = (
    PressSource("MApN România", ("https://www.mapn.ro/cpresa/index.php",), r"/cpresa/(\d+)_",
                ".row_comunicate p", ".row_comunicate .date-type", "RO"),
    PressSource("Ministerul Apărării · Republica Moldova",
                ("https://army.md/rss.xml", "https://www.army.md/ro/comunicate-de-presa", "https://army.md/"),
                r"/ro/comunicate-de-presa/([^/]+)", ".field--name-body p", ".post-date", "MD"),
)


def parse_feed(raw, observed):
    data = json.loads(raw)
    updated = datetime.fromisoformat(data["cachedat"]).replace(tzinfo=KYIV).astimezone(UTC)
    if not -timedelta(minutes=1) <= observed - updated <= FRESH_FOR:
        raise ValueError("Marcajul orar al fluxului nu este recent")
    states = data["states"]
    alerts = {}
    for code, name in OBLASTS.items():
        value = states.get(name)
        if not isinstance(value, dict) or type(value.get("alertnow")) is not bool:
            continue
        active = value["alertnow"]
        started = None
        if active:
            try:
                stamp = datetime.fromisoformat(value["changed"]).replace(tzinfo=KYIV).astimezone(UTC)
                if stamp <= updated:
                    started = stamp.isoformat()
            except (KeyError, TypeError, ValueError):
                pass
        alerts[code] = {"active": active, "type": "Alertă aeriană civilă" if active else None, "started": started}
    if not alerts:
        raise ValueError("Fluxul nu conține stări pentru regiunile urmărite")
    return updated, alerts


def request_feed(url):
    req = Request(url, headers={"User-Agent": "RO-ALERT FactMap/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=7) as response:
        return response.read(100_000), response.geturl()


def official_page(url):
    raw, final = request(url)
    if website(url) != website(final):
        raise ValueError("Redirecționare către alt domeniu")
    return BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser"), final


def press_links(source):
    failures = []
    for url in source.urls:
        try:
            if urlsplit(url).path.endswith(".xml"):
                raw, final = request(url)
                if website(url) != website(final):
                    raise ValueError("Redirecționare către alt domeniu")
                root = ElementTree.fromstring(raw)
                hrefs = [item.findtext("link", "") for item in root.findall("./channel/item")]
            else:
                doc, final = official_page(url)
                hrefs = [anchor["href"] for anchor in doc.select("a[href]")]
            links = {}
            for href in hrefs:
                link = clean_url(final, href)
                if website(link) != website(url):
                    continue
                parts = urlsplit(link)
                if match := re.match(source.link_pattern, parts.path):
                    safe = urlunsplit(parts._replace(path=quote(parts.path, safe="/%")))
                    links.setdefault(match[1], safe)
            if links:
                return list(links.values())[:20]
            failures.append("Nu s-au putut citi legăturile din index")
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            failures.append(str(exc))
    raise ValueError("; ".join(failures))


def report_date(doc, source):
    for node in doc.select(source.day):
        for fmt in ("%d.%m.%Y", "%d %b %Y"):
            try:
                return datetime.strptime(node.get_text(" ", strip=True), fmt).date()
            except ValueError:
                continue
    stamp = dates(doc)
    return stamp.astimezone(LOCAL).date() if stamp else None


def report_places(paragraphs, places, country):
    found = {}
    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?;])\s+|\n+", paragraph)
        for raw in sentences:
            sentence = normalize(raw)
            if not INCIDENT.search(sentence) or not CLOSED.search(sentence) or EXCLUDE.search(sentence):
                continue
            for spot in places:
                code, name = spot["properties"]["code"], spot["properties"]["name"]
                if not code or not code.startswith(country + "-"):
                    continue
                if country == "RO":
                    name = NAMES.get(code, name)
                prefix = r"\bjudet(?:ul|ului)?\s+" if country == "RO" else r"\braion(?:ul|ului)?\s+"
                if re.search(prefix + re.escape(normalize(name)) + r"\b", sentence):
                    lng, lat = spot["geometry"]["coordinates"]
                    found[code] = {"name": name, "point": [lat, lng]}
    return list(found.values())


def read_report(source, url, now, places):
    doc, _ = official_page(url)
    paragraphs = [p.get_text(" ", strip=True) for p in doc.select(source.body)]
    if not paragraphs:
        raise ValueError("Textul comunicatului nu este accesibil")
    day = report_date(doc, source)
    if not day:
        raise ValueError("Data publicării lipsește")
    end_of_day = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=LOCAL)
    if now - end_of_day < PUBLICATION_DELAY or now - end_of_day > HISTORY_WINDOW:
        return None
    markers = report_places(paragraphs, places, source.country)
    if markers:
        return {
            "source": source.name, "url": url, "day": day.isoformat(), "observed": now.isoformat(),
            "title": "Comunicat oficial despre un incident aerian încheiat",
            "title_en": "Official statement on a concluded airspace incident", "markers": markers,
        }
    return None


def collect_reports(source, now, places):
    links = press_links(source)
    rows, errors = [], []
    for url in links:
        try:
            if row := read_report(source, url, now, places):
                rows.append(row)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    if len(errors) == len(links):
        raise ValueError(errors[0])
    return rows, errors


class BorderDashboard:
    def __init__(self):
        self.alerts = (None, {}, {})
        self.history = ([], [])
        self.report_cache = {}
        self.retry_after = None

    def refresh_alerts(self):
        now = datetime.now(UTC)
        if self.retry_after and now < self.retry_after:
            return
        updated, alerts, _ = self.alerts
        try:
            raw, final = request_feed(FEED)
            if website(final) != website(FEED):
                raise ValueError("Redirecționare către alt domeniu")
            updated, alerts = parse_feed(raw, datetime.now(UTC))
            state, error = ("ok" if len(alerts) == len(OBLASTS) else "partial"), None
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            state, error = "unavailable", str(exc)[:140]
            if isinstance(exc, HTTPError) and exc.code == 429:
                retry = exc.headers.get("Retry-After", "")
                self.retry_after = now + timedelta(seconds=int(retry) if retry.isdigit() else 120)
        self.alerts = updated, alerts, {
            "name": "uBilling · alerte civile", "url": FEED, "state": state,
            "error": error, "checked": now.isoformat(), "updated": updated.isoformat() if updated else None,
        }

    def refresh_history(self):
        now = datetime.now(UTC)
        places = json.loads((ROOT / "border-centers.geojson").read_text())["features"]
        with ThreadPoolExecutor(max_workers=len(PRESS)) as pool:
            work = {source: pool.submit(collect_reports, source, now, places) for source in PRESS}
            health, reports = [], []
            for source, task in work.items():
                try:
                    rows, errors = task.result()
                    old, _ = self.report_cache.get(source.name, ([], None))
                    archived = {item["url"]: item for item in (*old, *rows)}
                    rows = [item for item in archived.values()
                            if now - datetime.fromisoformat(item["day"]).replace(tzinfo=LOCAL) <= HISTORY_WINDOW]
                    self.report_cache[source.name] = rows, now
                    state, error = ("partial", f"{len(errors)} pagini inaccesibile: {errors[0]}"[:140]) if errors else ("ok", None)
                except (OSError, ValueError) as exc:
                    state, error = ("cached" if source.name in self.report_cache else "unavailable"), str(exc)[:140]
                rows, last = self.report_cache.get(source.name, ([], None))
                if last and now - last <= timedelta(hours=24):
                    reports.extend(rows)
                health.append({
                    "name": source.name, "url": source.urls[0], "state": state, "error": error,
                    "checked": now.isoformat(), "updated": last.isoformat() if last else None,
                })
            self.history = sorted(reports, key=lambda item: item["day"], reverse=True), health

    def snapshot(self):
        updated, alerts, feed = self.alerts
        reports, sources = self.history
        if updated and datetime.now(UTC) - updated > FRESH_FOR and feed["state"] in ("ok", "partial"):
            feed = {**feed, "state": "unavailable", "error": "Datele au expirat", "error_code": "expired"}
        if feed.get("state") not in ("ok", "partial"):
            alerts = {}
        return {
            "alerts": {code: alerts.get(code) for code in OBLASTS},
            "feed": feed, "reports": reports, "sources": sources,
        }
