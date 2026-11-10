"""Orchestrator: turns one routing request into one answer.

It fills in missing details from the order, reads the data once, applies the
business rules (returns accepted, restock plans), calls the sub-agents for the
request type, and checks the two decisions don't clash. No math happens here.
"""

import math
from datetime import date, timedelta

from .data_files import RoutingData
from .inbound import rank_return_stores
from .outbound import rank_ship_stores
from .settings import as_of_date, load_settings

REQUEST_TYPES = ("return", "order", "exchange")
CONDITIONS = ("good", "damaged")

# Ways people write a size -> the size code used in the data
SIZE_NAMES = {
    "xs": "XS", "extra small": "XS", "x-small": "XS", "xsmall": "XS",
    "s": "S", "small": "S", "sm": "S",
    "m": "M", "medium": "M", "med": "M", "md": "M",
    "l": "L", "large": "L", "lg": "L",
    "xl": "XL", "extra large": "XL", "x-large": "XL", "xlarge": "XL",
    "xxl": "XXL", "2xl": "XXL", "extra extra large": "XXL", "xx-large": "XXL", "xxlarge": "XXL",
}


def normalize_size(size: str | None) -> str | None:
    """"Large", "large", "lg" -> "L". Unknown text is passed through as typed."""
    if not size:
        return size
    text = " ".join(size.strip().lower().replace("size", "").split())
    return SIZE_NAMES.get(text, size.strip().upper())


class RoutingError(ValueError):
    """The request is missing a detail or names something unknown."""


def route(
    request_type: str,
    order_id: str | None = None,
    item: str | None = None,
    return_size: str | None = None,
    order_size: str | None = None,
    customer: str | None = None,
    customer_zip: str | None = None,
    condition: str = "good",
) -> dict:
    """Route a return, an order, or an exchange (both).

    item is an item name ("Red Jeans", "jeans") or a SKU; customer is a customer
    ID or name. Missing details are filled in from the order. condition is the
    returned item's condition: "good" or "damaged".
    """
    if request_type not in REQUEST_TYPES:
        raise RoutingError(f"type must be one of {', '.join(REQUEST_TYPES)}; got '{request_type}'")
    if condition not in CONDITIONS:
        raise RoutingError(f"condition must be one of {', '.join(CONDITIONS)}; got '{condition}'")
    needs_inbound = request_type in ("return", "exchange")
    needs_outbound = request_type in ("order", "exchange")

    settings = load_settings()
    data = RoutingData(settings)
    today = as_of_date(settings)

    return_size, order_size = normalize_size(return_size), normalize_size(order_size)
    sku = _find_item(data, item) if item else None
    person = _find_customer(data, customer) if customer else None

    # Fill in the item, returned size and customer from the order line
    if order_id:
        line = _find_order_line(data, order_id, sku)
        sku = line["sku"]
        if needs_inbound:
            return_size = return_size or line["size"]
        person = person or data.customers.get(line["customer_id"])
    if person:
        customer_zip = customer_zip or person["zip"]

    if not sku:
        raise RoutingError(f"Which item? Give an order_id or an item name. Items: {data.item_list()}")
    if needs_inbound and not return_size:
        raise RoutingError("Which size is being returned? Give return_size.")
    if needs_outbound and not order_size:
        raise RoutingError("Which size should be shipped? Give order_size.")
    if needs_outbound and not customer_zip:
        raise RoutingError("Where should it ship? Give an order_id, the customer's name or ID, or a ZIP.")
    item_name = data.item_names.get(sku, sku)
    for size in (return_size if needs_inbound else None, order_size if needs_outbound else None):
        if size and not data.knows_item(sku, size):
            raise RoutingError(f"No stock or forecast found for {item_name} ({sku}) size {size}")

    result = {"type": request_type, "item_name": item_name, "sku": sku, "as_of_date": today.isoformat()}
    if order_id:
        result["order_id"] = order_id
    if person:
        result["customer"] = {k: person[k] for k in ("customer_id", "name", "city", "state", "zip")}
    if needs_inbound:
        if condition == "damaged":
            result["inbound"] = _route_damaged(settings["inbound"], return_size)
        else:
            result["inbound"] = _route_return(data, settings["inbound"], sku, return_size, today)
    if needs_outbound:
        result["outbound"] = _route_order(data, settings["outbound"], sku, order_size, customer_zip)

    notes = _check_conflicts(result, return_size, order_size)
    if notes:
        result["notes"] = notes
    return _rounded(result)


def _find_item(data: RoutingData, text: str) -> str:
    """One SKU for an item name or SKU, or an error that lists the choices."""
    matches = data.find_items(text)
    if not matches:
        raise RoutingError(f"No item matches '{text}'. Items: {data.item_list()}")
    if len(matches) > 1:
        names = ", ".join(f"{data.item_names[s]} ({s})" for s in matches)
        raise RoutingError(f"'{text}' matches more than one item: {names}. Which one?")
    return matches[0]


def _find_customer(data: RoutingData, text: str) -> dict:
    """One customer for an ID or name, or an error."""
    matches = data.find_customers(text)
    if not matches:
        raise RoutingError(f"Customer '{text}' not found")
    if len(matches) > 1:
        names = ", ".join(f"{c['name']} ({c['customer_id']}, {c['city']})" for c in matches)
        raise RoutingError(f"'{text}' matches more than one customer: {names}. Which one?")
    return matches[0]


def _find_order_line(data: RoutingData, order_id: str, sku: str | None) -> dict:
    """The order line being handled. An order can hold several items; when it does
    and the item wasn't named, ask which one."""
    lines = data.orders.get(order_id)
    if not lines:
        raise RoutingError(f"Order {order_id} not found")

    def describe(ls):
        return ", ".join(f"{line['item_name']} size {line['size']}" for line in ls)

    if sku:
        matching = [line for line in lines if line["sku"] == sku]
        if not matching:
            raise RoutingError(
                f"Order {order_id} has no {data.item_names.get(sku, sku)}. It has: {describe(lines)}"
            )
        lines = matching
    if len(lines) > 1:
        raise RoutingError(f"Order {order_id} has {len(lines)} items: {describe(lines)}. Which one?")
    return lines[0]


def _route_damaged(rules: dict, size: str) -> dict:
    """A damaged item can't be resold, so it skips the store scoring entirely."""
    return {
        "size": size,
        "condition": "damaged",
        "return_to": rules["damaged_to"],
        "used_fallback": False,
        "reason": "Damaged items go for inspection, not back onto a store's shelf.",
        "stores": [],
    }


def _route_return(data: RoutingData, rules: dict, sku: str, size: str, today: date) -> dict:
    """Sub-agent 1 with the business rules applied first."""
    restock_until = today + timedelta(days=rules["restock_window_days"])
    candidates = []
    for s in data.stores:
        failed = []
        if not s["accepts_returns"]:
            failed.append("does_not_accept_returns")
        restock = data.next_restock(s["store"], sku, size)
        if restock and today <= restock <= restock_until:
            failed.append("restock_due_soon")
        candidates.append({
            "store": s["store"],
            "on_hand": data.on_hand(s["store"], sku, size),
            "weekly_demand": data.weekly_demand(s["store"], sku, size),
            "failed": failed,
        })

    # Measuring stick for demand X: the best seller across ALL stores, so a lone
    # slow store is never mistaken for a top seller
    max_demand = max((c["weekly_demand"] for c in candidates), default=0.0)
    ranked = rank_return_stores(candidates, max_demand, rules)
    best = ranked[0] if ranked and ranked[0]["eligible"] else None
    return {
        "size": size,
        "return_to": best["store"] if best else rules["fallback"],
        "used_fallback": best is None,
        "target_stock_days": rules["target_wos_weeks"] * 7,
        "min_weekly_demand": rules["min_weekly_demand"],
        "max_weekly_demand": max_demand,
        "stores": ranked,
    }


def _route_order(data: RoutingData, rules: dict, sku: str, size: str, customer_zip: str) -> dict:
    """Sub-agent 2."""
    candidates = [
        {
            "store": s["store"],
            "on_hand": data.on_hand(s["store"], sku, size),
            "weekly_demand": data.weekly_demand(s["store"], sku, size),
            "ship_capable": s["ship_capable"],
            "shipping": data.shipping_rate(s["store"], customer_zip),
        }
        for s in data.stores
    ]
    ranked = rank_ship_stores(candidates, rules)
    best = ranked[0] if ranked and ranked[0]["eligible"] else None
    return {
        "size": size,
        "customer_zip": customer_zip,
        "ship_from": best["store"] if best else rules["fallback"],
        "used_fallback": best is None,
        "min_stock_after_ship_days": rules["min_wos_after_ship_weeks"] * 7,
        "stores": ranked,
    }


def _check_conflicts(result: dict, return_size: str | None, order_size: str | None) -> list[str]:
    """Flag an exchange where both decisions touch the same store's stock of the same size."""
    inbound, outbound = result.get("inbound"), result.get("outbound")
    if not (inbound and outbound) or return_size != order_size:
        return []
    if inbound["return_to"] == outbound["ship_from"]:
        return [
            f"The returned unit goes to {inbound['return_to']}, which also ships the replacement. "
            "The return is not in stock yet, so the shipment uses the store's existing stock."
        ]
    return []


def _rounded(value):
    """Round floats to 2 decimals for the answer; infinite weeks of supply become null."""
    if isinstance(value, float):
        return None if math.isinf(value) else round(value, 2)
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return value
