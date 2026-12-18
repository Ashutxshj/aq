# Agent Context — Alcovia Tool Layer

Read this file before making changes to this repository.

## 1. Mission & Core Constraints

You are building the **tool layer** (HTTP service) for Alcovia's AI assistant serving teens (ages 11–18), parents, and guidance coaches.

**Non-negotiables:**
1. **Privacy first:** A caller (`caller_id`, `role`) only ever receives data and performs actions for students they are authorized for. Assume the LLM calling these tools can be prompt-injected into probing other students, spoofing roles, or requesting unauthorized actions.
2. **No wrong answers presented as right:** If the data does not support an answer (e.g., an FAQ query has no relevant match, a student has no data, a filter is ambiguous), say so or return `needs_clarification` / `not_found`. Never return a weak "nearest guess".
3. **Actions are real:** `reschedule_session`, `escalate_to_coach`, and `log_feedback` must enforce strict preconditions before mutating state or appending to `actions_log.jsonl`. Refused actions must have zero side effects.
4. **Use `meta.json` as "now":** Never call the system clock (`datetime.now()`, `date.today()`, etc.). Every date/time comparison must use the timestamp in `data/meta.json`.
5. **Preserve the HTTP contract:** Do not change request/response envelopes (`{ "ok": true, "data": ... }` / `{ "ok": false, "error": { "code": "...", "message": "..." } }`) or invent error codes outside `forbidden`, `not_found`, `invalid_request`, `needs_clarification`.

---

## 2. Mandatory First Step Before Coding

Before writing or editing application logic:
1. Check `plan.md` to see the current stage.
2. **Read all files in `data/`** (`students.json`, `parents.json`, `coaches.json`, `roadmaps.json`, `sessions.json`, `progress_logs.json`, `faqs.json`, `meta.json`, `sample_calls.json`).
   - Operations data is intentionally messy—expect inconsistencies, broken/asymmetric links, edge-case dates, or ambiguous records.
   - Match the exact output shapes in `sample_calls.json`.
   - Record all discoveries and policy assumptions in `README.md`.

---

## 3. Tech Stack & Implementation Guidelines

- **Stack:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, Pytest. Keep dependencies minimal and startup to a single command.
- **Centralize policy:** Put all identity/role/ownership checks in `app/authz.py`. Do not scatter authorization checks across individual tool functions.
- **Override framework errors:** FastAPI's default 422 validation payload violates the tool response contract. Install custom exception handlers so invalid JSON, unknown tools, and schema errors return `{ "ok": false, "error": { "code": "...", "message": "..." } }`.
- **Write model-grade tool descriptions:** `GET /tools` is read by an LLM to choose tools and recover from errors. Include clear descriptions, exact parameter formats (ISO dates, allowed enums), and expected error behavior.
- **Test adversarially:** Write `pytest` tests covering `sample_calls.json` parity, cross-caller privacy violations, messy-data edge cases, FAQ non-matches, invalid reschedules, and multi-step sequences across `POST /reset`.

---

## 4. UI / UX Guidelines

- **Current Deliverable:** No UI is needed for this assignment (a UI earns no marks). Do not build a frontend unless explicitly requested by the user.
- **If any UI, wireframe, or frontend code is ever requested:** You **must** read and strictly enforce both design directive files before generating any UI:
  - UX Rules (Laws of UX): `C:\Users\Ashut\OneDrive\Desktop\Projects\ux-design-rules.md`
  - UI Rules (Visual hierarchy, grayscale-first, HSB color, whitespace, lighting, states): `C:\Users\Ashut\OneDrive\Desktop\Projects\ui-design-rules.md`
