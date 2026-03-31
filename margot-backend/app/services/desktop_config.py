import json
from pathlib import Path
from typing import Any, Dict, List, Literal, TypedDict


CONFIG_DIR = Path.home() / ".margot"
CONFIG_PATH = CONFIG_DIR / "desktop_config.json"


DirectoryAccessMode = Literal["read", "read-write"]


class DirectoryAccessEntry(TypedDict):
    path: str
    access: DirectoryAccessMode


def _normalize_directory_access(value: Any) -> List[DirectoryAccessEntry]:
    if not isinstance(value, list):
        return []

    seen = set()
    dirs: List[DirectoryAccessEntry] = []
    for entry in value:
        if isinstance(entry, str):
            item = entry.strip()
            access: DirectoryAccessMode = "read"
        elif isinstance(entry, dict):
            raw_path = entry.get("path")
            item = raw_path.strip() if isinstance(raw_path, str) else ""
            access = "read-write" if entry.get("access") == "read-write" else "read"
        else:
            continue

        if not item:
            continue
        if item in seen:
            continue
        seen.add(item)
        dirs.append({"path": item, "access": access})
    return dirs


def load_desktop_config() -> Dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {"allowedDirectories": []}

    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"allowedDirectories": []}

    return {
        "allowedDirectories": _normalize_directory_access(
            data.get("allowedDirectories", [])
        ),
    }


def load_allowed_directories() -> List[str]:
    return [entry["path"] for entry in load_directory_access_entries()]


def load_directory_access_entries() -> List[DirectoryAccessEntry]:
    return load_desktop_config()["allowedDirectories"]


def load_writable_directories() -> List[str]:
    return [
        entry["path"]
        for entry in load_directory_access_entries()
        if entry["access"] == "read-write"
    ]
