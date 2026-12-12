# 🛠️ AI Facility & Incident Management Assistant

A Streamlit chatbot where users report facility issues and manage incidents in
natural language. A free, open-weight LLM with **tool/function calling** extracts
incident details, classifies priority, assigns a maintenance team, and reads/writes
**real records in MongoDB**. A dashboard provides search and filtering.

**Live app:** https://facility-incident-assistant.streamlit.app
**Source code:** https://github.com/Suji2805/incident-assistant

## Features
- Conversational incident reporting (asks a follow-up if details are missing)
- LLM-based issue-type classification, priority and maintenance-team assignment
- Create, retrieve, search and update incidents through chat
- MongoDB persistence with an audit-history entry for every change
- Dashboard: metrics, sidebar filters, text search, per-incident history
- 100% free stack: Groq free tier (`openai/gpt-oss-120b`), MongoDB Atlas free tier, Streamlit Community Cloud

## Architecture
```
User -> Streamlit chat (app.py)
          -> agent.py   (LLM loop, OpenAI-compatible tool calling)
               -> tools.py  (create / get / search / update)
                    -> validators.py (all input checks)
                    -> db.py -> MongoDB Atlas
Dashboard (pages/1_Dashboard.py) reads the same collection via db.py
```

| File | Purpose |
|---|---|
| `app.py` | Chat UI and session handling |
| `agent.py` | System prompt and the tool-calling loop |
| `tools.py` | Tool JSON schemas + the functions the LLM can call |
| `validators.py` | Server-side validation (allowed values, lengths, ID format, status workflow) |
| `db.py` | All MongoDB operations |
| `config.py` | Reads secrets (Streamlit secrets or environment variables) |
| `pages/1_Dashboard.py` | Dashboard with search and filters |
| `seed.py` | Optional sample-data loader |
| `check_setup.py` | Live check of MongoDB + LLM tool calling |
| `tests/` | Automated tests (pytest) |

## Tech stack
Python 3.10+, Streamlit, Groq API (`openai/gpt-oss-120b`, free tier, OpenAI-compatible),
MongoDB Atlas (free tier), pandas.

## Local setup
1. Clone the repo:
   ```bash
   git clone https://github.com/Suji2805/incident-assistant.git
   cd incident-assistant
   ```
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv venv
   venv\Scripts\activate          # Windows  (Mac/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   ```
3. **MongoDB Atlas:** create a free cluster, create a database user, and under
   *Network Access* allow `0.0.0.0/0` (needed for Streamlit Cloud).
4. **LLM key:** create a free key at https://console.groq.com/keys (no card needed).
5. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in
   `MONGO_URI`, `LLM_API_KEY` and `LLM_MODEL`.
6. Verify the live connections: `python check_setup.py`
7. (Optional) load sample data: `python seed.py`
8. Run: `streamlit run app.py`

Another OpenAI-compatible provider (e.g. Google Gemini's free tier) only needs
`LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` changed in the secrets. No code changes.

## Deployment (Streamlit Community Cloud)
1. Push the repo to GitHub (`secrets.toml` is never committed).
2. On https://share.streamlit.io choose **Create app**: pick the repo, branch `main`,
   main file `app.py`.
3. Under **Advanced settings -> Secrets**, paste the contents of your `secrets.toml`:
   ```toml
   MONGO_URI = "..."
   LLM_API_KEY = "..."
   LLM_MODEL = "openai/gpt-oss-120b"
   ```
4. Deploy and test the public URL.

## Usage examples
- "The AC in Block B room 305 is leaking water" -> creates an incident
- "Show all open critical incidents" -> searches the database
- "What is the status of INC-1A2B3C?" -> retrieves a record
- "Mark INC-1A2B3C as In Progress, technician is on the way" -> updates it

## Validation (what the code enforces)
All checks live in `validators.py` and run on the server regardless of what the LLM sends.

**Create:** all five fields are required; `issue_type`, `priority` and `assigned_team`
must come from fixed lists; `location` must be 3-120 characters and `description`
5-1000 characters (whitespace trimmed).

**Update:**
- The incident ID must match `INC-XXXXXX` and exist in the database.
- Only `status`, `priority` and `assigned_team` (plus a note) can change; any other
  field is rejected, in `validators.py` and again in `db.py`.
- Values must come from the allowed lists; notes are limited to 300 characters.
- The status workflow is enforced: Open -> In Progress / Resolved / Closed;
  In Progress -> Open / Resolved / Closed; Resolved -> In Progress / Closed;
  Closed -> Open only (reopen). A Closed incident's priority or team cannot change
  until it is reopened.
- No-op updates (setting a value it already has) are rejected.
- The write is conditional on the status that was validated, so a concurrent change
  is detected instead of silently overwritten.

**Search:** filters are validated; user text is regex-escaped so it is matched literally.

**Known limitations:** no user authentication or roles; no per-user rate limiting beyond
a 40-message session cap; free LLM tiers have rate limits, and open-weight models can
occasionally make imperfect tool calls (the app retries once and reports errors instead
of crashing). The LLM may also pick a valid but debatable priority; validation
guarantees valid data, not perfect judgment.

## Testing
Automated tests need no network or API keys (an in-memory MongoDB mock and a scripted
fake LLM are used):
```bash
pip install -r requirements-dev.txt
python -m pytest -q
```
They cover validation, create/get/search/update, the status workflow, concurrency
conflicts, regex-injection safety, and the agent loop (tool call -> database -> answer,
error handling, loop cap, history trimming).

Live checks (need your own keys): run `python check_setup.py`, then:
1. Report an issue with all details -> incident created and visible in the Dashboard.
2. Report an issue without a location -> the bot asks for it.
3. "Show open critical incidents" -> results match the Dashboard.
4. Update status/priority/team by ID -> Dashboard and history reflect it.
5. Try an invalid ID or an illegal transition (e.g. Resolved -> Open) -> clear error.
6. Close the browser and reopen -> data persists.

## Design notes
- Allowed values in the tool schemas guide the LLM; `validators.py` is the real enforcement.
- The model never touches the database: it only requests tool calls, and the app
  executes them.
- Search results sent back to the LLM are compact and capped at 10 to stay inside
  free-tier token limits; only the last 6 user turns are sent per request.
- Safety caps: at most 6 tool rounds per message and 40 user turns per session.
