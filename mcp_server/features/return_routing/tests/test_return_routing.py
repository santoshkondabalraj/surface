"""Tests for return routing.

Run from the mcp_server folder:
    python -m unittest discover -s features/return_routing/tests -t . -v

The sub-agent tests use the worked example's numbers directly. The end-to-end
tests read the demo CSVs, so forecasts.csv must exist (run forecast.py first).
"""

import copy
import unittest

from features.return_routing.data_files import DataFileError, read_table
from features.return_routing.inbound import rank_return_stores
from features.return_routing.orchestrator import RoutingError, route
from features.return_routing.outbound import rank_ship_stores
from features.return_routing.settings import load_settings

INBOUND_RULES = {
    "target_wos_weeks": 2,
    "min_weekly_demand": 2,
    "weights": {"demand": 0.6, "need": 0.4},
}
OUTBOUND_RULES = {"min_wos_after_ship_weeks": 0.5}


def _store(name, on_hand, demand, failed=None):
    return {"store": name, "on_hand": on_hand, "weekly_demand": demand, "failed": failed or []}


class InboundTest(unittest.TestCase):
    def test_worked_example_scores(self):
        stores = [_store("Phoenix", 7, 10.6), _store("New York", 1, 26.2), _store("Boston", 4, 16.5)]
        ranked = rank_return_stores(stores, 26.2, INBOUND_RULES)

        self.assertEqual([r["store"] for r in ranked], ["New York", "Boston", "Phoenix"])
        self.assertAlmostEqual(ranked[0]["score"], 0.99, places=2)
        self.assertAlmostEqual(ranked[1]["score"], 0.73, places=2)
        self.assertAlmostEqual(ranked[2]["score"], 0.51, places=2)
        self.assertAlmostEqual(ranked[1]["need_y"], 0.88, places=2)
        self.assertAlmostEqual(ranked[1]["demand_x"], 0.63, places=2)

    def test_lone_overstocked_store_is_not_eligible(self):
        # 40 on hand, sells 1 a week: 40 weeks of supply and low demand
        ranked = rank_return_stores([_store("Philadelphia", 40, 1.0)], 26.2, INBOUND_RULES)
        self.assertFalse(ranked[0]["eligible"])
        self.assertEqual(ranked[0]["failed"], ["wos_at_or_above_target", "low_demand"])
        self.assertNotIn("score", ranked[0])

    def test_demand_x_uses_the_all_store_maximum(self):
        ranked = rank_return_stores([_store("Small", 1, 3.0)], 30.0, INBOUND_RULES)
        self.assertAlmostEqual(ranked[0]["demand_x"], 0.1)

    def test_store_that_sells_nothing_is_not_eligible(self):
        ranked = rank_return_stores([_store("Quiet", 0, 0.0)], 26.2, INBOUND_RULES)
        self.assertFalse(ranked[0]["eligible"])

    def test_orchestrator_reasons_are_kept(self):
        ranked = rank_return_stores([_store("New York", 1, 26.2, ["restock_due_soon"])], 26.2, INBOUND_RULES)
        self.assertFalse(ranked[0]["eligible"])
        self.assertIn("restock_due_soon", ranked[0]["failed"])


class OutboundTest(unittest.TestCase):
    def _candidate(self, name, on_hand, demand, cost, days, ship_capable=True):
        shipping = {"cost": cost, "transit_days": days} if cost is not None else None
        return {"store": name, "on_hand": on_hand, "weekly_demand": demand,
                "ship_capable": ship_capable, "shipping": shipping}

    def test_worked_example(self):
        ranked = rank_ship_stores([
            self._candidate("New York", 2, 26.4, 5, 1),
            self._candidate("Boston", 12, 17.0, 6, 2),
            self._candidate("Phoenix", 20, 8.9, 12, 5),
        ], OUTBOUND_RULES)

        self.assertEqual(ranked[0]["store"], "Boston")
        # (12 - 1) / 17.0 = 0.65 weeks = 4.5 days
        self.assertEqual(ranked[0]["stock_left_after_ship_days"], 4.5)
        new_york = next(r for r in ranked if r["store"] == "New York")
        self.assertEqual(new_york["failed"], ["would_leave_store_short"])

    def test_same_speed_picks_cheaper(self):
        ranked = rank_ship_stores([
            self._candidate("A", 10, 5, 9, 2),
            self._candidate("B", 10, 5, 4, 2),
        ], OUTBOUND_RULES)
        self.assertEqual(ranked[0]["store"], "B")

    def test_out_of_stock_and_no_rate_are_skipped(self):
        ranked = rank_ship_stores([
            self._candidate("Empty", 0, 5, 4, 1),
            self._candidate("Far", 10, 5, None, None),
            self._candidate("Closed", 10, 5, 4, 1, ship_capable=False),
        ], OUTBOUND_RULES)
        self.assertFalse(any(r["eligible"] for r in ranked))
        failed = {r["store"]: r["failed"] for r in ranked}
        self.assertEqual(failed["Empty"], ["out_of_stock"])
        self.assertEqual(failed["Far"], ["no_shipping_rate"])
        self.assertEqual(failed["Closed"], ["not_ship_capable"])


class EndToEndTest(unittest.TestCase):
    """Runs the orchestrator on the demo CSVs."""

    def test_exchange_from_order(self):
        result = route("exchange", order_id="10045", order_size="L")
        self.assertEqual(result["sku"], "14203")
        self.assertEqual(result["inbound"]["size"], "M")
        self.assertEqual(result["inbound"]["return_to"], "New York")
        self.assertEqual(result["outbound"]["customer_zip"], "19341")
        self.assertEqual(result["outbound"]["ship_from"], "Boston")

    def test_return_only_runs_inbound(self):
        result = route("return", item="14203", return_size="M")
        self.assertEqual(result["inbound"]["return_to"], "New York")
        self.assertNotIn("outbound", result)

    def test_order_only_runs_outbound(self):
        result = route("order", item="14203", order_size="L", customer_zip="19341")
        self.assertEqual(result["outbound"]["ship_from"], "Boston")
        self.assertNotIn("inbound", result)

    def test_no_store_needs_it_goes_to_warehouse(self):
        # Black Hoodie S (order 10047): every store already holds more than 2 weeks
        result = route("return", order_id="10047")
        self.assertEqual(result["inbound"]["return_to"], "WAREHOUSE")
        self.assertTrue(result["inbound"]["used_fallback"])

    def _store_row(self, side, name):
        return next(s for s in side["stores"] if s["store"] == name)

    def test_score_beats_top_seller(self):
        # Order 10051 (Black Hoodie L): Boston has 2.4 days, New York 9.3 days; Boston wins on score
        inbound = route("return", order_id="10051")["inbound"]
        self.assertEqual(inbound["return_to"], "Boston")
        self.assertTrue(self._store_row(inbound, "New York")["eligible"])

    def test_full_top_seller_is_skipped(self):
        # Order 10048 (Red Jeans L): New York already holds about 15 days
        inbound = route("return", order_id="10048")["inbound"]
        self.assertEqual(inbound["return_to"], "Boston")
        self.assertIn("wos_at_or_above_target", self._store_row(inbound, "New York")["failed"])

    def test_small_store_can_win(self):
        # Order 10049 (Blue T-shirt S): only Phoenix needs it
        self.assertEqual(route("return", order_id="10049")["inbound"]["return_to"], "Phoenix")

    def test_store_that_does_not_accept_returns(self):
        inbound = route("return", order_id="10045")["inbound"]
        self.assertEqual(self._store_row(inbound, "Philadelphia")["failed"], ["does_not_accept_returns"])

    def test_restock_skips_top_seller(self):
        # restock_plans.csv: New York gets Red Jeans XL on 2026-11-09
        inbound = route("return", item="15500", return_size="XL")["inbound"]
        self.assertEqual(inbound["return_to"], "Boston")
        self.assertIn("restock_due_soon", self._store_row(inbound, "New York")["failed"])

    def test_not_ship_capable_store_is_skipped(self):
        # Philadelphia is the fastest and cheapest to 19341 but does not ship
        outbound = route("order", item="14203", order_size="L", customer_zip="19341")["outbound"]
        self.assertEqual(self._store_row(outbound, "Philadelphia")["failed"], ["not_ship_capable"])

    def test_out_of_stock_then_cheaper_wins(self):
        # Phoenix has no Black Hoodie XL; New York and Boston both take 5 days, New York is cheaper
        outbound = route("order", item="16010", order_size="XL", customer_zip="85004")["outbound"]
        self.assertEqual(outbound["ship_from"], "New York")
        self.assertEqual(self._store_row(outbound, "Phoenix")["failed"], ["out_of_stock"])

    def test_no_shipping_rate_goes_to_warehouse(self):
        # Order 10050 ships to 99501, which no store has a rate for
        outbound = route("order", order_id="10050", order_size="M")["outbound"]
        self.assertEqual(outbound["ship_from"], "WAREHOUSE")
        self.assertTrue(outbound["used_fallback"])

    def test_restock_due_soon_skips_store(self):
        # restock_plans.csv: Boston gets Red Jeans M on 2026-11-07, within 7 days of 2026-11-05
        result = route("return", item="15500", return_size="M")
        boston = next(s for s in result["inbound"]["stores"] if s["store"] == "Boston")
        self.assertIn("restock_due_soon", boston["failed"])

    def test_missing_details_are_reported(self):
        with self.assertRaisesRegex(RoutingError, "order_size"):
            route("exchange", order_id="10045")
        with self.assertRaisesRegex(RoutingError, "Where should it ship"):
            route("order", item="14203", order_size="L")
        with self.assertRaisesRegex(RoutingError, "not found"):
            route("return", order_id="99999")
        with self.assertRaisesRegex(RoutingError, "No stock or forecast found for Blue T-shirt"):
            route("return", item="14203", return_size="XXL")
        with self.assertRaisesRegex(RoutingError, "type must be"):
            route("refund", item="14203")

    def test_item_by_name(self):
        # "Red Jeans", "red jeans" and "jeans" all find SKU 15500
        for text in ("Red Jeans", "red jeans", "jeans"):
            result = route("return", item=text, return_size="M")
            self.assertEqual(result["sku"], "15500")
            self.assertEqual(result["item_name"], "Red Jeans")

    def test_unknown_item_lists_items(self):
        with self.assertRaisesRegex(RoutingError, "No item matches 'socks'. Items: Blue T-shirt"):
            route("return", item="socks", return_size="M")

    def test_order_with_several_items_asks_which(self):
        with self.assertRaisesRegex(RoutingError, "Order 10052 has 2 items: Black Hoodie size M, Red Jeans size M"):
            route("return", order_id="10052")
        result = route("return", order_id="10052", item="jeans")
        self.assertEqual(result["sku"], "15500")
        self.assertEqual(result["inbound"]["size"], "M")

    def test_item_not_in_order(self):
        with self.assertRaisesRegex(RoutingError, "Order 10045 has no Red Jeans"):
            route("return", order_id="10045", item="Red Jeans")

    def test_customer_comes_from_order(self):
        result = route("exchange", order_id="10045", order_size="L")
        self.assertEqual(result["customer"]["name"], "Anna Lee")
        self.assertEqual(result["customer"]["city"], "Exton")

    def test_ship_to_customer_by_name(self):
        result = route("order", item="Black Hoodie", order_size="M", customer="ben carter")
        self.assertEqual(result["outbound"]["customer_zip"], "02108")
        self.assertEqual(result["outbound"]["ship_from"], "Boston")
        with self.assertRaisesRegex(RoutingError, "Customer 'Zoe' not found"):
            route("order", item="Black Hoodie", order_size="M", customer="Zoe")

    def test_damaged_return_goes_to_warehouse(self):
        # Order 10051: a good return goes to Boston, a damaged one to the warehouse
        result = route("exchange", order_id="10051", order_size="L", condition="damaged")
        self.assertEqual(result["inbound"]["return_to"], "WAREHOUSE")
        self.assertEqual(result["inbound"]["condition"], "damaged")
        self.assertEqual(result["inbound"]["stores"], [])
        self.assertEqual(result["outbound"]["ship_from"], "New York")
        with self.assertRaisesRegex(RoutingError, "condition must be"):
            route("return", order_id="10051", condition="used")

    def test_size_words_are_understood(self):
        for text in ("Large", "large", "LG", "size L", " l "):
            self.assertEqual(route("exchange", order_id="10045", order_size=text)["outbound"]["size"], "L")
        self.assertEqual(route("return", item="jeans", return_size="Extra Large")["inbound"]["size"], "XL")

    def test_missing_column_is_reported(self):
        settings = copy.deepcopy(load_settings())
        settings["columns"]["stock"]["on_hand"] = "OnhandQty"
        with self.assertRaisesRegex(DataFileError, "stock.csv is missing column"):
            read_table("stock", settings)


if __name__ == "__main__":
    unittest.main()
