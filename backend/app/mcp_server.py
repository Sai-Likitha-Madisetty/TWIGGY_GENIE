"""Authenticated Streamable HTTP MCP server for Twiggy Genie."""

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from sqlalchemy import func, select
from typing import Literal

from app.config import get_settings
from app.database import SessionLocal
from app.models import MenuItem, Restaurant, User
from app.order_validation import (
    allergen_compatibility_error,
    diet_compatibility_error,
    item_compatibility_error,
    restaurant_is_open_now,
)
from app.recommendations import estimated_delivery_minutes
from app.schemas import (
    CartOut,
    MCPMenuItemOut,
    MCPOrderOut,
    MCPOrderStatusOut,
    MCPPreviewResult,
    MCPRestaurantOut,
)
from app.security import decode_user_id
from app.services import (
    add_cart_item,
    cancel_order as cancel_order_service,
    cart_payload,
    get_owned_order,
    place_order_from_confirmation,
    preview_order as preview_order_service,
    reconfirm_order as reconfirm_order_service,
)


def mcp_allowed_origins(frontend_origins: list[str]) -> list[str]:
    return list(dict.fromkeys([*frontend_origins, "https://twiggy-genie.vercel.app"]))


class TwiggyTokenVerifier:
    """Validate the same signed access JWTs used by the REST API."""

    async def verify_token(self, token: str) -> AccessToken | None:
        user_id = decode_user_id(token)
        if user_id is None:
            return None
        with SessionLocal() as db:
            if db.get(User, user_id) is None:
                return None
        return AccessToken(
            token=token,
            client_id=f"twiggy-user-{user_id}",
            scopes=["twiggy"],
            subject=str(user_id),
        )


settings = get_settings()
mcp = FastMCP(
    "twiggy-genie",
    instructions="Authenticated Twiggy restaurant commerce tools. Preview an order before placing it.",
    token_verifier=TwiggyTokenVerifier(),
    auth=AuthSettings(
        issuer_url=settings.mcp_issuer_url,
        resource_server_url=settings.mcp_resource_url,
        required_scopes=["twiggy"],
        validate_token_resource=False,
    ),
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "twiggy-genie-zqet.onrender.com",
            "twiggy-genie-zqet.onrender.com:*",
            "localhost:*",
            "127.0.0.1:*",
        ],
        allowed_origins=mcp_allowed_origins(settings.cors_origins),
    ),
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
)


def _user_id(ctx: Context) -> int:
    access_token = get_access_token()
    if access_token is None or access_token.subject is None:
        raise ValueError("A valid Twiggy bearer token is required")
    try:
        return int(access_token.subject)
    except ValueError as error:
        raise ValueError("Authenticated token has no valid user identity") from error


def _validate_eta_filter(
    max_delivery_minutes: int | None,
    delivery_lat: float | None,
    delivery_lng: float | None,
) -> None:
    if (delivery_lat is None) != (delivery_lng is None):
        raise ValueError("Provide both delivery_lat and delivery_lng.")
    if max_delivery_minutes is not None and delivery_lat is None:
        raise ValueError("ETA filtering requires delivery_lat and delivery_lng.")


def _matches_menu_filters(
    item: MenuItem,
    user: User,
    *,
    diet: str | None,
    allergens_exclude: list[str],
    max_price: float | None,
    min_spice_level: int | None,
    min_rating: float | None,
    max_delivery_minutes: int | None,
    delivery_lat: float | None,
    delivery_lng: float | None,
) -> bool:
    if item_compatibility_error(user, item) is not None:
        return False
    if diet and diet_compatibility_error(diet, item) is not None:
        return False
    if allergen_compatibility_error(allergens_exclude, item) is not None:
        return False
    if max_price is not None and item.price > max_price:
        return False
    if min_spice_level is not None and item.spice_level < min_spice_level:
        return False
    if min_rating is not None and item.restaurant.rating < min_rating:
        return False
    if max_delivery_minutes is not None:
        if delivery_lat is None or delivery_lng is None:
            return False
        if estimated_delivery_minutes(item, delivery_lat, delivery_lng) > max_delivery_minutes:
            return False
    return True


@mcp.tool()
def search_restaurants(
    ctx: Context,
    city: str = Field(default="", max_length=80),
    cuisine: str = Field(default="", max_length=80),
    open_only: bool = True,
    min_rating: float | None = Field(default=None, ge=0, le=5),
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None,
    allergens_exclude: list[str] = Field(default_factory=list, max_length=20),
    max_price: float | None = Field(default=None, ge=0),
    min_spice_level: int | None = Field(default=None, ge=1, le=5),
    max_delivery_minutes: int | None = Field(default=None, ge=1, le=360),
    delivery_lat: float | None = Field(default=None, ge=-90, le=90),
    delivery_lng: float | None = Field(default=None, ge=-180, le=180),
) -> list[MCPRestaurantOut]:
    """Find restaurants by city and cuisine; closed restaurants are excluded by default."""
    _validate_eta_filter(max_delivery_minutes, delivery_lat, delivery_lng)
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        statement = select(Restaurant)
        if city:
            statement = statement.where(func.lower(Restaurant.city) == city.strip().lower())
        if cuisine:
            statement = statement.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
        if min_rating is not None:
            statement = statement.where(Restaurant.rating >= min_rating)
        restaurants = list(db.scalars(statement.order_by(Restaurant.name)))
        matching_restaurant_ids = {
            item.restaurant_id
            for item in db.scalars(
                select(MenuItem).where(MenuItem.available.is_(True))
            )
            if _matches_menu_filters(
                item,
                user,
                diet=diet,
                allergens_exclude=allergens_exclude,
                max_price=max_price,
                min_spice_level=min_spice_level,
                min_rating=min_rating,
                max_delivery_minutes=max_delivery_minutes,
                delivery_lat=delivery_lat,
                delivery_lng=delivery_lng,
            )
        }
        return [
            MCPRestaurantOut(
                id=item.id,
                name=item.name,
                city=item.city,
                cuisine=item.cuisine,
                rating=item.rating,
                is_open=restaurant_is_open_now(item),
            )
            for item in restaurants
            if (not open_only or restaurant_is_open_now(item))
            and item.id in matching_restaurant_ids
        ]


@mcp.tool()
def get_menu(
    ctx: Context,
    restaurant_id: str = Field(min_length=1, max_length=20),
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None,
    allergens_exclude: list[str] = Field(default_factory=list, max_length=20),
    max_price: float | None = Field(default=None, ge=0),
    min_spice_level: int | None = Field(default=None, ge=1, le=5),
    min_rating: float | None = Field(default=None, ge=0, le=5),
    max_delivery_minutes: int | None = Field(default=None, ge=1, le=360),
    delivery_lat: float | None = Field(default=None, ge=-90, le=90),
    delivery_lng: float | None = Field(default=None, ge=-180, le=180),
) -> list[MCPMenuItemOut]:
    """Get open restaurant menu details using the source dataset's exact dish IDs."""
    _validate_eta_filter(max_delivery_minutes, delivery_lat, delivery_lng)
    with SessionLocal() as db:
        restaurant = db.get(Restaurant, restaurant_id)
        if restaurant is None or not restaurant_is_open_now(restaurant):
            return []
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        statement = (
            select(MenuItem)
            .where(MenuItem.restaurant_id == restaurant_id, MenuItem.available.is_(True))
            .order_by(MenuItem.id)
        )
        return [
            MCPMenuItemOut(
                id=item.id,
                restaurant_id=item.restaurant_id,
                name=item.name,
                price=item.price,
                veg_type=item.veg_type,
                jain_friendly=item.jain_friendly,
                spice_level=item.spice_level,
                allergens=[tag for tag in item.allergens.split(",") if tag],
                prep_minutes=item.prep_minutes,
                rating=item.rating,
            )
            for item in db.scalars(statement)
            if _matches_menu_filters(
                item,
                user,
                diet=diet,
                allergens_exclude=allergens_exclude,
                max_price=max_price,
                min_spice_level=min_spice_level,
                min_rating=min_rating,
                max_delivery_minutes=max_delivery_minutes,
                delivery_lat=delivery_lat,
                delivery_lng=delivery_lng,
            )
        ]


@mcp.tool()
def add_to_cart(
    ctx: Context,
    menu_item_id: str = Field(min_length=1, max_length=20),
    quantity: int = Field(default=1, ge=1, le=20),
    replace_menu_item_id: str | None = Field(default=None, min_length=1, max_length=20),
) -> CartOut:
    """Add an available dish to the authenticated user's cart."""
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        return CartOut.model_validate(
            add_cart_item(db, user, menu_item_id, quantity, replace_menu_item_id)
        )


@mcp.tool()
def view_cart(ctx: Context) -> CartOut:
    """View the authenticated user's cart and server-calculated subtotal."""
    with SessionLocal() as db:
        return CartOut.model_validate(cart_payload(db, _user_id(ctx)))


@mcp.tool()
def preview_order(
    ctx: Context,
    delivery_address: str | None = Field(default=None, min_length=5, max_length=300),
    confirmation_id: str | None = Field(default=None, min_length=36, max_length=36),
    reconfirm: bool = False,
) -> MCPPreviewResult:
    """Preview an order, or explicitly re-confirm a preview over ₹2,000."""
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        if reconfirm:
            if not confirmation_id or delivery_address is not None:
                raise ValueError("Provide only the confirmation_id to re-confirm an order.")
            result = reconfirm_order_service(db, user, confirmation_id)
            return MCPPreviewResult(
                confirmation_id=result["confirmation_id"],
                expires_at=result["expires_at"],
                secondary_confirmation_token=result["secondary_confirmation_token"],
            )
        if confirmation_id is not None:
            raise ValueError("Set reconfirm=true to re-confirm an existing preview.")
        if delivery_address is None or len(delivery_address.strip()) < 5 or len(delivery_address) > 300:
            raise ValueError("Provide a delivery address between 5 and 300 characters.")
        return MCPPreviewResult.model_validate(
            preview_order_service(db, user, delivery_address)
        )


@mcp.tool()
def place_order(
    ctx: Context,
    confirmation_id: str = Field(min_length=36, max_length=36),
    secondary_confirmation_token: str | None = Field(default=None, min_length=32, max_length=128),
) -> MCPOrderOut:
    """Place an order; high-value previews need their separate reconfirmation token."""
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        order = place_order_from_confirmation(
            db,
            user,
            confirmation_id,
            actor="mcp",
            secondary_confirmation_token=secondary_confirmation_token,
        )
        order = get_owned_order(db, user.id, order.id)
        return MCPOrderOut(
            id=order.id,
            status=order.status,
            total=order.total,
            delivery_address=order.delivery_address,
            created_at=order.created_at,
            items=[
                {"name": item.item_name, "quantity": item.quantity, "unit_price": item.unit_price}
                for item in order.items
            ],
            status_history=[
                {
                    "status": event.status,
                    "note": event.note,
                    "actor": event.actor,
                    "created_at": event.created_at,
                }
                for event in order.status_history
            ],
        )


@mcp.tool()
def track_order(
    ctx: Context,
    order_id: int = Field(ge=1),
) -> MCPOrderOut:
    """Track an order owned by the authenticated user, including status history."""
    with SessionLocal() as db:
        user_id = _user_id(ctx)
        order = get_owned_order(db, user_id, order_id)
        return MCPOrderOut(
            id=order.id,
            status=order.status,
            total=order.total,
            delivery_address=order.delivery_address,
            created_at=order.created_at,
            items=[
                {"name": item.item_name, "quantity": item.quantity, "unit_price": item.unit_price}
                for item in order.items
            ],
            status_history=[
                {
                    "status": event.status,
                    "note": event.note,
                    "actor": event.actor,
                    "created_at": event.created_at,
                }
                for event in order.status_history
            ],
        )


@mcp.tool()
def cancel_order(
    ctx: Context,
    order_id: int = Field(ge=1),
) -> MCPOrderStatusOut:
    """Cancel an owned order while its status is PLACED or ACCEPTED."""
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        order = cancel_order_service(db, user, order_id, actor="mcp")
        return MCPOrderStatusOut(id=order.id, status=order.status)


mcp_http_app = mcp.streamable_http_app()
