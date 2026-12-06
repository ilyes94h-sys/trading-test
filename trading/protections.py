"""Stop loss et take profit, posés chez Alpaca par le script (jamais directement par l'IA).

- L'Arbitre choisit ses niveaux dans work/intents.json, rubrique "protections".
  Le script les vérifie, les enregistre, puis pose un ordre GTC chez Alpaca qui reste actif
  jour et nuit, entre les réveils : un OCO (stop + take profit) si les deux existent,
  sinon un simple stop ou un simple ordre limite.
- Stop de secours (décision d'Ilyes du 06/12/2026) : toute action, hors ETF larges, a au moins
  un stop à -30 % sous son prix d'achat moyen. L'IA peut le resserrer, jamais l'élargir.
- Avant une vente décidée par l'IA, la protection du titre est retirée (sinon Alpaca bloque les
  titres), puis reposée pour ce qui reste après la vente.
- Un stop ou un take profit déclenché est noté dans la table orders, pour le carnet et les métriques.
- Fractions d'action : Alpaca n'accepte les ordres GTC que sur des actions entières. La protection couvre
  donc la partie entière ; la fraction restante est signalée à l'Arbitre quand le cours approche du stop.
"""
from __future__ import annotations

import time
from decimal import ROUND_DOWN, ROUND_UP, Decimal

from . import alpaca, config, db, integrity

CENT = Decimal("0.01")


def D(x) -> Decimal:
    return Decimal(str(x)) if x not in (None, "") else Decimal("0")


def ensure_tables(conn) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS protections (      -- niveaux choisis par l'Arbitre
        symbol TEXT PRIMARY KEY, stop_loss TEXT, take_profit TEXT, wake_id TEXT, reason TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS protection_orders (  -- ordre GTC actuellement posé chez Alpaca
        symbol TEXT PRIMARY KEY, alpaca_order_id TEXT, client_order_id TEXT, qty TEXT,
        stop_price TEXT, take_profit TEXT, created_at TEXT);
    """)


# --- Niveaux demandés par l'Arbitre ------------------------------------------------------
def validate(item: dict, live_price: Decimal | None) -> tuple[dict | None, str]:
    """Vérifie un niveau demandé. Renvoie (niveaux propres, motif)."""
    sym = str(item.get("symbol", "")).upper().strip()
    if not live_price or live_price <= 0:
        return None, f"{sym} : pas de cours fiable, protection ignorée"
    out = {"symbol": sym, "stop_loss": None, "take_profit": None}
    for key in ("stop_loss", "take_profit"):
        v = item.get(key)
        if v in (None, "", 0):
            continue
        try:
            out[key] = D(v).quantize(CENT)
        except Exception:
            return None, f"{sym} : {key} invalide ({v!r})"
    sl, tp = out["stop_loss"], out["take_profit"]
    if sl is not None and not (live_price * Decimal("0.5") <= sl <= live_price * Decimal("0.99")):
        return None, f"{sym} : stop {sl} refusé (doit être entre -50 % et -1 % du cours {live_price})"
    if tp is not None and not (live_price * Decimal("1.01") <= tp <= live_price * 3):
        return None, f"{sym} : take profit {tp} refusé (doit être entre +1 % et x3 du cours {live_price})"
    return out, "OK"


def save_levels(conn, levels: dict, wake_id: str, reason: str) -> None:
    ensure_tables(conn)
    conn.execute("INSERT INTO protections(symbol, stop_loss, take_profit, wake_id, reason, updated_at) VALUES (?,?,?,?,?,?) "
                 "ON CONFLICT(symbol) DO UPDATE SET stop_loss=excluded.stop_loss, take_profit=excluded.take_profit, "
                 "wake_id=excluded.wake_id, reason=excluded.reason, updated_at=excluded.updated_at",
                 (levels["symbol"], str(levels["stop_loss"]) if levels["stop_loss"] else None,
                  str(levels["take_profit"]) if levels["take_profit"] else None, wake_id, (reason or "")[:300], db.now_iso()))
    conn.commit()


# --- Calcul de la protection effective -----------------------------------------------------
def safety_stop(symbol: str, avg_entry: Decimal) -> Decimal | None:
    if config.SAFETY_STOP_PCT <= 0 or symbol in config.SAFETY_STOP_EXEMPT or avg_entry <= 0:
        return None
    return (avg_entry * (1 - config.SAFETY_STOP_PCT)).quantize(CENT, ROUND_UP)


def target(conn, pos: dict) -> dict:
    """Stop et take profit à poser pour une position : le plus haut des deux stops (IA, secours)."""
    sym = pos["symbol"]
    row = conn.execute("SELECT * FROM protections WHERE symbol=?", (sym,)).fetchone()
    ai_sl = D(row["stop_loss"]) if row and row["stop_loss"] else None
    tp = D(row["take_profit"]) if row and row["take_profit"] else None
    safe = safety_stop(sym, D(pos.get("avg_entry_price")))
    stops = [s for s in (ai_sl, safe) if s]
    sl = max(stops) if stops else None
    price = D(pos.get("current_price"))
    note = ""
    if sl is not None and price > 0 and sl >= price:  # déjà sous le stop : un ordre stop partirait au marché
        note = f"cours {price} déjà sous le stop {sl} : stop non posé, à trancher par l'Arbitre"
        sl = None
    if tp is not None and price > 0 and tp <= price:
        tp = tp  # take profit déjà atteint : l'ordre limite vendra au prix demandé ou mieux
    return {"stop": sl, "take_profit": tp, "source_stop": ("IA" if sl and sl == ai_sl else "secours" if sl else None),
            "note": note}


# --- Synchronisation avec Alpaca --------------------------------------------------------------
def _open_ids() -> set:
    return {o.get("id") for o in alpaca.get_open_orders()}


def _record_trigger(conn, wake_id: str, prot: dict) -> str | None:
    """Ordre de protection disparu des ordres ouverts : déclenché, annulé ou expiré ? On le note."""
    try:
        o = alpaca.get_order(prot["alpaca_order_id"], nested=True)
    except alpaca.AlpacaError:
        return None
    filled = None
    if o.get("status") == "filled":
        filled, kind = o, ("Take profit atteint" if o.get("type") == "limit" else "Stop loss déclenché")
    for leg in o.get("legs") or []:
        if leg.get("status") == "filled":
            filled, kind = leg, "Stop loss déclenché"
    if not filled:
        return None
    if conn.execute("SELECT 1 FROM orders WHERE client_order_id=?", (prot["client_order_id"],)).fetchone():
        return None
    now = db.now_iso()
    qty, px = filled.get("filled_qty"), filled.get("filled_avg_price")
    conn.execute(
        "INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, qty, limit_price, intended_amount, order_value, "
        "thesis, status, reason, client_order_id, alpaca_order_id, filled_qty, filled_avg_price) VALUES "
        "(?,?,?,?,'sell',?,?,?,?,?,'filled',?,?,?,?,?)",
        (wake_id, now, now, prot["symbol"], qty, px, str(D(qty) * D(px)), str(D(qty) * D(px)),
         "Protection automatique posée par le script", kind, prot["client_order_id"], filled.get("id"), qty, px))
    return f"{kind} : {prot['symbol']} {qty} vendus à {px} $"


def _cancel(order_id: str) -> None:
    try:
        alpaca.cancel_order(order_id)
    except alpaca.AlpacaError as e:
        if "HTTP 404" not in str(e) and "HTTP 422" not in str(e):
            raise
    for _ in range(10):  # Alpaca annule en quelques centaines de ms : on attend que les titres soient libérés
        try:
            if alpaca.get_order(order_id).get("status") in ("canceled", "filled", "expired", "rejected"):
                return
        except alpaca.AlpacaError:
            return
        time.sleep(0.5)


def release(conn, symbol: str) -> None:
    """Retire la protection d'un titre avant une vente décidée par l'Arbitre (reposée ensuite par sync)."""
    ensure_tables(conn)
    row = conn.execute("SELECT * FROM protection_orders WHERE symbol=?", (symbol,)).fetchone()
    if row:
        _cancel(row["alpaca_order_id"])
        conn.execute("DELETE FROM protection_orders WHERE symbol=?", (symbol,))
        conn.commit()


def reserved_qty(conn, symbol: str) -> Decimal:
    """Titres bloqués chez Alpaca par notre propre protection (à rendre disponibles pour une vente)."""
    ensure_tables(conn)
    row = conn.execute("SELECT qty FROM protection_orders WHERE symbol=?", (symbol,)).fetchone()
    return D(row["qty"]) if row else Decimal(0)


def sync(conn, wake_id: str) -> list[str]:
    """Met les ordres de protection d'Alpaca en accord avec les positions et les niveaux voulus."""
    ensure_tables(conn)
    ok, _why = integrity.check()
    if not ok:  # alarme : on ne touche à aucun ordre
        return []
    log: list[str] = []
    positions = {p["symbol"]: p for p in alpaca.get_positions()}
    open_ids = _open_ids()
    current = {r["symbol"]: dict(r) for r in conn.execute("SELECT * FROM protection_orders")}

    # 1. Protections disparues : déclenchées, ou position fermée
    for sym, prot in list(current.items()):
        if prot["alpaca_order_id"] not in open_ids:
            line = _record_trigger(conn, wake_id, prot)
            if line:
                log.append(line)
            conn.execute("DELETE FROM protection_orders WHERE symbol=?", (sym,))
            del current[sym]
        elif sym not in positions:
            _cancel(prot["alpaca_order_id"])
            conn.execute("DELETE FROM protection_orders WHERE symbol=?", (sym,))
            del current[sym]
    # niveaux de l'IA pour une position fermée : oubliés (sauf achat en attente sur ce titre)
    pending_buys = {o["symbol"] for o in alpaca.get_open_orders() if o.get("side") == "buy"}
    for r in conn.execute("SELECT symbol FROM protections").fetchall():
        if r["symbol"] not in positions and r["symbol"] not in pending_buys:
            conn.execute("DELETE FROM protections WHERE symbol=?", (r["symbol"],))

    # 2. Chaque position : la bonne protection, pour la bonne quantité
    for sym, pos in positions.items():
        t = target(conn, pos)
        if t["note"]:
            log.append(f"{sym} : {t['note']}")
        frac = D(pos.get("qty")) - D(pos.get("qty")).to_integral_value(ROUND_DOWN)
        if frac > 0 and t["stop"] and D(pos.get("current_price")) <= t["stop"] * Decimal("1.02"):
            # Alpaca ne garde pas de stop la nuit sur une fraction : elle est surveillée à chaque réveil
            log.append(f"{sym} : fraction de {frac} action non couverte par le stop, cours proche ou sous le stop : à vendre par l'Arbitre")
        prot = current.get(sym)
        free = D(pos.get("qty_available", pos.get("qty"))) + (D(prot["qty"]) if prot else 0)
        qty = free.to_integral_value(ROUND_DOWN)
        want = (str(qty), str(t["stop"]) if t["stop"] else None, str(t["take_profit"]) if t["take_profit"] else None)
        have = (prot["qty"], prot["stop_price"], prot["take_profit"]) if prot else None
        if have == want:
            continue
        if prot:
            _cancel(prot["alpaca_order_id"])
            conn.execute("DELETE FROM protection_orders WHERE symbol=?", (sym,))
        if qty <= 0 or not (t["stop"] or t["take_profit"]):
            continue
        coid = f"tt-prot-{sym}-{wake_id.replace(':', '').replace('-', '')}-{int(time.time() * 1000) % 100000}"
        try:
            res = alpaca.submit_protection(sym, qty, t["stop"], t["take_profit"], coid)
        except (alpaca.AlpacaError, integrity.TamperError) as e:
            log.append(f"{sym} : protection impossible ({str(e)[:150]})")
            continue
        conn.execute("INSERT OR REPLACE INTO protection_orders VALUES (?,?,?,?,?,?,?)",
                     (sym, res.get("id"), coid, *want, db.now_iso()))
        parts = ([f"stop {t['stop']} ({t['source_stop']})"] if t["stop"] else []) + \
                ([f"take profit {t['take_profit']}"] if t["take_profit"] else [])
        log.append(f"{sym} : protection posée sur {qty} titres, " + " / ".join(parts))
    conn.commit()
    return log


def summary(conn) -> dict:
    """Protections actives par titre, pour le snapshot des agents."""
    ensure_tables(conn)
    out = {}
    for r in conn.execute("SELECT * FROM protection_orders"):
        ai = conn.execute("SELECT stop_loss, take_profit FROM protections WHERE symbol=?", (r["symbol"],)).fetchone()
        out[r["symbol"]] = {"stop_actif": r["stop_price"], "take_profit_actif": r["take_profit"], "quantite": r["qty"],
                            "stop_choisi_par_ia": ai["stop_loss"] if ai else None}
    return out
