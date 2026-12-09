import unittest
from datetime import date, timedelta
from unittest import mock

from trading import alpaca, fiche


class TestPriceHistory(unittest.TestCase):
    def test_three_zoom_levels(self):
        start = date(2023, 11, 1)
        days = [start + timedelta(days=i) for i in range(0, 1130) if (start + timedelta(days=i)).weekday() < 5]
        bars = {"MSFT": [{"t": f"{d.isoformat()}T05:00:00Z", "c": 100 + i / 10} for i, d in enumerate(days)]}
        seen = {}

        def fake(symbols, days=30, calendar_days=None):
            seen.update(days=days, calendar_days=calendar_days)
            return {s: b[-days:] for s, b in bars.items()}

        with mock.patch.object(alpaca, "get_daily_bars", fake):
            h = fiche.price_history(["msft"])["MSFT"]
        self.assertGreaterEqual(seen["calendar_days"], 3 * 365)
        self.assertTrue(h["mensuel"].startswith("36 clôtures mensuelles de "))
        self.assertEqual(len(h["mensuel"].split(" : ")[1].split()), 36)
        last = days[-1]
        self.assertIn(f"à {last:%m/%Y} :", h["mensuel"])
        self.assertTrue(h["hebdo"].startswith("52 clôtures hebdo"))
        self.assertTrue(h["seances"].startswith("20 dernières séances"))

    def test_short_history(self):
        with mock.patch.object(alpaca, "get_daily_bars", lambda s, days=30, calendar_days=None: {
                "NEW": [{"t": "2026-12-01T05:00:00Z", "c": 10}, {"t": "2026-12-02T05:00:00Z", "c": 11}]}):
            h = fiche.price_history(["NEW"])["NEW"]
        self.assertEqual(h["mensuel"], "indisponible")   # un seul mois : pas de courbe mensuelle


if __name__ == "__main__":
    unittest.main()
