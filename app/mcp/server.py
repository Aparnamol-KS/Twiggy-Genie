"""MCP server and Streamable HTTP application."""

from mcp.server import MCPServer
from starlette.applications import Starlette

from app.mcp.auth import MCPBearerAuthMiddleware
from app.mcp.tools.cart import register_cart_tools
from app.mcp.tools.discovery import register_discovery_tools
from app.mcp.tools.orders import register_order_tools


def create_mcp_server() -> tuple[MCPServer, Starlette]:
    """Create a server and its mounted Streamable HTTP application."""
    server = MCPServer("Twiggy Genie")
    register_discovery_tools(server)
    register_cart_tools(server)
    register_order_tools(server)
    # Mounted after the REST routes at `/`, this internal route remains exactly `/mcp`.
    http_app = server.streamable_http_app(streamable_http_path="/mcp")
    http_app.add_middleware(MCPBearerAuthMiddleware)
    return server, http_app


mcp_server, mcp_http_app = create_mcp_server()
