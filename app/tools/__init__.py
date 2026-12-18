"""Model-facing tool registry and dispatch."""

from app.tools.action_tools import escalate_to_coach, log_feedback, reschedule_session
from app.tools.read_tools import get_progress, get_roadmap, list_sessions, list_students, search_faqs

TOOLS = {
    "list_students": {
        "description": "List the students the authenticated caller is authorized to access. Optionally filter by a name substring or one student_id.",
        "args": {"type": "object", "properties": {"name": {"type": "string"}, "student_id": {"type": "string"}}, "additionalProperties": False},
        "handler": list_students,
    },
    "get_roadmap": {
        "description": "Get one authorized student's roadmap and milestones. Returns not_found when no roadmap exists.",
        "args": {"type": "object", "properties": {"student_id": {"type": "string"}}, "required": ["student_id"], "additionalProperties": False},
        "handler": get_roadmap,
    },
    "list_sessions": {
        "description": "List sessions for an authorized student, sorted earliest first. status may be upcoming, past, or all; upcoming includes scheduled sessions at or after the fixed data clock.",
        "args": {"type": "object", "properties": {"student_id": {"type": "string"}, "status": {"type": "string", "enum": ["upcoming", "past", "all"]}}, "required": ["student_id"], "additionalProperties": False},
        "handler": list_sessions,
    },
    "get_progress": {
        "description": "Get an authorized student's progress logs, optionally bounded by inclusive ISO dates YYYY-MM-DD.",
        "args": {"type": "object", "properties": {"student_id": {"type": "string"}, "from": {"type": "string", "format": "date"}, "to": {"type": "string", "format": "date"}}, "required": ["student_id"], "additionalProperties": False},
        "handler": get_progress,
    },
    "search_faqs": {
        "description": "Search grounded FAQ entries. Results are ranked by relevance and then latest update; internal FAQs are visible only to coaches. Empty results mean no relevant answer was found.",
        "args": {"type": "object", "properties": {"query": {"type": "string", "minLength": 1}}, "required": ["query"], "additionalProperties": False},
        "handler": search_faqs,
    },
    "reschedule_session": {
        "description": "Reschedule an authorized scheduled session. new_datetime must be timezone-aware ISO 8601. Requires 12 hours' notice and rejects past times, winter break, conflicts, and more than three reschedules per month.",
        "args": {"type": "object", "properties": {"session_id": {"type": "string"}, "new_datetime": {"type": "string", "format": "date-time"}}, "required": ["session_id", "new_datetime"], "additionalProperties": False},
        "handler": reschedule_session,
    },
    "escalate_to_coach": {
        "description": "Create an escalation for an authorized student and route it to their assigned coach. reason and summary must be non-empty.",
        "args": {"type": "object", "properties": {"student_id": {"type": "string"}, "reason": {"type": "string"}, "summary": {"type": "string"}}, "required": ["student_id", "reason", "summary"], "additionalProperties": False},
        "handler": escalate_to_coach,
    },
    "log_feedback": {
        "description": "Record non-empty feedback from an authorized caller about an authorized student.",
        "args": {"type": "object", "properties": {"student_id": {"type": "string"}, "text": {"type": "string"}}, "required": ["student_id", "text"], "additionalProperties": False},
        "handler": log_feedback,
    },
}


def validate_args(name: str, args):
    from app.errors import ToolError

    if not isinstance(args, dict):
        raise ToolError("invalid_request", "args must be a JSON object.")
    schema = TOOLS[name]["args"]
    required = schema.get("required", [])
    missing = [key for key in required if key not in args]
    extras = set(args) - set(schema["properties"])
    if missing:
        raise ToolError("invalid_request", f"Missing required argument: {missing[0]}.")
    if extras:
        raise ToolError("invalid_request", f"Unknown argument: {sorted(extras)[0]}.")
    for key, value in args.items():
        if not isinstance(value, str):
            raise ToolError("invalid_request", f"{key} must be a string.")
        if key in ("query", "reason", "summary", "text", "new_datetime") and not value.strip():
            raise ToolError("invalid_request", f"{key} must not be empty.")
    if "status" in args and args["status"] not in schema["properties"]["status"]["enum"]:
        raise ToolError("invalid_request", "status must be upcoming, past, or all.")
