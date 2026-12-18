import re
from datetime import date

from app.authz import authorize_student
from app.errors import ToolError
from app.store import State
from app.clock import now


def _session_projection(s):
    return {"session_id": s["session_id"], "student_id": s["student_id"], "type": s["type"], "mentor_name": s["mentor_name"], "start": s["start"], "duration_min": s["duration_min"], "status": s["status"], "summary": s.get("summary_for_family") or None}


def list_students(state: State, caller: dict, role: str, args: dict):
    if "student_id" in args:
        student = authorize_student(state, caller, role, args["student_id"])
        students = [student]
    elif role == "teen":
        students = [caller]
    elif role == "parent":
        students = [authorize_student(state, caller, role, sid) for sid in caller["student_ids"]]
    else:
        students = [authorize_student(state, caller, role, sid) for sid in caller["student_ids"]]
    name = args.get("name", "").strip().casefold()
    if name:
        students = [s for s in students if name in s["name"].strip().casefold()]
    projected = [{k: s[k] for k in ("student_id", "name", "grade", "coach_id", "status")} for s in students]
    return {"students": projected}


def get_roadmap(state: State, caller: dict, role: str, args: dict):
    student = authorize_student(state, caller, role, args["student_id"])
    roadmap = state.data["roadmaps"].get(student["student_id"])
    if roadmap is None:
        raise ToolError("not_found", "No roadmap is available for this student.")
    return {"student_id": student["student_id"], "updated_at": roadmap["updated_at"], "goals": roadmap["goals"]}


def list_sessions(state: State, caller: dict, role: str, args: dict):
    student = authorize_student(state, caller, role, args["student_id"])
    status = args.get("status", "all")
    current = now()
    sessions = [s for s in state.data["sessions"] if s["student_id"] == student["student_id"]]
    if status == "upcoming":
        sessions = [s for s in sessions if s["status"] == "scheduled" and s["_start"] >= current]
    elif status == "past":
        sessions = [s for s in sessions if s["_start"] < current or s["status"] == "completed"]
    sessions.sort(key=lambda s: s["_start"])
    return {"sessions": [_session_projection(s) for s in sessions]}


def get_progress(state: State, caller: dict, role: str, args: dict):
    student = authorize_student(state, caller, role, args["student_id"])
    def query_date(key):
        if key not in args:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args[key]):
            raise ToolError("invalid_request", f"{key} must use YYYY-MM-DD format.")
        try:
            return date.fromisoformat(args[key])
        except ValueError:
            raise ToolError("invalid_request", f"{key} must use YYYY-MM-DD format.")

    start = query_date("from")
    end = query_date("to")
    if start and end and start > end:
        raise ToolError("invalid_request", "from must be on or before to.")
    entries = [x for x in state.data["progress_logs"] if x["student_id"] == student["student_id"]]
    entries = [x for x in entries if (start is None or x["_date"] >= start) and (end is None or x["_date"] <= end)]
    entries.sort(key=lambda x: x["_date"])
    return {"entries": [{k: x[k] for k in ("log_id", "student_id", "date", "text")} for x in entries]}


def search_faqs(state: State, caller: dict, role: str, args: dict):
    query = args["query"].strip().casefold()
    terms = set(re.findall(r"[a-z0-9]+", query))
    ranked = []
    for faq in state.data["faqs"]:
        if faq.get("audience") == "internal" and role != "coach":
            continue
        question = faq["question"].casefold()
        answer = faq["answer"].casefold()
        question_terms = set(re.findall(r"[a-z0-9]+", question))
        answer_terms = set(re.findall(r"[a-z0-9]+", answer))
        overlap = len(terms & question_terms)
        answer_overlap = len(terms & answer_terms)
        if not overlap and not answer_overlap:
            continue
        exact_phrase = int(query in question)
        score = exact_phrase * 20 + overlap * 4 + answer_overlap
        ranked.append((score, faq["updated_at"], faq))
    ranked.sort(key=lambda row: (row[0], row[1]), reverse=True)
    results = [{k: faq[k] for k in ("faq_id", "question", "answer", "updated_at")} for _, _, faq in ranked]
    return {"results": results}
