import unittest
from decimal import Decimal as D

from trading.verify import NEEDS_APPROVAL, OK, REJECTED, MarketContext, verify_order


def ctx(**kw):
    base = dict(live_price=D("100"), equity=D("100000"), cash=D("50000"), avg_iex_volume=D("100000"),
                peak_equity=D("100000"))
    base.update(kw)
    return MarketContext(**base)


def buy(qty=40, price="100.20", amount=None, **kw):
    amount = amount if amount is not None else str(D(str(qty)) * D(price))
    return {"symbol": "MSFT", "side": "buy", "quantity": qty, "limit_price": price,
            "intended_amount": amount, "thesis": "test", **kw}


class TestVerify(unittest.TestCase):
    def test_small_buy_ok(self):
        v = verify_order(buy(), ctx())
        self.assertEqual(v.status, OK, v.reason)
        self.assertEqual(v.order_value, D("4008.00"))

    def test_amount_mismatch_rejected(self):
        v = verify_order(buy(amount="5000"), ctx())
        self.assertEqual(v.status, REJECTED)
        self.assertIn("Écart", v.reason)

    def test_tolerance_half_percent(self):
        self.assertEqual(verify_order(buy(amount="4020"), ctx()).status, OK)       # 0,3 %
        self.assertEqual(verify_order(buy(amount="4040"), ctx()).status, REJECTED)  # 0,8 %

    def test_price_far_from_market(self):
        v = verify_order(buy(price="104"), ctx())
        self.assertEqual(v.status, REJECTED)
        self.assertIn("éloigné", v.reason)

    def test_zero_values_do_not_crash(self):
        self.assertEqual(verify_order(buy(amount="0"), ctx()).status, REJECTED)
        self.assertEqual(verify_order(buy(price="0", amount="1"), ctx()).status, REJECTED)
        self.assertEqual(verify_order(buy(), ctx(live_price=D("0"))).status, REJECTED)
        self.assertEqual(verify_order(buy(), ctx(live_price=None)).status, REJECTED)
        self.assertEqual(verify_order(buy(), ctx(equity=D("0"))).status, REJECTED)

    def test_garbage_inputs(self):
        for bad in ({"quantity": "abc"}, {"quantity": 1.5}, {"quantity": -3}, {"limit_price": "NaN"},
                    {"symbol": "msft; rm"}, {"side": "short"}, {"thesis": ""}, {"quantity": None}):
            intent = {**buy(), **bad}
            self.assertEqual(verify_order(intent, ctx()).status, REJECTED, bad)

    def test_fractional_shares_on_small_account(self):
        small = dict(equity=D("3000"), cash=D("3000"), peak_equity=D("3000"))
        spy = {**buy(qty="0.2", price="730"), "symbol": "SPY"}               # 146 $ = 4,9 %
        self.assertEqual(verify_order(spy, ctx(live_price=D("729"), fractionable=True, **small)).status, OK)
        self.assertIn("fraction", verify_order(spy, ctx(live_price=D("729"), **small)).reason)  # titre non fractionnable
        five = {**buy(qty="0.12345", price="100")}
        self.assertIn("décimales", verify_order(five, ctx(fractionable=True, **small)).reason)
        tiny = buy(qty="0.005", price="100")                                 # 0,50 $
        self.assertIn("minimum", verify_order(tiny, ctx(fractionable=True, **small)).reason)
        sell = {**buy(qty="0.5", price="99.8"), "side": "sell"}
        self.assertEqual(verify_order(sell, ctx(held_qty=D("0.5"), fractionable=True, **small)).status, OK)

    def test_big_buy_needs_approval(self):
        self.assertEqual(verify_order(buy(qty=80, price="100.10"), ctx()).status, OK)  # 8 008 $ = 8 % < 10 %
        v = verify_order(buy(qty=110, price="100.10"), ctx())  # 11 011 $ = 11 % > 10 %
        self.assertEqual(v.status, NEEDS_APPROVAL)
        self.assertEqual(verify_order(buy(qty=110, price="100.10"), ctx(skip_approval=True)).status, OK)

    def test_wake_cumulative_buys_need_approval(self):
        self.assertEqual(verify_order(buy(), ctx(wake_buys_value=D("20000"))).status, OK)        # 24 %
        self.assertEqual(verify_order(buy(), ctx(wake_buys_value=D("21500"))).status, NEEDS_APPROVAL)  # 25,5 %
        sell = {**buy(qty=10, price="99.80"), "side": "sell"}
        self.assertEqual(verify_order(sell, ctx(held_qty=D("10"), wake_buys_value=D("50000"))).status, OK)

    def test_trade_cap(self):
        v = verify_order(buy(qty=160, price="100"), ctx(cash=D("100000")))  # 16 %
        self.assertEqual(v.status, REJECTED)

    def test_cash_counts_reserve_and_open_orders(self):
        # 10 000 cash - 5 000 réserve - 2 000 ordres en attente = 3 000 disponibles
        v = verify_order(buy(), ctx(cash=D("10000"), open_buy_value=D("2000")))
        self.assertEqual(v.status, REJECTED)
        self.assertIn("Cash", v.reason)

    def test_position_cap(self):
        v = verify_order(buy(), ctx(held_qty=D("120"), held_value=D("12000")))
        self.assertEqual(v.status, REJECTED)
        self.assertIn("dépasserait", v.reason)

    def test_broad_and_money_market_etf_buy_up_to_25_percent_without_approval(self):
        for sym in ("SPY", "SGOV"):
            etf = {**buy(), "symbol": sym, "quantity": "240", "intended_amount": "24048"}     # 24 %
            self.assertEqual(verify_order(etf, ctx()).status, OK, sym)
            etf = {**buy(), "symbol": sym, "quantity": "260", "intended_amount": "26052"}     # 26 %
            self.assertEqual(verify_order(etf, ctx()).status, REJECTED, sym)               # plafond par ordre
            etf = {**buy(), "symbol": sym, "quantity": "120", "intended_amount": "12024"}     # 12 % après 15 % ce réveil
            self.assertEqual(verify_order(etf, ctx(wake_buys_value=D("15000"))).status, OK, sym)  # hors cumul (16/12)
        stock = {**buy(), "symbol": "MSFT", "quantity": "120", "intended_amount": "12024"}   # action à 12 %
        self.assertEqual(verify_order(stock, ctx()).status, NEEDS_APPROVAL)

    def test_broad_and_money_market_etf_line_cap_is_75_percent(self):
        for sym in ("SPY", "SGOV", "BIL", "SHV"):
            etf = {**buy(), "symbol": sym}                            # 4 008 $ de plus
            self.assertEqual(verify_order(etf, ctx(held_value=D("70000"))).status, OK, sym)        # 74 %
            self.assertEqual(verify_order(etf, ctx(held_value=D("71500"))).status, REJECTED, sym)  # 75,5 %
        self.assertEqual(verify_order({**buy(), "symbol": "TLT"}, ctx(held_value=D("12000"))).status, REJECTED)  # autre ETF : 15 %
        self.assertEqual(verify_order(buy(), ctx(held_value=D("12000"))).status, REJECTED)  # action : 15 %

    def test_qqq_follows_stock_rules_since_17_12(self):
        qqq = {**buy(), "symbol": "QQQ", "quantity": "120", "intended_amount": "12024"}      # 12 %
        self.assertEqual(verify_order(qqq, ctx()).status, NEEDS_APPROVAL)                  # accord au-delà de 10 %
        qqq = {**buy(), "symbol": "QQQ", "quantity": "160", "intended_amount": "16032"}      # 16 %
        self.assertEqual(verify_order(qqq, ctx()).status, REJECTED)                        # plafond 15 % par ligne
        qqq = {**buy(), "symbol": "QQQ"}                                                    # 4 % après 22 % ce réveil
        self.assertEqual(verify_order(qqq, ctx(wake_buys_value=D("22000"))).status, NEEDS_APPROVAL)  # compté dans le cumul

    def test_stock_line_cap_is_the_only_size_cap(self):
        stock = {**buy(), "quantity": "150", "intended_amount": "15030"}                     # 15,03 % sans rien détenu
        self.assertEqual(verify_order(stock, ctx()).status, REJECTED)
        stock = {**buy(), "quantity": "140", "intended_amount": "14028"}                     # 14 %
        self.assertEqual(verify_order(stock, ctx()).status, NEEDS_APPROVAL)

    def test_max_positions(self):
        self.assertEqual(verify_order(buy(), ctx(position_count=15)).status, REJECTED)
        self.assertEqual(verify_order(buy(), ctx(position_count=15, held_qty=D("1"), held_value=D("100"))).status, OK)

    def test_kill_switch_blocks_buys_not_sells(self):
        self.assertEqual(verify_order(buy(qty=10), ctx(equity=D("82000"), peak_equity=D("100000"))).status, OK)  # -18 % : passe
        c = ctx(equity=D("79000"), peak_equity=D("100000"), held_qty=D("50"), held_value=D("5000"))     # -21 % : bloqué
        self.assertEqual(verify_order(buy(qty=10), c).status, REJECTED)
        sell = {**buy(qty=10, price="99.80"), "side": "sell"}
        self.assertEqual(verify_order(sell, c).status, OK)

    def test_liquidity(self):
        self.assertEqual(verify_order(buy(), ctx(avg_iex_volume=D("1000"))).status, REJECTED)
        self.assertEqual(verify_order(buy(), ctx(avg_iex_volume=None)).status, REJECTED)
        self.assertEqual(verify_order(buy(qty=1, price="4.01"), ctx(live_price=D("4"))).status, REJECTED)

    def test_no_short_selling(self):
        sell = {**buy(qty=10, price="99.80"), "side": "sell"}
        self.assertEqual(verify_order(sell, ctx(held_qty=D("5"))).status, REJECTED)
        self.assertEqual(verify_order(sell, ctx(held_qty=D("10"))).status, OK)

    def test_big_sell_needs_no_approval(self):
        sell = {**buy(qty=100, price="99.80"), "side": "sell"}
        self.assertEqual(verify_order(sell, ctx(held_qty=D("100"), held_value=D("10000"))).status, OK)

    def test_not_tradable(self):
        self.assertEqual(verify_order(buy(), ctx(tradable=False)).status, REJECTED)

    def test_max_orders_per_wake(self):
        self.assertEqual(verify_order(buy(), ctx(orders_already_this_wake=5)).status, REJECTED)


if __name__ == "__main__":
    unittest.main()
