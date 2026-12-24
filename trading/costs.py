"""Coût IA simulé : on relit les transcriptions de Claude Code et on applique les prix de l'API.

Chaque réponse du modèle y note ses tokens (entrée, lecture et écriture de cache, sortie).
On les multiplie par les prix publics, on ajoute 0,01 $ par recherche web, et on enregistre
le tout par agent dans la table api_costs. Puis on en déduit le budget du réveil suivant.
"""
from __future__ import annotations

import calendar
import json
import os
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal
from pathlib import Path

from . import config

M = Decimal(1_000_000)


GEMINI_SUFFIX = "@gemini"  # agent de la ligne de coût Gemini dans api_costs (hors budget du mois)

def _price(model: str):
    model = model or ""
    for key, p in config.PRICES_USD_PER_MTOK.items():
        if model.startswith(key):
            return key, p
    for family in ("fable", "opus", "sonnet", "haiku"):  # modèle inconnu : on prend sa famille
        if family in model:
            key = next(k for k in config.PRICES_USD_PER_MTOK if family in k)
            return key, config.PRICES_USD_PER_MTOK[key]
    key = "claude-fable-5-2"  # au pire, le plus cher : on ne sous-estime pas
    return key, config.PRICES_USD_PER_MTOK[key]


def usage_cost(model: str, u: dict) -> Decimal:
    _, (inp, out, cread, cw5, cw1) = _price(model)
    cc = u.get("cache_creation") or {}
    w1 = Decimal(cc.get("ephemeral_1h_input_tokens") or 0)
    wtotal = Decimal(u.get("cache_creation_input_tokens") or 0)
    w5 = Decimal(cc.get("ephemeral_5m_input_tokens") or 0) or max(wtotal - w1, Decimal(0))
    i, r, o = (Decimal(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "output_tokens"))
    cost = (i * inp + r * cread + w5 * cw5 + w1 * cw1 + o * out) / M
    if "haiku" in model and i + r + w5 + w1 > config.HAIKU_LONG_PROMPT[0]:
        cost *= config.HAIKU_LONG_PROMPT[1]
    return cost


def transcript_usage(path: Path, skip_sidechain: bool = False) -> dict:
    """Additionne l'usage d'une transcription .jsonl (une ligne par bloc : dédoublonnage par id)."""
    per_msg: dict = {}
    if not path or not Path(path).exists():
        return {}
    for line in Path(path).read_text(errors="ignore").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        if ev.get("type") != "assistant" or not msg.get("usage"):
            continue
        if skip_sidechain and ev.get("isSidechain"):
            continue
        per_msg[msg.get("id") or ev.get("requestId") or ev.get("uuid")] = (msg.get("model", ""), msg["usage"])
    tot = {"model": "", "input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "cost_usd": Decimal(0)}
    for model, u in per_msg.values():
        if model.startswith("<"):  # messages synthétiques, sans coût
            continue
        tot["model"] = tot["model"] or model
        tot["input"] += u.get("input_tokens") or 0
        tot["cache_write"] += u.get("cache_creation_input_tokens") or 0
        tot["cache_read"] += u.get("cache_read_input_tokens") or 0
        tot["output"] += u.get("output_tokens") or 0
        tot["cost_usd"] += usage_cost(model, u)
    return tot if per_msg else {}


def agent_transcripts(work_dir: Path) -> tuple[Path | None, list[tuple[str, Path]]]:
    """Transcription de l'orchestrateur et celles des sous-agents [(type, chemin)], notées par scripts/budget_hook.py."""
    session = json.loads((work_dir / "session.json").read_text()) if (work_dir / "session.json").exists() else {}
    agents = json.loads((work_dir / "agents.json").read_text()) if (work_dir / "agents.json").exists() else {}
    main = session.get("transcript_path")
    if not main:
        return None, []
    sub_dir = Path(main).with_suffix("") / "subagents"
    known = {Path(v["path"]).name: v["type"] for v in agents.values() if v.get("path")}
    subs = []
    for f in sorted(sub_dir.glob("agent-*.jsonl")) if sub_dir.exists() else []:
        kind = known.get(f.name)
        if not kind:
            meta = f.with_name(f.stem + ".meta.json")
            txt = meta.read_text(errors="ignore") if meta.exists() else ""
            kind = next((k for k in ("bull-analyst", "bear-analyst", "arbitre") if k in txt), "autre-sous-agent")
        subs.append((kind, f))
    return Path(main), subs


def collect_wake_costs(work_dir: Path) -> dict[str, dict]:
    """Coûts du réveil par agent, à partir des chemins notés par scripts/budget_hook.py."""
    counters = json.loads((work_dir / "compteurs.json").read_text()) if (work_dir / "compteurs.json").exists() else {}
    out: dict[str, dict] = {}
    main, subs = agent_transcripts(work_dir)
    if main:
        u = transcript_usage(main, skip_sidechain=True)
        if u:
            out["orchestrateur"] = u
        for kind, f in subs:
            u = transcript_usage(f)
            if u:
                prev = out.get(kind)
                if prev:  # un même agent relancé : on additionne
                    for k in ("input", "cache_write", "cache_read", "output", "cost_usd"):
                        prev[k] += u[k]
                else:
                    out[kind] = u
    # Bull ou Bear sur Gemini : coût réel noté par trading/gemini_agent.py (recherches Google comprises).
    gem_path = work_dir / "gemini_couts.json"
    try:
        gem = json.loads(gem_path.read_text()) if gem_path.exists() else {}
    except ValueError:
        gem = {}
    # Ligne à part « bull-analyst@gemini » : facture Google réelle, hors budget IA du mois (choix d'Ilyes du
    # 10/12/2026), plafonnée par le solde prépayé. Si Claude a pris le relais, sa ligne reste à son nom.
    for agent, g in gem.items():
        out[agent + GEMINI_SUFFIX] = {
            "model": g.get("model"), "input": int(g.get("input", 0)), "cache_write": 0,
            "cache_read": int(g.get("cache_read", 0)), "output": int(g.get("output", 0)),
            "cost_usd": Decimal(str(g.get("cost_usd", "0")))}
    for agent in ("bull-analyst", "bear-analyst"):
        n = counters.get(f"{agent}:WebSearch", 0)
        if not n:
            continue
        if agent in gem and agent not in out:  # Gemini a rendu le rapport : ses recherches Google sont gratuites
            out[agent + GEMINI_SUFFIX]["web_searches"] = n
            continue
        row = out.setdefault(agent, {"model": config.MODELS[agent], "input": 0, "cache_write": 0,
                                     "cache_read": 0, "output": 0, "cost_usd": Decimal(0)})
        row["web_searches"] = n
        row["cost_usd"] += config.WEB_SEARCH_USD * n  # frais de recherche Claude
    return out


def record(conn, wake_id: str, costs: dict[str, dict]) -> Decimal:
    conn.execute("DELETE FROM api_costs WHERE wake_id = ?", (wake_id,))
    total = Decimal(0)
    for agent, c in costs.items():
        conn.execute(
            "INSERT INTO api_costs(wake_id, agent, model, input_tokens, cache_write_tokens, cache_read_tokens, "
            "output_tokens, web_searches, cost_usd) VALUES (?,?,?,?,?,?,?,?,?)",
            (wake_id, agent, c.get("model"), c.get("input", 0), c.get("cache_write", 0), c.get("cache_read", 0),
             c.get("output", 0), c.get("web_searches", 0), str(c["cost_usd"].quantize(Decimal("0.0001")))))
        total += c["cost_usd"]
    conn.commit()
    return total


# --- Budget du mois ----------------------------------------------------------------------
def eur(usd: Decimal) -> Decimal:
    return (Decimal(usd) / config.USD_PER_EUR).quantize(Decimal("0.01"))


def month_bounds(d: date) -> tuple[str, str]:
    start = d.replace(day=1)
    end = start.replace(day=calendar.monthrange(d.year, d.month)[1]) + timedelta(days=1)
    return start.strftime("%Y-%m-%dT00:00Z"), end.strftime("%Y-%m-%dT00:00Z")


def month_spent_usd(conn, d: date, gemini: bool = False) -> Decimal:
    """Dépense du mois comptée dans le budget (Claude). gemini=True : la facture Gemini, hors budget."""
    lo, hi = month_bounds(d)
    rows = conn.execute("SELECT cost_usd FROM api_costs WHERE wake_id >= ? AND wake_id < ? AND agent "
                        + ("LIKE" if gemini else "NOT LIKE") + " ?", (lo, hi, "%" + GEMINI_SUFFIX)).fetchall()
    return sum((Decimal(r["cost_usd"]) for r in rows), Decimal(0))


def remaining_wakes(conn, d: date, include_current: bool = True) -> int:
    """Réveils des agents encore prévus ce mois-ci (chaque jour ouvré, puis une fois par semaine), celui en cours compris."""
    from . import schedule
    last = calendar.monthrange(d.year, d.month)[1]
    planned = sum(1 for day in range(d.day, last + 1) if schedule.is_planned(date(d.year, d.month, day)))
    if not schedule.is_planned(d) and schedule.weekly_phase(d):  # réveil exceptionnel ou rattrapage : en plus des réveils prévus
        return planned + 1 if include_current else planned
    lo = d.strftime("%Y-%m-%dT00:00Z")
    hi = (d + timedelta(days=1)).strftime("%Y-%m-%dT00:00Z")
    done_today = conn.execute("SELECT COUNT(*) AS n FROM wakes WHERE id >= ? AND id < ? AND finished_at IS NOT NULL",
                              (lo, hi)).fetchone()["n"] if d.weekday() < 5 else 0
    n = planned * config.WAKES_PER_DAY - min(done_today, config.WAKES_PER_DAY)
    return max(n, 1 if include_current else 0)


def _recent(conn, sql: str) -> list:
    return [r[0] for r in conn.execute(sql).fetchall() if r[0] is not None]


def compute_budget(conn, today: date) -> dict:
    target = config.MONTHLY_AI_TARGET_EUR * config.USD_PER_EUR
    cap = config.MONTHLY_AI_BUDGET_EUR * config.USD_PER_EUR
    spent = month_spent_usd(conn, today)
    n = remaining_wakes(conn, today)
    allowance = (target - spent) / n

    full = "wake_id IN (SELECT wake_id FROM api_costs WHERE agent = 'arbitre')"  # sans les jours où seul le script tourne
    fixed = _recent(conn, f"SELECT SUM(CAST(cost_usd AS REAL)) FROM api_costs WHERE {full} AND agent NOT IN "
                          "('bull-analyst','bear-analyst') AND agent NOT LIKE '%" + GEMINI_SUFFIX + "' GROUP BY wake_id ORDER BY wake_id DESC LIMIT 10")
    base = config.ANALYST_BASE_COST_USD
    fixed_est = (Decimal(str(sorted(fixed)[len(fixed) // 2])) if len(fixed) >= 3 else config.DEFAULT_FIXED_COST_USD) \
        + 2 * base
    per_search = _recent(conn, "SELECT SUM(CAST(cost_usd AS REAL) - %s) / SUM(web_searches) FROM api_costs "
                               "WHERE agent IN ('bull-analyst','bear-analyst') AND web_searches > 0 "
                               "GROUP BY wake_id ORDER BY wake_id DESC LIMIT 10" % float(base))
    per_search_est = max(Decimal(str(sum(per_search) / len(per_search))), config.WEB_SEARCH_USD) \
        if len(per_search) >= 3 else config.DEFAULT_COST_PER_SEARCH_USD

    for_analysts = allowance - fixed_est
    raw = (for_analysts / 2 / per_search_est).to_integral_value(ROUND_FLOOR) if for_analysts > 0 else Decimal(0)
    searches = int(min(max(raw, config.SEARCHES_MIN), config.SEARCHES_MAX))
    min_wake = fixed_est + 2 * config.SEARCHES_MIN * per_search_est
    if cap - spent < min_wake * Decimal("1.2"):
        mode, searches = "arrêt", 0          # le plafond de 20 € ne sera jamais franchi
    elif allowance < min_wake:
        mode = "économie"                    # au-dessus de l'objectif : strict minimum
    elif searches >= config.SEARCHES_MAX:
        mode = "large"
    else:
        mode = "normal"
    fetches = 0 if mode in ("arrêt", "économie") else min(max(searches // 2, 1), config.FETCHES_MAX)
    reserve = _reserve(target, cap, spent, n, fixed_est + 2 * searches * per_search_est, per_search_est, min_wake) \
        if mode in ("normal", "large") else 0
    return {
        "mode": mode,
        "objectif_mois_eur": float(config.MONTHLY_AI_TARGET_EUR),
        "budget_mois_eur": float(config.MONTHLY_AI_BUDGET_EUR),
        "depense_mois_eur": float(eur(spent)),
        "reste_objectif_eur": float(eur(target - spent)),
        "reveils_restants": n,
        "enveloppe_reveil_eur": float(eur(max(allowance, Decimal(0)))),
        "cout_fixe_estime_eur": float(eur(fixed_est)),
        "cout_par_recherche_estime_eur": float(eur(per_search_est)),
        "recherches_par_analyste": searches,
        "lectures_par_analyste": fetches,
        # Sur Gemini, la recherche Google ne coûte que ses tokens : quota plus large, sauf quand le mois chauffe.
        "recherches_gemini": max(config.GEMINI_SEARCHES, searches) if mode in ("normal", "large") else searches,
        "reserve_reveil": reserve,
        "credits": {a: (0 if mode == "arrêt" else min(n, config.TERMINAL_CREDITS_ECONOMY) if mode == "économie" else n)
                    for a, n in config.TERMINAL_CREDITS.items()},
        # Ambiance des réseaux : seulement avec une clé Adanos, et coupée quand le mois chauffe.
        "ambiance_disponible": bool(os.environ.get("ADANOS_API_KEY", "").strip()),
        "ambiance_autorise": mode in ("normal", "large"),
    }


def _reserve(target, cap, spent, n, wake_est, per_search, min_wake) -> int:
    """Recherches en plus accordables ce réveil, payées sur la marge du mois.

    Après ce réveil et la réserve, l'objectif doit encore laisser aux réveils suivants de quoi rester
    en mode normal (avec 10 % de marge), et le plafond doit rester hors d'atteinte. En fin de mois
    économe, la marge est grande et peu de réveils restent : la réserve grandit."""
    later = n - 1
    for k in range(config.RESERVE_MAX_PER_WAKE, 0, -1):
        left = target - spent - wake_est - k * per_search
        ok_target = left >= later * min_wake * Decimal("1.1") if later else left >= 0
        ok_cap = cap - spent - wake_est - k * per_search >= later * min_wake * Decimal("1.2") + min_wake
        if ok_target and ok_cap:
            return k
    return 0


def projection_eur(conn, today: date) -> dict:
    spent = month_spent_usd(conn, today)
    lo, hi = month_bounds(today)
    per_wake = _recent(conn, "SELECT SUM(CAST(cost_usd AS REAL)) FROM api_costs WHERE wake_id >= '%s' AND wake_id < '%s' "
                             "AND wake_id IN (SELECT wake_id FROM api_costs WHERE agent = 'arbitre') "
                             "AND agent NOT LIKE '%%%s' GROUP BY wake_id" % (lo, hi, GEMINI_SUFFIX))
    avg = Decimal(str(sum(per_wake) / len(per_wake))) if per_wake else config.DEFAULT_FIXED_COST_USD
    proj = spent + avg * remaining_wakes(conn, today, include_current=False)
    return {"depense": eur(spent), "moyenne_reveil": eur(avg), "projection": eur(proj),
            "gemini_mois": eur(month_spent_usd(conn, today, gemini=True)),
            "reveils": len(per_wake), "budget": config.MONTHLY_AI_BUDGET_EUR,
            "objectif": config.MONTHLY_AI_TARGET_EUR}


def now_paris_date() -> date:
    from zoneinfo import ZoneInfo
    return datetime.now(timezone.utc).astimezone(ZoneInfo(config.TIMEZONE)).date()
