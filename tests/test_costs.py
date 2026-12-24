import json
import shutil
import tempfile
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from trading import config, costs, db


def line(model, mid, i=0, w=0, r=0, o=0, side=False):
    return json.dumps({"type": "assistant", "isSidechain": side, "message": {
        "id": mid, "model": model, "usage": {"input_tokens": i, "cache_creation_input_tokens": w,
                                             "cache_read_input_tokens": r, "output_tokens": o}}})


class TestCosts(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_prices(self):
        # Fable 5.2 : 1M en entrée = 8 $, 1M en sortie = 40 $, 1M lus en cache = 0,20 $, 1M écrits = 10 $
        u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000,
             "cache_creation_input_tokens": 1_000_000}
        self.assertEqual(costs.usage_cost("claude-fable-5-2", u), D("58.20"))
        self.assertEqual(costs.usage_cost("claude-haiku-5-5", {"input_tokens": 50_000, "output_tokens": 2_000}),
                         D("0.006"))
        # Haiku au-delà de 100k tokens de prompt : 5x plus cher
        self.assertEqual(costs.usage_cost("claude-haiku-5-5", {"input_tokens": 200_000}), D("0.1"))
        # modèle inconnu de la famille sonnet
        self.assertEqual(costs.usage_cost("claude-sonnet-9", {"output_tokens": 1_000_000}), D("10"))

    def test_transcript_dedup_and_collect(self):
        main = self.tmp / "sess.jsonl"
        main.write_text("\n".join([
            line("claude-haiku-5-5", "m1", i=1000, o=100),
            line("claude-haiku-5-5", "m1", i=1000, o=100),          # même message, deux blocs
            line("claude-haiku-5-5", "m2", r=20000, o=50),
            line("claude-fable-5-2", "s1", i=999999, side=True),    # sous-agent ancien format : ignoré
            "pas du json",
        ]))
        sub = self.tmp / "sess" / "subagents"
        sub.mkdir(parents=True)
        (sub / "agent-a.jsonl").write_text(line("claude-fable-5-2", "x", i=5000, w=10000, r=50000, o=3000))
        (sub / "agent-b.jsonl").write_text(line("claude-sonnet-5-5", "y", i=8000, o=900))
        (sub / "agent-b.meta.json").write_text('{"agentType": "bull-analyst"}')
        work = self.tmp / "work"
        work.mkdir()
        (work / "session.json").write_text(json.dumps({"transcript_path": str(main)}))
        (work / "agents.json").write_text(json.dumps({"a": {"type": "arbitre", "path": str(sub / "agent-a.jsonl")}}))
        (work / "compteurs.json").write_text(json.dumps({"bull-analyst:WebSearch": 3, "bear-analyst:WebSearch": 2}))
        c = costs.collect_wake_costs(work)
        self.assertEqual(c["orchestrateur"]["input"], 1000)
        self.assertEqual(c["arbitre"]["cost_usd"], D("0.27"))  # 0.04 + 0.10 + 0.01 + 0.12
        self.assertEqual(c["bull-analyst"]["web_searches"], 3)
        self.assertEqual(c["bull-analyst"]["cost_usd"], D("0.055"))  # 0.016 + 0.009 + 3 x 0.01
        self.assertEqual(c["bear-analyst"]["cost_usd"], D("0.02"))   # recherches seules

    def test_adaptive_budget(self):
        conn = db.connect(":memory:")
        today = date(2026, 12, 7)  # lundi : 19 jours ouvrés restants x 1 réveil
        b = costs.compute_budget(conn, today)
        self.assertEqual(b["reveils_restants"], 19 * config.WAKES_PER_DAY)
        self.assertIn(b["mode"], ("normal", "large"))
        self.assertGreaterEqual(b["recherches_par_analyste"], 5)  # 15 € sur 19 réveils : marge confortable
        self.assertTrue(config.SEARCHES_MIN <= b["recherches_par_analyste"] <= config.SEARCHES_MAX)
        self.assertEqual(b["credits"], config.TERMINAL_CREDITS)

        def spend(eur):
            conn.execute("INSERT INTO api_costs(wake_id, agent, cost_usd) VALUES ('2026-12-01T14:13Z','x',?)",
                         (str(D(eur) * config.USD_PER_EUR),))
        spend(14.6)  # le mois chauffe : objectif de 15 € presque atteint
        tight = costs.compute_budget(conn, today)
        self.assertEqual(tight["mode"], "économie")
        self.assertEqual(tight["recherches_par_analyste"], config.SEARCHES_MIN)
        self.assertEqual(tight["lectures_par_analyste"], 0)
        self.assertEqual(tight["reserve_reveil"], 0)
        self.assertEqual(set(tight["credits"].values()), {config.TERMINAL_CREDITS_ECONOMY})
        spend(5.6)  # 19,60 € : un réveil de plus risquerait de dépasser 20 €
        stop = costs.compute_budget(conn, today)
        self.assertEqual(stop["mode"], "arrêt")
        self.assertEqual(set(stop["credits"].values()), {0})
        # le coût mesuré par recherche se recale sur l'historique
        conn3 = db.connect(":memory:")
        for k in range(3):
            conn3.execute("INSERT INTO api_costs(wake_id, agent, web_searches, cost_usd) VALUES (?, 'bull-analyst', 4, ?)",
                          (f"2026-12-0{k + 1}T20:13Z", str(config.ANALYST_BASE_COST_USD + D("0.2"))))  # 0,05 $ par recherche
        self.assertEqual(costs.compute_budget(conn3, today)["cout_par_recherche_estime_eur"],
                         float(costs.eur(D("0.05"))))
        # fin de mois avec de la marge : plus de recherches, et la réserve est pleine
        end = costs.compute_budget(db.connect(":memory:"), date(2026, 12, 31))
        self.assertEqual((end["mode"], end["reserve_reveil"]), ("large", config.RESERVE_MAX_PER_WAKE))

    def test_budget_counts_only_agent_days(self):
        conn = db.connect(":memory:")
        left = lambda d, **k: costs.remaining_wakes(conn, d, **k)
        self.assertEqual(left(date(2027, 1, 4)), 1 + 4)                        # jeudis 7, 14, 21 et 28, plus ce soir si exceptionnel
        self.assertEqual(left(date(2027, 1, 7)), 4)
        self.assertEqual(left(date(2027, 1, 8), include_current=False), 3)
        for k in range(1, 8):                                                 # les jours sans agents ne faussent pas le coût habituel
            conn.execute("INSERT INTO api_costs(wake_id, agent, cost_usd) VALUES (?, 'orchestrateur', '0.01')", (f"2027-01-1{k}T20:13Z",))
        for k in range(3):
            conn.execute("INSERT INTO api_costs(wake_id, agent, cost_usd) VALUES (?, 'arbitre', '0.70')", (f"2027-01-0{k + 1}T20:13Z",))
        self.assertEqual(costs.projection_eur(conn, date(2027, 1, 18))["moyenne_reveil"], costs.eur(D("0.70")))
        self.assertGreater(costs.compute_budget(conn, date(2027, 1, 21))["cout_fixe_estime_eur"], 0.6)

    def test_reserve_follows_month_margin(self):
        conn = db.connect(":memory:")
        today = date(2026, 12, 7)
        frugal = costs.compute_budget(conn, today)["reserve_reveil"]
        conn.execute("INSERT INTO api_costs(wake_id, agent, cost_usd) VALUES ('2026-12-01T14:13Z','x',?)",
                     (str(D(11) * config.USD_PER_EUR),))   # 11 € dépensés dès le début du mois
        tight = costs.compute_budget(conn, today)
        self.assertLessEqual(tight["reserve_reveil"], frugal)
        if tight["mode"] == "normal":                      # la réserve ne doit pas faire sortir de l'objectif
            self.assertLess(tight["reserve_reveil"], config.RESERVE_MAX_PER_WAKE)

if __name__ == "__main__":
    unittest.main()
