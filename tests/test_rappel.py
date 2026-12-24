"""Bull et Bear relisent les lignes clés de leurs propres rapports des derniers réveils."""
import shutil
import tempfile
import unittest
from pathlib import Path

from trading import memory

BEAR = """## Bear — réveil {w}
### Alertes (2 à 4, par gravité décroissante)
- **MARCHÉ — éviter — gravité {g}**
  Risque : long texte qu'on ne recopie pas.
  Échéance : 23/12
  Ce qui me ferait changer d'avis : VIX sous {v}.
### Sur le portefeuille
- concentration : à ne pas recopier
### Sources
- titre — https://exemple.com — date
"""


class TestOwnRecap(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for i, day in enumerate(("10", "11", "15", "16")):
            d = self.tmp / "2026" / "12" / f"2026-12-{day}T2013Z"
            d.mkdir(parents=True)
            (d / "bear.md").write_text(BEAR.format(w=day, g=5 - i % 2, v=18 + 2 * i))
            (d / "bull.md").write_text(f"## Bull\n### Idées\n- **SPY** — achat — conviction 5/5 — long terme\n"
                                       f"  Thèse : ...\n  Ce qui invaliderait la thèse : clôture sous 68{i} $.\n")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_last_three_reports_key_lines_only(self):
        r = memory.own_recap("bear", self.tmp, 3)
        self.assertNotIn("2026-12-10", r)                                   # seulement les 3 derniers
        self.assertEqual(r.count("### Réveil du"), 3)
        self.assertIn("- MARCHÉ — éviter — gravité 4\n  Ce qui me ferait changer d'avis : VIX sous 24.", r)
        self.assertNotIn("Risque", r)
        self.assertNotIn("concentration", r)                                # 1re rubrique seulement
        self.assertNotIn("exemple.com", r)
        self.assertNotIn("SPY", r)                                          # jamais les avis de l'autre
        self.assertIn("change d'avis", r)

    def test_positions_section_comes_first(self):
        """24/12/2026 : les positions détenues ouvrent le rapport ; le rappel garde les idées et les alertes."""
        text = ("## Bull\n### Positions détenues (toutes)\n- REGN : thèse intacte\n### Idées (1 à 3)\n- GD — achat — conviction 4\n"
                "  Ce qui invaliderait la thèse : retard des sous-marins\n### Sources\n- x")
        self.assertEqual(memory._report_key_lines(text),
                         ["- GD — achat — conviction 4", "  Ce qui invaliderait la thèse : retard des sous-marins"])
        self.assertEqual(memory._report_key_lines(text.replace("### Idées", "### **Alertes**")),
                         ["- GD — achat — conviction 4", "  Ce qui invaliderait la thèse : retard des sous-marins"])

    def test_bull_and_empty(self):
        r = memory.own_recap("bull", self.tmp, 3)
        self.assertIn("- SPY — achat — conviction 5/5 — long terme\n  Ce qui invaliderait la thèse : clôture sous 683 $.", r)
        self.assertNotIn("MARCHÉ", r)
        self.assertEqual(memory.own_recap("bull", self.tmp / "vide", 3), "")


if __name__ == "__main__":
    unittest.main()
