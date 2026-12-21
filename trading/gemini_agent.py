"""Bull ou Bear sur Gemini (API Google), à la place du sous-agent Claude.

Même prompt (.claude/agents/<agent>.md), mêmes outils, mêmes quotas : chaque outil passe par
scripts/budget_hook.py exactement comme pour un sous-agent Claude (crédits, recherches, réserve),
puis la commande `python -m trading.cli ...` est lancée telle quelle. La recherche web passe par
Google Search (un appel Gemini dédié par recherche, pour pouvoir la compter), la lecture de page
par un simple téléchargement. Le rapport final est écrit dans work/bull.md ou work/bear.md, le
coût dans work/gemini_couts.json et le journal des outils dans work/gemini_journal_<agent>.json.
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path

from . import config

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SYMBOL = re.compile(r"^[A-Za-z.]{1,6}$")
CRITERE = re.compile(r"^[a-z0-9_]{1,20}=[A-Za-z0-9_.,\-]{1,60}$")
FILES = {"bull-analyst": "bull.md", "bear-analyst": "bear.md"}
_HARD_END = [float("inf")]  # fin absolue de la commande (time.monotonic), fixée par run()


def _left() -> float:
    return _HARD_END[0] - time.monotonic()

ADAPTER = """

## Fonctionnement de ce réveil (moteur Gemini)
Tu n'as ni terminal ni accès aux fichiers : `work/contexte.md`, `work/snapshot.json` et, s'il existe, ton rappel `work/rappel_bull.md` ou `work/rappel_bear.md` sont recopiés en entier dans le premier message. Les commandes du mode d'emploi sont des fonctions que tu appelles directement : `fiche`, `screener`, `news`, `ambiance` (si le mode d'emploi la liste) et `reserve`. La recherche web est la fonction `recherche_web`, la lecture d'une page entière `lire_page`. Quotas et crédits sont les mêmes que dans le mode d'emploi ; un appel refusé te dit pourquoi.
Ton dernier message, sans appel de fonction, est ton rapport final, au format demandé : rien d'autre (pas de préambule)."""

TOOLS = [
    {"name": "screener", "description": "Chercher dans environ 1 700 actions et ETF avec des critères clé=valeur (syntaxe dans le mode d'emploi de contexte.md). 1 crédit.",
     "parameters": {"type": "object", "properties": {"criteres": {"type": "array", "items": {"type": "string"}, "description": "ex. [\"type=actions\", \"secteur=sante\", \"tri=haut52\", \"sens=bas\"]"}}, "required": ["criteres"]}},
    {"name": "fiche", "description": "Tout sur 1 à 3 titres cotés aux États-Unis : cours, courbes sur 5 ans, un an et 20 séances, ratios, avis d'analystes et date des prochains résultats, comptes officiels SEC, actualités des 7 derniers jours. 1 crédit par titre.",
     "parameters": {"type": "object", "properties": {"symboles": {"type": "array", "items": {"type": "string"}, "description": "1 à 3 symboles, ex. [\"NVDA\"]"}}, "required": ["symboles"]}},
    {"name": "recherche_web", "description": "Recherche Google : renvoie les faits trouvés avec leurs sources (titre, adresse). Compte dans ton quota de recherches.",
     "parameters": {"type": "object", "properties": {"requete": {"type": "string"}}, "required": ["requete"]}},
    {"name": "lire_page", "description": "Lit une page web entière (article, communiqué). Compte dans ton quota de lectures.",
     "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "news", "description": "Actualités des 7 derniers jours : tout le marché (sans symbole) ou 1 à 3 titres. 1 crédit.",
     "parameters": {"type": "object", "properties": {"symboles": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "ambiance", "description": "Humeur des particuliers sur Reddit et X pour 1 à 3 titres (7 derniers jours). Seulement si le mode d'emploi la liste. Jamais une preuve. 1 crédit.",
     "parameters": {"type": "object", "properties": {"symboles": {"type": "array", "items": {"type": "string"}}}, "required": ["symboles"]}},
    {"name": "reserve", "description": "Demande 1 à 3 recherches ou lectures en plus, une fois ton quota épuisé, pour une question importante.",
     "parameters": {"type": "object", "properties": {"n": {"type": "integer"}, "raison": {"type": "string", "description": "une ligne, 10 à 200 caractères"}}, "required": ["n", "raison"]}},
]


def engine(agent: str) -> str:
    """Moteur effectif d'un analyste : "gemini" seulement si choisi dans config ET clé présente."""
    if config.ANALYST_ENGINES.get(agent) == "gemini" and os.environ.get("GEMINI_API_KEY", "").strip():
        return "gemini"
    return "claude"


def reset_counters(agent: str):
    """Après un échec de Gemini : rend ses quotas à l'agent pour que le sous-agent Claude reparte de zéro."""
    import fcntl
    with open(config.WORK_DIR / ".hook.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        p = config.WORK_DIR / "compteurs.json"
        try:
            c = json.loads(p.read_text()) if p.exists() else {}
        except ValueError:
            c = {}
        c = {k: v for k, v in c.items() if not k.startswith(agent + ":") or k.endswith((":bonus", ":bonus_utilise"))}
        p.write_text(json.dumps(c))


# --- Coût ----------------------------------------------------------------------------------
class Meter:
    def __init__(self, model: str):
        self.model = model
        self.u = {"input": 0, "cache_read": 0, "output": 0, "calls": 0}

    def add(self, usage: dict):
        prompt = int(usage.get("promptTokenCount") or 0) + int(usage.get("toolUsePromptTokenCount") or 0)
        cached = int(usage.get("cachedContentTokenCount") or 0)
        self.u["input"] += max(prompt - cached, 0)
        self.u["cache_read"] += cached
        self.u["output"] += int(usage.get("candidatesTokenCount") or 0) + int(usage.get("thoughtsTokenCount") or 0)
        self.u["calls"] += 1

    def cost(self) -> Decimal:
        p_in, p_out, p_cache = config.GEMINI_PRICES_USD_PER_MTOK[self.model]
        m = Decimal(1_000_000)
        return (self.u["input"] * p_in + self.u["output"] * p_out + self.u["cache_read"] * p_cache) / m


def _call(model: str, body: dict, meter: Meter, timeout: int = 150) -> dict:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    last = None
    for attempt in range(2):
        t = min(timeout, _left() - 5)
        if t < 20:  # la commande doit rendre la main avant le délai de l'orchestrateur
            last = last or "délai total de la commande atteint"
            break
        try:
            with urllib.request.urlopen(req, timeout=t) as resp:
                data = json.loads(resp.read())
            meter.add(data.get("usageMetadata") or {})
            return data
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} : {e.read()[:300].decode(errors='ignore')}"
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"{type(e).__name__} : {e}"
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"API Gemini indisponible ({last})")


# --- Garde-fou et outils ----------------------------------------------------------------------
def _hook(agent: str, tool: str, tool_input: dict) -> str | None:
    """Passe l'appel au garde-fou des sous-agents Claude : None si autorisé, sinon la raison du refus."""
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "agent_type": agent, "tool_input": tool_input,
             "moteur": "gemini"}
    r = subprocess.run([sys.executable, str(config.ROOT / "scripts" / "budget_hook.py")], input=json.dumps(event),
                       capture_output=True, text=True, cwd=config.ROOT, timeout=60)
    out = r.stdout.strip()
    if not out:
        return None
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
    except (ValueError, KeyError):
        return "refusé par le garde-fou"


def _cli(args: list[str]) -> str:
    try:
        r = subprocess.run([sys.executable, "-m", "trading.cli", *args], capture_output=True, text=True,
                           cwd=config.ROOT, timeout=max(5, min(config.GEMINI_TOOL_TIMEOUT_S, _left() - 150)))
    except subprocess.TimeoutExpired:
        return f"Outil trop lent (plus de {config.GEMINI_TOOL_TIMEOUT_S} s) : passe à autre chose."
    return (r.stdout + (("\n" + r.stderr) if r.returncode else "")).strip()[:30000]


def _symbols(v) -> list[str] | None:
    syms = [str(s).strip().upper() for s in (v or []) if str(s).strip()]
    return syms if all(SYMBOL.match(s) for s in syms) else None


def _page_text(url: str, limit: int = 15000) -> str:
    if not re.match(r"^https?://", url):
        return "Adresse invalide (http ou https seulement)."
    if _private_host(url):
        return "Adresse refusée (réseau local ou interne)."
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; trading-test/1.0)",
                                               "Accept": "text/html,application/xhtml+xml,text/plain"})
    try:
        with _open(req, timeout=30) as resp:
            raw = resp.read(3_000_000).decode(resp.headers.get_content_charset() or "utf-8", errors="ignore")
            final = resp.geturl()
    except urllib.error.HTTPError as e:
        return f"Page illisible (HTTP {e.code}) : cherche la même information reprise ailleurs."
    except Exception as e:
        return f"Page illisible ({type(e).__name__})."
    raw = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", raw)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    head = f"Adresse : {final}\n" + config.UNTRUSTED_PAGE_NOTE + "\n\n"
    return head + (text[:limit] + (" […]" if len(text) > limit else ""))


def _private_host(url: str) -> bool:
    """Une page du web public seulement : pas de localhost, d'adresse IP privée ni de service interne du serveur."""
    import ipaddress
    import urllib.parse
    host = (urllib.parse.urlsplit(url).hostname or "").strip("[]").lower()
    if not host or host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        return True
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        pass
    # Un nom de domaine peut pointer vers une adresse interne : on vérifie toutes les adresses qu'il donne.
    # Si le nom ne se résout pas ici (réseau qui passe par un proxy), c'est le proxy qui le résoudra.
    import socket
    try:
        infos = socket.getaddrinfo(host, None)
    except (OSError, UnicodeError):
        return False
    for info in infos:
        try:
            if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
                return True
        except ValueError:
            return True
    return False


def _open(req, timeout: int):
    return urllib.request.build_opener(_CheckedRedirect).open(req, timeout=timeout)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """Chaque redirection est revérifiée : une page publique ne peut pas renvoyer vers une adresse interne."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not re.match(r"^https?://", newurl) or _private_host(newurl):
            raise urllib.error.HTTPError(newurl, 403, "redirection refusée", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _real_url(uri: str) -> str:
    """Les sources de Google Search sont des liens de redirection opaques : on garde l'adresse réelle."""
    if "grounding-api-redirect" not in uri:
        return uri
    try:
        urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(uri), timeout=8)  # GET : certains refusent HEAD
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location", "")
        if re.match(r"^https?://", loc):
            return loc
    except Exception:
        pass
    return uri


def _search(query: str, meter: Meter) -> str:
    body = {"contents": [{"role": "user", "parts": [{"text":
            f"Recherche sur le web : {query}\nRéponds en français : les faits trouvés, chacun avec sa date, puis la liste "
            "des sources (titre — adresse — date). Ne rien inventer ; si rien de fiable, dis-le."}]}],
            "tools": [{"googleSearch": {}}],
            "generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}, "maxOutputTokens": 2000}}
    data = _call(meter.model, body, meter)
    cand = (data.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
    chunks = (cand.get("groundingMetadata") or {}).get("groundingChunks") or []
    links = [f"- {c['web'].get('title', '?')} — {_real_url(c['web'].get('uri', ''))}" for c in chunks[:10] if c.get("web")]
    return (text.strip() or "Aucun résultat.") + ("\n\nSources Google :\n" + "\n".join(links[:10]) if links else "")


def run_tool(agent: str, name: str, args: dict, meter: Meter) -> tuple[str, str, bool]:
    """Exécute un appel de fonction : (commande lisible, résultat, refusé ?)."""
    args = args or {}
    if name == "recherche_web":
        q = str(args.get("requete", "")).strip()[:300]
        label = f"recherche web : {q}"
        why = _hook(agent, "WebSearch", {"query": q})
        return (label, f"Refusé : {why}", True) if why else (label, _search(q, meter), False)
    if name == "lire_page":
        url = str(args.get("url", "")).strip()
        label = f"lecture de page : {url}"
        why = _hook(agent, "WebFetch", {"url": url})
        return (label, f"Refusé : {why}", True) if why else (label, _page_text(url), False)
    if name in ("fiche", "news", "ambiance"):
        syms = _symbols(args.get("symboles"))
        if syms is None:
            return f"{name} {args.get('symboles')}", "Refusé : symboles invalides (lettres et point, 6 au plus).", True
        cli = [name, *syms]
    elif name == "screener":
        crit = [str(c).strip() for c in (args.get("criteres") or [])]
        if not all(CRITERE.match(c) for c in crit):
            return f"screener {' '.join(crit)}", "Refusé : chaque critère s'écrit clé=valeur (voir le mode d'emploi).", True
        cli = ["screener", *crit]
    elif name == "reserve":
        try:
            n = int(args.get("n", 1))
        except (TypeError, ValueError):
            n = 1
        raison = re.sub(r'["`$\\;|&<>\n]', " ", str(args.get("raison", ""))).strip()[:200]
        cmd = f'python -m trading.cli reserve {n} "{raison}"'
        why = _hook(agent, "Bash", {"command": cmd})
        return (cmd.split("trading.cli ", 1)[1], f"Refusé : {why}", True) if why else \
               (cmd.split("trading.cli ", 1)[1], _cli(["reserve", str(n), raison]), False)
    else:
        return name, f"Refusé : fonction inconnue « {name} ».", True
    cmd = "python -m trading.cli " + " ".join(cli)
    why = _hook(agent, "Bash", {"command": cmd})
    label = " ".join(cli)
    return (label, f"Refusé : {why}", True) if why else (label, _cli(cli), False)


# --- Boucle de l'agent --------------------------------------------------------------------------
def system_prompt(agent: str) -> str:
    text = (config.ROOT / ".claude" / "agents" / f"{agent}.md").read_text()
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    adapter = ADAPTER
    try:
        n = json.loads((config.WORK_DIR / "budget.json").read_text()).get("recherches_gemini")
    except (OSError, ValueError):
        n = None
    if isinstance(n, int):
        adapter += (f"\nSur ce moteur, la recherche web passe par Google : ton quota de `recherche_web` est de **{n}** "
                    "à ce réveil (au lieu de celui du mode d'emploi). Les autres quotas ne changent pas.\n")
    return text.strip() + adapter


def first_message(wake_id: str, agent: str = "") -> str:
    ctx = (config.WORK_DIR / "contexte.md").read_text()
    snap = (config.WORK_DIR / "snapshot.json").read_text()
    msg = (f"Réveil {wake_id}. Rends ton rapport.\n\n===== work/contexte.md =====\n{ctx}\n\n"
           f"===== work/snapshot.json =====\n{snap}")
    recap = config.WORK_DIR / f"rappel_{agent.split('-')[0]}.md"
    if agent and recap.exists():
        msg += f"\n\n===== work/{recap.name} =====\n{recap.read_text()}"
    return msg


def run(agent: str, wake_id: str, model: str | None = None) -> dict:
    model = model or config.GEMINI_MODEL
    meter = Meter(model)
    journal: list[dict] = []
    contents = [{"role": "user", "parts": [{"text": first_message(wake_id, agent)}]}]
    base = {"systemInstruction": {"parts": [{"text": system_prompt(agent)}]},
            "tools": [{"functionDeclarations": TOOLS}],
            "generationConfig": {"thinkingConfig": {"thinkingLevel": config.GEMINI_THINKING},
                                 "maxOutputTokens": 32000}}
    deadline = time.monotonic() + config.GEMINI_DEADLINE_S
    _HARD_END[0] = time.monotonic() + config.GEMINI_HARD_LIMIT_S
    report = ""
    try:
        for turn in range(config.GEMINI_MAX_TURNS + 1):
            last = turn == config.GEMINI_MAX_TURNS or time.monotonic() > deadline
            body = dict(base, contents=contents)
            if last:
                body["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}}
                contents.append({"role": "user", "parts": [{"text": "Temps écoulé : plus d'outils. Rédige maintenant ton rapport final, au format demandé."}]})
            data = _call(model, body, meter)
            cand = (data.get("candidates") or [{}])[0]
            content = cand.get("content") or {"role": "model", "parts": []}
            contents.append(content)  # renvoyé tel quel : les signatures de pensée doivent revenir intactes
            calls = [p["functionCall"] for p in content.get("parts", []) if p.get("functionCall")]
            text = "".join(p.get("text", "") for p in content.get("parts", []) if p.get("text") and not p.get("thought"))
            if not calls:
                report = text.strip()
                if report or last:
                    break
                contents.append({"role": "user", "parts": [{"text": "Ton rapport est vide : rédige-le maintenant, au format demandé."}]})
                continue
            answers = []
            for fc in calls:
                try:
                    label, result, refused = run_tool(agent, fc.get("name", ""), fc.get("args") or {}, meter)
                except Exception as e:  # un outil en panne ne doit pas faire tomber tout le rapport
                    label, result, refused = fc.get("name", "?"), f"Outil en panne ({type(e).__name__}) : passe à autre chose.", True
                journal.append({"commande": label, "resultat": result, "refuse": refused})
                answers.append({"functionResponse": {"name": fc.get("name", ""), "response": {"result": result}}})
            contents.append({"role": "user", "parts": answers})
    finally:
        save_costs(agent, meter)
        (config.WORK_DIR / f"gemini_journal_{agent}.json").write_text(json.dumps(journal, ensure_ascii=False))
    if not report:
        raise RuntimeError("Gemini n'a pas rendu de rapport.")
    (config.WORK_DIR / FILES[agent]).write_text(report + "\n")
    return {"rapport": config.WORK_DIR / FILES[agent], "cout_usd": meter.cost(), "appels": meter.u["calls"], "outils": len(journal)}


def save_costs(agent: str, meter: Meter):
    """Bull et Bear tournent en parallèle et écrivent le même fichier : verrou pour ne perdre aucun coût."""
    import fcntl
    with open(config.WORK_DIR / ".gemini_couts.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _save_costs_locked(agent, meter)


def _save_costs_locked(agent: str, meter: Meter):
    p = config.WORK_DIR / "gemini_couts.json"
    try:
        allc = json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        allc = {}
    prev = allc.get(agent) or {"model": meter.model, "input": 0, "cache_read": 0, "output": 0, "cost_usd": "0"}
    allc[agent] = {"model": meter.model, "input": prev["input"] + meter.u["input"],
                   "cache_read": prev["cache_read"] + meter.u["cache_read"],
                   "output": prev["output"] + meter.u["output"],
                   "cost_usd": str(Decimal(prev["cost_usd"]) + meter.cost())}
    p.write_text(json.dumps(allc))
