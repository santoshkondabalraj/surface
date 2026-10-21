"""MCP tool for fetching User Exit (UE) schema details."""
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

from config import XSD_HTML_DIR

logger = logging.getLogger(__name__)

# Base path for XSD schemas
SCHEMA_BASE_PATH = XSD_HTML_DIR


def register_ue_schemas_tool(mcp):
    """Register get_ue_schemas tool for fetching User Exit details."""

    @mcp.tool()
    def get_ue_schemas(ue_name: str, schema_type: str = "both") -> Dict[str, Any]:
        """Fetch User Exit (UE) input and output schemas.

        Use this AFTER retrieve_skills_tool identifies User Exits attached to an API.
        This tool provides detailed schema information for how to invoke and what to expect from a User Exit.

        ## WHEN TO USE
        - After retrieve_skills_tool returns a list of User Exits for an API
        - You need to understand the input parameters required for a User Exit
        - You need to understand the output structure returned by a User Exit
        - Building integration code that calls a User Exit

        ## EXAMPLE FLOW
        1. retrieve_skills_tool("reserveItemInventory user exits")
           → Returns: INVGetExternalSupplyUE, YCMGetItemDetailsUE
        2. get_ue_schemas("INVGetExternalSupplyUE", "input")
           → Returns: Input schema with required parameters
        3. get_ue_schemas("INVGetExternalSupplyUE", "output")
           → Returns: Output schema with response structure

        ## WHAT YOU'LL GET
        - Input schema: Parameters, types, and constraints for invoking the UE
        - Output schema: Response structure and data types
        - Documentation: How to use the UE, constraints, examples
        - Links: Related documentation files

        ## SUCCESS SIGNAL ✓
        Response has "success": true AND "schema_found": true

        ## FAILURE MODE ❌
        "success": false OR "schema_found": false → Check UE name spelling or use retrieve_skills_tool

        ## COST PROFILE
        - Latency: <50ms (local file read)
        - Tokens: ~500-1000
        - Use when building integrations with User Exits

        Args:
            ue_name: User Exit name (e.g., "INVGetExternalSupplyUE", "YCMGetItemDetailsUE")
            schema_type: "input", "output", or "both" (default: "both")

        Returns:
            {
              "success": true,
              "ue_name": "INVGetExternalSupplyUE",
              "input_schema": {...},
              "output_schema": {...},
              "documentation": "...",
              "file_paths": {"input": "...", "output": "..."}
            }
        """
        try:
            result = {
                "success": False,
                "ue_name": ue_name,
                "schema_found": False,
                "input_schema": None,
                "output_schema": None,
                "documentation": None,
                "file_paths": {},
            }

            # Build file paths for UE schemas
            # Pattern: {PREFIX}_{camelCaseMethod}_input/output.html
            # Examples: YCM_getItemDetailsUE_input.html, INV_getExternalSupplyUE_input.html
            file_patterns = _get_ue_file_patterns(ue_name)

            # Defined up front: the not-found and success paths below read both,
            # even when only one schema type was requested
            input_file = None
            output_file = None

            # Try to read input schema
            if schema_type in ("input", "both"):
                for pattern in file_patterns:
                    candidate = SCHEMA_BASE_PATH / f"{pattern}_input.html"
                    if candidate.exists():
                        input_file = candidate
                        break

                if input_file and input_file.exists():
                    try:
                        with open(input_file, 'r', encoding='utf-8') as f:
                            content = f.read()
                            # Extract key information from HTML (simplified)
                            result["input_schema"] = {
                                "file": str(input_file),
                                "length": len(content),
                                "preview": content[:500],  # First 500 chars as preview
                                "parsed": _parse_html_schema(content, "input")
                            }
                            result["file_paths"]["input"] = str(input_file)
                            result["schema_found"] = True
                    except Exception as e:
                        logger.warning(f"Failed to read input schema for {ue_name}: {e}")
                        result["input_schema"] = {"error": str(e)}

            # Try to read output schema
            if schema_type in ("output", "both"):
                output_file = None
                for pattern in file_patterns:
                    candidate = SCHEMA_BASE_PATH / f"{pattern}_output.html"
                    if candidate.exists():
                        output_file = candidate
                        break

                if output_file and output_file.exists():
                    try:
                        with open(output_file, 'r', encoding='utf-8') as f:
                            content = f.read()
                            result["output_schema"] = {
                                "file": str(output_file),
                                "length": len(content),
                                "preview": content[:500],
                                "parsed": _parse_html_schema(content, "output")
                            }
                            result["file_paths"]["output"] = str(output_file)
                            result["schema_found"] = True
                    except Exception as e:
                        logger.warning(f"Failed to read output schema for {ue_name}: {e}")
                        result["output_schema"] = {"error": str(e)}

            # If no files found, provide guidance
            if not result["schema_found"]:
                result["error"] = f"Schema files not found for {ue_name}"
                result["checked_paths"] = {
                    "input": [f"{p}_input.html" for p in file_patterns],
                    "output": [f"{p}_output.html" for p in file_patterns],
                }
                result["suggestion"] = "Check User Exit name spelling or verify schemas are available"
                return result

            result["success"] = True
            doc_lines = [f"User Exit: {ue_name}"]
            if input_file:
                doc_lines.append(f"Input Schema File: {input_file.name}")
            if output_file:
                doc_lines.append(f"Output Schema File: {output_file.name}")
            result["documentation"] = "\n".join(doc_lines)

            return result

        except Exception as e:
            logger.error(f"Error fetching UE schemas for {ue_name}: {e}", exc_info=True)
            return {
                "success": False,
                "ue_name": ue_name,
                "error": str(e),
            }


def _get_ue_file_patterns(ue_name: str) -> List[str]:
    """Generate possible file naming patterns for UE schemas.

    UE file naming convention: {PREFIX}_{camelCaseMethod}_input/output.html
    Examples:
    - YCMGetItemDetailsUE → YCM_getItemDetailsUE
    - INVGetExternalSupplyUE → INV_getExternalSupplyUE

    Returns list of patterns to try (in priority order).
    """
    patterns = []

    # Pattern 1: Extract known prefixes and convert method to camelCase
    prefixes = ["YCM", "INV", "YFS", "OM", "OMP", "SCM"]

    for prefix in prefixes:
        if ue_name.startswith(prefix):
            method = ue_name[len(prefix):]  # Get part after prefix
            if method:
                # Convert first letter to lowercase if it's uppercase
                method_camel = method[0].lower() + method[1:] if len(method) > 0 else method
                pattern = f"{prefix}_{method_camel}"
                patterns.append(pattern)

    # Pattern 2: Try as-is (in case we don't recognize the prefix)
    patterns.append(ue_name)

    # Pattern 3: Try with underscore before capital letters
    import re
    with_underscores = re.sub(r'([A-Z])', r'_\1', ue_name).lstrip('_')
    if with_underscores != ue_name:
        patterns.append(with_underscores.lower())

    return patterns


def _parse_html_schema(html_content: str, schema_type: str) -> Dict[str, Any]:
    """Extract structured information from HTML schema file.

    This is a simplified parser - in production, use an HTML parser library.
    """
    try:
        # Look for key elements in HTML
        result = {
            "type": schema_type,
            "elements": [],
            "has_documentation": "<!DOCTYPE" in html_content or "<html" in html_content.lower(),
        }

        # Extract common patterns (simplified)
        if "<table" in html_content.lower():
            result["has_table"] = True
            result["table_count"] = html_content.lower().count("<table")

        if "<h1" in html_content.lower() or "<h2" in html_content.lower():
            result["has_headings"] = True

        # Look for common XML element patterns
        import re
        elements = re.findall(r'<(\w+)[^>]*>', html_content)
        result["elements"] = list(set(elements))[:10]  # Top 10 unique elements

        return result
    except Exception as e:
        logger.warning(f"Error parsing HTML schema: {e}")
        return {"error": str(e), "type": schema_type}
