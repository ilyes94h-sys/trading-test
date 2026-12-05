#!/usr/bin/env python3
"""Garde-fou appelé par Claude Code avant chaque outil (voir .claude/settings.json).

1. Compteurs : Bull et Bear ont chacun un nombre limité de recherches et de lectures web
   par réveil. Au-delà, l'outil est refusé et l'agent doit conclure avec ce qu'il a.
2. Zones interdites : aucun agent ne parle directement à Alpaca ou à Telegram, ne touche
   aux règles de risque, aux scripts, à la base ou au fichier d'accords manuels.
   Seuls les scripts Python passent des ordres.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT))
from trading import config  # noqa: E402

COUNTERS = ROOT / "work" / "compteurs.json"
PROTECTED = ("trading/", "tests/", "scripts/", ".claude/", "CLAUDE.md", "trading.db",
             "approbations_manuelles", "PROMPT_TACHE_PLANIFIEE.md")
FORBIDDEN_IN_BASH = ("alpaca.markets", "APCA", "api.telegram.org", "TELEGRAM_BOT_TOKEN", "sqlite3",
                     "approbations_manuelles", "trading/config.py", "submit_limit_order", "from trading")


def deny(reason: str):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = event.get("tool_name", "")
    agent = event.get("agent_type") or "arbitre"
    tin = event.get("tool_input") or {}

    if tool in ("WebSearch", "WebFetch"):
        budget = (config.SEARCH_BUDGET if tool == "WebSearch" else config.FETCH_BUDGET).get(agent)
        if budget is None:
            if agent == "arbitre":
                deny("L'Arbitre ne fait pas de recherche web : il juge les rapports de Bull et Bear "
                     "et peut vérifier 2 cours avec `python -m trading.cli quote`.")
            sys.exit(0)
        counters = json.loads(COUNTERS.read_text()) if COUNTERS.exists() else {}
        key = f"{agent}:{tool}"
        if counters.get(key, 0) >= budget:
            deny(f"Budget atteint ({budget} {tool} par réveil). Rédige ton rapport avec ce que tu as.")
        counters[key] = counters.get(key, 0) + 1
        COUNTERS.parent.mkdir(exist_ok=True)
        COUNTERS.write_text(json.dumps(counters))
        sys.exit(0)

    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = str(tin.get("file_path", ""))
        if any(p in path for p in PROTECTED):
            deny("Fichier protégé : seules les décisions humaines modifient les règles, les scripts et les accords.")
        sys.exit(0)

    if tool == "Bash":
        cmd = str(tin.get("command", ""))
        if any(f in cmd for f in FORBIDDEN_IN_BASH):
            deny("Interdit : les ordres et la base passent uniquement par `python -m trading.cli`.")
        if any(p in cmd for p in ("trading/", "tests/", "scripts/", ".claude/")) and \
                any(w in cmd for w in (">", "sed -i", "rm ", "mv ", "cp ", "tee ", "truncate")):
            deny("Fichier protégé : pas de modification des scripts ou des règles.")
    sys.exit(0)


if __name__ == "__main__":
    main()
