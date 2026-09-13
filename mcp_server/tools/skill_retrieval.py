"""MCP tool for skill retrieval via Pinecone hybrid search."""

from typing import Any
from mcp.server.mcpserver import MCPServer
from .pinecone_skills import get_skills_manager


async def retrieve_skills(
    user_query: str,
    workstream: str | None = None,
    conversation_history: list[str] | None = None
) -> dict[str, Any]:
    """
    Retrieve relevant skills using semantic search with optional workstream filtering.

    Args:
        user_query: The user's question or request
        workstream: Optional - "Inventory Management" to filter, None for all APIs
        conversation_history: Optional list of recent conversation messages for context

    Returns:
        Structured result with domain, top skills, and relevance scores
    """
    manager = get_skills_manager()
    result = await manager.hybrid_search(user_query, workstream, conversation_history, top_k=5)

    return {
        "domain_detected": result.domain_detected,
        "domain_confidence": result.domain_confidence,
        "context_guide": result.context_guide,
        "top_skills": result.top_skills,
        "re_ranking_applied": result.re_ranking_applied,
        "validation_status": result.validation_status,
        "alternatives": result.alternatives
    }


def register_skill_retrieval_tool(mcp: MCPServer) -> None:
    """Register the retrieve_skills tool with the MCP server."""

    @mcp.tool()
    async def retrieve_skills_tool(
        user_query: str,
        workstream: str | None = None,
        conversation_history: list[str] | None = None
    ) -> dict[str, Any]:
        """Retrieve inventory API documentation using semantic search over hierarchical vectors.

        YOU decide which scope to search by passing workstream:
        - workstream="Inventory Management": Search only inventory APIs (358 vectors)
        - workstream=None: Search all available APIs (pure semantic ranking, no filter)

        This tool searches a hierarchical vector architecture:
        - 78 parent vectors (full API specifications with enriched metadata)
        - 280 child vectors (organized by aspect):
          * canonical (78): API descriptions + keywords + user exits
          * method_signature (78): Java interface + parameter details
          * pre_conditions (49): What must be true before calling the API
          * post_conditions (52): What the API guarantees will happen
          * user_exits (23): Extensibility points where you can hook in
          * events_raised (6): Events the API publishes

        When child vectors match your query, parent vectors are automatically fetched,
        so you get both the specific match AND full API context.

        Use when you need:
        - API names and descriptions (e.g., "getATP", "checkAvailability")
        - Prerequisites/outcomes (what must be true before/after calling)
        - Events an API triggers or publishes
        - User exits (extensibility points) an API supports
        - Parameter signatures and method details
        - Any combination of business concepts and API capabilities

        Args:
            user_query: Your question about APIs
            workstream: Optional - "Inventory Management" to filter search, None for all APIs (default: None)
            conversation_history: Recent messages for context (last 3-5 messages)

        Returns:
            {
              "domain_detected": "Inventory Management",
              "domain_confidence": 0.95,
              "top_skills": [
                {
                  "id": "inv-checkAvailability-pre_conditions",
                  "api_names": ["checkAvailability"],
                  "relevance_score": 1.849,
                  "confidence": 0.95,
                  "keywords": ["user-extensible"],
                  "hierarchical_meta": {
                    "api_name": "checkAvailability",
                    "is_parent": false,
                    "aspect": "pre_conditions",
                    "parent_id": "inv-checkAvailability-parent",
                    "canonical_description": "Checks availability of a specific item for a given shipnode...",
                    "aspects_available": "canonical method_signature user_exits",
                    "aspect_count": 3
                  }
                },
                {
                  "id": "inv-checkAvailability-parent",
                  "api_names": ["checkAvailability"],
                  "relevance_score": 1.720,
                  "confidence": 0.9,
                  "keywords": ["user-extensible"],
                  "hierarchical_meta": {
                    "api_name": "checkAvailability",
                    "is_parent": true,
                    "aspect": "",
                    "canonical_description": "Checks availability of a specific item for a given shipnode...",
                    "aspects_available": "canonical method_signature user_exits",
                    "aspect_count": 3
                  }
                },
                ...
              ],
              "re_ranking_applied": "semantic_match + workstream_boost + confidence_multiplier",
              "validation_status": ""
            }
        """
        return await retrieve_skills(user_query, workstream, conversation_history)

    print("Registered tool: retrieve_skills_tool")
