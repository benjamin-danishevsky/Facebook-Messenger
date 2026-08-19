"""Load the reference knowledge base the assistant answers side-questions from."""
from pathlib import Path
from typing import Optional

from app import config


def load_knowledge(path: Optional[str] = None) -> str:
    """Return the knowledge file's text, or an empty string if it is missing."""
    target = Path(path) if path is not None else Path(config.KNOWLEDGE_FILE)
    return target.read_text() if target.exists() else ""
