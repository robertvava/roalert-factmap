import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from bs4 import BeautifulSoup

from border import OBLASTS, PRESS, ROOT, BorderDashboard, parse_feed, press_links, read_report
from sources import UTC

NOW = datetime(2026, 12, 15, 20, 30, tzinfo=UTC)


def response(states):
    return json.dumps({"cachedat": "2026-12-15 22:29:00", "states": states})


class BorderTests(unittest.TestCase):
    def test_validates_civil_status_start_and_partial_region_coverage(self):
        updated, alerts = parse_feed(response({
            OBLASTS["UA-51"]: {"alertnow": True, "changed": "2026-12-15 22:20:00"},
            OBLASTS["UA-77"]: {"alertnow": False, "changed": "2026-12-15 22:25:00"},
            OBLASTS["UA-21"]: {"alertnow": "false"},
            "Інша область": {"alertnow": True},
        }), NOW)
        self.assertEqual(updated, NOW - timedelta(minutes=1))
        self.assertEqual(alerts["UA-51"], {"active": True, "type": "Alertă aeriană civilă",
                                          "started": "2026-12-15T20:20:00+00:00"})
        self.assertEqual(alerts["UA-77"], {"active": False, "type": None, "started": None})
        self.assertEqual(set(alerts), {"UA-51", "UA-77"})

    def test_rejects_stale_feed(self):
        with self.assertRaisesRegex(ValueError, "nu este recent"):
            parse_feed(response({}), NOW + timedelta(minutes=6))

    def test_masks_previously_valid_states_when_fetch_fails(self):
        app = BorderDashboard()
        with (patch("border.datetime") as clock, patch("border.request_feed", side_effect=OSError("offline"))):
            clock.now.return_value = NOW
            app.alerts = NOW, {"UA-51": {"active": True}}, {"state": "ok"}
            app.refresh_alerts()
            snapshot = app.snapshot()
        self.assertEqual(snapshot["feed"]["state"], "unavailable")
        self.assertIsNone(snapshot["alerts"]["UA-51"])

    def test_pin_only_delayed_closed_outcome_to_approximate_district(self):
        source = PRESS[1]
        places = json.loads((ROOT / "border-centers.geojson").read_text())["features"]
        body = ("Drona a explodat la sol, în apropierea localității Târnova, raionul Edineț. "
                "O dronă este urmărită în raionul Briceni. "
                "Nu a fost recuperată nicio dronă în raionul Cahul.")
        doc = BeautifulSoup(f'<span class="post-date">11 Dec 2026</span>'
                            f'<div class="field--name-body"><p>{body}</p></div>', "html.parser")
        with patch("border.official_page", return_value=(doc, "https://army.md/")):
            result = read_report(source, "https://army.md/", NOW, places)
            self.assertIsNone(read_report(source, "https://army.md/", NOW - timedelta(days=4), places))
        self.assertEqual(result["day"], "2026-12-11")
        self.assertEqual([item["name"] for item in result["markers"]], ["Edineţ"])
        self.assertNotIn("Târnova", json.dumps(result, ensure_ascii=False))

    def test_all_five_regions_have_map_geometry(self):
        data = json.loads((ROOT / "oblasts.geojson").read_text())
        self.assertEqual({item["properties"]["code"] for item in data["features"]}, set(OBLASTS))

    def test_press_index_deduplicates_and_encodes_official_links(self):
        index = "https://www.mapn.ro/cpresa/index.php"
        doc = BeautifulSoup(
            '<a href="/cpresa/123_Declarație">Comunicat</a>'
            '<a href="/cpresa/123_declara%C8%9Bie">Duplicat</a>'
            '<a href="https://example.org/cpresa/124_ALT">Nepublicat de MApN</a>',
            "html.parser",
        )
        with patch("border.official_page", return_value=(doc, index)):
            self.assertEqual(press_links(PRESS[0]), ["https://www.mapn.ro/cpresa/123_Declara%C8%9Bie"])

    def test_moldovan_press_feed_accepts_only_its_own_press_releases(self):
        release = "https://www.army.md/ro/comunicate-de-presa/comunicat"
        raw = f"""<rss><channel><item><link>{release}</link></item><item>
        <link>https://other.example/ro/comunicate-de-presa/altul</link></item></channel></rss>"""
        with patch("border.request", return_value=(raw, "https://www.army.md/rss.xml")):
            self.assertEqual(press_links(PRESS[1]), [release])


if __name__ == "__main__":
    unittest.main()
