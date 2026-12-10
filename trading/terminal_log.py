"""Journal des outils : ce que chaque agent a demandé au terminal et sur le web, et ce qu'il a reçu.

Écrit par `finish` dans l'archive du réveil (terminal.md), à partir des transcriptions de Claude Code :
aucun token. Les résultats complets sont gardés TERMINAL_LOG_FULL_DAYS jours, puis effacés : seules
restent les commandes (quelques lignes par réveil), pour que l'archive ne grossisse pas sans fin.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import config, costs

NAMES = {"bull-analyst": "Bull", "bear-analyst": "Bear", "arbitre": "Arbitre"}
CLI_RE = re.compile(r"python3? -m trading\.cli (fiche|screener|news|ambiance|reserve)\b(.*)", re.S)
PURGED_MARK = "_Résultats effacés après"
_BLOCK_RE = re.compile(r"\n~~~~text\n.*?\n~~~~\n", re.S)
_DIR_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})T")


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def _cut(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + f"\n[… coupé : {len(text) - limit} caractères de plus]"


def tool_calls(path: Path) -> list[dict]:
    """Appels d'outils utiles d'une transcription, dans l'ordre : terminal (commandes trading.cli), web."""
    uses: dict[str, dict] = {}
    order: list[str] = []
    results: dict[str, tuple[str, bool]] = {}
    for line in Path(path).read_text(errors="ignore").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        content = (ev.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for c in content:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and c.get("id") not in uses:
                inp = c.get("input") or {}
                name = c.get("name")
                if name == "Bash":
                    m = CLI_RE.search(str(inp.get("command", "")))
                    if not m:
                        continue
                    label = f"{m.group(1)} {' '.join(m.group(2).split())}".strip()
                    kind = "terminal"
                elif name == "WebSearch":
                    label, kind = f"recherche web : {inp.get('query', '')}", "web"
                elif name == "WebFetch":
                    label, kind = f"lecture de page : {inp.get('url', '')}", "web"
                else:
                    continue
                uses[c["id"]] = {"outil": kind, "commande": label}
                order.append(c["id"])
            elif c.get("type") == "tool_result" and c.get("tool_use_id"):
                results[c["tool_use_id"]] = (_text(c.get("content")), bool(c.get("is_error")))
    out = []
    for uid in order:
        text, err = results.get(uid, ("(pas de résultat)", False))
        limit = config.TERMINAL_LOG_MAX_CHARS if uses[uid]["outil"] == "terminal" else config.WEB_LOG_MAX_CHARS
        out.append({**uses[uid], "refuse": err, "resultat": _cut(text, limit)})
    return out


def build(work_dir: Path, wake_id: str) -> str | None:
    """Texte de terminal.md pour ce réveil, ou None si aucune transcription n'est lisible."""
    _, subs = costs.agent_transcripts(work_dir)
    sections = []
    for kind, path in subs:
        try:
            calls = tool_calls(path)
        except OSError:
            continue
        name = NAMES.get(kind, kind)
        if not calls:
            sections.append(f"## {name}\n\nAucun outil du terminal ni du web utilisé.\n")
            continue
        parts = [f"## {name}\n"]
        for i, c in enumerate(calls, 1):
            flag = " (refusé)" if c["refuse"] else ""
            parts.append(f"### {name} {i}. {c['commande']}{flag}\n~~~~text\n{c['resultat']}\n~~~~\n")
        sections.append("\n".join(parts))
    for kind in ("bull-analyst", "bear-analyst"):  # Bull ou Bear sur Gemini
        p = work_dir / f"gemini_journal_{kind}.json"
        if not p.exists():
            continue
        try:
            calls = json.loads(p.read_text())
        except ValueError:
            continue
        name = NAMES.get(kind, kind) + " (Gemini)"
        if not calls:
            sections.append(f"## {name}\n\nAucun outil du terminal ni du web utilisé.\n")
            continue
        parts = [f"## {name}\n"]
        for i, c in enumerate(calls, 1):
            web = c["commande"].startswith(("recherche web", "lecture de page"))
            res = _cut(str(c.get("resultat", "")), config.WEB_LOG_MAX_CHARS if web else config.TERMINAL_LOG_MAX_CHARS)
            flag = " (refusé)" if c.get("refuse") else ""
            parts.append(f"### {name} {i}. {c['commande']}{flag}\n~~~~text\n{res}\n~~~~\n")
        sections.append("\n".join(parts))
    if not sections:
        return None
    head = (f"# Outils utilisés · réveil {wake_id}\n\nCe que chaque agent a demandé au terminal et sur le web, "
            f"et ce qu'il a reçu (résultats coupés au-delà de {config.TERMINAL_LOG_MAX_CHARS} caractères pour le "
            f"terminal, {config.WEB_LOG_MAX_CHARS} pour le web). Gardés {config.TERMINAL_LOG_FULL_DAYS} jours, "
            "puis seules les commandes restent.\n")
    return head + "\n" + "\n".join(sections)


def purge_old(archive_dir: Path, today: date) -> int:
    """Efface les résultats des terminal.md de plus de TERMINAL_LOG_FULL_DAYS jours (les commandes restent)."""
    n = 0
    for f in archive_dir.glob("*/*/*/terminal.md"):
        m = _DIR_RE.match(f.parent.name)
        if not m:
            continue
        try:
            age = (today - date.fromisoformat(m.group(1))).days
        except ValueError:
            continue
        if age <= config.TERMINAL_LOG_FULL_DAYS:
            continue
        text = f.read_text(errors="ignore")
        if PURGED_MARK in text:
            continue
        short = _BLOCK_RE.sub("\n", text)
        f.write_text(short.rstrip() + f"\n\n{PURGED_MARK} {config.TERMINAL_LOG_FULL_DAYS} jours : "
                                      "seules les commandes restent._\n")
        n += 1
    return n
