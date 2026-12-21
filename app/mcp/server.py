"""MCP server and Streamable HTTP application."""

from mcp.server import MCPServer
from starlette.applications import Starlette


def create_mcp_server() -> tuple[MCPServer, Starlette]:
    """Create a server and its mounted Streamable HTTP application."""
    server = MCPServer("Twiggy Genie")
    # The parent app mounts this at /mcp, so the public path is exactly /mcp.
    http_app = server.streamable_http_app(streamable_http_path="/")
    return server, http_app


mcp_server, mcp_http_app = create_mcp_server()
