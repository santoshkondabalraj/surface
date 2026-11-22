"""Orbiter agent service: LLM chat for the website (see agent/). Run: python agent_server.py"""
import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

# Backend settings first (mcp_server/.env); the first file to set a value wins,
# so frontend/.env only fills in anything the backend file doesn't have
load_dotenv(dotenv_path=Path(__file__).parent / ".env")
load_dotenv(dotenv_path=Path(__file__).parent.parent / "frontend" / ".env")
load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

# Own audit file: two processes must not rotate the same log file
os.environ.setdefault("AUTH_LOG_FILE", str(Path(__file__).parent / "logs" / "agent.log"))

from agent.app import app  # noqa: E402  (needs the settings above)

if __name__ == "__main__":
    host = os.getenv("AGENT_HOST", "0.0.0.0")
    port = int(os.getenv("AGENT_PORT", "8002"))
    print(f"\nStarting Orbiter agent service on http://{host}:{port}")
    print("  POST /agent/chat            general chat (orders, query generator, /chat page)")
    print("  POST /agent/{page}/chat     pages: inventory_explorer, stock_availability, inventory_errors")
    print("  POST /agent/code/generate   Code Builder")
    print("  POST /agent/code/approve    administrators only")
    tracing = os.getenv("LANGSMITH_API_KEY") and os.getenv("LANGSMITH_TRACING", "true").lower() != "false"
    print(f"  LangSmith: {'on, project ' + os.getenv('LANGSMITH_PROJECT', 'tastemaker-bot') if tracing else 'off'}")
    print(f"  MCP server: {os.getenv('MCP_SERVER_URL', 'http://localhost:8001')}")
    uvicorn.run(app, host=host, port=port, log_level="info")
