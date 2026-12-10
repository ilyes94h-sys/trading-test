"""Sources externes : analyse des réponses (sans réseau)."""
import os
import unittest
from unittest import mock

from trading import data_sources as ds

FACTS = {"entityName": "Test Corp", "facts": {"us-gaap": {
    "Revenues": {"units": {"USD": [
        {"form": "10-K", "fp": "FY", "frame": "CY2023", "val": 100},
        {"form": "10-K", "fp": "FY", "frame": "CY2024", "val": 120},
        {"form": "10-Q", "fp": "Q3", "frame": "CY2025Q3", "val": 40},
    ]}},
    "CashAndCashEquivalentsAtCarryingValue": {"units": {"USD": [
        {"form": "10-Q", "fp": "Q3", "frame": "CY2025Q3I", "val": 55}]}},
}}}


class TestDataSources(unittest.TestCase):
    def test_finnhub_retries_on_rate_limit(self):
        import urllib.error
        calls = []

        def fake(url, *a, **k):
            calls.append(url)
            if len(calls) < 3:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
            return {"ok": True}
        with mock.patch.dict(os.environ, {"FINNHUB_API_KEY": "k"}), mock.patch.object(ds, "_get_json", fake), \
                mock.patch.object(ds.time, "sleep", lambda s: None):
            self.assertEqual(ds._finnhub("/stock/metric", symbol="X"), {"ok": True})
            self.assertEqual(len(calls), 3)
            calls.clear()
            with mock.patch.object(ds, "_get_json", mock.Mock(side_effect=urllib.error.HTTPError("u", 403, "x", {}, None))):
                with self.assertRaises(urllib.error.HTTPError):
                    ds._finnhub("/stock/metric", symbol="X")              # autre erreur : pas de nouvel essai

    def test_edgar_series(self):
        rev = ds._series(FACTS, ds.EDGAR_TAGS["chiffre_affaires"])
        self.assertEqual(rev["annuel"], {"2023": 100, "2024": 120})
        self.assertEqual(rev["trimestriel"], {"2025Q3": 40})
        self.assertEqual(ds._series(FACTS, ds.EDGAR_TAGS["tresorerie"])["trimestriel"], {"2025Q3": 55})
        self.assertEqual(ds._series(FACTS, ds.EDGAR_TAGS["resultat_net"]), {})

    def test_missing_keys_do_not_crash(self):
        with mock.patch.dict(os.environ, {"FRED_API_KEY": "", "FINNHUB_API_KEY": "", "SEC_USER_AGENT": ""}):
            self.assertIn("indisponible", ds.macro())
            self.assertIn("indisponible", ds.earnings_calendar(["AAPL"]))
            f = ds.fundamentals("aapl")
            self.assertEqual(f["symbole"], "AAPL")
            self.assertIn("indisponible", f["sec_edgar"])
            self.assertIn("indisponible", f["finnhub"]["ratios"])

    def test_news_grouping(self):
        fake = {"news": [
            {"symbols": ["NVDA"], "headline": "Nvidia falls", "summary": "x", "created_at": "2026-12-04T15:00:00Z", "source": "benzinga"},
            {"symbols": ["NVDA"], "headline": "Second", "created_at": "2026-12-04T14:00:00Z"},
            {"symbols": ["OTHER"], "headline": "Ignored"},
        ]}
        with mock.patch.object(ds.alpaca, "data", lambda *a, **k: fake):
            out = ds.news(["NVDA"], per_symbol=1)
        self.assertEqual([n["titre"] for n in out["NVDA"]], ["Nvidia falls"])

    def test_earnings_filter(self):
        fake = {"earningsCalendar": [{"symbol": "AAPL", "date": "2026-12-10", "hour": "amc", "epsEstimate": 1.2},
                                     {"symbol": "ZZZ", "date": "2026-12-09"}]}
        with mock.patch.object(ds, "_finnhub", lambda *a, **k: fake):
            out = ds.earnings_calendar(["AAPL"])
        self.assertEqual(out["prochains_resultats"][0]["moment"], "après clôture")
        self.assertEqual(len(out["prochains_resultats"]), 1)


    def test_ambiance(self):
        with mock.patch.dict(os.environ, {"ADANOS_API_KEY": ""}):
            self.assertIn("ADANOS_API_KEY", ds.ambiance(["NVDA"])["indisponible"])
        calls = []

        def fake(url, headers=None, timeout=20):
            calls.append((url, headers))
            if "/x/" in url:
                raise OSError("503")
            return {"stocks": [{"ticker": "NVDA", "buzz_score": 71.5, "trend": "rising", "mentions": 420,
                                "bullish_pct": 62, "bearish_pct": 18, "sentiment_score": 0.31, "total_upvotes": 9}]}
        with mock.patch.dict(os.environ, {"ADANOS_API_KEY": "sk_test"}), mock.patch.object(ds, "_get_json", fake):
            out = ds.ambiance(["NVDA", "TGT"])
        self.assertEqual(len(calls), 2)                                    # Reddit + X : 2 requêtes
        self.assertIn("/reddit/stocks/v1/compare?tickers=NVDA%2CTGT", calls[0][0])
        self.assertEqual(calls[0][1], {"X-API-Key": "sk_test"})
        self.assertEqual(out["titres"]["NVDA"]["reddit"]["bullish_pct"], 62)
        self.assertNotIn("total_upvotes", out["titres"]["NVDA"]["reddit"])
        self.assertEqual(out["titres"]["TGT"]["reddit"]["mentions"], 0)
        self.assertIn("503", out["titres"]["NVDA"]["x"]["indisponible"])
        self.assertIn("JAMAIS un ordre", out["_avertissement"])


if __name__ == "__main__":
    unittest.main()
