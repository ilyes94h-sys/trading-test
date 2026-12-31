"""Sources externes : analyse des réponses (sans réseau)."""
import os
import unittest
from datetime import date, timedelta
from unittest import mock

from trading import data_sources as ds
from trading import fiche, memory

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

    @staticmethod
    def _facts(**tags):
        """{etiquette: [(début, fin, valeur, déposé le, frame ou None)]} → réponse de la SEC."""
        return {"entityName": "Test", "facts": {"us-gaap": {
            tag: {"units": {"USD/shares" if tag.startswith("EarningsPerShare") else "USD": [
                {"start": a, "end": b, "val": v, "filed": f, **({"frame": fr} if fr else {})} for a, b, v, f, fr in rows]}}
            for tag, rows in tags.items()}}}

    # Forme des vrais comptes de Coca-Cola en 2025 : pas de T4 publié, trimestres qui ne tombent pas en fin de mois
    KO_NET = [("2025-01-01", "2025-03-28", 3330, "2026-04-30", "CY2025Q1"), ("2025-01-01", "2025-06-27", 7140, "2025-07-24", None),
              ("2025-03-29", "2025-06-27", 3810, "2025-07-24", "CY2025Q2"), ("2025-01-01", "2025-09-26", 10836, "2025-10-23", None),
              ("2025-06-28", "2025-09-26", 3696, "2025-10-23", "CY2025Q3"), ("2025-01-01", "2025-12-31", 13107, "2026-02-20", "CY2025"),
              ("2026-01-01", "2026-04-03", 3924, "2026-04-30", "CY2026Q1")]
    KO_EPS = [("2025-01-01", "2025-03-28", 0.77, "2026-04-30", "CY2025Q1"), ("2025-03-29", "2025-06-27", 0.88, "2025-07-24", "CY2025Q2"),
              ("2025-06-28", "2025-09-26", 0.86, "2025-10-23", None), ("2025-01-01", "2025-12-31", 3.04, "2026-02-20", "CY2025"),
              ("2026-01-01", "2026-04-03", 0.91, "2026-04-30", "CY2026Q1")]
    DAY = date(2026, 12, 31)

    def _edgar(self, facts):
        with mock.patch.object(ds, "_cik", lambda s: "0000000001"), mock.patch.object(ds, "_sec_headers", dict), \
                mock.patch.object(ds, "_get_json", lambda *a, **k: facts):
            return ds.edgar_financials("X")

    def test_missing_quarter_is_computed(self):
        net = ds._series(self._facts(NetIncomeLoss=self.KO_NET), ds.EDGAR_TAGS["resultat_net"], today=self.DAY)
        self.assertEqual(net["trimestriel"], {"2025Q1": 3330, "2025Q2": 3810, "2025Q3": 3696, "2025Q4": 2271, "2026Q1": 3924})
        self.assertEqual(net["calcule"], {"2025Q4": "2025"})

    def test_missing_quarter_of_shifted_fiscal_year(self):
        """Exercice clos fin septembre (Apple, Disney) : le trimestre le plus récent est justement celui qui manque."""
        rows = [("2025-09-28", "2025-12-27", 40, "2026-01-30", "CY2025Q4"), ("2025-12-28", "2026-03-28", 30, "2026-05-01", "CY2026Q1"),
                ("2026-03-29", "2026-06-27", 29, "2026-07-31", "CY2026Q2"), ("2025-09-28", "2026-06-27", 99, "2026-07-31", None),
                ("2025-09-28", "2026-09-26", 127, "2026-10-30", "CY2026")]
        rev = ds._series(self._facts(Revenues=rows), ds.EDGAR_TAGS["chiffre_affaires"], today=self.DAY)
        self.assertEqual(rev["trimestriel"], {"2025Q4": 40, "2026Q1": 30, "2026Q2": 29, "2026Q3": 28})
        self.assertEqual(rev["calcule"], {"2026Q3": "2026"})

    def test_missing_quarter_guards(self):
        published = self.KO_NET + [("2025-09-27", "2025-12-31", 2300, "2026-02-20", "CY2025Q4")]
        net = ds._series(self._facts(NetIncomeLoss=published), ds.EDGAR_TAGS["resultat_net"], today=self.DAY)
        self.assertEqual(net["trimestriel"]["2025Q4"], 2300)                  # le chiffre publié passe avant le calcul
        self.assertNotIn("calcule", net)
        fixed = self.KO_NET + [("2025-01-01", "2025-12-31", 13000, "2026-06-01", None)]
        net = ds._series(self._facts(NetIncomeLoss=fixed), ds.EDGAR_TAGS["resultat_net"], today=self.DAY)
        self.assertEqual(net["trimestriel"]["2025Q4"], 2164)                  # comptes corrigés : le dernier dépôt compte
        sold = [("2025-01-01", "2025-09-30", 900, "2025-10-23", None), ("2025-01-01", "2025-12-31", 950, "2026-02-20", "CY2025")]
        rev = ds._series(self._facts(Revenues=sold), ds.EDGAR_TAGS["chiffre_affaires"], today=self.DAY, positive=True)
        self.assertEqual(rev["trimestriel"], {})                              # activité cédée entre-temps : calcul écarté
        half = [("2025-01-01", "2025-06-30", 50, "2025-07-23", None), ("2025-01-01", "2025-12-31", 100, "2026-02-20", "CY2025")]
        self.assertEqual(ds._series(self._facts(Revenues=half), ds.EDGAR_TAGS["chiffre_affaires"], today=self.DAY)["trimestriel"], {})

    def test_missing_eps_and_one_off_note(self):
        op = [(a, b, v * 2 if fr != "CY2026Q1" else 3000, f, fr) for a, b, v, f, fr in self.KO_NET]
        with mock.patch.object(ds, "date", mock.Mock(wraps=date, today=lambda: self.DAY)):
            fin = self._edgar(self._facts(NetIncomeLoss=self.KO_NET, EarningsPerShareDiluted=self.KO_EPS, OperatingIncomeLoss=op))
        self.assertEqual(fin["bpa_dilue"]["trimestriel"], {"2025Q1": 0.77, "2025Q2": 0.88, "2025Q3": 0.86, "2025Q4": 0.53, "2026Q1": 0.91})
        self.assertIn("(2026Q1)", fin["_a_noter"])                            # 3 924 de résultat net pour 3 000 d'opérationnel
        text = "\n".join(fiche._sec_lines(fin))
        self.assertIn("2025Q3 3696 · 2025Q4 2271* · 2026Q1 3924", text)
        self.assertIn("* trimestre calculé", text)
        self.assertIn("- à noter : résultat net supérieur au résultat opérationnel (2026Q1)", text)
        self.assertIsNone(ds._one_off_note({"annuel": {"2025": 80}}, {"annuel": {"2025": 100}}))
        self.assertIsNone(ds._one_off_note({"annuel": {"2025": -5}}, {"annuel": {"2025": -10}}))
        self.assertIsNone(ds._one_off_note({"annuel": {"2025": 80}}, {}))     # banque : pas de résultat opérationnel

    def test_official_filings(self):
        recent = {"form": ["4", "8-K", "8-K", "10-Q", "8-K"], "filingDate": ["2026-12-30", "2026-12-29", "2026-12-24", "2026-12-24", "2026-12-23"],
                  "items": ["", "5.02,9.01", "2.02,9.99", "", "1.03"], "accessionNumber": ["0-0-0", "0000021344-26-000061", "0-0-1", "0-0-2", "0-0-3"],
                  "primaryDocument": ["f.xml", "ko-20261229.htm", "../x y", "q.htm", "z.htm"]}
        with mock.patch.object(ds, "_cik", lambda s: {"KO": "0000021344"}.get(s)), mock.patch.object(ds, "_sec_headers", dict), \
                mock.patch.object(ds, "_get_json", lambda *a, **k: {"filings": {"recent": recent}}):
            res = ds.official_filings(["KO", "GLD"], date(2026, 12, 24))
        self.assertEqual([(f["date"], f["objets"]) for f in res["depots"]],
                         [("2026-12-29", ["départ ou arrivée d'un dirigeant ou administrateur"]), ("2026-12-24", ["résultats publiés", "rubrique 9.99"])])
        self.assertEqual(res["depots"][0]["lien"], "https://www.sec.gov/Archives/edgar/data/21344/000002134426000061/ko-20261229.htm")
        self.assertTrue(res["depots"][1]["lien"].endswith("/001/"))           # nom de fichier douteux : lien vers le dossier
        text = memory.filings_text(res)
        self.assertIn("- 2026-12-29 · **KO** · 8-K : départ ou arrivée", text)
        self.assertIn("Sans dossier à la SEC (ETF le plus souvent) : GLD.", text)
        self.assertEqual(memory.filings_text(ds.official_filings([], date(2026, 12, 24))), "Aucune.")

    def test_official_filings_when_sec_is_down(self):
        calls = []

        def down(*a, **k):
            calls.append(a)
            raise OSError("panne")
        with mock.patch.object(ds, "_cik", lambda s: "1"), mock.patch.object(ds, "_sec_headers", dict), mock.patch.object(ds, "_get_json", down):
            res = ds.official_filings(["A", "B", "C", "D"], date(2026, 12, 24))
        self.assertEqual(len(calls), 2)                                       # pas d'attente titre par titre
        self.assertEqual(memory.filings_text(res), "Non vérifié (SEC indisponible) : A, B, C, D.")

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
