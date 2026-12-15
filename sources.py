import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

LOCAL = ZoneInfo("Europe/Bucharest")
UTC = timezone.utc


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    role: str = "media"
    index: str = ""
    content: str = ""


SOURCES = (
    Source("Digi24", "https://www.digi24.ro/rss", content=".data-app-meta-article p"),
    Source("HotNews", "https://hotnews.ro/feed"),
    Source("G4Media", "https://www.g4media.ro/feed"),
    Source("AGERPRES", "https://agerpres.ro/", index=r"/\w+/\d{4}/\d{2}/\d{2}/", content=".article .pt-3 p"),
    Source("Mediafax", "https://www.mediafax.ro/feed"),
    Source("Adevărul", "https://adevarul.ro/rss/index"),
    Source("Libertatea", "https://www.libertatea.ro/feed"),
    Source("Euronews România", "https://www.euronews.ro/", index=r"/articole/", content="article p, main p"),
    Source("Antena 3 CNN", "https://www.antena3.ro/rss"),
    Source("Realitatea", "https://www.realitatea.net/access/share/feeds/rss/homepage.xml"),
    Source("Recorder", "https://recorder.ro/feed/"),
    Source("IGSU", "https://igsu.ro/comunicate-de-presa", "official", r"/comunicate-de-presa/"),
    Source("DSU", "https://www.dsu.mai.gov.ro/", "official", r"/(?:articole|stiri|comunicate)/"),
    Source("MAI", "https://www.mai.gov.ro/category/comunicate-de-presa/feed/", "official"),
    Source("MApN", "https://www.mapn.ro/cpresa/index.php", "official", r"/cpresa/\d+_", ".row_comunicate p"),
    Source("Guvernul României", "https://gov.ro/ro/stiri", "official", r"/ro/stiri/"),
    Source("RO-ALERT", "https://ro-alert.ro/", "official", r"/(?:mesaje|stiri|comunicate)/"),
    Source("Factual.ro", "https://www.factual.ro/feed/", "factcheck"),
    Source("Veridica", "https://www.veridica.ro/dezinformare", "factcheck", r"/(?:dezinformare|fake-news)/"),
    Source("AFP Verificat", "https://verificat.afp.com/", "factcheck", r"/doc\."),
)

BORDER_OFFICIAL = (
    ("Ucraina", "Ukraine Alarm · harta publică a alertelor civile", "https://map.ukrainealarm.com/"),
    ("Republica Moldova", "IGSU Republica Moldova · informări pentru populație", "https://igsu.gov.md/"),
)
OFFICIAL_PROFILES = {
    "ministeruldeinterne": "MAI",
    "mapn.ro": "MApN",
    "igsu.situatiideurgenta": "IGSU",
    "departamenturgente": "DSU",
}


@dataclass(frozen=True)
class Article:
    source: str
    role: str
    title: str
    url: str
    published: datetime | None
    day: date
    observed: datetime
    text: tuple[str, ...]
    official_links: tuple[str, ...] = ()


def normalize(value):
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", value.lower()).strip()


ALERT = re.compile(r"\bro[\s-]*alert\b|\b(?:alarma|alerta) aeriana\b")
RUMOR = re.compile(r"\b(?:incendiu|casa|gospodarie)\b")
AIR = re.compile(r"\b(?:aerian\w*|dron\w*|balon\w*|radar|tinta)\b")


def relevant(value):
    value = normalize(value)
    return bool(ALERT.search(value) or (AIR.search(value) and RUMOR.search(value)))


def website(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def clean_url(base, href):
    parsed = urlsplit(urljoin(base, href))
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return ""
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def request(url):
    req = Request(url, headers={
        "User-Agent": "Mozilla/5.0" if website(url) == "agerpres.ro" else (
            "Mozilla/5.0 (compatible; RO-Alert FactMap/1.0; public source reader)"
        ),
        "Accept-Language": "ro,en;q=0.8",
    })
    with urlopen(req, timeout=7) as response:
        return response.read(4_000_000), response.geturl()


def parse_date(value):
    if not value:
        return None
    value = value.strip()
    for parser in (
        lambda x: datetime.fromisoformat(x.replace("Z", "+00:00")),
        parsedate_to_datetime,
        lambda x: datetime.strptime(x, "%d.%m.%Y %H:%M"),
    ):
        try:
            result = parser(value)
            return result.replace(tzinfo=result.tzinfo or LOCAL).astimezone(UTC)
        except (ValueError, TypeError):
            continue
    return None


def meta(doc, *names):
    for name in names:
        item = doc.find("meta", attrs={"property": name}) or doc.find("meta", attrs={"name": name})
        if item and item.get("content"):
            return item["content"]
    return ""


def dates(doc):
    published = parse_date(meta(doc, "article:published_time", "publish-date", "datePublished"))
    if published:
        return published
    for entry in doc.select('script[type="application/ld+json"]'):
        try:
            root = json.loads(entry.get_text())
        except ValueError:
            continue
        nodes = root if isinstance(root, list) else [root]
        for node in nodes:
            if isinstance(node, dict):
                graph = node.get("@graph")
                for item in [node, *(graph if isinstance(graph, list) else [])]:
                    if isinstance(item, dict) and isinstance(item.get("datePublished"), str):
                        if published := parse_date(item["datePublished"]):
                            return published
    item = doc.select_one("time[datetime]")
    return parse_date(item["datetime"]) if item else None


def official_profile(url):
    parsed = urlsplit(url)
    match = re.fullmatch(r"/([^/]+)/posts/[^/]+/?", parsed.path)
    if website(url) == "facebook.com" and match:
        return OFFICIAL_PROFILES.get(match[1].lower())
    return None


def read_article(source, url, fallback_title, fallback_date, fallback_text, observed):
    links = ()
    title, published, body = fallback_title, fallback_date, fallback_text
    try:
        raw, final = request(url)
        if website(final) != website(url):
            raise ValueError("Different publisher")
        doc = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
        title = meta(doc, "og:title") or title
        published = dates(doc) or published
        selected = doc.select(source.content or "article p, main p, .entry-content p, .article-content p")
        paragraphs = tuple(p.get_text(" ", strip=True) for p in selected[:80] if p.get_text(" ", strip=True))
        body = paragraphs or body
        if not body:
            body = (meta(doc, "og:description", "description"),)
        links = tuple(dict.fromkeys(
            link for a in doc.select("a[href]")
            if official_profile(link := clean_url(url, a["href"]))
        ))
    except (OSError, ValueError):
        pass
    day = published.astimezone(LOCAL).date() if published else None
    if not day and (match := re.search(r"/(\d{4})/(\d{2})/(\d{2})/", urlsplit(url).path)):
        try:
            day = date(*map(int, match.groups()))
        except ValueError:
            pass
    if not day or not relevant(" ".join((title, *body))):
        return None
    return Article(source.name, source.role, title, url, published, day, observed, body, links)


def entries(source, raw, final):
    if not source.index:
        root = ElementTree.fromstring(raw)
        if root.tag.lower() != "rss":
            raise ValueError("Răspunsul nu este un flux RSS")
        for item in root.findall("./channel/item")[:80]:
            link = item.findtext("link", "")
            title = item.findtext("title", "")
            description = item.findtext("description", "")
            if relevant(f"{title} {description}"):
                yield link, title, parse_date(item.findtext("pubDate")), (
                    BeautifulSoup(description, "html.parser").get_text(" ", strip=True),
                )
        return
    doc = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
    seen = set()
    for a in doc.select("a[href]"):
        link = clean_url(final, a["href"])
        if website(link) != website(source.url) or not re.match(source.index, urlsplit(link).path):
            continue
        if link in seen:
            continue
        title = a.get_text(" ", strip=True)
        if not title or not (relevant(title) or source.name == "MApN"):
            continue
        seen.add(link)
        yield link, title, None, ()


def collect(source, observed):
    raw, final = request(source.url)
    if website(final) != website(source.url):
        raise ValueError("Pagina a redirecționat către un alt domeniu")
    articles = []
    for href, title, published, body in list(entries(source, raw, final))[:10]:
        url = clean_url(final, href)
        if website(url) != website(source.url):
            continue
        if published and (observed - published > timedelta(hours=36) or published - observed > timedelta(minutes=5)):
            continue
        item = read_article(source, url, title, published, body, observed)
        if item:
            articles.append(item)
    return articles


def read_official_post(link, citing, observed):
    official = official_profile(link)
    if not official:
        return None
    raw, final = request(link)
    if official_profile(final) != official:
        return None
    doc = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
    statement = meta(doc, "og:description")
    if not relevant(statement):
        return None
    published = dates(doc)
    day = published.astimezone(LOCAL).date() if published else citing.day
    return Article(official, "official", official, link, published, day, observed, (statement,))
