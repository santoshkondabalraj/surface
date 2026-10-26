"""Orbiter agent service: runs the LLM (Claude) for the UI screens.

The UI only renders screens and forwards the user's token. This service holds the
prompts and the tool loop, and calls the MCP server with the user's token and the
screen name, so the MCP server decides which tools are available.
"""
