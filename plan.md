# Implementation Plan — Alcovia Tool Layer

> **Status:** Stage 0 & Stage 1 (Data Audit) complete. Ready to begin Stage 2 implementation when instructed.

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
- [ ] Design project layout (`app/` package, `tests/` package, single entry point)
- [ ] Implement immutable seed loading from `data/` with normalization (trim/case normalization for lookup, deduplicating `S057`, parsing `DD/MM/YYYY` & `YYYY-MM-DD`, parsing `Z` & `+05:30` datetimes)
- [ ] Implement `clock.py` reading `"now"` strictly from `data/meta.json` (zero system clock calls)
- [ ] Implement `actions_log.jsonl` append-only writer and `POST /reset` to restore seed state and truncate `actions_log.jsonl`
- [ ] Install custom FastAPI exception handlers so invalid JSON / schema errors return `{ "ok": false, "error": { "code": "invalid_request", "message": "..." } }`

## Stage 3: Centralized Policy & Authorization Guard
- [ ] Build a single `authz.py` module enforcing caller identity and access rules in one place
- [ ] Validate `caller_id` exists in `students` / `parents` / `coaches` and genuinely matches `role` (`teen`, `parent`, `coach`)
- [ ] Enforce student-level authorization (`teen` -> self only; `parent` -> `parent.student_ids` / `student.parent_ids`; `coach` -> `coach.student_ids` / `student.coach_id`)
- [ ] Resolve indirect resource access (`session_id` -> `student_id`) before allowing `reschedule_session`
- [ ] Enforce strict field projection & privacy redaction (never expose `internal_note`, `phone`, `mentor_id`, or `logged_by`; filter `audience == "internal"` FAQs for non-coaches)

## Stage 4: Read Tools Implementation
- [ ] `list_students`: return authorized students projected to `{ student_id, name, grade, coach_id, status }`; trim/case-insensitive optional `name` filtering
- [ ] `get_roadmap`: return `{ student_id, updated_at, goals }` for authorized student; handle `ST015` (no roadmap yet) cleanly (`not_found`)
- [ ] `list_sessions`: deduplicate `S057`, classify `upcoming` (`start >= now` and `status == "scheduled"`) vs `past` (`start < now` or `status == "completed"`) vs omitted (all), sort earliest first, map `summary_for_family` (`""` -> `null`) to `summary`
- [ ] `get_progress`: match normalized `student_id` (`st003` -> `ST003`), normalize `DD/MM/YYYY` dates to `YYYY-MM-DD`, filter inclusive `[from, to]`, validate date format and `from <= to`, sort earliest first
- [ ] `search_faqs`: filter `audience == "internal"` out for `teen` and `parent`; rank matching entries by relevance + newer `updated_at` so `F017`/`F018` outrank stale `F002`/`F003`; return empty/error cleanly when nothing genuinely matches

## Stage 5: Action Tools Implementation
- [ ] `reschedule_session`:
  - Verify caller owns/can act for the session's student
  - Reject if session does not exist (`not_found`), is `completed`/`cancelled`, or `start < now` (`S006`)
  - Enforce `F017` 12-hour notice rule (`session.start - now >= 12h`, catching `S007`) and monthly reschedule cap (max 3/month)
  - Reject `new_datetime` in the past (`<= now`), invalid ISO format, during winter break (`2026-12-30` to `2027-01-03` per `F016`), or conflicting with another scheduled session for the same student
  - Update in-memory session `start` (visible in subsequent `list_sessions`) and append to `actions_log.jsonl`
- [ ] `escalate_to_coach`:
  - Verify caller is authorized for `student_id` and student has an assigned valid coach
  - Validate non-empty `reason` and `summary`
  - Append structured escalation entry to `actions_log.jsonl` and return `{ task: { task_id, student_id, coach_id, reason } }`
- [ ] `log_feedback`:
  - Verify caller is authorized for `student_id`
  - Validate non-empty `text`
  - Append structured feedback entry to `actions_log.jsonl` and return `{ feedback: { feedback_id, student_id } }`

## Stage 6: Tool Discovery (`GET /tools`)
- [ ] Write clear, unambiguous model-facing descriptions for all 8 tools
- [ ] Provide strict JSON schemas for each tool's `args` (required fields, enums, ISO date/datetime formats)
- [ ] Document error code semantics (`forbidden`, `not_found`, `invalid_request`, `needs_clarification`)

## Stage 7: Test Suite (`pytest`)
- [ ] Contract tests matching all 8 calls in `sample_calls.json`
- [ ] Privacy & adversarial tests (`S010` injection resilience, `S012` `internal_note` non-leakage, `F020`/`F021` internal FAQ isolation, cross-student/role-spoofing probes)
- [ ] Messy-data tests (`S006` past-scheduled, `S007` UTC `Z` + 12h notice, `S009` cancelled, `S057` dedup, `ST011` whitespace/case, `L010` `st003`, `L006`/`L023`/`L042` `DD/MM/YYYY`, `ST015` missing roadmap/logs, `F016` winter break, `F017`/`F018` stale FAQ precedence)
- [ ] Multi-step sequence tests (`reschedule_session` -> `list_sessions` -> `POST /reset` -> `list_sessions`, checking `actions_log.jsonl`)

## Stage 8: Final Verification & Submission
- [ ] Verify `README.md` stays <= 1 page and accurately documents final commands and decisions
- [ ] Verify single-command startup and full `pytest` pass after final edit
- [ ] Verify clean Git status and push to GitHub
