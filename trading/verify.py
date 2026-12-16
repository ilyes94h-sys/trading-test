"""Vérification indépendante de chaque intention d'ordre, en Decimal.

Fonction pure : elle ne parle ni à Alpaca ni à la base. Tout le contexte lui est fourni,
ce qui la rend facile à tester (voir tests/test_verify.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from . import config

SYMBOL_RE = re.compile(r"^[A-Z]{1,5}([.][A-Z])?$")

OK = "ok"
REJECTED = "rejected"
NEEDS_APPROVAL = "needs_approval"


@dataclass
class MarketContext:
    """Ce que le script sait du marché et du compte au moment de vérifier."""
    live_price: Decimal | None
    equity: Decimal
    cash: Decimal                      # cash du compte (jamais le « buying power » à levier)
    open_buy_value: Decimal = Decimal("0")   # ordres d'achat déjà en attente
    held_qty: Decimal = Decimal("0")
    held_value: Decimal = Decimal("0")
    position_count: int = 0             # lignes détenues + titres avec un achat en attente
    avg_iex_volume: Decimal | None = None    # volume quotidien moyen (flux IEX)
    tradable: bool = True
    peak_equity: Decimal | None = None
    orders_already_this_wake: int = 0
    wake_buys_value: Decimal = Decimal("0")  # achats déjà envoyés pendant ce réveil
    skip_approval: bool = False        # True quand tu as déjà approuvé l'ordre
    fractionable: bool = False         # Alpaca accepte les fractions d'action pour ce titre


@dataclass
class Verdict:
    status: str
    reason: str
    order_value: Decimal = Decimal("0")
    checks: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == OK


def _dec(value, name: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{name} manquant")
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{name} invalide : {value!r}")
    if not d.is_finite():
        raise ValueError(f"{name} invalide : {value!r}")
    return d


def verify_order(intent: dict, ctx: MarketContext) -> Verdict:
    checks: list[str] = []

    def reject(msg: str, value: Decimal = Decimal("0")) -> Verdict:
        return Verdict(REJECTED, msg, value, checks)

    # 0. Forme de l'intention
    symbol = str(intent.get("symbol", "")).upper().strip()
    side = str(intent.get("side", "")).lower().strip()
    if not SYMBOL_RE.match(symbol):
        return reject(f"Symbole invalide : {symbol!r}")
    if side not in ("buy", "sell"):
        return reject(f"Sens invalide : {side!r} (attendu buy ou sell)")
    try:
        qty = _dec(intent.get("quantity"), "quantity")
        limit_price = _dec(intent.get("limit_price"), "limit_price")
        intended = _dec(intent.get("intended_amount"), "intended_amount")
    except ValueError as e:
        return reject(str(e))
    if qty <= 0:
        return reject(f"Quantité invalide : {qty} (strictement positive attendue)")
    if qty != qty.to_integral_value():  # fraction d'action : titre fractionnable, 4 décimales au plus
        if -qty.normalize().as_tuple().exponent > config.MAX_QTY_DECIMALS:
            return reject(f"Quantité {qty} : {config.MAX_QTY_DECIMALS} décimales au plus")
        if not ctx.fractionable:
            return reject(f"{symbol} ne s'achète pas en fraction chez Alpaca : quantité entière attendue")
    if limit_price <= 0 or intended <= 0:
        return reject("Prix limite et montant noté doivent être strictement positifs")
    if not str(intent.get("thesis", "")).strip():
        return reject("Thèse manquante : chaque ordre doit être justifié")
    checks.append("forme")

    if not ctx.tradable:
        return reject(f"{symbol} n'est pas négociable chez Alpaca")
    if ctx.live_price is None or ctx.live_price <= 0:
        return reject(f"Pas de prix de marché fiable pour {symbol}")
    if ctx.equity <= 0:
        return reject("Valeur du portefeuille nulle ou négative : tout est bloqué")

    # 1. Recalcul indépendant du montant
    order_value = qty * limit_price
    if order_value < config.MIN_ORDER_VALUE:
        return reject(f"Ordre de {order_value:.2f} $ : minimum {config.MIN_ORDER_VALUE} $", order_value)
    if abs(order_value - intended) / intended > config.TOLERANCE_PCT:
        return reject(f"Écart entre montant noté ({intended}) et quantité x prix limite ({order_value})", order_value)
    checks.append("montant")

    # 2. Prix limite cohérent avec le marché
    deviation = abs(limit_price - ctx.live_price) / ctx.live_price
    if deviation > config.MAX_PRICE_DEVIATION_PCT:
        return reject(f"Prix limite ({limit_price}) trop éloigné du marché ({ctx.live_price}) : {deviation:.2%}", order_value)
    checks.append("prix")

    if ctx.orders_already_this_wake >= config.MAX_ORDERS_PER_WAKE:
        return reject(f"Plus de {config.MAX_ORDERS_PER_WAKE} ordres dans ce réveil", order_value)

    if side == "sell":
        # 3a. Pas de vente à découvert
        if qty > ctx.held_qty:
            return reject(f"Vente de {qty} titres mais seulement {ctx.held_qty} détenus (pas de vente à découvert)", order_value)
        checks.append("détention")
        needs = config.APPROVAL_FOR_SELLS
    else:
        # 3b. Achats : coupe-circuit, cash, plafonds, liquidité
        if ctx.peak_equity and ctx.peak_equity > 0:
            dd = (ctx.peak_equity - ctx.equity) / ctx.peak_equity
            if dd > config.KILL_SWITCH_DRAWDOWN_PCT:
                return reject(f"Coupe-circuit : baisse de {dd:.2%} depuis le plus haut, achats bloqués", order_value)
        checks.append("coupe-circuit")

        available = ctx.cash - ctx.open_buy_value - ctx.equity * config.CASH_RESERVE_PCT
        if order_value > available:
            return reject(f"Cash disponible insuffisant ({max(available, Decimal(0)):.2f} après réserve et ordres en attente)", order_value)
        checks.append("cash")

        trade_cap = config.FAST_ETF_MAX_TRADE_PCT if symbol in config.FAST_ETFS else config.MAX_TRADE_PCT
        if order_value > ctx.equity * trade_cap:
            return reject(f"Montant ({order_value}) au-dessus du plafond par ordre ({trade_cap:.0%} du portefeuille)", order_value)
        line_cap = (config.BROAD_ETF_MAX_POSITION_PCT if symbol in config.BROAD_ETFS
                    else config.MONEY_MARKET_MAX_POSITION_PCT if symbol in config.MONEY_MARKET_ETFS
                    else config.MAX_POSITION_PCT)
        if (ctx.held_value + order_value) > ctx.equity * line_cap:
            return reject(f"La ligne {symbol} dépasserait {line_cap:.0%} du portefeuille", order_value)
        if ctx.held_value == 0 and ctx.position_count >= config.MAX_POSITIONS:
            return reject(f"Déjà {ctx.position_count} lignes (max {config.MAX_POSITIONS})", order_value)
        checks.append("plafonds")

        if ctx.live_price < config.MIN_PRICE:
            return reject(f"Prix sous {config.MIN_PRICE} $ : titre trop spéculatif", order_value)
        if not ctx.avg_iex_volume or ctx.avg_iex_volume <= 0:
            return reject("Volume inconnu : liquidité non vérifiable", order_value)
        if ctx.avg_iex_volume * ctx.live_price < config.MIN_AVG_DOLLAR_VOLUME_IEX:
            return reject("Titre pas assez liquide", order_value)
        if qty > ctx.avg_iex_volume * config.MAX_QTY_PCT_OF_IEX_VOLUME:
            return reject("Ordre trop gros par rapport au volume échangé", order_value)
        checks.append("liquidité")
        needs = True

    # 4. Gros ordre, ou trop d'achats cumulés dans le réveil : ton accord est demandé
    if needs and not ctx.skip_approval:
        threshold = (config.FAST_ETF_APPROVAL_THRESHOLD_PCT if side == "buy" and symbol in config.FAST_ETFS
                     else config.APPROVAL_THRESHOLD_PCT)
        if order_value > ctx.equity * threshold:
            return Verdict(NEEDS_APPROVAL, f"Ordre de {order_value:.2f} $ > {threshold:.0%} du portefeuille : accord requis", order_value, checks)
        # Les ETF larges et monétaires ne comptent pas dans le cumul du réveil (Ilyes, 16/12/2026)
        if side == "buy" and symbol not in config.FAST_ETFS \
                and ctx.wake_buys_value + order_value > ctx.equity * config.WAKE_BUYS_APPROVAL_PCT:
            return Verdict(NEEDS_APPROVAL, f"Achats cumulés du réveil > {config.WAKE_BUYS_APPROVAL_PCT:.0%} du portefeuille : accord requis", order_value, checks)

    return Verdict(OK, "OK", order_value, checks)
