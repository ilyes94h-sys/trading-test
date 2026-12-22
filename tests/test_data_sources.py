"""Sources externes : analyse des réponses (sans réseau)."""
import os
import unittest
from datetime import date, timedelta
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

    def test_edgar_series_prefers_recent_tags(self):
        """Étiquette abandonnée (Revenues jusqu'en 2018) : les chiffres récents de la nouvelle étiquette gagnent,
        les périodes trop vieilles disparaissent, et une période présente sous deux étiquettes garde la préférée."""
        from datetime import date
        facts = {"facts": {"us-gaap": {
            "Revenues": {"units": {"USD": [
                {"form": "10-K", "fp": "FY", "frame": "CY2017", "val": 1},
                {"form": "10-Q", "fp": "Q2", "frame": "CY2018Q2", "val": 2},
                {"form": "10-K", "fp": "FY", "frame": "CY2024", "val": 999}]}},
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
                {"form": "10-K", "fp": "FY", "frame": "CY2023", "val": 300},
                {"form": "10-K", "fp": "FY", "frame": "CY2024", "val": 400},
                {"form": "10-K/A", "fp": "FY", "frame": "CY2025", "val": 500},
                {"form": "10-Q", "fp": "Q3", "frame": "CY2026Q3", "val": 140}]}},
            "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [
                {"form": "10-K", "fp": "FY", "frame": "CY2025", "val": 70},
                {"form": "10-Q", "fp": "Q1", "frame": "CY2026Q1", "val": 20}]}},
        }}}
        rev = ds._series(facts, ds.EDGAR_TAGS["chiffre_affaires"], today=date(2026, 12, 11))
        self.assertEqual(rev["annuel"], {"2023": 300, "2024": 400, "2025": 500})
        self.assertEqual(rev["trimestriel"], {"2026Q3": 140})
        ocf = ds._series(facts, ds.EDGAR_TAGS["flux_tresorerie_operationnel"], annual_only=True, today=date(2026, 12, 11))
        self.assertEqual(ocf, {"annuel": {"2025": 70}, "trimestriel": {}})
        old = ds._series({"facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"frame": "CY2015", "val": 5}]}}}}},
                         ds.EDGAR_TAGS["chiffre_affaires"], today=date(2026, 12, 11))
        self.assertEqual(old, {})
        many = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
            {"frame": f"CY{y}", "val": y} for y in range(2018, 2026)]}}}}}
        self.assertEqual(list(ds._series(many, ds.EDGAR_TAGS["chiffre_affaires"], today=date(2026, 12, 11))["annuel"]),
                         ["2021", "2022", "2023", "2024", "2025"])                   # 5 derniers exercices

    def test_next_earnings_in_profile(self):
        from datetime import date
        def fake(path, **k):
            if path == "/calendar/earnings":
                self.assertEqual(k["symbol"], "REGN")
                return {"earningsCalendar": [{"symbol": "REGN", "date": "2027-02-03", "hour": "bmo", "epsEstimate": 19.5},
                                             {"symbol": "REGN", "date": "2027-01-30", "hour": "amc"}]}
            return {}
        with mock.patch.object(ds, "_finnhub", fake):
            nxt = ds.finnhub_profile("REGN")["prochains_resultats"]
        self.assertEqual((nxt["date"], nxt["moment"]), ("2027-01-30", "après clôture"))
        self.assertEqual(ds.days_until("2027-01-28", date(2026, 12, 11)), 48)
        self.assertIsNone(ds.days_until(None))
        with mock.patch.object(ds, "_finnhub", lambda path, **k: {}):
            self.assertIsNone(ds.finnhub_profile("SGOV")["prochains_resultats"])

    def test_macro_change_over_one_month_uses_dates(self):
        """Le chômage est mensuel : « sur un mois » compare au mois d'avant, pas à 20 mois plus tôt."""
        def fred(url, *a, **k):
            if "UNRATE" in url:
                obs = [("2026-11-01", 4.0), ("2026-10-01", 4.1), *((f"2025-{m:02d}-01", 4.6) for m in range(12, 0, -1))]
            else:
                first = date(2026, 12, 18)
                obs = [((first - timedelta(days=i)).isoformat(), 20 + i) for i in range(30)]
            return {"observations": [{"date": d, "value": str(v)} for d, v in obs]}
        with mock.patch.dict(os.environ, {"FRED_API_KEY": "k"}), mock.patch.object(ds, "_get_json", fred):
            m = ds.macro()
        self.assertEqual(m["Chômage US (%)"]["variation_1_mois"], -0.1)
        self.assertEqual(m["VIX (volatilité)"]["variation_1_mois"], -28.0)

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
        self.assertIsInstance(out["prochains_resultats"][0]["dans_jours"], int)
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

    def test_sec_cik_maps_class_shares(self):
        tickers = {"0": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE"},
                   "1": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple"}}
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ds, "CACHE", Path(d)), \
                mock.patch.dict(os.environ, {"SEC_USER_AGENT": "test test@example.com"}), \
                mock.patch.object(ds, "_get_json", lambda *a, **k: tickers):
            self.assertEqual(ds._cik("BRK.B"), "0001067983")
            self.assertEqual(ds._cik("aapl"), "0000320193")
            self.assertIsNone(ds._cik("ZZZZ"))


if __name__ == "__main__":
    unittest.main()
