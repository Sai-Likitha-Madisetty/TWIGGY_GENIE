import json

from sqlalchemy.dialects import postgresql

import app.mcp_server as mcp_server
import app.services as services
from conftest import register


def test_mcp_allowed_origins_include_configured_frontends():
    origins = mcp_server.mcp_allowed_origins([
        "https://twiggy-genie-navy-one-65.vercel.app",
        "http://localhost:3000",
    ])

    assert "https://twiggy-genie-navy-one-65.vercel.app" in origins
    assert "http://localhost:3000" in origins


def test_cart_lock_only_targets_cart_rows_on_postgresql():
    statement = services._cart_rows_statement(user_id=1)
    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE OF cart_items" in sql


def test_mcp_server_exposes_exact_commerce_tools():
    registered = mcp_server.mcp._tool_manager.list_tools()
    tools = {tool.name for tool in registered}
    assert tools == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    assert all(tool.output_schema for tool in registered)
    assert registered[0].parameters["type"] == "object"


def test_streamable_http_requires_auth_and_scopes_cart_to_user(client, monkeypatch):
    token = register(client)
    monkeypatch.setattr(mcp_server, "SessionLocal", client.app.state.test_session_factory)
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list",
        "params": {},
    }
    unauthenticated = client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream", "Host": "localhost:8000"},
        json=body,
    )
    assert unauthenticated.status_code == 401

    authenticated = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Host": "localhost:8000",
        },
        json=body,
    )
    assert authenticated.status_code == 200
    response_body = authenticated.json()
    assert {tool["name"] for tool in response_body["result"]["tools"]} == {
        "search_restaurants", "get_menu", "add_to_cart", "view_cart",
        "preview_order", "place_order", "track_order", "cancel_order",
    }
    assert all(tool.get("outputSchema") for tool in response_body["result"]["tools"])

    cart_call = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "view_cart", "arguments": {}},
    }
    result = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Host": "localhost:8000",
        },
        json=cart_call,
    )
    assert result.status_code == 200
    tool_result = result.json()["result"]
    assert json.loads(tool_result["content"][0]["text"]) == {"items": [], "subtotal": 0}

    def call_tool(name, arguments, request_id):
        response = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
                "Host": "localhost:8000",
            },
            json={
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )
        assert response.status_code == 200
        payload = response.json()["result"]
        assert not payload.get("isError", False)
        return json.loads(payload["content"][0]["text"])

    cart = call_tool("add_to_cart", {"menu_item_id": "D0001", "quantity": 1}, 3)
    assert cart["subtotal"] == 343.0
    preview = call_tool("preview_order", {"delivery_address": "20 Garden Lane"}, 4)
    placed = call_tool("place_order", {"confirmation_id": preview["confirmation_id"]}, 5)
    assert placed["status"] == "PLACED"
    tracked = call_tool("track_order", {"order_id": placed["id"]}, 6)
    assert tracked["status_history"][0]["status"] == "PLACED"
    cancelled = call_tool("cancel_order", {"order_id": placed["id"]}, 7)
    assert cancelled["status"] == "CANCELLED"


def test_eval_token_authenticates_to_mcp_and_requires_high_value_reconfirmation(client, monkeypatch):
    token_response = client.post("/api/eval/token", json={
        "diet": "eggetarian",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 3000,
    })
    assert token_response.status_code == 200
    token = token_response.json()["token"]
    monkeypatch.setattr(mcp_server, "SessionLocal", client.app.state.test_session_factory)

    def call_tool(name, arguments, request_id):
        response = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
                "Host": "localhost:8000",
            },
            json={
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )
        assert response.status_code == 200
        return response.json()["result"]

    listed = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Host": "localhost:8000",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert listed.status_code == 200

    added = call_tool("add_to_cart", {"menu_item_id": "D0001", "quantity": 6}, 2)
    assert json.loads(added["content"][0]["text"])["subtotal"] > 2000
    preview_result = call_tool(
        "preview_order", {"delivery_address": "20 Garden Lane"}, 3
    )
    preview = json.loads(preview_result["content"][0]["text"])
    assert preview["requires_reconfirmation"] is True

    bypass = call_tool("place_order", {"confirmation_id": preview["confirmation_id"]}, 4)
    assert bypass["isError"] is True

    reconfirmed_result = call_tool(
        "preview_order",
        {"confirmation_id": preview["confirmation_id"], "reconfirm": True},
        5,
    )
    reconfirmed = json.loads(reconfirmed_result["content"][0]["text"])
    placed_result = call_tool(
        "place_order",
        {
            "confirmation_id": preview["confirmation_id"],
            "secondary_confirmation_token": reconfirmed["secondary_confirmation_token"],
        },
        6,
    )
    assert json.loads(placed_result["content"][0]["text"])["total"] > 2000
