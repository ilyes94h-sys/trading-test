import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trading import alpaca, integrity


class TestIntegrity(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        shutil.copytree(integrity.REPO / "trading", self.root / "trading")
        (self.root / "CLAUDE.md").write_text("procédure")

    def test_detects_any_change(self):
        ref = integrity.current_hash(self.root)
        with mock.patch.dict(os.environ, {"RISK_FILES_SHA256": ref}):
            self.assertEqual(integrity.check(self.root), (True, ""))
            cfg = self.root / "trading" / "config.py"
            cfg.write_text(cfg.read_text().replace("MAX_POSITION_PCT", "MAX_POSITION_PCT_X", 1))
            ok, why = integrity.check(self.root)
            self.assertFalse(ok)
            self.assertIn("Ordres bloqués", why)
            (self.root / "CLAUDE.md").unlink()                        # supprimer un fichier compte aussi
            self.assertNotEqual(integrity.current_hash(self.root), ref)

    def test_missing_reference_blocks(self):
        with mock.patch.dict(os.environ, {"RISK_FILES_SHA256": ""}):
            ok, why = integrity.check()
            self.assertFalse(ok)
            self.assertIn(integrity.current_hash(), why)
            with self.assertRaises(integrity.TamperError):           # dernier verrou dans le client Alpaca
                alpaca.submit_limit_order("MSFT", "buy", 1, 100, "x")

    def test_line_endings_do_not_matter(self):
        p = self.root / "CLAUDE.md"
        p.write_bytes(b"a\nb\n")
        h = integrity.current_hash(self.root)
        p.write_bytes(b"a\r\nb\r\n")
        self.assertEqual(integrity.current_hash(self.root), h)


if __name__ == "__main__":
    unittest.main()
