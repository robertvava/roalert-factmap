import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bs4 import BeautifulSoup

from build_static import build


class StaticBuildTests(unittest.TestCase):
    def test_writes_civil_snapshots_and_subpath_safe_public_files(self):
        with (TemporaryDirectory() as scratch, patch("build_static.configured_dashboard") as dashboard,
              patch("build_static.BorderDashboard") as border, patch("build_static.AircraftDashboard") as aircraft):
            dashboard.return_value.snapshot = {"articles": [], "updated": "2026-12-15T20:00:00+00:00"}
            dashboard.return_value.archive.rows = {"a": {"url": "a"}}
            border.return_value.snapshot.return_value = {
                "reports": [], "feed": {"updated": "2026-12-15T19:59:00+00:00", "state": "ok"},
            }
            aircraft.return_value.snapshot.return_value = {"aircraft": [], "feed": {"state": "pending"}}
            output = Path(scratch) / "dist"
            build(output)
            dashboard.return_value.refresh.assert_called_once()
            border.return_value.refresh_alerts.assert_called_once()
            border.return_value.refresh_history.assert_called_once()
            index = BeautifulSoup((output / "index.html").read_text(), "html.parser")
            self.assertEqual(index.body["data-mode"], "static")
            self.assertIsNone(index.select_one("[data-api-only]"))
            self.assertIsNotNone(index.select_one("#aircraft-list"))
            self.assertEqual(index.select_one("script[src$='i18n.js']")["src"], "./assets/i18n.js")
            self.assertEqual(index.select_one(".brand")["href"], "./")
            self.assertEqual({path.name for path in (output / "data").iterdir()},
                             {"dashboard.json", "border.json", "aircraft.json"})
            self.assertTrue((output / ".nojekyll").exists())
            self.assertTrue((output / "assets" / "oblasts.geojson").exists())
            self.assertTrue((output / "assets" / "bulgaria-oblasts.geojson").exists())
            self.assertEqual(json.loads((output / "data" / "dashboard.json").read_text())["updated"],
                             "2026-12-15T20:00:00+00:00")
            self.assertEqual(json.loads((output / "data" / "border.json").read_text())["valid_until"],
                             "2026-12-15T20:02:00+00:00")
            self.assertEqual(json.loads((output / "data" / "dashboard.json").read_text())["archive"], [{"url": "a"}])


if __name__ == "__main__":
    unittest.main()
