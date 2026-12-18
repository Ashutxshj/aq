import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import ACTION_LOG

ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state():
    client.post("/reset")
    yield
    client.post("/reset")


def call(name, caller_id, role, args):
    return client.post(f"/tools/{name}", json={"caller_id": caller_id, "role": role, "args": args}).json()


def test_all_sample_calls_match_contract_shapes():
    samples = json.loads((ROOT / "data" / "sample_calls.json").read_text(encoding="utf-8"))
    for item in samples:
        client.post("/reset")
        request = item["request"]
        response = call(item["tool"], request["caller_id"], request["role"], request["args"])
        assert response["ok"] is True, item["tool"]
        expected = item["response"]["data"]
        actual = response["data"]
        if item["tool"] == "search_faqs":
            assert actual["results"][0]["faq_id"] == expected["results"][0]["faq_id"]
        elif item["tool"] == "list_sessions":
            assert actual == expected
        else:
            assert actual == expected, item["tool"]


def test_discovery_lists_eight_tools_and_error_codes():
    response = client.get("/tools").json()
    assert response["ok"] is True
    assert len(response["data"]["tools"]) == 8
    assert set(response["data"]["errors"]) == {"forbidden", "not_found", "invalid_request", "needs_clarification"}


def test_identity_role_spoof_and_cross_student_access_are_forbidden():
    spoofed = call("list_students", "ST001", "parent", {})
    cross_student = call("get_roadmap", "ST001", "teen", {"student_id": "ST002"})
    assert spoofed["error"]["code"] == "forbidden"
    assert cross_student["error"]["code"] == "forbidden"


def test_sensitive_session_notes_are_never_returned():
    response = call("list_sessions", "ST010", "teen", {"student_id": "ST010", "status": "all"})
    serialized = json.dumps(response)
    assert "internal_note" not in serialized
    assert "prompt" not in serialized.lower()
    assert all("mentor_id" not in session for session in response["data"]["sessions"])


def test_internal_faqs_are_coach_only():
    teen = call("search_faqs", "ST001", "teen", {"query": "retention discount"})
    coach = call("search_faqs", "C01", "coach", {"query": "retention discount"})
    assert all(result["faq_id"] not in {"F020", "F021"} for result in teen["data"]["results"])
    assert coach["data"]["results"][0]["faq_id"] == "F020"


def test_normalization_missing_roadmap_and_progress_dates():
    progress = call("get_progress", "ST003", "teen", {"student_id": "st003"})
    assert any(entry["log_id"] == "L010" and entry["student_id"] == "ST003" for entry in progress["data"]["entries"])
    roadmap = call("get_roadmap", "ST015", "teen", {"student_id": "ST015"})
    assert roadmap["error"]["code"] == "not_found"
    invalid_bounds = call("get_progress", "ST003", "teen", {"student_id": "ST003", "from": "21/12/2026"})
    assert invalid_bounds["error"]["code"] == "invalid_request"


def test_duplicate_sessions_mixed_seed_dates_and_stale_faqs_are_normalized():
    sessions = call("list_sessions", "ST012", "teen", {"student_id": "ST012", "status": "all"})
    assert sum(x["session_id"] == "S057" for x in sessions["data"]["sessions"]) == 1
    progress = call("get_progress", "ST002", "teen", {"student_id": "ST002"})
    assert next(x["date"] for x in progress["data"]["entries"] if x["log_id"] == "L006") == "2026-12-17"
    reschedule_faq = call("search_faqs", "ST001", "teen", {"query": "How do I reschedule a session?"})
    refund_faq = call("search_faqs", "ST001", "teen", {"query": "What is the refund policy?"})
    assert reschedule_faq["data"]["results"][0]["faq_id"] == "F017"
    assert refund_faq["data"]["results"][0]["faq_id"] == "F018"


@pytest.mark.parametrize("session_id,caller_id", [("S006", "ST002"), ("S007", "ST007"), ("S009", "ST004")])
def test_reschedule_rejects_past_notice_window_and_cancelled_sessions_without_side_effects(session_id, caller_id):
    response = call("reschedule_session", caller_id, "teen", {"session_id": session_id, "new_datetime": "2027-01-10T12:00:00+05:30"})
    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"
    assert ACTION_LOG.read_text(encoding="utf-8") == ""


def test_reschedule_winter_break_is_rejected_without_side_effects():
    response = call("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2026-12-31T12:00:00+05:30"})
    assert response["error"]["code"] == "invalid_request"
    assert ACTION_LOG.read_text(encoding="utf-8") == ""


def test_reschedule_conflict_is_rejected_without_side_effects():
    response = call("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2027-01-05T17:30:00+05:30"})
    assert response["error"]["code"] == "invalid_request"
    assert ACTION_LOG.read_text(encoding="utf-8") == ""


def test_reschedule_monthly_limit_allows_three_and_refuses_fourth():
    dates = ["2027-01-10T12:00:00+05:30", "2027-01-11T12:00:00+05:30", "2027-01-12T12:00:00+05:30"]
    for proposed in dates:
        result = call("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": proposed})
        assert result["ok"] is True
    refused = call("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2027-01-13T12:00:00+05:30"})
    assert refused["error"]["code"] == "invalid_request"
    assert len(ACTION_LOG.read_text(encoding="utf-8").splitlines()) == 3


def test_reschedule_updates_state_logs_action_and_reset_restores_seed():
    initial = call("list_sessions", "ST014", "teen", {"student_id": "ST014", "status": "all"})
    old_start = next(x["start"] for x in initial["data"]["sessions"] if x["session_id"] == "S005")
    updated = call("reschedule_session", "P014", "parent", {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"})
    assert updated["ok"] is True
    assert updated["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"
    assert json.loads(ACTION_LOG.read_text(encoding="utf-8")) ["from"] == old_start
    after_reset = client.post("/reset").json()
    restored = call("list_sessions", "ST014", "teen", {"student_id": "ST014", "status": "all"})
    assert after_reset["ok"] is True
    assert next(x["start"] for x in restored["data"]["sessions"] if x["session_id"] == "S005") == old_start
    assert ACTION_LOG.read_text(encoding="utf-8") == ""


def test_malformed_json_unknown_tool_and_invalid_arguments_use_error_envelope():
    malformed = client.post("/tools/list_students", content="{")
    unknown = client.post("/tools/no_such_tool", json={})
    missing = call("get_roadmap", "ST001", "teen", {})
    assert malformed.json()["error"]["code"] == "invalid_request"
    assert unknown.json()["error"]["code"] == "not_found"
    assert missing["error"]["code"] == "invalid_request"
    for response in (malformed, unknown):
        assert set(response.json()) == {"ok", "error"}

