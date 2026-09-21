"""
User Exit (UE) Implementation Loader Service

Loads example UE implementations and user exit name mappings to provide
customer-specific implementation patterns to Claude during code generation.
"""

import csv
import os
import json
from pathlib import Path
from typing import Dict, List, Optional


class UEImplementationLoader:
    """Loads and manages User Exit implementation examples and mappings."""

    def __init__(self):
        self.base_dir = Path(__file__).parent.parent.parent
        self.implementation_config_dir = self.base_dir / "implementation_config"
        self.ue_names_csv = self.base_dir / "mcp_server" / "data" / "user_exit_names.csv"

        self.implementations: Dict[str, str] = {}
        self.ue_name_mappings: Dict[str, str] = {}
        self._load_implementations()
        self._load_ue_names()

    def _load_implementations(self) -> None:
        """Load all Java UE implementation files from implementation_config folder."""
        if not self.implementation_config_dir.exists():
            print(f"Warning: implementation_config directory not found at {self.implementation_config_dir}")
            return

        for java_file in self.implementation_config_dir.glob("*.java"):
            try:
                with open(java_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    # Extract class name from filename (remove .java)
                    class_name = java_file.stem
                    self.implementations[class_name] = content
                    print(f"Loaded UE implementation: {class_name}")
            except Exception as e:
                print(f"Error loading {java_file}: {e}")

    def _load_ue_names(self) -> None:
        """Load User Exit name mappings from CSV."""
        if not self.ue_names_csv.exists():
            print(f"Warning: user_exit_names.csv not found at {self.ue_names_csv}")
            return

        try:
            with open(self.ue_names_csv, "r", encoding="utf-8") as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    # Map USER_EXIT_NAME (full interface path) to USER_EXIT_KEY
                    if row.get("USER_EXIT_NAME"):
                        ue_key = row.get("USER_EXIT_KEY", "").strip()
                        ue_name = row.get("USER_EXIT_NAME", "").strip()
                        if ue_name:
                            self.ue_name_mappings[ue_name] = ue_key

                print(f"Loaded {len(self.ue_name_mappings)} UE name mappings from CSV")

                # Log some examples for debugging
                example_ues = list(self.ue_name_mappings.keys())[:3]
                for ue in example_ues:
                    print(f"  Example: {ue} → {self.ue_name_mappings[ue]}")
        except Exception as e:
            print(f"Error loading user_exit_names.csv: {e}")

    def get_implementation(self, class_name: str) -> Optional[str]:
        """
        Get a specific implementation by class name.

        Args:
            class_name: The implementation class name (e.g., 'YPMGetItemPriceUEWCIntegrationImpl')

        Returns:
            The Java code content, or None if not found
        """
        return self.implementations.get(class_name)

    def get_all_implementations(self) -> Dict[str, str]:
        """Get all loaded implementations."""
        return self.implementations.copy()

    def get_ue_name_mapping(self, ue_interface: str) -> Optional[str]:
        """
        Get the user exit key for a given interface name.

        Args:
            ue_interface: The full interface class name

        Returns:
            The user exit key (USER_EXIT_KEY), or None if not found
        """
        return self.ue_name_mappings.get(ue_interface)

    def find_implementations_for_interface(self, interface_name: str) -> List[str]:
        """
        Find implementation class names that implement the given interface.

        Args:
            interface_name: The interface name (e.g., 'YPMGetItemPriceUE')

        Returns:
            List of implementation class names that implement this interface
        """
        matching_implementations = []
        for class_name, code_content in self.implementations.items():
            # Look for "implements InterfaceName" in the code
            if f"implements {interface_name}" in code_content:
                matching_implementations.append(class_name)
        return matching_implementations

    def get_context_for_generation(self, user_exit_interface: str) -> str:
        """
        Generate a context string with relevant example implementations for Claude.

        Args:
            user_exit_interface: The UE interface to implement (e.g., 'YPMValidateCouponUE')

        Returns:
            Formatted context string with example implementations
        """
        # Find matching implementations
        matching_impls = self.find_implementations_for_interface(user_exit_interface)

        if not matching_impls:
            return ""

        context_parts = [
            f"\n## Customer UE Implementation Examples",
            f"\nFor interface `{user_exit_interface}`, the following examples are available:",
            ""
        ]

        for impl_class_name in matching_impls:
            impl_code = self.get_implementation(impl_class_name)
            if impl_code:
                context_parts.append(f"\n### Example: {impl_class_name}")
                context_parts.append(f"```java\n{impl_code}\n```")

        return "\n".join(context_parts)

    def to_json(self) -> str:
        """Export implementation metadata to JSON."""
        metadata = {
            "implementations": list(self.implementations.keys()),
            "ue_name_mappings": self.ue_name_mappings,
            "total_implementations": len(self.implementations),
            "total_mappings": len(self.ue_name_mappings)
        }
        return json.dumps(metadata, indent=2)


# Global instance for use throughout the MCP server
_loader_instance: Optional[UEImplementationLoader] = None


def get_ue_loader() -> UEImplementationLoader:
    """Get or create the singleton UE implementation loader."""
    global _loader_instance
    if _loader_instance is None:
        _loader_instance = UEImplementationLoader()
    return _loader_instance