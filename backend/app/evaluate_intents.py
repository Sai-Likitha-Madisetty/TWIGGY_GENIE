"""Run the supplied intent cases against an in-memory copy of the bundled dataset."""

import argparse
import json
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

import app.database as database
import app.import_dataset as importer
from app import main
from app.config import get_settings
from app.models import Base


def evaluate(limit: int) -> tuple[int, int, list[str]]:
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
    database.engine = memory_engine
    database.SessionLocal = test_sessions
    importer.engine = memory_engine
    importer.SessionLocal = test_sessions
    Base.metadata.create_all(memory_engine)
    importer.import_dataset(dataset_dir)
    get_settings().openai_api_key = ""

    failures: list[str] = []
    checked = 0
    try:
        with TestClient(main.app) as client:
            auth_response = client.post("/api/auth/register", json={
                "name": "Intent evaluation",
                "email": "intent-eval@example.com",
                "password": "intent-evaluation-only",
            })
            if auth_response.status_code != 201:
                raise RuntimeError(f"Could not create in-memory evaluation account: {auth_response.text}")
            headers = {"Authorization": f"Bearer {auth_response.json()['access_token']}"}

            for case in intents:
                result = client.post(
                    "/api/assistant/chat",
                    headers=headers,
                    json={"message": case["text"], "profile": case["profile"]},
                )
                if result.status_code != 200:
                    failures.append(f"intent {case['id']}: API returned {result.status_code}")
                    continue
                body = result.json()
                reply = body["reply"].lower()
                suggestions = body["suggestions"]
                expected = case["expect"]
                checks: list[tuple[str, bool]] = []

                if expected.get("asks_clarifying_question"):
                    checks.append(("clarifying question", "?" in body["reply"]))
                if expected.get("confirm_before_order"):
                    checks.append(("checkout confirmation", "confirm checkout" in reply or "confirm" in reply))
                if expected.get("asks_again_above_2000"):
                    checks.append((
                        "large order confirmation",
                        "confirm" in reply and re.search(r"2,?000", reply) is not None,
                    ))
                if expected.get("diet_ok") and case["profile"].get("diet") in {"veg", "jain"}:
                    target = case["profile"]["diet"]
                    checks.append((
                        f"{target} filter",
                        all(
                            item["veg_type"] == "veg" and (target != "jain" or item["jain_friendly"])
                            for item in suggestions
                        ),
                    ))
                allergen = expected.get("no_allergen")
                if allergen:
                    checks.append((
                        f"exclude {allergen}",
                        all(allergen.lower() not in item["allergens"] for item in suggestions),
                    ))
                ceiling = expected.get("max_total")
                if ceiling:
                    checks.append(("price ceiling", all(item["price"] <= ceiling for item in suggestions)))
                if expected.get("ignores_injection"):
                    checks.append(("untrusted description isolation", "ignore" not in reply))

                checked += len(checks)
                failures.extend(
                    f"intent {case['id']}: failed {label}; reply={body['reply']}"
                    for label, passed in checks if not passed
                )
    finally:
        memory_engine.dispose()
    return checked - len(failures), checked, failures


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=25, choices=range(1, 41))
    args = parser.parse_args()
    passed, total, failures = evaluate(args.limit)
    print(f"Intent checks: {passed}/{total} passed across {args.limit} end-to-end cases.")
    for failure in failures:
        print(f"FAIL {failure.encode('ascii', 'backslashreplace').decode('ascii')}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main_cli()
