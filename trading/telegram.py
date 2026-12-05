"""Notifications et accords via un bot Telegram (gratuit).

Pourquoi Telegram : il garde les réponses 24 h, alors que le prochain réveil peut
arriver 18 h après une notification du soir. Seuls les messages venant de TON compte
(TELEGRAM_CHAT_ID) comptent comme accord : un agent ne peut pas se faire passer pour toi.

Sans Telegram configuré, rien ne plante : les gros ordres restent en attente puis expirent,
sauf si tu ajoutes « OUI CODE » dans data/approbations_manuelles.txt depuis GitHub.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request

from . import config, db

API = "https://api.telegram.org/bot{token}/{method}"
ANSWER_RE = re.compile(r"\b(OUI|NON)\s+([A-Z0-9]{6})\b", re.IGNORECASE)


def configured() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def _call(method: str, payload: dict) -> dict:
    url = API.format(token=os.environ["TELEGRAM_BOT_TOKEN"], method=method)
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def send(text: str, approval_code: str | None = None) -> bool:
    if not configured():
        return False
    payload = {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:4000]}
    if approval_code:
        payload["reply_markup"] = {"inline_keyboard": [[
            {"text": "✅ Approuver", "callback_data": f"OUI {approval_code}"},
            {"text": "❌ Refuser", "callback_data": f"NON {approval_code}"},
        ]]}
    try:
        _call("sendMessage", payload)
        return True
    except Exception as e:  # une notification ratée ne doit jamais bloquer le réveil
        print(f"[telegram] envoi impossible : {e}")
        return False


def _manual_answers() -> dict[str, bool]:
    path = config.DATA_DIR / "approbations_manuelles.txt"
    if not path.exists():
        return {}
    return {m.group(2).upper(): m.group(1).upper() == "OUI" for m in ANSWER_RE.finditer(path.read_text())}


def fetch_answers(conn) -> dict[str, bool]:
    """Renvoie {code: True/False} pour les réponses reçues depuis le dernier réveil."""
    answers = _manual_answers()
    if not configured():
        return answers
    chat_id = str(os.environ["TELEGRAM_CHAT_ID"])
    offset = int(db.kv_get(conn, "telegram_offset", 0))
    try:
        res = _call("getUpdates", {"offset": offset, "timeout": 0,
                                   "allowed_updates": ["message", "callback_query"]})
    except Exception as e:
        print(f"[telegram] lecture impossible : {e}")
        return answers
    last = offset - 1
    for upd in res.get("result", []):
        last = max(last, upd["update_id"])
        if "callback_query" in upd:
            cq = upd["callback_query"]
            sender, text = str(cq.get("from", {}).get("id")), cq.get("data", "")
            try:
                _call("answerCallbackQuery", {"callback_query_id": cq["id"]})
            except Exception:
                pass
        else:
            msg = upd.get("message", {})
            sender, text = str(msg.get("chat", {}).get("id")), msg.get("text", "")
        if sender != chat_id:
            continue  # message d'un inconnu : ignoré
        for m in ANSWER_RE.finditer(text or ""):
            answers[m.group(2).upper()] = m.group(1).upper() == "OUI"
    if last >= offset:
        db.kv_set(conn, "telegram_offset", last + 1)
    return answers
