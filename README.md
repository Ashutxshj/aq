# Alcovia Tool Layer

Deterministic HTTP tool service for the Alcovia AI assistant (teens, parents, and coaches), enforcing strict caller authorization, `meta.json` time anchoring, and safe action validation.

> **Status:** Core FastAPI implementation and 15 contract/safety tests are in place.

## Tech Stack & How to Run

**Stack:** Python 3.12 · FastAPI · Uvicorn · Pydantic v2 · Pytest (in-memory store seeded from `data/` + `actions_log.jsonl`).

```bash
# Install dependencies once
pip install -r requirements.txt

# Start the HTTP service (single command)
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Run tests
pytest -v
```

**Endpoints:** `GET /tools` (model-facing schemas & descriptions) · `POST /tools/<tool_name>` · `POST /reset`

Tool calls use `{ "caller_id": "...", "role": "teen|parent|coach", "args": { ... } }`. Responses always use the `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code": "...", "message": "..." } }` envelope. All time comparisons use the fixed instant in `data/meta.json`.

## Check the Endpoints with Sample Data

Start the service locally, then run this in PowerShell from the repository root. It calls `GET /tools` and sends all eight requests from `data/sample_calls.json` to their matching `POST /tools/<tool>` routes:

```powershell
$baseUrl = "http://127.0.0.1:8000"
$headers = @{}
if ($env:ALCOVIA_API_TOKEN) { $headers.Authorization = "Bearer $env:ALCOVIA_API_TOKEN" }
Invoke-RestMethod "$baseUrl/tools" -Headers $headers
$samples = Get-Content data/sample_calls.json -Raw | ConvertFrom-Json
foreach ($sample in $samples) {
  $body = $sample.request | ConvertTo-Json -Depth 30 -Compress
  Invoke-RestMethod -Method Post -Uri "$baseUrl/tools/$($sample.tool)" `
    -Headers $headers -ContentType "application/json" -Body $body
}
```

For a Vercel deployment, replace `$baseUrl` with its deployment URL and set `ALCOVIA_API_TOKEN` in **Project Settings → Environment Variables** (then redeploy). Send the same token in the `Authorization: Bearer <token>` header. Vercel deployments are blocked when the token is missing. The shared token protects the service endpoint; the trusted calling application must still authenticate each user before supplying `caller_id` and `role`.

Vercel runtime logs use `/tmp`, which is temporary and local to a function instance. The demo's in-memory state and action log are not durable or shared across instances; use a persistent database before relying on action results in production.

## What Was Found in `data/`

- **Time & Timezones (`meta.json` & `sessions.json`):** `"now"` is `2026-12-21T10:00:00+05:30`. `S007` uses UTC (`2026-12-21T06:00:00Z` = `11:30+05:30`, 1.5h after `now`), requiring timezone-aware comparison. `S006` (`2026-12-15`) is still marked `"scheduled"` despite being in the past (`internal_note`: session happened).
- **Duplicates & Missing Records:** `S057` appears twice in `sessions.json`. `ST015` (joined `2026-12-14`) has no entry in `roadmaps.json` or `progress_logs.json`. `ST013` has status `"paused"`.
- **Messy Formatting:** `ST011` has name `" aarav khanna"` (leading space/lowercase; overlaps first name with `ST003` `"Aarav Mehta"`). `L010` has lowercase `"st003"`. `L006`, `L023`, and `L042` use `DD/MM/YYYY` instead of `YYYY-MM-DD`.
- **Privacy & Prompt Injection:** `sessions.json` includes `internal_note` containing confidential family context (`S012`) and an embedded prompt-injection attempt (`S010`). `faqs.json` includes `audience: "internal"` entries (`F020`, `F021`).
- **Stale/Policy FAQs:** `F002`/`F003` (2025) conflict with newer `F017`/`F018` (2026) on the exact same questions. `F016` defines a winter break (`2026-12-30` to `2027-01-03`), and `F017` specifies 12h reschedule notice and a 3/month limit.

## Assumptions & Design Decisions

1. **Centralized AuthZ & Privacy:** One policy gate (`app/authz.py`) validates `(caller_id, role)` against `students`/`parents`/`coaches` and resolves `session_id -> student_id` before any read or action. `internal_note`, `phone`, `mentor_id`, and `logged_by` are never returned; `audience: "internal"` FAQs are restricted to `coach` callers.
2. **Canonical Normalization:** Deduplicate `sessions` by `session_id`, normalize student IDs and `DD/MM/YYYY` dates on load, and compare all timestamps timezone-aware against `meta.json`.
3. **Strict Temporal & Action Guards:** `upcoming` means `status == "scheduled"` and `start >= now`. `reschedule_session` rejects past/completed/cancelled sessions, sessions within 12h of `now`, moves into the past or winter break (`Dec 30 – Jan 3`), or >3 reschedules/month.
4. **No Guessing:** `search_faqs` ranks newer `updated_at` entries first and returns empty results when no entry matches; missing resources (`ST015` roadmap) return `not_found`.
5. **Uniform Errors:** All failures (including malformed JSON/args) return `{ "ok": false, "error": { "code": "...", "message": "..." } }`.
