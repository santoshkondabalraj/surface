"""MCP tool for Sterling Technical Framework RAG-based guidance."""
import logging
import time
from typing import Any, Dict

from mcp.server.mcpserver import MCPServer

from rag.retriever import retrieve, verify_index

logger = logging.getLogger(__name__)


def register_sterling_framework_guide(mcp: MCPServer) -> None:
    """Register sterling_framework_guide tool with MCP server."""

    @mcp.tool()
    def sterling_framework_guide(
        query: str,
        context_type: str = "all"
    ) -> Dict[str, Any]:
        """Retrieve Sterling implementation patterns and technical guidance from documentation.

        This tool searches 800 pages of Sterling technical documentation for implementation
        guidance, best practices, UI workflows, configuration examples, and troubleshooting.

        ## WHAT THIS TOOL DOES WELL ✓
        - Implementation patterns: "How do I set up drop-ship inventory?"
        - Configuration guidance: "What's the recommended sourcing rule setup?"
        - UI walkthroughs: "Where do I configure ATP checking?"
        - Best practices: "Common mistakes in inventory setup?"
        - Scenario guidance: "How to handle multi-node reservation?"
        - Troubleshooting: "How to diagnose order stuck in status 1400?"
        - Workflow diagrams: "Show the order fulfillment process"

        ## WHAT THIS TOOL DOES POORLY ✗
        - Table schemas: "What columns are in YFS_INVENTORY?" → Use query_kg instead
        - API→table lineage: "Which APIs read YFS_INVENTORY?" → Use query_kg instead
        - Raw API specs: "What parameters does reserveItemInventory take?" → Use retrieve_skills_tool
        - Actual data: "Show me sourcing rules in my DB" → Use execute_sql_query
        - Entity definitions: "What is status 1400?" → Use query_kg (has relationship context)

        ## WHEN TO CHOOSE THIS TOOL
        After you've identified relevant APIs/entities (via query_kg or retrieve_skills_tool),
        use this to understand HOW to implement them, not WHAT they are structurally.

        Example decision flow Claude would make:
        - "How to implement drop-ship?" → sterling_framework_guide (implementation guidance)
        - "What columns?" → query_kg (schema answer)
        - "What APIs exist?" → retrieve_skills_tool (API discovery) or query_kg (lineage)
        - "Show me actual data" → execute_sql_query (live verification)

        ## COST PROFILE
        - Latency: 600-800ms (hybrid search + cross-encoder reranking is slower)
        - Tokens: 1000-2000 per response (comprehensive context-heavy results)
        - Query embedding cached (LRU 256) so repeat queries faster
        - Use when: Implementation guidance is more important than speed

        Args:
            query: Implementation or patterns question (e.g., "How do I set up ATP checking?")
            context_type: Filter results: "all" (default) | "text" | "table" | "image" | "example"

        Returns:
            {
              "success": true,
              "query": "...",
              "documents": [
                {
                  "chunk_id": "...",
                  "content": "...",
                  "doc_name": "5-6T825 Extending...",
                  "lesson": "User Exits",
                  "section": "Creating a User Exit",
                  "page": "5-23",
                  "content_type": "text|table|image|mixed",
                  "relevance_score": 0.89
                }
              ],
              "total_documents": 5,
              "retrieval_latency_ms": 742
            }
        """
        start_time = time.time()

        try:
            # Validate input
            if not query or len(query.strip()) < 3:
                return {
                    "success": False,
                    "error": "Query too short (minimum 3 characters)",
                    "documents": []
                }

            # Retrieve documents
            retrieved_docs = retrieve(query=query, top_k=10)

            # Filter by content type if specified
            if context_type != "all":
                retrieved_docs = [
                    doc for doc in retrieved_docs
                    if doc.get("metadata", {}).get("content_type", "").startswith(context_type)
                ]

            if not retrieved_docs:
                return {
                    "success": False,
                    "error": "No relevant documents found in Sterling framework corpus",
                    "documents": [],
                    "query": query,
                    "context_type": context_type
                }

            # Format response
            formatted_docs = []
            for doc in retrieved_docs[:5]:  # Top 5 results
                formatted_docs.append({
                    "chunk_id": doc.get("chunk_id", ""),
                    "content": doc.get("content", "")[:1000],  # Truncate to 1000 chars for readability
                    "doc_name": doc.get("metadata", {}).get("doc_name", ""),
                    "lesson": doc.get("metadata", {}).get("lesson", ""),
                    "section": doc.get("metadata", {}).get("section", ""),
                    "page": doc.get("metadata", {}).get("page", ""),
                    "content_type": doc.get("metadata", {}).get("content_type", "text"),
                    "relevance_score": doc.get("rerank_score", doc.get("dense_score", 0.0))
                })

            latency_ms = int((time.time() - start_time) * 1000)

            return {
                "success": True,
                "query": query,
                "context_type": context_type,
                "documents": formatted_docs,
                "total_documents": len(formatted_docs),
                "retrieval_latency_ms": latency_ms
            }

        except Exception as e:
            logger.error(f"[sterling_framework_guide] Error: {e}", exc_info=True)
            return {
                "success": False,
                "query": query,
                "error": str(e),
                "documents": [],
                "error_type": type(e).__name__
            }
