"""Persistent per-conversation state, backed by a JSON file.

One JSON object mapping "page_id:psid" -> that conversation's state dict.
Same simple read-on-every-call pattern as TokenStore.
"""
import json
from pathlib import Path
from typing import Dict, Optional


class ConversationStore:
    def __init__(self, path):
        self.path = Path(path)

    def _load(self) -> Dict[str, dict]:
        if not self.path.exists():
            return {}
        content = self.path.read_text().strip()
        return json.loads(content) if content else {}

    def _save(self, data: Dict[str, dict]) -> None:
        self.path.write_text(json.dumps(data, indent=2))

    def get(self, key: str) -> Optional[dict]:
        return self._load().get(key)

    def set(self, key: str, state: dict) -> None:
        data = self._load()
        data[key] = state
        self._save(data)
