# System Architecture — Alcovia Tool Layer

## 1. Design Philosophy

> *"A model can be talked into things; code cannot."*

This service is a deterministic, fail-closed HTTP tool execution boundary sitting between an AI assistant and Alcovia's operational data. Every request carries an authenticated `(caller_id, role)` identity from the app; the tool layer never trusts model-supplied arguments to bypass ownership, time bounds, or data validity.

Key architectural principles:
1. **Single Enforcement Point:** Authorization, identity verification, and data redaction live in one centralized policy module—never duplicated or ad-hoc inside individual handlers.
2. **Deterministic Time Anchor:** All temporal logic reads `"now"` exclusively from `data/meta.json` (`2026-12-21T10:00:00+05:30`, `Asia/Kolkata`), never the host OS clock.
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
├── data/                  # Synthetic dataset (read-only seed source)
├── app/
│   ├── __init__.py
│   ├── main.py            # FastAPI app, HTTP routes, global exception -> envelope mapping
│   ├── store.py           # Seed loader, normalization, in-memory state, actions_log.jsonl, reset()
│   ├── clock.py           # Current datetime helper sourced strictly from data/meta.json
│   ├── authz.py           # Centralized identity, role, student/session ownership & redaction policy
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
  │  Confirm `caller_id` exists in that role's table (`forbidden` if unknown/mismatched)
  ▼
[3. Argument Schema Validation]
  │  Validate tool-specific `args` types, required fields, ISO dates (`invalid_request` / `needs_clarification`)
  ▼
[4. Resource Resolution & Authorization (`authz.py`)]
  │  Resolve target `student_id` (directly or via `session_id` -> `student_id`)
  │  Verify caller has relationship to target student (`forbidden` if unauthorized, `not_found` if missing)
  ▼
[5. Tool Execution & State Mutation]
  │  Read tools: query normalized store, apply `clock.py` bounds, apply field projection/audience rules
  │  Action tools: enforce business preconditions -> mutate in-memory state -> append to `actions_log.jsonl`
  ▼
[6. Uniform JSON Response]
     `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code": "...", "message": "..." } }`
```

---

## 5. Data-Driven Invariants & Normalization Rules

Auditing `data/` established the following concrete invariants enforced at load/query time:

1. **Centralized Authorization (`authz.py`):**
   - `teen` (`ST*`) may access only their own `student_id`.
   - `parent` (`P*`) may access only their linked `student_ids` (e.g., `P004` -> `ST005`, `ST006`; `ST008` -> `P006`, `P007`).
   - `coach` (`C*`) may access only their assigned `student_ids`.
   - Indirect resources (`reschedule_session` via `session_id`) resolve `session.student_id` and run the same ownership check.
2. **Privacy & Field Projection:**
   - `sessions.json` contains `internal_note` (including confidential family-sensitive notes like `S012` and prompt-injection text in `S010`). Responses project only the contract fields (`session_id`, `student_id`, `type`, `mentor_name`, `start`, `duration_min`, `status`, `summary`), mapping empty `summary_for_family` to `null` and never exposing `internal_note` or `mentor_id`.
   - `faqs.json` contains `audience: "internal"` entries (`F020`, `F021`) which are strictly excluded unless `role == "coach"`.
   - `list_students` and `get_progress` omit sensitive/internal fields (`phone`, `parent_ids`, `joined_on`, `logged_by`) per `sample_calls.json`.
3. **Data Normalization & Deduplication (`store.py`):**
   - Deduplicate `sessions.json` by `session_id` (`S057` appears twice).
   - Parse all session `start` timestamps as timezone-aware datetimes (`Z` and `+05:30` normalized against `meta.json` `Asia/Kolkata`) so `S007` (`2026-12-21T06:00:00Z` = `11:30+05:30`) is correctly classified relative to `now` (`10:00+05:30`).
   - Normalize `progress_logs.json` `student_id` case (`"st003"` -> `"ST003"`) and mixed date formats (`DD/MM/YYYY` in `L006`, `L023`, `L042` -> `YYYY-MM-DD`).
   - Trim/case-fold student names during search (`" aarav khanna"` in `ST011`).
4. **Business & Safety Rules:**
   - `list_sessions(status="upcoming")` returns `scheduled` sessions with `start >= now` (excluding stale past-scheduled `S006` and `cancelled` `S009`).
   - `reschedule_session` rejects past/completed/cancelled sessions (`S006`, `S009`), sessions within the 12-hour notice window (`S007` per `F017`), target times in the past or during winter break (`2026-12-30`–`2027-01-03` per `F016`), monthly reschedules exceeding 3 (`F017`), or overlapping student sessions.
   - `search_faqs` prioritizes newer `updated_at` entries when questions overlap (`F017` over `F002`; `F018` over `F003`) and returns empty results rather than guessing when no entry matches.
   - `get_roadmap` returns `not_found` cleanly for `ST015` (who has no roadmap entry yet).

---

## 6. UI / UX Policy

- **Assignment Scope:** Per the project specification, **no UI is required and a UI earns no marks**. The deliverable is strictly the HTTP API service and test suite.
- **Future/Optional UI Reference:** If any developer-facing dashboard or companion UI is ever added later, it must adhere strictly to:
  - [`ux-design-rules.md`](file:///c:/Users/Ashut/OneDrive/Desktop/Projects/ux-design-rules.md)
  - [`ui-design-rules.md`](file:///c:/Users/Ashut/OneDrive/Desktop/Projects/ui-design-rules.md)
