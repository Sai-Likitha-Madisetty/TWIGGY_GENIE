import json

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.import_dataset as importer
import app.seed as seeder
from app.database import normalize_database_url
from app.models import MenuItem, Restaurant


def test_postgres_urls_use_psycopg_and_preserve_sslmode():
    for scheme in ("postgresql", "postgres"):
        url = normalize_database_url(
            f"{scheme}://seed-test@example.test:5432/twiggy?sslmode=require"
        )
        postgres_engine = create_engine(url)

        assert url.drivername == "postgresql+psycopg"
        assert url.query["sslmode"] == "require"
        assert postgres_engine.dialect.name == "postgresql"
        assert postgres_engine.dialect.driver == "psycopg"
        postgres_engine.dispose()


def test_sample_seed_is_idempotent_and_reports_progress(monkeypatch, capsys):
    test_engine = create_engine("sqlite://")
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(seeder, "engine", test_engine)
    monkeypatch.setattr(seeder, "SessionLocal", test_sessions)

    assert seeder.seed() == (1, 4)
    assert seeder.seed() == (0, 0)
    with test_sessions() as db:
        assert db.scalar(select(func.count()).select_from(Restaurant)) == 1
        assert db.scalar(select(func.count()).select_from(MenuItem)) == 4
    assert "Demo dishes: 4/4 processed" in capsys.readouterr().out
    test_engine.dispose()


def test_dataset_import_bulk_upserts_rows_and_reports_batches(monkeypatch, tmp_path, capsys):
    restaurant_file = tmp_path / "restaurants.json"
    dish_file = tmp_path / "dishes.json"
    restaurant_file.write_text(json.dumps([{
        "id": "R001",
        "name": "Original Restaurant",
        "city": "Bengaluru",
        "cuisine": "South Indian",
    }]), encoding="utf-8")
    dish_file.write_text(json.dumps([{
        "id": "D001",
        "restaurant_id": "R001",
        "name": "Idli",
        "price": 100,
    }]), encoding="utf-8")

    test_engine = create_engine("sqlite://")
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(importer, "engine", test_engine)
    monkeypatch.setattr(importer, "SessionLocal", test_sessions)

    assert importer.import_dataset(tmp_path) == (1, 1)
    restaurant_file.write_text(json.dumps([{
        "id": "R001",
        "name": "Updated Restaurant",
        "city": "Bengaluru",
        "cuisine": "South Indian",
    }]), encoding="utf-8")
    assert importer.import_dataset(tmp_path) == (1, 1)
    with test_sessions() as db:
        assert db.scalar(select(func.count()).select_from(Restaurant)) == 1
        assert db.scalar(select(func.count()).select_from(MenuItem)) == 1
        assert db.get(Restaurant, "R001").name == "Updated Restaurant"
    output = capsys.readouterr().out
    assert "Restaurants: 1/1 processed" in output
    assert "Dishes: 1/1 processed" in output
    test_engine.dispose()
