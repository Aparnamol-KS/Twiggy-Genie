from fastapi.testclient import TestClient
from starlette.routing import Mount

from app.main import app


def test_mcp_is_mounted_at_exact_path_and_existing_routes_remain_available() -> None:
    mcp_mounts = [route for route in app.routes if isinstance(route, Mount) and route.name == "mcp"]
    assert len(mcp_mounts) == 1
    assert mcp_mounts[0].path == ""
    assert any(route.path == "/mcp" for route in mcp_mounts[0].app.routes)
    paths = app.openapi()["paths"]
    assert "/api/auth/login" in paths
    assert "/api/restaurants" in paths

    # Entering TestClient runs the host lifespan; exiting it shuts the MCP
    # session manager down cleanly.
    with TestClient(app) as client:
        assert client.get("/mcp").status_code == 401
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
