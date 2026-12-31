"""Divisions et regroupements d'actions : jamais pris pour une chute (ou une hausse) du cours."""
import datetime as dt
import unittest
from decimal import Decimal as D
from unittest import mock

from tests.test_protections import Broker
from trading import alpaca, cli, db, integrity, protections, splits

DAY = "{}T20:13Z"
get_splits = alpaca.get_splits  # la vraie fonction : setUp la remplace


class TestSplits(unittest.TestCase):
    def setUp(self):
        self.b, self.rows, self.fills, self.next = Broker(), [], [], "2027-01-12"
        patches = [mock.patch.object(alpaca, n, getattr(self.b, n)) for n in
                   ("get_positions", "get_open_orders", "submit_protection", "cancel_order", "get_order", "submit_limit_order")]
        patches += [mock.patch.object(alpaca, "get_clock", lambda: {"is_open": True, "next_open": self.next + "T09:30:00-05:00"}),
                    mock.patch.object(alpaca, "get_splits", lambda *a: self.rows), mock.patch.object(alpaca, "get_fills", lambda: self.fills),
                    mock.patch.object(integrity, "check", lambda: (True, ""))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)

    def hold(self, qty, price, stop=None, tp=None, day="2027-01-07"):
        self.b.pos("XYZ", qty, price, price)
        self.fills = [{"symbol": "XYZ", "side": "buy", "qty": str(qty), "price": str(price), "transaction_time": day + "T20:20:00Z"}]
        self.conn.execute("INSERT INTO orders(wake_id, created_at, updated_at, symbol, side, qty, intended_amount, status, filled_qty, "
                          "filled_avg_price) VALUES (?,'','','XYZ','buy',?,'0','filled',?,?)", (DAY.format(day), str(qty), str(qty), str(price)))
        protections.ensure_tables(self.conn)
        protections.save_levels(self.conn, {"symbol": "XYZ", "stop_loss": D(stop).quantize(D("0.01")) if stop else None,
                                            "take_profit": D(tp).quantize(D("0.01")) if tp else None}, DAY.format(day), "")

    def split(self, new, old, ex="2027-01-12"):
        self.rows = [{"symbol": "XYZ", "new_rate": new, "old_rate": old, "ex_date": ex}]

    def sync(self, day, nxt):
        self.next = nxt
        return protections.sync(self.conn, DAY.format(day))

    def sold(self):
        return [o for o in self.b.orders.values() if o["id"].startswith("s")]

    def price(self, p, qty=None, avg=None):
        self.b.positions["XYZ"].update(current_price=str(p), **({"qty": str(qty), "avg_entry_price": str(avg)} if qty else {}))

    def test_division_ten_for_one_does_not_sell(self):
        self.hold("3.5", "480", stop=400, tp=600)
        self.assertIn("posée sur 3 titres, stop 400.00", self.sync("2027-01-08", "2027-01-11")[0])
        self.split(10, 1)
        self.assertEqual(self.sync("2027-01-08", "2027-01-11"), [])                 # encore loin : rien ne change
        self.assertIn("ordre de protection retiré", self.sync("2027-01-11", "2027-01-12")[0])
        self.assertEqual(self.b.get_open_orders(), [])                              # sinon il partirait à l'ouverture
        self.assertEqual(self.sync("2027-01-11", "2027-01-12"), [])                 # et n'est pas reposé dans la soirée
        self.price(48)
        log = self.sync("2027-01-12", "2027-01-13")
        self.assertIn("division 10 pour 1 le 12/01", log[0])
        self.assertIn("stop 40.00 (IA) / take profit 60.00", log[1])
        self.assertEqual(self.sold(), [])
        self.assertEqual(self.sync("2027-01-12", "2027-01-13"), [])                 # une seule fois, niveaux stables
        (p,) = splits.corrected(self.conn, self.b.get_positions())
        self.assertEqual((D(p["avg_entry_price"]), D(p["unrealized_plpc"])), (48, 0))
        (note,) = splits.notes(self.conn, self.b.get_positions())
        self.assertIn("trop bas d'environ 1512 $", note)                            # 31,5 titres manquants à 48 $

    def test_real_fall_after_a_division_still_sells(self):
        self.hold("0.5", "480", stop=400)
        self.split(10, 1)
        self.price(39)
        log = self.sync("2027-01-12", "2027-01-13")
        self.assertIn("Stop franchi : XYZ 0.5", " ".join(log))
        self.conn.execute("UPDATE orders SET status='filled', filled_qty='0.5', filled_avg_price='39' WHERE side='sell'")
        self.assertIn("(-18.8 %)", protections.triggered(self.conn)[0]["texte"])    # face à 48 $, pas à 480 $

    def test_backup_stop_and_reverse_split(self):
        self.hold("0.5", "480")                                                     # stop de secours seul : 336 $
        self.split(10, 1)
        self.price(48)
        self.sync("2027-01-12", "2027-01-13")
        self.assertEqual(self.sold(), [])
        self.hold("20", "10", stop=8, tp=15)                                        # regroupement 1 pour 10 : 10 $ → 100 $
        self.conn.execute("DELETE FROM splits")
        self.split(1, 10)
        self.price(100)
        log = self.sync("2027-01-12", "2027-01-13")
        self.assertIn("regroupement 1 pour 10", log[0])
        self.assertIn("stop 80.00 (IA) / take profit 150.00", log[1])
        self.assertIn("trop hauts", splits.notes(self.conn, self.b.get_positions())[0])

    def test_position_adjusted_by_alpaca(self):
        self.hold("0.5", "480", stop=400)
        self.split(10, 1)
        self.price(48, qty=5, avg=48)
        log = self.sync("2027-01-12", "2027-01-13")
        self.assertNotIn("faussée", log[0])
        self.assertIn("posée sur 5 titres, stop 40.00", log[1])
        self.assertEqual(splits.notes(self.conn, self.b.get_positions()), [])

    def test_bought_after_the_division(self):
        self.split(10, 1)
        self.hold("0.5", "48", stop=40, day="2027-01-12")
        self.assertEqual(self.sync("2027-01-13", "2027-01-14"), [])
        self.assertEqual(self.conn.execute("SELECT stop_loss FROM protections").fetchone()[0], "40.00")

    def test_calendar_down(self):
        self.hold("0.5", "480", stop=400)
        self.price(48)
        self.b.positions["XYZ"]["lastday_price"] = "480"
        with mock.patch.object(alpaca, "get_splits", side_effect=OSError("panne")):
            log = self.sync("2027-01-12", "2027-01-13")
            self.assertIn("illisible (OSError)", log[0])
            self.assertIn("injoignable", log[1])
            self.assertEqual(self.sold(), [])
            self.b.positions["XYZ"].update(current_price="390", lastday_price="410")
            self.assertIn("Stop franchi", self.sync("2027-01-12", "2027-01-13")[1])  # baisse ordinaire : vendu

    def test_bug_in_the_correction_does_not_lose_the_wake(self):
        self.hold("0.5", "480", stop=400)
        self.price(390)
        with mock.patch.object(splits, "refresh", side_effect=KeyError("x")):
            self.assertIn("Stop franchi", self.sync("2027-01-12", "2027-01-13")[1])

    def test_api_answer_and_day_change(self):
        page = {"corporate_actions": {"forward_splits": [{"symbol": "A"}], "reverse_splits": [{"symbol": "B"}]}, "next_page_token": None}
        with mock.patch.object(alpaca, "data", return_value=page) as data:
            self.assertEqual([r["symbol"] for r in get_splits(["A", "B"], dt.date(2027, 1, 1), dt.date(2027, 1, 9))], ["A", "B"])
            self.assertEqual(data.call_args.kwargs["params"]["types"], "forward_split,reverse_split")
        bars = [{"t": f"2027-01-{d:02d}T05:00:00Z", "o": c, "h": c, "l": c, "c": c, "v": 1} for d, c in ((8, 47), (11, 48), (12, 49))]
        snap = {"XYZ": {"latestTrade": {"p": 49}, "prevDailyBar": {"t": "2027-01-11T05:00:00Z", "c": 480}}}
        with mock.patch.object(alpaca, "get_snapshots", lambda s: snap), \
                mock.patch.object(alpaca, "get_daily_bars", lambda s, **k: {"XYZ": bars}):
            self.assertEqual(cli.market_info(["XYZ"])["XYZ"]["var_jour_pct"], 2.08)  # et non -89,8 %


if __name__ == "__main__":
    unittest.main()
