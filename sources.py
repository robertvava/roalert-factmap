import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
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
    date_selector: str = ""
    regional: bool = False
    lead_meta: bool = False


SOURCES = (
    Source("Digi24", "https://www.digi24.ro/rss", content=".data-app-meta-article p"),
    Source("HotNews", "https://hotnews.ro/feed"),
    Source("G4Media", "https://www.g4media.ro/feed"),
    Source("AGERPRES", "https://agerpres.ro/", index=r"/\w+/\d{4}/\d{2}/\d{2}/", content=".article .pt-3 p"),
    Source("Mediafax", "https://www.mediafax.ro/feed"),
    Source("Adevărul", "https://adevarul.ro/rss/index"),
    Source("Libertatea", "https://www.libertatea.ro/feed"),
    Source("Actual Mehedinți", "https://www.actualmehedinti.ro/", index=r"/(?:eveniment|focus)/[^/]+/$",
           content=".entry-content p"),
    Source("Aktual24", "https://www.aktual24.ro/", index=r"/[^/]+/$", content=".single__text p",
           lead_meta=True),
    Source("Gândul", "https://www.gandul.ro/", index=r"/actualitate/[^/]+-\d+$",
           content=".mg-x-auto > p"),
    Source("Euronews România", "https://www.euronews.ro/", index=r"/articole/", content="article p, main p"),
    Source("Antena 3 CNN", "https://www.antena3.ro/rss"),
    Source("Realitatea", "https://www.realitatea.net/access/share/feeds/rss/homepage.xml"),
    Source("Recorder", "https://recorder.ro/feed/"),
    Source("IGSU", "https://igsu.ro/comunicate-de-presa", "official", r"/comunicate-de-presa/"),
    Source("ISU Mehedinți", "https://isumh.igsu.ro/comunicate-de-presa", "official", r"/comunicate-de-presa/"),
    Source("IPJ Mehedinți", "https://mh.politiaromana.ro/ro/stiri-si-media/stiri", "official",
           r"/ro/stiri-si-media/stiri/"),
    Source("Ministerul Public", "https://www.mpublic.ro/ro/justitie/comunicate", "official", r"/ro/content/"),
    Source("DSU", "https://www.dsu.mai.gov.ro/", "official", r"/(?:articole|stiri|comunicate)/"),
    Source("MAI", "https://www.mai.gov.ro/category/comunicate-de-presa/feed/", "official"),
    Source("MApN", "https://www.mapn.ro/cpresa/index.php", "official", r"/cpresa/\d+_", ".row_comunicate p",
           ".row_comunicate [itemprop=datePublished]"),
    Source("Guvernul României", "https://gov.ro/ro/stiri", "official", r"/ro/stiri/"),
    Source("RO-ALERT", "https://ro-alert.ro/", "official", r"/(?:mesaje|stiri|comunicate)/"),
    Source("Factual.ro", "https://www.factual.ro/feed/", "factcheck"),
    Source("Veridica", "https://www.veridica.ro/dezinformare", "factcheck", r"/(?:dezinformare|fake-news)/"),
    Source("AFP Verificat", "https://verificat.afp.com/", "factcheck", r"/doc\."),
    Source("BTA", "https://www.bta.bg/bg/news", index=r"/bg/news/(?:[^/]+/)*\d+", regional=True),
    Source("Novinite", "https://www.novinite.com/", index=r"/articles/\d+", regional=True),
    Source("bTV", "https://btvnovinite.bg/", index=r"/(?:bulgaria|svetut)/.+\.html$", regional=True),
    Source("NOVA", "https://nova.bg/news", index=r"/news/view/\d{4}/\d{2}/\d{2}/\d+/",
           content=".article-body p", regional=True),
    Source("Mediapool", "https://www.mediapool.bg/rss", regional=True),
    Source("Dnevnik", "https://www.dnevnik.bg/rss/", regional=True),
    Source("БНТ", "https://bntnews.bg/", index=r"/news/.+\d+news\.html$",
           content=".text-container p", date_selector="time.news-time", regional=True),
    Source("Ministerul Apărării · Bulgaria", "https://www.mod.bg/news", "official", r"/news\d+$",
           ".offset-md-1 > p", regional=True),
    Source("MVR · Bulgaria", "https://www.mvr.bg/press/" + quote("актуална-информация/актуална-информация/новини"),
           "official", r"/press/.+/новини/\d+$", ".page-content p", ".page-content__header small", regional=True),
    Source("Guvernul Bulgariei", "https://www.gov.bg/bg/prestsentar/novini", "official",
           r"/bg/prestsentar/novini/[^/]+", ".view > p", ".view h1 + p", regional=True),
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


def normalize_multilingual(value):
    value = re.sub(r"[a-z][\u0300-\u036f]+", lambda m: m[0][0], unicodedata.normalize("NFD", value.casefold()))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip()


ALERT = re.compile(r"\bro[\s-]*alert\b|\b(?:alarma|alerta) aeriana\b")
RUMOR = re.compile(r"\b(?:incendiu|casa|gospodarie)\b")
AIR = re.compile(r"\b(?:aerian\w*|dron\w*|balon\w*|radar|tinta)\b")
AIR_OBJECT = re.compile(
    r"\b(?:dron\w*|balon\w*|balloons?|ufo|tint[ae](?:\s+aerian\w*)?|obiect\w*\s+(?:aerian\w*|neidentificat\w*)"
    r"|unidentified (?:flying |aerial )?objects?|дрон\w*|безпилот\w*|балон\w*|нло|неидентифициран\w* (?:летящ\w* )?обект\w*)\b"
)
AIRSPACE = re.compile(r"\b(?:airspace|spati\w* aerian\w*|въздушно(?:то)? пространство)\b")
DEBRIS = re.compile(r"\b(?:restur\w*|fragment\w*|epav\w*|debris|wreckage|отломки\w*|останки\w*|фрагмент\w*)\b")
DEBRIS_OBJECT = re.compile(r"\b(?:rachet\w*|rocket\w*|missil\w*|ракет\w*|metalic\w*|metal\w*)\b")
INCIDENT_REGION = re.compile(
    r"\b(?:romani\w*|romanesc\w*|romanesti|bulgari\w*|bulgar\w*|serbi\w*|serbesc|"
    r"румън\w*|българ\w*|сърб\w*|danube|dunare\w*|дунав\w*)\b"
)


def relevant(value, regional=False):
    text = normalize_multilingual(value)
    if DEBRIS.search(text) and (AIR_OBJECT.search(text) or DEBRIS_OBJECT.search(text)):
        return True
    if ALERT.search(text) or re.search(r"\b(?:romanian (?:air )?alert|румънск\w* (?:въздушна )?тревога)\b", text):
        return True
    if AIR_OBJECT.search(text) and (AIRSPACE.search(text) or (regional and INCIDENT_REGION.search(text))):
        return True
    return not regional and bool(AIR.search(text) and RUMOR.search(text))


def website(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def clean_url(base, href):
    parsed = urlsplit(urljoin(base, href))
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return ""
    return urlunsplit((parsed.scheme, parsed.netloc, quote(parsed.path, safe="/%:@!$&'()*+,;=-._~"), "", ""))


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
        lambda x: datetime.strptime(x, "%d/%m/%Y %H:%M"),
        lambda x: datetime.strptime(x, "%H:%M, %d.%m.%Y"),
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


def calendar_day(value):
    if match := re.fullmatch(r"(\d{1,2}) (\S+) (\d{4})", value.casefold()):
        months = "януари февруари март април май юни юли август септември октомври ноември декември".split()
        if match[2] in months:
            value = f"{match[1]}.{months.index(match[2]) + 1}.{match[3]}"
    try:
        return datetime.strptime(value, "%d.%m.%Y").date()
    except ValueError:
        return None


def official_profile(url):
    parsed = urlsplit(url)
    match = re.fullmatch(r"/([^/]+)/posts/[^/]+/?", parsed.path)
    if website(url) == "facebook.com" and match:
        return OFFICIAL_PROFILES.get(match[1].lower())
    return None


def read_article(source, url, fallback_title, fallback_date, fallback_text, observed):
    links = ()
    title, published, body = fallback_title, fallback_date, fallback_text
    displayed_day = None
    try:
        raw, final = request(url)
        if website(final) != website(url):
            raise ValueError("Different publisher")
        doc = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
        heading = doc.select_one(".row_comunicate [itemprop=name]") if source.name == "MApN" else None
        if not heading and not title:
            heading = doc.find("h1")
        title = meta(doc, "og:title") or (heading.get_text(" ", strip=True) if heading else title)
        published = dates(doc) or published
        if source.date_selector and (stamp := doc.select_one(source.date_selector)):
            value = stamp.get_text(" ", strip=True)
            published = published or parse_date(value)
            displayed_day = calendar_day(value)
        selected = doc.select(source.content or "article p, main p, .entry-content p, .article-content p")
        paragraphs = tuple(p.get_text(" ", strip=True) for p in selected[:80] if p.get_text(" ", strip=True))
        body = paragraphs or body
        if source.lead_meta and (lead := meta(doc, "og:description")):
            body = (lead, *body)
        if not body:
            body = (meta(doc, "og:description", "description"),)
        links = tuple(dict.fromkeys(
            link for a in doc.select("a[href]")
            if official_profile(link := clean_url(url, a["href"]))
        ))
    except (OSError, ValueError):
        pass
    day = published.astimezone(LOCAL).date() if published else displayed_day
    if not day and (match := re.search(r"/(\d{4})/(\d{2})/(\d{2})/", urlsplit(url).path)):
        try:
            day = date(*map(int, match.groups()))
        except ValueError:
            pass
    if not day or not relevant(" ".join((title, *body)), source.regional):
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
            if relevant(f"{title} {description}", source.regional):
                yield link, title, parse_date(item.findtext("pubDate")), (
                    BeautifulSoup(description, "html.parser").get_text(" ", strip=True),
                )
        return
    doc = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
    if website(source.url) == "mod.bg":
        for card in doc.select("#newsContainer [onclick]"):
            match = re.fullmatch(r"location\.href='(/news\d+)'", card["onclick"])
            title = card.select_one(".card-title")
            stamp = card.select_one(".card-body > p")
            if match and title and stamp and relevant(text := title.get_text(" ", strip=True), source.regional):
                yield match[1], text, parse_date(stamp.get_text(" ", strip=True)), ()
        return
    seen = set()
    for a in doc.select("a[href]"):
        link = clean_url(final, a["href"])
        if website(link) != website(source.url) or not re.match(source.index, unquote(urlsplit(link).path)):
            continue
        key = urlsplit(link).path.split("_", 1)[0] if source.name == "MApN" else link
        if key in seen:
            continue
        title = a.get_text(" ", strip=True)
        if not title or not (relevant(title, source.regional) or source.name == "MApN"):
            continue
        seen.add(key)
        yield link, title, None, ()


def collect(source, observed, event=None):
    raw, final = request(source.url)
    if website(final) != website(source.url):
        raise ValueError("Pagina a redirecționat către un alt domeniu")
    articles = []
    for href, title, published, body in list(entries(source, raw, final))[:10]:
        url = clean_url(final, href)
        if website(url) != website(source.url):
            continue
        if published and (published - observed > timedelta(minutes=5) or
                          (event and not event.includes(published.astimezone(LOCAL).date(), published)) or
                          (not event and observed - published > timedelta(hours=36))):
            continue
        item = read_article(source, url, title, published, body, observed)
        if item:
            articles.append(item)
    return articles


def collect_archive(source, page, event, observed, limit=10):
    raw, final = request(page["url"])
    if website(final) != website(source.url):
        raise ValueError("Pagina a redirecționat către un alt domeniu")
    doc = BeautifulSoup(raw.decode("utf-8", "replace"), "html.parser")
    links = {}
    for anchor in doc.select("a[href]"):
        href = clean_url(final, anchor["href"])
        title = anchor.get_text(" ", strip=True)
        if (website(href) == website(source.url)
                and re.match(page.get("path", source.index), unquote(urlsplit(href).path))
                and (relevant(title, source.regional) or event.matches(title) or source.name == "MApN")):
            links.setdefault(href, title)
    for url in list(links)[:limit]:
        if (item := read_article(source, url, links[url], None, (), observed)) and event.accepts(item):
            yield item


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
