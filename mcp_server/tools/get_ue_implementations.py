"""
MCP Tool: Get UE Implementations

Provides customer-specific User Exit implementation examples for code generation context.
"""

import json
from services.ue_implementation_loader import get_ue_loader


def register_get_ue_implementations(mcp):
    """Register UE-related tools with the MCP server."""

    @mcp.tool()
    def list_available_user_exits() -> dict:
        """
        List ALL available User Exit interfaces that can be implemented.

        This tool shows all UE interfaces from the system's user_exit_names.csv,
        organized by module and indicating which ones have example implementations.

        Use this during the RESEARCH phase to understand what UEs are available
        for your requirement.

        Returns:
            Dictionary containing:
            - total_available: Count of all UE interfaces in the system
            - by_module: UE interfaces grouped by module (ypm, yfs, wms, etc.)
            - with_examples: UE interfaces that have example implementations
            - full_list: Complete listing with metadata
        """
        loader = get_ue_loader()

        # Group UEs by module
        by_module = {}
        for ue_interface in loader.ue_name_mappings.keys():
            # Extract module from interface path (e.g., "com.yantra.ypm.japi.ue.YPMValidateCouponUE" → "ypm")
            parts = ue_interface.split(".")
            module = parts[3] if len(parts) > 3 else "unknown"

            if module not in by_module:
                by_module[module] = []
            by_module[module].append(ue_interface)

        # Find which have examples
        with_examples = {}
        for ue_interface in loader.ue_name_mappings.keys():
            matching_impls = loader.find_implementations_for_interface(ue_interface)
            if matching_impls:
                with_examples[ue_interface] = matching_impls

        result = {
            "total_available": len(loader.ue_name_mappings),
            "with_example_implementations": len(with_examples),
            "by_module": {module: len(ues) for module, ues in by_module.items()},
            "modules": sorted(by_module.keys()),
            "with_examples": with_examples,
            "note": "Call 'get_ue_implementations' with a specific interface name to see example code and patterns"
        }

        return result

    @mcp.tool()
    def get_ue_implementations(
        ue_interface: str = ""
    ) -> dict:
        """
        Get example User Exit implementations for a given interface.

        This tool provides customer-specific implementation patterns to guide code generation.
        Use it during the research phase to understand proven patterns for your UE.

        Args:
            ue_interface: The UE interface name (e.g., 'YPMValidateCouponUE', 'YPMGetItemPriceUE')
                         If empty, returns all available implementations

        Returns:
            Dictionary containing:
            - implementations: List of implementation class names
            - examples: Full code for matching implementations
            - patterns: Key implementation patterns to follow
            - ue_name_mappings: User exit name to key mappings
        """
        loader = get_ue_loader()

        if not ue_interface:
            # Return all available implementations
            result = {
                "total_implementations": len(loader.get_all_implementations()),
                "implementation_classes": list(loader.get_all_implementations().keys()),
                "ue_name_mappings": loader.ue_name_mappings,
                "note": "Call with specific ue_interface to get implementation examples"
            }
            return result

        # Find matching implementations for the interface
        matching_impls = loader.find_implementations_for_interface(ue_interface)

        if not matching_impls:
            return {
                "interface": ue_interface,
                "found": False,
                "message": f"No implementations found for {ue_interface}",
                "available_interfaces": list(set([
                    line.split("implements ")[1].strip()
                    for code in loader.get_all_implementations().values()
                    for line in code.split("\n")
                    if "implements " in line
                ]))
            }

        # Return the implementations with patterns
        examples = {}
        for impl_class in matching_impls:
            code = loader.get_implementation(impl_class)
            examples[impl_class] = code

        result = {
            "interface": ue_interface,
            "found": True,
            "implementations": matching_impls,
            "examples": examples,
            "patterns": {
                "package_structure": "com.yantra.{module}.business.ue.impl",
                "class_naming": "[UEInterfaceShortName]WCIntegrationImpl",
                "interface_implementation": "public class [Name] implements [UEInterface]",
                "method_signature": "public Document [methodName](YFSEnvironment env, Document inXML) throws YFSUserExitException",
                "null_checks": "Use YFCObject.isVoid() and YFCObject.isNull()",
                "logging": "Use YFCLogCategory.instance(ClassName.class)",
                "exception_handling": "Throw YFSUserExitException for user exit errors, YFCException for utility errors",
                "dom_manipulation": "Use YFCDocument and YFCElement from com.yantra.yfc.dom package",
                "context_access": "Cast YFSEnvironment to YFSContext or ClientVersionSupport for context operations"
            },
            "note": "These are proven implementations. Use them as reference patterns, not copy-paste templates."
        }

        return result