"""Entry point: REST API from main.py plus MCP at /mcp. Run: uvicorn server:app"""
from contextlib import asynccontextmanager

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from agent import build_agent_router
from auth import user_for_token
from db import connect
from main import app, current_user
from mcp_server import mcp, token_of

# host 0.0.0.0 stops the SDK rejecting our public hostname; every request needs a token.
mcp_app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")


def valid(token: str) -> bool:
    with connect() as conn:
        return user_for_token(conn, token) is not None


@app.middleware("http")
async def require_token(request, call_next):
    if request.url.path.rstrip("/") == "/mcp":
        token = token_of(request.headers)
        if not token or not await run_in_threadpool(valid, token):
            return JSONResponse({"error": "missing or invalid token"}, status_code=401)
    return await call_next(request)


@asynccontextmanager
async def lifespan(_):
    async with mcp.session_manager.run():
        yield


app.router.lifespan_context = lifespan
app.include_router(build_agent_router(current_user))  # before the mount
app.mount("/", mcp_app)
