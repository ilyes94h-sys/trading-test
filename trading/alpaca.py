"""Client minimal Alpaca (papier) en bibliothèque standard : aucune dépendance à installer.

Les clés viennent soit des variables d'environnement APCA_API_KEY_ID / APCA_API_SECRET_KEY,
soit d'un « network secret » de l'environnement cloud Claude, qui ajoute les en-têtes
lui-même (les clés n'apparaissent alors jamais dans la session).
"""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from . import config, integrity


class AlpacaError(RuntimeError):
    pass


READ_RETRY_WAITS_S = (2, 5)  # lecture seulement : un incident d'une seconde ne doit pas coûter le réveil de la semaine
RETRY_HTTP = (429, 500, 502, 503, 504)


def _headers() -> dict:
    h = {"Accept": "application/json", "Content-Type": "application/json"}
    # tolère les espaces et guillemets collés par erreur dans les variables d'environnement
    key, secret = ((os.environ.get(n) or "").strip().strip('"\'').strip() for n in ("APCA_API_KEY_ID", "APCA_API_SECRET_KEY"))
    if key and secret:
        h["APCA-API-KEY-ID"] = key
        h["APCA-API-SECRET-KEY"] = secret
    return h


def _request(method: str, url: str, params: dict | None = None, body: dict | None = None):
    if "paper-api" not in url and "data.alpaca" not in url:
        raise AlpacaError("Seuls les serveurs papier et données d'Alpaca sont autorisés")
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=_headers())
    waits = list(READ_RETRY_WAITS_S) if method == "GET" else []  # un ordre n'est jamais renvoyé : il pourrait partir deux fois
    while True:
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if not waits or e.code not in RETRY_HTTP:
                raise _http_error(method, url, e) from e
        except (OSError, http.client.HTTPException):  # coupure réseau, délai dépassé, réponse tronquée
            if not waits:
                raise
        time.sleep(waits.pop(0))


def _http_error(method: str, url: str, e: urllib.error.HTTPError) -> AlpacaError:
    hint = ""
    if e.code in (401, 403) and "paper-api" in url:
        hint = (" | Clés refusées : vérifie APCA_API_KEY_ID et APCA_API_SECRET_KEY dans l'environnement cloud. "
                "Elles doivent venir du compte Paper (pas du compte réel), sans espace ni guillemet."
                + ("" if os.environ.get("APCA_API_KEY_ID") else " La variable APCA_API_KEY_ID est absente de cette session."))
    return AlpacaError(f"{method} {url} -> HTTP {e.code}: {e.read()[:300]!r}{hint}")


def trading(method, path, **kw):
    return _request(method, config.ALPACA_TRADING_URL + path, **kw)


def data(path, **kw):
    return _request("GET", config.ALPACA_DATA_URL + path, **kw)


# --- Compte --------------------------------------------------------------------
def get_account() -> dict:
    return trading("GET", "/v2/account")


def get_positions() -> list:
    return trading("GET", "/v2/positions")


def get_clock() -> dict:
    return trading("GET", "/v2/clock")


def is_trading_day(day) -> bool:
    """Vrai si la bourse de New York a une séance ce jour-là (même écourtée)."""
    cal = trading("GET", "/v2/calendar", params={"start": day.isoformat(), "end": day.isoformat()}) or []
    return any(str(c.get("date")) == day.isoformat() for c in cal)


def get_fills() -> list:
    """Toutes les exécutions du compte (achats, ventes, stops déclenchés), de la plus ancienne à la plus récente."""
    out, token = [], None
    for _ in range(50):  # 5 000 exécutions au plus : largement assez pour un compte de test
        params = {"direction": "asc", "page_size": 100}
        if token:
            params["page_token"] = token
        page = trading("GET", "/v2/account/activities/FILL", params=params) or []
        out += page
        if len(page) < 100:
            break
        token = page[-1].get("id")
    return out


def get_open_orders() -> list:
    return trading("GET", "/v2/orders", params={"status": "open", "limit": 100})


def get_order(order_id: str, nested: bool = False) -> dict:
    return trading("GET", f"/v2/orders/{order_id}", params={"nested": "true"} if nested else None)


def cancel_order(order_id: str) -> None:
    trading("DELETE", f"/v2/orders/{order_id}")


def submit_protection(symbol: str, qty: Decimal, stop: Decimal | None, take_profit: Decimal | None,
                      client_order_id: str) -> dict:
    """Ordre de vente GTC qui protège une position : OCO (take profit + stop), stop seul ou limite seule."""
    integrity.assert_ok()
    body = {"symbol": symbol, "qty": str(qty), "side": "sell", "time_in_force": "gtc", "client_order_id": client_order_id}
    if stop and take_profit:
        body.update({"type": "limit", "order_class": "oco", "take_profit": {"limit_price": str(take_profit)},
                     "stop_loss": {"stop_price": str(stop)}})
    elif stop:
        body.update({"type": "stop", "stop_price": str(stop)})
    elif take_profit:
        body.update({"type": "limit", "limit_price": str(take_profit)})
    else:
        raise ValueError("protection sans niveau")
    return trading("POST", "/v2/orders", body=body)


def get_order_by_client_id(client_order_id: str) -> dict | None:
    """Retrouve un ordre par notre identifiant (None si Alpaca ne l'a jamais reçu)."""
    try:
        return trading("GET", "/v2/orders:by_client_order_id", params={"client_order_id": client_order_id})
    except AlpacaError as e:
        if "HTTP 404" in str(e):
            return None
        raise


def get_asset(symbol: str) -> dict | None:
    try:
        return trading("GET", f"/v2/assets/{urllib.parse.quote(symbol)}")
    except AlpacaError:
        return None


def submit_limit_order(symbol: str, side: str, qty: Decimal, limit_price: Decimal, client_order_id: str) -> dict:
    integrity.assert_ok()  # dernier verrou : aucun ordre si les fichiers de règles ont changé sans Ilyes
    return trading("POST", "/v2/orders", body={
        "symbol": symbol,
        "qty": str(qty),
        "side": side,
        "type": "limit",
        "time_in_force": "day",
        "limit_price": str(limit_price),
        "client_order_id": client_order_id,
    })


# --- Données de marché -----------------------------------------------------------
def get_snapshots(symbols: list[str]) -> dict:
    if not symbols:
        return {}
    return data("/v2/stocks/snapshots", params={"symbols": ",".join(symbols), "feed": config.ALPACA_FEED}) or {}


def get_daily_bars(symbols: list[str], days: int = 30, calendar_days: int | None = None) -> dict:
    if not symbols:
        return {}
    start = (datetime.now(timezone.utc) - timedelta(days=calendar_days or days * 2)).strftime("%Y-%m-%d")
    out: dict = {}
    token = None
    while True:
        res = data("/v2/stocks/bars", params={
            "symbols": ",".join(symbols), "timeframe": "1Day", "start": start,
            "limit": 10000, "feed": config.ALPACA_FEED, "adjustment": "all", "page_token": token,
        }) or {}
        for sym, bars in (res.get("bars") or {}).items():
            out.setdefault(sym, []).extend(bars)
        token = res.get("next_page_token")
        if not token:
            return {s: b[-days:] for s, b in out.items()}


def get_splits(symbols: list[str], start, end) -> list[dict]:
    """Divisions et regroupements annoncés pour ces titres : symbol, old_rate, new_rate, ex_date."""
    out, token = [], None
    while symbols:
        res = data("/v1/corporate-actions", params={
            "symbols": ",".join(symbols), "types": "forward_split,reverse_split", "start": start.isoformat(),
            "end": end.isoformat(), "limit": 1000, "page_token": token}) or {}
        found = res.get("corporate_actions") or {}
        out += (found.get("forward_splits") or []) + (found.get("reverse_splits") or [])
        token = res.get("next_page_token")
        if not token:
            break
    return out


def get_movers(top: int = 50) -> dict:
    """Plus fortes hausses et baisses du jour sur tout le marché US (screener Alpaca)."""
    return data("/v1beta1/screener/stocks/movers", params={"top": top}) or {}


def get_most_actives(top: int = 50) -> dict:
    return data("/v1beta1/screener/stocks/most-actives", params={"by": "volume", "top": top}) or {}


def last_price(snap: dict) -> Decimal | None:
    """Dernier prix connu : dernier échange, sinon clôture du jour, sinon de la veille."""
    for path in (("latestTrade", "p"), ("dailyBar", "c"), ("prevDailyBar", "c")):
        node = snap.get(path[0]) or {}
        if node.get(path[1]):
            return Decimal(str(node[path[1]]))
    return None
