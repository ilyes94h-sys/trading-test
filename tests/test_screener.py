"""Screener : univers lu sur Wikipedia, mesures calculées une fois par réveil, filtres et tris."""
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from trading import alpaca, config, screener

WIKI = """<html><body>
<table class="infobox"><tr><th>Founded</th><td>1957</td></tr></table>
<table class="wikitable sortable" id="constituents"><tbody>
<tr><th>Symbol</th><th>Security</th><th>GICS Sector</th><th>GICS Sub-Industry</th></tr>
%s
</tbody></table>
<table class="wikitable"><tr><th>Date</th><th>Added</th></tr><tr><td>2026</td><td>ZZZ</td></tr></table>
</body></html>"""


def wiki(rows):
    return WIKI % "\n".join(f"<tr><td><a href='x'>{s}</a></td><td><a>{n}</a><sup>[1]</sup></td><td>{sec}</td><td>x</td></tr>"
                            for s, n, sec in rows)


def sym(prefix, i):
    return f"{prefix}{chr(65 + i // 26)}{chr(65 + i % 26)}"


SP500 = [(sym("Q", i) if i else "BRK.B", f"Société {i}", "Health Care" if i % 2 else "Information Technology")
         for i in range(60)]


class TestUniverse(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        p = mock.patch.object(config, "DATA_DIR", self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_parse_wikipedia_table(self):
        rows = screener.parse_constituents(wiki(SP500))
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows["BRK.B"], {"nom": "Société 0", "secteur": "tech"})
        self.assertEqual(rows["QAB"]["secteur"], "sante")
        self.assertEqual(screener.parse_constituents("<table><tr><th>Symbol</th></tr></table>"), {})

    def test_monthly_refresh_and_fallback(self):
        pages = {"sp500": wiki(SP500), "sp400": wiki([(sym("M", i), "m", "Energy") for i in range(60)]),
                 "sp600": "<html>page changée</html>"}
        fetch = mock.Mock(side_effect=lambda url: pages[next(k for k, u in screener.WIKI_PAGES.items() if u == url)])
        with mock.patch.object(screener, "_fetch", fetch):
            stocks, note = screener.load_universe(date(2026, 12, 8))
            self.assertEqual(len(stocks), 120)
            self.assertEqual(stocks["MAB"], {"nom": "m", "secteur": "energie", "indice": "sp400"})
            self.assertIn("sp600 indisponible", note)
            self.assertTrue(screener.universe_path().exists())
            calls = fetch.call_count
            stocks, note = screener.load_universe(date(2026, 12, 20))       # moins d'un mois : pas de relecture
            self.assertEqual((len(stocks), fetch.call_count), (120, calls))
            fetch.side_effect = OSError("hors ligne")
            stocks, note = screener.load_universe(date(2027, 2, 1))          # trop vieux, Wikipedia muet : on garde
            self.assertEqual(len(stocks), 120)
            self.assertIn("mise à jour impossible", note)
        self.tmp.joinpath("univers.json").unlink()
        with mock.patch.object(screener, "_fetch", mock.Mock(side_effect=OSError("x"))):
            stocks, note = screener.load_universe(date(2027, 2, 1))
        self.assertEqual(stocks, {})
        self.assertIn("seuls les ETF", note)


def bars(start, step, n=300, year_end_close=None):
    out = []
    for i in range(n):
        c = start + step * i
        out.append({"t": f"{2025 if i < n - 230 else 2026}-01-01T05:00:00Z", "c": c, "h": c * 1.01, "l": c * 0.99, "v": 1000})
    return out


class TestMetricsAndQuery(unittest.TestCase):
    def test_metrics(self):
        b = bars(100, 1, 300)                      # 100 → 399, hausse régulière
        m = screener.metrics(400.0, b, 2026)
        self.assertEqual(m["prix"], 400.0)
        self.assertEqual(m["jour"], round((400 / 398 - 1) * 100, 1))
        self.assertEqual(m["20j"], round((400 / 379 - 1) * 100, 1))
        self.assertLess(m["haut52"], 0.1)
        self.assertGreater(m["bas52"], 100)
        self.assertEqual(m["ytd"], round((400 / 169 - 1) * 100, 1))   # dernière clôture de 2025 : barre 69
        self.assertIsNotNone(m["vol20"])
        self.assertEqual(screener.metrics(None, [], 2026), {})

    def cache(self):
        rows = {
            "AAA": {"type": "actions", "nom": "Alpha Health", "secteur": "sante", "indice": "sp500", "prix": 50, "20j": -12.0, "haut52": -30.0, "vol20": 25},
            "BBB": {"type": "actions", "nom": "Beta Tech", "secteur": "tech", "indice": "sp400", "prix": 8, "20j": 15.0, "haut52": -2.0, "vol20": 60},
            "CCC": {"type": "actions", "nom": "Gamma Care", "secteur": "sante", "indice": "sp600", "prix": 30, "20j": 3.0, "haut52": -10.0, "vol20": None},
            "TLT": {"type": "etf", "nom": "Trésor US 20 ans", "categorie": "obligations", "prix": 90, "20j": 1.5, "haut52": -8.0},
        }
        return {"note": "test", "titres": rows}

    def test_filters_and_sort(self):
        out = screener.run(self.cache(), ["type=actions", "secteur=sante", "tri=haut52", "sens=bas"])
        lines = out.splitlines()
        self.assertIn("2 titres sur 4", lines[0])
        self.assertTrue(lines[2].startswith("AAA | Alpha Health | sante | 50 |"))
        self.assertTrue(lines[3].startswith("CCC"))
        out = screener.run(self.cache(), ["20j_min=0", "prix_min=10"])
        self.assertIn("2 titres sur 4", out)                   # CCC et TLT
        self.assertNotIn("BBB |", out)
        self.assertIn("TLT | Trésor US 20 ans | obligations", screener.run(self.cache(), ["categorie=obligations"]))
        self.assertIn("BBB |", screener.run(self.cache(), ["nom=beta"]))
        self.assertIn("1 affichés", screener.run(self.cache(), ["n=1"]))
        self.assertNotIn("CCC |", screener.run(self.cache(), ["tri=vol20"]))   # sans la mesure : écarté du tri
        self.assertIn("Aucun titre", screener.run(self.cache(), ["20j_min=99"]))
        c = self.cache()
        c["titres"]["ASML"] = {"type": "actions", "nom": "ASML", "secteur": "tech", "indice": "etranger", "pays": "pays_bas",
                               "prix": 700, "20j": 5.0, "haut52": -15.0}
        c["titres"]["TM"] = {"type": "actions", "nom": "Toyota", "secteur": "conso_discretionnaire", "indice": "etranger",
                             "pays": "japon", "prix": 180, "20j": 1.0, "haut52": -5.0}
        out = screener.run(c, ["region=europe"])
        self.assertIn("ASML | ASML | tech (pays_bas) |", out)
        self.assertNotIn("TM |", out)
        self.assertIn("TM | Toyota", screener.run(c, ["pays=japon,france"]))
        self.assertIn("2 titres sur 6", screener.run(c, ["indice=etranger"]))

    def test_bad_arguments_explain_syntax(self):
        for bad in (["tri=pe"], ["couleur=bleu"], ["20j_min=beaucoup"], ["n=dix"], ["sens=milieu"], ["juste"]):
            out = screener.run(self.cache(), bad)
            self.assertTrue(out.startswith("Erreur"), bad)
            self.assertIn("Syntaxe", out)

    def test_build_cache_from_alpaca(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        stocks = {"AAA": {"nom": "Alpha", "secteur": "sante", "indice": "sp500"}}
        def snaps(syms):
            if "BADX" in syms:  # symbole disparu : Alpaca refuse tout le lot
                raise alpaca.AlpacaError("GET … -> HTTP 400: invalid symbol")
            return {s: {"latestTrade": {"p": 120.0}} for s in syms if s != "ETHA"}
        stocks["BADX"] = {"nom": "Disparu", "secteur": "tech", "indice": "sp600"}
        bar = lambda syms, days=30, calendar_days=None: {s: bars(100, 0.1, 260) for s in syms if s != "ETHA"}
        with mock.patch.object(screener, "load_universe", lambda today: (stocks, "note")), \
                mock.patch.object(alpaca, "get_snapshots", snaps), mock.patch.object(alpaca, "get_daily_bars", bar):
            msg = screener.build_cache(tmp, date(2026, 12, 8), chunk=40)
        cache = json.loads((tmp / "screener.json").read_text())
        self.assertEqual(cache["titres"]["AAA"]["prix"], 120.0)
        self.assertEqual(cache["titres"]["TLT"]["categorie"], "obligations")
        self.assertNotIn("ETHA", cache["titres"])                # pas de cours : écarté
        self.assertIn("Screener prêt", msg)
        self.assertNotIn("BADX", cache["titres"])                # seul le fautif est perdu, pas son lot
        self.assertEqual(cache["titres"]["ASML"]["pays"], "pays_bas")
        self.assertEqual(cache["titres"]["AAA"]["pays"], "etats_unis")

    def test_outage_does_not_split_the_batch(self):
        """Alpaca en panne ou saturé : un seul essai par lot, pas des centaines d'appels titre par titre."""
        for err in (OSError("délai dépassé"), alpaca.AlpacaError("GET … -> HTTP 429: too many requests"), alpaca.AlpacaError("GET … -> HTTP 503: x")):
            snaps = mock.Mock(side_effect=err)
            with mock.patch.object(alpaca, "get_snapshots", snaps):
                self.assertEqual(screener._fetch_prices(["A", "B", "C"]), ({}, {}, ["A", "B", "C"]))
            self.assertEqual(snaps.call_count, 1)


if __name__ == "__main__":
    unittest.main()
