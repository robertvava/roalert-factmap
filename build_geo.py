"""Regenerate the local public, non-operational map overlays."""

import json
from pathlib import Path
from urllib.request import urlopen

from pyproj import CRS, Transformer
from shapely.geometry import box, mapping, shape
from shapely.ops import transform, unary_union

ROOT = Path(__file__).parent / "public"
COUNTIES = (
    "https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/"
    "releaseData/gbOpen/ROU/ADM1/geoBoundaries-ROU-ADM1_simplified.geojson"
)
BORDERS = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/"
    "geojson/ne_10m_admin_0_boundary_lines_land.geojson"
)
COUNTRIES = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/"
    "geojson/ne_50m_admin_0_countries.geojson"
)
ADMIN1 = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/"
    "geojson/ne_10m_admin_1_states_provinces.geojson"
)
OBLASTS = {
    "UA-51": "Odesa", "UA-77": "Cernăuți", "UA-21": "Transcarpatia",
    "UA-26": "Ivano-Frankivsk", "UA-05": "Vinița",
}


def download(url):
    with urlopen(url, timeout=25) as response:
        return json.load(response)["features"]


def feature(geometry, properties):
    return {"type": "Feature", "properties": properties, "geometry": mapping(geometry)}


def save(name, features):
    (ROOT / name).write_text(json.dumps(
        {"type": "FeatureCollection", "features": features}, ensure_ascii=False,
        separators=(",", ":"),
    ), encoding="utf-8")


def save_bulgaria(regions):
    provinces = []
    for item in regions:
        props = item["properties"]
        if props["adm0_a3"] != "BGR":
            continue
        geo = shape(item["geometry"]).simplify(0.009, preserve_topology=True)
        point = geo.representative_point()
        provinces.append(feature(geo, {
            "code": props["iso_3166_2"], "name": props["name"], "point": [point.y, point.x],
        }))
    save("bulgaria-oblasts.geojson", provinces)


def main():
    counties = []
    for item in download(COUNTIES):
        geo = shape(item["geometry"]).simplify(0.006, preserve_topology=True)
        point = geo.representative_point()
        properties = item["properties"]
        counties.append(feature(geo, {
            "name": properties["shapeName"].title(), "code": properties["shapeISO"],
            "point": [point.y, point.x],
        }))
    save("counties.geojson", counties)

    neighbors = {"UKR": "Ucraina", "MDA": "Republica Moldova"}
    lines = {code: [] for code in neighbors}
    for item in download(BORDERS):
        props = item["properties"]
        pair = {props["ADM0_A3_L"], props["ADM0_A3_R"]}
        for code in neighbors:
            if pair == {"ROU", code}:
                lines[code].append(shape(item["geometry"]))
    local = CRS.from_proj4("+proj=aeqd +lat_0=46.8 +lon_0=26.0 +datum=WGS84 +units=m")
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True).transform
    reverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True).transform
    bands = []
    for code, name in neighbors.items():
        if not lines[code]:
            raise ValueError(f"Missing Natural Earth border: {code}")
        line = unary_union(lines[code])
        band = transform(reverse, transform(forward, line).buffer(100_000).simplify(600))
        bands.append(feature(band, {"name": name, "distance_km": 100}))
    save("border-zone.geojson", bands)
    region = box(9, 35, 41, 55)
    context = []
    for item in download(COUNTRIES):
        geo = shape(item["geometry"]).intersection(region)
        if not geo.is_empty:
            context.append(feature(geo.simplify(0.02), {"name": item["properties"]["NAME"]}))
    save("region.geojson", context)
    regions = download(ADMIN1)
    save_bulgaria(regions)
    save("oblasts.geojson", [
        feature(shape(item["geometry"]).simplify(0.009, preserve_topology=True),
                {"code": code, "name": OBLASTS[code]})
        for item in regions if (code := item["properties"]["iso_3166_2"]) in OBLASTS
    ])
    coverage = unary_union([shape(item["geometry"]).buffer(0) for item in bands])
    districts = [{"code": item["properties"]["iso_3166_2"], "name": item["properties"]["name"],
                  "geometry": item["geometry"]} for item in regions if item["properties"]["adm0_a3"] == "MDA"]
    districts.extend({**item["properties"], "geometry": item["geometry"]} for item in counties)
    points = []
    for item in districts:
        clipped = shape(item["geometry"]).buffer(0).intersection(coverage)
        if clipped.is_empty:
            continue
        points.append(feature(clipped.representative_point(), {"code": item["code"], "name": item["name"]}))
    save("border-centers.geojson", points)


if __name__ == "__main__":
    main()
