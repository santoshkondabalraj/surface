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
