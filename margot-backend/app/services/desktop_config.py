import json
from pathlib import Path
from typing import Any, Dict, List


CONFIG_DIR = Path.home() / ".margot"
CONFIG_PATH = CONFIG_DIR / "desktop_config.json"


def _normalize_dirs(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []

    seen = set()
    dirs: List[str] = []
    for entry in value:
        if not isinstance(entry, str):
            continue
        item = entry.strip()
        if not item:
            continue
        if item in seen:
            continue
        seen.add(item)
        dirs.append(item)
    return dirs


def load_desktop_config() -> Dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {"allowedDirectories": []}

    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"allowedDirectories": []}

    return {
        "allowedDirectories": _normalize_dirs(data.get("allowedDirectories", [])),
    }


def load_allowed_directories() -> List[str]:
    return load_desktop_config()["allowedDirectories"]
