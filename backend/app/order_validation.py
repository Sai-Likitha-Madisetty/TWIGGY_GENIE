import re
from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.models import MenuItem, Restaurant, User

INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")
DIET_ALLOWED_TYPES = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}

ALLERGEN_CANONICAL = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "ground nut": "peanut",
    "ground nuts": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "hazelnut": "tree_nut",
    "hazelnuts": "tree_nut",
    "pecan": "tree_nut",
    "pecans": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "butter": "dairy",
    "cheese": "dairy",
    "ghee": "dairy",
    "paneer": "dairy",
    "yogurt": "dairy",
    "curd": "dairy",
    "cream": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "soy": "soy",
    "soya": "soy",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "mollusc": "shellfish",
    "mollusk": "shellfish",
    "fish": "fish",
    "gluten": "gluten",
    "wheat": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "sesame": "sesame",
}


def canonical_allergen(value: str) -> str:
    normalized = re.sub(r"\s+", " ", value.strip().lower().replace("_", " "))
    return ALLERGEN_CANONICAL.get(normalized, normalized.replace(" ", "_"))


def _diet_for(user: User) -> str | None:
    return normalize_diet(user.diet)


def normalize_diet(value: str | None) -> str | None:
    value = (value or "").strip().lower().replace("-", "")
    aliases = {
        "vegetarian": "veg",
        "veggie": "veg",
        "eggitarian": "eggetarian",
        "nonvegetarian": "nonveg",
    }
    value = aliases.get(value, value)
    if not value:
        return None
    if value not in {"veg", "jain", "eggetarian", "nonveg"}:
        raise HTTPException(status_code=422, detail="Update your profile with a supported dietary preference")
    return value


def combine_diet_preferences(saved: str | None, requested: str | None) -> str | None:
    diets = [diet for diet in (normalize_diet(saved), normalize_diet(requested)) if diet]
    if not diets:
        return None
    allowed_types = set.intersection(*(DIET_ALLOWED_TYPES[diet] for diet in diets))
    if not allowed_types:
        raise HTTPException(status_code=422, detail="The requested diet conflicts with your saved preference")
    if "jain" in diets:
        return "jain"
    if allowed_types == {"veg"}:
        return "veg"
    if allowed_types == {"veg", "egg"}:
        return "eggetarian"
    return "nonveg"


def diet_compatibility_error(diet: str | None, item: MenuItem) -> str | None:
    diet = normalize_diet(diet)
    veg_type = item.veg_type.strip().lower()
    if diet == "veg" and veg_type != "veg":
        return f"{item.name} does not meet your vegetarian preference"
    if diet == "jain" and (veg_type != "veg" or not item.jain_friendly):
        return f"{item.name} is not marked Jain-friendly"
    if diet == "eggetarian" and veg_type not in {"veg", "egg"}:
        return f"{item.name} does not meet your eggetarian preference"
    return None


def allergen_compatibility_error(allergens: list[str], item: MenuItem) -> str | None:
    excluded = {
        canonical_allergen(value)
        for value in allergens
        if value.strip()
    }
    present = {
        canonical_allergen(value)
        for value in re.split(r"[,;]", item.allergens or "")
        if value.strip()
    }
    conflicts = sorted(excluded.intersection(present))
    if conflicts:
        return f"{item.name} conflicts with your saved allergen restrictions"
    return None


def item_compatibility_error(user: User, item: MenuItem) -> str | None:
    diet_error = diet_compatibility_error(_diet_for(user), item)
    if diet_error:
        return diet_error
    allergens = [value for value in (user.allergens or "").split(",") if value.strip()]
    return allergen_compatibility_error(allergens, item)


def assert_item_compatible(user: User, item: MenuItem) -> None:
    error = item_compatibility_error(user, item)
    if error:
        raise HTTPException(status_code=422, detail=error)


def assert_cart_compatible(user: User, items: list[tuple[MenuItem, int]]) -> None:
    subtotal = 0.0
    for item, quantity in items:
        assert_item_compatible(user, item)
        subtotal += item.price * quantity
    if user.budget is not None and round(subtotal, 2) > user.budget:
        raise HTTPException(
            status_code=422,
            detail="This cart exceeds your saved budget; update your profile before continuing",
        )


def restaurant_is_open_at(restaurant: Restaurant, current_time: time) -> bool:
    if not restaurant.is_open:
        return False
    hours = restaurant.open_hours.strip()
    if not hours:
        return True
    match = re.fullmatch(r"(\d{2}):(\d{2})-(\d{2}):(\d{2})", hours)
    if match is None:
        return False
    start_hour, start_minute, end_hour, end_minute = map(int, match.groups())
    try:
        start = time(start_hour, start_minute)
        end = time(end_hour, end_minute)
    except ValueError:
        return False
    if start == end:
        return True
    if start < end:
        return start <= current_time < end
    return current_time >= start or current_time < end


def restaurant_is_open_now(restaurant: Restaurant) -> bool:
    current_time = datetime.now(INDIA_TIMEZONE).time().replace(tzinfo=None)
    return restaurant_is_open_at(restaurant, current_time)
