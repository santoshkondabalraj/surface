import os
from pathlib import Path

# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./data/tastemaker.db"
)

# SQLite or Postgres connection string
# SQLite example: sqlite:///./data/tastemaker.db
# Postgres example: postgresql://user:pass@localhost/tastemaker

DB_ECHO = os.getenv("DB_ECHO", "False").lower() == "true"

# Ensure data directory exists for SQLite
if DATABASE_URL.startswith("sqlite"):
    db_path = Path(DATABASE_URL.replace("sqlite:///", ""))
    db_path.parent.mkdir(parents=True, exist_ok=True)

# Checkpoint settings
CHECKPOINT_TTL_DAYS = int(os.getenv("CHECKPOINT_TTL_DAYS", "30"))
APPROVAL_REQUEST_TTL_DAYS = int(os.getenv("APPROVAL_REQUEST_TTL_DAYS", "30"))

# Code generation settings
CODE_GEN_SANDBOX_DIRS = os.getenv(
    "CODE_GEN_SANDBOX_DIRS",
    "D:/Tastemaker,C:/Users/HomePC/Desktop"
).split(",")

# File paths. Defaults target local dev; containers override via env (see docker-compose.yml / Dockerfile).
MCP_ROOT = Path(__file__).resolve().parent

# Bundled schema/skill data (in the image under /app/data/xsd_schemas)
SCHEMA_DATA_DIR = Path(os.getenv("SCHEMA_DATA_DIR", str(MCP_ROOT / "data" / "xsd_schemas")))
API_SCHEMAS_FILE = SCHEMA_DATA_DIR / "api_schemas.json"
XML_EXAMPLES_FILE = SCHEMA_DATA_DIR / "xml_examples.json"
SKILL_CHUNKS_FILE = Path(os.getenv("SKILL_CHUNKS_FILE", str(MCP_ROOT / "data" / "skill_chunks_all.json")))

# Mounted IBM xapidocs (read-only in containers; /mnt/xapidocs)
IBM_XAPIDOCS_DIR = Path(os.getenv("IBM_XAPIDOCS_DIR", str(MCP_ROOT.parent / "xapidocs")))
XSD_HTML_DIR = IBM_XAPIDOCS_DIR / "api_javadocs" / "XSD" / "HTML"
