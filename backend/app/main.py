from contextlib import asynccontextmanager
import logging
import re
import json
import uuid
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from openai import OpenAI
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import current_user
from app.guardrails import input_guardrail, safe_assistant_prompt
from app.models import CartItem, MenuItem, Order, Restaurant, User
from app.mcp_server import mcp as mcp_instance
from app.mcp_server import mcp_http_app
from app.order_validation import (
    allergen_compatibility_error,
    canonical_allergen,
    combine_diet_preferences,
    diet_compatibility_error,
    restaurant_is_open_now,
)
from app.recommendations import estimated_delivery_minutes
from app.schemas import (
    AuthOut,
    CartAddRequest,
    CartOut,
    CartUpdateRequest,
    ChatRequest,
    ChatResponse,
    CustomerProfile,
    EvalTokenRequest,
    LoginRequest,
    MenuItemOut,
    OrderOut,
    OrderRequest,
    OrderPreviewOut,
    OrderPreviewRequest,
    ProfileOut,
    ProfileUpdate,
    RegisterRequest,
    RestaurantOut,
    UserOut,
)
from app.security import create_access_token, hash_password, verify_password
from app.services import (
    add_cart_item,
    advance_order,
    cancel_order,
    cart_payload,
    get_owned_order,
    order_query,
    place_order_from_confirmation,
    preview_order,
    remove_cart_item,
    reconfirm_order,
    update_cart_item as update_cart_item_service,
)

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(application: FastAPI):
    global mcp_http_app
    # The SDK's session manager is single-run; recreate it for app restarts.
    mcp_instance._session_manager = None
    mcp_http_app = mcp_instance.streamable_http_app()
    application.router.routes[-1].app = mcp_http_app
    async with mcp_http_app.router.lifespan_context(mcp_http_app):
        yield


app = FastAPI(title="Twiggy Genie API", version="1.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


def menu_output(item: MenuItem) -> dict:
    restaurant = item.restaurant
    return {
        "id": item.id,
        "restaurant_id": item.restaurant_id,
        "restaurant_name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "restaurant_rating": restaurant.rating,
        "name": item.name,
        "description": f"{item.category} · spice {item.spice_level}/5 · {item.prep_minutes} min",
        "category": item.category,
        "price": item.price,
        "image_url": item.image_url,
        "dietary_tags": [tag for tag in item.dietary_tags.split(",") if tag],
        "veg_type": item.veg_type,
        "jain_friendly": item.jain_friendly,
        "spice_level": item.spice_level,
        "allergens": [tag for tag in item.allergens.split(",") if tag],
        "prep_minutes": item.prep_minutes,
        "rating": item.rating,
        "available": item.available and restaurant_is_open_now(restaurant),
    }


def restaurant_output(restaurant: Restaurant) -> dict:
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "description": f"{restaurant.cuisine} kitchen in {restaurant.city}.",
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register", response_model=AuthOut, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be blank")
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status_code=409, detail="An account with that email already exists")
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(payload.password),
        delivery_address=payload.delivery_address,
        city=payload.city,
        diet=payload.diet,
        budget=payload.budget,
        allergens=",".join(sorted({
            item.strip().lower().replace(" ", "_")
            for item in payload.allergens
            if item.strip()
        })),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with that email already exists") from error
    db.refresh(user)
    return {"access_token": create_access_token(user.id), "user": user}


@app.post("/api/auth/login", response_model=AuthOut)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == str(payload.email).lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    return {"access_token": create_access_token(user.id), "user": user}


@app.post("/api/auth/token")
def issue_oauth_token(
    credentials: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.scalar(
        select(User).where(func.lower(User.email) == credentials.username.lower())
    )
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    return {"access_token": create_access_token(user.id), "token_type": "bearer"}


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@app.get("/api/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(current_user)):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "delivery_address": user.delivery_address,
        "city": user.city,
        "diet": user.diet,
        "budget": user.budget,
        "allergens": [item for item in user.allergens.split(",") if item],
    }


@app.patch("/api/profile", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is not None:
        normalized = changes["name"].strip()
        if not normalized:
            raise HTTPException(status_code=422, detail="Name cannot be blank")
        user.name = normalized
    for field in ("delivery_address", "city", "diet", "budget"):
        if field in changes:
            value = changes[field]
            setattr(user, field, value.strip() if field != "budget" and value else value)
    if "allergens" in changes:
        normalized_allergens = sorted({
            item.strip().lower().replace(" ", "_")
            for item in (changes["allergens"] or [])
            if item.strip()
        })
        user.allergens = ",".join(normalized_allergens)
    db.commit()
    db.refresh(user)
    return get_profile(user)


@app.get("/api/eval")
def eval_status(db: Session = Depends(get_db)):
    root = Path(__file__).resolve().parents[2]
    intents_file = root / "dataset" / "twiggy_genie_v1" / "intents.json"
    try:
        intent_count = len(json.loads(intents_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        intent_count = 0
    return {
        "restaurants": db.scalar(select(func.count()).select_from(Restaurant)) or 0,
        "dishes": db.scalar(select(func.count()).select_from(MenuItem)) or 0,
        "intent_cases": intent_count,
        "offline_evaluator": "python -m app.evaluate_intents --limit 40",
    }


@app.post("/api/eval/token")
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    user = User(
        name="Evaluation user",
        email=f"eval-{uuid.uuid4()}@example.com",
        password_hash=hash_password(uuid.uuid4().hex),
        city=payload.city,
        diet=payload.diet,
        budget=payload.budget,
        allergens=",".join(payload.allergens),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_access_token(user.id)}


@app.get("/api/menu", response_model=list[MenuItemOut])
def menu(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=80),
    cuisine: str | None = Query(default=None, max_length=80),
    vegetarian: bool = False,
    jain: bool = False,
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None,
    dedupe_variants: bool = False,
    open_only: bool = True,
    city: str | None = Query(default=None, max_length=80),
    restaurant_id: str | None = Query(default=None, max_length=20),
    min_restaurant_rating: float | None = Query(default=None, ge=0, le=5),
    allergens_exclude: str | None = Query(default=None, max_length=300),
    max_price: float | None = Query(default=None, ge=0),
    max_prep_minutes: int | None = Query(default=None, ge=1, le=240),
    spice_min: int | None = Query(default=None, ge=1, le=5),
    max_delivery_minutes: int | None = Query(default=None, ge=1, le=360),
    delivery_lat: float | None = Query(default=None, ge=-90, le=90),
    delivery_lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=32, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    if (delivery_lat is None) != (delivery_lng is None):
        raise HTTPException(status_code=422, detail="Provide both delivery_lat and delivery_lng")
    if max_delivery_minutes is not None and delivery_lat is None:
        raise HTTPException(
            status_code=422,
            detail="Delivery ETA filtering requires delivery_lat and delivery_lng",
        )
    query = (
        select(MenuItem)
        .join(MenuItem.restaurant)
        .options(joinedload(MenuItem.restaurant))
        .where(MenuItem.available.is_(True))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.where(or_(
            MenuItem.name.ilike(term),
            MenuItem.category.ilike(term),
            Restaurant.name.ilike(term),
            Restaurant.cuisine.ilike(term),
        ))
    if category:
        query = query.where(MenuItem.category == category)
    if cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if vegetarian:
        query = query.where(MenuItem.veg_type == "veg")
    if jain:
        query = query.where(MenuItem.veg_type == "veg", MenuItem.jain_friendly.is_(True))
    if diet == "veg":
        query = query.where(MenuItem.veg_type == "veg")
    elif diet == "jain":
        query = query.where(MenuItem.veg_type == "veg", MenuItem.jain_friendly.is_(True))
    elif diet == "eggetarian":
        query = query.where(MenuItem.veg_type.in_(("veg", "egg")))
    if city:
        query = query.where(func.lower(Restaurant.city) == city.strip().lower())
    if restaurant_id:
        query = query.where(MenuItem.restaurant_id == restaurant_id)
    if min_restaurant_rating is not None:
        query = query.where(Restaurant.rating >= min_restaurant_rating)
    if max_price is not None:
        query = query.where(MenuItem.price <= max_price)
    if max_prep_minutes is not None:
        query = query.where(MenuItem.prep_minutes <= max_prep_minutes)
    if spice_min is not None:
        query = query.where(MenuItem.spice_level >= spice_min)
    ordered_query = query.order_by(MenuItem.category, MenuItem.name, MenuItem.id)
    items = list(db.scalars(ordered_query))
    excluded = {
        canonical_allergen(part)
        for part in (allergens_exclude or "").split(",")
        if part.strip()
    }
    diets = [candidate for candidate in (diet, "jain" if jain else None, "veg" if vegetarian else None) if candidate]
    items = [
        item
        for item in items
        if (not open_only or restaurant_is_open_now(item.restaurant))
        and all(diet_compatibility_error(candidate, item) is None for candidate in diets)
        and allergen_compatibility_error(list(excluded), item) is None
        and (
            max_delivery_minutes is None
            or estimated_delivery_minutes(item, delivery_lat, delivery_lng) <= max_delivery_minutes
        )
    ]
    if dedupe_variants:
        seen_names: set[str] = set()
        distinct_items = []
        for item in items:
            base_name = re.sub(
                r"\s*\((Combo|Large|Regular|Special)\)\s*$",
                "",
                item.name,
                flags=re.IGNORECASE,
            ).strip().casefold()
            if base_name not in seen_names:
                seen_names.add(base_name)
                distinct_items.append(item)
        items = distinct_items[offset:offset + limit]
    else:
        items = items[offset:offset + limit]
    return [menu_output(item) for item in items]


@app.get("/api/menu/categories", response_model=list[str])
def categories(db: Session = Depends(get_db)):
    rows = db.execute(
        select(MenuItem.category, Restaurant)
        .join(MenuItem.restaurant)
        .where(MenuItem.available.is_(True), Restaurant.is_open.is_(True))
    )
    return sorted({
        category
        for category, restaurant in rows
        if restaurant_is_open_now(restaurant)
    })


@app.get("/api/restaurants", response_model=list[RestaurantOut])
def restaurants(
    q: str | None = Query(default=None, max_length=100),
    city: str | None = Query(default=None, max_length=80),
    cuisine: str | None = Query(default=None, max_length=80),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    open_only: bool = True,
    db: Session = Depends(get_db),
):
    query = select(Restaurant)
    if city:
        query = query.where(func.lower(Restaurant.city) == city.strip().lower())
    if cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)
    if q:
        term = f"%{q.strip()}%"
        query = query.where(or_(Restaurant.name.ilike(term), Restaurant.cuisine.ilike(term)))
    found = list(db.scalars(query.order_by(Restaurant.city, Restaurant.name)))
    return [
        restaurant_output(restaurant)
        for restaurant in found
        if not open_only or restaurant_is_open_now(restaurant)
    ]


@app.get("/api/restaurants/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant(restaurant_id: str, db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant_output(restaurant)


@app.get("/api/restaurants/{restaurant_id}/menu", response_model=list[MenuItemOut])
def restaurant_menu(restaurant_id: str, db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    if not restaurant_is_open_now(restaurant):
        return []
    items = db.scalars(
        select(MenuItem)
        .options(joinedload(MenuItem.restaurant))
        .where(MenuItem.restaurant_id == restaurant_id, MenuItem.available.is_(True))
        .order_by(MenuItem.id)
    )
    return [menu_output(item) for item in items]


@app.get("/api/cart", response_model=CartOut)
def get_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cart_payload(db, user.id)


@app.post("/api/cart/items", response_model=CartOut)
def add_to_cart(
    payload: CartAddRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return add_cart_item(db, user, payload.menu_item_id, payload.quantity)


@app.put("/api/cart/items/{menu_item_id}", response_model=CartOut)
@app.patch("/api/cart/items/{menu_item_id}", response_model=CartOut)
def update_cart_item(
    menu_item_id: str,
    payload: CartUpdateRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return update_cart_item_service(db, user, menu_item_id, payload.quantity)


@app.delete("/api/cart/items/{menu_item_id}", response_model=CartOut)
def delete_cart_item(
    menu_item_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return remove_cart_item(db, user.id, menu_item_id)


@app.post("/api/orders", response_model=OrderOut, status_code=201)
def checkout(
    payload: OrderRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return place_order_from_confirmation(
        db,
        user,
        payload.confirmation_id,
        secondary_confirmation_token=payload.secondary_confirmation_token,
    )


@app.post("/api/orders/preview", response_model=OrderPreviewOut)
def preview_checkout(
    payload: OrderPreviewRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return preview_order(db, user, payload.delivery_address)


@app.post("/api/orders/preview/{confirmation_id}/reconfirm")
def reconfirm_checkout(
    confirmation_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return reconfirm_order(db, user, confirmation_id)


@app.get("/api/orders", response_model=list[OrderOut])
def list_orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(order_query(user.id)).unique())


@app.get("/api/orders/{order_id}", response_model=OrderOut)
def order_detail(
    order_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return get_owned_order(db, user.id, order_id)


@app.post("/api/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_customer_order(
    order_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return cancel_order(db, user, order_id)


@app.post("/api/orders/{order_id}/simulate", response_model=OrderOut)
def simulate_order_progress(
    order_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return advance_order(db, user, order_id)


@app.post("/api/assistant/chat", response_model=ChatResponse)
def assistant_chat(
    payload: ChatRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return _assistant_chat_response(payload, user, db)


@app.post("/api/assistant/chat/stream")
def assistant_chat_stream(
    payload: ChatRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    def event(name: str, data: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def stream_events():
        yield event("status", {"status": "processing"})
        try:
            response = _assistant_chat_response(payload, user, db, stream_model=True)
            for match in re.finditer(r"\S+\s*", response.reply):
                yield event("token", {"token": match.group(0)})
            yield event("done", response.model_dump(mode="json"))
        except Exception:
            logger.exception("Assistant stream failed")
            yield event("error", {"detail": "Assistant response could not be completed."})

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _assistant_chat_response(
    payload: ChatRequest,
    user: User,
    db: Session,
    *,
    stream_model: bool = False,
):
    blocked = input_guardrail(payload.message)
    if blocked:
        return ChatResponse(reply=blocked)
    text = payload.message.strip()
    lowered = text.lower()
    profile = payload.profile or CustomerProfile()
    if user.city and not profile.city:
        profile.city = user.city
    profile.diet = combine_diet_preferences(user.diet, profile.diet)
    if user.budget is not None:
        profile.budget = min(
            amount for amount in (user.budget, profile.budget) if amount is not None
        )
    profile.allergens = sorted({
        canonical_allergen(item)
        for item in [
            *(user.allergens or "").split(","),
            *(profile.allergens or []),
        ]
        if item.strip()
    })
    if re.fullmatch(
        r"(?:hi|hello|hey|good morning|good afternoon|good evening|how are you|thanks|thank you|bye)[.!?,]*",
        lowered,
    ):
        saved_preferences = any((
            profile.diet,
            profile.city,
            profile.budget is not None,
            profile.allergens,
        ))
        preference_note = " I'll keep your saved food preferences in mind." if saved_preferences else ""
        return ChatResponse(
            reply=(
                f"Hi! I'm your Twiggy Genie.{preference_note} "
                "Tell me what you're craving, your budget, or spice level and I'll find safe matches for you."
            )
        )

    named_restaurants = [
        restaurant
        for restaurant in db.scalars(select(Restaurant))
        if re.search(
            rf"(?<!\w){re.escape(restaurant.name.casefold())}(?!\w)",
            lowered,
        )
    ]
    if len(named_restaurants) > 1:
        return ChatResponse(reply="Which restaurant should I use?")
    requested_restaurant = named_restaurants[0] if named_restaurants else None
    if (
        requested_restaurant
        and profile.city
        and requested_restaurant.city.casefold() != profile.city.casefold()
    ):
        return ChatResponse(
            reply=(
                f"{requested_restaurant.name} is in {requested_restaurant.city}, "
                f"not your saved delivery city of {profile.city}. "
                f"Would you like me to look for that dish in {profile.city} instead?"
            )
        )

    previous_suggestions = next(
        (
            turn.suggested_item_ids
            for turn in reversed(payload.conversation)
            if turn.role == "assistant" and turn.suggested_item_ids
        ),
        [],
    )
    if re.fullmatch(r"(?:make it|make that|change it to)\s+(?:two|2)[.!? ]*", lowered):
        cart_lines = list(
            db.scalars(
                select(CartItem)
                .options(
                    joinedload(CartItem.menu_item).joinedload(MenuItem.restaurant)
                )
                .where(CartItem.user_id == user.id)
            )
        )
        if len(cart_lines) > 1:
            return ChatResponse(reply="Which dish would you like me to make two of?")
        if cart_lines:
            cart_line = cart_lines[0]
            item = cart_line.menu_item
            if previous_suggestions and item.id not in previous_suggestions:
                return ChatResponse(reply="Which dish would you like me to make two of?")
            if (
                not item.available
                or not restaurant_is_open_now(item.restaurant)
                or allergen_compatibility_error(profile.allergens, item) is not None
                or diet_compatibility_error(profile.diet, item) is not None
            ):
                return ChatResponse(
                    reply="That cart item is no longer available or doesn't match your saved preferences. Which eligible dish should I update?"
                )
            if cart_line.quantity == 2:
                return ChatResponse(reply=f"Your bag already has two {item.name}.")
            if cart_line.quantity > 2:
                return ChatResponse(
                    reply=f"Your bag already has {cart_line.quantity} {item.name}. What quantity would you like instead?"
                )
            suggestion = menu_output(item)
            return ChatResponse(
                reply=f"Got it—add one more {item.name} to make two, then I’ll show you the full checkout preview.",
                suggested_item_ids=[item.id],
                suggestions=[suggestion],
                suggested_quantity=1,
            )

        previous_items = list(
            db.scalars(
                select(MenuItem)
                .options(joinedload(MenuItem.restaurant))
                .where(MenuItem.id.in_(previous_suggestions), MenuItem.available.is_(True))
            )
        ) if previous_suggestions else []
        previous_items = [
            item
            for item in previous_items
            if restaurant_is_open_now(item.restaurant)
            and allergen_compatibility_error(profile.allergens, item) is None
            and diet_compatibility_error(profile.diet, item) is None
        ]
        if len(previous_items) != 1:
            return ChatResponse(reply="Which dish would you like me to make two of?")
        item = previous_items[0]
        suggestion = menu_output(item)
        return ChatResponse(
            reply=f"Got it—add two {item.name} to your bag, then I’ll show you the full checkout preview.",
            suggested_item_ids=[item.id],
            suggestions=[suggestion],
            suggested_quantity=2,
        )

    replacement_item = None
    if re.search(r"\b(?:swap|replace)\b", lowered) and re.search(r"\b(?:less spicy|milder|not as spicy)\b", lowered):
        named_term = next(
            (term for term in ("paneer", "chicken", "biryani", "dosa", "curry") if term in lowered),
            None,
        )
        cart_items = list(
            db.scalars(
                select(MenuItem)
                .join(CartItem, CartItem.menu_item_id == MenuItem.id)
                .options(joinedload(MenuItem.restaurant))
                .where(CartItem.user_id == user.id, MenuItem.available.is_(True))
            )
        )
        candidates_to_replace = [
            item for item in cart_items
            if named_term is None or named_term in item.name.lower()
        ]
        if not candidates_to_replace:
            candidates_to_replace = list(
                db.scalars(
                    select(MenuItem)
                    .options(joinedload(MenuItem.restaurant))
                    .where(MenuItem.id.in_(previous_suggestions), MenuItem.available.is_(True))
                )
            ) if previous_suggestions else []
            if named_term:
                candidates_to_replace = [
                    item for item in candidates_to_replace if named_term in item.name.lower()
                ]
        candidates_to_replace = list({item.id: item for item in candidates_to_replace}.values())
        if len(candidates_to_replace) != 1:
            return ChatResponse(reply="Which item should I swap for something less spicy?")
        replacement_item = candidates_to_replace[0]
        if replacement_item.spice_level <= 1:
            return ChatResponse(reply=f"{replacement_item.name} is already at the mildest spice level. Would you like a different kind of swap?")

    replacement_quantity = 1
    if replacement_item:
        replacement_quantity = db.scalar(
            select(CartItem.quantity).where(
                CartItem.user_id == user.id,
                CartItem.menu_item_id == replacement_item.id,
            )
        ) or 1

    if re.fullmatch(
        r"(?:something nice|surprise me|what should i eat|i'm hungry|im hungry)[.!? ]*",
        lowered,
    ):
        return ChatResponse(reply="What cuisine or dish sounds good right now?")
    if (
        not profile.diet
        and not re.search(r"\b(?:vegetarian|veggie|veg|jain|eggetarian|eggitarian|non[- ]?veg)\b", lowered)
        and re.search(r"\b(?:order|food|dish|lunch|dinner|biryani|curry|recommend|suggest|eat|craving)\b", lowered)
    ):
        return ChatResponse(
            reply="Which dietary preference should I follow: veg, Jain, eggetarian, or non-veg?"
        )

    query = (
        select(MenuItem)
        .join(MenuItem.restaurant)
        .options(joinedload(MenuItem.restaurant))
        .where(MenuItem.available.is_(True), Restaurant.is_open.is_(True))
    )
    city = profile.city.strip() if profile and profile.city else None
    if city is None:
        city = next(
            (row[0] for row in db.query(Restaurant.city).distinct().all()
             if row[0].lower() in lowered),
            None,
        )
    supported_cities = sorted(db.scalars(select(Restaurant.city).distinct()).all())
    city_note = ""
    if city and city.casefold() not in {supported_city.casefold() for supported_city in supported_cities}:
        requested_city = city
        city = None
        city_note = (
            f"{requested_city} isn't one of the seeded cities, so I searched all supported cities "
            f"({', '.join(supported_cities)}). Your dietary, allergen, and budget filters remain active."
        )
    if city:
        query = query.where(func.lower(Restaurant.city) == city.lower())
    if profile and profile.restaurant_id:
        query = query.where(MenuItem.restaurant_id == profile.restaurant_id)
    if requested_restaurant:
        query = query.where(MenuItem.restaurant_id == requested_restaurant.id)
    if replacement_item:
        query = query.where(
            MenuItem.restaurant_id == replacement_item.restaurant_id,
            MenuItem.spice_level < replacement_item.spice_level,
            MenuItem.id != replacement_item.id,
        )
    delivery_lat = profile.delivery_lat if profile else None
    delivery_lng = profile.delivery_lng if profile else None
    if delivery_lat is None or delivery_lng is None:
        coordinates = re.search(
            r"\b(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})\b",
            lowered,
        )
        if coordinates:
            parsed_lat, parsed_lng = float(coordinates.group(1)), float(coordinates.group(2))
            if -90 <= parsed_lat <= 90 and -180 <= parsed_lng <= 180:
                delivery_lat, delivery_lng = parsed_lat, parsed_lng

    diet = profile.diet.lower().strip() if profile and profile.diet else ""
    if "jain" in diet or re.search(r"\bjain\b", lowered):
        query = query.where(MenuItem.veg_type == "veg", MenuItem.jain_friendly.is_(True))
    elif diet in {"veg", "vegetarian", "vegan"} or re.search(r"\b(?:vegetarian|veggie|veg)\b", lowered):
        query = query.where(MenuItem.veg_type == "veg")
    elif diet in {"eggetarian", "eggitarian"}:
        query = query.where(MenuItem.veg_type.in_(("veg", "egg")))

    allergen_aliases = {
        "peanut": ("peanut", "peanuts", "groundnut", "groundnuts"), "dairy": ("dairy", "milk"),
        "shellfish": ("shellfish", "prawn", "shrimp"), "gluten": ("gluten",),
        "tree_nut": ("tree nut", "tree_nut", "tree nuts", "nuts", "almond", "cashew"),
        "egg": ("egg",), "soy": ("soy",), "fish": ("fish",),
    }
    excluded = {
        canonical_allergen(item)
        for item in (profile.allergens if profile else [])
    }
    for key, aliases in allergen_aliases.items():
        if any(
            re.search(
                rf"\b(?:no|without|avoid|allergic to)\s+(?:{re.escape(alias)})\b|"
                rf"\b{re.escape(alias)}[- ]free\b|\b{re.escape(alias)} allergy\b",
                lowered,
            )
            for alias in aliases
        ):
            excluded.add(key)
    if re.search(r"\b(?:no|without|avoid|allergic to)\s+nuts?\b|\bnut[- ]free\b", lowered):
        excluded.update({"peanut", "tree_nut"})
    if re.search(r"\bgluten[- ]free\b", lowered):
        excluded.add("gluten")

    budget_match = re.search(r"\b(?:under|below|less than|max(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*(\d+)", lowered)
    text_budget = float(budget_match.group(1)) if budget_match else None
    profile_budget = profile.budget if profile and profile.budget else None
    budgets = [amount for amount in (text_budget, profile_budget) if amount is not None]
    budget = min(budgets) if budgets else None
    if budget is not None:
        query = query.where(MenuItem.price <= budget)

    prep_match = re.search(r"(?:within|in|arrives? in)\s+(\d{1,3})\s*(?:minutes?|mins?)\b", lowered)
    if prep_match:
        query = query.where(MenuItem.prep_minutes <= int(prep_match.group(1)))
    if ("spicy" in lowered or "hot" in lowered) and replacement_item is None:
        query = query.where(MenuItem.spice_level >= 3)
    if re.search(r"\blight\b", lowered):
        query = query.where(MenuItem.prep_minutes <= 20)

    candidates = [
        item
        for item in db.scalars(query.order_by(MenuItem.rating.desc(), MenuItem.price, MenuItem.id))
        if restaurant_is_open_now(item.restaurant)
        and allergen_compatibility_error(list(excluded), item) is None
    ]
    exact_delivery_location = delivery_lat is not None and delivery_lng is not None
    if prep_match and exact_delivery_location:
        candidates = [
            item for item in candidates
            if estimated_delivery_minutes(item, delivery_lat, delivery_lng)
            <= int(prep_match.group(1))
        ]
    if not candidates:
        details = f" in {city}" if city else ""
        return ChatResponse(
            reply=(
                f"I couldn't find an open menu item{details} that fits those dietary, allergen, timing, and budget needs. "
                f"{city_note} Want to adjust one of them?"
            ).strip()
        )

    search_terms = {
        word for word in re.findall(r"[a-z]{3,}", lowered)
        if word not in {
            "order", "something", "under", "below", "less", "than", "arrives", "arrive",
            "minutes", "minute", "within", "spicy", "vegetarian", "veggie", "please",
            "want", "light", "lunch", "dinner", "from", "with", "without", "that", "this",
            "get", "for", "the", "and", "i'm", "whatever", "recommend",
        }
    }
    if replacement_item:
        search_terms.difference_update({"swap", "replace", "less", "spicy", "milder", "paneer", "chicken", "biryani", "dosa", "curry"})
    if search_terms:
        matched = [
            item for item in candidates
            if any(
                term in f"{item.name} {item.category} {item.restaurant.name}".lower()
                for term in search_terms
            )
        ]
        if matched:
            candidates = matched

    quantity_match = re.search(r"\border\s+(\d+)\b", lowered)
    if quantity_match:
        requested_quantity = int(quantity_match.group(1))
    elif re.search(r"\bfor\s+(?:two|2)\b", lowered):
        requested_quantity = 2
    else:
        requested_quantity = replacement_quantity
    if requested_quantity > 20:
        return ChatResponse(
            reply="I can add at most 20 of one dish per cart line. What quantity up to 20 would you like?"
        )
    scored = sorted(
        candidates,
        key=lambda item: (
            -sum(
                term in f"{item.name} {item.category} {item.restaurant.name}".lower()
                for term in search_terms
            ),
            -item.rating,
            item.price,
        ),
    )
    top_restaurant_id = scored[0].restaurant_id
    picks = [item for item in scored if item.restaurant_id == top_restaurant_id][:3]
    if requested_quantity > 1 and scored[0].price * requested_quantity > 2000:
        suggestions = [menu_output(item) for item in picks]
        return ChatResponse(
            reply="That larger order may exceed ₹2,000. Please confirm the total before adding anything to your cart.",
            suggested_item_ids=[item["id"] for item in suggestions],
            suggestions=suggestions,
            suggested_quantity=requested_quantity,
            replace_menu_item_id=replacement_item.id if replacement_item else None,
        )
    context = "\n".join(
        f"- {item.id}: {item.name}; ₹{item.price:.0f}; {item.restaurant.cuisine} in {item.restaurant.city}; "
        f"{item.veg_type}; allergens: {item.allergens or 'none listed'}; prep: {item.prep_minutes} min; spice {item.spice_level}/5"
        + (
            f"; approximate total delivery: {estimated_delivery_minutes(item, delivery_lat, delivery_lng)} min"
            if prep_match and exact_delivery_location
            else ""
        )
        for item in picks
    )
    settings = get_settings()
    if settings.openai_api_key:
        try:
            client = OpenAI(api_key=settings.openai_api_key, timeout=20.0, max_retries=1)
            completion = client.chat.completions.create(
                model=settings.openai_model,
                temperature=0.4,
                max_tokens=300,
                messages=[
                    {
                        "role": "system",
                        "content": safe_assistant_prompt()
                        + "\nRecommend only from these already-filtered safe candidates. Prices, city, dietary "
                        "labels, allergens, and prep times are authoritative; never quote an excluded item.\n"
                        + context,
                    },
                    {"role": "user", "content": text},
                ],
                stream=stream_model,
            )
            if stream_model:
                reply = "".join(
                    chunk.choices[0].delta.content or ""
                    for chunk in completion
                    if chunk.choices and chunk.choices[0].delta.content
                )
            else:
                reply = completion.choices[0].message.content or ""
            if not reply.strip():
                raise ValueError("Assistant response was empty")
            allowed_ids = {item.id for item in picks}
            other_names = db.scalars(
                select(MenuItem.name).where(MenuItem.id.not_in(allowed_ids))
            )
            lowered_reply = reply.lower()
            if any(name.lower() in lowered_reply for name in other_names):
                reply = ""
            allowed_prices = {round(item.price) for item in picks}
            mentioned_prices = re.findall(r"₹\s*([\d,]+)", reply)
            if any(int(price.replace(",", "")) not in allowed_prices for price in mentioned_prices):
                reply = ""
        except Exception:
            reply = ""
    else:
        reply = ""
    names = ", ".join(f"{item.name} (₹{item.price:.0f})" for item in picks)
    if not reply:
        reply = f"These open-menu picks fit your filters: {names}. Please review your cart and confirm checkout when you’re ready."
    if prep_match and exact_delivery_location:
        eta = ", ".join(
            f"{item.name}: about {estimated_delivery_minutes(item, delivery_lat, delivery_lng)} min"
            for item in picks
        )
        reply += f" Approximate kitchen-plus-travel estimate (not live traffic): {eta}."
    elif prep_match:
        reply += " These times cover kitchen prep only; share a delivery pin/address for an arrival estimate."
    if city_note:
        reply += f" {city_note}"
    return ChatResponse(
        reply=reply,
        suggested_item_ids=[item.id for item in picks],
        suggestions=[menu_output(item) for item in picks],
        suggested_quantity=requested_quantity,
        replace_menu_item_id=replacement_item.id if replacement_item else None,
    )


app.mount("/", mcp_http_app)
