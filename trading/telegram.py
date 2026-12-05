"""Notifications et accords via un bot Telegram (gratuit).

Pourquoi Telegram : il garde les réponses 24 h, alors que le prochain réveil peut
arriver 18 h après une notification du soir. Seuls les messages venant de TON compte
(TELEGRAM_CHAT_ID) comptent comme accord : un agent ne peut pas se faire passer pour toi.

Telegram efface une réponse au bout de 24 h. Une vérification GitHub (.github/workflows/releve-telegram.yml)
relève donc tes réponses toutes les heures et les note dans data/reponses_telegram.txt : un accord donné
le vendredi soir est encore là au réveil du lundi.

Sans Telegram configuré, rien ne plante : les gros ordres restent en attente puis expirent,
sauf si tu ajoutes « OUI CODE » dans data/approbations_manuelles.txt depuis GitHub.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import config, db

API = "https://api.telegram.org/bot{token}/{method}"
ANSWER_RE = re.compile(r"\b(OUI|NON)\s+([A-Z0-9]{6})\b", re.IGNORECASE)
OFFSET_RE = re.compile(r"^offset=(\d+)$", re.MULTILINE)
RELEVE_HEADER = ("# Réponses Telegram relevées toutes les heures par GitHub (releve-telegram.yml).\n"
                 "# Fichier écrit par la machine : ne pas modifier. Pour un accord à la main, utilise approbations_manuelles.txt.\n")


def releve_path():
    return config.DATA_DIR / "reponses_telegram.txt"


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


def _file_answers(path) -> dict[str, bool]:
    if not path.exists():
        return {}
    return {m.group(2).upper(): m.group(1).upper() == "OUI" for m in ANSWER_RE.finditer(path.read_text())}


def _manual_answers() -> dict[str, bool]:
    # réponses relevées par GitHub d'abord, puis le fichier manuel (qui a le dernier mot)
    return {**_file_answers(releve_path()), **_file_answers(config.DATA_DIR / "approbations_manuelles.txt")}


def _releve_offset() -> int:
    p = releve_path()
    m = OFFSET_RE.findall(p.read_text()) if p.exists() else []
    return int(m[-1]) if m else 0


def _poll(offset: int) -> tuple[list[tuple[str, bool]], int] | None:
    """Réponses OUI/NON de ton compte depuis offset, dans l'ordre, et prochain offset. None si erreur."""
    chat_id = str(os.environ["TELEGRAM_CHAT_ID"])
    try:
        res = _call("getUpdates", {"offset": offset, "timeout": 0,
                                   "allowed_updates": ["message", "callback_query"]})
    except Exception as e:
        print(f"[telegram] lecture impossible : {e}")
        return None
    found: list[tuple[str, bool]] = []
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
            found.append((m.group(2).upper(), m.group(1).upper() == "OUI"))
    return found, max(last + 1, offset)


def fetch_answers(conn) -> dict[str, bool]:
    """Renvoie {code: True/False} : réponses relevées par GitHub, fichier manuel, puis Telegram en direct."""
    answers = _manual_answers()
    if not configured():
        return answers
    offset = max(int(db.kv_get(conn, "telegram_offset", 0)), _releve_offset())
    polled = _poll(offset)
    if polled is None:
        return answers
    found, nxt = polled
    for code, yes in found:
        answers[code] = yes
    if nxt > offset:
        db.kv_set(conn, "telegram_offset", nxt)
    return answers


def releve() -> int:
    """Lancé toutes les heures par GitHub : note tes réponses avant que Telegram ne les efface (24 h)."""
    if not configured():
        print("Telegram non configuré : rien à relever.")
        return 0
    offset = _releve_offset()
    polled = _poll(offset)
    if polled is None:
        return 0
    found, nxt = polled
    if nxt == offset:
        return 0
    p = releve_path()
    text = p.read_text() if p.exists() else RELEVE_HEADER
    text = OFFSET_RE.sub("", text).rstrip("\n") + "\n"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    for code, yes in found:
        text += f"{'OUI' if yes else 'NON'} {code}  # relevé {now}\n"
    p.write_text(text + f"offset={nxt}\n")
    for code, yes in found:
        send(f"{'✅' if yes else '❌'} Réponse {'OUI' if yes else 'NON'} {code} notée : appliquée au prochain réveil.")
    print(f"{len(found)} réponse(s) relevée(s).")
    return len(found)
