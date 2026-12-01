"""Tests for scripts/email_charts.py. Skipped when matplotlib is not installed (the site build does not need it)."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HAS_MPL = importlib.util.find_spec("matplotlib") is not None


@unittest.skipUnless(HAS_MPL, "matplotlib not installed")
class EmailChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "scripts"))
        import email_charts
        cls.ec = email_charts

    def test_fire_weeks_compare_like_with_like(self):
        rows = [{"date": f"2026-01-{d:02d}", "outside_flares": 1, "last_year_outside_flares": 2} for d in range(1, 11)]
        rows[8]["last_year_outside_flares"] = None
        weeks = self.ec.fire_weeks(rows)
        self.assertEqual([(w["start"], w["days"], w["now"], w["prev"]) for w in weeks],
                         [("2026-01-01", 7, 7, 14), ("2026-01-08", 3, 3, None)])

    def test_draws_all_charts_from_repo_data(self):
        with tempfile.TemporaryDirectory() as out:
            charts = self.ec.draw_all(str(ROOT / "data"), out)
            self.assertEqual(len(charts), 8)
            for c in charts:
                self.assertTrue(Path(c["path"]).stat().st_size > 0)
                self.assertNotRegex(c["caption"], "[‒-―]")
            json.dumps(charts)

    def test_skips_missing_outside_files(self):
        with tempfile.TemporaryDirectory() as data, tempfile.TemporaryDirectory() as out:
            for name in ("launches", "ship_incidents", "casualties", "uae", "opening_wave"):
                (Path(data) / f"{name}.json").write_text((ROOT / f"data/{name}.json").read_text())
            self.assertEqual(len(self.ec.draw_all(data, out)), 5)


if __name__ == "__main__":
    unittest.main()
