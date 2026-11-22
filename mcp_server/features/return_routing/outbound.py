"""Sub-agent 2 (outbound): which store should ship an order to the customer.

Pure math with no data access; the orchestrator passes in each store's numbers.
"""

import math

from .inbound import describe_stock_time, weeks_of_supply


def rank_ship_stores(candidates: list[dict], rules: dict) -> list[dict]:
    """Check which stores can ship, then order them fastest first, cheapest second.

    candidates: [{"store", "on_hand", "weekly_demand", "ship_capable",
                  "shipping": {"cost", "transit_days"} or None}]
    rules: the "outbound" block of settings.yaml

    A store can ship when it ships to customers, has the item, has a shipping
    rate to the customer, and still keeps min_wos_after_ship_weeks of stock
    after one unit leaves: (on hand - 1) / weekly demand.
    """
    ranked = []
    for c in candidates:
        failed = []
        wos_after = weeks_of_supply(c["on_hand"] - 1, c["weekly_demand"]) if c["on_hand"] >= 1 else None
        if not c["ship_capable"]:
            failed.append("not_ship_capable")
        if c["on_hand"] < 1:
            failed.append("out_of_stock")
        elif wos_after < rules["min_wos_after_ship_weeks"]:
            failed.append("would_leave_store_short")
        if c["shipping"] is None:
            failed.append("no_shipping_rate")

        row = {
            "store": c["store"],
            "on_hand": c["on_hand"],
            "weekly_demand": c["weekly_demand"],
            # Shown in days: easier to read than fractions of a week (rules stay in weeks)
            "stock_left_after_ship_days": round(wos_after * 7, 1) if wos_after is not None else None,
            "stock_left_after_ship": describe_stock_time(wos_after) if wos_after is not None else "out of stock",
            "eligible": not failed,
        }
        if c["shipping"]:
            row.update(c["shipping"])
        if failed:
            row["failed"] = failed
        ranked.append(row)

    ranked.sort(key=lambda r: (not r["eligible"], r.get("transit_days", math.inf), r.get("cost", math.inf)))
    return ranked
