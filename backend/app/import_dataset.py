"""Reproducibly import the official Twiggy restaurants and dishes JSON/CSV files."""

import argparse
import csv
import json
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database import Base, SessionLocal, engine
from app.models import MenuItem, Restaurant

BATCH_SIZE = 300


def _read(path: Path) -> list[dict]:
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path.name} must contain a JSON array")
    return data


def _as_bool(value) -> bool:
    return value if isinstance(value, bool) else str(value).strip().lower() in {"true", "1", "yes"}


def _allergens(value) -> str:
    if isinstance(value, list):
        values = value
    elif value:
        values = str(value).split(";")
    else:
        values = []
    return ",".join(sorted({str(item).strip().lower() for item in values if str(item).strip()}))


def insert_rows(db, model, rows: list[dict], *, update_existing: bool) -> int:
    if not rows:
        return 0
    dialect_name = db.get_bind().dialect.name
    insert_for_dialect = {
        "postgresql": postgresql_insert,
        "sqlite": sqlite_insert,
    }.get(dialect_name)
    if insert_for_dialect is None:
        raise RuntimeError(f"Dataset seeding is not supported for database dialect: {dialect_name}")

    table = model.__table__
    statement = insert_for_dialect(table).values(rows)
    if update_existing:
        statement = statement.on_conflict_do_update(
            index_elements=[table.c.id],
            set_={
                column.name: getattr(statement.excluded, column.name)
                for column in table.columns
                if column.name != "id"
            },
        )
    else:
        statement = statement.on_conflict_do_nothing(index_elements=[table.c.id])
    return db.execute(statement).rowcount or 0


def _batches(rows: list[dict]) -> Iterator[tuple[int, list[dict]]]:
    for start in range(0, len(rows), BATCH_SIZE):
        yield start // BATCH_SIZE + 1, rows[start : start + BATCH_SIZE]


def import_dataset(dataset_dir: Path) -> tuple[int, int]:
    if dataset_dir.is_file():
        dataset_dir = dataset_dir.parent
    restaurants_path = next(
        (dataset_dir / f"restaurants.{extension}" for extension in ("json", "csv")
         if (dataset_dir / f"restaurants.{extension}").is_file()),
        None,
    )
    dishes_path = next(
        (dataset_dir / f"dishes.{extension}" for extension in ("json", "csv")
         if (dataset_dir / f"dishes.{extension}").is_file()),
        None,
    )
    if restaurants_path is None or dishes_path is None:
        raise FileNotFoundError("Expected restaurants.json/csv and dishes.json/csv in dataset directory")

    Base.metadata.create_all(bind=engine)
    restaurant_rows = _read(restaurants_path)
    dish_rows = _read(dishes_path)

    restaurant_ids = [str(row["id"]).strip() for row in restaurant_rows]
    if len(set(restaurant_ids)) != len(restaurant_ids):
        raise ValueError("Restaurant dataset contains duplicate IDs")
    item_ids = [str(row["id"]).strip() for row in dish_rows]
    if len(set(item_ids)) != len(item_ids):
        raise ValueError("Dish dataset contains duplicate IDs")
    restaurant_id_set = set(restaurant_ids)
    missing_restaurants = sorted({
        str(row["restaurant_id"]).strip()
        for row in dish_rows
        if str(row["restaurant_id"]).strip() not in restaurant_id_set
    })
    if missing_restaurants:
        raise ValueError(
            "Dishes reference restaurants missing from the dataset: "
            + ", ".join(missing_restaurants[:10])
        )

    restaurant_values = [
        {
            "id": str(row["id"]).strip(),
            "name": str(row["name"])[:160],
            "city": str(row["city"])[:80],
            "cuisine": str(row["cuisine"])[:80],
            "description": str(row.get("description", ""))[:5000],
            "lat": float(row.get("lat") or 0),
            "lng": float(row.get("lng") or 0),
            "rating": float(row.get("rating") or 0),
            "open_hours": str(row.get("open_hours", ""))[:40],
            "is_open": _as_bool(row.get("is_open", True)),
            "price_band": int(row.get("price_band") or 1),
        }
        for row in restaurant_rows
    ]
    cuisines = {row["id"]: row["cuisine"] for row in restaurant_values}
    dish_values = []
    for row in dish_rows:
        item_id = str(row["id"]).strip()
        restaurant_id = str(row["restaurant_id"]).strip()
        veg_type = str(row.get("veg_type", "veg")).strip().lower()
        jain_friendly = _as_bool(row.get("jain_friendly", False))
        spice_level = int(row.get("spice_level") or 1)
        prep_minutes = int(row.get("prep_minutes") or 20)
        tags = ["vegetarian"] if veg_type == "veg" else []
        if jain_friendly:
            tags.append("jain")
        if veg_type == "egg":
            tags.append("contains egg")
        dish_values.append({
            "id": item_id,
            "restaurant_id": restaurant_id,
            "name": str(row["name"])[:160],
            "description": f"{cuisines[restaurant_id]} · spice {spice_level}/5 · {prep_minutes} min",
            "category": cuisines[restaurant_id],
            "price": float(row["price"]),
            "image_url": "emoji:🥬" if veg_type == "veg" else "emoji:🍽️",
            "dietary_tags": ",".join(tags),
            "available": True,
            "veg_type": veg_type,
            "jain_friendly": jain_friendly,
            "spice_level": spice_level,
            "allergens": _allergens(row.get("allergens")),
            "prep_minutes": prep_minutes,
            "rating": float(row.get("rating") or 0),
        })

    with SessionLocal() as db:
        with db.begin():
            for batch_number, batch in _batches(restaurant_values):
                insert_rows(db, Restaurant, batch, update_existing=True)
                print(
                    f"Restaurants: {min(batch_number * BATCH_SIZE, len(restaurant_values))}"
                    f"/{len(restaurant_values)} processed"
                )
            for batch_number, batch in _batches(dish_values):
                insert_rows(db, MenuItem, batch, update_existing=True)
                print(
                    f"Dishes: {min(batch_number * BATCH_SIZE, len(dish_values))}"
                    f"/{len(dish_values)} processed"
                )
    return len(restaurant_rows), len(dish_rows)


def main():
    parser = argparse.ArgumentParser(description="Import Twiggy restaurant and dish dataset.")
    parser.add_argument("--file", type=Path, help="Path to dishes.json/csv or dataset directory.")
    parser.add_argument("--dataset", type=Path, help="Alias for --file.")
    args = parser.parse_args()
    path = args.dataset or args.file
    if path is None:
        parser.error("supply --file or --dataset")
    if not path.exists():
        parser.error(f"path does not exist: {path}")
    restaurant_count, dish_count = import_dataset(path)
    print(f"Imported {restaurant_count} restaurants and {dish_count} dishes.")


if __name__ == "__main__":
    main()
