"""Inventory pages that have their own chat in the agent service.

A page only adds focus to the prompt. Which tools the user may use comes from their
role alone (Keycloak "tool:" roles), the same as for every other MCP client.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    id: str
    title: str
    purpose: str


PAGES: dict[str, Page] = {
    page.id: page
    for page in (
        Page(
            id="inventory_explorer",
            title="Inventory Explorer",
            purpose=(
                "Answer questions about Sterling inventory: APIs, database tables and columns, "
                "user exits, events and implementation guidance, using documentation and the "
                "knowledge graph."
            ),
        ),
        Page(
            id="stock_availability",
            title="Stock Availability",
            purpose=(
                "Find real stock levels, supply, demand and available-to-promise (ATP) for items "
                "and nodes, using read-only inventory APIs or read-only SQL on the OMS database."
            ),
        ),
        Page(
            id="inventory_errors",
            title="Inventory Errors",
            purpose=(
                "Investigate why inventory updates, adjustments or reservations failed, using the "
                "reprocess error table, read-only SQL and the knowledge graph."
            ),
        ),
    )
}
