"""Bearer authentication for MCP using Twiggy Genie's existing JWTs."""

# The SDK's TokenVerifier must be paired with AuthSettings that advertise an
# OAuth issuer. Twiggy Genie has no OAuth issuer, so this ASGI boundary checks
# its existing app-issued bearer tokens without publishing misleading metadata.

from contextvars import ContextVar, Token
from uuid import UUID

import jwt
from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.security import decode_access_token
from app.db.models import User
from app.db.session import SessionLocal


_current_mcp_user_id: ContextVar[UUID | None] = ContextVar("current_mcp_user_id", default=None)


def get_current_mcp_user_id() -> UUID:
    """Return the authenticated user ID for this MCP request/task."""
    user_id = _current_mcp_user_id.get()
    if user_id is None:
        raise RuntimeError("No authenticated MCP user is active in this context")
    return user_id


class MCPBearerAuthMiddleware:
    """Validate the Authorization header on every HTTP request to the MCP app."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        authorization_headers = [
            value for name, value in scope.get("headers", []) if name.lower() == b"authorization"
        ]
        if len(authorization_headers) != 1:
            await self._unauthorized(scope, receive, send)
            return

        try:
            authorization = authorization_headers[0].decode("ascii")
        except UnicodeDecodeError:
            await self._unauthorized(scope, receive, send)
            return

        scheme, separator, token = authorization.partition(" ")
        if scheme.casefold() != "bearer" or not separator or not token or token.strip() != token or " " in token:
            await self._unauthorized(scope, receive, send)
            return

        try:
            user_id = decode_access_token(token)
        except (HTTPException, jwt.InvalidTokenError, ValueError, TypeError):
            await self._unauthorized(scope, receive, send)
            return

        with SessionLocal() as session:
            if session.get(User, user_id) is None:
                await self._unauthorized(scope, receive, send)
                return

        context_token: Token[UUID | None] = _current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_mcp_user_id.reset(context_token)

    @staticmethod
    async def _unauthorized(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            {"detail": "Invalid or expired access token"},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)
