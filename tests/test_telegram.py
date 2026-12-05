"""Relève horaire des réponses Telegram : un accord du vendredi doit survivre jusqu'au lundi."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trading import config, db, telegram


class TestReleve(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for p in (mock.patch.object(config, "DATA_DIR", self.tmp),
                  mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "42"})):
            p.start()
            self.addCleanup(p.stop)
        self.updates, self.sent, self.offsets = [], [], []

    def fake_call(self, method, payload):
        if method == "getUpdates":
            self.offsets.append(payload["offset"])
            return {"result": [u for u in self.updates if u["update_id"] >= payload["offset"]]}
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
        self.assertEqual(self.offsets, [0, 13, 13])                     # pas de relecture en arrière
        self.assertEqual(len(self.sent), 2)                             # confirmation sur ton téléphone
        text = telegram.releve_path().read_text()
        self.assertEqual(text.count("offset="), 1)

    def test_manual_file_has_last_word(self):
        telegram.releve_path().write_text("OUI ABC123\noffset=5\n")
        (self.tmp / "approbations_manuelles.txt").write_text("NON ABC123\n")
        with mock.patch.object(telegram, "_call", self.fake_call):
            self.assertEqual(telegram.fetch_answers(db.connect(":memory:")), {"ABC123": False})


if __name__ == "__main__":
    unittest.main()
