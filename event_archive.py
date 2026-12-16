import json
import os
import re
from datetime import date, datetime, time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit

from sources import LOCAL, normalize_multilingual, request, website

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "data" / "archive.json"
DEFAULT_EVENT = ROOT / "events" / "2026-12-15-baloane.json"


class Event:
    def __init__(self, path):
        config = json.loads(path.read_text(encoding="utf-8"))
        self.id = path.stem
        self.start = datetime.fromisoformat(config["start"])
        self.end = datetime.fromisoformat(config["end"])
        self.day = self.start.astimezone(LOCAL).date()
        self.keywords = tuple(map(normalize_multilingual, config["keywords"]))
        self.debris_keywords = tuple(map(normalize_multilingual, config.get("debris_keywords", [])))
        self.debris_area = tuple(map(normalize_multilingual, config.get("debris_area", [])))
        self.pages = config.get("archive_pages", [])
        self.articles = config.get("archive_articles", [])
        self.trajectories = config.get("trajectories", [])
        self.note = config.get("note")
        self.metadata = {"id": self.id, **{key: config[key] for key in ("title", "title_en", "start", "end")}}

    def includes(self, day, published):
        if published is not None:
            return self.start <= published < self.end
        return datetime.combine(day, time.min, LOCAL) < self.end and day >= self.day

    def matches(self, text):
        text = normalize_multilingual(text)
        return (any(word in text for word in self.keywords)
                or (any(place in text for place in self.debris_area)
                    and any(word in text for word in self.debris_keywords)))

    def accepts(self, item):
        return (self.includes(item.day, item.published)
                and self.matches(" ".join((item.title, *item.text, article_slug(item.url)))))

    def matches_record(self, row):
        return (self.id in row.get("events", [])
                and self.includes(date.fromisoformat(row["day"]),
                                  datetime.fromisoformat(row["published"]) if row["published"] else None))


def read_snapshot(source):
    if not source:
        return {}
    try:
        raw = request(str(source))[0] if str(source).startswith("https://") else Path(source).read_bytes()
        return json.loads(raw)
    except (OSError, ValueError) as exc:
        print(f"Archive seed unavailable: {exc}")
        return {}


def seed_records(snapshot, event):
    if "archive" in snapshot:
        return snapshot["archive"]
    by_url = {}
    for claim in snapshot.get("claims", []):
        for entry in claim["evidence"]:
            by_url.setdefault(entry["url"], []).append({
                "key": claim["id"].split(":", 1), "stance": entry["position"], "attributed": False,
            })
    return [
        {**{key: value for key, value in row.items() if key not in ("status", "checks")},
         "events": [event.id], "evidence": by_url.get(row["url"], []), "legacy": True}
        for row in snapshot.get("articles", [])
        if event.includes(date.fromisoformat(row["day"]),
                          datetime.fromisoformat(row["published"]) if row["published"] else None)
        and (event.matches(row["title"] + " " + article_slug(row["url"])) or row["url"] in by_url)
    ]


def article_slug(url):
    return unquote(urlsplit(url).path).replace("-", " ")


def article_key(url):
    if website(url) == "mapn.ro" and (match := re.match(r"/cpresa/\d+(?=_)", urlsplit(url).path)):
        return "mapn.ro" + match[0]
    return url


class Archive:
    def __init__(self, path, seed, event):
        self.path = path
        self.rows = {article_key(row["url"]): row for row in seed_records(read_snapshot(seed), event)}
        if path and path.exists():
            self.rows.update({article_key(row["url"]): row for row in json.loads(path.read_text(encoding="utf-8"))})

    def needs_article(self, url):
        row = self.rows.get(article_key(url))
        return not row or row.get("legacy", False)

    def merge(self, rows):
        for row in rows:
            key = article_key(row["url"])
            previous = self.rows.get(key, {})
            events = sorted(set(row["events"]) | set(previous.get("events", [])))
            self.rows[key] = {**row, "events": events}

    def save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as file:
            json.dump(list(self.rows.values()), file, ensure_ascii=False)
        os.replace(file.name, self.path)
