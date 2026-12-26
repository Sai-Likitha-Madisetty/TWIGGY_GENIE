"""Authenticated Streamable HTTP MCP server for Twiggy Genie."""

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import Context, FastMCP
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import MenuItem, Restaurant, User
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


@mcp.tool()
def search_restaurants(city: str = "", cuisine: str = "", open_only: bool = True) -> list[dict]:
    """Find restaurants by city and cuisine; closed restaurants are excluded by default."""
    with SessionLocal() as db:
        statement = select(Restaurant)
        if open_only:
            statement = statement.where(Restaurant.is_open.is_(True))
        if city:
            statement = statement.where(Restaurant.city.ilike(city[:80]))
        if cuisine:
            statement = statement.where(Restaurant.cuisine.ilike(cuisine[:80]))
        return [
            {
                "id": item.id,
                "name": item.name,
                "city": item.city,
                "cuisine": item.cuisine,
                "rating": item.rating,
                "is_open": item.is_open,
            }
            for item in db.scalars(statement.order_by(Restaurant.name))
        ]


@mcp.tool()
def get_menu(restaurant_id: str) -> list[dict]:
    """Get open restaurant menu details using the source dataset's exact dish IDs."""
    with SessionLocal() as db:
        restaurant = db.get(Restaurant, restaurant_id)
        if restaurant is None or not restaurant.is_open:
            return []
        statement = (
            select(MenuItem)
            .where(MenuItem.restaurant_id == restaurant_id, MenuItem.available.is_(True))
            .order_by(MenuItem.id)
        )
        return [
            {
                "id": item.id,
                "restaurant_id": item.restaurant_id,
                "name": item.name,
                "price": item.price,
                "veg_type": item.veg_type,
                "jain_friendly": item.jain_friendly,
                "spice_level": item.spice_level,
                "allergens": item.allergens.split(",") if item.allergens else [],
                "prep_minutes": item.prep_minutes,
                "rating": item.rating,
            }
            for item in db.scalars(statement)
        ]


@mcp.tool()
def add_to_cart(menu_item_id: str, ctx: Context, quantity: int = 1) -> dict:
    """Add an available dish to the authenticated user's cart."""
    if quantity < 1 or quantity > 20:
        raise ValueError("quantity must be between 1 and 20")
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        return add_cart_item(db, user, menu_item_id, quantity)


@mcp.tool()
def view_cart(ctx: Context) -> dict:
    """View the authenticated user's cart and server-calculated subtotal."""
    with SessionLocal() as db:
        return cart_payload(db, _user_id(ctx))


@mcp.tool()
def preview_order(
    ctx: Context,
    delivery_address: str | None = None,
    confirmation_id: str | None = None,
    reconfirm: bool = False,
) -> dict:
    """Preview an order, or explicitly re-confirm a preview over ₹2,000."""
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        if reconfirm:
            if not confirmation_id or delivery_address is not None:
                raise ValueError("Provide only the confirmation_id to re-confirm an order.")
            return reconfirm_order_service(db, user, confirmation_id)
        if confirmation_id is not None:
            raise ValueError("Set reconfirm=true to re-confirm an existing preview.")
        if delivery_address is None or len(delivery_address.strip()) < 5 or len(delivery_address) > 300:
            raise ValueError("Provide a delivery address between 5 and 300 characters.")
        return preview_order_service(db, user, delivery_address)


@mcp.tool()
def place_order(
    confirmation_id: str,
    ctx: Context,
    secondary_confirmation_token: str | None = None,
) -> dict:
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
        return {
            "id": order.id,
            "status": order.status,
            "total": order.total,
            "delivery_address": order.delivery_address,
            "status_history": [
                {"status": event.status, "note": event.note, "created_at": event.created_at}
                for event in order.status_history
            ],
        }


@mcp.tool()
def track_order(order_id: int, ctx: Context) -> dict:
    """Track an order owned by the authenticated user, including status history."""
    with SessionLocal() as db:
        user_id = _user_id(ctx)
        order = get_owned_order(db, user_id, order_id)
        return {
            "id": order.id,
            "status": order.status,
            "total": order.total,
            "created_at": order.created_at,
            "items": [
                {"name": item.item_name, "quantity": item.quantity, "unit_price": item.unit_price}
                for item in order.items
            ],
            "status_history": [
                {"status": event.status, "note": event.note, "actor": event.actor, "created_at": event.created_at}
                for event in order.status_history
            ],
        }


@mcp.tool()
def cancel_order(order_id: int, ctx: Context) -> dict:
    """Cancel an owned order while its status is received or confirmed."""
    with SessionLocal() as db:
        user = db.get(User, _user_id(ctx))
        if user is None:
            raise ValueError("User account no longer exists")
        order = cancel_order_service(db, user, order_id, actor="mcp")
        return {"id": order.id, "status": order.status}


mcp_http_app = mcp.streamable_http_app()
