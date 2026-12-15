# RO-ALERT FactMap

A Romanian-language public-information dashboard for comparing RO-ALERT coverage with evidence from official sources. It is not an emergency warning system.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8765
.venv/bin/python -m unittest -v
```

Open http://localhost:8765. Collection starts on launch and repeats every three minutes after each run (`ROALERT_REFRESH_SECONDS`, minimum 60 seconds). The map geometry is local; the Leaflet library loads from a CDN. The source panel shows the last fetch and whether a failed source is using its last successful in-memory collection. Publications are linked, not reposted; consult the original for the full context.

### What verification means here

- Watches a fixed list of publishers, fact-checkers and authorities via RSS or HTML. A functioning source with zero matches does not imply that there was no incident. Some sites use social-first publication; the app can follow links to allowlisted official Facebook posts found in matched articles, but does not crawl social timelines.
- Groups a deliberately narrow set of claims: civilian issuance of an RO-ALERT and claims of a drone-related fire, by Romanian calendar date and county. The latest alert date in the short rolling window is displayed. Multiple incidents in one county on the same day may require editorial separation. The labels apply to extracted claims, not to the entire article; matching is heuristic and can miss updates.
- Direct statements take precedence. Without a direct statement, opposing assertions are shown as disputed; matching explicit authority attributions in at least two publications can corroborate an assertion, but those outlets may be citing the same statement. Unattributed repetition is not enough. No LLM is used; `fusion.summarize` is the synthesis integration point and takes verified claim identifiers.
- County shading represents issuance somewhere in the county, not an exact geofence or active alert. Article pins use named civilian places from a small built-in gazetteer, otherwise a representative county point. The border layer is a static, approximate two-sided buffer. It links to civil-protection sources only and shows availability of those pages, not live civilian status or military positions.

### Map sources

Shipped geometry uses the [World Bank / geoBoundaries 2017 RO ADM1 layer](https://www.geoboundaries.org/api/current/gbOpen/ROU/ADM1/) (CC BY 4.0; simplified, with representative points added), [Natural Earth 1:10m land boundary lines](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-boundary-lines/), and Natural Earth 1:50m country outlines for the local basemap (public domain). The buffer was calculated in a regional metric projection and simplified for display.

To regenerate geometry, install `requirements-geo.txt` in the same environment and run `.venv/bin/python build_geo.py`.
