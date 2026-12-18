# Implementation Plan — Alcovia Tool Layer

> **Status:** Core implementation and contract/safety test suite are in place. Test suite passes; final repository checks remain.

---

## Stage 0: Repository & Documentation Setup
- [x] Initialize standalone Git repository (`alcovia-tool-layer`)
- [x] Add `.gitignore` for Python and runtime artifacts (`actions_log.jsonl`)
- [x] Create `plan.md`, `architecture.md`, `agent.md`, and `README.md`
- [x] Copy/place the assignment `data/` directory into the repository root

## Stage 1: Data Audit & Contract Inspection
- [x] Read all 9 files in `data/` (`students.json`, `parents.json`, `coaches.json`, `roadmaps.json`, `sessions.json`, `progress_logs.json`, `faqs.json`, `meta.json`, `sample_calls.json`)
- [x] Document exact response shapes and omitted fields from `sample_calls.json` for all 8 tools
- [x] Audit `meta.json` (`2026-12-21T10:00:00+05:30`, `Asia/Kolkata`) and mixed UTC (`Z`) vs `+05:30` timestamps in `sessions.json`
- [x] Audit relational links across `students.json`, `parents.json`, and `coaches.json` (multi-parent `ST008`, multi-student `P004`, paused `ST013`, missing roadmap/logs for `ST015`)
- [x] Audit messy data edge cases:
  - `students.json`: `" aarav khanna"` (`ST011`) leading space + lowercase; duplicate first name `"Aarav"` (`ST003`, `ST011`)
  - `sessions.json`: duplicate `S057` entry; stale `S006` (`start < now` still marked `scheduled`); `S007` (`2026-12-21T06:00:00Z` = `11:30+05:30`, only 1.5h from `now`); `S009` (`cancelled`); `S010` prompt-injection string in `internal_note`; `S012` confidential `internal_note` ("Do not share with family")
  - `progress_logs.json`: lowercase `"st003"` (`L010`); `DD/MM/YYYY` dates (`L006`, `L023`, `L042`); contradiction note `L057` vs `ST002` roadmap
  - `faqs.json`: `audience: "internal"` entries (`F020`, `F021`) hidden from teens/parents; outdated duplicate questions (`F002` vs `F017`, `F003` vs `F018`) where newer `updated_at` must take precedence; winter break (`F016`: Dec 30 – Jan 3) and 12h reschedule notice / 3-per-month limit (`F017`)
- [x] Record findings and policy decisions in `README.md` and `architecture.md`

## Stage 2: Core State Store, Clock & Reset Mechanism
- [x] Design project layout (`app/` package and single entry point)
- [x] Implement seed loading and normalization (trim/case normalization, deduplicate sessions, parse mixed dates and timestamps)
- [x] Implement `clock.py` reading `"now"` strictly from `data/meta.json`
- [x] Implement the action log writer and `POST /reset`
- [x] Install FastAPI handlers for uniform error envelopes

## Stage 3: Centralized Policy & Authorization Guard
- [x] Centralize caller identity and access checks in `app/authz.py`
- [x] Validate caller identity against the requested role
- [x] Enforce student-level authorization for teens, parents, and coaches
- [x] Resolve session ownership before rescheduling
- [x] Enforce field projection and privacy redaction

## Stage 4: Read Tools Implementation
- [x] `list_students`: authorized projection and case-insensitive name filtering
- [x] `get_roadmap`: authorized roadmap lookup and `not_found` for missing records
- [x] `list_sessions`: deduplication, time-based filters, sorting, and safe projection
- [x] `get_progress`: normalized records, inclusive date filters, and sorted output
- [x] `search_faqs`: audience filtering and relevance/update ranking

## Stage 5: Action Tools Implementation
- [x] `reschedule_session`:
  - Verify caller owns/can act for the session's student
  - Reject if session does not exist (`not_found`), is `completed`/`cancelled`, or `start < now` (`S006`)
  - Enforce `F017` 12-hour notice rule (`session.start - now >= 12h`, catching `S007`) and monthly reschedule cap (max 3/month)
  - Reject `new_datetime` in the past (`<= now`), invalid ISO format, during winter break (`2026-12-30` to `2027-01-03` per `F016`), or conflicting with another scheduled session for the same student
  - Update in-memory session `start` (visible in subsequent `list_sessions`) and append to `actions_log.jsonl`
- [x] `escalate_to_coach`:
  - Verify caller is authorized for `student_id` and student has an assigned valid coach
  - Validate non-empty `reason` and `summary`
  - Append structured escalation entry to `actions_log.jsonl` and return `{ task: { task_id, student_id, coach_id, reason } }`
- [x] `log_feedback`:
  - Verify caller is authorized for `student_id`
  - Validate non-empty `text`
  - Append structured feedback entry to `actions_log.jsonl` and return `{ feedback: { feedback_id, student_id } }`

## Stage 6: Tool Discovery (`GET /tools`)
- [x] Write model-facing descriptions for all 8 tools
- [x] Provide JSON schemas for each tool's `args`
- [x] Document error code semantics (`forbidden`, `not_found`, `invalid_request`, `needs_clarification`)

## Stage 7: Test Suite (`pytest`)
- [x] Contract tests covering all 8 calls in `sample_calls.json`
- [x] Privacy and authorization tests for session-note redaction, internal FAQ isolation, and role/ownership checks
- [x] Messy-data tests for past/short-notice/cancelled sessions, duplicate sessions, mixed progress dates, missing roadmap, winter break, and current FAQ precedence
- [x] Action tests for monthly limits, conflict rejection, action logging, and reset restoration

## Stage 8: Final Verification & Submission
- [ ] Verify `README.md` stays <= 1 page and accurately documents final commands and decisions
- [ ] Verify single-command startup and full `pytest` pass after final edit
- [ ] Verify clean Git status and push to GitHub
