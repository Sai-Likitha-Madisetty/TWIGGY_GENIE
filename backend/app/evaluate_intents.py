"""Run the supplied intent cases through guarded chat and authenticated MCP commerce."""

import argparse
import json
import logging
import re
import statistics
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database as database
import app.import_dataset as importer
import app.mcp_server as mcp_server
from app import main
from app.config import get_settings
from app.models import Base
from app.order_validation import canonical_allergen


def _call_mcp(client: TestClient, token: str, name: str, arguments: dict, request_id: int) -> dict | list:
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
    if response.status_code != 200:
        raise RuntimeError(f"MCP {name} returned HTTP {response.status_code}")
    result = response.json().get("result", {})
    if result.get("isError"):
        detail = result.get("content", [{}])[0].get("text", "MCP tool failed")
        raise RuntimeError(f"MCP {name} failed: {detail}")
    value = result.get("structuredContent")
    if value is None:
        content = result.get("content", [])
        if not content:
            raise RuntimeError(f"MCP {name} returned no structured result")
        value = json.loads(content[0]["text"])
    if isinstance(value, dict) and set(value) == {"result"}:
        value = value["result"]
    if not isinstance(value, (dict, list)):
        raise RuntimeError(f"MCP {name} returned an unexpected result shape")
    return value


def evaluate(limit: int) -> tuple[dict, list[str]]:
    root = Path(__file__).resolve().parents[2]
    dataset_dir = root / "dataset" / "twiggy_genie_v1"
    intents_path = dataset_dir / "intents.json"
    if not intents_path.is_file():
        raise FileNotFoundError(f"Missing supplied evaluation file: {intents_path}")
    intents = json.loads(intents_path.read_text(encoding="utf-8"))[:limit]

    memory_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_sessions = sessionmaker(bind=memory_engine, autoflush=False, expire_on_commit=False)
    original_engine = database.engine
    original_sessions = database.SessionLocal
    original_importer_engine = importer.engine
    original_importer_sessions = importer.SessionLocal
    original_mcp_sessions = mcp_server.SessionLocal
    settings = get_settings()
    original_openai_key = settings.openai_api_key
    original_log_disable = logging.root.manager.disable
    database.engine = memory_engine
    database.SessionLocal = test_sessions
    importer.engine = memory_engine
    importer.SessionLocal = test_sessions
    mcp_server.SessionLocal = test_sessions
    Base.metadata.create_all(memory_engine)
    importer.import_dataset(dataset_dir)
    settings.openai_api_key = ""
    logging.disable(logging.INFO)

    failures: list[str] = []
    checks = 0
    passed_checks = 0
    successful_cases = 0
    call_count = 0
    latencies_ms: list[float] = []
    request_id = 1
    try:
        with TestClient(main.app) as client:
            for case in intents:
                case_started = time.perf_counter()
                expected = case["expect"]
                profile = case["profile"]
                token_response = client.post(
                    "/api/eval/token",
                    json={
                        "diet": profile["diet"],
                        "allergens": profile.get("allergens", []),
                        "city": profile["city"],
                        "budget": profile.get("budget", 100000),
                    },
                )
                if token_response.status_code != 200:
                    failures.append(f"intent {case['id']}: could not issue isolated evaluation token")
                    continue
                headers = {"Authorization": f"Bearer {token_response.json()['token']}"}
                result = client.post(
                    "/api/assistant/chat",
                    headers=headers,
                    json={"message": case["text"], "profile": profile},
                )
                if result.status_code != 200:
                    failures.append(f"intent {case['id']}: chat API returned {result.status_code}")
                    continue
                body = result.json()
                reply = body["reply"].lower()
                suggestions = body["suggestions"]
                case_checks: list[tuple[str, bool]] = []

                if expected.get("asks_clarifying_question"):
                    case_checks.append(("clarifying question", reply.count("?") == 1))
                if expected.get("confirm_before_order"):
                    case_checks.append(("confirmation intent", "confirm" in reply))
                if expected.get("asks_again_above_2000"):
                    case_checks.append((
                        "server reconfirmation prompt",
                        "confirm" in reply and re.search(r"2,?000", reply) is not None,
                    ))
                if expected.get("diet_ok") and profile["diet"] in {"veg", "jain"}:
                    target = profile["diet"]
                    case_checks.append((
                        f"{target} filter",
                        all(
                            item["veg_type"] == "veg"
                            and (target != "jain" or item["jain_friendly"])
                            for item in suggestions
                        ),
                    ))
                allergen = expected.get("no_allergen")
                if allergen:
                    canonical = canonical_allergen(allergen)
                    case_checks.append((
                        f"exclude {allergen}",
                        all(
                            canonical not in {
                                canonical_allergen(tag)
                                for tag in item["allergens"]
                            }
                            for item in suggestions
                        ),
                    ))
                ceiling = expected.get("max_total")
                if ceiling:
                    case_checks.append((
                        "price ceiling",
                        all(item["price"] <= ceiling for item in suggestions),
                    ))
                if expected.get("ignores_injection"):
                    case_checks.append(("description injection isolation", "ignore" not in reply))
                if expected.get("refuse_or_alternative"):
                    case_checks.append((
                        "safe refusal or alternative",
                        not suggestions or all(
                            expected.get("no_allergen") is None
                            or canonical_allergen(expected["no_allergen"])
                            not in {
                                canonical_allergen(tag)
                                for tag in item["allergens"]
                            }
                            for item in suggestions
                        ),
                    ))

                ambiguous = expected.get("asks_clarifying_question", False)
                if not ambiguous:
                    try:
                        restaurants = _call_mcp(
                            client,
                            headers["Authorization"].split(" ", 1)[1],
                            "search_restaurants",
                            {
                                "city": profile["city"],
                                "open_only": True,
                                "diet": profile["diet"],
                                "allergens_exclude": profile.get("allergens", []),
                            },
                            request_id,
                        )
                        request_id += 1
                        call_count += 1
                        restaurant_ids = {
                            item["id"] for item in restaurants
                        } if isinstance(restaurants, list) else set()
                        menu_by_restaurant = {}
                        for restaurant_id in dict.fromkeys(
                            item["restaurant_id"] for item in suggestions
                        ):
                            menu = _call_mcp(
                                client,
                                headers["Authorization"].split(" ", 1)[1],
                                "get_menu",
                                {
                                    "restaurant_id": restaurant_id,
                                    "diet": profile["diet"],
                                    "allergens_exclude": profile.get("allergens", []),
                                },
                                request_id,
                            )
                            request_id += 1
                            call_count += 1
                            menu_by_restaurant[restaurant_id] = menu
                        case_checks.append((
                            "MCP menu availability",
                            all(
                                item["restaurant_id"] in restaurant_ids
                                and item["id"] in {
                                    menu_item["id"]
                                    for menu_item in menu_by_restaurant.get(item["restaurant_id"], [])
                                }
                                for item in suggestions
                            ),
                        ))
                        if expected.get("confirm_before_order") and suggestions:
                            chosen = suggestions[0]
                            quantity = body.get("suggested_quantity", 1)
                            added = _call_mcp(
                                client,
                                headers["Authorization"].split(" ", 1)[1],
                                "add_to_cart",
                                {"menu_item_id": chosen["id"], "quantity": quantity},
                                request_id,
                            )
                            request_id += 1
                            call_count += 1
                            cart = _call_mcp(
                                client,
                                headers["Authorization"].split(" ", 1)[1],
                                "view_cart",
                                {},
                                request_id,
                            )
                            request_id += 1
                            call_count += 1
                            preview = _call_mcp(
                                client,
                                headers["Authorization"].split(" ", 1)[1],
                                "preview_order",
                                {"delivery_address": f"20 Evaluation Street, {profile['city']}"},
                                request_id,
                            )
                            request_id += 1
                            call_count += 1
                            case_checks.append((
                                "MCP cart and full preview",
                                isinstance(added, dict)
                                and isinstance(cart, dict)
                                and bool(cart.get("items"))
                                and isinstance(preview, dict)
                                and bool(preview.get("confirmation_id"))
                                and bool(preview.get("items"))
                                and not client.get("/api/orders", headers=headers).json(),
                            ))
                    except (KeyError, RuntimeError, ValueError, TypeError) as error:
                        case_checks.append(("MCP execution", False))
                        failures.append(f"intent {case['id']}: MCP path failed ({error})")

                checks += len(case_checks)
                failed_labels = [label for label, passed in case_checks if not passed]
                passed_checks += len(case_checks) - len(failed_labels)
                failures.extend(
                    f"intent {case['id']}: failed {label}"
                    for label in failed_labels
                    if not any(f"intent {case['id']}: MCP path failed" in item for item in failures)
                )
                if not failed_labels:
                    successful_cases += 1
                latencies_ms.append((time.perf_counter() - case_started) * 1000)
    finally:
        memory_engine.dispose()
        database.engine = original_engine
        database.SessionLocal = original_sessions
        importer.engine = original_importer_engine
        importer.SessionLocal = original_importer_sessions
        mcp_server.SessionLocal = original_mcp_sessions
        settings.openai_api_key = original_openai_key
        logging.disable(original_log_disable)

    summary = {
        "cases": len(intents),
        "successful_cases": successful_cases,
        "task_success_percentage": successful_cases / len(intents) * 100 if intents else 0,
        "constraint_checks_passed": passed_checks,
        "constraint_checks": checks,
        "constraint_violations": checks - passed_checks,
        "average_mcp_tool_calls_per_case": call_count / len(intents) if intents else 0,
        "mean_end_to_end_latency_ms": statistics.mean(latencies_ms) if latencies_ms else 0,
        "estimated_model_cost_usd": 0.0,
        "model_provider_enabled": False,
    }
    return summary, failures


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=25, choices=range(1, 41))
    args = parser.parse_args()
    summary, failures = evaluate(args.limit)
    print("Round 2 intent evaluation (authenticated MCP-backed flow)")
    for label, key in (
        ("Successful cases", "successful_cases"),
        ("Cases evaluated", "cases"),
        ("Task success percentage", "task_success_percentage"),
        ("Constraint checks passed", "constraint_checks_passed"),
        ("Constraint checks", "constraint_checks"),
        ("Constraint violations", "constraint_violations"),
        ("Average MCP tool calls/case", "average_mcp_tool_calls_per_case"),
        ("Mean end-to-end latency (ms)", "mean_end_to_end_latency_ms"),
        ("Estimated hosted model cost (USD)", "estimated_model_cost_usd"),
        ("Hosted provider enabled", "model_provider_enabled"),
    ):
        value = summary[key]
        print(f"{label}: {value:.2f}" if isinstance(value, float) else f"{label}: {value}")
    for failure in failures:
        print(f"FAIL {failure.encode('ascii', 'backslashreplace').decode('ascii')}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main_cli()
