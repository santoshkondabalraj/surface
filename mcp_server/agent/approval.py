"""Writes approved generated Java code into the code-generation sandbox folder.

Moved from the frontend's /api/code-approval route so that only the backend writes
files, and only for users with the action:approve_code permission.
"""
import re
from pathlib import Path

from config import CODE_GEN_SANDBOX_DIRS

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)


class ApprovalError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _relative_path(code: str, class_name: str) -> Path:
    """src/<package as folders>/<ClassName>.java, from the code's package declaration."""
    if not _IDENTIFIER.match(class_name):
        raise ApprovalError(400, f"Invalid class name: {class_name!r}")
    match = _PACKAGE.search(code)
    package_parts = match.group(1).split(".") if match else []
    if not all(_IDENTIFIER.match(part) for part in package_parts):
        raise ApprovalError(400, f"Invalid package name: {match.group(1)!r}")
    return Path("src", *package_parts, f"{class_name}.java")


def write_approved_files(files: list[dict]) -> list[dict]:
    sandbox_dirs = [d.strip() for d in CODE_GEN_SANDBOX_DIRS if d.strip()]
    if not sandbox_dirs:
        raise ApprovalError(500, "CODE_GEN_SANDBOX_DIRS is not configured")
    base = Path(sandbox_dirs[0]).resolve()

    planned = []
    for file in files:
        code = file.get("code") or ""
        class_name = file.get("className") or file.get("class_name") or "GeneratedClass"
        relative = _relative_path(code, class_name)
        full_path = (base / relative).resolve()
        if not full_path.is_relative_to(base):
            raise ApprovalError(403, f"Path outside the allowed folder: {full_path}")
        planned.append((full_path, relative, code))

    written = []
    for full_path, relative, code in planned:
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(code, encoding="utf-8")
        written.append({
            "file_path": str(full_path),
            "relative_path": relative.as_posix(),
            "bytes_written": len(code),
        })
    return written
