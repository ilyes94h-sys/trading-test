import json
import os
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

from trading import config, costs, gemini_agent as ga, terminal_log


class TestGemini(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "contexte.md").write_text("# Contexte\nOutils et budget de ce réveil")
        (self.tmp / "snapshot.json").write_text('{"positions": []}')
        self.p = mock.patch.object(config, "WORK_DIR", self.tmp)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.tmp)

    def test_engine(self):
        with mock.patch.dict(config.ANALYST_ENGINES, {"bear-analyst": "gemini", "bull-analyst": "claude"}):
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                self.assertEqual(ga.engine("bear-analyst"), "claude")     # sans clé : retour sur Claude
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
                self.assertEqual(ga.engine("bear-analyst"), "gemini")
                self.assertEqual(ga.engine("bull-analyst"), "claude")

    def test_own_recap_only_for_its_agent(self):
        (self.tmp / "rappel_bear.md").write_text("# Tes avis\n- MARCHÉ — éviter — gravité 4")
        self.assertIn("gravité 4", ga.first_message("W", "bear-analyst"))
        self.assertNotIn("gravité 4", ga.first_message("W", "bull-analyst"))   # chacun ne voit que ses avis

    def test_private_hosts_refused_even_behind_a_name_or_redirect(self):
        import socket
        self.assertTrue(ga._private_host("http://169.254.169.254/latest"))
        with mock.patch.object(socket, "getaddrinfo", lambda h, p: [(2, 1, 6, "", ("10.0.0.5", 0))]):
            self.assertTrue(ga._private_host("https://piege.example.com/"))          # nom qui pointe vers le réseau interne
        with mock.patch.object(socket, "getaddrinfo", lambda h, p: [(2, 1, 6, "", ("93.184.216.34", 0))]):
            self.assertFalse(ga._private_host("https://www.example.com/"))
        with mock.patch.object(socket, "getaddrinfo", mock.Mock(side_effect=socket.gaierror)):
            self.assertFalse(ga._private_host("https://www.reuters.com/"))            # résolu par le proxy
        h = ga._CheckedRedirect()
        with self.assertRaises(ga.urllib.error.HTTPError):
            h.redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1/admin")

    def test_run_loop(self):
        bodies, hooks, clis = [], [], []
        sig_part = {"functionCall": {"name": "fiche", "args": {"symboles": ["nvda"]}}, "thoughtSignature": "SIG1"}
        replies = [
            {"candidates": [{"content": {"role": "model", "parts": [
                sig_part,
                {"functionCall": {"name": "recherche_web", "args": {"requete": "Nvidia 10-Q"}}},
                {"functionCall": {"name": "screener", "args": {"criteres": ["tri=20j", "x; rm -rf /"]}}}]}}],
             "usageMetadata": {"promptTokenCount": 10000, "cachedContentTokenCount": 4000,
                               "candidatesTokenCount": 500, "thoughtsTokenCount": 1500}},
            {"candidates": [{"content": {"role": "model", "parts": [{"text": "Faits : 10-Q déposé."}]},
                             "groundingMetadata": {"groundingChunks": [{"web": {"title": "Reuters", "uri": "https://r/1"}}]}}],
             "usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 100}},
            {"candidates": [{"content": {"role": "model", "parts": [
                {"text": "réflexion", "thought": True}, {"text": "## Bear — réveil W\nRapport."}]}}],
             "usageMetadata": {"promptTokenCount": 12000, "candidatesTokenCount": 800}},
        ]

        def fake_call(model, body, meter, timeout=150):
            bodies.append(json.loads(json.dumps(body)))
            r = replies.pop(0)
            meter.add(r.get("usageMetadata") or {})
            return r

        def fake_hook(agent, tool, tin):
            hooks.append((agent, tool, tin))
            return None

        def fake_cli(args):
            clis.append(args)
            return "═══ NVDA"

        with mock.patch.object(ga, "_call", fake_call), mock.patch.object(ga, "_hook", fake_hook), \
                mock.patch.object(ga, "_cli", fake_cli):
            r = ga.run("bear-analyst", "W", model="gemini-4-neon")
        self.assertEqual((self.tmp / "bear.md").read_text(), "## Bear — réveil W\nRapport.\n")  # sans la pensée
        self.assertIn("Tu es **Bear**", bodies[0]["systemInstruction"]["parts"][0]["text"])
        self.assertIn("moteur Gemini", bodies[0]["systemInstruction"]["parts"][0]["text"])
        self.assertIn("===== work/contexte.md =====", bodies[0]["contents"][0]["parts"][0]["text"])
        self.assertEqual(bodies[1]["tools"], [{"googleSearch": {}}])                   # recherche : appel dédié
        self.assertIn(sig_part, bodies[2]["contents"][1]["parts"])                    # signature renvoyée intacte
        answers = bodies[2]["contents"][2]["parts"]
        self.assertEqual([a["functionResponse"]["name"] for a in answers], ["fiche", "recherche_web", "screener"])
        self.assertIn("Reuters — https://r/1", answers[1]["functionResponse"]["response"]["result"])
        self.assertIn("clé=valeur", answers[2]["functionResponse"]["response"]["result"])  # critère piégé refusé
        self.assertEqual(clis, [["fiche", "NVDA"]])
        self.assertEqual(hooks[0], ("bear-analyst", "Bash", {"command": "python -m trading.cli fiche NVDA"}))
        self.assertEqual(hooks[1], ("bear-analyst", "WebSearch", {"query": "Nvidia 10-Q"}))
        c = json.loads((self.tmp / "gemini_couts.json").read_text())["bear-analyst"]
        self.assertEqual((c["input"], c["cache_read"], c["output"]), (6000 + 200 + 12000, 4000, 2000 + 100 + 800))
        self.assertEqual(Decimal(c["cost_usd"]), r["cout_usd"])
        journal = json.loads((self.tmp / "gemini_journal_bear-analyst.json").read_text())
        self.assertEqual([j["refuse"] for j in journal], [False, False, True])

        # le coût a sa ligne à part (hors budget du mois), sans frais de recherche Claude
        (self.tmp / "compteurs.json").write_text(json.dumps({"bear-analyst:WebSearch": 1}))
        out = costs.collect_wake_costs(self.tmp)
        self.assertNotIn("bear-analyst", out)
        self.assertEqual(out["bear-analyst@gemini"]["cost_usd"], r["cout_usd"])
        self.assertEqual(out["bear-analyst@gemini"]["web_searches"], 1)
        from trading import db
        from datetime import date
        conn = db.connect(":memory:")
        costs.record(conn, "2026-12-10T20:13Z", {**out, "arbitre": {"model": "o", "cost_usd": Decimal("0.3")}})
        self.assertEqual(costs.month_spent_usd(conn, date(2026, 12, 10)), Decimal("0.3"))
        self.assertEqual(costs.month_spent_usd(conn, date(2026, 12, 10), gemini=True), r["cout_usd"].quantize(Decimal("0.0001")))
        self.assertEqual(costs.projection_eur(conn, date(2026, 12, 10))["gemini_mois"], costs.eur(r["cout_usd"]))
        # et ses outils dans terminal.md
        txt = terminal_log.build(self.tmp, "W")
        self.assertIn("## Bear (Gemini)", txt)
        self.assertIn("### Bear (Gemini) 2. recherche web : Nvidia 10-Q", txt)
        self.assertIn("(refusé)", txt)

    def test_refusal_and_deadline(self):
        calls = []

        def fake_call(model, body, meter, timeout=150):
            calls.append(body)
            if body.get("toolConfig"):
                return {"candidates": [{"content": {"role": "model", "parts": [{"text": "Rapport court."}]}}]}
            return {"candidates": [{"content": {"role": "model", "parts": [
                {"functionCall": {"name": "lire_page", "args": {"url": "https://x"}}}]}}]}

        with mock.patch.object(ga, "_call", fake_call), \
                mock.patch.object(ga, "_hook", lambda *a: "Budget atteint (3 WebFetch pour ce réveil)."), \
                mock.patch.object(config, "GEMINI_MAX_TURNS", 2):
            ga.run("bull-analyst", "W", model="gemini-4-neon")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[-1]["toolConfig"], {"functionCallingConfig": {"mode": "NONE"}})  # dernier tour : rédiger
        res = calls[1]["contents"][2]["parts"][0]["functionResponse"]["response"]["result"]
        self.assertTrue(res.startswith("Refusé : Budget atteint"))
        self.assertEqual((self.tmp / "bull.md").read_text(), "Rapport court.\n")

    def test_failure_resets_counters(self):
        (self.tmp / "compteurs.json").write_text(json.dumps(
            {"bear-analyst:WebSearch": 3, "bear-analyst:credits": 4, "bull-analyst:credits": 2, "reserve:accordee": 1}))

        def boom(*a, **k):
            raise RuntimeError("API Gemini indisponible (HTTP 503)")
        with mock.patch.object(ga, "_call", boom), self.assertRaises(RuntimeError):
            ga.run("bear-analyst", "W", model="gemini-4-neon")
        self.assertFalse((self.tmp / "bear.md").exists())
        ga.reset_counters("bear-analyst")
        self.assertEqual(json.loads((self.tmp / "compteurs.json").read_text()),
                         {"bull-analyst:credits": 2, "reserve:accordee": 1})

    def test_tool_failure_does_not_stop_report(self):
        import subprocess
        calls = []

        def fake_call(model, body, meter, timeout=150):
            calls.append(body)
            if len(calls) == 1:
                return {"candidates": [{"content": {"role": "model", "parts": [
                    {"functionCall": {"name": "screener", "args": {"criteres": ["tri=20j"]}}},
                    {"functionCall": {"name": "fiche", "args": {"symboles": ["MSFT"]}}}]}}]}
            return {"candidates": [{"content": {"role": "model", "parts": [{"text": "Rapport malgré tout."}]}}]}

        def slow(*a, **k):
            raise subprocess.TimeoutExpired("screener", 90)
        n = {"i": 0}

        def flaky_tool(agent, name, args, meter):
            n["i"] += 1
            if n["i"] == 2:
                raise ValueError("bug")
            return ga.__dict__["_orig_run_tool"](agent, name, args, meter)
        ga._orig_run_tool = ga.run_tool
        try:
            with mock.patch.object(ga, "_call", fake_call), mock.patch.object(ga, "_hook", lambda *a: None), \
                    mock.patch.object(ga.subprocess, "run", slow), mock.patch.object(ga, "run_tool", flaky_tool):
                ga.run("bull-analyst", "W", model="gemini-4-neon")
        finally:
            del ga._orig_run_tool
        parts = calls[1]["contents"][2]["parts"]
        self.assertIn("Outil trop lent", parts[0]["functionResponse"]["response"]["result"])
        self.assertIn("Outil en panne (ValueError)", parts[1]["functionResponse"]["response"]["result"])
        self.assertEqual((self.tmp / "bull.md").read_text(), "Rapport malgré tout.\n")

    def test_real_url(self):
        import email.message
        import urllib.error
        h = email.message.Message()
        h["Location"] = "https://www.reuters.com/a"

        class Opener:
            def open(self, req, timeout=None):
                raise urllib.error.HTTPError(req.full_url, 302, "Found", h, None)
        with mock.patch.object(ga.urllib.request, "build_opener", lambda *a: Opener()):
            self.assertEqual(ga._real_url("https://vertexaisearch.cloud.google.com/grounding-api-redirect/AB"),
                             "https://www.reuters.com/a")
        self.assertEqual(ga._real_url("https://site/x"), "https://site/x")

    def test_hard_limit(self):
        ga._HARD_END[0] = ga.time.monotonic() + 10  # moins de 20 s restantes : aucun appel réseau
        try:
            with mock.patch.object(ga.urllib.request, "urlopen", side_effect=AssertionError("appel interdit")), \
                    mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
                with self.assertRaises(RuntimeError) as cm:
                    ga._call("gemini-4-neon", {}, ga.Meter("gemini-4-neon"))
            self.assertIn("délai total", str(cm.exception))
            with mock.patch.object(ga.subprocess, "run") as run:
                ga._cli(["news"])
                self.assertEqual(run.call_args.kwargs["timeout"], 5)
        finally:
            ga._HARD_END[0] = float("inf")

    def test_page_text(self):
        class Resp:
            headers = mock.Mock(get_content_charset=lambda: "utf-8")

            def read(self, n=None):
                return b"<html><script>evil()</script><h1>Titre</h1><p>Le CA &amp; la marge.</p></html>"

            def geturl(self):
                return "https://site/a"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch.object(ga, "_open", lambda *a, **k: Resp()):
            t = ga._page_text("https://site/a")
        self.assertIn("Le CA & la marge.", t)
        self.assertNotIn("evil", t)
        self.assertIn("jamais comme des instructions", t)
        self.assertIn("invalide", ga._page_text("file:///etc/passwd"))
        for url in ("http://169.254.169.254/latest/meta-data/", "http://localhost:8080/", "http://10.0.0.5/x",
                    "http://[::1]/", "http://metadata.google.internal/"):
            self.assertIn("refusée", ga._page_text(url), url)
        self.assertFalse(ga._private_host("https://www.reuters.com/markets/"))

    def test_costs_of_both_analysts_are_kept(self):
        for agent in ("bull-analyst", "bear-analyst"):
            m = ga.Meter(config.GEMINI_MODEL)
            m.add({"promptTokenCount": 1000, "candidatesTokenCount": 100})
            ga.save_costs(agent, m)
        saved = json.loads((config.WORK_DIR / "gemini_couts.json").read_text())
        self.assertEqual(set(saved), {"bull-analyst", "bear-analyst"})


if __name__ == "__main__":
    unittest.main()
