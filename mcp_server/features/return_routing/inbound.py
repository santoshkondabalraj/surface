"""Sub-agent 1 (inbound): which store should receive a returned item.

Pure math with no data access; the orchestrator passes in each store's numbers.
"""

import math


def weeks_of_supply(on_hand: float, weekly_demand: float) -> float:
    """How many weeks the stock lasts: on hand / weekly demand (infinite when nothing sells)."""
    return on_hand / weekly_demand if weekly_demand > 0 else math.inf


def describe_stock_time(weeks: float | None) -> str:
    """Weeks of supply in words: hours under a day, days otherwise."""
    if weeks is None or math.isinf(weeks):
        return "never runs out (no sales expected)"
    days = weeks * 7
    if days < 1:
        hours = round(days * 24)
        return "less than an hour" if hours < 1 else f"about {hours} hour{'s' if hours != 1 else ''}"
    rounded = round(days, 1)
    shown = int(rounded) if rounded.is_integer() else rounded
    return f"about {shown} day{'s' if shown != 1 else ''}"


def rank_return_stores(candidates: list[dict], max_demand: float, rules: dict) -> list[dict]:
    """Check each store's eligibility, score the eligible ones, best first.

    candidates: [{"store", "on_hand", "weekly_demand", "failed": [checks the orchestrator already failed]}]
    max_demand: the highest weekly demand for this item and size across ALL stores
    rules: the "inbound" block of settings.yaml

    A store is eligible when it needs the item (weeks of supply below target) and
    sells it (weekly demand at least the minimum). Eligible stores are scored:
        demand X = weekly demand / max_demand
        need Y   = (target - weeks of supply) / target
        score    = weight_demand * X + weight_need * Y
    """
    target = rules["target_wos_weeks"]
    weights = rules["weights"]
    ranked = []
    for c in candidates:
        wos = weeks_of_supply(c["on_hand"], c["weekly_demand"])
        failed = list(c.get("failed", []))
        if wos >= target:
            failed.append("wos_at_or_above_target")
        if c["weekly_demand"] < rules["min_weekly_demand"]:
            failed.append("low_demand")

        row = {
            "store": c["store"],
            "on_hand": c["on_hand"],
            "weekly_demand": c["weekly_demand"],
            # Shown in days: easier to read than fractions of a week (rules stay in weeks)
            "stock_lasts_days": round(wos * 7, 1),
            "stock_lasts": describe_stock_time(wos),
            "eligible": not failed,
        }
        if failed:
            row["failed"] = failed
        else:
            demand_x = c["weekly_demand"] / max_demand if max_demand > 0 else 0.0
            need_y = (target - wos) / target
            row["demand_x"] = demand_x
            row["need_y"] = need_y
            row["score"] = weights["demand"] * demand_x + weights["need"] * need_y
        ranked.append(row)

    ranked.sort(key=lambda r: (not r["eligible"], -r.get("score", 0.0)))
    return ranked
