"""Rythme des agents (décision d'Ilyes du 23/12/2026) : le script tourne chaque jour ouvré (stops, accords, suivi des
ordres) ; Bull, Bear et l'Arbitre une fois par semaine, plus un réveil exceptionnel si un fait le justifie."""
from __future__ import annotations

from datetime import date, timedelta

from . import config, memory

DAYS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
NO_AGENTS_PREFIX = "**Sans agents**"    # début du résumé de tout jour sans agents (écarté de la mémoire de l'Arbitre et du carnet)
INCOMPLETE = "réveil incomplet"        # dans le résumé d'un réveil où l'Arbitre n'a rien rendu


def weekly_phase(d: date) -> bool:
    return d >= config.WEEKLY_AGENTS_FROM


def is_planned(d: date) -> bool:
    """Un réveil complet est-il prévu ce jour-là (hors jours fériés, rattrapages et réveils exceptionnels) ?"""
    return d.weekday() == config.AGENTS_WEEKDAY if weekly_phase(d) else d.weekday() < 5


def last_full_wake(conn) -> date | None:
    """Dernier réveil où un analyste et l'Arbitre ont rendu leur travail."""
    row = conn.execute(
        "SELECT MAX(id) AS m FROM wakes WHERE (COALESCE(bull_report, '') != '' OR COALESCE(bear_report, '') != '') "
        "AND decision_summary IS NOT NULL AND decision_summary NOT LIKE ?", (f"%{INCOMPLETE}%",)).fetchone()
    return date.fromisoformat(row["m"][:10]) if row and row["m"] else None


def _day_falls(snapshot: dict) -> list[str]:
    """Positions détenues qui chutent aujourd'hui : bien plus que SPY, ou en absolu pour ce qui ne suit pas SPY.
    Une forte hausse ou une chute de tout le marché attend le prochain réveil prévu (décision d'Ilyes du 24/12/2026)."""
    cours = snapshot.get("cours") or {}
    bench = (cours.get(config.MOVE_BENCHMARK) or {}).get("var_jour_pct") or 0
    absolute = memory._absolute_assets()
    out = []
    for p in snapshot.get("positions", []):
        sym = p["symbole"]
        day = (cours.get(sym) or {}).get("var_jour_pct")
        if day is None or sym in config.BROAD_ETFS or sym in config.MONEY_MARKET_ETFS:
            continue
        if sym in absolute:
            if day <= -config.WAKE_FALL_ABSOLUTE_PCT:
                out.append(f"{sym} {day:+.1f} % aujourd'hui")
        elif day < 0 and round(day - bench, 2) <= -config.WAKE_FALL_PTS:
            out.append(f"{sym} {day:+.1f} % aujourd'hui, contre {bench:+.1f} % pour {config.MOVE_BENCHMARK}")
    return out


def agents_due(conn, today: date, snapshot: dict) -> tuple[bool, str]:
    """(faut-il lancer les agents ce soir, pourquoi en une phrase)."""
    if not weekly_phase(today):
        return True, "Réveil quotidien"
    name = DAYS_FR[config.AGENTS_WEEKDAY]
    planned = today - timedelta(days=(today.weekday() - config.AGENTS_WEEKDAY) % 7)  # dernier jour prévu, aujourd'hui compris
    last = last_full_wake(conn)
    if last is None or last < planned:  # jour férié, alarme ou panne le jour prévu : rattrapé au premier jour possible
        return True, "Réveil hebdomadaire" + ("" if today == planned else f" (rattrapage du {name} {planned:%d/%m})")
    sold = dict.fromkeys(f["symbole"] for f in snapshot.get("ventes_automatiques") or [])  # un titre cité une seule fois
    facts = [f"vente automatique de {s}" for s in sold] + _day_falls(snapshot)
    if facts:
        return True, "Réveil exceptionnel : " + " ; ".join(facts)
    return False, "Jour de surveillance : aucun stop déclenché ni forte chute d'une position"


def next_planned(today: date) -> str:
    d = today + timedelta(days=1)
    while not is_planned(d):
        d += timedelta(days=1)
    return f"{DAYS_FR[d.weekday()]} {d:%d/%m}"


def closed_text(conn, today: date, snapshot: dict, trading_day: bool) -> str:
    """Bourse fermée à l'heure du réveil : rien ne peut s'exécuter ce soir, les agents attendent un jour où elle est ouverte."""
    if today.weekday() >= 5:
        why = "bourse de New York fermée (week-end)"
    elif not trading_day:
        why = "bourse de New York fermée (jour férié)"
    else:
        why = "bourse de New York déjà fermée à cette heure (séance écourtée ou lancement hors séance)"
    d = today + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    # une vente automatique pas encore vue compte encore ce jour-là ; un mouvement de la journée, non
    due, _ = agents_due(conn, d, {"ventes_automatiques": snapshot.get("ventes_automatiques")})
    return f"{why}. Prochain réveil des agents : " + ("prochain jour de bourse" if due else next_planned(today))


def rhythm_text(today: date, why: str) -> str:
    """Ligne « Rythme » de contexte.md : pourquoi ce réveil, quand sera le prochain, ce que fait le script entre-temps."""
    name = DAYS_FR[config.AGENTS_WEEKDAY]
    between = (f"le script vérifie les stops chaque jour ouvré vers 21h15 (Paris) et vend si besoin ; il réveille les agents plus tôt "
               f"si un stop ou un take profit se déclenche, ou si une position perd dans la journée au moins {config.WAKE_FALL_PTS} points de plus "
               f"que {config.MOVE_BENCHMARK} ({config.WAKE_FALL_ABSOLUTE_PCT} % pour les obligations, l'or et les matières premières)")
    if not weekly_phase(today):
        return (f"{why}. À partir du {config.WEEKLY_AGENTS_FROM:%d/%m/%Y}, Bull, Bear et l'Arbitre ne tournent plus que le {name} ; "
                f"les autres jours, {between}.")
    return f"{why}. Prochain réveil des agents : {next_planned(today)}. D'ici là, {between}."


def news_days(today: date) -> int:
    """Les actualités fournies couvrent l'intervalle entre deux réveils des agents."""
    return 7 if weekly_phase(today) else 3
