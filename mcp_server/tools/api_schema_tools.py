"""MCP tools for API schema lookup and validation."""
import json
import logging
from typing import Dict, List, Any, Optional
from tools.schema_cache import get_schema_cache

logger = logging.getLogger(__name__)


def register_api_schema_tools(mcp):
    """Register get_api_schema and refine_api_query_with_schema tools."""

    schema_cache = get_schema_cache()

    @mcp.tool()
    def get_api_schema(api_name: str, schema_type: str = "output") -> Dict[str, Any]:
        """Optional: Fetch raw API schema for field reference. Use ONLY if exploring field names.

        ⚠️ IMPORTANT: This tool is OPTIONAL. Most queries should use refine_api_query_with_schema
        which includes built-in field exploration (Step 1). Only use this if you need the raw schema.

        ## WHEN TO USE (Rare Cases)
        - You want to manually inspect the schema structure
        - You're building complex nested queries and need to verify element names
        - You're trying to understand relationships between elements

        ## WHEN NOT TO USE (Most Cases)
        - ❌ Before calling refine_api_query_with_schema — refine has built-in exploration
        - ❌ To pre-populate desired_output_fields for refine — let refine handle discovery
        - ❌ As a prerequisite — it's optional, not mandatory

        ## ALTERNATIVE (Recommended)
        Call refine_api_query_with_schema(api_name, step_1_with_empty_fields) instead.
        This gives you field documentation AND validation in one call.

        ## WHAT YOU'LL GET
        - Root element name
        - Element count (usually 30-100+ available elements)
        - Sample elements with type, attributes, documentation
        - Complex types and their children

        ## SUCCESS SIGNAL ✓
        Response has "success": true AND "element_count" > 0

        ## FAILURE MODE ❌
        "success": false → API name is wrong
        Fallback: Use one of the "available_apis" suggestions or call retrieve_skills_tool

        ## COST PROFILE
        - Latency: <100ms (schema cache lookup)
        - Tokens: ~300-500
        - Use sparingly: Only for schema exploration, not workflow

        Args:
            api_name: Sterling API name (e.g., "getOrderList", "checkAvailability")
            schema_type: "input" or "output" - which schema to retrieve

        Returns:
            {
              "success": true,
              "element_count": 37,
              "elements": [{name, type, attributes}, ...],
              "complex_types": [{name, children}, ...]
            }
        """
        # Map unprefixed API names to prefixed versions
        # Try common prefixes: INV_, OM_, YFS_, etc.
        lookup_name = api_name

        if not api_name.startswith(("INV_", "OM_", "YFS_", "SCM_")):
            # Try with INV_ prefix first (most common for inventory APIs)
            prefixed_variants = [
                f"INV_{api_name}",
                f"OM_{api_name}",
                f"OMP_{api_name}",
                f"YFS_{api_name}",
                f"SCM_{api_name}",
            ]

            # Check which variant exists in schema cache
            for variant in prefixed_variants:
                if schema_cache.get_schema(variant, schema_type):
                    lookup_name = variant
                    break

        schema = schema_cache.get_schema(lookup_name, schema_type)

        if not schema:
            return {
                "success": False,
                "error": f"Schema not found for {api_name} ({schema_type})",
                "tried_lookup": lookup_name,
                "available_apis": schema_cache.list_apis()[:20],
                "hint": "Use one of the available APIs above, or check the name spelling",
            }

        root_element = schema.get("root_element", "Unknown")
        elements = schema.get("elements", {})
        complex_types = schema.get("complex_types", {})

        # Build summary
        element_summary = []
        for elem_name, elem_info in list(elements.items())[:30]:
            elem_data = {
                "name": elem_name,
                "type": elem_info.get("type", ""),
                "min_occurs": elem_info.get("min_occurs", "1"),
                "max_occurs": elem_info.get("max_occurs", "1"),
                "description": elem_info.get("annotation", ""),
            }

            # Include attributes with their documentation
            attributes = elem_info.get("attributes", {})
            if attributes:
                elem_data["attributes"] = []
                for attr_name, attr_info in list(attributes.items())[:10]:
                    elem_data["attributes"].append({
                        "name": attr_name,
                        "type": attr_info.get("type", ""),
                        "use": attr_info.get("use", "optional"),
                        "documentation": attr_info.get("annotation", ""),
                    })

            element_summary.append(elem_data)

        complex_type_summary = []
        for type_name, type_info in list(complex_types.items())[:20]:
            type_data = {
                "name": type_name,
                "children": list(type_info.get("children", {}).keys()),
                "description": type_info.get("annotation", ""),
            }

            # Include attributes with their documentation
            attributes = type_info.get("attributes", {})
            if attributes:
                type_data["attributes"] = []
                for attr_name, attr_info in list(attributes.items())[:15]:
                    type_data["attributes"].append({
                        "name": attr_name,
                        "type": attr_info.get("type", ""),
                        "use": attr_info.get("use", "optional"),
                        "documentation": attr_info.get("annotation", ""),
                    })

            complex_type_summary.append(type_data)

        return {
            "success": True,
            "api_name": api_name,
            "schema_type": schema_type,
            "root_element": root_element,
            "element_count": len(elements),
            "complex_type_count": len(complex_types),
            "elements": element_summary,
            "complex_types": complex_type_summary,
            "hint": "Use these elements and attributes to specify desired_output_fields in refine_api_query_with_schema",
        }

    @mcp.tool()
    def refine_api_query_with_schema(
        api_name: str,
        user_request: str,
        desired_filters: List[str] = None,
        desired_output_fields: List[str] = None,
        api_documentation: str = "",
    ) -> Dict[str, Any]:
        """Validate fields and build request/output XML for a Sterling API via a MANDATORY
        two-step flow.
        
        STEP 1 (exploration): call with desired_filters=[] and desired_output_fields=[].
          Returns input_xml_example, output_xml_example, field_documentation, guidance
          (the full set of available fields).
        STEP 2 (refinement): call again with the specific fields chosen from Step 1.
          Returns validated_input_xml + template_xml (minimal) and field_validation.
          Proceed to call_oms_api only when status == "valid".
        
        desired_filters accepts element names (e.g. "GetATP", "ItemFilter") and attribute
        names (e.g. "ItemID", "OrganizationCode"); placement is handled automatically.
        
        Args:
            api_name: Sterling API name (e.g. "getATP", "getOrderList").
            user_request: user's business request (context).
            desired_filters: input filters. Step 1: []/None ; Step 2: e.g. ["ItemID"].
            desired_output_fields: output fields. Step 1: []/None ; Step 2: e.g. ["Item"].
            api_documentation: optional supplemental docs.
        
        Returns Step 1: {mode:'exploration', input_xml_example, output_xml_example,
          field_documentation, guidance}.
        Returns Step 2: {mode:'refinement', status:'valid|partial|invalid',
          validated_input_xml, template_xml, field_validation, invalid_fields, next_step}.
        """

        # Map unprefixed API names to prefixed versions
        lookup_name = api_name

        if not api_name.startswith(("INV_", "OM_", "OMP_", "YFS_", "SCM_")):
            # Try common prefixes
            prefixed_variants = [
                f"INV_{api_name}",
                f"OM_{api_name}",
                f"OMP_{api_name}",
                f"YFS_{api_name}",
                f"SCM_{api_name}",
            ]

            # Check which variant exists in schema cache
            for variant in prefixed_variants:
                if schema_cache.get_schema(variant, "input"):
                    lookup_name = variant
                    break

        # Get both input and output schemas
        input_schema = schema_cache.get_schema(lookup_name, "input")
        output_schema = schema_cache.get_schema(lookup_name, "output")

        if not input_schema or not output_schema:
            return {
                "success": False,
                "status": "invalid",
                "error": f"Schema not found for {api_name}",
                "tried_lookup": lookup_name,
                "available_apis": schema_cache.list_apis()[:20],
            }

        # STEP 1: Exploration mode (no fields specified yet)
        if not desired_filters and not desired_output_fields:
            output_xml_example = schema_cache.get_xml_example(lookup_name, "output")
            input_xml_example = schema_cache.get_xml_example(lookup_name, "input")

            # Build field documentation from output schema with attribute info
            output_elements = output_schema.get("elements", {})
            field_docs = {}
            for elem_name, elem_info in list(output_elements.items())[:50]:
                elem_doc = {
                    "documentation": elem_info.get("annotation", "No documentation"),
                    "type": elem_info.get("type", ""),
                }
                # Include attributes if present
                attributes = elem_info.get("attributes", {})
                if attributes:
                    elem_doc["attributes"] = {
                        attr_name: {
                            "documentation": attr_info.get("annotation", ""),
                            "type": attr_info.get("type", ""),
                        }
                        for attr_name, attr_info in list(attributes.items())[:20]
                    }
                field_docs[elem_name] = elem_doc

            input_elements = input_schema.get("elements", {})
            input_attr_map = _build_element_attribute_map(input_elements)

            return {
                "success": True,
                "api_name": api_name,
                "mode": "exploration",
                "message": "Examine the output_xml_example below and choose which fields are relevant for the user's request.",
                "input_xml_example": input_xml_example or "<!-- XML example not available -->",
                "output_xml_example": output_xml_example or "<!-- XML example not available -->",
                "field_documentation": field_docs,
                "guidance": (
                    "ELEMENT vs ATTRIBUTE DISTINCTION:\n"
                    "- ELEMENTS: Nested tags like <Item><AvailableToPromiseInventory><Supplies/></AvailableToPromiseInventory></Item>\n"
                    "- ATTRIBUTES: Properties on tags like <GetATP ItemID='' OrganizationCode=''/>\n\n"
                    "STEP-BY-STEP:\n"
                    "1. Look at the output_xml_example structure above. Note which are nested elements vs attributes.\n"
                    "2. For input: identify attributes needed (e.g., ItemID, OrganizationCode)\n"
                    "3. For output: identify elements you want returned (e.g., Item, AvailableToPromiseInventory)\n"
                    "4. Call refine_api_query_with_schema again with both:\n"
                    "   - desired_filters: input fields (can be both element names and attribute names)\n"
                    "   - desired_output_fields: exact element names from the XML structure\n"
                    "5. This will return a minimal template_xml with only your chosen fields"
                ),
                "all_available_output_fields": list(output_elements.keys())[:100],
                "input_attributes_by_element": input_attr_map,
                "hint": "For 'Get current available inventory': consider fields like AvailableToPromiseInventory, Supplies, Demands, Supply quantities",
            }

        # STEP 2: Refinement mode (fields specified)
        desired_filters = desired_filters or []
        desired_output_fields = desired_output_fields or []

        # Validate input filters
        input_elements = input_schema.get("elements", {})
        filter_validation = {}
        attributes_map = _build_element_attribute_map(input_elements)

        for filter_name in desired_filters:
            if filter_name in input_elements:
                # It's a top-level element
                filter_info = input_elements[filter_name]
                attributes = filter_info.get("attributes", {})
                annotation = filter_info.get("annotation", "")

                filter_validation[filter_name] = {
                    "valid": True,
                    "field_type": "element",
                    "type": filter_info.get("type", ""),
                    "attributes": list(attributes.keys()),
                    "documentation": annotation,
                    "qry_type": _get_default_qry_type(filter_name),
                }
            else:
                # Check if it's an attribute of any element
                parent_element = _check_if_attribute(filter_name, input_elements)
                if parent_element:
                    # It's an attribute of a parent element
                    filter_validation[filter_name] = {
                        "valid": True,
                        "field_type": "attribute",
                        "parent_element": parent_element,
                        "documentation": f"Attribute of {parent_element} element",
                        "qry_type": _get_default_qry_type(filter_name),
                    }
                else:
                    # Not found anywhere
                    filter_validation[filter_name] = {
                        "valid": False,
                        "reason": f"Filter '{filter_name}' not found in input schema",
                        "hint": f"Available elements: {', '.join(list(input_elements.keys())[:10])}. Attributes are available for: {', '.join(attributes_map.keys())}",
                        "available_filters": list(input_elements.keys())[:20],
                        "attributes_by_element": attributes_map,
                    }

        # Validate output fields
        output_elements = output_schema.get("elements", {})
        output_validation = {}

        for field in desired_output_fields:
            # Handle nested notation
            parts = field.split(".")
            root_field = parts[0]

            if root_field in output_elements:
                output_elem = output_elements[root_field]
                annotation = output_elem.get("annotation", "")

                output_validation[field] = {
                    "valid": True,
                    "location": field,
                    "type": output_elem.get("type", ""),
                    "documentation": annotation,
                }
            else:
                output_validation[field] = {
                    "valid": False,
                    "reason": f"Field '{field}' not found in output schema",
                    "available_fields": list(output_elements.keys())[:20],
                }

        # Check if all validations passed
        all_filters_valid = all(v["valid"] for v in filter_validation.values()) if filter_validation else True
        all_fields_valid = all(v["valid"] for v in output_validation.values()) if output_validation else True
        overall_valid = all_filters_valid and all_fields_valid

        # Build input_xml using actual IBM-documented examples
        input_xml = _build_input_xml(lookup_name, desired_filters, filter_validation, schema_cache)

        # Build template_xml using actual IBM-documented examples
        template_xml = _build_template_xml(
            lookup_name, output_schema, desired_output_fields, output_validation, schema_cache
        )

        return {
            "success": True,
            "api_name": api_name,
            "mode": "refinement",
            "status": "valid" if overall_valid else "partial" if all_filters_valid else "invalid",
            "validated_input_xml": input_xml,
            "template_xml": template_xml,
            "field_validation": {
                "filters": filter_validation,
                "output_fields": output_validation,
                "all_filters_valid": all_filters_valid,
                "all_fields_valid": all_fields_valid,
            },
            "schema_source": "indexed_xsd + actual_ibm_xml_examples",
            "next_step": "call_oms_api" if overall_valid else "Review validation errors above",
            "invalid_fields": [
                f for f, v in {**filter_validation, **output_validation}.items() if not v.get("valid", True)
            ],
        }

    logger.info("[ApiSchemaTools] Registered: get_api_schema, refine_api_query_with_schema")


def _check_if_attribute(filter_name: str, input_elements: Dict[str, Any]) -> Optional[str]:
    """Check if filter_name is an attribute of any element. Returns parent element name or None."""
    for elem_name, elem_info in input_elements.items():
        attrs = elem_info.get("attributes", {})
        if filter_name in attrs:
            return elem_name
    return None


def _build_element_attribute_map(input_elements: Dict[str, Any]) -> Dict[str, List[str]]:
    """Build {element_name: [attr1, attr2, ...]} mapping for all elements with attributes."""
    return {
        elem_name: list(elem_info.get("attributes", {}).keys())
        for elem_name, elem_info in input_elements.items()
        if elem_info.get("attributes")
    }


def _get_default_qry_type(field_name: str) -> str:
    """Get default QryType for a filter field."""
    # Common date/numeric fields
    if any(x in field_name.lower() for x in ["date", "time", "qty", "quantity", "amount"]):
        return "EQ"  # or BETWEEN for date ranges
    return "EQ"  # Default for string fields


def _build_input_xml(api_name: str, desired_filters: List[str], filter_validation: Dict, schema_cache) -> str:
    """Build input XML for call_oms_api using actual IBM-documented examples."""
    # Try to use the actual IBM-documented input XML example
    actual_input_xml = schema_cache.get_xml_example(api_name, "input")
    if actual_input_xml:
        return actual_input_xml

    # Fallback: generate from schema if no example available
    if not desired_filters:
        return "<!-- No filters specified -->"

    # Determine root element from API name
    if api_name.startswith("get"):
        root = api_name.replace("get", "").replace("List", "")
    else:
        root = api_name

    xml_parts = [f"<{root}"]

    for filter_name in desired_filters:
        validation = filter_validation.get(filter_name, {})
        if validation.get("valid"):
            qry_type = validation.get("qry_type", "EQ")
            xml_parts.append(f' {filter_name}QryType="{qry_type}"')
            xml_parts.append(f' {filter_name}=""')

    xml_parts.append(" />")

    return "".join(xml_parts)


def _build_template_xml(
    api_name: str, output_schema: Dict, desired_fields: List[str], output_validation: Dict, schema_cache
) -> str:
    """Build template XML for call_oms_api using actual IBM-documented examples."""
    # Try to use the actual IBM-documented output XML example
    actual_output_xml = schema_cache.get_xml_example(api_name, "output")
    if actual_output_xml:
        return actual_output_xml

    # Fallback: generate from schema if no example available
    root_element = output_schema.get("root_element", "Root")

    # Start with root element
    xml = f"<{root_element}>\n"

    # Determine main record element
    elements = output_schema.get("elements", {})
    main_element = None

    for elem_name in elements.keys():
        if elem_name != root_element:
            main_element = elem_name
            break

    if main_element:
        xml += f'  <{main_element}'

        # Add attributes from desired fields
        valid_fields = [f for f, v in output_validation.items() if v.get("valid")]

        # Add simple attributes
        for field in valid_fields:
            if "." not in field:  # Top-level field
                xml += f' {field}=""'

        xml += " />\n"

    xml += f"</{root_element}>"

    return xml
