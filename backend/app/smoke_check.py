"""Smoke-check a deployed Twiggy API, MCP endpoint, dataset, and Next.js frontend."""

import argparse
import json
import re
import sys
from urllib.parse import urljoin, urlparse

import httpx

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_request(
    client: httpx.Client,
    base_url: str,
    token: str | None,
    request_id: int,
    method: str,
    params: dict,
) -> httpx.Response:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Host": urlparse(base_url).netloc,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post(
        f"{base_url}/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params},
    )


def _tool_value(response: httpx.Response) -> dict | list:
    if response.status_code != 200:
        raise RuntimeError(f"MCP tool call returned HTTP {response.status_code}")
    result = response.json().get("result", {})
    if result.get("isError"):
        detail = result.get("content", [{}])[0].get("text", "MCP tool failed")
        raise RuntimeError(f"MCP tool call failed: {detail}")
    value = result.get("structuredContent")
    if value is None:
        content = result.get("content", [])
        if not content:
            raise RuntimeError("MCP tool returned no result")
        value = json.loads(content[0]["text"])
    if isinstance(value, dict) and set(value) == {"result"}:
        value = value["result"]
    if not isinstance(value, (dict, list)):
        raise RuntimeError("MCP tool returned an unexpected result shape")
    return value


def run(base_url: str, web_url: str) -> list[str]:
    checks: list[str] = []
    failures: list[str] = []

    def check(label: str, passed: bool) -> None:
        (checks if passed else failures).append(label)
        print(f"{'PASS' if passed else 'FAIL'} {label}")

    base_url = base_url.rstrip("/")
    web_url = web_url.rstrip("/")
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        try:
            health = client.get(f"{base_url}/health")
            check("API health", health.status_code == 200 and health.json().get("status") == "ok")
            evaluation = client.get(f"{base_url}/api/eval")
            data = evaluation.json() if evaluation.status_code == 200 else {}
            check(
                "seeded dataset counts (120 restaurants / 3,000 dishes / 40 intents)",
                data.get("restaurants") == 120
                and data.get("dishes") == 3000
                and data.get("intent_cases") == 40,
            )

            unauthenticated = _mcp_request(
                client, base_url, None, 1, "tools/list", {},
            )
            check("MCP rejects unauthenticated requests", unauthenticated.status_code == 401)

            token_response = client.post(
                f"{base_url}/api/eval/token",
                json={
                    "diet": "veg",
                    "allergens": ["peanut"],
                    "city": "Bengaluru",
                    "budget": 3000,
                },
            )
            token = token_response.json().get("token") if token_response.status_code == 200 else None
            check("evaluation token issued", isinstance(token, str) and bool(token))

            if token:
                profile = client.get(
                    f"{base_url}/api/profile",
                    headers={"Authorization": f"Bearer {token}"},
                )
                check("evaluation token authenticates to REST profile", profile.status_code == 200)
                tool_response = _mcp_request(
                    client, base_url, token, 2, "tools/list", {},
                )
                tool_list = tool_response.json().get("result", {}).get("tools", [])
                tool_names = {tool.get("name") for tool in tool_list}
                schemas_present = all(tool.get("outputSchema") for tool in tool_list)
                check("MCP exposes exactly eight typed tools", tool_names == EXPECTED_TOOLS and schemas_present)

                search = _mcp_request(
                    client,
                    base_url,
                    token,
                    3,
                    "tools/call",
                    {
                        "name": "search_restaurants",
                        "arguments": {"city": "Bengaluru", "open_only": True},
                    },
                )
                restaurants = _tool_value(search)
                check("authenticated MCP restaurant search returns a list", isinstance(restaurants, list))
                if restaurants:
                    menu = _mcp_request(
                        client,
                        base_url,
                        token,
                        4,
                        "tools/call",
                        {
                            "name": "get_menu",
                            "arguments": {"restaurant_id": restaurants[0]["id"]},
                        },
                    )
                    menu_items = _tool_value(menu)
                    check("authenticated MCP menu lookup returns typed items", isinstance(menu_items, list))

            page = client.get(web_url)
            html = page.text if page.status_code == 200 else ""
            check("frontend page responds with HTML", page.status_code == 200 and "<html" in html.lower())
            stylesheet_paths = re.findall(r'href=["\']([^"\']+\.css(?:\?[^"\']*)?)["\']', html)
            css_results = [
                client.get(urljoin(f"{web_url}/", href))
                for href in stylesheet_paths
            ]
            check(
                "frontend stylesheet loads",
                bool(css_results) and all(response.status_code == 200 for response in css_results),
            )
        except (httpx.RequestError, ValueError, KeyError, RuntimeError) as error:
            failures.append(f"smoke request failed: {error}")
            print(f"FAIL smoke request failed: {error}")

    print(f"Smoke checks: {len(checks)} passed, {len(failures)} failed")
    return failures


def main_cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000", help="FastAPI base URL")
    parser.add_argument("--web-url", default="http://localhost:3000", help="Next.js site URL")
    args = parser.parse_args()
    if run(args.base_url, args.web_url):
        sys.exit(1)


if __name__ == "__main__":
    main_cli()
