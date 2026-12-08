import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from trading import config, terminal_log


def use(uid, name, inp):
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": uid, "name": name,
                                                                       "input": inp}]}})


def res(uid, text, err=False, as_list=False):
    content = [{"type": "text", "text": text}] if as_list else text
    return json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": uid,
                                                                  "content": content, "is_error": err}]}})


class TestTerminalLog(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _wake(self):
        main = self.tmp / "sess.jsonl"
        main.write_text("")
        sub = self.tmp / "sess" / "subagents"
        sub.mkdir(parents=True)
        (sub / "agent-b.jsonl").write_text("\n".join([
            use("t1", "Bash", {"command": "python -m trading.cli screener secteur=sante  tri=perf_20j"}),
            res("t1", "SYM  perf_20j\nAMGN 4.1", as_list=True),
            use("t2", "Read", {"file_path": "work/contexte.md"}),          # ignoré
            res("t2", "contenu du contexte"),
            use("t3", "WebSearch", {"query": "Amgen catalyst 2027"}),
            res("t3", "x" * 5000),
            use("t4", "Bash", {"command": "python -m trading.cli fiche NVDA AVGO MSFT"}),
            res("t4", "Crédits épuisés", err=True),
            use("t5", "Bash", {"command": "ls work"}),                       # ignoré
            res("t5", "fichiers"),
            use("t6", "WebFetch", {"url": "https://exemple.com/a", "prompt": "résume"}),
            "pas du json",
        ]))
        (sub / "agent-c.jsonl").write_text(res("zz", "rien"))
        (sub / "agent-c.meta.json").write_text('{"agentType": "arbitre"}')
        work = self.tmp / "work"
        work.mkdir()
        (work / "session.json").write_text(json.dumps({"transcript_path": str(main)}))
        (work / "agents.json").write_text(json.dumps({"b": {"type": "bull-analyst", "path": str(sub / "agent-b.jsonl")}}))
        return work

    def test_build(self):
        txt = terminal_log.build(self._wake(), "2026-12-08T20:13Z")
        self.assertIn("### Bull 1. screener secteur=sante tri=perf_20j\n~~~~text\nSYM  perf_20j\nAMGN 4.1\n~~~~", txt)
        self.assertIn("### Bull 2. recherche web : Amgen catalyst 2027", txt)
        self.assertIn("coupé : 2000 caractères de plus", txt)          # 5 000 - 3 000
        self.assertIn("### Bull 3. fiche NVDA AVGO MSFT (refusé)\n~~~~text\nCrédits épuisés", txt)
        self.assertIn("### Bull 4. lecture de page : https://exemple.com/a\n~~~~text\n(pas de résultat)", txt)
        self.assertNotIn("contexte", txt.split("## Bull")[1].split("## Arbitre")[0].replace("contexte.md", ""))
        self.assertNotIn("ls work", txt)
        self.assertIn("## Arbitre\n\nAucun outil", txt)

    def test_build_without_transcripts(self):
        work = self.tmp / "w"
        work.mkdir()
        self.assertIsNone(terminal_log.build(work, "x"))

    def test_purge_old(self):
        txt = terminal_log.build(self._wake(), "2026-11-01T20:13Z")
        old = self.tmp / "archives" / "2026" / "11" / "2026-11-01T2013Z"
        new = self.tmp / "archives" / "2026" / "12" / "2026-12-01T2013Z"
        for d in (old, new):
            d.mkdir(parents=True)
            (d / "terminal.md").write_text(txt)
        self.assertEqual(terminal_log.purge_old(self.tmp / "archives", date(2026, 12, 8)), 1)
        short = (old / "terminal.md").read_text()
        self.assertIn("### Bull 1. screener secteur=sante tri=perf_20j", short)
        self.assertIn("### Bull 3. fiche NVDA AVGO MSFT (refusé)", short)
        self.assertNotIn("AMGN 4.1", short)
        self.assertNotIn("~~~~", short)
        self.assertIn(terminal_log.PURGED_MARK, short)
        self.assertEqual((new / "terminal.md").read_text(), txt)       # 7 jours : intact
        self.assertEqual(terminal_log.purge_old(self.tmp / "archives", date(2026, 12, 8)), 0)  # déjà fait
        self.assertEqual(config.TERMINAL_LOG_FULL_DAYS, 30)


if __name__ == "__main__":
    unittest.main()
