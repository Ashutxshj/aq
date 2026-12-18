# Implementation Plan — Alcovia Tool Layer

> **Status:** Planning & documentation complete. Do not write application code until `data/` is placed in the repo and audited in Stage 1.

---

## Stage 0: Repository & Documentation Setup
- [x] Initialize standalone Git repository (`alcovia-tool-layer`)
- [x] Add `.gitignore` for Python and runtime artifacts (`actions_log.jsonl`)
- [x] Create `plan.md`, `architecture.md`, `agent.md`, and `README.md`
- [ ] Copy/place the assignment `data/` directory into the repository root

## Stage 1: Data Audit & Contract Inspection
- [ ] Read every file in `data/` (`students.json`, `parents.json`, `coaches.json`, `roadmaps.json`, `sessions.json`, `progress_logs.json`, `faqs.json`, `meta.json`, `sample_calls.json`)
- [ ] Document exact response shapes from `sample_calls.json` for all 8 tools and `GET /tools`
- [ ] Check `meta.json` timestamp format and timezone conventions across all dated records
- [ ] Audit relational integrity across `students.json`, `parents.json`, and `coaches.json` (one-way links, missing IDs, multi-parent/multi-student links, duplicates)
- [ ] Audit messy data edge cases in `roadmaps.json`, `sessions.json`, `progress_logs.json`, and `faqs.json` (nulls, malformed dates, statuses, stale FAQs, private vs shared notes)
- [ ] Record all findings and explicit policy decisions in `README.md`

## Stage 2: Core State Store, Clock & Reset Mechanism
- [ ] Design project layout (`app/` package, `tests/` package, single entry point)
- [ ] Implement immutable seed loading from `data/` into an in-memory working store
- [ ] Implement `clock.py` reading "now" strictly from `meta.json` (zero `datetime.now()` / system clock calls)
- [ ] Implement `actions_log.jsonl` append-only writer and `POST /reset` to restore seed state and truncate `actions_log.jsonl`
- [ ] Ensure custom exception handling so malformed JSON / missing fields return `{ "ok": false, "error": { "code": "invalid_request", "message": "..." } }` instead of raw framework 422 responses

## Stage 3: Centralized Policy & Authorization Guard
- [ ] Build a single `authz.py` module enforcing caller identity and access rules in one place
- [ ] Validate `caller_id` exists in the dataset and genuinely matches the claimed `role` (`teen`, `parent`, `coach`)
- [ ] Enforce student-level authorization:
  - `teen`: only their own `student_id`
  - `parent`: only their linked student(s)
  - `coach`: only their assigned student(s)
- [ ] Resolve indirect resource access (`session_id` -> `student_id`) before allowing `reschedule_session`
- [ ] Enforce field-level redaction if any records contain role-restricted fields (e.g., internal coach notes)

## Stage 4: Read Tools Implementation
- [ ] `list_students`: return only students the caller is authorized to act for; support optional `name` filtering (handle no-match / partial match cleanly)
- [ ] `get_roadmap`: return goals and milestones for an authorized `student_id`
- [ ] `list_sessions`: return sessions for an authorized `student_id`, filtered by `upcoming` / `past` (using `meta.json`) or all when omitted
- [ ] `get_progress`: return progress entries for an authorized `student_id`, bounded by optional `from` / `to` dates (validate date order and format)
- [ ] `search_faqs`: implement grounded keyword/relevance matching against `faqs.json`; refuse or return empty/clarification when no entry genuinely answers the query (never return a weak nearest guess)

## Stage 5: Action Tools Implementation
- [ ] `reschedule_session`:
  - Verify caller owns/can act for the session's student
  - Validate session exists and is in a reschedulable state (not past, completed, or cancelled)
  - Validate `new_datetime` is valid ISO format and strictly in the future relative to `meta.json`
  - Check for scheduling conflicts if applicable
  - Update working store (visible in subsequent `list_sessions` calls) and append to `actions_log.jsonl`
- [ ] `escalate_to_coach`:
  - Verify caller is authorized for `student_id` and student has a valid assigned coach
  - Validate non-empty `reason` and `summary`
  - Append structured escalation entry to `actions_log.jsonl`
- [ ] `log_feedback`:
  - Verify caller is authorized for `student_id`
  - Validate non-empty `text`
  - Append structured feedback entry to `actions_log.jsonl`

## Stage 6: Tool Discovery (`GET /tools`)
- [ ] Define clear, unambiguous model-facing descriptions for all 8 tools
- [ ] Generate/verify strict JSON schemas for each tool's `args` (required vs optional fields, enums, date formats)
- [ ] Document error code semantics (`forbidden`, `not_found`, `invalid_request`, `needs_clarification`) so a calling LLM recovers cleanly

## Stage 7: Test Suite (`pytest`)
- [ ] Contract tests matching every example in `sample_calls.json`
- [ ] Authorization & privacy tests (cross-teen, cross-parent, cross-coach, spoofed role, unknown `caller_id`, indirect `session_id` access)
- [ ] Messy-data & boundary tests (date boundaries against `meta.json`, malformed dates, `from > to`, empty/nonsense FAQ queries, past/cancelled session rescheduling)
- [ ] Multi-step sequence tests (`reschedule_session` -> `list_sessions` -> `POST /reset` -> `list_sessions`, checking `actions_log.jsonl`)
- [ ] Input validation tests (unknown tool name, missing `args`, invalid `role`, bad JSON payload)

## Stage 8: Final Verification & Submission
- [ ] Update `README.md` with exact data findings, assumptions, and single-command run instructions (<= 1 page)
- [ ] Verify service starts cleanly with one command and passes all `pytest` checks
- [ ] Verify clean Git status (no stray runtime logs or temp files committed) and push to GitHub
