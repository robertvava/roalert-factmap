"""Build a civil-information snapshot for GitHub Pages."""

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from aircraft import AircraftDashboard
from app import configured_dashboard
from border import FRESH_FOR, BorderDashboard

ROOT = Path(__file__).resolve().parent
PUBLISHED_SEED = "https://robertvava.github.io/roalert-factmap/data/dashboard.json"


def build(output, seed=None):
    previous = output / "data" / "dashboard.json"
    dashboard = configured_dashboard(seed or (previous if previous.exists() else PUBLISHED_SEED))
    border = BorderDashboard()
    aircraft = AircraftDashboard()
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(refresh) for refresh in (
            dashboard.refresh, border.refresh_alerts, border.refresh_history, aircraft.refresh,
        )]
        for job in jobs:
            job.result()

    border_snapshot = border.snapshot()
    updated = border_snapshot["feed"].get("updated")
    border_snapshot["valid_until"] = (
        (datetime.fromisoformat(updated) + FRESH_FOR).isoformat() if updated else None
    )

    public = ROOT / "public"
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(public, output / "assets", ignore=shutil.ignore_patterns("index.html"), dirs_exist_ok=True)
    index = BeautifulSoup((public / "index.html").read_text(encoding="utf-8"), "html.parser")
    index.body["data-mode"] = "static"
    for item in index.select("[data-api-only]"):
        item.decompose()
    for item in index.select("[data-static-only]"):
        del item["hidden"]
    (output / "index.html").write_text(str(index), encoding="utf-8")
    (output / ".nojekyll").touch()
    data = output / "data"
    data.mkdir(exist_ok=True)
    dashboard_snapshot = {**dashboard.snapshot, "archive": list(dashboard.archive.rows.values())}
    for name, snapshot in (("dashboard", dashboard_snapshot), ("border", border_snapshot), ("aircraft", aircraft.snapshot())):
        (data / f"{name}.json").write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    print(f"Built {output}: {len(dashboard.snapshot['articles'])} articles, "
          f"{len(border_snapshot['reports'])} historical notices; "
          f"civil status source: {border_snapshot['feed'].get('state', 'pending')}")


if __name__ == "__main__":
    build(ROOT / "dist", os.environ.get("ROALERT_ARCHIVE_SEED"))
