from app.errors import ToolError
from app.store import State

ROLES = {"teen", "parent", "coach"}


def identity(state: State, caller_id: str, role: str) -> dict:
    if not isinstance(caller_id, str) or not isinstance(role, str) or role not in ROLES:
        raise ToolError("forbidden", "Caller identity or role is not recognized.")
    caller_id = caller_id.strip().upper()
    collection, key = {
        "teen": (state.data["students"], caller_id),
        "parent": (state.data["parents"], caller_id),
        "coach": (state.data["coaches"], caller_id),
    }[role]
    caller = collection.get(key)
    if caller is None:
        raise ToolError("forbidden", "Caller identity does not match the supplied role.")
    return caller


def authorize_student(state: State, caller: dict, role: str, student_id: str) -> dict:
    if not isinstance(student_id, str) or not student_id.strip():
        raise ToolError("invalid_request", "student_id is required.")
    student_id = student_id.strip().upper()
    student = state.data["students"].get(student_id)
    if student is None:
        raise ToolError("not_found", "Student was not found.")
    allowed = False
    if role == "teen":
        allowed = caller["student_id"] == student_id
    elif role == "parent":
        allowed = student_id in caller["student_ids"] and caller["parent_id"] in student["parent_ids"]
    elif role == "coach":
        allowed = student_id in caller["student_ids"] and student["coach_id"] == caller["coach_id"]
    if not allowed:
        raise ToolError("forbidden", "Caller is not authorized for this student.")
    return student


def authorize_session(state: State, caller: dict, role: str, session_id: str) -> tuple[dict, dict]:
    if not isinstance(session_id, str) or not session_id.strip():
        raise ToolError("invalid_request", "session_id is required.")
    session = next((s for s in state.data["sessions"] if s["session_id"] == session_id.strip()), None)
    if session is None:
        raise ToolError("not_found", "Session was not found.")
    student = authorize_student(state, caller, role, session["student_id"])
    return session, student
