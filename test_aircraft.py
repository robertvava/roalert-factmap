import json
import unittest

from aircraft import load_zone, parse


class AircraftTest(unittest.TestCase):
    def test_keeps_only_fresh_positions_inside_border_zone(self):
        raw = json.dumps({"now": 1765830000000, "ac": [
            {"hex": "in", "flight": "T1 ", "lat": 47.6, "lon": 26.3, "seen_pos": 3},
            {"hex": "far", "lat": 45.0, "lon": 22.0},
            {"hex": "stale", "lat": 47.6, "lon": 26.3, "seen_pos": 600},
            {"hex": "nopos"},
        ]})
        result = parse(raw, load_zone(), "test")
        self.assertEqual([a["hex"] for a in result], ["in"])
        self.assertEqual(result[0]["callsign"], "T1")


if __name__ == "__main__":
    unittest.main()
