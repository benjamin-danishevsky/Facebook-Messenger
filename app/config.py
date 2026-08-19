"""Load and validate configuration from environment variables.

Reads a local .env file if present (via python-dotenv) so you don't have to
export variables by hand during development. Fails fast at import time if a
required secret is missing, so the server never runs half-configured.
"""
import os

from dotenv import load_dotenv

load_dotenv()

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN")
APP_SECRET = os.environ.get("APP_SECRET")
GRAPH_VERSION = os.environ.get("GRAPH_VERSION", "v25.0")

# Facebook Login for Business — needed for the partner onboarding flow.
APP_ID = os.environ.get("APP_ID")
CONFIG_ID = os.environ.get("CONFIG_ID")
REDIRECT_URI = os.environ.get("REDIRECT_URI")

# Optional: the pass-one test Page, seeded into the token store on startup so
# it keeps working without going through onboarding.
PAGE_ID = os.environ.get("PAGE_ID")
PAGE_ACCESS_TOKEN = os.environ.get("PAGE_ACCESS_TOKEN")

# Where connected-Page tokens are persisted (one JSON object: page_id -> token).
PAGES_FILE = os.environ.get("PAGES_FILE", "pages.json")

# DeepSeek LLM (the intake assistant).
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = os.environ.get(
    "DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions"
)
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

# Conversation state, collected leads, and the reference knowledge base.
CONVERSATIONS_FILE = os.environ.get("CONVERSATIONS_FILE", "conversations.json")
LEADS_FILE = os.environ.get("LEADS_FILE", "leads.jsonl")
KNOWLEDGE_FILE = os.environ.get("KNOWLEDGE_FILE", "knowledge.md")

_REQUIRED = {
    "VERIFY_TOKEN": VERIFY_TOKEN,
    "APP_SECRET": APP_SECRET,
    "APP_ID": APP_ID,
    "CONFIG_ID": CONFIG_ID,
    "REDIRECT_URI": REDIRECT_URI,
    "DEEPSEEK_API_KEY": DEEPSEEK_API_KEY,
}
_missing = [name for name, value in _REQUIRED.items() if not value]
if _missing:
    raise RuntimeError(
        "Missing required environment variables: "
        + ", ".join(_missing)
        + ". Copy .env.example to .env and fill them in."
    )

GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
