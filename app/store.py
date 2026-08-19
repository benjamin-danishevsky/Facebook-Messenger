"""Persistent per-Page token store, backed by a JSON file.

One JSON object mapping page_id -> that Page's access token. Reads the file on
every call so multiple instances (and restarts) always see the latest data.
Fine for a single-process server; swap for a real database at scale.
"""
import json
from pathlib import Path
from typing import Dict, List, Optional


class TokenStore:
    def __init__(self, path):
        self.path = Path(path)

    def _load(self) -> Dict[str, str]:
        if not self.path.exists():
            return {}
        content = self.path.read_text().strip()
        return json.loads(content) if content else {}

    def _save(self, data: Dict[str, str]) -> None:
        self.path.write_text(json.dumps(data, indent=2))

    def get_token(self, page_id: str) -> Optional[str]:
        return self._load().get(page_id)

    def set_token(self, page_id: str, token: str) -> None:
        data = self._load()
        data[page_id] = token
        self._save(data)

    def all_page_ids(self) -> List[str]:
        return list(self._load().keys())
