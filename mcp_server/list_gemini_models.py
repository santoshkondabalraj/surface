"""
list_gemini_models.py — print the Gemini models your key can use for
generateContent, so you can set GEMINI_MODEL to a valid one.

Run it on the MCP server (same venv + .env the server uses):
    python list_gemini_models.py

Reads GEMINI_API_KEY / GOOGLE_API_KEY from the environment, or from a .env
file in the current directory. No key is printed.
"""
import os
from pathlib import Path


def _load_key() -> str:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        return key
    env = Path(".env")
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line.startswith(("GEMINI_API_KEY=", "GOOGLE_API_KEY=")):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("No GEMINI_API_KEY / GOOGLE_API_KEY found in env or ./.env")


def main() -> None:
    key = _load_key()
    try:
        from google import genai  # new unified SDK

        print("SDK: google-genai (new)\nModels that support generateContent:")
        client = genai.Client(api_key=key)
        for m in client.models.list():
            acts = list(getattr(m, "supported_actions", None) or [])
            if not acts or "generateContent" in acts:
                print("  ", m.name)
    except ImportError:
        import google.generativeai as genai  # legacy SDK

        print("SDK: google-generativeai (legacy)\nModels that support generateContent:")
        for m in genai.list_models():
            if "generateContent" in m.supported_generation_methods:
                print("  ", m.name)


if __name__ == "__main__":
    main()
