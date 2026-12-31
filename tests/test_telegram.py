"""Relève horaire des réponses Telegram : un accord du vendredi doit survivre jusqu'au lundi."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trading import config, db, telegram

REAL_WINDOW = telegram.in_wake_window


class TestReleve(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for p in (mock.patch.object(config, "DATA_DIR", self.tmp),
                  mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "42"})):
            p.start()
            self.addCleanup(p.stop)
        self.updates, self.sent, self.offsets = [], [], []
        p = mock.patch.object(telegram, "in_wake_window", lambda now=None: False)
        p.start()
        self.addCleanup(p.stop)

    def fake_call(self, method, payload):
        if method == "getUpdates":  # comme Telegram : un offset efface toutes les réponses de numéro plus petit
            off = payload.get("offset")
            self.offsets.append(off)
            if off is not None:
                self.updates = [u for u in self.updates if u["update_id"] >= off]
            return {"result": list(self.updates)}
        if method == "sendMessage":
            self.sent.append(payload["text"])
        return {"ok": True}

    def msg(self, uid, text, sender=42):
        return {"update_id": uid, "message": {"chat": {"id": sender}, "text": text}}

    def test_friday_answer_survives_until_monday(self):
        self.updates = [self.msg(10, "OUI ABC123"), self.msg(11, "OUI ZZZ999", sender=666),
                        {"update_id": 12, "callback_query": {"id": "q", "from": {"id": 42}, "data": "NON DEF456"}}]
        with mock.patch.object(telegram, "_call", self.fake_call):
            self.assertEqual(telegram.releve(), 2)          # vendredi soir, relève de GitHub
            self.updates = []                                # lundi : Telegram a tout effacé
            self.assertEqual(telegram.releve(), 0)           # rien de neuf, fichier inchangé
            answers = telegram.fetch_answers(db.connect(":memory:"))
        self.assertEqual(answers, {"ABC123": True, "DEF456": False})   # l'inconnu (666) est ignoré
        self.assertEqual(self.offsets, [None, 13, None, None])         # lecture sans rien effacer, puis confirmation
        self.assertEqual(len(self.sent), 2)                             # confirmation sur ton téléphone
        text = telegram.releve_path().read_text()
        self.assertEqual(text.count("offset="), 1)

    def test_answer_survives_telegram_renumbering(self):
        """Le 11/12, l'offset gardé (995827498) dépassait les nouveaux numéros de Telegram : l'accord était effacé."""
        telegram.releve_path().write_text("offset=995827498\n")
        self.updates = [self.msg(5001, "/start"), {"update_id": 5002, "callback_query":
                        {"id": "q", "from": {"id": 42}, "data": "OUI WE3TMR"}}]
        with mock.patch.object(telegram, "_call", self.fake_call):
            self.assertEqual(telegram.releve(), 1)
            self.assertEqual(telegram.releve(), 0)                              # pas compté deux fois
        self.assertIn("OUI WE3TMR", telegram.releve_path().read_text())
        self.assertIn("offset=5003", telegram.releve_path().read_text())

    def test_relay_leaves_answers_to_the_evening_wake(self):
        from datetime import datetime, timezone
        self.assertTrue(REAL_WINDOW(datetime(2026, 12, 15, 20, 30, tzinfo=timezone.utc)))   # mardi 21h30 Paris
        self.assertFalse(REAL_WINDOW(datetime(2026, 12, 15, 21, 10, tzinfo=timezone.utc)))  # 22h10
        self.assertFalse(REAL_WINDOW(datetime(2026, 12, 19, 20, 30, tzinfo=timezone.utc)))  # samedi
        self.assertTrue(REAL_WINDOW(datetime(2026, 7, 14, 19, 30, tzinfo=timezone.utc)))    # été : 21h30 Paris
        self.assertTrue(REAL_WINDOW(datetime(2027, 3, 16, 19, 30, tzinfo=timezone.utc)))    # heures décalées : 15h30 NY, 20h30 Paris
        self.updates = [self.msg(10, "OUI ABC123")]
        with mock.patch.object(telegram, "in_wake_window", lambda now=None: True), \
                mock.patch.object(telegram, "_call", self.fake_call):
            self.assertEqual(telegram.releve(), 0)
        self.assertEqual(len(self.updates), 1)                         # rien d'effacé chez Telegram

    def test_manual_file_has_last_word(self):
        telegram.releve_path().write_text("OUI ABC123\noffset=5\n")
        (self.tmp / "approbations_manuelles.txt").write_text("NON ABC123\n")
        with mock.patch.object(telegram, "_call", self.fake_call):
            self.assertEqual(telegram.fetch_answers(db.connect(":memory:")), {"ABC123": False})


class TestWakeSummary(unittest.TestCase):
    SNAP = {"horodatage_paris": "2026-12-07 21:13", "compte": {"valeur_totale": 2999.3, "cash": 2735.01}}

    def test_layout_is_airy_and_html_safe(self):
        decision = ("**Marché** : SPY <1 % & tech en baisse.\n**Bull a dit** : LLY. **Bear a dit** : attendre.\n"
                    "**Décision** : 1 ordre.\n")
        ex = [{"symbol": "LLY", "side": "buy", "quantity": 0.0634, "statut": "submitted"},
              {"symbol": "protections", "side": "-", "quantity": None, "statut": "info"}]
        (m,) = telegram.wake_summary(self.SNAP, "w", ex, ["LLY : stop 1335"], decision, "0,69 € ce réveil",
                                     {"bull-analyst": {"recherches": "3/10"}, "arbitre": {}})
        self.assertIn("📒 <b>Réveil du 07/12 à 21:13</b>", m)
        self.assertIn("2 999,30 $", m)
        self.assertIn("• Achat 0.0634 LLY → envoyé", m)
        self.assertIn("SPY &lt;1 % &amp; tech", m)                       # échappé pour le HTML
        self.assertIn("\n\n<b>Bull a dit</b> : LLY.\n\n<b>Bear a dit</b>", m)  # un paragraphe chacun
        self.assertIn("🔎 Bull : 3/10 recherches", m)
        self.assertNotIn("Arbitre :", m)
        self.assertNotIn("protections", m)

    def test_answered_approvals_are_shown(self):
        (m,) = telegram.wake_summary(self.SNAP, "w", [], [], "ok", "c", {}, ["Accord AB12CD (buy 4 GOOGL) → submitted"])
        self.assertIn("<b>Accords</b>\n• Accord AB12CD", m)

    def test_long_decision_is_cut_between_paragraphs(self):
        decision = "\n".join(f"**Point {i}** : " + "x" * 400 for i in range(12))
        one, two = telegram.wake_summary(self.SNAP, "w", [], [], decision, "c", {})   # deux messages, rien de perdu
        self.assertIn("Aucun ordre.", one)
        self.assertNotIn("Coût IA", one)
        self.assertTrue(two.startswith("📒 <b>Réveil du 07/12 à 21:13 (suite)</b>"))
        self.assertIn("Coût IA", two)
        self.assertNotIn("suite dans le carnet de bord", two)
        self.assertEqual([f"Point {i}</b>" in one + two for i in range(12)], [True] * 12)
        decision = "\n".join(f"**Point {i}** : " + "x" * 400 for i in range(30))
        messages = telegram.wake_summary(self.SNAP, "w", [], [], decision, "c", {})   # démesurée : coupée au 2e message
        self.assertEqual(len(messages), 2)
        self.assertIn("suite dans le carnet de bord", messages[1])
        for m in (one, two, *messages):
            self.assertLessEqual(len(m), 3900)
            self.assertEqual(m.count("<b>"), m.count("</b>"))

    def test_html_refused_falls_back_to_plain_text(self):
        sent = []

        def fake(method, payload):
            if payload.get("parse_mode"):
                raise RuntimeError("400 can't parse entities")
            sent.append(payload["text"])
            return {"ok": True}
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "42"}), \
                mock.patch.object(telegram, "_call", fake):
            self.assertTrue(telegram.send("<b>Ordres</b> &lt;1 %", html=True))
        self.assertEqual(sent, ["Ordres <1 %"])


if __name__ == "__main__":
    unittest.main()
