import json
import os
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from threading import RLock
from typing import Any

from app.errors import ToolError

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ACTION_LOG = Path("/tmp/actions_log.jsonl") if os.getenv("VERCEL") == "1" else ROOT / "actions_log.jsonl"
_lock = RLock()


def parse_datetime(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise ToolError("invalid_request", "Datetime must be a valid ISO 8601 timestamp with a timezone.")
    if result.tzinfo is None:
        raise ToolError("invalid_request", "Datetime must include a timezone.")
    return result


def parse_date(value: str) -> date:
    try:
        if "/" in value:
            return datetime.strptime(value, "%d/%m/%Y").date()
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ToolError("invalid_request", "Date must use YYYY-MM-DD format.")


def _read(name: str):
    with (DATA_DIR / name).open(encoding="utf-8") as handle:
        return json.load(handle)


def _normalize_id(value: str) -> str:
    return value.strip().upper()


def load_seed() -> dict[str, Any]:
    students = _read("students.json")
    for student in students:
        student["student_id"] = _normalize_id(student["student_id"])
        student["name"] = student["name"].strip()
        student["parent_ids"] = [_normalize_id(x) for x in student["parent_ids"]]
    parents = _read("parents.json")
    for parent in parents:
        parent["parent_id"] = _normalize_id(parent["parent_id"])
        parent["student_ids"] = [_normalize_id(x) for x in parent["student_ids"]]
    coaches = _read("coaches.json")
    for coach in coaches:
        coach["coach_id"] = _normalize_id(coach["coach_id"])
        coach["student_ids"] = [_normalize_id(x) for x in coach["student_ids"]]
    sessions, seen_sessions = [], set()
    for session in _read("sessions.json"):
        session = deepcopy(session)
        session["student_id"] = _normalize_id(session["student_id"])
        session["_start"] = parse_datetime(session["start"])
        session["start"] = session["_start"].isoformat()
        if session["session_id"] not in seen_sessions:
            sessions.append(session)
            seen_sessions.add(session["session_id"])
    logs = _read("progress_logs.json")
    for entry in logs:
        entry["student_id"] = _normalize_id(entry["student_id"])
        entry["_date"] = parse_date(entry["date"])
        entry["date"] = entry["_date"].isoformat()
    return {
        "students": {x["student_id"]: x for x in students},
        "parents": {x["parent_id"]: x for x in parents},
        "coaches": {x["coach_id"]: x for x in coaches},
        "roadmaps": {_normalize_id(x["student_id"]): x for x in _read("roadmaps.json")},
        "sessions": sessions,
        "progress_logs": logs,
        "faqs": _read("faqs.json"),
    }


class State:
    def __init__(self):
        self.seed = load_seed()
        self.reset()

    def reset(self):
        with _lock:
            self.data = deepcopy(self.seed)
            self.counters = {"task": 0, "feedback": 0}
            ACTION_LOG.write_text("", encoding="utf-8")

    def append_action(self, entry: dict[str, Any]):
        with _lock:
            with ACTION_LOG.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def next_id(self, kind: str) -> str:
        with _lock:
            self.counters[kind] += 1
            prefix = "T" if kind == "task" else "FB"
            return f"{prefix}-{self.counters[kind]:04d}"


state = State()
