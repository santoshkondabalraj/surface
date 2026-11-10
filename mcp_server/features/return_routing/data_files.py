"""Reads the return-routing CSV files.

Only this module knows file and column names: settings.yaml maps each internal
name to the file's column, so the sub-agents and orchestrator never see them.
"""

import csv
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

FILES = {
    "sales": "sales.csv",
    "stock": "stock.csv",
    "forecasts": "forecasts.csv",
    "stores": "stores.csv",
    "shipping": "shipping.csv",
    "orders": "orders.csv",
    "customers": "customers.csv",
    "restock": "restock_plans.csv",
}


class DataFileError(Exception):
    """A data file is missing, lacks a column, or holds a value that can't be read."""


def read_table(name: str, settings: dict) -> list[dict[str, str]]:
    """Rows of one file, keyed by internal column names."""
    column_map = settings["columns"][name]
    path = DATA_DIR / FILES[name]
    if not path.exists():
        hint = " Run the forecast first: python -m features.return_routing.forecast" if name == "forecasts" else ""
        raise DataFileError(f"{path.name} not found in {DATA_DIR}.{hint}")
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [col for col in column_map.values() if col not in (reader.fieldnames or [])]
        if missing:
            raise DataFileError(f"{path.name} is missing column(s): {', '.join(missing)}")
        return [{key: (row[col] or "").strip() for key, col in column_map.items()} for row in reader]


def _flag(value: str) -> bool:
    return value.lower() in ("true", "yes", "y", "1")


def _key(row: dict) -> tuple[str, str, str]:
    return row["store"], row["sku"], row["size"]


class RoutingData:
    """Everything one routing request needs, read fresh for each request.

    Reading per request keeps the demo live: change a number in a CSV and the
    next question uses it. The files are small, so this takes milliseconds.
    """

    def __init__(self, settings: dict):
        try:
            stock_rows = read_table("stock", settings)
            self.stock = {_key(r): int(r["on_hand"]) for r in stock_rows}
            # SKU -> item name, so users can say "Red Jeans" and answers can show names
            self.item_names = {r["sku"]: r["item_name"] for r in stock_rows if r["item_name"]}
            self.demand = {_key(r): float(r["weekly_demand"]) for r in read_table("forecasts", settings)}
            self.restock = {
                _key(r): date.fromisoformat(r["next_restock_date"]) for r in read_table("restock", settings)
            }
            self.stores = [
                {
                    "store": r["store"],
                    "accepts_returns": _flag(r["accepts_returns"]),
                    "ship_capable": _flag(r["ship_capable"]),
                }
                for r in read_table("stores", settings)
            ]
            self.shipping = {
                (r["store"], r["customer_zip"]): {"cost": float(r["cost"]), "transit_days": int(r["transit_days"])}
                for r in read_table("shipping", settings)
            }
            # One row per order line: an order number repeats once for each item in it
            self.orders: dict[str, list[dict]] = {}
            for r in read_table("orders", settings):
                self.orders.setdefault(r["order_id"], []).append(r)
                self.item_names.setdefault(r["sku"], r["item_name"])
            self.customers = {r["customer_id"]: r for r in read_table("customers", settings)}
        except ValueError as e:
            raise DataFileError(f"A data file holds a value that can't be read: {e}") from e

    def on_hand(self, store: str, sku: str, size: str) -> int:
        return self.stock.get((store, sku, size), 0)

    def weekly_demand(self, store: str, sku: str, size: str) -> float:
        return self.demand.get((store, sku, size), 0.0)

    def next_restock(self, store: str, sku: str, size: str) -> date | None:
        return self.restock.get((store, sku, size))

    def shipping_rate(self, store: str, customer_zip: str) -> dict | None:
        return self.shipping.get((store, customer_zip))

    def find_items(self, text: str) -> list[str]:
        """SKUs matching an item name or SKU: exact SKU, then exact name, then part of a name."""
        text = text.strip()
        if text in self.item_names:
            return [text]
        lowered = text.lower()
        exact = [sku for sku, name in self.item_names.items() if name.lower() == lowered]
        return exact or [sku for sku, name in self.item_names.items() if lowered in name.lower()]

    def find_customers(self, text: str) -> list[dict]:
        """Customers matching an ID, a full name, or part of a name."""
        text = text.strip()
        if text in self.customers:
            return [self.customers[text]]
        lowered = text.lower()
        exact = [c for c in self.customers.values() if c["name"].lower() == lowered]
        return exact or [c for c in self.customers.values() if lowered in c["name"].lower()]

    def item_list(self) -> str:
        """Every known item, for messages that ask the user to pick one."""
        return ", ".join(f"{name} ({sku})" for sku, name in sorted(self.item_names.items()))

    def knows_item(self, sku: str, size: str) -> bool:
        """True when any store has stock or a forecast for this item and size."""
        return any(k[1:] == (sku, size) for k in (*self.stock, *self.demand))
