import argparse
from pathlib import Path

from app.database import Base, SessionLocal, engine
from app.import_dataset import BATCH_SIZE, insert_rows
from app.models import MenuItem, Restaurant

SAMPLE_RESTAURANT = {
    "id": "T001", "name": "Twiggy Kitchen", "city": "Bengaluru", "cuisine": "Fresh & feel-good",
    "description": "A demo kitchen for the Twiggy Genie storefront.", "lat": 12.97, "lng": 77.59,
    "rating": 4.8, "open_hours": "10:00-23:00", "is_open": True, "price_band": 2,
}
SAMPLE_ITEMS = [
    ("T001-01", "Garden Glow Bowl", "Quinoa, roasted seasonal vegetables, avocado, lemon tahini.", 135, "🥗", "veg", True, 1, "", 18, 4.8),
    ("T001-02", "Crispy Chickpea Wrap", "Herby chickpeas, crunchy greens, pickled onion, green goddess sauce.", 110, "🌯", "veg", True, 1, "gluten", 15, 4.7),
    ("T001-03", "Miso Maple Salmon", "Glazed salmon, ginger rice, sesame greens, citrus slaw.", 185, "🍣", "nonveg", False, 2, "soy,fish", 24, 4.8),
    ("T001-04", "Smoky Mushroom Melt", "Seared mushrooms, aged cheddar, caramelized onion on toasted sourdough.", 140, "🍄", "veg", False, 1, "dairy,gluten", 17, 4.6),
]


def _dataset_path() -> Path | None:
    root = Path(__file__).resolve().parents[2]
    candidate = root / "dataset" / "twiggy_genie_v1"
    return candidate if (candidate / "dishes.json").is_file() else None


def seed(dataset_dir: Path | None = None) -> tuple[int, int]:
    if dataset_dir:
        from app.import_dataset import import_dataset

        return import_dataset(dataset_dir)

    Base.metadata.create_all(bind=engine)
    restaurant_values = dict(SAMPLE_RESTAURANT)
    item_values = []
    for item in SAMPLE_ITEMS:
        item_id, name, description, price, emoji, veg_type, jain, spice, allergens, prep, rating = item
        item_values.append({
            "id": item_id,
            "restaurant_id": SAMPLE_RESTAURANT["id"],
            "name": name,
            "description": description,
            "category": SAMPLE_RESTAURANT["cuisine"],
            "price": price,
            "image_url": f"emoji:{emoji}",
            "dietary_tags": ",".join(filter(None, [veg_type, "jain" if jain else ""])),
            "available": True,
            "veg_type": veg_type,
            "jain_friendly": jain,
            "spice_level": spice,
            "allergens": allergens,
            "prep_minutes": prep,
            "rating": rating,
        })

    with SessionLocal() as db:
        with db.begin():
            created_restaurant = insert_rows(
                db, Restaurant, [restaurant_values], update_existing=False
            )
            print("Demo restaurants: 1/1 processed")
            added = 0
            for start in range(0, len(item_values), BATCH_SIZE):
                batch = item_values[start : start + BATCH_SIZE]
                added += insert_rows(db, MenuItem, batch, update_existing=False)
                print(f"Demo dishes: {min(start + len(batch), len(item_values))}/{len(item_values)} processed")
    return created_restaurant, added


def main():
    parser = argparse.ArgumentParser(description="Seed menu data or import the official Twiggy dataset.")
    parser.add_argument("--dataset", type=Path, help="Dataset directory or dishes.json path.")
    args = parser.parse_args()
    dataset_dir = args.dataset
    if dataset_dir and dataset_dir.is_file():
        dataset_dir = dataset_dir.parent
    if dataset_dir is None:
        dataset_dir = _dataset_path()
    restaurants, dishes = seed(dataset_dir)
    source = f"dataset {dataset_dir}" if dataset_dir else "sample menu"
    print(f"Seeded {restaurants} restaurants and {dishes} dishes from {source}.")


if __name__ == "__main__":
    main()
