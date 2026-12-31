"""Divisions et regroupements d'actions (demande d'Ilyes du 31/12/2026).

Le jour d'une division 10 pour 1, le cours est divisé par 10 : un stop fixé avant serait franchi à tort. Un compte papier
d'Alpaca n'ajoute pas les titres (confirmé par leur équipe), et son prix d'achat reste l'ancien. Le script lit donc le
calendrier officiel et corrige lui-même : prix d'achat moyen, stop et take profit suivent la division. La veille, l'ordre
posé chez Alpaca est retiré, sinon il partirait à l'ouverture. Si un jour Alpaca ajoute les titres, c'est reconnu.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal

from . import alpaca, lag

CENT = Decimal("0.01")
LOOK_BACK_DAYS, LOOK_AHEAD_DAYS = 30, 10
UNCHECKED_FALL = Decimal("0.70")  # calendrier injoignable : une chute de 30 % ou plus en un jour n'est pas vendue ce soir


def D(x) -> Decimal:
    return Decimal(str(x)) if x not in (None, "") else Decimal("0")


def ensure_table(conn) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS splits (   -- ratio : nouveaux titres pour un ancien (10 pour une division par 10)
        symbol TEXT, ex_date TEXT, ratio TEXT, applied INTEGER,   -- applied : 1 si Alpaca a ajusté la position, NULL avant la date
        entry_price TEXT, missing_qty TEXT, PRIMARY KEY (symbol, ex_date))""")


def _next_session(clock: dict, today: date) -> str:
    """Jour de la prochaine ouverture : une division datée d'avant est déjà dans les cours."""
    try:
        return date.fromisoformat(str(clock.get("next_open"))[:10]).isoformat()
    except ValueError:
        d = today + timedelta(days=1)
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d.isoformat()


def label(ratio: Decimal) -> str:
    n = lambda x: f"{x.quantize(CENT).normalize():f}"
    return f"division {n(ratio)} pour 1" if ratio > 1 else f"regroupement 1 pour {n(1 / ratio)}"


def refresh(conn, positions: list[dict], wake_id: str) -> dict:
    """Met la table à jour pour les titres détenus et corrige une fois les niveaux de l'IA.
    Renvoie {"a_venir": titres dont la division tombe à la prochaine séance, "verifie": calendrier lu, "journal": lignes}."""
    ensure_table(conn)
    held, log, checked = {p["symbol"]: p for p in positions}, [], True
    if not held:
        return {"a_venir": set(), "verifie": True, "journal": log}
    today = date.fromisoformat(wake_id[:10])
    try:
        nxt = _next_session(alpaca.get_clock() or {}, today)
    except Exception:
        nxt = _next_session({}, today)
    try:
        rows = alpaca.get_splits(sorted(held), today - timedelta(days=LOOK_BACK_DAYS), today + timedelta(days=LOOK_AHEAD_DAYS))
        conn.execute("DELETE FROM splits WHERE applied IS NULL")  # une date peut être reportée : seules les nouvelles comptent
        for r in rows:
            if r["symbol"] in held and D(r["old_rate"]) > 0 and D(r["new_rate"]) > 0 and r["new_rate"] != r["old_rate"]:
                conn.execute("INSERT OR IGNORE INTO splits(symbol, ex_date, ratio) VALUES (?,?,?)",
                             (r["symbol"], str(r["ex_date"])[:10], str(D(r["new_rate"]) / D(r["old_rate"]))))
    except Exception as e:  # visible dans le bilan : sans calendrier, la correction ne se fait pas
        checked = False
        code = re.search(r"HTTP \d+", str(e))
        log.append(f"Calendrier des divisions d'actions illisible ({code[0] if code else type(e).__name__}) : "
                   "par prudence, une chute de plus de 30 % en un jour n'est pas vendue ce soir")
    todo = [dict(r) for r in conn.execute("SELECT * FROM splits ORDER BY ex_date") if r["symbol"] in held]
    past = [r for r in todo if r["ex_date"] < nxt]
    if past:
        try:
            fills = alpaca.get_fills()
        except Exception:
            return {"a_venir": {r["symbol"] for r in todo if r["ex_date"] == nxt}, "verifie": False, "journal": log}
        for sym in sorted({r["symbol"] for r in past}):
            log += _settle(conn, held[sym], [r for r in past if r["symbol"] == sym], fills, wake_id)
    conn.commit()
    return {"a_venir": {r["symbol"] for r in todo if r["ex_date"] == nxt}, "verifie": checked, "journal": log}


def _settle(conn, pos: dict, rows: list[dict], fills: list, wake_id: str) -> list[str]:
    sym, log = pos["symbol"], []

    def factor(day: str) -> Decimal:  # nouveaux titres pour un titre acheté ce jour-là
        out = Decimal(1)
        for r in rows:
            if day < r["ex_date"]:
                out *= D(r["ratio"])
        return out
    raw = lag.lots(fills, [sym]).get(sym) or []
    rows = [r for r in rows if any(day < r["ex_date"] for day, _, _ in raw)]
    if not rows:  # titre acheté (ou racheté) après la division : rien à corriger
        conn.execute("UPDATE splits SET entry_price='' WHERE symbol=? AND applied IS NOT NULL", (sym,))
        return log
    adjusted = lag.lots([{**f, "qty": str(D(f.get("qty")) * factor(str(f.get("transaction_time") or "")[:10]))}
                         for f in fills if f.get("symbol") == sym], [sym]).get(sym) or []
    qty, before, after = D(pos.get("qty")), sum(q for _, q, _ in raw), sum(q for _, q, _ in adjusted)
    applied = bool(adjusted) and abs(qty - after) < abs(qty - before)
    entry = "" if applied else str(sum(cost / factor(day) for day, _, cost in raw) / before)
    missing = Decimal(0) if applied else sum(q * factor(day) for day, q, _ in raw) - before
    for r in rows:
        if r["applied"] is None:
            log.append(f"{sym} : {label(D(r['ratio']))} le {r['ex_date'][8:10]}/{r['ex_date'][5:7]}, stop et take profit corrigés"
                       + ("" if applied else ". Le compte papier n'ajuste pas le nombre de titres : la valeur affichée du "
                                             "portefeuille est faussée, ce n'est ni un gain ni une perte"))
        level = conn.execute("SELECT * FROM protections WHERE symbol=? AND substr(wake_id, 1, 10) < ?", (sym, r["ex_date"])).fetchone()
        if level:  # niveaux choisis avant la division : convertis une seule fois
            new = [str((D(level[k]) / D(r["ratio"])).quantize(CENT)) if level[k] else None for k in ("stop_loss", "take_profit")]
            later = [x["ex_date"] for x in rows if x["ex_date"] > r["ex_date"]]
            conn.execute("UPDATE protections SET stop_loss=?, take_profit=?, wake_id=? WHERE symbol=?",
                         (*new, r["ex_date"] if later else max(wake_id, r["ex_date"]), sym))
        conn.execute("UPDATE splits SET applied=?, entry_price=?, missing_qty=? WHERE symbol=? AND ex_date=?",
                     (int(applied), entry, str(missing), sym, r["ex_date"]))
    return log


def _current(conn) -> dict[str, dict]:
    """Dernière division non ajustée par Alpaca, par titre."""
    ensure_table(conn)
    rows = conn.execute("SELECT * FROM splits WHERE applied = 0 ORDER BY ex_date")
    return {r["symbol"]: dict(r) for r in rows}


def corrected(conn, positions: list[dict]) -> list[dict]:
    """Positions avec un prix d'achat moyen et une plus-value comparables au cours d'aujourd'hui."""
    out, rows = [], _current(conn)
    for p in positions:
        r = rows.get(p["symbol"])
        if r and D(r["entry_price"]) > 0:
            entry = D(r["entry_price"])
            p = {**p, "avg_entry_price": str(entry), "unrealized_plpc": str(D(p.get("current_price")) / entry - 1)}
        out.append(p)
    return out


def notes(conn, positions: list[dict]) -> list[str]:
    """Lignes de contexte.md, tant que le titre est détenu."""
    rows, out = _current(conn), []
    for p in positions:
        r = rows.get(p["symbol"])
        if not r or D(r["entry_price"]) <= 0:
            continue
        gap = D(r["missing_qty"]) * D(p.get("current_price"))
        out.append(f"- **{p['symbol']}** : {label(D(r['ratio']))} le {r['ex_date'][8:10]}/{r['ex_date'][5:7]}. Le compte papier n'ajuste pas "
                   f"le nombre de titres : la valeur de la ligne, le total du portefeuille et sa comparaison à SPY sont {'trop bas' if gap > 0 else 'trop hauts'} "
                   f"d'environ {abs(gap):.0f} $. Le prix d'achat, la plus-value en % et le stop sont déjà corrigés. "
                   "Ce n'est ni une perte ni un gain, ni une raison de vendre.")
    return out


def convert(conn, symbol: str, day: str, qty: Decimal, price: Decimal) -> tuple[Decimal, Decimal]:
    """Quantité et prix d'un ordre passé ce jour-là, dans les unités d'aujourd'hui."""
    ensure_table(conn)
    for r in conn.execute("SELECT * FROM splits WHERE symbol=? AND applied IS NOT NULL AND ex_date > ?", (symbol, day)):
        price /= D(r["ratio"])
        if r["applied"]:
            qty *= D(r["ratio"])
    return qty, price
