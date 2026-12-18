# System Architecture — Alcovia Tool Layer

## 1. Design Philosophy

> *"A model can be talked into things; code cannot."*

This service is a deterministic, fail-closed HTTP tool execution boundary sitting between an AI assistant and Alcovia's operational data. Every request carries an authenticated `(caller_id, role)` identity from the app; the tool layer never trusts model-supplied arguments to bypass ownership, time bounds, or data validity.

Key architectural principles:
1. **Single Enforcement Point:** Authorization and identity verification live in one centralized policy module—never duplicated or ad-hoc inside individual handlers.
2. **Deterministic Time Anchor:** All temporal logic ("upcoming" vs "past", valid reschedule targets) reads `"now"` exclusively from `data/meta.json`, never the host OS clock.
3. **Fail-Closed Validation:** Missing data, ambiguous inputs, or unsupported FAQ queries return structured errors or empty grounded results—never fabricated or "nearest guess" answers.
4. **Uniform Response Envelope:** Every endpoint returns `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code": "...", "message": "..." } }`, including framework-level validation errors.

---

## 2. Tech Stack

- **Language:** Python 3.12
- **Web Framework:** FastAPI + Uvicorn (single-command HTTP server, explicit JSON schema support)
- **Validation:** Pydantic v2 (strict schema validation wrapped in custom error handlers)
- **Storage:** In-memory JSON store seeded from `data/` + append-only `actions_log.jsonl` (zero external database setup; fast deterministic `POST /reset`)
- **Testing:** `pytest` + FastAPI `TestClient`

---

## 3. Planned Directory Structure

```text
alcovia-tool-layer/
├── data/                  # Provided synthetic dataset (read-only seed source)
├── app/
│   ├── __init__.py
│   ├── main.py            # FastAPI app, HTTP routes, global exception -> envelope mapping
│   ├── store.py           # Seed loader, in-memory state, actions_log.jsonl writer, reset()
│   ├── clock.py           # Current datetime helper sourced strictly from data/meta.json
│   ├── authz.py           # Centralized identity, role, and student/resource access policy
│   ├── schemas.py         # Request/response envelopes & tool argument JSON schemas
│   └── tools/
│       ├── __init__.py    # Tool registry (name -> handler, description, arg schema)
│       ├── read_tools.py  # list_students, get_roadmap, list_sessions, get_progress, search_faqs
│       └── action_tools.py# reschedule_session, escalate_to_coach, log_feedback
├── tests/
│   └── ...                # Contract, privacy/authz, messy-data, and sequence tests
├── actions_log.jsonl      # Runtime append-only action log (gitignored, cleared on /reset)
├── plan.md
├── architecture.md
├── agent.md
└── README.md
```

---

## 4. Request Lifecycle

```text
HTTP POST /tools/{tool_name}
  │
  ▼
[1. Envelope & Route Dispatch]
  │  Verify tool exists (`not_found` if unknown)
  │  Parse `{ caller_id, role, args }` (`invalid_request` on malformed payload)
  ▼
[2. Identity & Role Verification (`authz.py`)]
  │  Confirm `role` ∈ {"teen", "parent", "coach"}
  │  Confirm `caller_id` exists and belongs to that `role` (`forbidden` if mismatch/unknown)
  ▼
[3. Argument Schema Validation]
  │  Validate tool-specific `args` types, required fields, ISO dates (`invalid_request` / `needs_clarification`)
  ▼
[4. Resource Resolution & Authorization (`authz.py`)]
  │  Resolve target `student_id` (directly or via `session_id` -> `student_id`)
  │  Verify caller has relationship to target student (`forbidden` if unauthorized, `not_found` if missing)
  ▼
[5. Tool Execution & State Mutation]
  │  Read tools: query in-memory store, apply temporal filter via `clock.py`, redact restricted fields if any
  │  Action tools: enforce business preconditions -> mutate in-memory state -> append to `actions_log.jsonl`
  ▼
[6. Uniform JSON Response]
     `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code": "...", "message": "..." } }`
```

---

## 5. Core Components & Invariants

### 5.1 Centralized Authorization (`authz.py`)
- **Identity check:** Never assume `caller_id` is valid just because `role` is provided. Cross-check `caller_id` against the corresponding dataset (`students`, `parents`, `coaches`).
- **Relationship normalization:** If `data/` contains one-way or messy links between `students.json`, `parents.json`, and `coaches.json`, the relationship resolver defines one canonical, documented rule (decided during Stage 1 data audit).
- **Indirect access:** Tools keyed by `session_id` (e.g., `reschedule_session`) must first look up the session, extract `student_id`, and run the exact same authorization gate.
- **Listing scope:** `list_students` returns only students authorized for `(caller_id, role)`—never the whole directory.

### 5.2 Time Anchor (`clock.py`)
- Reads `"now"` from `data/meta.json` at load/reset time.
- All comparisons (`upcoming` vs `past` sessions, future-only reschedule validation, date range defaults) normalize timezones consistently against `meta.json`.

### 5.3 State Store & Reset (`store.py`)
- On startup and on `POST /reset`, the store performs a deep copy from the original `data/` JSON files into memory and truncates/deletes `actions_log.jsonl`.
- `reschedule_session` mutates the in-memory session datetime (and records original/updated metadata if needed) so subsequent `list_sessions` calls immediately reflect the new time.
- `reschedule_session`, `escalate_to_coach`, and `log_feedback` append one JSON line per successful call to `actions_log.jsonl`. Failed/refused calls **never** write to `actions_log.jsonl` or mutate state.

### 5.4 Error Semantics
All error responses use one of the four contract codes:
- `forbidden`: Caller identity is invalid/mismatched for role, or caller lacks access to the requested student/session.
- `not_found`: Tool name, `student_id`, or `session_id` does not exist (note: check whether unauthorized access vs nonexistent ID needs careful privacy-safe ordering so callers cannot enumerate other students' IDs!).
- `invalid_request`: Malformed JSON, wrong argument types, invalid date format, `from > to`, rescheduling into the past, or rescheduling a non-reschedulable session.
- `needs_clarification`: Request is valid in structure but ambiguous (e.g., `name` filter matches multiple students when a single target is required, or missing context needed to answer safely without guessing).

### 5.5 Endpoints Summary
- `GET /tools`: Returns tool metadata (`name`, `description`, JSON `args` schema) written specifically for LLM tool selection and error recovery.
- `POST /tools/{tool_name}`: Executes one of the 8 registered tools.
- `POST /reset`: Restores initial dataset state and clears `actions_log.jsonl`.

---

## 6. UI / UX Policy

- **Assignment Scope:** Per the project specification, **no UI is required and a UI earns no marks**. The deliverable is strictly the HTTP API service and test suite.
- **Future/Optional UI Reference:** If any developer-facing dashboard or companion UI is ever added later, it must adhere strictly to:
  - [`ux-design-rules.md`](file:///c:/Users/Ashut/OneDrive/Desktop/Projects/ux-design-rules.md)
  - [`ui-design-rules.md`](file:///c:/Users/Ashut/OneDrive/Desktop/Projects/ui-design-rules.md)
