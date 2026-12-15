import json
import unittest

from aircraft import load_zone, parse


class AircraftTest(unittest.TestCase):
    def test_keeps_only_fresh_positions_inside_monitored_area(self):
        raw = json.dumps({"now": 1765830000000, "ac": [
            {"hex": "in", "flight": "T1 ", "lat": 47.6, "lon": 26.3, "seen_pos": 3},
            {"hex": "romania", "lat": 45.0, "lon": 22.0},
            {"hex": "bulgaria", "lat": 42.7, "lon": 23.3},
            {"hex": "serbia", "lat": 44.8, "lon": 20.4},
            {"hex": "stale", "lat": 47.6, "lon": 26.3, "seen_pos": 600},
            {"hex": "nopos"},
        ]})
        result = parse(raw, load_zone(), "test")
        self.assertEqual([a["hex"] for a in result], ["in", "romania", "bulgaria"])
        self.assertEqual(result[0]["callsign"], "T1")


if __name__ == "__main__":
    unittest.main()
