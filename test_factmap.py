import json
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app import Dashboard
from fusion import assemble, extract
from sources import Article, Source, entries, official_profile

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

    def test_rss_filters_and_keeps_source_timestamp(self):
        feed = b"""<rss><channel><item><title>Mesaje RO-Alert in Cluj</title>
        <link>https://news.example/alert</link><pubDate>Tue, 15 Dec 2026 19:00:00 GMT</pubDate>
        </item><item><title>Sport</title></item></channel></rss>"""
        row, = entries(Source("news", "https://news.example/rss"), feed, "https://news.example/rss")
        self.assertEqual(row[:3], ("https://news.example/alert", "Mesaje RO-Alert in Cluj", NOW))
        self.assertEqual(official_profile("https://www.facebook.com/ministeruldeinterne/posts/123"), "MAI")
        self.assertIsNone(official_profile("https://unknown.example/ministeruldeinterne/posts/123"))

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

    def test_local_geo_has_all_counties_and_both_cross_border_bands(self):
        def features(name):
            return json.loads((Path(__file__).parent / "public" / name).read_text())["features"]

        self.assertEqual(len(features("counties.geojson")), 42)
        self.assertEqual({(f["properties"]["name"], f["properties"]["distance_km"])
                          for f in features("border-zone.geojson")},
                         {("Ucraina", 100), ("Republica Moldova", 100)})
        self.assertTrue({"Romania", "Ukraine", "Moldova"}.issubset(
            {f["properties"]["name"] for f in features("region.geojson")}
        ))


if __name__ == "__main__":
    unittest.main()
