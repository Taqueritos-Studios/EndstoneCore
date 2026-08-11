import copy
import json
from pathlib import Path
from typing import Any


class JsonStorage:
    def __init__(self, logger: Any):
        self.logger = logger

    def load_dict(self, path: Path, default: dict[str, Any]) -> dict[str, Any]:
        fallback = copy.deepcopy(default)
        if not path.exists():
            self.save_dict(path, fallback)
            return fallback
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as error:
            self.logger.error(f"Could not load {path.name}: {error}")
            return fallback
        if not isinstance(data, dict):
            self.logger.error(f"Could not load {path.name}: root value must be an object.")
            return fallback
        return self.deep_merge(data, fallback)

    def save_dict(self, path: Path, data: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(data, indent=4, sort_keys=True) + "\n"
        if path.exists() and path.read_text(encoding="utf-8-sig") == content:
            return
        path.write_text(content, encoding="utf-8")

    def deep_merge(self, data: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
        merged = copy.deepcopy(data)
        for key, value in defaults.items():
            if key not in merged:
                merged[key] = copy.deepcopy(value)
            elif isinstance(merged[key], dict) and isinstance(value, dict):
                merged[key] = self.deep_merge(merged[key], value)
        return merged
