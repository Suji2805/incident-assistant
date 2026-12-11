# Interview Guide: How to Explain This Project

## 30-second pitch
"I built an AI assistant for facility management. Users describe a problem in plain
English, like 'AC is leaking in Block B room 305'. An LLM with function calling
extracts the issue type, location and description, classifies the priority, assigns
a maintenance team, and the app saves a real record in MongoDB. Users can also look
up and update incidents by chat, and a dashboard shows everything with search and
filters. I used Groq's free tier with Llama 3.3 70B, so the whole stack is free. The
model only decides *what* to do; my Python code validates and performs every action."

## Architecture walkthrough
1. **UI (`app.py`)**: Streamlit chat; history in `st.session_state`.
2. **Agent (`agent.py`)**: sends history + system prompt + tool schemas to the LLM.
   If it requests a tool, I run it, return the result, and loop until it answers.
3. **Tools (`tools.py`)**: `create_incident`, `get_incident`, `search_incidents`,
   `update_incident`, each with a JSON schema the LLM sees.
4. **Validation (`validators.py`)**: every input is checked before the database.
5. **Database (`db.py`)**: all MongoDB code in one place.
6. **Dashboard**: reads the same collection, so chat and dashboard always agree.

## What is tool/function calling?
The LLM cannot touch my database. I describe my functions to it as JSON schemas.
When a user says "mark INC-123 as resolved", the model returns a structured request
like `update_incident(incident_id="INC-123", status="Resolved")`. My code validates
and executes it, sends the real result back, and the model writes the confirmation.
The model handles *understanding*; my code handles *actions*.

## Why Groq / Llama (free LLM)
OpenAI's API is paid. Groq has a free tier (no card), supports tool calling, and
exposes an OpenAI-compatible endpoint, so I use the standard `openai` client with a
different `base_url`. Switching to Gemini or any compatible provider is a config
change (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`), not a code change.
Trade-offs I handled: free-tier rate limits (friendly error message), occasional
malformed tool calls from open models (one retry, errors returned instead of
crashing), and small token budgets (compact search results, only recent turns sent).

## How classification works
The `create_incident` schema has enum lists for issue type, priority and team, and
the priority description states criteria (Critical = fire/flood/shock risk/outage,
High = major disruption, etc.). The LLM does the classification; `validators.py`
then re-checks the values server-side before saving.

## Validation: what is actually enforced
- Create: required fields, enum membership, length limits, whitespace cleaned.
- Update: ID format and existence; only status/priority/team (+note) are updatable;
  enum checks; a status workflow (e.g. Closed can only be reopened); no-op updates
  rejected; the write is conditional on the status I validated, so a concurrent
  change is detected (optimistic concurrency).
- Search: filters validated; user text is regex-escaped.
- Be honest about limits: no authentication, and the LLM can still choose a
  *wrong-but-valid* priority. Validation guarantees valid data, not perfect judgment.

## Testing (be honest and specific)
- 23 automated pytest tests: validation rules, CRUD against an in-memory MongoDB
  mock, status workflow, concurrency conflict, regex safety, and the agent loop using
  a scripted fake LLM (verifies tool call -> DB write -> final answer, error
  handling, loop cap, history trimming).
- `check_setup.py` is a live check against real MongoDB and the real LLM, and I
  also ran a manual end-to-end checklist on the deployed app.
- Not tested: LLM classification accuracy at scale (that would need an eval set).

## Key design decisions
- **MongoDB**: document-shaped records; embedded `history` array gives an audit trail.
- **Enums + server validation**: never trust LLM output.
- **Tool results as the only source of truth**: the prompt forbids inventing IDs.
- **Ask, don't guess**: missing location triggers a follow-up question.
- **Short readable IDs** (`INC-A1B2C3`) that users can type in chat.
- **`st.cache_resource`**: one DB connection and one LLM client per process.
- **Caps**: 6 tool rounds per message, 40 turns per session.
- **Secrets** live in `secrets.toml` / Streamlit Cloud secrets, never in Git.

## Demo script (2 minutes)
1. "The AC in Block B room 305 is leaking water." Show classification + ID.
2. "Show all open high priority incidents."
3. "Mark <ID> as In Progress, technician is on the way."
4. Try an illegal move: "Set <ID> back to Open after it is Resolved" and show the clear error.
5. Open the **Dashboard**: new record, filters, search, history log.

## Likely questions and answers
**Q: Why not let the LLM answer from memory?** It would hallucinate records; tools ground every answer in real data.

**Q: How do you stop the LLM writing bad data?** Enum schemas guide it, but `validators.py` enforces rules in code; low temperature (0.2) reduces drift.

**Q: Two users update the same incident?** The update is conditional on the status I validated; if it changed in between, the write is refused and the user is told to retry.

**Q: Incomplete info?** The prompt asks one follow-up; `validate_new_incident` also rejects missing fields.

**Q: How would you improve it?** Authentication/roles, email/Slack notifications to the assigned team, SLA timers, image upload, an evaluation set for classification accuracy, per-user rate limiting, and a paid or self-hosted model for reliability.

**Q: Security?** Secrets out of Git, regex-escaped search, field whitelist on updates, server-side validation. A production version needs login, a tighter Atlas IP allowlist, and per-user quotas.

**Q: Hardest part?** Getting the tool loop right (assistant tool-call message and matching tool result in order), then making it robust to free-tier realities: rate limits, malformed tool calls, token limits.
