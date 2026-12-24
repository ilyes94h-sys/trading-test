"""Retard durable d'une position sur SPY (idée d'Ilyes du 24/12/2026) : une question posée à l'Arbitre, jamais une vente
automatique. Tout est calculé sur des clôtures ajustées, dividendes compris, pour comparer à égalité."""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal

from . import config, db, memory

D = lambda x: Decimal(str(x or 0))


def lots(fills: list, symbols: list[str]) -> dict[str, list[tuple[str, Decimal, Decimal]]]:
    """Achats qui composent encore chaque ligne : (jour, quantité, montant). Une vente partielle réduit tous les achats
    dans la même proportion ; une ligne retombée à zéro repart de rien."""
    out: dict = {}
    for f in fills:
        sym = f.get("symbol")
        if sym not in symbols:
            continue
        q, cur = D(f.get("qty")), out.setdefault(sym, [])
        if f.get("side") == "buy":
            if q > 0:
                cur.append((str(f.get("transaction_time") or "")[:10], q, q * D(f.get("price"))))
            continue
        total = sum(x[1] for x in cur)
        left = total - q
        out[sym] = [(d, a * left / total, m * left / total) for d, a, m in cur] if left > Decimal("0.00001") else []
    return {s: v for s, v in out.items() if v}


def _ratio(closes: dict[str, float], price, day: str) -> float | None:
    """Cours actuel rapporté à la dernière clôture connue ce jour-là. None si l'historique ne remonte pas assez loin."""
    past = [d for d in closes if d <= day]
    return float(price) / closes[max(past)] if past and price and closes[max(past)] else None


def gaps(info: dict, sym: str, sym_lots: list, today: date) -> dict:
    """Écart à SPY en points : depuis l'achat (chaque achat compte pour son montant), et sur LAG_DAYS jours si la ligne
    est détenue depuis au moins ce temps."""
    mine, ref = info.get(sym) or {}, info.get(config.MOVE_BENCHMARK) or {}
    if not sym_lots or not mine.get("clotures") or not ref.get("clotures"):
        return {}

    def gap(day: str) -> float | None:
        a = _ratio(mine["clotures"], mine.get("dernier"), day)
        b = _ratio(ref["clotures"], ref.get("dernier"), day)
        return (a - b) * 100 if a and b else None
    out = {}
    parts = [(gap(day), float(amount or qty)) for day, qty, amount in sym_lots]
    if all(g is not None for g, _ in parts):
        out["ecart_spy_depuis_achat_pts"] = round(sum(g * w for g, w in parts) / sum(w for _, w in parts), 1)
    start = (today - timedelta(days=config.LAG_DAYS)).isoformat()
    if sym_lots[0][0] <= start and (g := gap(start)) is not None:
        out["ecart_spy_3_mois_pts"] = round(g, 1)
    return out


def tracked(sym: str) -> bool:
    """SPY n'est pas la bonne mesure pour les ETF larges, le monétaire, les obligations, l'or ou les matières premières."""
    return sym not in config.BROAD_ETFS and sym not in config.MONEY_MARKET_ETFS and sym not in memory._absolute_assets()


def flagged(conn, snapshot: dict, today: date) -> list[str]:
    """Actions détenues depuis au moins LAG_DAYS jours, en retard d'au moins LAG_PTS points sur SPY depuis l'achat ou sur
    3 mois. Un titre déjà signalé ne revient pas avant LAG_REPEAT_DAYS jours."""
    seen = json.loads(db.kv_get(conn, "retards_signales") or "{}")
    out = []
    for p in snapshot.get("positions", []):
        sym, values = p["symbole"], (p.get("ecart_spy_depuis_achat_pts"), p.get("ecart_spy_3_mois_pts"))
        if (p.get("detenue_depuis_jours") or 0) < config.LAG_DAYS or not tracked(sym):
            continue
        if not any(v is not None and v <= -config.LAG_PTS for v in values):
            continue
        last = seen.get(sym)
        if last and last != today.isoformat() and (today - date.fromisoformat(last)).days < config.LAG_REPEAT_DAYS:
            continue
        out.append(sym)
    return out


def record(conn, day: str, symbols: list[str]) -> None:
    """À finish, si les analystes ont tourné."""
    if symbols:
        seen = json.loads(db.kv_get(conn, "retards_signales") or "{}")
        db.kv_set(conn, "retards_signales", json.dumps({**seen, **{s: day for s in symbols}}, sort_keys=True))


def text(snapshot: dict) -> str:
    """Rubrique de contexte.md."""
    by_sym = {p["symbole"]: p for p in snapshot.get("positions", [])}
    lines = []
    for sym in snapshot.get("retards_durables") or []:
        p, parts = by_sym[sym], []
        for key, label in (("ecart_spy_depuis_achat_pts", "depuis l'achat"), ("ecart_spy_3_mois_pts", "sur 3 mois")):
            if p.get(key) is not None:
                parts.append(f"{p[key]:+.1f} pts {label}")
        lines.append(f"- **{sym}** : {' et '.join(parts)} par rapport à {config.MOVE_BENCHMARK} ; détenu depuis "
                     f"{p.get('detenue_depuis_jours')} jours, plus-value latente {p.get('pv_latente_pct') or 0:+.1f} %")
    if not lines:
        return "Aucune."
    return ("_Une question, pas un signal de vente : un titre en retard peut se reprendre, un titre en gain peut immobiliser de "
            "l'argent plus utile ailleurs. Bull : qu'est-ce qui le ferait repartir ? Bear : qu'est-ce qui le retient ? "
            "Arbitre : qu'en conclus-tu ?_\n" + "\n".join(lines))
