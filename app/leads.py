"""Append collected intake leads to a JSONL file (one JSON object per line)."""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app import config


def append_lead(record: dict, path: Optional[str] = None) -> None:
    """Append one lead record, stamping it with a UTC timestamp."""
    target = Path(path) if path is not None else Path(config.LEADS_FILE)
    stamped = {"logged_at": datetime.now(timezone.utc).isoformat(), **record}
    with target.open("a") as f:
        f.write(json.dumps(stamped) + "\n")
