# Alcovia Tool Layer

An HTTP tool service for the Alcovia AI assistant (teens, parents, and coaches), built with strict authorization, deterministic time handling, and validated action execution.

> **Current Status:** Project scaffolding and architecture docs initialized (`plan.md`, `architecture.md`, `agent.md`). Application code and `data/` audit are pending.

## Tech Stack

- **Python 3.12** + **FastAPI** + **Uvicorn** + **Pydantic v2**
- **Pytest** for unit, security/privacy, and sequence tests
- In-memory state seeded from `data/` + append-only `actions_log.jsonl` (resettable via `POST /reset`)

## How to Run

*(Exact module path will be finalized once `app/` is implemented.)*

```bash
# Start the HTTP service (single command)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

```bash
# Run the test suite
pytest -v
```

## API Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/tools` | Returns tool names, model-facing descriptions, and JSON argument schemas |
| `POST` | `/tools/<tool_name>` | Executes a tool for `{ caller_id, role, args }` |
| `POST` | `/reset` | Restores original `data/` state and clears `actions_log.jsonl` |

## Data Findings

*To be populated after auditing the files in `data/`:*
- Relational links (`students.json` vs `parents.json` vs `coaches.json`)
- Date/time formats and `"now"` anchor in `meta.json`
- Edge cases in `roadmaps.json`, `sessions.json`, `progress_logs.json`, and `faqs.json`

## Assumptions & Design Decisions

- **Centralized Authorization:** All caller identity, role matching, and student/session ownership checks live in one policy module (`app/authz.py`).
- **Time Anchor:** All temporal checks (`upcoming` vs `past`, future reschedule validation) use `data/meta.json` rather than the system clock.
- **No Guessing:** Unsupported FAQ queries or ambiguous targets do not fall back to weak guesses; tools return grounded empty results or `needs_clarification` / `not_found`.
- **Safe Actions:** Action tools validate preconditions before mutating state or appending to `actions_log.jsonl`.
- **Uniform Error Envelope:** All errors (including malformed payloads) return `{ "ok": false, "error": { "code": "...", "message": "..." } }` using `forbidden`, `not_found`, `invalid_request`, or `needs_clarification`.
