"""Point d'entrée des scripts : python -m trading.cli <commande>

  prepare   photo figée du compte et du marché, accords en attente, contexte mémoire
  fiche     tout sur 1 à 3 titres US : cours, courbes, ratios, comptes SEC, actualités (agents, crédits comptés)
  screener  trie et filtre ~1 700 actions et ETF (agents, crédits comptés)
  news      actualités des 7 derniers jours d'1 à 3 titres, ou du marché entier (agents, crédits comptés)
  ambiance  humeur des réseaux (Reddit, X) sur 1 à 3 titres (Bull et Bear, crédits comptés)
  execute   vérifie puis exécute work/intents.json sur Alpaca papier
  finish    enregistre la décision, les résumés, archive le réveil et régénère le carnet
  releve    note les réponses Telegram (toutes les heures, par GitHub)
  metrics   métriques verrouillées sur une période (ex. --start 2026-12-01 --end 2026-12-07)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import string
import signal
import sys
import time
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from . import (alpaca, config, costs, data_sources, db, fiche, ideas, integrity, journal, lag, memory, protections, schedule, screener, splits,
               telegram, terminal_log)
from .verify import NEEDS_APPROVAL, OK, SYMBOL_RE, MarketContext, verify_order

W = config.WORK_DIR
FINAL_STATUSES = {"filled", "canceled", "expired_market", "rejected", "approval_expired", "refused", "error"}
ALPACA_STATUS = {"filled": "filled", "partially_filled": "partially_filled", "canceled": "canceled",
                 "expired": "expired_market", "rejected": "error", "done_for_day": "canceled"}


def D(x) -> Decimal:
    return Decimal(str(x)) if x not in (None, "") else Decimal("0")


def _write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _read_json(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def _watchlist_symbols(path) -> list[str] | None:
    """Symboles valides de la watchlist, ou None si le fichier est illisible (JSON cassé, mauvais format)."""
    try:
        wl = _read_json(path, {"symboles": []})
    except (ValueError, OSError):
        return None
    if not isinstance(wl, dict) or not isinstance(wl.get("symboles"), list):
        return None
    return list(dict.fromkeys(s for s in (str(x).upper().strip() for x in wl["symboles"])
                              if SYMBOL_RE.match(s)))[: config.WATCHLIST_MAX]


def _wake() -> dict:
    w = _read_json(W / "wake.json")
    if not w:
        sys.exit("Aucun réveil en cours : lance d'abord `python -m trading.cli prepare`.")
    return w


# --- Données de marché ---------------------------------------------------------------
def _long_changes(price, b: list, today: date) -> dict:
    """Variations sur 6 mois, 1 an et 5 ans : par rapport à la dernière clôture à cette date ou avant.
    None si le titre n'a pas d'historique assez long (introduction en bourse plus récente)."""
    out = {}
    for key, months in config.LONG_CHANGES:
        y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
        target = date(y, m + 1, min(today.day, 28))
        older = [x for x in b if str(x.get("t", ""))[:10] <= target.isoformat()]
        # la clôture de référence doit tomber juste avant la date visée (week-end, jour férié), pas des mois plus tôt
        ok = older and str(older[-1].get("t", ""))[:10] >= (target - timedelta(days=config.LONG_CHANGE_TOLERANCE_DAYS)).isoformat()
        ref = D(older[-1]["c"]) if ok else None
        out[key] = round(float((price - ref) / ref * 100), 1) if price and ref else None
    return out


def market_info(symbols: list[str], long: bool = False) -> dict:
    """Cours et variations courtes ; avec long=True, aussi sur 6 mois, 1 an et 5 ans (tableau de bord, watchlist)."""
    symbols = sorted({s.upper() for s in symbols})
    snaps = alpaca.get_snapshots(symbols)
    bars = alpaca.get_daily_bars(symbols, days=config.LONG_CHANGE_BARS, calendar_days=config.LONG_CHANGE_CALENDAR_DAYS) \
        if long else alpaca.get_daily_bars(symbols, days=21)
    today = date.today()
    out = {}
    for s in symbols:
        snap, all_bars = snaps.get(s) or {}, bars.get(s) or []
        b = all_bars[-21:]
        price = alpaca.last_price(snap)
        closes = [D(x["c"]) for x in b]
        prev = D((snap.get("prevDailyBar") or {}).get("c")) or (closes[-2] if len(closes) >= 2 else None)

        same_day = next((D(x["c"]) for x in reversed(b) if prev and x.get("t") and str(x["t"])[:10] ==
                         str((snap.get("prevDailyBar") or {}).get("t"))[:10]), None)
        if same_day and abs(same_day / prev - 1) > Decimal("0.15"):  # division d'action ce jour : clôture de la veille ajustée
            prev = same_day

        def chg(n):
            return round(float((price - closes[-n - 1]) / closes[-n - 1] * 100), 2) \
                if price and len(closes) > n and closes[-n - 1] else None
        vols = [D(x["v"]) for x in b[-20:]]
        daily = [abs(float(y / x - 1)) * 100 for x, y in zip(closes, closes[1:]) if x]
        out[s] = {
            "dernier": float(price) if price else None,
            "cloture_veille": float(prev) if prev else None,
            "var_jour_pct": round(float((price - prev) / prev * 100), 2) if price and prev else None,
            "var_5j_pct": chg(5), "var_20j_pct": chg(20),
            # depuis la clôture de chacune des 5 dernières séances (mouvements forts) ; absent de snapshot.json
            "var_par_seance": {str(b[-n - 1].get("t", ""))[:10]: chg(n) for n in range(1, 6) if chg(n) is not None},
            # variation quotidienne moyenne, sans le signe (stops proches) ; absent de snapshot.json
            "mouvement_quotidien_pct": round(sum(daily) / len(daily), 2) if len(daily) >= 5 else None,
            "plus_haut_20j": float(max(D(x["h"]) for x in b[-20:])) if b else None,
            "plus_bas_20j": float(min(D(x["l"]) for x in b[-20:])) if b else None,
            "volume_moyen_iex_20j": int(sum(vols) / len(vols)) if vols else None,
        }
        if long:
            # clôtures ajustées par jour (écart à SPY depuis l'achat) ; absent de snapshot.json
            out[s]["clotures"] = {str(x.get("t", ""))[:10]: float(x["c"]) for x in all_bars}
            out[s].update(_long_changes(price, all_bars, today))
    return out


def market_dashboard() -> dict:
    """Vue d'ensemble : secteurs, petites capitalisations, obligations, or, et ce qui bouge sur tout le marché."""
    out: dict = {}
    try:
        info = market_info(list(config.MARKET_DASHBOARD), long=True)
        out["secteurs_et_actifs"] = [
            {"symbole": s, "nom": n, **{k: info.get(s, {}).get(k) for k in
                                         ("dernier", "var_jour_pct", "var_5j_pct", "var_20j_pct", *(k for k, _ in config.LONG_CHANGES))}}
            for s, n in config.MARKET_DASHBOARD.items()]
    except Exception as e:
        out["secteurs_et_actifs"] = f"indisponible ({str(e)[:100]})"

    def keep(rows, key="price"):  # pas de titres à moins de 5 $ (trop spéculatifs), symboles valides seulement
        return [r for r in rows if SYMBOL_RE.match(str(r.get("symbol", ""))) and (key is None or (r.get(key) or 0) >= float(config.MIN_PRICE))]
    try:
        mv = alpaca.get_movers()
        for name, k in (("plus_fortes_hausses", "gainers"), ("plus_fortes_baisses", "losers")):
            out[name] = [{"symbole": r["symbol"], "var_jour_pct": round(r.get("percent_change") or 0, 2), "dernier": r.get("price")}
                         for r in keep(mv.get(k) or [])][: config.MOVERS_TOP]
    except Exception as e:
        out["plus_fortes_hausses"] = f"indisponible ({str(e)[:100]})"
    try:
        act = keep(alpaca.get_most_actives().get("most_actives") or [], key=None)[: config.MOVERS_TOP * 2]
        prices = market_info([r["symbol"] for r in act]) if act else {}
        out["plus_echanges"] = [{"symbole": r["symbol"], "var_jour_pct": prices.get(r["symbol"], {}).get("var_jour_pct"),
                                 "dernier": prices.get(r["symbol"], {}).get("dernier")}
                                for r in act if (prices.get(r["symbol"], {}).get("dernier") or 0) >= float(config.MIN_PRICE)][: config.MOVERS_TOP]
    except Exception as e:
        out["plus_echanges"] = f"indisponible ({str(e)[:100]})"
    return out


def _account_state() -> dict:
    acc = alpaca.get_account()
    positions = alpaca.get_positions()
    open_orders = alpaca.get_open_orders()
    open_buy = sum((D(o.get("qty")) - D(o.get("filled_qty"))) * D(o.get("limit_price"))
                   for o in open_orders if o.get("side") == "buy" and o.get("limit_price"))
    by_symbol: dict = {}
    for o in open_orders:
        if o.get("side") == "buy" and o.get("limit_price"):
            by_symbol[o["symbol"]] = by_symbol.get(o["symbol"], Decimal(0)) + \
                (D(o.get("qty")) - D(o.get("filled_qty"))) * D(o.get("limit_price"))
    return {"account": acc, "positions": positions, "open_orders": open_orders, "open_buy": open_buy,
            "open_buy_by_symbol": by_symbol}


def _context_for(symbol: str, side: str, state: dict, info: dict, conn, n_orders: int,
                 tradable: bool = True, skip_approval=False, wake_buys=Decimal(0), fractionable=False) -> MarketContext:
    pos = {p["symbol"]: p for p in state["positions"]}.get(symbol)
    peak = conn.execute("SELECT MAX(CAST(equity AS REAL)) AS m FROM wakes").fetchone()["m"]
    i = info.get(symbol, {})
    return MarketContext(
        live_price=D(i["dernier"]) if i.get("dernier") else None,
        equity=D(state["account"]["equity"]),
        cash=D(state["account"]["cash"]),
        open_buy_value=state["open_buy"],
        # les titres bloqués par notre propre stop / take profit restent vendables (protection retirée avant)
        held_qty=(D(pos.get("qty_available", pos.get("qty"))) + protections.reserved_qty(conn, symbol)) if pos else Decimal(0),
        # la ligne compte aussi les achats déjà envoyés mais pas encore exécutés sur ce titre
        held_value=(D(pos["market_value"]) if pos else Decimal(0)) + state["open_buy_by_symbol"].get(symbol, Decimal(0)),
        # les achats en attente sur un nouveau titre comptent déjà comme une ligne
        position_count=len({p["symbol"] for p in state["positions"]} | set(state["open_buy_by_symbol"])),
        avg_iex_volume=D(i["volume_moyen_iex_20j"]) if i.get("volume_moyen_iex_20j") else None,
        tradable=tradable,
        peak_equity=D(peak) if peak else None,
        orders_already_this_wake=n_orders,
        wake_buys_value=wake_buys,
        skip_approval=skip_approval,
        fractionable=fractionable,
    )


def _tick(price):
    """Prix limite au pas d'Alpaca : 0,01 $ au-dessus de 1 $, 0,0001 $ en dessous (sinon l'ordre est refusé)."""
    try:
        p = Decimal(str(price))
        if not p.is_finite() or p <= 0:
            return price
        return p.quantize(Decimal("0.01") if p >= 1 else Decimal("0.0001"), ROUND_HALF_UP)
    except Exception:  # valeur absurde : laissée telle quelle, la vérification la refusera
        return price


def _coid(order_wake_id: str, row_id: int) -> str:
    """Identifiant client stable d'une ligne d'ordre : Alpaca refuse un 2e ordre avec le même."""
    return f"tt-{order_wake_id.replace(':', '').replace('-', '')}-{row_id}"


def _count_open_buy(state: dict, intent: dict):
    if intent["side"] == "buy":
        value = D(intent["quantity"]) * D(intent["limit_price"])
        state["open_buy"] += value
        state["open_buy_by_symbol"][intent["symbol"]] = state["open_buy_by_symbol"].get(intent["symbol"], Decimal(0)) + value


def _submit(conn, wake_id: str, row_id: int, intent: dict, state: dict) -> str:
    """wake_id : réveil où l'ordre a été proposé (pas celui où un accord le libère)."""
    coid = _coid(wake_id, row_id)
    ok, why = integrity.check()
    if not ok:  # alarme : les fichiers de règles ont changé sans ton accord, rien ne part
        conn.execute("UPDATE orders SET status='rejected', reason=?, updated_at=? WHERE id=?",
                     (("ALARME INTÉGRITÉ : " + why)[:300], db.now_iso(), row_id))
        conn.commit()
        return "rejected"
    conn.execute("UPDATE orders SET client_order_id=?, updated_at=? WHERE id=?", (coid, db.now_iso(), row_id))
    conn.commit()
    if intent["side"] == "sell":  # libère les titres tenus par le stop / take profit (reposé ensuite pour le reste)
        protections.release(conn, intent["symbol"])
    try:
        res = alpaca.submit_limit_order(intent["symbol"], intent["side"], D(intent["quantity"]),
                                        D(intent["limit_price"]), coid)
    except alpaca.AlpacaError as e:
        # déjà reçu (ex. réveil interrompu puis relancé) : on reprend l'ordre existant au lieu d'en créer un 2e
        existing = alpaca.get_order_by_client_id(coid) if "client_order_id" in str(e) else None
        if not existing:
            conn.execute("UPDATE orders SET status='error', reason=?, updated_at=? WHERE id=?", (str(e)[:300], db.now_iso(), row_id))
            conn.commit()
            return "error"
        res = existing
    except Exception as e:  # réseau : l'ordre est peut-être parti. Compté comme envoyé, vérifié au prochain réveil.
        conn.execute("UPDATE orders SET status='submitted', reason=?, updated_at=? WHERE id=?",
                     (f"Réponse d'Alpaca perdue ({type(e).__name__}) : vérifié au prochain réveil", db.now_iso(), row_id))
        conn.commit()
        _count_open_buy(state, intent)
        return "submitted"
    conn.execute("UPDATE orders SET status='submitted', alpaca_order_id=?, updated_at=? WHERE id=?",
                 (res.get("id"), db.now_iso(), row_id))
    conn.commit()
    _count_open_buy(state, intent)
    return "submitted"


def _after_sells(conn, row_ids: list[int], state: dict) -> dict:
    """Avant les achats : attend (au plus SELL_FILL_WAIT_S) que les ventes du réveil soient exécutées,
    puis relit le compte chez Alpaca pour que leur argent compte comme du cash."""
    try:
        if not alpaca.get_clock().get("is_open"):
            print("Marché fermé : les ventes partiront à l'ouverture, les achats sont vérifiés avec le cash actuel.")
            return state
    except Exception:
        return state
    ids = [r["alpaca_order_id"] for r in conn.execute(
        f"SELECT alpaca_order_id FROM orders WHERE id IN ({','.join('?' * len(row_ids))})", row_ids) if r["alpaca_order_id"]]
    start, pending = time.monotonic(), set(ids)
    while pending and time.monotonic() - start < config.SELL_FILL_WAIT_S:
        for oid in list(pending):
            try:
                if alpaca.get_order(oid).get("status") in ("filled", "canceled", "expired", "rejected", "done_for_day"):
                    pending.discard(oid)
            except Exception:
                pending.discard(oid)
        if pending:
            time.sleep(config.SELL_FILL_POLL_S)
    try:
        fresh = _account_state()
    except Exception as e:
        print(f"Compte illisible après les ventes ({type(e).__name__}) : achats vérifiés avec le cash d'avant.")
        return state
    print(f"Ventes {'exécutées' if not pending else 'pas toutes exécutées'} après {time.monotonic() - start:.0f} s : "
          f"cash relu chez Alpaca ({D(fresh['account']['cash']):.2f} $) avant de vérifier les achats.")
    return fresh


def _sync_orders(conn):
    rows = conn.execute("SELECT id, alpaca_order_id, client_order_id FROM orders WHERE status IN ('submitted','partially_filled') "
                        "AND (alpaca_order_id IS NOT NULL OR client_order_id IS NOT NULL)").fetchall()
    for r in rows:
        try:
            o = alpaca.get_order(r["alpaca_order_id"]) if r["alpaca_order_id"] \
                else alpaca.get_order_by_client_id(r["client_order_id"])
        except alpaca.AlpacaError as e:
            print(f"Suivi de l'ordre {r['id']} impossible : {e}")
            continue
        if o is None:  # réponse perdue au réveil précédent, et Alpaca ne l'a jamais reçu
            conn.execute("UPDATE orders SET status='error', reason=?, updated_at=? WHERE id=?",
                         ("Jamais reçu par Alpaca (coupure réseau à l'envoi)", db.now_iso(), r["id"]))
            continue
        st = ALPACA_STATUS.get(o.get("status"), "submitted")
        conn.execute("UPDATE orders SET status=?, alpaca_order_id=?, filled_qty=?, filled_avg_price=?, updated_at=? WHERE id=?",
                     (st, o.get("id"), o.get("filled_qty"), o.get("filled_avg_price"), db.now_iso(), r["id"]))
    conn.commit()


def _asset_flags(sym: str) -> tuple[bool, bool]:
    """(négociable, fractionnable) selon Alpaca."""
    asset = alpaca.get_asset(sym) if sym else None
    tradable = bool(asset and asset.get("tradable") and asset.get("status") == "active"
                    and asset.get("exchange") not in ("OTC", None))
    return tradable, bool(tradable and asset.get("fractionable"))


def _tradable(sym: str) -> bool:
    return _asset_flags(sym)[0]


def _process_approvals(conn, wake_id: str, state: dict, expire: bool = True, answers: dict | None = None) -> list[str]:
    """Accords en attente. expire=False (attente du soir, commande `accords`) : seuls les ordres déjà
    répondus sont traités, les autres restent en attente ; ceux du réveil en cours sont compris."""
    pending = conn.execute("SELECT * FROM orders WHERE status='pending_approval' AND wake_id " + ("<" if expire else "<=") + " ?",
                           (wake_id,)).fetchall()
    if not pending:
        return []
    ok, _why = integrity.check()
    if not ok:  # alarme : rien ne peut partir ; les accords restent en attente pour le prochain réveil sain
        return [f"Accord {p['approval_code']} ({p['side']} {p['qty']} {p['symbol']}) gardé en attente : alarme intégrité"
                for p in pending]
    answers = telegram.fetch_answers(conn) if answers is None else answers
    info = market_info([p["symbol"] for p in pending])
    log = []
    for p in pending:
        code = p["approval_code"]
        if code not in answers and not expire:
            continue  # pas encore de réponse : on attend encore
        if code not in answers:
            status, reason = "approval_expired", "Pas de réponse avant le réveil suivant"
        elif not answers[code]:
            status, reason = "refused", "Refusé par Ilyes"
        else:
            intent = {"symbol": p["symbol"], "side": p["side"], "quantity": p["qty"], "limit_price": p["limit_price"],
                      "intended_amount": p["intended_amount"], "thesis": p["thesis"]}
            tradable, fractionable = _asset_flags(p["symbol"])
            v = verify_order(intent, _context_for(p["symbol"], p["side"], state, info, conn, 0, tradable=tradable,
                                                  skip_approval=True, fractionable=fractionable))
            if v.status != OK:
                status, reason = "rejected", f"Approuvé mais refusé à la revérification : {v.reason}"
            else:
                conn.execute("UPDATE orders SET reason='Approuvé par Ilyes' WHERE id=?", (p["id"],))
                status = _submit(conn, p["wake_id"], p["id"], intent, state)
                reason = "Approuvé par Ilyes"
                if status in ("rejected", "error"):  # garder le vrai motif écrit par _submit
                    reason = conn.execute("SELECT reason FROM orders WHERE id=?", (p["id"],)).fetchone()["reason"]
        if status in ("approval_expired", "refused", "rejected"):
            conn.execute("UPDATE orders SET status=?, reason=?, updated_at=? WHERE id=?", (status, reason, db.now_iso(), p["id"]))
        log.append(f"Accord {code} ({p['side']} {p['qty']} {p['symbol']}) → {status} : {reason}")
    conn.commit()
    return log


# --- Commandes -------------------------------------------------------------------------
KEEP_ON_RESET = ("session.json", "agents.json")  # écrits par le garde-fou pour le suivi des coûts


_NAMES = {"bull-analyst": "Bull", "bear-analyst": "Bear", "arbitre": "Arbitre"}


def _holding_since(fills: list, symbols: list[str]) -> dict:
    """Date du premier achat de la ligne actuelle (la quantité détenue n'est pas retombée à zéro depuis)."""
    return {s: v[0][0] for s, v in lag.lots(fills, symbols).items()}


def _order_origin(o: dict) -> str:
    coid = str(o.get("client_order_id") or "")
    if coid.startswith("tt-prot-"):
        return "protection posée par le script (stop / take profit, actions entières)"
    if coid.startswith("tt-stop-"):
        return "vente automatique du script (cours sous le stop)"
    if coid.startswith("tt-"):
        return "ordre de l'Arbitre"
    return "inconnue (pas passé par le script)"


def _days_held(since_iso, today) -> int | None:
    n = data_sources.days_until(since_iso, today) if since_iso else None
    return -n if n is not None else None


def _stop_of(pos: dict, level: dict) -> dict:
    """Stop qui s'applique vraiment à une position (le plus haut du stop de l'IA et du stop de secours),
    calculé ici pour que les agents n'aient pas à croiser positions et protections."""
    sym = pos["symbol"]
    ai = D(level["stop_choisi_par_ia"]) if level.get("stop_choisi_par_ia") else None
    safe = protections.safety_stop(sym, D(pos.get("avg_entry_price")))
    stops = [x for x in (ai, safe) if x]
    out: dict = {}
    if stops:
        stop = max(stops)
        out["stop"] = float(stop)
        out["stop_origine"] = "IA" if stop == ai else f"secours (-{config.SAFETY_STOP_PCT:.0%} sous le prix d'achat)"
        out["stop_vs_cours"] = _vs_price(stop, pos.get("current_price"))
    else:
        out["stop"] = None
        out["stop_origine"] = "aucun (ETF large ou monétaire : pas de stop de secours)"
    if level.get("take_profit_choisi_par_ia"):
        out["take_profit"] = float(D(level["take_profit_choisi_par_ia"]))
        out["take_profit_vs_cours"] = _vs_price(level["take_profit_choisi_par_ia"], pos.get("current_price"))
    return out


def _vs_price(level, price) -> str | None:
    """Écart d'un niveau (stop, take profit) au cours actuel, calculé ici pour que les agents n'aient pas à le faire."""
    try:
        return f"{(float(level) / float(price) - 1) * 100:+.1f} % par rapport au cours ({float(price):.2f} $)"
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _paris_time(iso) -> dict:
    try:
        t = datetime.fromisoformat(str(iso))
        p = t.astimezone(memory.PARIS)
        minutes = round((t - datetime.now(timezone.utc)).total_seconds() / 60)
    except (TypeError, ValueError):
        return {}
    return {"heure_paris": p.strftime("%d/%m %H:%M"), "dans_minutes": minutes}


def cmd_prepare(_args):
    try:  # vérification d'accès AVANT de toucher à quoi que ce soit (base, work/)
        alpaca.get_account()
    except alpaca.AlpacaError as e:
        sys.exit(f"ÉCHEC prepare : Alpaca inaccessible, rien n'a été modifié. {e}")
    except OSError as e:
        sys.exit(f"ÉCHEC prepare : réseau bloqué vers Alpaca ({e}). Rien n'a été modifié.")
    kept = {n: (W / n).read_text() for n in KEEP_ON_RESET if (W / n).exists()}
    if W.exists():
        shutil.rmtree(W)
    W.mkdir(parents=True)
    for n, txt in kept.items():
        (W / n).write_text(txt)
    conn = db.connect()
    wake_id = os.environ.get("TT_WAKE_ID") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")  # TT_WAKE_ID : tests
    _sync_orders(conn)
    state = _account_state()
    clock = alpaca.get_clock()
    conn.execute("INSERT OR IGNORE INTO wakes(id, started_at) VALUES (?, ?)", (wake_id, db.now_iso()))
    approvals_log = _process_approvals(conn, wake_id, state)
    protections_log = protections.sync(conn, wake_id)
    if any("→ submitted" in x or "mis en vente" in x for x in approvals_log + protections_log):
        time.sleep(config.SELL_FILL_POLL_S)  # exécutés en quelques secondes : les agents voient le résultat, pas un ordre en cours
        _sync_orders(conn)
    state = _account_state()  # toujours relu : accords et protections ont pu ouvrir ou annuler des ordres
    acc = state["account"]
    state["positions"] = splits.corrected(conn, state["positions"])

    watch = _watchlist_symbols(config.WATCHLIST_PATH)
    if watch is None:  # fichier abîmé : le réveil continue avec les ETF de référence, et le signale
        print("ATTENTION : data/watchlist.json illisible, watchlist réduite à SPY et QQQ pour ce réveil.")
        watch = ["SPY", "QQQ"]
    _write_json(W / "watchlist_avant.json", {"symboles": watch})  # pour réparer une watchlist abîmée à finish
    held = [p["symbol"] for p in state["positions"]]
    info = market_info([config.BENCHMARK, "QQQ", *held, *watch], long=True)
    equity = D(acc["equity"])
    # Avant le départ, la valeur n'est pas retenue : la comparaison à SPY commence au premier réveil des agents
    started = date.fromisoformat(wake_id[:10]) >= config.START_DATE
    conn.execute("UPDATE wakes SET market_open=?, equity=?, cash=?, benchmark_price=? WHERE id=?",
                 (int(bool(clock.get("is_open"))), str(equity) if started else None, acc["cash"],
                  str(info.get(config.BENCHMARK, {}).get("dernier") or ""), wake_id))
    conn.commit()
    peak = conn.execute("SELECT MAX(CAST(equity AS REAL)) AS m FROM wakes").fetchone()["m"]
    since, gaps, today = {}, {}, date.fromisoformat(wake_id[:10])
    if held:
        try:
            held_lots = lag.lots(alpaca.get_fills(), held)
            since = {s: v[0][0] for s, v in held_lots.items()}
            gaps = {s: lag.gaps(info, s, v, today) for s, v in held_lots.items()}
        except Exception as e:  # information de confort : son absence ne bloque pas le réveil
            print(f"Ancienneté des positions indisponible ({type(e).__name__}).")
    fired = protections.triggered(conn)
    _write_json(W / "declenchements.json", [f["id"] for f in fired])  # retenus à finish : montrés une seule fois
    levels = protections.summary(conn)
    for sym, lv in levels.items():
        price = (info.get(sym) or {}).get("dernier")
        for key in ("stop_actif", "take_profit_actif", "stop_choisi_par_ia", "take_profit_choisi_par_ia"):
            if lv.get(key):
                lv[key + "_vs_cours"] = _vs_price(lv[key], price)

    snapshot = {
        "wake_id": wake_id,
        "horodatage_paris": datetime.now(memory.PARIS).strftime("%Y-%m-%d %H:%M"),
        "marche": {"ouvert": clock.get("is_open"), "prochaine_ouverture": clock.get("next_open"),
                   "prochaine_fermeture": clock.get("next_close"),
                   "ouverture_en_heure_de_paris": _paris_time(clock.get("next_open")),
                   "fermeture_en_heure_de_paris": _paris_time(clock.get("next_close"))},
        "compte": {"valeur_totale": float(equity), "cash": float(D(acc["cash"])),
                   "valeur_cloture_veille": float(D(acc["last_equity"])) if acc.get("last_equity") else None,
                   "ordres_achat_en_attente": float(state["open_buy"]), "plus_haut_historique": peak,
                   "ecart_au_plus_haut_pct": round((float(equity) / peak - 1) * 100, 2) if peak else None,
                   "coupe_circuit_pct": -float(config.KILL_SWITCH_DRAWDOWN_PCT * 100)},
        "positions": [{
            "symbole": p["symbol"], "quantite": float(D(p["qty"])), "prix_moyen": float(D(p["avg_entry_price"])),
            "prix_actuel": float(D(p["current_price"])), "valeur": float(D(p["market_value"])),
            "poids_pct": round(float(D(p["market_value"]) / equity * 100), 2) if equity else None,
            "pv_latente_pct": round(float(D(p["unrealized_plpc"]) * 100), 2),
            "pv_latente_dollars": round(float(D(p["market_value"]) - D(p["qty"]) * D(p["avg_entry_price"])), 2),
            "categorie": screener.category(p["symbol"]),
            "detenue_depuis": since.get(p["symbol"]),
            "detenue_depuis_jours": _days_held(since.get(p["symbol"]), today),
            **gaps.get(p["symbol"], {}),
            **_stop_of(p, levels.get(p["symbol"]) or {}),
        } for p in state["positions"]],
        "ordres_ouverts": [{"symbole": o["symbol"], "sens": o["side"], "quantite": o["qty"], "type": o.get("type"),
                            "prix_limite": o.get("limit_price"), "prix_stop": o.get("stop_price"), "statut": o["status"],
                            "origine": _order_origin(o)} for o in state["open_orders"]],
        "cours": info,
        "mouvements_signales": memory.signalled_moves(conn, today),
        "accords_traites": approvals_log,
        "ventes_automatiques": fired,
        "divisions": splits.notes(conn, state["positions"]),
        "protections": {"niveaux_par_titre": levels, "evenements": protections_log,
                        "stop_de_secours": f"-{config.SAFETY_STOP_PCT:.0%} sous le prix d'achat moyen (actions et ETF ; ETF larges et monétaires exemptés)"},
    }
    snapshot["retards_durables"] = lag.flagged(conn, snapshot, today)
    _write_json(W / "retards.json", snapshot["retards_durables"])  # retenus à finish, comme les mouvements
    wake_day = date.fromisoformat(wake_id[:10])
    agents_due, agents_why = schedule.agents_due(conn, wake_day, snapshot)
    closed = "" if clock.get("is_open") else schedule.closed_text(conn, wake_day, snapshot, not _market_closed_all_day())
    snapshot["rythme"] = f"{closed}." if closed else schedule.rhythm_text(wake_day, agents_why)
    # Sources externes (facultatives : « indisponible » si clé absente ou erreur)
    movers = memory.mover_symbols(snapshot)
    _write_json(W / "mouvements.json", movers)  # retenus à finish : un même mouvement n'est signalé qu'une fois
    snapshot["sources_externes"] = {
        "_avertissement": data_sources.UNTRUSTED_NOTE,
        "actualites_recentes": data_sources.news(sorted(set(held) | set(movers))[:20], days=7),
        "macro": data_sources.macro(),
        "resultats_14_jours": data_sources.earnings_calendar(sorted(set(held) | set(watch))),
    }
    # Annonces 8-K des positions depuis le dernier réveil complet (une semaine au premier) ; un ETF large ou monétaire n'en publie pas
    snapshot["annonces_sec"] = data_sources.official_filings(
        sorted(set(held) - config.FAST_ETFS), schedule.last_full_wake(conn) or wake_day - timedelta(days=7))
    snapshot["tableau_de_bord"] = market_dashboard()
    try:
        snapshot["courbes_positions"] = fiche.price_history(held)
    except Exception:
        snapshot["courbes_positions"] = {}
    # Le tableau de bord, les courbes et la macro sont écrits dans contexte.md : pas de copie dans snapshot.json (tokens)
    frozen = {k: v for k, v in snapshot.items() if k not in ("tableau_de_bord", "courbes_positions", "mouvements_signales", "ventes_automatiques", "rythme", "retards_durables", "annonces_sec", "divisions")}
    frozen["cours"] = {s: {k: v for k, v in c.items() if k not in ("var_par_seance", "mouvement_quotidien_pct", "clotures")} for s, c in info.items()}
    frozen["sources_externes"] = {k: v for k, v in snapshot["sources_externes"].items() if k != "macro"}
    _write_json(W / "snapshot.json", frozen)
    strategy_path = config.MEMORY_DIR / "strategie.md"
    strategy = strategy_path.read_text() if strategy_path.exists() else ""
    (W / "strategie_avant.md").write_text(strategy)  # pour repérer un changement de stratégie à finish
    budget = costs.compute_budget(conn, memory.paris_today())
    _write_json(W / "budget.json", budget)
    due = memory.due_summaries(conn)
    _write_json(W / "resumes_a_faire.json", due)
    try:  # pour l'Arbitre seul, les soirs de résumé trimestriel ou annuel ; une panne ici n'empêche pas le réveil
        ideas_table = ideas.table(conn, due, memory.paris_today())
    except Exception as e:
        ideas_table = ""
        print(f"Suivi des idées de Bull et Bear indisponible ce réveil ({type(e).__name__}).")
    if ideas_table:
        (W / "suivi_idees.md").write_text(ideas_table)
    (W / "contexte.md").write_text(memory.build_context(conn, snapshot, strategy, budget, due, bool(ideas_table)))
    for nom in ("bull", "bear"):  # chacun relit ses propres avis récents, jamais ceux de l'autre (Ilyes, 18/12/2026)
        recap = memory.own_recap(nom)
        if recap:
            (W / f"rappel_{nom}.md").write_text(recap)
        else:
            (W / f"rappel_{nom}.md").unlink(missing_ok=True)
    _write_json(W / "wake.json", {"wake_id": wake_id, "quotes": 0})
    _write_json(W / "compteurs.json", {})

    print(f"Réveil {wake_id} prêt. Marché ouvert : {clock.get('is_open')}. Portefeuille : {equity} $.")
    for line in approvals_log + protections_log:
        print(" -", line)
    ok, why = integrity.check()
    if not ok:
        db.kv_set(conn, f"alarme:{wake_id}", why)
        conn.commit()
        telegram.send(f"🚨 ALARME INTÉGRITÉ (réveil {wake_id})\n{why}\n\nAucun ordre ne partira tant que ce n'est pas réglé. "
                      "Si tu as toi-même changé les règles, mets à jour RISK_FILES_SHA256 dans l'environnement « trading ».")
        _write_json(W / "intents.json", {"orders": []})
        (W / "decision.md").write_text(f"{schedule.NO_AGENTS_PREFIX} : alarme intégrité, aucun agent lancé et aucun ordre passé. {why}")
        print(f"ALARME INTÉGRITÉ : {why}")
        print("BUDGET ATTEINT : ne lance aucun agent, passe directement à execute puis finish.")
    elif budget["mode"] == "arrêt":
        _write_json(W / "intents.json", {"orders": []})
        (W / "decision.md").write_text(f"{schedule.NO_AGENTS_PREFIX} : plafond du budget IA du mois atteint, aucun agent lancé. "
                                       "Positions conservées sans changement.")
        print("BUDGET ATTEINT : ne lance aucun agent, passe directement à execute puis finish.")
    elif closed or not agents_due:
        why = closed or f"{agents_why}. Prochain réveil des agents : {schedule.next_planned(wake_day)}"
        _write_json(W / "intents.json", {"orders": []})
        (W / "decision.md").write_text(f"{schedule.NO_AGENTS_PREFIX} : {why[0].lower() + why[1:]}.")
        print(f"AUCUN AGENT : {why[0].lower() + why[1:]}. Passe directement à execute puis finish.")
    agents_tonight = not (W / "decision.md").exists()
    if agents_tonight:
        print(agents_why + ".")
        try:  # calcul une fois par réveil ; une panne ici n'empêche pas le réveil
            print(screener.build_cache(W, memory.paris_today()))
        except Exception as e:
            print(f"Screener indisponible ce réveil ({type(e).__name__}) : les agents le recalculeront s'ils l'appellent.")
    print(f"Budget IA : mode {budget['mode']}, enveloppe {budget['enveloppe_reveil_eur']} € "
          f"({budget['depense_mois_eur']} € dépensés ce mois-ci, objectif {budget['objectif_mois_eur']} €, plafond {budget['budget_mois_eur']} €). "
          f"Recherches par analyste : {budget['recherches_par_analyste']}, lectures : {budget['lectures_par_analyste']}. "
          "Crédits du terminal : " + ", ".join(f"{_NAMES[a]} {n}" for a, n in budget["credits"].items()) + ".")
    print(f"Résumés à rédiger : {[d['period_type'] + ' ' + d['period_key'] for d in due] or 'aucun'}")
    if agents_tonight:
        from . import gemini_agent
        how = []
        for agent, nom in (("bull-analyst", "bull"), ("bear-analyst", "bear")):
            if gemini_agent.engine(agent) == "gemini":
                how.append(f"{_NAMES[agent]} → commande `python -m trading.cli analyste {nom}` (Gemini, écrit work/{nom}.md lui-même)")
            else:
                how.append(f"{_NAMES[agent]} → sous-agent `{agent}`")
        print("Analystes : " + " ; ".join(how) + ".")
    print("Fichiers : work/contexte.md, work/snapshot.json, work/resumes_a_faire.json")


def _market_closed_all_day() -> bool:
    """Aucune séance à New York aujourd'hui, ni même écourtée (jour férié ou week-end).
    Calendrier injoignable : on fait comme si la bourse était ouverte."""
    try:
        from zoneinfo import ZoneInfo
        return not alpaca.is_trading_day(datetime.now(ZoneInfo("America/New_York")).date())
    except Exception:
        return False


def cmd_news(args):
    """Actualités des 7 derniers jours, d'1 à 3 titres ou de tout le marché. Nombre d'appels compté par le garde-fou."""
    _wake()
    symbols = [s.upper() for s in args.symbols if SYMBOL_RE.match(s.upper())][:3]
    print(json.dumps(data_sources.news_search(symbols), indent=1, ensure_ascii=False))


def cmd_ambiance(args):
    """Humeur des réseaux sur 1 à 3 titres (Bull et Bear seulement, comptée par le garde-fou)."""
    _wake()
    symbols = list(dict.fromkeys(s.upper() for s in args.symbols if SYMBOL_RE.match(s.upper())))[:3]
    if not symbols:
        sys.exit("Donne 1 à 3 symboles : python -m trading.cli ambiance SYM [SYM2 SYM3]")
    print(json.dumps(data_sources.ambiance(symbols), indent=1, ensure_ascii=False))


def cmd_analyste(args):
    """Bull ou Bear sur Gemini (si choisi dans config.ANALYST_ENGINES et GEMINI_API_KEY présente)."""
    from . import gemini_agent
    w = _wake()
    agent = f"{args.nom}-analyst"
    if gemini_agent.engine(agent) != "gemini":
        sys.exit(f"{_NAMES[agent]} tourne sur Claude à ce réveil : lance le sous-agent `{agent}`.")

    def _stop(signum, _frame):  # commande coupée par l'orchestrateur : on garde le coût et le journal
        raise RuntimeError(f"commande interrompue (signal {signum})")
    signal.signal(signal.SIGTERM, _stop)
    try:
        r = gemini_agent.run(agent, w["wake_id"])
    except Exception as e:
        gemini_agent.reset_counters(agent)
        sys.exit(f"ÉCHEC Gemini pour {_NAMES[agent]} ({type(e).__name__} : {str(e)[:200]}). "
                 f"Lance à la place le sous-agent `{agent}` (Claude), puis écris sa réponse dans work/{args.nom}.md.")
    print(f"{_NAMES[agent]} (Gemini {config.GEMINI_MODEL}) : rapport écrit dans work/{args.nom}.md, "
          f"{r['outils']} outils utilisés, coût {r['cout_usd'].quantize(Decimal('0.001'))} $.")


def cmd_screener(args):
    """Trie et filtre l'univers (S&P 500/400/600 et ETF) sur les cours. Nombre d'appels compté par le garde-fou."""
    _wake()
    cache = _read_json(W / "screener.json")
    if not cache:
        try:
            print(screener.build_cache(W, memory.paris_today()))
        except Exception as e:
            sys.exit(f"Screener indisponible ({type(e).__name__} : {str(e)[:150]}).")
        cache = _read_json(W / "screener.json", {})
    print(screener.run(cache, args.criteres))


def cmd_fiche(args):
    """Tout sur 1 à 3 titres : cours, courbes, ratios, comptes SEC, actualités. Crédits comptés par le garde-fou."""
    _wake()
    symbols = list(dict.fromkeys(s.upper() for s in args.symbols if SYMBOL_RE.match(s.upper())))[:3]
    if not symbols:
        sys.exit("Symbole invalide.")
    try:
        quotes = market_info(symbols)
    except Exception as e:  # cours indisponibles : le reste de la fiche reste utile
        print(f"Cours indisponibles ({type(e).__name__}).")
        quotes = {}
    print(fiche.build(symbols, quotes))


def cmd_execute(_args):
    w = _wake()
    wake_id = w["wake_id"]
    if w.get("executed"):
        sys.exit("Les intentions de ce réveil ont déjà été exécutées.")
    try:
        raw = _read_json(W / "intents.json", {}) or {}
    except ValueError as e:
        raw = {}
        print(f"work/intents.json illisible ({e}) : aucun ordre.")
    intents = raw.get("orders", []) if isinstance(raw, dict) else []
    intents = intents if isinstance(intents, list) else []
    # Posé avant le premier envoi : si execute plante au milieu, une relance ne renverra pas les mêmes ordres.
    w["executed"] = True
    _write_json(W / "wake.json", w)
    conn = db.connect()
    state = _account_state()
    prot_items = raw.get("protections", []) if isinstance(raw, dict) else []
    prot_items = [p for p in prot_items if isinstance(p, dict) and p.get("symbol")] if isinstance(prot_items, list) else []
    # un symbole mal formé ferait refuser toute la demande de cours, donc tous les ordres : il sera rejeté seul, plus bas
    symbols = [s for i in intents + prot_items if isinstance(i, dict) and SYMBOL_RE.match(s := str(i.get("symbol", "")).upper().strip())]
    info = market_info(symbols) if symbols else {}
    results, n, wake_buys = [], 0, Decimal(0)
    # Les ventes d'abord : leur argent peut financer les achats du même réveil une fois exécutées.
    is_sell = lambda i: isinstance(i, dict) and str(i.get("side", "")).lower().strip() == "sell"
    intents = [i for i in intents if is_sell(i)] + [i for i in intents if not is_sell(i)]
    sells_sent: list[int] = []
    for intent in intents:
        if sells_sent and not is_sell(intent):
            state = _after_sells(conn, sells_sent, state)
            sells_sent = []
        if not isinstance(intent, dict):
            results.append({"symbol": "?", "side": "?", "quantity": None, "statut": "rejected",
                            "motif": "Intention mal formée", "controles_passes": []})
            print(f"Intention mal formée ignorée : {str(intent)[:80]}")
            continue
        sym = str(intent.get("symbol", "")).upper().strip()
        side = str(intent.get("side", "")).lower().strip()
        intent = {**intent, "symbol": sym, "side": side, "limit_price": _tick(intent.get("limit_price"))}
        tradable, fractionable = _asset_flags(sym)
        v = verify_order(intent, _context_for(sym, side, state, info, conn, n, tradable=tradable, wake_buys=wake_buys,
                                              fractionable=fractionable))
        now = db.now_iso()
        cur = conn.execute(
            "INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, qty, limit_price, intended_amount, "
            "order_value, thesis, status, reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (wake_id, now, now, sym or "?", side or "?", str(intent.get("quantity")), str(intent.get("limit_price")),
             str(intent.get("intended_amount")), str(v.order_value), str(intent.get("thesis", ""))[:1000],
             "rejected" if v.status not in (OK, NEEDS_APPROVAL) else "pending", v.reason))
        row_id = cur.lastrowid
        conn.commit()
        if v.status == OK:
            status = _submit(conn, wake_id, row_id, intent, state)
            n += 1
            if side == "sell" and status == "submitted":
                sells_sent.append(row_id)
            if side == "buy" and status == "submitted" and sym not in config.FAST_ETFS:  # hors cumul (16/12)
                wake_buys += v.order_value
        elif v.status == NEEDS_APPROVAL:
            if side == "buy" and sym not in config.FAST_ETFS:  # un achat en attente d'accord compte dans le cumul (19/12)
                wake_buys += v.order_value
            _count_open_buy(state, intent)  # son cash est réservé : les achats suivants ne peuvent pas le prendre (31/12)
            code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            conn.execute("UPDATE orders SET status='pending_approval', approval_code=? WHERE id=?", (code, row_id))
            conn.commit()
            sent = telegram.send(
                f"🔔 <b>Accord demandé</b> (code {code})\n\n"
                f"{'Achat' if side == 'buy' else 'Vente'} de {telegram.esc(intent.get('quantity'))} {telegram.esc(sym)} "
                f"à {telegram.esc(intent.get('limit_price'))} $, soit {telegram.money(v.order_value)} $\n\n"
                f"<b>Thèse</b>\n{telegram.esc(str(intent.get('thesis'))[:1500])}\n\n"
                f"Réponds vite et l'ordre part ce soir (jusqu'à {config.EVENING_APPROVAL_STOP_BEFORE_CLOSE_MIN} min avant "
                f"la clôture de New York, vers {_approval_deadline_paris()}). Plus tard, il part au prochain réveil. Sans réponse d'ici là, il expire.",
                approval_code=code, html=True)
            status = "pending_approval" + ("" if sent else " (Telegram non configuré)")
            n += 1
        else:
            status = "rejected"
        results.append({"symbol": sym, "side": side, "quantity": intent.get("quantity"),
                        "statut": status, "motif": v.reason, "controles_passes": v.checks})
        print(f"{side} {intent.get('quantity')} {sym} → {status} : {v.reason}")
    # Stop loss / take profit choisis par l'Arbitre : vérifiés, enregistrés, puis posés chez Alpaca
    held = {p["symbol"] for p in state["positions"]}
    bought = {str(i.get("symbol", "")).upper().strip() for i in intents if isinstance(i, dict) and str(i.get("side", "")).lower() == "buy"}
    prot_results = []
    for item in prot_items:
        sym = str(item["symbol"]).upper().strip()
        if sym not in held | bought:
            msg = f"{sym} : protection ignorée (ni détenu, ni acheté à ce réveil)"
        else:
            levels, msg = protections.validate(item, D(info.get(sym, {}).get("dernier")) or None)
            if levels:
                protections.save_levels(conn, levels, wake_id, str(item.get("raison", "")))
                row = conn.execute("SELECT stop_loss, take_profit FROM protections WHERE symbol=?", (sym,)).fetchone()
                msg = (f"{sym} : niveaux enregistrés (stop {row['stop_loss'] or 'aucun'}, "
                       f"take profit {row['take_profit'] or 'aucun'})")
        prot_results.append(msg)
        print("Protection", msg)
    for line in protections.sync(conn, wake_id):
        prot_results.append(line)
        print("Protection", line)
    if prot_results:
        results.append({"symbol": "protections", "side": "-", "quantity": None, "statut": "info",
                        "motif": " | ".join(prot_results)[:1500], "controles_passes": []})
    _write_json(W / "execution.json", results)
    if not intents:
        print("Aucune intention d'ordre : rien à exécuter.")


def cmd_empreinte(_args):
    """Empreinte actuelle des fichiers de règles, à coller dans RISK_FILES_SHA256 après un changement voulu."""
    ok, why = integrity.check()
    print(integrity.current_hash())
    print("Conforme à RISK_FILES_SHA256." if ok else f"Différent de la référence : {why}", file=sys.stderr)


def cmd_reserve(args):
    """Demande de recherches en plus : le garde-fou a déjà décidé et noté l'accord dans work/reserve.json."""
    _wake()
    last = (_read_json(W / "reserve.json", []) or [{}])[-1]
    print(f"Réserve accordée : +{last.get('accorde', args.n)} recherches ou lectures. Raison notée dans le carnet de bord.")


def cmd_accords(_args):
    """Après le réveil : attend tes réponses Telegram et envoie les ordres acceptés le soir même.

    Une passe dure au plus EVENING_APPROVAL_PASS_S (sous le délai de 10 min d'une commande de l'orchestrateur).
    Affiche « ENCORE » s'il faut relancer, « FIN » sinon. S'arrête avant la clôture de New York."""
    w = _read_json(W / "wake.json", {}) or {}
    wake_id = w.get("wake_id") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    conn = db.connect()
    ok, why = integrity.check()
    if not ok:
        print(f"Alarme intégrité : aucun ordre ce soir ({why}). FIN")
        return
    end_pass = time.monotonic() + config.EVENING_APPROVAL_PASS_S
    while True:
        pending = conn.execute("SELECT COUNT(*) FROM orders WHERE status='pending_approval'").fetchone()[0]
        if not pending:
            print("Aucun accord en attente. FIN")
            return
        clock = alpaca.get_clock()
        close = _parse_time(clock.get("next_close"))
        stop_at = close - timedelta(minutes=config.EVENING_APPROVAL_STOP_BEFORE_CLOSE_MIN) if close else None
        if not clock.get("is_open") or not stop_at or datetime.now(timezone.utc) >= stop_at:
            print(f"{pending} accord(s) sans réponse : marché fermé ou clôture proche, ils attendent le prochain réveil. FIN")
            return
        codes = {r[0] for r in conn.execute("SELECT approval_code FROM orders WHERE status='pending_approval'")}
        answers = telegram.fetch_answers(conn)  # une seule lecture : Telegram ne renvoie pas deux fois une réponse
        log = (_process_approvals(conn, wake_id, _account_state(), expire=False, answers=answers)
               if codes & set(answers) else [])
        for line in log:
            print(line)
            telegram.send(("✅ " if "→ submitted" in line else "❌ ") + line + " (ce soir)")
        if any("→ submitted" in line for line in log):  # le stop de l'Arbitre est posé ce soir, pas au réveil suivant
            time.sleep(config.SELL_FILL_POLL_S)         # l'achat s'exécute en quelques secondes
            try:
                for line in protections.sync(conn, wake_id):
                    print("Protection", line)
            except Exception as e:
                print(f"Protections non posées ce soir ({type(e).__name__}) : elles le seront au prochain réveil.")
        if time.monotonic() >= end_pass:
            left = conn.execute("SELECT COUNT(*) FROM orders WHERE status='pending_approval'").fetchone()[0]
            print(f"{left} accord(s) encore sans réponse. ENCORE" if left else "Plus aucun accord en attente. FIN")
            return
        time.sleep(config.EVENING_APPROVAL_POLL_S)


def _approval_deadline_paris() -> str:
    """Heure limite d'un accord le soir même, à Paris : 21h50 la plupart de l'année, 20h50 quand les heures d'été sont décalées."""
    from zoneinfo import ZoneInfo
    close = datetime.now(ZoneInfo("America/New_York")).replace(hour=16, minute=0)
    return f"{(close - timedelta(minutes=config.EVENING_APPROVAL_STOP_BEFORE_CLOSE_MIN)).astimezone(memory.PARIS):%Hh%M}"


def _parse_time(iso):
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def cmd_finish(_args):
    w = _wake()
    wake_id = w["wake_id"]
    conn = db.connect()
    decision = (W / "decision.md").read_text() if (W / "decision.md").exists() else ""
    if not decision.strip():
        decision = f"**Décision** : aucune (l'Arbitre n'a pas rendu de résumé, {schedule.INCOMPLETE}). Aucun nouvel ordre."
        (W / "decision.md").write_text(decision)
        print("ATTENTION : work/decision.md manquant, réveil enregistré comme incomplet.")
    conn.execute("UPDATE wakes SET decision_summary=?, bull_report=?, bear_report=?, finished_at=? WHERE id=?",
                 (decision.strip(),
                  (W / "bull.md").read_text() if (W / "bull.md").exists() else None,
                  (W / "bear.md").read_text() if (W / "bear.md").exists() else None,
                  db.now_iso(), wake_id))
    conn.commit()
    if any((W / f"{n}.md").exists() and (W / f"{n}.md").read_text().strip() for n in ("bull", "bear")):
        memory.record_signalled(conn, wake_id[:10], _read_json(W / "mouvements.json", []))
        lag.record(conn, wake_id[:10], _read_json(W / "retards.json", []))
        fired = _read_json(W / "declenchements.json", [])
        if fired:
            db.kv_set(conn, "declenchements_vus", max(fired))

    # Écarts et changements de stratégie : recopiés dans le carnet ; un changement muet est signalé
    notes = [ln.strip().lstrip("-• ").strip() for ln in decision.splitlines()
             if re.match(r"^\W*\**\s*(Écart à la stratégie|Changement de stratégie)", ln.strip().lstrip("-• "))]
    notes = [n for n in notes if len(re.sub(r"[*:\s]", "", n.split(":", 1)[-1])) > 3]
    before = (W / "strategie_avant.md").read_text() if (W / "strategie_avant.md").exists() else None
    sp = config.MEMORY_DIR / "strategie.md"
    after = sp.read_text() if sp.exists() else ""
    if before is not None and before.strip() != after.strip() and not any("Changement de stratégie" in n for n in notes):
        notes.append("**Changement de stratégie** : ⚠️ fichier de stratégie modifié sans justification de l'Arbitre.")
    if notes:
        db.kv_set(conn, f"strategie:{wake_id}", json.dumps(notes, ensure_ascii=False))

    saved = []
    for item in memory.due_summaries(conn):  # recalculé comme dans prepare : work/ n'en garde qu'une copie
        f = W / f"resume_{item['period_type']}_{item['period_key']}.json"
        if f.exists():
            try:
                r = json.loads(f.read_text())
                if not isinstance(r, dict) or not str(r.get("qualitative_summary", "")).strip():
                    raise ValueError("format inattendu")
            except ValueError as e:
                print(f"ATTENTION : {f.name} illisible ({e}) : résumé ignoré, il sera redemandé au prochain réveil.")
                continue
            memory.save_summary(conn, item, str(r.get("qualitative_summary", "")), str(r.get("lessons_learned", "")))
            saved.append(f"{item['period_type']} {item['period_key']}")

    symbols = _watchlist_symbols(config.WATCHLIST_PATH)
    if symbols is None:  # l'Arbitre a écrit un fichier illisible : on garde la watchlist du début du réveil
        symbols = (_read_json(W / "watchlist_avant.json", {}) or {}).get("symboles") or ["SPY", "QQQ"]
        print("ATTENTION : data/watchlist.json illisible, watchlist du début du réveil remise en place.")
    _write_json(config.WATCHLIST_PATH, {"symboles": symbols})

    day = wake_id[:10]
    dest = config.ARCHIVE_DIR / day[:4] / day[5:7] / wake_id.replace(":", "")
    dest.mkdir(parents=True, exist_ok=True)
    for f in W.iterdir():
        if f.is_file() and f.name not in ("wake.json", "compteurs.json", "session.json", "agents.json", "screener.json"):
            shutil.copy2(f, dest / f.name)

    try:
        prot_log = protections.sync(conn, wake_id)
    except Exception as e:  # une panne ici ne doit pas empêcher d'enregistrer le réveil
        prot_log = [f"synchronisation des protections impossible ({type(e).__name__})"]
    for line in prot_log:
        print("Protection", line)

    wake_costs = costs.collect_wake_costs(W)
    costs.record(conn, wake_id, wake_costs)
    gem_usd = sum((v["cost_usd"] for k, v in wake_costs.items() if k.endswith(costs.GEMINI_SUFFIX)), Decimal(0))
    total_usd = sum((v["cost_usd"] for k, v in wake_costs.items() if not k.endswith(costs.GEMINI_SUFFIX)), Decimal(0))
    _write_json(W / "couts.json", {k: {**v, "cost_usd": str(v["cost_usd"])} for k, v in wake_costs.items()})
    shutil.copy2(W / "couts.json", dest / "couts.json")
    usage = {} if decision.startswith(schedule.NO_AGENTS_PREFIX) else _tool_usage(W)  # jour sans agents : aucun outil
    _write_json(dest / "outils.json", usage)
    try:  # détail des commandes et de leurs résultats, pour qu'Ilyes puisse les relire (aucun token)
        log = terminal_log.build(W, wake_id)
        if log:
            (dest / "terminal.md").write_text(log)
        terminal_log.purge_old(config.ARCHIVE_DIR, memory.paris_today())
    except Exception as e:  # un journal illisible ne doit pas empêcher d'enregistrer le réveil
        print(f"ATTENTION : journal des outils non écrit ({type(e).__name__}).")
    usage_line = "Outils : " + " · ".join(
        f"{_NAMES[a]} " + ", ".join(f"{v} {k}" for k, v in row.items()) for a, row in usage.items())
    proj = costs.projection_eur(conn, memory.paris_today())
    cost_line = (f"Coût IA simulé : {costs.eur(total_usd)} € ce réveil · {proj['depense']} € ce mois-ci, "
                 f"projection {proj['projection']} € (objectif {proj['objectif']} €, plafond {proj['budget']} €)")
    if not wake_costs:
        cost_line += " (transcriptions introuvables : coût non mesuré)"
    gem_line = (f"Gemini (facture Google réelle, hors budget) : {costs.eur(gem_usd)} € ce réveil · "
                f"{proj['gemini_mois']} € ce mois-ci") if gem_usd or proj["gemini_mois"] else ""
    if gem_line:
        cost_line += "\n" + gem_line

    grants = _read_json(W / "reserve.json", [])
    if grants:
        db.kv_set(conn, f"reserve:{wake_id}", json.dumps(grants, ensure_ascii=False))
        conn.commit()
    journal.write_carnet(conn)
    snap = _read_json(W / "snapshot.json", {})
    tg_cost = (f"{costs.eur(total_usd)} € ce réveil · {proj['depense']} € ce mois\n"
               f"📈 Projection {proj['projection']} € (objectif {proj['objectif']} €, plafond {proj['budget']} €)")
    if not wake_costs:
        tg_cost += " (coût non mesuré)"
    if gem_line:
        tg_cost += f"\n🔷 Gemini (hors budget) : {costs.eur(gem_usd)} € ce réveil · {proj['gemini_mois']} € ce mois"
    # ce qui s'est passé pendant prepare (stop vendu, accord traité) : sinon Ilyes ne le verrait que dans le carnet
    events = (snap.get("protections") or {}).get("evenements") or []
    for message in telegram.wake_summary(snap, wake_id, _read_json(W / "execution.json", []), list(dict.fromkeys(events + prot_log)),
                                         decision, tg_cost, usage, snap.get("accords_traites") or []):
        telegram.send(message, html=True)
    print(cost_line)
    print(usage_line)
    if grants:
        print("Réserve utilisée : " + " ; ".join(f"{g['agent']} +{g['accorde']} ({g['raison']})" for g in grants))
    print(f"Réveil {wake_id} terminé. Résumés enregistrés : {saved or 'aucun'}. Archive : {dest.relative_to(config.ROOT)}")


def _tool_usage(work_dir) -> dict[str, dict[str, str]]:
    """Outils utilisés par agent pendant le réveil (compteurs du hook) face au budget.

    {"bull-analyst": {"recherches": "3/10", "pages lues": "2/5", "crédits": "9/24", "fiche": "5", "screener": "3", ...}}"""
    counters = _read_json(work_dir / "compteurs.json", {})
    budget = _read_json(work_dir / "budget.json", {})
    gem = _read_json(work_dir / "gemini_couts.json", {})  # analystes passés par Gemini (quota de recherches à part)
    out: dict[str, dict[str, str]] = {}
    for agent in ("bull-analyst", "bear-analyst", "arbitre"):
        row = {}
        if agent != "arbitre":
            quota = budget.get("recherches_gemini" if agent in gem else "recherches_par_analyste", 0)
            row["recherches"] = f"{counters.get(f'{agent}:WebSearch', 0)}/{quota}"
            row["pages lues"] = f"{counters.get(f'{agent}:WebFetch', 0)}/{budget.get('lectures_par_analyste', 0)}"
        row["crédits"] = f"{counters.get(f'{agent}:credits', 0)}/{(budget.get('credits') or {}).get(agent, 0)}"
        for kind in ("fiche", "screener", "news", "ambiance"):
            if counters.get(f"{agent}:{kind}"):
                row[kind] = str(counters[f"{agent}:{kind}"])
        bonus = counters.get(f"{agent}:bonus_utilise", 0)
        if bonus:
            row["réserve"] = str(bonus)
        out[agent] = row
    return out


def cmd_releve(_args):
    """Relève horaire des réponses Telegram (vérification GitHub releve-telegram.yml, jamais un agent)."""
    telegram.releve()


def cmd_metrics(args):
    conn = db.connect()
    print(json.dumps(memory.compute_metrics(conn, date.fromisoformat(args.start), date.fromisoformat(args.end)),
                     indent=2, ensure_ascii=False))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m trading.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare").set_defaults(func=cmd_prepare)
    fi = sub.add_parser("fiche")
    fi.add_argument("symbols", nargs="+")
    fi.set_defaults(func=cmd_fiche)
    nw = sub.add_parser("news")
    nw.add_argument("symbols", nargs="*")
    nw.set_defaults(func=cmd_news)
    an = sub.add_parser("analyste")
    an.add_argument("nom", choices=["bull", "bear"])
    an.set_defaults(func=cmd_analyste)
    am = sub.add_parser("ambiance")
    am.add_argument("symbols", nargs="+")
    am.set_defaults(func=cmd_ambiance)
    sc = sub.add_parser("screener")
    sc.add_argument("criteres", nargs="*")
    sc.set_defaults(func=cmd_screener)
    sub.add_parser("empreinte").set_defaults(func=cmd_empreinte)
    rs = sub.add_parser("reserve")
    rs.add_argument("n", type=int)
    rs.add_argument("raison", nargs="+")
    rs.set_defaults(func=cmd_reserve)
    sub.add_parser("execute").set_defaults(func=cmd_execute)
    sub.add_parser("releve").set_defaults(func=cmd_releve)
    sub.add_parser("finish").set_defaults(func=cmd_finish)
    sub.add_parser("accords").set_defaults(func=cmd_accords)
    m = sub.add_parser("metrics")
    m.add_argument("--start", required=True)
    m.add_argument("--end", required=True)
    m.set_defaults(func=cmd_metrics)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
