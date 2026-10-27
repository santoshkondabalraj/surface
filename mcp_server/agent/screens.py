
"""Screens served by the agent service.

The tools of each screen are defined in Keycloak (composite role "screen:<id>"),
not here. This file only describes what each screen is for, for the prompt.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Screen:
    id: str
    title: str
    purpose: str


SCREENS: dict[str, Screen] = {
    screen.id: screen
    for screen in (
        Screen(
            id="inventory_explorer",
            title="Inventory Explorer",
            purpose=(
                "Answer questions about Sterling inventory: APIs, database tables and columns, "
                "user exits, events and implementation guidance, using documentation and the "
                "knowledge graph. This screen does not read live OMS data."
            ),
        ),
        Screen(
            id="stock_availability",
            title="Stock Availability",
            purpose=(
                "Find real stock levels, supply, demand and available-to-promise (ATP) for items "
                "and nodes, using read-only inventory APIs or read-only SQL on the OMS database."
            ),
        ),
        Screen(
            id="inventory_errors",
            title="Inventory Errors",
            purpose=(
                "Investigate why inventory updates, adjustments or reservations failed, using the "
                "reprocess error table, read-only SQL and the knowledge graph."
            ),
        ),
    )
}
