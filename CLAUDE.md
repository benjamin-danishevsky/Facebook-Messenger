# Messenger-facebook

**Stack:** Python 3.9+ (venv currently 3.9.6), FastAPI, httpx, python-dotenv, uvicorn
**LLM:** DeepSeek (`deepseek-chat`, OpenAI-compatible chat completions API)
**Purpose:** Multi-tenant Facebook Messenger intake bot. Businesses connect their own
Facebook Page via Facebook Login for Business; the bot then answers customers on that
Page, runs a 3-question intake script, answers side-questions from a knowledge file, and
logs completed leads.
**Storage:** flat JSON / JSONL files on disk — no database.
**Git:** initialized on `main`. `.gitignore` excludes every credential and data file —
see [Git](#git) before your first commit.

---

## What it actually does

```
Customer DMs the Page
        │
        ▼
Meta POSTs to  /webhook  ──► HMAC-SHA256 signature check (APP_SECRET)
        │                    reject 403 if it fails
        ▼
entry[].id = page_id ──► TokenStore lookup (pages.json)
        │                unknown Page → silently skipped
        ▼
conversation.handle_turn(page_id, psid, text)
        │  loads state from conversations.json, keyed "page_id:psid"
        │  builds a system prompt = intake checklist + knowledge.md
        │  calls DeepSeek in JSON mode → {"captured": {...}, "reply": "..."}
        │  merges captured answers into state (only fills empty known keys)
        │  prefixes the AI-disclosure on the first reply
        │  all 3 answers filled → append_lead() to leads.jsonl, mark done
        ▼
messenger.send_message() ──► POST {GRAPH}/{page_id}/messages with THAT Page's token
```

The three intake questions are hardcoded in `app/conversation.py:QUESTIONS`
(`health_concern`, `family_history`, `consultant_call`). Change the script there, not in
the prompt string.

Onboarding a new business:

```
Partner opens  /fb/login  ──► signed anti-CSRF state (HMAC of a nonce, APP_SECRET)
        │                     redirect to facebook.com/{GRAPH_VERSION}/dialog/oauth
        ▼
Facebook redirects to  /fb/callback?code=…&state=…
        │  verify_state() → 403 if bad
        │  exchange_code()  → user access token
        │  list_pages()     → GET /me/accounts → [(page_id, page_token), …]
        │  store.set_token() each Page into pages.json
        │  subscribe_page() → POST /{page_id}/subscribed_apps
        ▼
{"connected_pages": [...]}
```

---

## Structure

```
Messenger-facebook/
├── app/
│   ├── main.py          # FastAPI app: GET/POST /webhook, GET /fb/login, GET /fb/callback
│   ├── config.py        # env loading + fail-fast validation at import time
│   ├── security.py      # X-Hub-Signature-256 verification, signed OAuth state
│   ├── messenger.py     # Send API client (per-Page token)
│   ├── onboarding.py    # Login-for-Business: login URL, code exchange, list/subscribe Pages
│   ├── conversation.py  # intake orchestrator (checklist + DeepSeek), the core logic
│   ├── deepseek.py      # thin async DeepSeek chat client
│   ├── store.py         # TokenStore  → pages.json          (page_id -> page token)
│   ├── convo_store.py   # ConversationStore → conversations.json ("page_id:psid" -> state)
│   ├── knowledge.py     # loads knowledge.md
│   └── leads.py         # appends to leads.jsonl
├── tests/               # 49 tests, all offline (respx mocks every HTTP call)
├── knowledge.md         # reference KB the assistant answers side-questions from
├── .env / .env.example
├── requirements.txt
├── pytest.ini           # asyncio_mode = auto
└── start                # executable helper: sanity-checks .env + venv, prompts for ngrok, runs uvicorn
```

Runtime data files (`pages.json`, `conversations.json`, `leads.jsonl`) and `.env` are
gitignored. They are created on demand — a missing file reads as empty, not an error.

---

## Getting it running from scratch

### 1. Accounts you need before you start

Nothing below can be faked or skipped — the app fails at import without the credentials,
and Meta refuses the webhook without the tunnel.

| Account | Cost | What you get from it |
|---|---|---|
| **Facebook account** | free | Must be an **admin** of the Page (able to perform the MESSAGING and MODERATE tasks), or `/fb/callback` connects zero Pages. |
| **A Facebook Page** | free | The identity the bot answers as. Create at facebook.com/pages/create. |
| **Meta developer account** | free | developers.facebook.com — register once, confirm by phone/email. |
| **A Meta app**, type **Business** | free | Source of `APP_ID`, `APP_SECRET`, `CONFIG_ID`, `PAGE_ACCESS_TOKEN`. |
| **Meta Business Portfolio** | free | Only needed if partners connect Pages owned by a Business (then also request `business_management`). |
| **ngrok account** | free tier works | Public HTTPS URL. The free tier requires signing up for an **authtoken** — see step 4. |
| **DeepSeek platform account** | **paid — needs credit** | `DEEPSEEK_API_KEY`. A key with a zero balance returns 402 and every reply becomes the "having trouble right now" fallback. |

### 2. Software prerequisites

| Need | Why | Check |
|---|---|---|
| Python 3.9+ | venv is currently 3.9.6; 3.11+ recommended for anything new | `python3 --version` |
| [ngrok](https://ngrok.com/download) (or any HTTPS tunnel: Cloudflare Tunnel, localtunnel, a real VPS) | Meta only delivers webhooks to a public **HTTPS** URL — localhost is never reachable | `ngrok version` |
| `curl` | verifying the handshake locally | preinstalled on macOS |
| git | repo is initialized on `main` | `git --version` |

### Credential checklist — the 8 values you will collect

Tick these off as you work through step 5; the six ✅ ones are validated at import time
and the server will not start without them.

- [ ] ✅ `VERIFY_TOKEN` — you invent it (step 5.7)
- [ ] ✅ `APP_SECRET` — App Settings → Basic (step 5.2)
- [ ] ✅ `APP_ID` — App Settings → Basic (step 5.2)
- [ ] ✅ `CONFIG_ID` — Login for Business config (step 5.5)
- [ ] ✅ `REDIRECT_URI` — your ngrok/production URL + `/fb/callback` (step 5.6)
- [ ] ✅ `DEEPSEEK_API_KEY` — platform.deepseek.com → API keys
- [ ] `PAGE_ID` — the Page's numeric ID (optional, single-Page shortcut)
- [ ] `PAGE_ACCESS_TOKEN` — Messenger → API Settings → Generate token (optional, same)

### 3. Install

```bash
cd ~/projects/Messenger-facebook
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env      # fill it in as you work through step 5
./venv/bin/python -m pytest -q     # 49 passing = the install is good
```

The test suite is fully offline (`respx` mocks Graph and DeepSeek) and uses throwaway
credentials from `tests/conftest.py`, so it passes **before** you have any real
credentials. Use it to confirm the install independently of the Meta setup.

`requirements.txt` is unpinned. Versions currently installed and known-good:
fastapi 0.128.8, starlette 0.49.3, uvicorn 0.39.0, httpx 0.28.1, pydantic 2.13.4,
python-dotenv 1.2.1, pytest 8.4.2, pytest-asyncio 1.2.0, respx 0.23.1.

### 4. Start the tunnel (do this before the Meta setup)

Meta will not deliver webhooks to `localhost` — it needs a public HTTPS URL, and you need
that URL *before* filling in the Meta dashboard.

```bash
# one-time, free tier: grab your token from dashboard.ngrok.com/get-started/your-authtoken
ngrok config add-authtoken <your-token>

# every session — leave running in its own terminal
ngrok http 8000
```

ngrok prints a forwarding line like `https://a1b2-…-c3d4.ngrok-free.app -> http://localhost:8000`.
That host is what you paste into Meta. **Three places must agree on it:**

| Where | Value |
|---|---|
| Meta → Messenger → Webhooks → Callback URL | `https://<host>/webhook` |
| Meta → Login for Business → Valid OAuth Redirect URIs | `https://<host>/fb/callback` |
| `.env` → `REDIRECT_URI` | `https://<host>/fb/callback` |

On the free plan ngrok issues a **new host every restart**, and all three must be updated
each time. A reserved domain (`ngrok http --domain=yourname.ngrok.app 8000`) or a real
deployment removes this chore.

### 5. Configure the Meta app

Do these in order; the webhook handshake fails if the app isn't set up first.

- **5.1 Create the app** — developers.facebook.com → Create App → type **Business**.
- **5.2 App Settings → Basic** — copy **App ID** → `APP_ID`, **App Secret** (click *Show*)
  → `APP_SECRET`.
- **5.3 Add the Messenger product**, and under *Messenger API Settings* link your Page and
  **Generate token** → `PAGE_ACCESS_TOKEN`. The Page's numeric ID → `PAGE_ID`.
  (This pair is only the single-Page shortcut — see *Seeded test Page* below.)
- **5.4 Permissions the app needs** (request them under App Review for production):
  - `pages_messaging` — send the replies
  - `pages_show_list` — `GET /me/accounts` during onboarding
  - `pages_manage_metadata` — `POST /{page_id}/subscribed_apps`
  - `business_management` — only if partners connect Pages owned by a Business Portfolio

  Until the app is Live and approved, **only people with an app role can message it**
  (admin / developer / tester). Add testers under App Roles → Roles. A message from any
  other account will simply never arrive.
- **5.5 Facebook Login for Business** → create a **configuration** whose assets and
  permissions match the list above. Copy its **Configuration ID** → `CONFIG_ID`.
- **5.6 Valid OAuth Redirect URIs** (same Login for Business settings page) — add the
  *exact* `REDIRECT_URI` from step 4, including scheme and path. Meta compares it
  character-for-character; a trailing slash breaks it.
- **5.7 Webhooks** (Messenger product → Webhooks):
  - Callback URL: `https://<your-ngrok-host>/webhook`
  - Verify Token: the random string you invented for `VERIFY_TOKEN`
  - Subscribe the fields **`messages`** and **`messaging_postbacks`**
    (mirrors `onboarding.SUBSCRIBED_FIELDS`).
  - **The server must already be running when you click *Verify and Save*** — Meta calls
    `GET /webhook` immediately and expects the `hub.challenge` echoed back. Start it
    (step 6) in another terminal first.

### 6. Run

```bash
ngrok http 8000                                   # terminal 1 — from step 4, still running
./start                                           # terminal 2 — checks .env + venv, prompts, runs uvicorn
# or directly, with reload:
./venv/bin/uvicorn app.main:app --port 8000 --reload
```

`./start` refuses to run and tells you what to do if `.env` is missing or the venv has no
`uvicorn`. Port 8000 is assumed everywhere (`start`, the ngrok command, the curl below) —
change all of them together if you use another.

### 7. Verify it works

```bash
# 1. local handshake — should print: 12345
source .env && curl "http://localhost:8000/webhook?hub.mode=subscribe&hub.verify_token=$VERIFY_TOKEN&hub.challenge=12345"

# 2. same thing through the tunnel — proves Meta can reach you
curl "https://<your-ngrok-host>/webhook?hub.mode=subscribe&hub.verify_token=$VERIFY_TOKEN&hub.challenge=12345"

# 3. wrong token must be rejected — should print: verification failed
curl "http://localhost:8000/webhook?hub.mode=subscribe&hub.verify_token=nope&hub.challenge=12345"
```

Then message the Page from a Facebook account that has an app role. You should get a
reply prefixed with the 🤖 disclosure, and `conversations.json` should appear. Watch
uvicorn's log — signature failures return 403, and send/DeepSeek failures are logged via
`logger.exception`.

To test partner onboarding, open `https://<your-ngrok-host>/fb/login` in a browser as a
Page admin; success returns `{"connected_pages": ["<page_id>"]}` and writes `pages.json`.

### Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `RuntimeError: Missing required environment variables: …` at startup | one of the six required vars is unset | fill them in `.env`; the message names them |
| Meta's *Verify and Save* fails | server not running, wrong `VERIFY_TOKEN`, stale ngrok host, or `http://` instead of `https://` | run the step-7 curl through the tunnel first |
| Webhook returns 403 `invalid signature` | `APP_SECRET` doesn't match the app sending the events | re-copy from App Settings → Basic; check you're not mixing two apps |
| Messages arrive but nothing replies | Page not in `pages.json` — unknown Pages are silently skipped | set `PAGE_ID` + `PAGE_ACCESS_TOKEN` and restart, or run `/fb/login` |
| `/fb/callback` → 403 `invalid state` | state signed with a different `APP_SECRET`, or the link was reused/tampered | restart the flow from `/fb/login` |
| `/fb/callback` → 400 `oauth exchange failed` | `REDIRECT_URI` ≠ the registered URI, or the code expired | make all three places from step 4 identical |
| `/fb/callback` → "No Pages connected" | the person isn't a Page admin with MESSAGING + MODERATE tasks, or picked no Page | redo as a full Page admin |
| Every reply is "Sorry, I'm having trouble right now" | the DeepSeek call raised — bad key, no credit, or network | check the traceback in the uvicorn log |
| Bot re-asks a question it already answered | stale state for that conversation | delete that `"page_id:psid"` key from `conversations.json` |
| Nothing at all reaches the server | ngrok host changed since you set the Callback URL | update Meta + `.env`, or use a reserved domain |

---

## Environment variables

All are read once at import time in `app/config.py`. **The six marked required raise
`RuntimeError` on startup if missing** — the server refuses to run half-configured.

| Variable | Required | Where it comes from |
|---|:---:|---|
| `VERIFY_TOKEN` | ✅ | A random string **you invent**. Must match the Verify Token typed into the Meta webhook form. |
| `APP_SECRET` | ✅ | App Settings → Basic. Verifies webhook signatures **and** signs the OAuth state. |
| `APP_ID` | ✅ | App Settings → Basic. |
| `CONFIG_ID` | ✅ | Facebook Login for Business → your configuration. |
| `REDIRECT_URI` | ✅ | Must exactly match a registered Valid OAuth Redirect URI. Path is `/fb/callback`. |
| `DEEPSEEK_API_KEY` | ✅ | platform.deepseek.com. |
| `PAGE_ID` | — | Numeric Page ID for the seeded test Page. |
| `PAGE_ACCESS_TOKEN` | — | Messenger API Settings → Generate token, for that same Page. |
| `GRAPH_VERSION` | — | Default `v25.0`. Used for both `graph.facebook.com/{v}` and the OAuth dialog URL. |
| `DEEPSEEK_API_URL` | — | Default `https://api.deepseek.com/chat/completions`. |
| `DEEPSEEK_MODEL` | — | Default `deepseek-chat`. |
| `PAGES_FILE` | — | Default `pages.json`. |
| `CONVERSATIONS_FILE` | — | Default `conversations.json`. |
| `LEADS_FILE` | — | Default `leads.jsonl`. |
| `KNOWLEDGE_FILE` | — | Default `knowledge.md`. |

**Seeded test Page:** if `PAGE_ID` **and** `PAGE_ACCESS_TOKEN` are both set and that Page
isn't already in `pages.json`, the lifespan hook seeds it on startup (`app/main.py:24`).
That is how you run a single Page without going through the OAuth flow at all. Onboarded
Pages are never overwritten by the seed.

---

## Routes

| Route | Purpose | Failure modes |
|---|---|---|
| `GET /webhook` | Meta verification handshake; echoes `hub.challenge` as `text/plain`. | 403 `verification failed` on token mismatch. |
| `POST /webhook` | Incoming messages. Verifies `X-Hub-Signature-256`, routes per Page, replies. | 403 `invalid signature`. Unknown Page → skipped. Non-text events (stickers, attachments, postbacks) → skipped. |
| `GET /fb/login` | Redirects the partner to the Facebook OAuth dialog with a signed state. | — |
| `GET /fb/callback` | Exchanges code, stores + subscribes each granted Page. | 403 `invalid state`, 400 `missing code`, 400 `oauth exchange failed`. Zero Pages → HTML page explaining the admin/MESSAGING+MODERATE requirement. |

---

## Data files

| File | Shape | Notes |
|---|---|---|
| `pages.json` | `{"<page_id>": "<page access token>"}` | **Contains live Page access tokens in plaintext.** Gitignored. Treat as a secret — never paste it into an issue, log, or artifact. |
| `conversations.json` | `{"<page_id>:<psid>": {answers, history, greeted, done}}` | `history` is trimmed to `MAX_HISTORY = 12` messages. Delete an entry to reset a conversation. |
| `leads.jsonl` | one JSON object per line, `logged_at` + `page_id` + `psid` + `answers` | Appended once per conversation, when the third answer lands. |
| `knowledge.md` | free text | Injected verbatim into the system prompt every turn. Currently scoped to AMC Medical and contains a `[TODO — ADD OPENING HOURS]` placeholder. |

Both stores re-read the file on **every** call and rewrite it whole. That is safe for one
uvicorn worker and racy for more than one — do not run `--workers > 1` without swapping
in a real database.

---

## Testing

```bash
./venv/bin/python -m pytest -q          # 49 tests, ~0.4s, currently all passing
./venv/bin/python -m pytest tests/test_conversation.py -v
```

`pytest.ini` sets `asyncio_mode = auto`, so `async def test_…` needs no decorator.

`tests/conftest.py` sets fake credentials into `os.environ` **before** any module imports
`app.config`, and redirects all four data files into `tempfile.gettempdir()`. An autouse
fixture wipes them around every test. Consequences:

- Tests never touch your real `.env`, `pages.json`, or leads — and never reach the network
  (`respx` mocks Graph and DeepSeek).
- If you add a new required env var to `config.py`, **add it to `conftest.py` too** or the
  whole suite fails at collection.
- If you add a new data file, add it to the `clean_files` fixture.

TDD is mandatory here as everywhere: RED → GREEN → REFACTOR. Show the failing output
before the passing one.

---

## Critical rules

1. **Never commit `.env`, `pages.json`, `conversations.json`, or `leads.jsonl`.** They are
   gitignored; the first two hold live credentials and the last two hold customer PII
   (PSIDs plus health answers). `pages.json` in this working copy has a real Page token in
   it right now.
2. **Never log message bodies or Page tokens.** Conversations here carry health-related
   answers. The existing code logs only exception traces and IDs — keep it that way.
3. **Never start the server automatically.** The user starts it (`./start`). Same rule as
   the sibling VoiceAgentServer project.
4. **Verify `.gitignore` still covers the secrets before every `git add`** — see [Git](#git).
   A token committed once is in history forever.
5. **Don't create .md files** unless explicitly asked.
6. **Don't commit** until the user explicitly confirms.
7. **`REDIRECT_URI` must match Meta's registered URI exactly** — a trailing slash or a
   stale ngrok host is the single most common onboarding failure.
8. **`GRAPH_VERSION` is used in two places** (`config.GRAPH` and the OAuth dialog URL in
   `onboarding.build_login_url`). Bump both by changing the one env var.
9. **Health/medical context** — `app/conversation.py:DISCLOSURE` prefixes the first reply
   with an automated-assistant disclosure (EU AI Act). Do not remove it. `knowledge.md`
   explicitly forbids the assistant from giving medical advice; keep that scope.

---

## Git

Initialized on branch `main`. There is no remote yet — add one before pushing.

`.gitignore` is the only thing standing between a live Page access token and a public
repo, so it is written defensively:

| Ignored | Why |
|---|---|
| `.env`, `.env.*` (but **not** `.env.example`) | credentials |
| `pages.json` | **live Page access tokens in plaintext** |
| `conversations.json`, `leads.jsonl` | customer PII — PSIDs plus health answers |
| `venv/`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `.coverage`, `htmlcov/`, `*.egg-info/` | build/test noise |
| `.DS_Store`, `.idea/`, `.vscode/` | OS / editor |

**Gotcha that already bit once:** git does **not** support trailing comments on a pattern
line. `pages.json  # a comment` matches a file literally named `pages.json  # a comment`,
silently leaving the real one tracked. Comments go on their own line.

Before any `git add`, prove the ignores hold:

```bash
for f in .env pages.json conversations.json leads.jsonl; do
  printf '%s -> ' "$f"; git check-ignore -q "$f" && echo IGNORED || echo "NOT IGNORED — STOP"
done
git status --porcelain --untracked-files=all   # nothing sensitive should appear
```

If a secret ever does get staged: `git rm --cached <file>` before committing. If it was
already committed, the token must be **rotated in the Meta dashboard** — rewriting history
is not sufficient.

## Known rough edges

- `.env.example` previously declared `PAGE_ACCESS_TOKEN` twice; the second occurrence won.
  Fixed in the current file — keep it single-valued.
- `requirements.txt` is unpinned, so a fresh `pip install` can drift from the versions
  listed above. Pin before deploying.
- No `/health` endpoint, no structured logging, no rate limiting, no token refresh. Page
  tokens from Login for Business expire; there is no code that re-exchanges them.
- Long-running: file stores are read-modify-write with no locking (see *Data files*).
- The intake script and the knowledge base are both single-tenant in practice even though
  token storage is multi-tenant — every connected Page gets the same three questions and
  the same `knowledge.md`.

---

## Agents

| Agent | When to use |
|---|---|
| `fastapi-pro` | Routes, async patterns, request/response handling |
| `python-pro` | Python implementation, async/await, data handling |
| `backend-architect` | Service boundaries, replacing the file stores with a database |
| `security-auditor` | Webhook signature handling, OAuth/CSRF state, token storage |
| `test-automator` | Test generation and coverage |
| `code-reviewer` | Auto-invoke after 2+ files modified |
| `debugger` | Webhook 403s, Graph API errors, test failures |
