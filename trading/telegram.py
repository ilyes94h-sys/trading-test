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
from zoneinfo import ZoneInfo

from . import config, db, schedule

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


TAG_RE = re.compile(r"</?b>")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
STATUTS = {"submitted": "envoyé", "filled": "exécuté", "pending_approval": "attend ton accord",
           "rejected": "refusé par le script", "error": "erreur"}


def esc(text) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def md_bold(text: str) -> str:
    """Texte échappé pour le HTML de Telegram, avec les **gras** du Markdown convertis."""
    return BOLD_RE.sub(r"<b>\1</b>", esc(text))


def money(x) -> str:
    try:
        return f"{float(x):,.2f}".replace(",", " ").replace(".", ",")
    except (TypeError, ValueError):
        return str(x)


def wake_summary(snap: dict, wake_id: str, executions: list, prot_log: list, decision: str,
                 cost_line: str, usage: dict, approvals: list = (), limit: int = 3900) -> list[str]:
    """Message de fin de réveil, aéré : une section par bloc, une ligne vide entre chaque paragraphe.
    Deux messages si la décision est trop longue pour un seul ; au-delà, la fin est dans le carnet de bord."""
    compte = snap.get("compte", {})
    when = str(snap.get("horodatage_paris", wake_id))
    m = re.match(r"\d{4}-(\d{2})-(\d{2}) (\d{2}:\d{2})", when)
    when = f"{m.group(2)}/{m.group(1)} à {m.group(3)}" if m else when
    head = [f"📒 <b>Réveil du {esc(when)}</b>",
            f"💼 Portefeuille : {money(compte.get('valeur_totale'))} $ (cash {money(compte.get('cash'))} $)"]
    orders = [r for r in executions if r.get("symbol") != "protections"]
    order_lines = [f"• {'Achat' if r.get('side') == 'buy' else 'Vente'} {esc(r.get('quantity'))} {esc(r.get('symbol'))} "
                   f"→ {esc(STATUTS.get(str(r.get('statut')), r.get('statut')))}" for r in orders] or ["Aucun ordre."]
    sections = ["\n".join(head), "<b>Ordres</b>\n" + "\n".join(order_lines)]
    if approvals:
        sections.append("<b>Accords</b>\n" + "\n".join(f"• {esc(x)}" for x in approvals))
    if prot_log:
        sections.append("<b>Protections</b>\n" + "\n".join(f"🛡️ {esc(x)}" for x in prot_log))
    names = {"bull-analyst": "Bull", "bear-analyst": "Bear", "arbitre": "Arbitre"}
    tools = [f"🔎 {names.get(a, a)} : " + ", ".join(f"{v} {k}" for k, v in row.items()) for a, row in usage.items() if row]
    tail = "<b>Coût IA et outils</b>\n💶 " + esc(cost_line) + ("\n" + "\n".join(esc(t) for t in tools) if tools else "")
    no_agents = decision.startswith(schedule.NO_AGENTS_PREFIX)
    if no_agents:  # le titre du bloc le dit déjà
        decision = decision[len(schedule.NO_AGENTS_PREFIX):].lstrip(" :")
        decision = decision[:1].upper() + decision[1:]
    paras = [part for x in decision.strip().splitlines() if x.strip()
             for part in md_bold(x.strip()).replace(". <b>", ".\n\n<b>").split("\n\n")]
    if paras:
        title = "Jour sans agents" if no_agents else "Décision de l'Arbitre"
        sections.append(f"<b>{title}</b>")
    whole = "\n\n".join(sections + paras + [tail])
    if len(whole) <= limit:
        return [whole]

    def fill(blocks: list[str], room: int) -> list[str]:
        """Ajoute à blocks les paragraphes suivants qui tiennent dans room ; ce qui reste demeure dans paras."""
        while paras and len("\n\n".join(blocks + [paras[0]])) <= room:
            blocks.append(paras.pop(0))
        return blocks
    first = fill(sections, limit)
    second = fill([f"📒 <b>Réveil du {esc(when)} (suite)</b>"], limit - len(tail) - 45)
    if paras:
        second.append("<i>… suite dans le carnet de bord.</i>")
    return ["\n\n".join(first), "\n\n".join(second + [tail])]


def send(text: str, approval_code: str | None = None, html: bool = False) -> bool:
    if not configured():
        return False
    payload = {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:4000]}
    if html:
        payload["parse_mode"] = "HTML"
    if approval_code:
        payload["reply_markup"] = {"inline_keyboard": [[
            {"text": "✅ Approuver", "callback_data": f"OUI {approval_code}"},
            {"text": "❌ Refuser", "callback_data": f"NON {approval_code}"},
        ]]}
    try:
        _call("sendMessage", payload)
        return True
    except Exception as e:  # une notification ratée ne doit jamais bloquer le réveil
        if html:  # HTML refusé par Telegram : on renvoie le même texte sans mise en forme
            plain = TAG_RE.sub("", re.sub(r"</?i>", "", text)).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
            return send(plain, approval_code)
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
    kinds = ["message", "callback_query"]
    try:
        # Lecture SANS offset : elle n'efface rien chez Telegram. Avec un offset trop grand, Telegram efface
        # toutes les réponses de numéro plus petit avant même qu'on les voie.
        res = _call("getUpdates", {"timeout": 0, "allowed_updates": kinds})
    except Exception as e:
        print(f"[telegram] lecture impossible : {e}")
        return None
    updates = res.get("result", []) or []
    ids = [u["update_id"] for u in updates]
    if ids and max(ids) < offset:
        # Telegram a changé de numérotation (nouveau bot, ou plus d'une semaine sans message) : on repart de là
        print(f"[telegram] numérotation changée ({max(ids)} < {offset}) : relève reprise au début")
        offset = min(ids)
    found: list[tuple[str, bool]] = []
    last = offset - 1
    for upd in sorted(updates, key=lambda u: u["update_id"]):
        if upd["update_id"] < offset:
            continue  # déjà relevée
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
    if last >= offset:  # tout est lu : Telegram peut maintenant oublier ces messages
        try:
            _call("getUpdates", {"offset": last + 1, "timeout": 0, "allowed_updates": kinds})
        except Exception:
            pass  # sans gravité : on les relira, et l'offset gardé évite de les compter deux fois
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


def in_wake_window(now: datetime | None = None) -> bool:
    """De 15h05 à 16h05 à New York (21h05-22h05 à Paris la plupart de l'année), en semaine : le réveil attend
    tes réponses, la relève GitHub ne doit pas les prendre. Heure de New York, comme le réveil, depuis le 19/12/2026."""
    ny = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    return ny.weekday() < 5 and (15, 5) <= (ny.hour, ny.minute) < (16, 5)


def releve() -> int:
    """Lancé toutes les heures par GitHub : note tes réponses avant que Telegram ne les efface (24 h)."""
    if not configured():
        print("Telegram non configuré : rien à relever.")
        return 0
    if in_wake_window():  # le réveil lit lui-même tes réponses à ce moment-là (commande `accords`)
        print("Réveil en cours : relève sautée (le réveil lit tes réponses lui-même).")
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
