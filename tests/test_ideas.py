"""Suivi des idées de Bull et Bear : lecture des rapports, répétitions, écart à SPY, tableau des soirs de résumé."""
import unittest
from datetime import date, timedelta
from unittest import mock

from trading import alpaca, db, ideas


def bull(*lines):
    return "## Bull\n### Positions détenues\n- REGN : intacte\n### Idées (2 à 3)\n" + "\n".join(f"- {x}\n  Thèse : ..." for x in lines) + "\n### Sources\n- x — y — z"


def bear(*lines):
    return "## Bear\n### Alertes\n" + "\n".join(f"- {x}\n  Risque : ..." for x in lines) + "\n### Sur le portefeuille\n- cash : ..."


def bars(start_price, daily, days=420, first=date(2026, 12, 1)):
    return [{"t": f"{first + timedelta(days=n)}T05:00:00Z", "c": start_price + daily * n} for n in range(days) if (first + timedelta(days=n)).weekday() < 5]


MONTH = {"period_type": "monthly", "period_key": "2027-01", "start_date": "2027-01-01", "end_date": "2027-01-31"}
Q1 = {"period_type": "quarterly", "period_key": "2027-Q1", "start_date": "2027-01-01", "end_date": "2027-03-31"}
Q3 = {"period_type": "quarterly", "period_key": "2027-Q3", "start_date": "2027-07-01", "end_date": "2027-09-30"}


class TestIdeas(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.bars = {"SPY": bars(100, 0.1), "AMZN": bars(100, 0.2), "NVDA": bars(100, -0.1)}
        p = mock.patch.object(alpaca, "get_daily_bars", side_effect=lambda s, **k: {x: self.bars[x] for x in s if x in self.bars})
        self.get = p.start()
        self.addCleanup(p.stop)

    def wake(self, day, b="", r=""):
        wid = f"{day}T20:13Z"
        self.conn.execute("INSERT INTO wakes(id, started_at, bull_report, bear_report) VALUES (?,?,?,?)", (wid, wid, b, r))
        return wid

    def order(self, wid, sym, side, filled="1"):
        self.conn.execute("INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, status, filled_qty) VALUES (?,'','',?,?,'x',?)",
                          (wid, sym, side, filled))

    def test_parse_real_titles(self):
        got = lambda t: [(i["symbol"], i["action"], i["score"]) for i in ideas.parse(t)]
        self.assertEqual(got(bull("**VLO — achat — conviction 5/5 — 6 à 12 mois**", "**SPY** — renforcer — conviction 3/5 — long",
                                  "GD — achat (5 à 6 %) — conviction 4 — 6 à 18 mois", "BRK.B – achat – conviction : 3 – 1 an")),
                         [("VLO", "achat", 5), ("MARCHÉ", "renforcer", 3), ("GD", "achat", 4), ("BRK.B", "achat", 3)])
        self.assertEqual(got(bear("**MARCHÉ (SPY) — surveiller (pas de tranche 2) — gravité 4**", "NVDA / AMD — éviter — gravité 4", "Rien à signaler")),
                         [("MARCHÉ", "surveiller", 4), ("NVDA", "éviter", 4), ("AMD", "éviter", 4)])
        self.assertEqual(got(None), [])

    def test_repeated_idea_counts_once(self):
        for d in ("2026-12-31", "2027-01-07", "2027-01-14"):
            self.wake(d, bull(f"AMZN — achat — conviction {4 if d < '2027' else 3} — 1 an"), bear("AMZN — surveiller — gravité 2"))
        self.wake("2027-01-21", r=bear("AMZN — éviter — gravité 4"))                   # Bear change d'avis : nouvelle entrée
        self.wake("2027-04-01", bull("AMZN — achat — conviction 4 — 1 an"))           # plus citée depuis longtemps : nouvelle idée
        got = [(i["agent"], i["action"], str(i["day"]), len(i["wakes"])) for i in ideas.load(self.conn)]
        self.assertEqual(got, [("bull", "achat", "2026-12-31", 3), ("bear", "surveiller", "2026-12-31", 3),
                               ("bear", "éviter", "2027-01-21", 1), ("bull", "achat", "2027-04-01", 1)])

    def test_table(self):
        w = self.wake("2026-12-31", bull("AMZN — achat — conviction 4 — 1 an", "ZZZZ — achat — conviction 3 — 1 an"),
                      bear("NVDA — éviter — gravité 4", "MARCHÉ — surveiller — gravité 3"))
        self.order(w, "AMZN", "buy")
        self.order(w, "NVDA", "buy", filled=None)                                       # jamais exécuté
        self.assertEqual(ideas.table(self.conn, [], date(2027, 2, 4)), "")             # soir sans résumé : rien
        self.assertEqual(ideas.table(self.conn, [MONTH], date(2027, 2, 4)), "")        # résumé mensuel : trop tôt pour juger
        self.get.assert_not_called()
        t = ideas.table(self.conn, [Q1], date(2027, 2, 4))
        self.assertIn("| 31/12/2026 | Bull | AMZN | achat | 4 | oui | +2.7 |  |  |  |", t)  # 106 → 111,8 contre 103 → 105,9 (31/12 → 29/01)
        self.assertIn("| 31/12/2026 | Bull | ZZZZ | achat | 3 | non | n.d. |", t)
        self.assertIn("| 31/12/2026 | Bear | NVDA | éviter | 4 | oui | -5.8 |", t)
        self.assertIn("| 31/12/2026 | Bear | MARCHÉ | surveiller | 3 | - | +2.8 |", t)
        self.assertIn("pas de bilan possible", t)
        self.assertEqual(ideas.table(self.conn, [Q3], date(2027, 10, 7)), "")

    def test_stats_after_three_months_and_frozen(self):
        w = self.wake("2026-12-31", bull("AMZN — achat — conviction 4 — 1 an", "NVDA — achat — conviction 3 — 1 an"), bear("AMZN — vendre — gravité 4"))
        self.order(w, "AMZN", "sell")
        self.assertIn("| Bear | AMZN | vendre | 4 | oui |", ideas.table(self.conn, [Q1], date(2027, 2, 4)))
        t = ideas.table(self.conn, [MONTH, Q1], date(2027, 4, 1))
        self.assertIn("- Bull, idées, à 3 mois : 1 sur 2 devant SPY", t)
        self.assertIn("notes 4-5 : 1 sur 1 devant SPY", t)
        self.assertIn("- Bear, alertes « vendre, alléger, éviter », à 3 mois : 0 sur 1 derrière SPY", t)
        self.bars = {}                                                                  # mesures déjà faites : relues en base
        self.assertEqual(ideas.table(self.conn, [MONTH, Q1], date(2027, 4, 1)), t)

    def test_delisted_and_dates(self):
        self.assertEqual(ideas.due_day(date(2026, 11, 30), 3), date(2027, 2, 28))
        self.assertEqual(ideas.due_day(date(2026, 12, 31), 12), date(2027, 12, 31))
        self.assertIsNone(ideas._change(bars(10, 0, days=40), date(2026, 12, 31), date(2027, 3, 31)))


if __name__ == "__main__":
    unittest.main()
