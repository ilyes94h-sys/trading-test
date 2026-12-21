#!/usr/bin/env python3
"""Garde-fou appelé par Claude Code (voir .claude/settings.json).

1. Compteurs : Bull et Bear ont un nombre de recherches et de lectures web fixé à chaque
   réveil par le budget adaptatif (work/budget.json). Au-delà, l'outil est refusé. Les commandes
   du terminal (fiche, screener, news, ambiance) puisent dans un crédit unique par agent.
2. Rôles : l'orchestrateur exécute les commandes, l'Arbitre décide, Bull et Bear cherchent.
   Personne ne parle directement à Alpaca ou Telegram, ni ne touche aux règles de risque,
   aux scripts, à la base ou au fichier d'accords manuels. Seuls les scripts passent des ordres.
3. Suivi des coûts : note où sont les transcriptions, pour que `finish` compte les tokens.
"""
import fcntl
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parent.parent))
WORK = ROOT / "work"
ANALYSTS = ("bull-analyst", "bear-analyst")
PROTECTED = ("trading/", "tests/", "scripts/", ".claude/", "CLAUDE.md", "trading.db",
             "approbations_manuelles", "reponses_telegram", "PROMPT_TACHE_PLANIFIEE.md")
FORBIDDEN_IN_BASH = ("alpaca.markets", "APCA", "api.telegram.org", "TELEGRAM_BOT_TOKEN", "sqlite3",
                     "approbations_manuelles", "reponses_telegram", "releve", "trading/config.py", "submit_limit_order", "from trading",
                     "budget.json", "compteurs.json", "session.json", "agents.json", "reserve.json", "RISK_FILES_SHA256", "GEMINI_API_KEY", "ADANOS_API_KEY", "export ", "env ")
FICHE_RE = re.compile(r"^\s*python3? -m trading\.cli fiche((?: [A-Za-z.]{1,6}){1,3})\s*$")
NEWS_RE = re.compile(r"^\s*python3? -m trading\.cli news( [A-Za-z.]{1,6}){0,3}\s*$")
AMBIANCE_RE = re.compile(r"^\s*python3? -m trading\.cli ambiance( [A-Za-z.]{1,6}){1,3}\s*$")
SCREENER_RE = re.compile(r"^\s*python3? -m trading\.cli screener( [a-z0-9_]{1,20}=[A-Za-z0-9_.,\-]{1,60}){0,12}\s*$")
OLD_CMDS_RE = re.compile(r"^\s*python3? -m trading\.cli (quote|fundamentals)\b")
RESERVE_RE = re.compile(r'^\s*python3? -m trading\.cli reserve ([1-9]) "([^"`$\\;|&<>\n]{10,200})"\s*$')
RESERVE_PER_REQUEST = 3
AMBIANCE_MAX = 2  # = config.AMBIANCE_MAX_PER_AGENT (quota gratuit Adanos : 250 requêtes par mois)
# L'orchestrateur n'a droit qu'à ces commandes (liste blanche) : impossible de réécrire un fichier,
# de lancer un script maison ou de toucher à l'environnement par le terminal.
ORCHESTRATOR_CMDS = [re.compile(p) for p in (
    r"python3? -m trading\.cli (prepare|execute|finish|accords|empreinte)",
    r"python3? -m trading\.cli analyste (bull|bear)",
    r"python3? -m trading\.cli metrics --start [0-9-]{10} --end [0-9-]{10}",
    r"git add (-A|\.)",
    r'git commit (-q )?-m "[^"]{1,120}"( -q)?',
    r"git push( -q)? origin (HEAD:)?main( -q)?",
    r"git pull --rebase( -q)? origin main( -q)?",
    r"git (status|log|diff)( (-[a-z]|-[0-9]+|--stat|--oneline|--short))*",
    r"cd [\w./~-]+",
    r"ls( [-\w./]+)*",
    r"pwd",
)]
UNSAFE_CHARS = (";", "|", "<", ">", "`", "$", "\\", "\n", "&&&")


def orchestrator_cmd_ok(cmd: str) -> bool:
    cmd = cmd.strip()
    for suffix in (" 2>&1", " 2>/dev/null"):
        cmd = cmd.replace(suffix, "")
    if any(c in cmd for c in UNSAFE_CHARS):
        return False
    return all(any(p.fullmatch(part.strip()) for p in ORCHESTRATOR_CMDS) for part in cmd.split("&&"))


# Chemins relatifs à la racine du dépôt, APRÈS résolution des « .. » et des liens : `work/../json.py`
# est donc vu comme `json.py` (hors de work/) et refusé.
ARBITRE_WRITABLE_FILES = ("memoire/strategie.md", "data/watchlist.json")
ARBITRE_NOT_WRITABLE = ("bull.md", "bear.md", "budget.json", "compteurs.json", "session.json",
                        "agents.json", "snapshot.json", "wake.json", "execution.json", "couts.json", "reserve.json",
                        "strategie_avant.md", "screener.json", "resumes_a_faire.json", "contexte.md",
                        "watchlist_avant.json", "rappel_bull.md", "rappel_bear.md")
ORCHESTRATOR_WRITABLE = ("work/bull.md", "work/bear.md")
# Lecture : le dépôt, plus les gros résultats d'outils que Claude Code range sous ~/.claude/projects.
# Tout le reste (/proc/self/environ, fichiers de configuration…) contient des clés : refusé.
READ_ROOTS = (ROOT, Path.home() / ".claude" / "projects")
SECRET_FILES = (".env",)


def _rel(path: str) -> str | None:
    """Chemin relatif à la racine du dépôt après résolution, ou None s'il sort du dépôt."""
    p = Path(path)
    p = Path(os.path.realpath(p if p.is_absolute() else ROOT / p))
    try:
        return p.relative_to(Path(os.path.realpath(ROOT))).as_posix()
    except ValueError:
        return None


def _readable(path: str) -> bool:
    p = Path(path)
    p = Path(os.path.realpath(p if p.is_absolute() else ROOT / p))
    if p.name in SECRET_FILES:
        return False
    parts = p.parts
    if len(parts) > 2 and parts[1] == "tmp" and parts[2].startswith("claude"):
        return True  # sorties de tâches de Claude Code (/tmp/claude-…)
    for root in READ_ROOTS:
        try:
            p.relative_to(Path(os.path.realpath(root)))
            return True
        except ValueError:
            continue
    return False


def deny(reason: str):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def _load(name, default):
    p = WORK / name
    try:
        return json.loads(p.read_text()) if p.exists() else default
    except ValueError:
        return default


def _save(name, obj):
    WORK.mkdir(exist_ok=True)
    (WORK / name).write_text(json.dumps(obj))


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:  # entrée illisible : on refuse plutôt que de laisser passer un outil sans contrôle
        deny("Contrôle impossible (entrée du hook illisible) : outil refusé.")
    WORK.mkdir(parents=True, exist_ok=True)
    # Bull et Bear tournent en parallèle : un verrou évite que deux appels perdent un compteur.
    with open(WORK / ".hook.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            handle(event)
        except SystemExit:
            raise
        except Exception as e:  # en cas de bug du garde-fou : on refuse plutôt que de laisser passer
            if event.get("tool_name"):
                deny(f"Garde-fou en erreur ({type(e).__name__}) : action refusée par prudence.")
    sys.exit(0)


def handle(event: dict):

    if event.get("hook_event_name") == "SubagentStop":
        agents = _load("agents.json", {})
        agents[event.get("agent_id", "?")] = {"type": event.get("agent_type"), "path": event.get("agent_transcript_path")}
        _save("agents.json", agents)
        sys.exit(0)

    tool = event.get("tool_name", "")
    agent = event.get("agent_type") or "orchestrateur"
    tin = event.get("tool_input") or {}

    if agent == "orchestrateur" and event.get("transcript_path"):
        session = _load("session.json", {})
        if session.get("transcript_path") != event["transcript_path"]:
            _save("session.json", {"transcript_path": event["transcript_path"], "session_id": event.get("session_id")})

    if tool in ("WebSearch", "WebFetch"):
        if agent not in ANALYSTS:
            deny("Seuls Bull et Bear font des recherches web.")
        budget = _load("budget.json", {})
        limit = budget.get("recherches_par_analyste" if tool == "WebSearch" else "lectures_par_analyste", 3)
        if tool == "WebSearch" and event.get("moteur") == "gemini":  # posé par trading/gemini_agent.py seulement
            limit = budget.get("recherches_gemini", limit)
        counters = _load("compteurs.json", {})
        key = f"{agent}:{tool}"
        if counters.get(key, 0) >= limit:
            bonus_left = counters.get(f"{agent}:bonus", 0) - counters.get(f"{agent}:bonus_utilise", 0)
            if bonus_left <= 0:
                deny(f"Budget atteint ({limit} {tool} pour ce réveil). Rédige ton rapport avec ce que tu as, "
                     "ou, si une question importante reste sans réponse, demande la réserve "
                     "(`python -m trading.cli reserve N \"raison\"`).")
            counters[f"{agent}:bonus_utilise"] = counters.get(f"{agent}:bonus_utilise", 0) + 1
            _save("compteurs.json", counters)
            sys.exit(0)
        counters[key] = counters.get(key, 0) + 1
        _save("compteurs.json", counters)
        sys.exit(0)

    if tool in ("Read", "Grep", "Glob"):
        path = str(tin.get("file_path") or tin.get("path") or ROOT)
        if not _readable(path):
            deny("Lecture refusée : seuls les fichiers du dépôt sont lisibles (pas l'environnement ni les clés).")
        sys.exit(0)

    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        raw = tin.get("file_path") or tin.get("notebook_path")
        if not isinstance(raw, str) or not raw.strip():
            deny("Chemin de fichier manquant ou invalide.")
        rel = _rel(raw)
        if rel is None:
            deny("Écriture refusée : hors du dépôt.")
        if any(p in rel for p in PROTECTED) or rel.startswith((".git/", ".github/")):
            deny("Fichier protégé : seules les décisions humaines modifient les règles, les scripts et les accords.")
        if agent == "arbitre":
            in_work = rel.startswith("work/") and Path(rel).name not in ARBITRE_NOT_WRITABLE
            if not (in_work or rel in ARBITRE_WRITABLE_FILES):
                deny("L'Arbitre écrit seulement dans work/ (intentions, décision, résumés), memoire/strategie.md et data/watchlist.json.")
        elif agent == "orchestrateur":
            if rel not in ORCHESTRATOR_WRITABLE:
                deny("L'orchestrateur n'écrit que work/bull.md et work/bear.md : les décisions sont celles de l'Arbitre.")
        else:  # Bull, Bear ou tout autre sous-agent : lecture seule
            deny("Cet agent n'écrit aucun fichier.")
        sys.exit(0)

    if tool == "Bash":
        cmd = str(tin.get("command", ""))
        m = RESERVE_RE.match(cmd)
        if m:
            if agent not in ANALYSTS:
                deny("La réserve de recherches est réservée à Bull et Bear.")
            budget = _load("budget.json", {})
            counters = _load("compteurs.json", {})
            searches = budget.get("recherches_par_analyste", 3)
            if event.get("moteur") == "gemini":
                searches = budget.get("recherches_gemini", searches)
            quota_used = (counters.get(f"{agent}:WebSearch", 0) >= searches
                          or counters.get(f"{agent}:WebFetch", 0) >= budget.get("lectures_par_analyste", 3))
            if not quota_used:
                deny("Réserve refusée : utilise d'abord tes recherches ou tes lectures de ce réveil.")
            left = budget.get("reserve_reveil", 0) - counters.get("reserve:accordee", 0)
            n = min(int(m.group(1)), RESERVE_PER_REQUEST, left)
            if n <= 0:
                deny("Réserve refusée : le budget du mois ne permet pas plus de recherches ce réveil. "
                     "Rédige ton rapport et écris « non vérifié » pour ce qui reste ouvert.")
            counters["reserve:accordee"] = counters.get("reserve:accordee", 0) + n
            counters[f"{agent}:bonus"] = counters.get(f"{agent}:bonus", 0) + n
            _save("compteurs.json", counters)
            log = _load("reserve.json", [])
            log.append({"agent": agent, "demande": int(m.group(1)), "accorde": n, "raison": m.group(2).strip()})
            _save("reserve.json", log)
            sys.exit(0)
        kind, cost = None, 1
        m = FICHE_RE.match(cmd)
        if m:
            kind, cost = "fiche", len(dict.fromkeys(m.group(1).upper().split()))  # 1 crédit par titre
        elif SCREENER_RE.match(cmd):
            kind = "screener"
        elif NEWS_RE.match(cmd):
            kind = "news"
        elif AMBIANCE_RE.match(cmd):
            kind = "ambiance"
        if kind and agent in ANALYSTS + ("arbitre",):
            budget = _load("budget.json", {})
            if kind == "ambiance":
                if agent not in ANALYSTS:
                    deny("`ambiance` est réservée à Bull et Bear, comme indicateur d'humeur.")
                if not budget.get("ambiance_disponible", False):
                    deny("`ambiance` est indisponible (pas de clé Adanos) : n'insiste pas.")
                if not budget.get("ambiance_autorise", False):
                    deny("`ambiance` est coupée à ce réveil (budget du mois en mode économie).")
                done = _load("compteurs.json", {}).get(f"{agent}:ambiance", 0)
                if done >= AMBIANCE_MAX:
                    deny(f"`ambiance` déjà utilisée {done} fois à ce réveil (maximum {AMBIANCE_MAX}, quota mensuel gratuit).")
            limit = (budget.get("credits") or {}).get(agent, 0)
            counters = _load("compteurs.json", {})
            used = counters.get(f"{agent}:credits", 0)
            if used + cost > limit:
                left = max(limit - used, 0)
                deny(f"Crédits du terminal épuisés : {used}/{limit} utilisés, il en reste {left}"
                     + (f", et `fiche` coûte 1 crédit par titre (ici {cost}). Demande moins de titres." if left and cost > left
                        else ". Rédige avec ce que tu as."))
            counters[f"{agent}:credits"] = used + cost
            counters[f"{agent}:{kind}"] = counters.get(f"{agent}:{kind}", 0) + cost
            _save("compteurs.json", counters)
            sys.exit(0)
        if OLD_CMDS_RE.match(cmd) and agent in ANALYSTS + ("arbitre",):
            deny("`quote` et `fundamentals` n'existent plus : `python -m trading.cli fiche SYM [SYM2 SYM3]` donne tout d'un coup "
                 "(cours, courbes, ratios, comptes SEC, actualités).")
        if agent in ANALYSTS:
            deny("Bull et Bear n'utilisent le terminal que pour `fiche`, `screener`, `news`, `ambiance` et `reserve`, "
                 "chaque commande seule et telle quelle, sans pipe ni redirection "
                 "(mode d'emploi dans work/contexte.md, rubrique « Outils et budget »).")
        if agent == "arbitre":
            deny("L'Arbitre n'utilise le terminal que pour `fiche`, `screener` et `news` "
                 "(mode d'emploi dans work/contexte.md, rubrique « Outils et budget »).")
        if agent == "orchestrateur" and not orchestrator_cmd_ok(cmd):
            deny("L'orchestrateur n'a droit qu'aux commandes de CLAUDE.md (trading.cli prepare/execute/finish, "
                 "git add/commit/push/pull). Lance-les telles quelles, une par une si besoin.")
        if any(f in cmd for f in FORBIDDEN_IN_BASH):
            deny("Interdit : les ordres et la base passent uniquement par `python -m trading.cli`.")
        if any(p in cmd for p in ("trading/", "tests/", "scripts/", ".claude/", "memoire/", "work/")) and \
                any(w in cmd for w in (">", "sed -i", "rm ", "mv ", "cp ", "tee ", "truncate")):
            deny("Pas de modification de fichiers par le terminal.")
    sys.exit(0)


if __name__ == "__main__":
    main()
