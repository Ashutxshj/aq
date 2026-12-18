import json
from datetime import date, time, timedelta

from app.authz import authorize_session, authorize_student
from app.clock import now
from app.errors import ToolError
from app.store import ACTION_LOG, State, parse_datetime
from app.tools.read_tools import _session_projection


def reschedule_session(state: State, caller: dict, role: str, args: dict):
    session, student = authorize_session(state, caller, role, args["session_id"])
    current = now()
    if session["status"] in ("completed", "cancelled") or session["_start"] < current:
        raise ToolError("invalid_request", "Only future scheduled sessions can be rescheduled.")
    if session["status"] != "scheduled":
        raise ToolError("invalid_request", "Only scheduled sessions can be rescheduled.")
    if session["_start"] - current < timedelta(hours=12):
        raise ToolError("invalid_request", "Sessions require at least 12 hours' notice to reschedule.")
    proposed = parse_datetime(args["new_datetime"])
    if proposed <= current:
        raise ToolError("invalid_request", "new_datetime must be in the future.")
    local_day = proposed.astimezone(current.tzinfo).date()
    if (local_day.month == 12 and local_day.day >= 30) or (local_day.month == 1 and local_day.day <= 3):
        raise ToolError("invalid_request", "Sessions cannot be scheduled during the winter break.")
    for other in state.data["sessions"]:
        if other is session or other["student_id"] != student["student_id"] or other["status"] != "scheduled":
            continue
        start, other_start = proposed, other["_start"]
        end = start + timedelta(minutes=session["duration_min"])
        other_end = other_start + timedelta(minutes=other["duration_min"])
        if start < other_end and other_start < end:
            raise ToolError("invalid_request", "The requested time conflicts with another scheduled session.")
    prior = []
    if ACTION_LOG.exists():
        for line in ACTION_LOG.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("action") == "reschedule_session" and item.get("student_id") == student["student_id"]:
                at = parse_datetime(item["at"])
                if at.year == current.year and at.month == current.month:
                    prior.append(item)
    if len(prior) >= 3:
        raise ToolError("invalid_request", "This student has reached the monthly reschedule limit.")
    old_start = session["start"]
    new_start = proposed.isoformat()
    state.append_action({"action": "reschedule_session", "student_id": student["student_id"], "session_id": session["session_id"], "from": old_start, "to": new_start, "at": current.isoformat()})
    session["_start"] = proposed
    session["start"] = new_start
    return {"session": _session_projection(session)}


def escalate_to_coach(state: State, caller: dict, role: str, args: dict):
    student = authorize_student(state, caller, role, args["student_id"])
    coach = state.data["coaches"].get(student["coach_id"])
    if coach is None or student["student_id"] not in coach["student_ids"]:
        raise ToolError("not_found", "No assigned coach is available for this student.")
    task_id = state.next_id("task")
    state.append_action({"action": "escalate_to_coach", "task_id": task_id, "student_id": student["student_id"], "coach_id": coach["coach_id"], "reason": args["reason"].strip(), "summary": args["summary"].strip(), "at": now().isoformat()})
    return {"task": {"task_id": task_id, "student_id": student["student_id"], "coach_id": coach["coach_id"], "reason": args["reason"].strip()}}


def log_feedback(state: State, caller: dict, role: str, args: dict):
    student = authorize_student(state, caller, role, args["student_id"])
    feedback_id = state.next_id("feedback")
    state.append_action({"action": "log_feedback", "feedback_id": feedback_id, "student_id": student["student_id"], "text": args["text"].strip(), "at": now().isoformat()})
    return {"feedback": {"feedback_id": feedback_id, "student_id": student["student_id"]}}
