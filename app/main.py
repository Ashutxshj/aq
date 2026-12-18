import json
import hmac
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.authz import identity
from app.errors import ToolError
from app.store import state
from app.tools import TOOLS, validate_args

app = FastAPI(title="Alcovia Tool Layer", version="0.1.0")


def ok(data):
    return {"ok": True, "data": data}


def error(code: str, message: str):
    return {"ok": False, "error": {"code": code, "message": message}}


@app.middleware("http")
async def require_service_token(request: Request, call_next):
    expected = os.getenv("ALCOVIA_API_TOKEN")
    running_on_vercel = os.getenv("VERCEL") == "1"
    if running_on_vercel and not expected:
        return JSONResponse(status_code=200, content=error("forbidden", "API service token is not configured."))
    if expected:
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied, f"Bearer {expected}"):
            return JSONResponse(status_code=200, content=error("forbidden", "A valid bearer token is required."))
    return await call_next(request)


@app.exception_handler(ToolError)
async def tool_error_handler(_request: Request, exc: ToolError):
    return JSONResponse(status_code=200, content=error(exc.code, exc.message))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, _exc: RequestValidationError):
    return JSONResponse(status_code=200, content=error("invalid_request", "Request does not match the required JSON format."))


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_request: Request, exc: StarletteHTTPException):
    code = "not_found" if exc.status_code == 404 else "invalid_request"
    message = "Tool was not found." if code == "not_found" else "Request could not be processed."
    return JSONResponse(status_code=200, content=error(code, message))


@app.get("/tools")
async def discover_tools():
    tools = [{"name": name, "description": item["description"], "parameters": item["args"]} for name, item in TOOLS.items()]
    return ok({"tools": tools, "errors": {"forbidden": "Caller identity or ownership is not authorized.", "not_found": "The requested tool or resource does not exist.", "invalid_request": "Arguments or a requested action violate the documented input rules.", "needs_clarification": "The request is ambiguous and needs more detail."}})


@app.post("/tools/{tool_name}")
async def call_tool(tool_name: str, request: Request):
    if tool_name not in TOOLS:
        raise ToolError("not_found", "Tool was not found.")
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ToolError("invalid_request", "Request body must contain valid JSON.")
    if not isinstance(payload, dict):
        raise ToolError("invalid_request", "Request body must be a JSON object.")
    if set(payload) != {"caller_id", "role", "args"}:
        raise ToolError("invalid_request", "Request must contain caller_id, role, and args only.")
    caller = identity(state, payload["caller_id"], payload["role"])
    validate_args(tool_name, payload["args"])
    result = TOOLS[tool_name]["handler"](state, caller, payload["role"], payload["args"])
    return ok(result)


@app.post("/reset")
async def reset():
    state.reset()
    return ok({"status": "reset"})
