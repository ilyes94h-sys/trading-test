"""Stop loss et take profit, posés chez Alpaca par le script (jamais directement par l'IA).

- L'Arbitre choisit ses niveaux dans work/intents.json, rubrique "protections".
  Le script les vérifie, les enregistre, puis pose un ordre GTC chez Alpaca qui reste actif
  jour et nuit, entre les réveils : un OCO (stop + take profit) si les deux existent,
  sinon un simple stop ou un simple ordre limite.
- Stop de secours (décision d'Ilyes du 06/12/2026) : tout titre (action ou autre ETF), hors ETF larges et monétaires, a au moins
  un stop à -30 % sous son prix d'achat moyen. L'IA peut le resserrer, jamais l'élargir.
- Avant une vente décidée par l'IA, la protection du titre est retirée (sinon Alpaca bloque les
  titres), puis reposée pour ce qui reste après la vente.
- Un stop ou un take profit déclenché est noté dans la table orders, pour le carnet et les métriques.
- Fractions d'action : Alpaca n'accepte les ordres GTC que sur des actions entières. L'ordre posé couvre
  donc la partie entière. Pour le reste (fraction, ou stop impossible à poser), le script vérifie le stop
  à chaque réveil : cours dessous et marché ouvert, il vend lui-même (décision d'Ilyes du 06/12/2026).
"""
from __future__ import annotations

import re
import time
from decimal import ROUND_DOWN, ROUND_UP, Decimal

from . import alpaca, config, db, integrity, splits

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
    out = {"symbol": sym, "stop_loss": None, "take_profit": None,
           "keep": [k for k in ("stop_loss", "take_profit") if k not in item]}  # clé absente : niveau actuel conservé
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
    old = conn.execute("SELECT stop_loss, take_profit FROM protections WHERE symbol=?", (levels["symbol"],)).fetchone()
    levels = {**levels, **{k: (D(old[k]) if old and old[k] else None) for k in levels.get("keep", [])}}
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
        note = f"cours {price} déjà sous le stop {sl} : pas d'ordre stop chez Alpaca (il partirait au marché)"
        sl = None
    if tp is not None and price > 0 and tp <= price:
        tp = tp  # take profit déjà atteint : l'ordre limite vendra au prix demandé ou mieux
    return {"stop": sl, "take_profit": tp, "source_stop": ("IA" if sl and sl == ai_sl else "secours" if sl else None),
            "note": note, "stop_level": max(stops) if stops else None}


# --- Synchronisation avec Alpaca --------------------------------------------------------------
def _sell_below_stop(conn, wake_id: str, pos: dict, stop: Decimal, prot: dict | None) -> str | None:
    """Vend au réveil une position passée sous son stop (fractions surtout). Marché fermé : signalé seulement."""
    sym, price = pos["symbol"], D(pos.get("current_price"))
    try:
        is_open = bool(alpaca.get_clock().get("is_open"))
    except Exception:  # horloge injoignable : prudence, on ne vend pas
        is_open = False
    if not is_open:
        return None  # None : marché fermé ; "" : rien à vendre
    qty = D(pos.get("qty_available", pos.get("qty")))
    if prot and not prot.get("stop_price"):  # simple take profit : on le retire pour vendre tout
        _cancel(prot["alpaca_order_id"])
        conn.execute("DELETE FROM protection_orders WHERE symbol=?", (sym,))
        qty += D(prot["qty"])
    # (un stop déjà posé chez Alpaca sur les actions entières se déclenche seul : on ne vend que le reste)
    if qty <= 0:  # rien de libre : vente déjà en cours, ou tout est couvert par le stop d'Alpaca
        return ""
    limit = (price * Decimal("0.99")).quantize(CENT, ROUND_DOWN)  # 1 % sous le cours : exécution quasi certaine
    now = db.now_iso()
    cur = conn.execute(
        "INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, qty, limit_price, intended_amount, order_value, "
        "thesis, status, reason) VALUES (?,?,?,?,'sell',?,?,?,?,?,'pending',?)",
        (wake_id, now, now, sym, str(qty), str(limit), str(qty * limit), str(qty * limit),
         "Vente automatique : cours sous le stop", f"Stop {stop} franchi (cours {price}), vendu par le script"))
    row_id = cur.lastrowid
    coid = f"tt-stop-{sym}-{wake_id.replace(':', '').replace('-', '')}-{row_id}"
    conn.execute("UPDATE orders SET client_order_id=? WHERE id=?", (coid, row_id))
    conn.commit()
    try:
        res = alpaca.submit_limit_order(sym, "sell", qty, limit, coid)
    except (alpaca.AlpacaError, integrity.TamperError) as e:
        conn.execute("UPDATE orders SET status='error', reason=? WHERE id=?", (str(e)[:300], row_id))
        conn.commit()
        return f"{sym} : cours {price} sous le stop {stop}, vente automatique impossible ({str(e)[:150]})"
    except Exception as e:  # réponse perdue : retrouvée au prochain réveil par son identifiant
        conn.execute("UPDATE orders SET status='submitted', reason=? WHERE id=?",
                     (f"Réponse d'Alpaca perdue ({type(e).__name__}) : vérifié au prochain réveil", row_id))
        conn.commit()
        return f"{sym} : cours {price} sous le stop {stop}, vente de {qty} envoyée (réponse à vérifier)"
    conn.execute("UPDATE orders SET status='submitted', alpaca_order_id=? WHERE id=?", (res.get("id"), row_id))
    conn.commit()
    return f"Stop franchi : {sym} {qty} mis en vente par le script à {limit} $ (cours {price}, stop {stop})"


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
    # Protections posées par le script mais absentes de la base (annulation perdue, base restaurée) : retirées
    known = {p["alpaca_order_id"] for p in current.values()}
    for o in alpaca.get_open_orders():
        if str(o.get("client_order_id") or "").startswith("tt-prot-") and o.get("id") not in known:
            _cancel(o["id"])
            log.append(f"{o.get('symbol')} : ancienne protection du script retirée ({o.get('qty')} titres, "
                       f"stop {o.get('stop_price') or 'aucun'})")
    # niveaux de l'IA pour une position fermée : oubliés (sauf achat en attente sur ce titre)
    pending_buys = {o["symbol"] for o in alpaca.get_open_orders() if o.get("side") == "buy"}
    # achat en attente de l'accord d'Ilyes : les niveaux de l'IA serviront s'il accepte
    pending_buys |= {r["symbol"] for r in conn.execute(
        "SELECT symbol FROM orders WHERE status='pending_approval' AND side='buy'")}
    for r in conn.execute("SELECT symbol FROM protections").fetchall():
        if r["symbol"] not in positions and r["symbol"] not in pending_buys:
            conn.execute("DELETE FROM protections WHERE symbol=?", (r["symbol"],))

    # 2. Chaque position : la bonne protection, pour la bonne quantité
    try:  # une division d'action n'est pas une chute du cours
        split = splits.refresh(conn, list(positions.values()), wake_id)
        positions = {p["symbol"]: p for p in splits.corrected(conn, list(positions.values()))}
    except Exception as e:  # réponse inattendue : les stops ordinaires restent vérifiés
        split = {"a_venir": set(), "verifie": False, "journal": [f"Divisions d'actions non vérifiées ({type(e).__name__})"]}
    log += split["journal"]
    for sym, pos in positions.items():
        t = target(conn, pos)
        frac = D(pos.get("qty")) - D(pos.get("qty")).to_integral_value(ROUND_DOWN)
        prot = current.get(sym)
        if not split["verifie"] and D(pos.get("current_price")) <= D(pos.get("lastday_price")) * splits.UNCHECKED_FALL:
            log.append(f"{sym} : chute de plus de 30 % aujourd'hui et calendrier des divisions d'actions injoignable ; "
                       "stop revu au prochain réveil, pour ne pas vendre à tort")
            continue
        if t["stop_level"] and D(pos.get("current_price")) <= t["stop_level"]:
            # Cours sous le stop alors qu'aucun ordre chez Alpaca ne le couvre (fraction, ou stop non posable) :
            # le script vend lui-même, comme l'aurait fait le stop (décision d'Ilyes du 06/12/2026)
            line = _sell_below_stop(conn, wake_id, pos, t["stop_level"], prot)
            if line:
                log.append(line)
                if not conn.execute("SELECT 1 FROM protection_orders WHERE symbol=?", (sym,)).fetchone():
                    current.pop(sym, None)
                    continue
                pos = {**pos, "qty_available": "0"}  # stop d'Alpaca conservé sur les actions entières
            elif line is None:
                log.append(f"{sym} : cours {pos.get('current_price')} sous le stop {t['stop_level']} ; "
                           "marché fermé, le script vendra au prochain réveil si c'est toujours le cas")
        elif t["note"]:
            log.append(f"{sym} : {t['note']}")
        elif frac > 0 and t["stop"] and D(pos.get("current_price")) <= t["stop"] * Decimal("1.02"):
            log.append(f"{sym} : cours proche du stop {t['stop']} ; la fraction de {frac} action n'est pas couverte "
                       f"la nuit, le script la vendra au prochain réveil si le cours est passé dessous")
        if sym in split["a_venir"]:  # un ancien stop partirait à l'ouverture : reposé, corrigé, au prochain réveil
            if prot:
                _cancel(prot["alpaca_order_id"])
                conn.execute("DELETE FROM protection_orders WHERE symbol=?", (sym,))
                log.append(f"{sym} : division ou regroupement d'actions à la prochaine séance, ordre de protection retiré "
                           "jusqu'au prochain réveil")
            continue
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
            if prot:
                log.append(f"{sym} : protection retirée chez Alpaca (plus aucun stop ni take profit à poser sur ce titre)")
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


_SALE_STATE = {
    "submitted": "vente envoyée, pas encore exécutée : le titre peut encore figurer dans le tableau",
    "partially_filled": "vente exécutée en partie",
    "canceled": "vente non exécutée et annulée",
    "expired_market": "vente expirée sans être exécutée",
    "error": "vente impossible",
}


def entry_price(conn, symbol: str, before_id: int) -> Decimal | None:
    """Prix d'achat moyen du titre juste avant l'ordre `before_id`, d'après les exécutions en base."""
    qty = cost = Decimal(0)
    for r in conn.execute("SELECT wake_id, side, filled_qty, filled_avg_price FROM orders WHERE symbol=? AND id < ? ORDER BY id",
                          (symbol, before_id)):
        q, px = D(r["filled_qty"]), D(r["filled_avg_price"])
        if q <= 0 or px <= 0:
            continue
        q, px = splits.convert(conn, symbol, r["wake_id"][:10], q, px)
        if r["side"] == "buy":
            qty, cost = qty + q, cost + q * px
        elif q >= qty:
            qty = cost = Decimal(0)
        else:
            qty, cost = qty - q, cost * (qty - q) / qty
    return cost / qty if qty > 0 else None


def _result_text(entry: Decimal | None, qty: Decimal, price: Decimal, estimated: bool) -> str:
    if not entry:
        return ", gain ou perte inconnu (prix d'achat absent de l'historique)"
    gain = (price - entry) * qty
    word = ("gain" if gain >= 0 else "perte") + (" estimé" + ("" if gain >= 0 else "e") + " à ce prix" if estimated else "")
    return f", **{word} : {gain:+.2f} $ ({(price / entry - 1) * 100:+.1f} %)** par rapport au prix d'achat moyen de {entry:.2f} $"


def triggered(conn) -> list[dict]:
    """Ventes automatiques (stop ou take profit) que les agents n'ont pas encore vues, de la plus ancienne à la plus récente."""
    seen = int(db.kv_get(conn, "declenchements_vus") or 0)
    rows = conn.execute("SELECT * FROM orders WHERE id > ? AND side='sell' AND (client_order_id LIKE 'tt-stop-%' "
                        "OR client_order_id LIKE 'tt-prot-%') ORDER BY id", (seen,)).fetchall()
    out = []
    for r in rows:
        reason = str(r["reason"] or "")
        kind = "take profit atteint" if reason.startswith("Take profit") else "stop loss déclenché"
        crossed = re.match(r"Stop (\S+) franchi \(cours ([^)]+)\)", reason)
        if crossed:
            kind += f" (stop {crossed[1]} $, cours {crossed[2]} $)"
        if r["status"] == "filled":
            state = f"{r['filled_qty']} vendus à {r['filled_avg_price']} $"
            state += _result_text(entry_price(conn, r["symbol"], r["id"]), D(r["filled_qty"]), D(r["filled_avg_price"]), False)
        else:
            state = f"{r['qty']} à vendre à {r['limit_price']} $ minimum, {_SALE_STATE.get(r['status'], r['status'])}"
            if r["status"] in ("submitted", "partially_filled"):
                state += _result_text(entry_price(conn, r["symbol"], r["id"]), D(r["qty"]), D(r["limit_price"]), True)
        out.append({"id": r["id"], "symbole": r["symbol"], "texte": f"**{r['symbol']}** : {kind}, {state}"
                                            f" (réveil du {r['wake_id'][8:10]}/{r['wake_id'][5:7]})"})
    return out


def summary(conn) -> dict:
    """Protections par titre, pour le snapshot des agents : ordres posés chez Alpaca (actions entières)
    et niveaux de l'IA suivis par le script à chaque réveil (fractions). Les champs vides sont omis."""
    ensure_tables(conn)
    out = {}
    ai_levels = {r["symbol"]: r for r in conn.execute("SELECT symbol, stop_loss, take_profit FROM protections")}

    def ai(sym: str) -> dict:
        r = ai_levels.get(sym)
        return {k: v for k, v in (("stop_choisi_par_ia", r["stop_loss"] if r else None),
                                  ("take_profit_choisi_par_ia", r["take_profit"] if r else None)) if v}

    for r in conn.execute("SELECT * FROM protection_orders"):
        out[r["symbol"]] = {**ai(r["symbol"]),
                            **{k: v for k, v in (("stop_actif", r["stop_price"]), ("take_profit_actif", r["take_profit"])) if v},
                            "quantite_couverte_chez_alpaca": r["qty"],
                            "suivi": "ordre chez Alpaca pour les actions entières ; une fraction restante est vérifiée par le script chaque jour ouvré"}
    for sym, r in ai_levels.items():
        if sym in out or (r["stop_loss"] is None and r["take_profit"] is None):
            continue
        out[sym] = {**ai(sym), "suivi": "stop vérifié par le script chaque jour ouvré (fraction : pas d'ordre chez Alpaca)"
                    + (" ; take profit pour information, jamais vendu automatiquement" if r["take_profit"] else "")}
    return out
