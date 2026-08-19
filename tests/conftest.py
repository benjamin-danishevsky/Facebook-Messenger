"""Test configuration.

Set fixed, known values in the environment BEFORE any test module imports
`app.config` (which reads these at import time). These are throwaway test
values, not real credentials.
"""
import os
import tempfile

import pytest

os.environ.setdefault("VERIFY_TOKEN", "test-verify-token")
os.environ.setdefault("PAGE_ACCESS_TOKEN", "test-page-access-token")
os.environ.setdefault("APP_SECRET", "test-app-secret")
os.environ.setdefault("GRAPH_VERSION", "v25.0")
os.environ.setdefault("APP_ID", "test-app-id")
os.environ.setdefault("CONFIG_ID", "test-config-id")
os.environ.setdefault("REDIRECT_URI", "https://example.test/fb/callback")
os.environ.setdefault("PAGE_ID", "1175610815642516")
os.environ.setdefault("DEEPSEEK_API_KEY", "test-deepseek-key")
os.environ.setdefault("DEEPSEEK_API_URL", "https://api.deepseek.test/chat/completions")
os.environ.setdefault("DEEPSEEK_MODEL", "deepseek-test")

_tmp = tempfile.gettempdir()
# Isolated files so tests never touch the real data files.
os.environ.setdefault("PAGES_FILE", os.path.join(_tmp, "test_pages.json"))
os.environ.setdefault("CONVERSATIONS_FILE", os.path.join(_tmp, "test_convos.json"))
os.environ.setdefault("LEADS_FILE", os.path.join(_tmp, "test_leads.jsonl"))
os.environ.setdefault("KNOWLEDGE_FILE", os.path.join(_tmp, "test_knowledge.md"))


@pytest.fixture(autouse=True)
def clean_files():
    """Start every test with empty data files."""
    paths = [
        os.environ["PAGES_FILE"],
        os.environ["CONVERSATIONS_FILE"],
        os.environ["LEADS_FILE"],
    ]
    for path in paths:
        if os.path.exists(path):
            os.remove(path)
    yield
    for path in paths:
        if os.path.exists(path):
            os.remove(path)
