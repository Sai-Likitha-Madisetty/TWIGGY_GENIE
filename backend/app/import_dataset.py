"""Reproducibly import the official Twiggy restaurants and dishes JSON/CSV files."""

import argparse
import csv
import json
from pathlib import Path

from app.database import Base, SessionLocal, engine
from app.models import MenuItem, Restaurant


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
    with SessionLocal() as db:
        for row in restaurant_rows:
            restaurant_id = str(row["id"]).strip()
            restaurant = db.get(Restaurant, restaurant_id)
            if restaurant is None:
                restaurant = Restaurant(id=restaurant_id, name=str(row["name"])[:160], city=str(row["city"])[:80], cuisine=str(row["cuisine"])[:80])
                db.add(restaurant)
            restaurant.name = str(row["name"])[:160]
            restaurant.city = str(row["city"])[:80]
            restaurant.cuisine = str(row["cuisine"])[:80]
            restaurant.description = str(row.get("description", ""))[:5000]
            restaurant.lat = float(row.get("lat") or 0)
            restaurant.lng = float(row.get("lng") or 0)
            restaurant.rating = float(row.get("rating") or 0)
            restaurant.open_hours = str(row.get("open_hours", ""))[:40]
            restaurant.is_open = _as_bool(row.get("is_open", True))
            restaurant.price_band = int(row.get("price_band") or 1)

        db.flush()
        for row in dish_rows:
            item_id = str(row["id"]).strip()
            restaurant_id = str(row["restaurant_id"]).strip()
            if db.get(Restaurant, restaurant_id) is None:
                raise ValueError(f"Dish {item_id} references missing restaurant {restaurant_id}")
            item = db.get(MenuItem, item_id)
            veg_type = str(row.get("veg_type", "veg")).strip().lower()
            allergens = _allergens(row.get("allergens"))
            tags = ["vegetarian"] if veg_type == "veg" else []
            if _as_bool(row.get("jain_friendly", False)):
                tags.append("jain")
            if veg_type == "egg":
                tags.append("contains egg")
            if item is None:
                item = MenuItem(
                    id=item_id,
                    restaurant_id=restaurant_id,
                    name=str(row["name"])[:160],
                    price=float(row["price"]),
                )
                db.add(item)
            restaurant = db.get(Restaurant, restaurant_id)
            item.restaurant_id = restaurant_id
            item.name = str(row["name"])[:160]
            item.description = f"{restaurant.cuisine} · spice {int(row.get('spice_level') or 1)}/5 · {int(row.get('prep_minutes') or 20)} min"
            item.category = restaurant.cuisine
            item.price = float(row["price"])
            item.image_url = "emoji:🥬" if veg_type == "veg" else "emoji:🍽️"
            item.dietary_tags = ",".join(tags)
            item.available = True
            item.veg_type = veg_type
            item.jain_friendly = _as_bool(row.get("jain_friendly", False))
            item.spice_level = int(row.get("spice_level") or 1)
            item.allergens = allergens
            item.prep_minutes = int(row.get("prep_minutes") or 20)
            item.rating = float(row.get("rating") or 0)
        db.commit()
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
