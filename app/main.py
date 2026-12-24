from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.agent import router as agent_router
from app.api.routes.cart import router as cart_router
from app.api.routes.discovery import router as discovery_router
from app.api.routes.eval import router as evaluator_router
from app.api.routes.health import router as health_router
from app.api.routes.orders import router as orders_router
from app.core.config import settings
from app.mcp.server import create_mcp_server, mcp_http_app, mcp_server


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # MCP's manager is single-run. Rebuild it when a host app is restarted
    # (for example, by repeated TestClient lifespans in the test suite).
    global mcp_server, mcp_http_app
    mcp_server, mcp_http_app = create_mcp_server()
    mcp_mount.app = mcp_http_app
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(agent_router)
app.include_router(evaluator_router)
app.include_router(discovery_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.mount("/", mcp_http_app, name="mcp")
mcp_mount = next(route for route in app.routes if getattr(route, "name", None) == "mcp")
