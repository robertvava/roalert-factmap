# RO-ALERT FactMap

A Romanian and English public-information dashboard for comparing RO-ALERT coverage with evidence from official sources. It is not an emergency warning system.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8765
.venv/bin/python -m unittest -v
```

Open http://localhost:8765. Collection starts on launch and repeats every three minutes after each run (`ROALERT_REFRESH_SECONDS`, minimum 60 seconds). The map geometry is local; the Leaflet library loads from a CDN. The source panel shows the last fetch and whether a failed source is using its last successful in-memory collection. Publications are linked, not reposted; consult the original for the full context.

Switch languages using **RO / EN** or open the dashboard with `?lang=en` or `?lang=ro`. The switch remembers the language; publication titles are not translated.

### Historical events

The dashboard defaults to `events/2026-12-15-baloane.json`. To add another event, create a JSON file in `events/` with an ISO 8601 start and exclusive end (including UTC offsets), bilingual titles, matching keywords, and optionally the backfill pages and article links for that event. Set `ROALERT_EVENT` to the new file before starting the server or build.

Publication metadata, pins and extracted evidence persist in `data/archive.json` (`ROALERT_ARCHIVE_PATH` overrides the path). Leaving a feed does not remove a publication; the active event limits what the dashboard shows. Static builds use the prior local output or published dashboard JSON to seed this archive; `ROALERT_ARCHIVE_SEED` overrides that with a local path or HTTPS URL. The timeline uses sourced civil-warning areas and confirmed historical descriptions, not radar coordinates; the dashed lines do not reconstruct exact flight paths.

### Publish to GitHub Pages

1. Put the repository on GitHub as a public repo and make `main` its default branch.
2. In **Settings → Pages → Build and deployment**, choose **GitHub Actions**. Ensure Actions are enabled.
3. In **Actions → Publish civil information to GitHub Pages**, select **Run workflow** on `main`. On success, the deploy job reports the Pages URL (typically `https://OWNER.github.io/roalert-factmap/`).

The workflow builds and uploads `dist/` on pushes to `main`, on demand, and about every ten minutes: each run triggers the next one, with the cron schedule as a fallback if the chain stops. The browser polls the published JSON once a minute, but the page only gets new source data when a deployment completes. It prominently shows the collection time and flags older snapshots. Ukrainian alert data expires after three minutes, so the static edition will commonly show **unknown**; use official channels for current emergency information. The public snapshot also includes military aircraft that publicly broadcast ADS-B over Romania, Bulgaria and the 100 km UA/MD border zone (via adsb.lol), labelled with the snapshot time; drones and most military aircraft do not broadcast and will not appear.

To build the same files locally, run `.venv/bin/python build_static.py`. For a subpath preview, run `mkdir -p .cache/pages && ln -sfn "$PWD/dist" .cache/pages/roalert-factmap`, then `.venv/bin/python -m http.server 8766 --bind 127.0.0.1 --directory .cache/pages` and open http://localhost:8766/roalert-factmap/.

### What verification means here

- Watches a fixed list of publishers, fact-checkers and authorities via RSS or HTML. Bulgarian sources include BTA, Novinite, bTV, NOVA, Mediapool, Dnevnik and БНТ, plus the Ministry of Defence, Ministry of Interior and Council of Ministers. The collection filters for relevant Bulgarian, English and Romanian terms. A functioning source with zero matches does not imply that there was no incident. Some sites use social-first publication; the app can follow links to allowlisted official Facebook posts found in matched articles, but does not crawl social timelines.
- Groups a deliberately narrow set of claims for the selected incident: civilian RO-ALERT issuance and drone-related fires by county, plus reports about the first object disappearing from Romanian radar, leaving Romanian airspace or entering Bulgarian or Serbian airspace. These are separate claims: loss of radar contact does not show that the object left the country, and leaving the country does not identify its destination. Labels apply to extracted claims, not entire articles; matching is heuristic and can miss updates.
- Direct statements take precedence. Without a direct statement, opposing assertions are shown as disputed; matching explicit authority attributions in at least two publications can corroborate an assertion, but those outlets may be citing the same statement. Unattributed repetition is not enough. No LLM is used; `fusion.summarize` is the synthesis integration point and takes verified claim identifiers.
- RO-ALERT shading applies only to Romanian counties and represents issuance somewhere in the county, not an exact geofence or active alert. Bulgaria's 28 oblast boundaries are shown separately; article pins use a built-in gazetteer of civilian locations and representative county or oblast points, not flight positions.
- The border layer has an approximate two-sided 100 km buffer and a separate regional civilian air-raid overlay for Odesa, Chernivtsi, Zakarpattia, Ivano-Frankivsk and Vinnytsia. The [uBilling public feed](https://ubilling.net.ua/aerialalerts/) is checked roughly once a minute. It reports a binary warning status, not a threat subtype. Missing, expired or failed feed data appears as unknown, not clear. Use official warning systems for emergency decisions.
- The border layer also shows public Romanian and Moldovan ministry statements on ended incidents, checked every five minutes. The archive is limited to 30 days, requires at least 24 hours from the end of the publication date, and shows only coarse county or district pins for a documented outcome.

### Map sources

Shipped geometry uses the [World Bank / geoBoundaries 2017 RO ADM1 layer](https://www.geoboundaries.org/api/current/gbOpen/ROU/ADM1/) (CC BY 4.0; simplified, with representative points added), [Natural Earth 1:10m land boundary lines](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-boundary-lines/) and admin-1 boundaries, and Natural Earth 1:50m country outlines for the local basemap (public domain). The buffer was calculated in a regional metric projection and simplified for display.

To regenerate geometry, install `requirements-geo.txt` in the same environment and run `.venv/bin/python build_geo.py`.
