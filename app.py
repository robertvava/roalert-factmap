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
from fusion import assemble, extract
from sources import BORDER_OFFICIAL, LOCAL, SOURCES, UTC, collect, read_official_post, request

ROOT = Path(__file__).parent / "public"
INTERVAL = max(60, int(os.environ.get("ROALERT_REFRESH_SECONDS", "180")))


class Dashboard:
    def __init__(self):
        self.cache = {}
        self.posts = {}
        self.snapshot = {
            **assemble([], None), "updated": None, "refresh_seconds": INTERVAL,
            "health": [], "border": [],
        }

    def refresh(self):
        now = datetime.now(UTC)
        with ThreadPoolExecutor(max_workers=14) as pool:
            sources = {source: pool.submit(collect, source, now) for source in SOURCES}
            border = {name: pool.submit(request, url) for _, name, url in BORDER_OFFICIAL}
            health, safety = [], []
            for source, task in sources.items():
                try:
                    articles = task.result()
                    self.cache[source.name] = now, articles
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

            today = now.astimezone(LOCAL).date()
            articles = {
                item.url: item for last, items in self.cache.values()
                for item in items
                if now - last < timedelta(hours=1) and today - timedelta(days=1) <= item.day <= today
                and (not item.published or item.published <= now + timedelta(minutes=5))
            }
            linked = {url: item for item in articles.values() for url in item.official_links}
            self.posts = {url: post for url, post in self.posts.items() if url in linked}
            tasks = {
                url: pool.submit(read_official_post, url, item, now) for url, item in list(linked.items())[:12]
            }
            for url, task in tasks.items():
                try:
                    if post := task.result():
                        self.posts[url] = post
                except Exception:
                    continue
            articles.update({url: post for url, post in self.posts.items() if now - post.observed < timedelta(hours=1)})

        days = {
            item.day for item in articles.values()
            if any(ev.key[0] == "alert" and ev.stance == "support" for ev in extract(item)[0])
        }
        self.snapshot = {
            **assemble(articles.values(), max(days, default=max((item.day for item in articles.values()), default=None))),
            "updated": now.isoformat(), "refresh_seconds": INTERVAL, "health": health, "border": safety,
        }


dashboard = Dashboard()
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
