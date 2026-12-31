"""Stop loss / take profit posés chez Alpaca par le script, et stop de secours à -30 %."""
import os
import unittest
from decimal import Decimal
from unittest import mock

from trading import alpaca, config, db, integrity, protections


WAKE = "2026-12-07T20:13Z"


class Broker:
    def __init__(self):
        self.positions = {}
        self.orders = {}
        self.n = 0

    def pos(self, sym, qty, avg, price):
        self.positions[sym] = {"symbol": sym, "qty": str(qty), "qty_available": str(qty),
                               "avg_entry_price": str(avg), "current_price": str(price)}

    def get_positions(self):
        held = {}
        for o in self.orders.values():
            if o["status"] == "new":
                held[o["symbol"]] = held.get(o["symbol"], 0) + int(o["qty"])
        return [{**p, "qty_available": str(Decimal(p["qty"]) - held.get(s, 0))} for s, p in self.positions.items()]

    def get_open_orders(self):
        return [o for o in self.orders.values() if o["status"] == "new"]

    def submit_protection(self, symbol, qty, stop, tp, coid):
        held = sum(int(o["qty"]) for o in self.get_open_orders() if o["symbol"] == symbol)
        if held + int(qty) > Decimal(self.positions[symbol]["qty"]):
            raise alpaca.AlpacaError("HTTP 403: insufficient qty available for order")
        self.n += 1
        o = {"id": f"p{self.n}", "symbol": symbol, "side": "sell", "qty": str(qty), "status": "new",
             "type": "limit" if tp else "stop", "stop": stop, "tp": tp, "legs": [], "client_order_id": coid}
        self.orders[o["id"]] = o
        return o

    def cancel_order(self, oid):
        self.orders[oid]["status"] = "canceled"

    def get_order(self, oid, nested=False):
        return self.orders[oid]

    def submit_limit_order(self, symbol, side, qty, limit_price, coid):
        self.n += 1
        o = {"id": f"s{self.n}", "symbol": symbol, "side": side, "qty": str(qty), "limit": limit_price, "status": "sold"}
        self.orders[o["id"]] = o
        return o


class TestProtections(unittest.TestCase):
    def setUp(self):
        self.b = b = Broker()
        for p in (mock.patch.object(alpaca, "get_positions", b.get_positions),
                  mock.patch.object(alpaca, "get_open_orders", b.get_open_orders),
                  mock.patch.object(alpaca, "submit_protection", b.submit_protection),
                  mock.patch.object(alpaca, "cancel_order", b.cancel_order),
                  mock.patch.object(alpaca, "get_order", b.get_order),
                  mock.patch.object(alpaca, "get_splits", lambda *a: []),
                  mock.patch.object(alpaca, "submit_limit_order", b.submit_limit_order),
                  mock.patch.object(alpaca, "get_clock", lambda: {"is_open": self.market_open}),
                  mock.patch.dict(os.environ, {"RISK_FILES_SHA256": integrity.current_hash()})):
            p.start()
            self.addCleanup(p.stop)
        self.conn = db.connect(":memory:")
        self.market_open = False

    def sold(self):
        return [o for o in self.b.orders.values() if o["status"] == "sold"]

    def active(self):
        return {o["symbol"]: o for o in self.b.get_open_orders()}

    def test_safety_stop_on_stocks_not_broad_etfs(self):
        self.assertEqual(config.SAFETY_STOP_PCT, Decimal("0.30"))
        self.b.pos("MSFT", 10, 400, 410)
        self.b.pos("SPY", 6, 729.67, 730)
        log = protections.sync(self.conn, "2026-12-07T20:13Z")
        self.assertEqual(self.active()["MSFT"]["stop"], Decimal("280.00"))   # 400 x 0,7
        self.assertNotIn("SPY", self.active())                                # ETF large : exempté
        self.assertIn("secours", log[0])
        self.assertEqual(protections.sync(self.conn, "2026-12-07T20:13Z"), [])  # rien à changer : pas de churn

    def test_newly_exempted_symbol_loses_its_stop(self):
        """SGOV a reçu un stop de secours le 10/12, puis est devenu exempté (ETF monétaire) : le stop est retiré et dit."""
        self.b.pos("SGOV", 2, 100.51, 100.5)
        with mock.patch.object(config, "SAFETY_STOP_EXEMPT", frozenset()):
            protections.sync(self.conn, "w1")
        self.assertIn("SGOV", self.active())
        log = protections.sync(self.conn, "w2")
        self.assertNotIn("SGOV", self.active())
        self.assertTrue(any("SGOV : protection retirée" in line for line in log), log)

    def test_orphan_script_protection_is_cancelled(self):
        """Ordre de protection du script ouvert chez Alpaca mais absent de la base : retiré."""
        self.b.pos("SGOV", 2, 100.51, 100.5)
        self.b.orders["x1"] = {"id": "x1", "symbol": "SGOV", "side": "sell", "qty": "2", "status": "new", "type": "stop",
                               "stop_price": "70.36", "legs": [], "client_order_id": "tt-prot-SGOV-20261210T2013Z-11677"}
        self.b.orders["u1"] = {"id": "u1", "symbol": "SGOV", "side": "sell", "qty": "1", "status": "new", "type": "limit",
                               "legs": [], "client_order_id": "manuel-ilyes"}          # pas du script : on n'y touche pas
        log = protections.sync(self.conn, WAKE)
        self.assertEqual(self.b.orders["x1"]["status"], "canceled")
        self.assertEqual(self.b.orders["u1"]["status"], "new")
        self.assertTrue(any("ancienne protection du script retirée" in line for line in log), log)

    def test_ai_levels_tighten_but_never_loosen(self):
        self.b.pos("MSFT", 10, 400, 410)
        lv, _ = protections.validate({"symbol": "MSFT", "stop_loss": 380, "take_profit": 480}, Decimal(410))
        protections.save_levels(self.conn, lv, WAKE, "raison")
        protections.sync(self.conn, WAKE)
        o = self.active()["MSFT"]
        self.assertEqual((o["stop"], o["tp"], o["qty"]), (Decimal("380.00"), Decimal("480.00"), "10"))
        lv, _ = protections.validate({"symbol": "MSFT", "stop_loss": 210}, Decimal(410))  # plus large que le secours
        protections.save_levels(self.conn, lv, WAKE, "")
        protections.sync(self.conn, WAKE)
        self.assertEqual(self.active()["MSFT"]["stop"], Decimal("280.00"))   # le secours reste le plancher
        self.assertEqual(len(self.b.get_open_orders()), 1)                    # l'ancien ordre a été annulé

    def test_validation_bounds(self):
        bad = [{"symbol": "X", "stop_loss": 420}, {"symbol": "X", "stop_loss": 100},
               {"symbol": "X", "take_profit": 405}, {"symbol": "X", "take_profit": 5000}, {"symbol": "X", "stop_loss": "abc"}]
        for item in bad:
            self.assertIsNone(protections.validate(item, Decimal(410))[0], item)

    def test_release_before_sell_and_record_trigger(self):
        self.b.pos("MSFT", 10, 400, 410)
        protections.sync(self.conn, WAKE)
        self.assertEqual(protections.reserved_qty(self.conn, "MSFT"), 10)
        protections.release(self.conn, "MSFT")                 # avant une vente de l'Arbitre
        self.assertEqual(self.b.get_positions()[0]["qty_available"], "10")
        protections.sync(self.conn, WAKE)
        # la nuit, le stop se déclenche : position vendue, ordre noté dans l'historique
        o = next(iter(self.b.get_open_orders()))
        o.update(status="filled", filled_qty="10", filled_avg_price="279.50")
        del self.b.positions["MSFT"]
        log = protections.sync(self.conn, "2026-12-08T20:13Z")
        self.assertIn("Stop loss déclenché : MSFT 10 vendus à 279.50", log[0])
        row = self.conn.execute("SELECT side, status, filled_qty FROM orders").fetchone()
        self.assertEqual(tuple(row), ("sell", "filled", "10"))
        self.assertEqual([f["texte"] for f in protections.triggered(self.conn)],
                         ["**MSFT** : stop loss déclenché, 10 vendus à 279.50 $, gain ou perte inconnu "
                          "(prix d'achat absent de l'historique) (réveil du 08/12)"])

    def test_triggered_sale_shows_gain_or_loss(self):
        def order(sym, side, qty, px, status="filled", coid=None, reason=None, limit=None):
            self.conn.execute("INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, qty, limit_price, status, reason, "
                              "client_order_id, filled_qty, filled_avg_price) VALUES ('2026-12-08T20:13Z','','',?,?,?,?,?,?,?,?,?)",
                              (sym, side, qty, limit, status, reason, coid, qty if px else None, px))
        order("MSFT", "buy", "1", "500")                       # ancienne position soldée : ne compte plus
        order("MSFT", "sell", "1", "510")
        order("MSFT", "buy", "0.2", "400")
        order("MSFT", "buy", "0.2", "440")                     # prix moyen 420
        order("MSFT", "sell", "0.1", "450")                    # vente partielle : le prix moyen ne bouge pas
        order("MSFT", "sell", "0.3", "378", coid="tt-stop-MSFT-1", reason="Stop 380 franchi (cours 379), vendu par le script")
        order("AMZN", "buy", "2", "200")
        order("AMZN", "sell", "2", "230", coid="tt-prot-AMZN-1", reason="Take profit atteint")
        order("NVDA", "buy", "0.5", "100")
        order("NVDA", "sell", "0.5", None, "submitted", "tt-stop-NVDA-1", "Stop 92 franchi (cours 91), vendu par le script", "90")
        msft, amzn, nvda = [f["texte"] for f in protections.triggered(self.conn)]
        self.assertIn("**perte : -12.60 $ (-10.0 %)** par rapport au prix d'achat moyen de 420.00 $", msft)
        self.assertIn("take profit atteint, 2 vendus à 230 $, **gain : +60.00 $ (+15.0 %)**", amzn)
        self.assertIn("**perte estimée à ce prix : -5.00 $ (-10.0 %)**", nvda)

    def test_price_already_below_stop(self):
        self.b.pos("NVDA", 10, 200, 130)                       # déjà -35 % : un stop partirait au marché
        log = protections.sync(self.conn, WAKE)
        self.assertNotIn("NVDA", self.active())
        self.assertIn("marché fermé", log[0])                  # marché fermé : vendu au prochain réveil
        self.assertEqual(self.sold(), [])
        self.market_open = True                                # réveil suivant, marché ouvert : le script vend
        log = protections.sync(self.conn, "w2")
        self.assertEqual([(o["symbol"], o["qty"], o["limit"]) for o in self.sold()], [("NVDA", "10", Decimal("128.70"))])
        self.assertIn("Stop franchi : NVDA 10", " ".join(log))
        row = self.conn.execute("SELECT side, status, client_order_id FROM orders").fetchone()
        self.assertEqual((row[0], row[1]), ("sell", "submitted"))
        self.assertTrue(row[2].startswith("tt-stop-NVDA-"))

    def test_fraction_below_stop_sold_by_script(self):
        self.market_open = True
        self.b.positions["MSFT"] = {"symbol": "MSFT", "qty": "0.3", "qty_available": "0.3",
                                    "avg_entry_price": "480", "current_price": "430"}
        lv, _ = protections.validate({"symbol": "MSFT", "stop_loss": 440}, Decimal(470))
        protections.save_levels(self.conn, lv, WAKE, "r")
        log = protections.sync(self.conn, WAKE)
        self.assertEqual([(o["symbol"], o["qty"]) for o in self.sold()], [("MSFT", "0.3")])
        fired = protections.triggered(self.conn)
        self.assertIn("**MSFT** : stop loss déclenché (stop 440.00 $, cours 430 $), 0.3 à vendre à 425.70 $ minimum, vente envoyée",
                      fired[0]["texte"])
        self.assertEqual(self.active(), {})                      # aucune protection GTC sur une fraction
        self.assertIn("Stop franchi", log[0])

    def test_summary_shows_fraction_levels(self):
        self.market_open = True
        self.b.positions["MSFT"] = {"symbol": "MSFT", "qty": "0.2653", "qty_available": "0.2653",
                                    "avg_entry_price": "452", "current_price": "453"}
        lv, _ = protections.validate({"symbol": "MSFT", "stop_loss": 432}, Decimal(453))
        protections.save_levels(self.conn, lv, WAKE, "r")
        protections.sync(self.conn, WAKE)
        s = protections.summary(self.conn)
        self.assertEqual(s["MSFT"]["stop_choisi_par_ia"], "432.00")
        self.assertNotIn("stop_actif", s["MSFT"])                # pas d'ordre chez Alpaca sur une fraction
        self.assertNotIn("quantite", s["MSFT"])
        self.assertIn("chaque jour ouvré", s["MSFT"]["suivi"])

    def test_missing_key_keeps_current_level(self):
        for item in ({"symbol": "MSFT", "stop_loss": 380, "take_profit": 480}, {"symbol": "MSFT", "stop_loss": 390}):
            lv, _ = protections.validate(item, Decimal(410))
            protections.save_levels(self.conn, lv, WAKE, "r")
        row = self.conn.execute("SELECT stop_loss, take_profit FROM protections").fetchone()
        self.assertEqual(tuple(row), ("390.00", "480.00"))         # take profit absent : gardé
        lv, _ = protections.validate({"symbol": "MSFT", "take_profit": None}, Decimal(410))
        protections.save_levels(self.conn, lv, WAKE, "r")
        row = self.conn.execute("SELECT stop_loss, take_profit FROM protections").fetchone()
        self.assertEqual(tuple(row), ("390.00", None))             # null : retiré

    def test_levels_kept_while_buy_awaits_approval(self):
        lv, _ = protections.validate({"symbol": "AAPL", "stop_loss": 210}, Decimal(230))
        protections.save_levels(self.conn, lv, WAKE, "r")
        self.conn.execute("INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, qty, limit_price, status) "
                          "VALUES ('w','x','x','AAPL','buy','1.5','231','pending_approval')")
        protections.sync(self.conn, WAKE)
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM protections WHERE symbol='AAPL'").fetchone())

    def test_alarm_touches_nothing(self):
        self.b.pos("MSFT", 10, 400, 410)
        with mock.patch.dict(os.environ, {"RISK_FILES_SHA256": "0" * 64}):
            self.assertEqual(protections.sync(self.conn, WAKE), [])
        self.assertEqual(self.b.get_open_orders(), [])


if __name__ == "__main__":
    unittest.main()
