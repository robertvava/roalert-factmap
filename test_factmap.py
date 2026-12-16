import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import Dashboard
from event_archive import Archive, Event, DEFAULT_EVENT
from fusion import assemble, extract
from sources import SOURCES, Article, Source, clean_url, entries, official_profile, read_article, relevant

NOW = datetime(2026, 12, 15, 19, tzinfo=timezone.utc)
DAY = NOW.date()


def article(name, text, role="media", day=DAY):
    return Article(name, role, "Relatare", f"https://{name}.example/relatare", NOW, day, NOW, (text,))


class VerificationTests(unittest.TestCase):
    def test_official_denial_overrides_a_publisher_but_not_the_entire_article(self):
        items = [
            article("media", "O dronă a provocat un incendiu în Maramureș."),
            article("MAI", "Este fals că o dronă a provocat un incendiu în Maramureș.", "official"),
        ]
        result = assemble(items, DAY)
        claim, = result["claims"]
        self.assertEqual(claim["status"], "contradicted")
        self.assertEqual([e["source"] for e in claim["evidence"]], ["MAI", "media"])
        self.assertEqual({a["source"]: a["status"] for a in result["articles"]},
                         {"media": "contradicted", "MAI": "confirmed"})
        self.assertEqual(result["narrative"][0]["claim_ids"], ["fire:RO-MM"])

    def test_corroboration_does_not_confuse_attributed_relays_with_primary_sources(self):
        positive = "Potrivit IGSU, a fost transmis un mesaj RO-ALERT în județul Cluj."
        negative = "Nu a fost transmis niciun mesaj RO-ALERT în Cluj."
        one = article("unu", positive)
        two = article("doi", positive)
        self.assertEqual(assemble([one, one], DAY)["claims"][0]["status"], "unverified")
        claim = assemble([one, two], DAY)["claims"][0]
        self.assertEqual(claim["status"], "confirmed")
        self.assertFalse(claim["direct"])
        self.assertEqual(assemble([one, two, article("trei", negative)], DAY)["claims"][0]["status"], "disputed")

    def test_separates_date_and_civilian_locations_from_detection_locations(self):
        report = article("media", "Țintă detectată la nord de Sighetu Marmației; inițial au fost transmise "
                                  "mesaje RO-ALERT în Cluj-Napoca. Exercițiu: a fost transmis RO-ALERT în Bihor.")
        old = article("arhiva", "Mesaj RO-ALERT transmis în Sibiu.", day=date(2026, 12, 14))
        result = assemble([report, old], DAY)
        self.assertEqual([r["id"] for r in result["claims"]], ["alert:RO-CJ"])
        self.assertEqual([p["label"] for p in result["articles"][0]["markers"]], ["Cluj-Napoca"])

    def test_reporting_a_debunk_is_not_repeating_the_assertion(self):
        report = article("media", "O dronă a provocat un incendiu în Maramureș. Ministerul Afacerilor Interne "
                                  "spune că e fals că o dronă a provocat un incendiu în Maramureș.")
        evidence, _ = extract(report)
        self.assertEqual([e.stance for e in evidence], ["deny"])

    def test_separates_first_balloon_radar_loss_exit_and_possible_destinations(self):
        items = [
            article("media", "Ministerul Apărării a anunțat că primul balon a dispărut de pe radare în Dolj. "
                             "Primul balon a părăsit România, potrivit MApN. "
                             "Primul balon ar fi intrat în Serbia. Al doilea balon a intrat în Bulgaria."),
            article("another", "Primul balon a dispărut de pe radare în Dolj. "
                               "Alertele au încetat, anunță Ministerul Apărării Naționale."),
        ]
        result = assemble(items, DAY)
        self.assertEqual({c["id"]: c["status"] for c in result["claims"]},
                         {"lost:RO": "confirmed", "exit:RO": "unverified", "entry:RS": "unverified"})
        self.assertEqual(result["alert_counties"], [])
        self.assertEqual(result["narrative"][0]["claim_ids"], ["lost:RO"])
        evidence, _ = extract(article("report", "Primul balon a dispărut din spațiul aerian al României."))
        self.assertEqual([(e.key, e.stance) for e in evidence], [(("exit", "RO"), "mention")])
        evidence, _ = extract(article("report", "The first balloon left Ukraine and entered Romanian airspace."))
        self.assertEqual(evidence, [])
        evidence, _ = extract(article("report", "Първият балон напусна Румъния."))
        self.assertEqual([(e.key, e.stance) for e in evidence], [(("exit", "RO"), "support")])

    def test_bulgarian_official_denial_overrides_report_and_pin_is_not_alert(self):
        report = article("media", "The first balloon entered Bulgarian airspace. Във Варна има реакции.")
        official = article("mod", "Балонът не е навлязъл в българското въздушно пространство.", "official")
        result = assemble([report, official], DAY)
        claim, = result["claims"]
        self.assertEqual((claim["id"], claim["status"], claim["winner"]), ("entry:BG", "contradicted", "deny"))
        self.assertIsNone(claim["county"])
        self.assertEqual(result["alert_counties"], [])
        self.assertEqual(result["articles"][0]["markers"], [{"label": "Варна", "point": [43.214, 27.914]}])
        uncertain = article("other", "Няма данни балонът да е навлязъл в България.", "official")
        claim, = assemble([uncertain], DAY)["claims"]
        self.assertEqual((claim["status"], claim["evidence"][0]["position"]), ("unverified", "mention"))

    def test_debris_discovery_does_not_confirm_type_or_interception_link(self):
        media = article("media", "În Braniștea au fost găsite fragmente. "
                        "Fragmentele ar proveni de la racheta care a doborât balonul.")
        result = assemble([media], DAY)
        self.assertEqual({c["id"]: (c["status"], c["evidence"][0]["position"]) for c in result["claims"]}, {
            "debris-found:Braniștea": ("unverified", "support"),
            "debris-type-missile:Braniștea": ("unverified", "mention"),
            "debris-origin-interception:Braniștea": ("unverified", "mention"),
        })
        self.assertEqual(result["debris_finds"][0]["point"], (44.24333, 22.97167))
        self.assertIn("not officially confirmed", result["narrative"][0]["text_en"])
        self.assertEqual(result["alert_counties"], [])

    def test_direct_debris_statement_overrides_media_without_inventing_origin(self):
        media = article("media", "În Braniștea au fost găsite fragmente de rachetă.")
        official = article("IPJ", "În Braniștea au fost găsite fragmente. Fragmentele nu provin de la o rachetă.",
                           "official")
        background = article("MApN", "Un avion a doborât un balon cu o rachetă în zona Cujmir.", "official")
        result = assemble([media, official, background], DAY)
        self.assertEqual({c["id"]: c["status"] for c in result["claims"]}, {
            "debris-found:Braniștea": "confirmed", "debris-type-missile:Braniștea": "contradicted",
        })
        self.assertIn("Authorities confirm debris was found", result["narrative"][0]["text_en"])
        self.assertTrue(relevant("Missile debris found near Braniștea"))
        self.assertTrue(relevant("Открити са отломки от ракета"))

    def test_rss_filters_and_keeps_source_timestamp(self):
        feed = b"""<rss><channel><item><title>Mesaje RO-Alert in Cluj</title>
        <link>https://news.example/alert</link><pubDate>Tue, 15 Dec 2026 19:00:00 GMT</pubDate>
        </item><item><title>Sport</title></item></channel></rss>"""
        row, = entries(Source("news", "https://news.example/rss"), feed, "https://news.example/rss")
        self.assertEqual(row[:3], ("https://news.example/alert", "Mesaje RO-Alert in Cluj", NOW))
        self.assertEqual(official_profile("https://www.facebook.com/ministeruldeinterne/posts/123"), "MAI")
        self.assertIsNone(official_profile("https://unknown.example/ministeruldeinterne/posts/123"))

    def test_regional_source_matching_and_bulgarian_defence_cards(self):
        self.assertTrue(relevant("Неидентифициран обект в румънското въздушно пространство", True))
        self.assertTrue(relevant("A balloon from Romania", True))
        self.assertFalse(relevant("Нов мост между България и Румъния", True))
        mod = next(s for s in SOURCES if s.url == "https://www.mod.bg/news")
        cards = """<div id="newsContainer"><div onclick="location.href='/news42'">
        <div class="card-body"><p>15/12/2026 21:00</p><h4 class="card-title">Балон от Румъния</h4></div>
        </div></div>"""
        href, text, published, body = next(entries(mod, cards.encode(), mod.url))
        self.assertEqual((href, published), ("/news42", NOW))
        url = clean_url(mod.url, href)
        html = '<div class="offset-md-1"><p>Балонът не е навлязъл в България.</p></div>'
        with patch("sources.request", return_value=(html.encode(), url)):
            item = read_article(mod, url, text, published, body, NOW)
        self.assertEqual(item.role, "official")
        self.assertEqual(extract(item)[0][0].stance, "deny")
        self.assertEqual(clean_url("https://www.mvr.bg/", "/новини/42"),
                         "https://www.mvr.bg/%D0%BD%D0%BE%D0%B2%D0%B8%D0%BD%D0%B8/42")

    def test_failed_source_keeps_last_successful_collection(self):
        source = Source("media", "https://media.example/rss")
        item = article("media", "Mesaje RO-ALERT transmise în zone din Cluj.")
        dashboard = Dashboard()
        with (patch("app.SOURCES", [source]), patch("app.BORDER_OFFICIAL", []),
              patch("app.datetime") as clock, patch("app.collect", side_effect=[[item], OSError("offline")])):
            clock.now.return_value = NOW
            dashboard.refresh()
            dashboard.refresh()
        row, = dashboard.snapshot["health"]
        self.assertEqual(row["state"], "cached")
        self.assertEqual(row["last_success"], NOW.isoformat())
        self.assertEqual(len(dashboard.snapshot["articles"]), 1)

    def test_event_archive_persists_after_feed_rollover_and_seeds_static_build(self):
        source = Source("media", "https://media.example/rss")
        item = article("media", "Mesaje RO-ALERT transmise în zone din Cluj.")
        unrelated = article("elsewhere", "O dronă a provocat un incendiu în Maramureș.")
        with TemporaryDirectory() as scratch:
            archive = Path(scratch) / "archive.json"
            dashboard = Dashboard(archive)
            with (patch("app.SOURCES", [source]), patch("app.BORDER_OFFICIAL", []),
                  patch("app.datetime") as clock, patch("app.collect", side_effect=[[item, unrelated], []])):
                clock.now.side_effect = [NOW, NOW + timedelta(days=3)]
                dashboard.refresh()
                dashboard.refresh()
            self.assertEqual(len(dashboard.archive.rows), 2)
            self.assertEqual([row["source"] for row in dashboard.snapshot["articles"]], ["media"])
            self.assertEqual(Dashboard(archive).snapshot["articles"], dashboard.snapshot["articles"])
            seed = Path(scratch) / "dashboard.json"
            seed.write_text(json.dumps({"archive": list(dashboard.archive.rows.values())}))
            self.assertEqual(Dashboard(seed=seed).snapshot["articles"], dashboard.snapshot["articles"])
            legacy = {**dashboard.snapshot["articles"][0], "checks": [], "title": "Relatare despre incident",
                      "url": "https://media.example/alerte-ro-alert-cluj"}
            seed.write_text(json.dumps({"articles": [legacy], "claims": []}))
            self.assertEqual(Dashboard(seed=seed).snapshot["articles"][0]["url"], legacy["url"])
            self.assertEqual(dashboard.snapshot["day"], "2026-12-15")

    def test_historical_waypoints_keep_objects_and_outcomes_separate(self):
        snapshot = Dashboard().snapshot
        first, second = snapshot["trajectories"]
        for track, endpoint in [(first, ("downed", "RO-MH")), (second, ("radarLoss", "RO-OT"))]:
            self.assertEqual(track["role"], "official")
            points = track["waypoints"]
            self.assertEqual([p["time"] for p in points], sorted(p["time"] for p in points))
            self.assertEqual((points[-1]["kind"], points[-1]["county"]), endpoint)
            self.assertTrue(points[-1]["last"])
        self.assertIn("border crossing", snapshot["event_note"]["text_en"])

    def test_archive_deduplicates_alternate_ministry_links(self):
        archive = Archive(None, None, Event(DEFAULT_EVENT))
        links = ["https://www.mapn.ro/cpresa/19522_title", "https://www.mapn.ro/cpresa/19522_other-title"]
        archive.merge({"url": url, "events": []} for url in links)
        self.assertEqual(len(archive.rows), 1)
        self.assertFalse(archive.needs_article(links[0]))

    def test_local_geo_has_all_counties_and_both_cross_border_bands(self):
        def features(name):
            return json.loads((Path(__file__).parent / "public" / name).read_text())["features"]

        self.assertEqual(len(features("counties.geojson")), 42)
        self.assertEqual({f["properties"]["code"] for f in features("bulgaria-oblasts.geojson")},
                         {f"BG-{i:02}" for i in range(1, 29)})
        self.assertEqual({(f["properties"]["name"], f["properties"]["distance_km"])
                          for f in features("border-zone.geojson")},
                         {("Ucraina", 100), ("Republica Moldova", 100)})
        self.assertTrue({"Romania", "Ukraine", "Moldova"}.issubset(
            {f["properties"]["name"] for f in features("region.geojson")}
        ))


if __name__ == "__main__":
    unittest.main()
