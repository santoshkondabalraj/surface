"""Orbiter agent service: runs the LLM (Claude) for the website.

The website only renders pages and forwards the user's token. This service holds the
prompts and the tool loop, and calls the MCP server with the user's token, so the
MCP server decides which tools are available from the user's role.
"""
