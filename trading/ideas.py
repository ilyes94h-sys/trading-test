"""Suivi des idées de Bull et des alertes de Bear, comparées à SPY après 1, 3, 6 et 12 mois (idée d'Ilyes, 31/12/2026).

Le tableau (`work/suivi_idees.md`) n'est écrit que les soirs où l'Arbitre rédige un résumé trimestriel ou annuel : il lui sert à dire,
sur des faits, si Bull a été trop optimiste ou Bear trop sévère. Les idées sont relues dans les rapports enregistrés en base
(table `wakes`) ; chaque mesure est gardée dans `idea_results`."""
from __future__ import annotations

import re
from calendar import monthrange
from datetime import date, timedelta

from . import alpaca, config, memory

MARKET = "MARCHÉ"
MARKET_ETFS = config.BROAD_ETFS - {"VT"}  # suivent SPY ou presque : un avis sur le marché, pas un choix de titre
AGAINST = ("vendre", "alléger", "éviter")
STALE_DAYS = 7  # dernière clôture plus vieille que cela à l'échéance : titre plus coté, pas de mesure
_SYMBOL = re.compile(r"[A-Z]{1,5}(?:\.[A-Z]{1,2})?")


def parse(report: str) -> list[dict]:
    """Titres des idées (Bull) ou des alertes (Bear) : symbole, avis, note. Une ligne sans symbole lisible est ignorée."""
    out: dict = {}
    for line in memory._report_key_lines(report or ""):
        if not line.startswith("- "):
            continue
        parts = re.split(r"\s+[—–-]\s+", line[2:])
        if len(parts) < 2:
            continue
        action = re.match(r"\W*(\w+)", parts[1].lower())
        score = re.search(r"(?:conviction|gravité)\D{0,5}([1-5])", line, re.I)
        head = parts[0].strip()
        if head.upper().startswith(("MARCHÉ", "MARCHE")):
            symbols = [MARKET]
        else:
            symbols = [s.strip() for s in re.split(r"[/,&+]| et ", re.sub(r"\(.*?\)", "", head))]
            symbols = [MARKET if s in MARKET_ETFS else s for s in symbols if _SYMBOL.fullmatch(s)]
        for s in symbols:
            out.setdefault(s, {"symbol": s, "action": action.group(1) if action else "?", "score": int(score.group(1)) if score else None})
    return list(out.values())


def _family(agent: str, action: str) -> str:
    if agent == "bear":
        return "contre" if action in AGAINST else "surveiller"
    return "surveiller" if action in ("surveiller", "attendre", "conserver") else "pour"


def load(conn) -> list[dict]:
    """Une entrée par idée. Une idée répétée de réveil en réveil compte une fois, à partir de la première proposition."""
    ideas, current = [], {}
    for w in conn.execute("SELECT id, bull_report, bear_report FROM wakes WHERE bull_report IS NOT NULL OR bear_report IS NOT NULL ORDER BY id"):
        day = memory._wake_date(w["id"])
        for agent in ("bull", "bear"):
            for m in parse(w[f"{agent}_report"]):
                key = (agent, m["symbol"], _family(agent, m["action"]))
                idea = current.get(key)
                if not idea or (day - idea["last_day"]).days > config.IDEA_REPEAT_DAYS:
                    idea = current[key] = {**m, "agent": agent, "family": key[2], "wake_id": w["id"], "day": day, "wakes": []}
                    ideas.append(idea)
                idea["wakes"].append(w["id"])
                idea["last_day"], idea["last_score"] = day, m["score"]
    return ideas


def followed(conn, idea: dict) -> str:
    """L'Arbitre a-t-il suivi, à l'un des réveils où l'idée était présentée ? (ordres exécutés seulement)"""
    if idea["family"] == "surveiller":
        return "-"
    symbols = sorted(MARKET_ETFS) if idea["symbol"] == MARKET else [idea["symbol"]]
    sides = {r["side"] for r in conn.execute(
        f"SELECT side FROM orders WHERE CAST(COALESCE(filled_qty, '0') AS REAL) > 0 AND symbol IN ({','.join('?' * len(symbols))}) "
        f"AND wake_id IN ({','.join('?' * len(idea['wakes']))})", (*symbols, *idea["wakes"]))}
    if idea["family"] == "pour":
        return "oui" if "buy" in sides else "non"
    if idea["action"] == "éviter":
        return "non" if "buy" in sides else "oui"
    return "oui" if "sell" in sides else "non"


def due_day(day: date, months: int) -> date:
    y, m = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(y, m + 1, min(day.day, monthrange(y, m + 1)[1]))


def _change(bars: list, start: date, end: date) -> float | None:
    """Variation en % entre les clôtures (ajustées) de deux jours, ou du dernier jour de bourse qui précède."""
    def close(day: date):
        past = [b for b in bars if str(b.get("t", ""))[:10] <= day.isoformat()]
        fresh = past and str(past[-1]["t"])[:10] >= (day - timedelta(days=STALE_DAYS)).isoformat()
        return float(past[-1]["c"]) if fresh else None
    a, b = close(start), close(end)
    return (b / a - 1) * 100 if a and b else None


def measure(conn, ideas: list[dict], today: date) -> None:
    """Remplit idea["results"] = {mois: (variation du titre en %, écart à SPY en points)}. Une mesure faite ne change plus."""
    missing = []
    for i in ideas:
        i["results"] = {r["months"]: (r["move_pct"], r["gap_pts"]) for r in conn.execute(
            "SELECT months, move_pct, gap_pts FROM idea_results WHERE wake_id=? AND agent=? AND symbol=?", (i["wake_id"], i["agent"], i["symbol"]))}
        missing += [(i, m) for m in config.IDEA_MONTHS if m not in i["results"] and due_day(i["day"], m) < today]
    if not missing:
        return
    bench = config.MOVE_BENCHMARK
    days = (today - min(i["day"] for i, _ in missing)).days + 15
    bars = alpaca.get_daily_bars(sorted({bench} | {i["symbol"] for i, _ in missing} - {MARKET}), days=days, calendar_days=days)
    for i, m in missing:
        end = due_day(i["day"], m)
        ref = _change(bars.get(bench) or [], i["day"], end)
        move = ref if i["symbol"] == MARKET else _change(bars.get(i["symbol"]) or [], i["day"], end)
        if ref is None or move is None:
            continue
        i["results"][m] = (round(move, 1), round(move - ref, 1))
        conn.execute("INSERT OR IGNORE INTO idea_results(wake_id, agent, symbol, months, move_pct, gap_pts) VALUES (?,?,?,?,?,?)",
                     (i["wake_id"], i["agent"], i["symbol"], m, *i["results"][m]))
    conn.commit()


def _stats(ideas: list[dict]) -> list[str]:
    """Bilan à partir de 3 mois, par agent : combien d'avis dans le bon sens, écart moyen à SPY."""
    out = []
    for m in config.IDEA_MONTHS[1:]:
        for agent, family, name, word in (("bull", "pour", "Bull, idées", "devant"), ("bear", "contre", "Bear, alertes « vendre, alléger, éviter »", "derrière")):
            done = [i for i in ideas if i["agent"] == agent and i["family"] == family and i["symbol"] != MARKET and m in i["results"]]

            def line(rows):
                gaps = [i["results"][m][1] for i in rows]
                good = sum(g > 0 if family == "pour" else g < 0 for g in gaps)
                return f"{good} sur {len(gaps)} {word} SPY, écart moyen {sum(gaps) / len(gaps):+.1f} pts"
            if done:
                strong = [i for i in done if (i["score"] or 0) >= 4]
                out.append(f"- {name}, à {m} mois : {line(done)}" + (f" ; notes 4-5 : {line(strong)}" if 0 < len(strong) < len(done) else ""))
    return out


def table(conn, due: list[dict], today: date) -> str:
    """Contenu de work/suivi_idees.md ; vide si aucune idée n'est arrivée à échéance dans les périodes à résumer."""
    due = [d for d in due if d["period_type"] in config.IDEA_SUMMARIES]
    if not due:
        return ""
    ideas = load(conn)
    measure(conn, ideas, today)
    periods = [(date.fromisoformat(d["start_date"]), date.fromisoformat(d["end_date"])) for d in due]
    shown = [i for i in ideas if any(a <= due_day(i["day"], m) <= b for m in config.IDEA_MONTHS for a, b in periods)]
    if not shown:
        return ""

    def cells(i: dict, col: int) -> str:
        return " | ".join((f"{i['results'][m][col]:+.1f}" if m in i["results"] else "n.d.") if due_day(i["day"], m) < today else ""
                          for m in config.IDEA_MONTHS)

    def rows(items: list[dict], col: int) -> list[str]:
        head = " | ".join(f"{m} mois" for m in config.IDEA_MONTHS)
        out = [f"| Date | Agent | Titre | Avis | Note | Suivi | {head} |", "|" + "---|" * (6 + len(config.IDEA_MONTHS))]
        for i in items:
            note = str(i["score"] or "?") + (f" puis {i['last_score']}" if i["last_score"] and i["last_score"] != i["score"] else "")
            out.append(f"| {i['day']:%d/%m/%Y} | {i['agent'].capitalize()} | {i['symbol']} | {i['action']} | {note} | {followed(conn, i)} | {cells(i, col)} |")
        return out
    stocks, market = [i for i in shown if i["symbol"] != MARKET], [i for i in shown if i["symbol"] == MARKET]
    out = ["# Suivi des idées de Bull et des alertes de Bear", "",
           "Calculé par le script, pour la rubrique « Calibration Bull vs Bear » du résumé. Une idée répétée compte une fois, à partir de sa "
           "première proposition. « Suivi » : l'Arbitre a passé un ordre exécuté dans ce sens (pour « éviter » : il n'a pas acheté). "
           "« n.d. » : cours introuvable.",
           "À 1 mois, il est trop tôt pour juger : c'est surtout du hasard. Une bonne thèse peut mal tourner, et une mauvaise réussir.", ""]
    stats = _stats(ideas)
    out += ["## Bilan depuis le début", "", *(stats or ["Aucune idée n'a encore 3 mois : pas de bilan possible."]), ""]
    if stocks:
        out += ["## Idées arrivées à une échéance pendant la période à résumer (écart à SPY, en points)", "", *rows(stocks, 1), ""]
    if market:
        out += ["## Avis sur le marché entier (variation de SPY, en %)", "", *rows(market, 0), ""]
    return "\n".join(out)
