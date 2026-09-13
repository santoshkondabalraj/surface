"""MCP tool for fetching Event template schemas."""
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)

# Base path for XSD schemas
SCHEMA_BASE_PATH = Path("D:/opt/IBM/xapidocs/api_javadocs/XSD/HTML")


def register_event_templates_tool(mcp):
    """Register get_event_templates tool for fetching Event template details."""

    @mcp.tool()
    def get_event_templates(event_name: str) -> Dict[str, Any]:
        """Fetch Event template and data structure schemas.

        Use this AFTER retrieve_skills_tool identifies Events published by an API.
        This tool provides detailed information about the event structure, data published, and how to subscribe.

        ## WHEN TO USE
        - After retrieve_skills_tool returns a list of Events published by an API
        - You need to understand what data is included in an event
        - You need to build event handlers or subscribers for events
        - Designing integrations that react to events

        ## EXAMPLE FLOW
        1. retrieve_skills_tool("reserveItemInventory events raised")
           → Returns: RESERVATION_CHANGE, EXTERNAL_DEMAND_CHANGE, CAPACITY_CHANGE
        2. get_event_templates("INV_INVENTORY_CHANGE.RESERVATION_CHANGE")
           → Returns: Event structure, data format, publishing rules
        3. Use the schema to build event handlers

        ## WHAT YOU'LL GET
        - Event structure: Fields and data types in the event payload
        - Data format: XML structure, attributes, nested elements
        - Publishing conditions: When the event is published
        - Related documentation: Key data links, configuration requirements
        - Template support: Whether the event supports custom templates

        ## SUCCESS SIGNAL ✓
        Response has "success": true AND "schema_found": true

        ## FAILURE MODE ❌
        "success": false OR "schema_found": false → Check event name or use retrieve_skills_tool

        ## COST PROFILE
        - Latency: <50ms (local file read)
        - Tokens: ~500-1000
        - Use when building event-driven integrations

        Args:
            event_name: Event name (e.g., "INV_INVENTORY_CHANGE.RESERVATION_CHANGE", "INV_CAPACITY_CHANGE.ON_STD_CAPACITY_FILLED")

        Returns:
            {
              "success": true,
              "event_name": "INV_INVENTORY_CHANGE.RESERVATION_CHANGE",
              "schema": {...},
              "documentation": "...",
              "file_path": "..."
            }
        """
        try:
            result = {
                "success": False,
                "event_name": event_name,
                "schema_found": False,
                "schema": None,
                "documentation": None,
                "file_path": None,
            }

            # Build file path for event template
            # Try multiple naming patterns: event names can use dots, underscores, or mixed case
            file_patterns = _get_event_file_patterns(event_name)

            found_file = None
            for pattern in file_patterns:
                candidate = SCHEMA_BASE_PATH / f"{pattern}.html"
                if candidate.exists():
                    found_file = candidate
                    break

            if not found_file:
                result["error"] = f"Event template not found for {event_name}"
                result["checked_paths"] = [str(SCHEMA_BASE_PATH / f"{p}.html") for p in file_patterns]
                result["suggestion"] = "Check event name spelling or verify template files are available"
                return result

            # Read the template file
            try:
                with open(found_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                    result["schema"] = {
                        "file": str(found_file),
                        "length": len(content),
                        "preview": content[:500],  # First 500 chars as preview
                        "parsed": _parse_event_template(content)
                    }
                    result["file_path"] = str(found_file)
                    result["schema_found"] = True
            except Exception as e:
                logger.warning(f"Failed to read event template for {event_name}: {e}")
                result["schema"] = {"error": str(e)}
                return result

            result["success"] = True
            result["documentation"] = f"Event Template: {event_name}\nTemplate File: {found_file.name}\nStructure: Event data published when triggered"

            return result

        except Exception as e:
            logger.error(f"Error fetching event template for {event_name}: {e}", exc_info=True)
            return {
                "success": False,
                "event_name": event_name,
                "error": str(e),
            }


def _get_event_file_patterns(event_name: str) -> List[str]:
    """Generate possible file naming patterns for event templates.

    Event naming patterns vary, so try multiple variations:
    - Dots to underscores: INV_INVENTORY_CHANGE.RESERVATION_CHANGE → INV_INVENTORY_CHANGE_RESERVATION_CHANGE
    - Original with dots: INV_INVENTORY_CHANGE.RESERVATION_CHANGE
    - lowercase: inv_inventory_change_reservation_change
    - With additional suffixes

    Returns list of patterns to try (in priority order).
    """
    patterns = []

    # Pattern 1: Replace dots with underscores (most common)
    patterns.append(event_name.replace(".", "_"))

    # Pattern 2: Keep as-is
    patterns.append(event_name)

    # Pattern 3: Lowercase version
    patterns.append(event_name.lower())

    # Pattern 4: Lowercase with dots replaced
    patterns.append(event_name.lower().replace(".", "_"))

    # Pattern 5: With underscore prefix
    safe_name = event_name.replace(".", "_")
    patterns.append(f"{safe_name}_template")
    patterns.append(f"{safe_name}_data")

    return list(dict.fromkeys(patterns))  # Remove duplicates while preserving order


def _parse_event_template(html_content: str) -> Dict[str, Any]:
    """Extract structured information from event template HTML file.

    This is a simplified parser - in production, use an HTML parser library.
    """
    try:
        result = {
            "has_documentation": "<!DOCTYPE" in html_content or "<html" in html_content.lower(),
            "elements": [],
            "attributes": [],
        }

        # Look for XML/DTD patterns
        if "<?xml" in html_content or "<!DOCTYPE" in html_content:
            result["has_xml_definition"] = True

        # Look for common element patterns
        import re
        elements = re.findall(r'<(\w+)[^>]*>', html_content)
        result["elements"] = list(set(elements))[:15]  # Top 15 unique elements

        # Look for attribute patterns
        attributes = re.findall(r'(\w+)=', html_content)
        result["attributes"] = list(set(attributes))[:10]  # Top 10 unique attributes

        # Look for common content keywords
        keywords = []
        if "template" in html_content.lower():
            keywords.append("has_template")
        if "namespace" in html_content.lower() or "xmlns" in html_content.lower():
            keywords.append("has_namespace")
        if "optional" in html_content.lower():
            keywords.append("has_optional_fields")
        if "required" in html_content.lower():
            keywords.append("has_required_fields")

        result["content_keywords"] = keywords

        return result
    except Exception as e:
        logger.warning(f"Error parsing event template: {e}")
        return {"error": str(e)}
