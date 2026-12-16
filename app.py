import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from aircraft import REFRESH as AIRCRAFT_REFRESH, AircraftDashboard
from border import CIVIL_REFRESH, HISTORY_REFRESH, BorderDashboard
from event_archive import ARCHIVE, DEFAULT_EVENT, Archive, Event
from fusion import assemble_records, prepare
from sources import BORDER_OFFICIAL, SOURCES, UTC, collect, collect_archive, read_article, read_official_post, request

ROOT = Path(__file__).parent / "public"
INTERVAL = max(60, int(os.environ.get("ROALERT_REFRESH_SECONDS", "180")))


class Dashboard:
    def __init__(self, archive_path=None, seed=None, event_path=DEFAULT_EVENT, backfill=False):
        self.event = Event(event_path)
        self.archive = Archive(archive_path, seed, self.event)
        self.backfill = backfill
        self.archive_health = []
        self.cache = {}
        self.snapshot = self.payload(None, [], [])

    def payload(self, updated, health, border):
        facts = assemble_records((row for row in self.archive.rows.values() if self.event.matches_record(row)),
                                 self.event.day, (self.event.note or {}).get("supersedes", []))
        return {
            **facts,
            "event": self.event.metadata, "trajectories": self.event.trajectories, "event_note": self.event.note,
            "updated": updated, "refresh_seconds": INTERVAL, "health": health, "border": border,
        }

    def historical_items(self, pool, now):
        sources = {source.name: source for source in SOURCES}
        pages = {pool.submit(lambda source, page: list(collect_archive(source, page, self.event, now)),
                             sources[page["source"]], page): page for page in self.event.pages}
        articles = [
            pool.submit(read_article, sources[row["source"]], row["url"], "", None, (), now)
            for row in self.event.articles if self.archive.needs_article(row["url"])
        ]
        items, health = [], []
        for task, page in pages.items():
            checked = now.isoformat()
            try:
                found = task.result()
                items.extend(found)
                health.append({"name": page["source"], "url": page["url"], "state": "ok",
                               "archive": True, "checked": checked, "items": len(found)})
            except (OSError, ValueError) as exc:
                health.append({"name": page["source"], "url": page["url"], "state": "unavailable",
                               "archive": True, "checked": checked, "items": 0, "error": str(exc)[:140]})
        for task in articles:
            try:
                if (item := task.result()) and self.event.accepts(item):
                    items.append(item)
            except (OSError, ValueError):
                continue
        return items, health

    def refresh(self):
        now = datetime.now(UTC)
        with ThreadPoolExecutor(max_workers=14) as pool:
            sources = {source: pool.submit(collect, source, now, self.event) for source in SOURCES}
            border = {name: pool.submit(request, url) for _, name, url in BORDER_OFFICIAL}
            health, safety, collected = [], [], []
            for source, task in sources.items():
                try:
                    articles = task.result()
                    self.cache[source.name] = now, articles
                    collected.extend(articles)
                    state, error = "ok", None
                except Exception as exc:
                    state, error = "cached" if source.name in self.cache else "unavailable", str(exc)[:140]
                last, articles = self.cache.get(source.name, (None, []))
                health.append({
                    "name": source.name, "url": source.url, "role": source.role, "state": state,
                    "error": error, "checked": now.isoformat(), "last_success": last.isoformat() if last else None,
                    "items": len(articles),
                })
            for region, name, url in BORDER_OFFICIAL:
                try:
                    border[name].result()
                    accessible = True
                except Exception:
                    accessible = False
                safety.append(dict(region=region, name=name, url=url, accessible=accessible, checked=now.isoformat()))

            if self.backfill:
                historical, status = self.historical_items(pool, now)
                collected.extend(historical)
                self.archive_health = status
                self.backfill = False
            health.extend(self.archive_health)
            articles = {item.url: item for item in collected
                        if not item.published or item.published <= now + timedelta(minutes=5)}
            linked = {url: item for item in articles.values() for url in item.official_links
                      if self.archive.needs_article(url)}
            tasks = {
                url: pool.submit(read_official_post, url, item, now) for url, item in list(linked.items())[:12]
            }
            for url, task in tasks.items():
                try:
                    if post := task.result():
                        articles[url] = post
                except Exception:
                    continue
        self.archive.merge({**prepare(item), "events": [self.event.id] if self.event.accepts(item) else []}
                           for item in articles.values())
        self.archive.save()
        self.snapshot = self.payload(now.isoformat(), health, safety)


def configured_dashboard(seed=None, backfill=True):
    return Dashboard(Path(os.environ.get("ROALERT_ARCHIVE_PATH", ARCHIVE)), seed,
                     Path(os.environ.get("ROALERT_EVENT", DEFAULT_EVENT)), backfill=backfill)


dashboard = configured_dashboard(os.environ.get("ROALERT_ARCHIVE_SEED"))
border_dashboard = BorderDashboard()
aircraft_dashboard = AircraftDashboard()


async def periodic(refresh, interval):
    while True:
        await asyncio.to_thread(refresh)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app):
    workers = (
        asyncio.create_task(periodic(dashboard.refresh, INTERVAL)),
        asyncio.create_task(periodic(border_dashboard.refresh_alerts, CIVIL_REFRESH)),
        asyncio.create_task(periodic(border_dashboard.refresh_history, HISTORY_REFRESH)),
        asyncio.create_task(periodic(aircraft_dashboard.refresh, AIRCRAFT_REFRESH)),
    )
    try:
        yield
    finally:
        for worker in workers:
            worker.cancel()
        for worker in workers:
            with suppress(asyncio.CancelledError):
                await worker


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/assets", StaticFiles(directory=ROOT), name="assets")


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


@app.get("/api/dashboard")
def snapshot():
    return JSONResponse(dashboard.snapshot, headers={"Cache-Control": "no-store"})


@app.get("/api/border")
def border_snapshot():
    return JSONResponse(border_dashboard.snapshot(), headers={"Cache-Control": "no-store"})


@app.get("/api/aircraft")
def aircraft_snapshot():
    return JSONResponse(aircraft_dashboard.snapshot(), headers={"Cache-Control": "no-store"})
