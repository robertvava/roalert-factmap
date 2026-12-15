import json
from datetime import datetime, timedelta
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.ops import unary_union
from shapely.prepared import prep

from sources import UTC, request

FEEDS = (
    ("adsb.lol", "https://api.adsb.lol/v2/mil"),
    ("airplanes.live", "https://api.airplanes.live/v2/mil"),
)
REFRESH = 45
STALE_POSITION = 120
PUBLIC = Path(__file__).parent / "public"
COUNTRIES = {"Romania", "Bulgaria"}


def load_zone():
    features = json.loads((PUBLIC / "border-zone.geojson").read_text())["features"]
    features += [f for f in json.loads((PUBLIC / "region.geojson").read_text())["features"]
                 if f["properties"].get("name") in COUNTRIES]
    return prep(unary_union([shape(f["geometry"]) for f in features]))


def parse(raw, zone, source):
    data = json.loads(raw)
    seen_at = datetime.fromtimestamp(data["now"] / 1000, UTC)
    aircraft = []
    for ac in data.get("ac", []):
        lat, lon = ac.get("lat"), ac.get("lon")
        if lat is None or lon is None or ac.get("seen_pos", 0) > STALE_POSITION:
            continue
        if not zone.contains(Point(lon, lat)):
            continue
        aircraft.append({
            "hex": ac.get("hex"),
            "callsign": (ac.get("flight") or "").strip() or None,
            "registration": ac.get("r"),
            "type": ac.get("t"),
            "lat": lat, "lon": lon,
            "altitude_ft": ac.get("alt_baro"),
            "speed_kt": ac.get("gs"),
            "track": ac.get("track"),
            "last_seen": (seen_at - timedelta(seconds=ac.get("seen_pos", 0))).isoformat(),
            "source": source,
        })
    return aircraft


class AircraftDashboard:
    def __init__(self):
        self.zone = load_zone()
        self.state = {"aircraft": [], "feed": {"name": None, "state": "pending"}, "updated": None}

    def refresh(self):
        now = datetime.now(UTC)
        errors = []
        for name, url in FEEDS:
            try:
                aircraft = parse(request(url)[0], self.zone, name)
            except Exception as exc:
                errors.append(f"{name}: {str(exc)[:100]}")
                continue
            self.state = {
                "aircraft": aircraft, "updated": now.isoformat(),
                "feed": {"name": name, "url": url, "state": "ok", "checked": now.isoformat(),
                         "error": "; ".join(errors) or None},
            }
            return
        self.state = {
            "aircraft": [], "updated": self.state["updated"],
            "feed": {"name": "ADS-B", "state": "unavailable", "checked": now.isoformat(),
                     "error": "; ".join(errors)},
        }

    def snapshot(self):
        return self.state
