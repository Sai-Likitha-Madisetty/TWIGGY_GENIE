import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    CartItem,
    MenuItem,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    User,
    utcnow,
)

CONFIRMATION_TTL = timedelta(minutes=10)
HIGH_VALUE_ORDER_THRESHOLD = 2000.0
ORDER_STEPS = ("received", "confirmed", "preparing", "out_for_delivery", "delivered")
ALLOWED_TRANSITIONS = {
    "received": {"confirmed", "cancelled"},
    "confirmed": {"preparing", "cancelled"},
    "preparing": {"out_for_delivery"},
    "out_for_delivery": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def cart_payload(db: Session, user_id: int) -> dict:
    rows = db.scalars(
        select(CartItem)
        .options(joinedload(CartItem.menu_item).joinedload(MenuItem.restaurant))
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.id)
    ).all()
    items = [
        {
            "menu_item_id": row.menu_item_id,
            "restaurant_id": row.menu_item.restaurant_id,
            "restaurant_name": row.menu_item.restaurant.name,
            "name": row.menu_item.name,
            "price": row.menu_item.price,
            "quantity": row.quantity,
            "line_total": round(row.menu_item.price * row.quantity, 2),
            "image_url": row.menu_item.image_url,
        }
        for row in rows
    ]
    return {"items": items, "subtotal": round(sum(item["line_total"] for item in items), 2)}


def _cart_rows(db: Session, user_id: int) -> list[CartItem]:
    return list(
        db.scalars(
            select(CartItem)
            .options(joinedload(CartItem.menu_item).joinedload(MenuItem.restaurant))
            .where(CartItem.user_id == user_id)
            .order_by(CartItem.id)
            .with_for_update()
        )
    )


def add_cart_item(db: Session, user: User, menu_item_id: str, quantity: int) -> dict:
    item = db.get(MenuItem, menu_item_id)
    if item is None or not item.available or not item.restaurant.is_open:
        raise HTTPException(status_code=404, detail="That menu item is unavailable")
    other_restaurant = db.scalar(
        select(CartItem)
        .join(CartItem.menu_item)
        .where(CartItem.user_id == user.id, MenuItem.restaurant_id != item.restaurant_id)
    )
    if other_restaurant:
        raise HTTPException(status_code=409, detail="Please place one restaurant order at a time")
    row = db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id, CartItem.menu_item_id == menu_item_id
        )
    )
    if row:
        if row.quantity + quantity > 20:
            raise HTTPException(status_code=422, detail="Cart quantity cannot exceed 20 per item")
        row.quantity += quantity
    else:
        row = CartItem(user_id=user.id, menu_item_id=menu_item_id, quantity=quantity)
        db.add(row)
    db.commit()
    return cart_payload(db, user.id)


def cart_fingerprint(user_id: int, rows: list[CartItem], delivery_address: str) -> str:
    canonical = {
        "user_id": user_id,
        "delivery_address": delivery_address,
        "items": [
            {
                "dish_id": row.menu_item_id,
                "restaurant_id": row.menu_item.restaurant_id,
                "quantity": row.quantity,
                "unit_price": f"{row.menu_item.price:.2f}",
            }
            for row in sorted(rows, key=lambda item: item.menu_item_id)
        ],
    }
    return hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _assert_orderable(rows: list[CartItem]) -> None:
    if not rows:
        raise HTTPException(status_code=400, detail="Your cart is empty")
    unavailable = [
        row.menu_item.name
        for row in rows
        if not row.menu_item.available or not row.menu_item.restaurant.is_open
    ]
    if unavailable:
        raise HTTPException(status_code=409, detail=f"Unavailable items: {', '.join(unavailable)}")
    if len({row.menu_item.restaurant_id for row in rows}) != 1:
        raise HTTPException(status_code=409, detail="An order can contain items from one restaurant only")


def preview_order(db: Session, user: User, delivery_address: str) -> dict:
    address = delivery_address.strip()
    rows = _cart_rows(db, user.id)
    _assert_orderable(rows)
    cart = cart_payload(db, user.id)
    now = utcnow()
    confirmation = OrderConfirmation(
        id=str(uuid.uuid4()),
        user_id=user.id,
        cart_hash=cart_fingerprint(user.id, rows, address),
        delivery_address=address,
        subtotal=cart["subtotal"],
        requires_reconfirmation=cart["subtotal"] > HIGH_VALUE_ORDER_THRESHOLD,
        created_at=now,
        expires_at=now + CONFIRMATION_TTL,
    )
    db.add(confirmation)
    db.commit()
    return {
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at,
        "delivery_address": address,
        "subtotal": cart["subtotal"],
        "requires_reconfirmation": confirmation.requires_reconfirmation,
        "items": cart["items"],
    }


def _valid_confirmation(
    db: Session,
    user: User,
    confirmation_id: str,
) -> tuple[OrderConfirmation, list[CartItem]]:
    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation_id,
            OrderConfirmation.user_id == user.id,
        )
        .with_for_update()
    )
    if confirmation is None:
        raise HTTPException(status_code=404, detail="Order confirmation not found")
    if confirmation.consumed_at is not None:
        raise HTTPException(status_code=409, detail="Order confirmation has already been used")
    expiry = confirmation.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Order confirmation has expired")

    rows = _cart_rows(db, user.id)
    _assert_orderable(rows)
    if cart_fingerprint(user.id, rows, confirmation.delivery_address) != confirmation.cart_hash:
        raise HTTPException(status_code=409, detail="Your cart changed; preview the order again")
    return confirmation, rows


def reconfirm_order(db: Session, user: User, confirmation_id: str) -> dict:
    confirmation, rows = _valid_confirmation(db, user, confirmation_id)
    total = round(sum(row.quantity * row.menu_item.price for row in rows), 2)
    if not confirmation.requires_reconfirmation or total <= HIGH_VALUE_ORDER_THRESHOLD:
        raise HTTPException(status_code=409, detail="This order does not require a second confirmation")
    if confirmation.reconfirmed_at is not None:
        raise HTTPException(status_code=409, detail="This order has already been re-confirmed")

    token = secrets.token_urlsafe(32)
    confirmation.reconfirmation_token_hash = hashlib.sha256(token.encode()).hexdigest()
    confirmation.reconfirmed_at = utcnow()
    db.commit()
    return {
        "confirmation_id": confirmation.id,
        "secondary_confirmation_token": token,
        "expires_at": confirmation.expires_at,
    }


def place_order_from_confirmation(
    db: Session,
    user: User,
    confirmation_id: str,
    actor: str = "customer",
    secondary_confirmation_token: str | None = None,
) -> Order:
    confirmation, rows = _valid_confirmation(db, user, confirmation_id)

    total = round(sum(row.quantity * row.menu_item.price for row in rows), 2)
    if total > HIGH_VALUE_ORDER_THRESHOLD:
        token_hash = (
            hashlib.sha256(secondary_confirmation_token.encode()).hexdigest()
            if secondary_confirmation_token
            else ""
        )
        if (
            not confirmation.requires_reconfirmation
            or confirmation.reconfirmed_at is None
            or confirmation.reconfirmation_consumed_at is not None
            or not confirmation.reconfirmation_token_hash
            or not hmac.compare_digest(token_hash, confirmation.reconfirmation_token_hash)
        ):
            raise HTTPException(
                status_code=409,
                detail="Orders over ₹2,000 require a separate, valid reconfirmation",
            )
        confirmation.reconfirmation_consumed_at = utcnow()
    elif secondary_confirmation_token:
        raise HTTPException(status_code=422, detail="Reconfirmation is not needed for this order")

    order = Order(
        user_id=user.id,
        status="received",
        total=total,
        delivery_address=confirmation.delivery_address,
        confirmation_id=confirmation.id,
    )
    order.items = [
        OrderItem(
            menu_item_id=row.menu_item.id,
            item_name=row.menu_item.name,
            unit_price=row.menu_item.price,
            quantity=row.quantity,
        )
        for row in rows
    ]
    order.status_history = [
        OrderStatusHistory(status="received", note="Order placed", actor=actor)
    ]
    confirmation.consumed_at = utcnow()
    db.add(order)
    for row in rows:
        db.delete(row)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Order confirmation has already been used") from error
    db.refresh(order)
    return order


def get_owned_order(db: Session, user_id: int, order_id: int) -> Order:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.status_history))
        .where(Order.id == order_id, Order.user_id == user_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def transition_order(
    db: Session,
    user: User,
    order_id: int,
    new_status: str,
    *,
    actor: str,
    note: str = "",
) -> Order:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.status_history))
        .where(Order.id == order_id, Order.user_id == user.id)
        .with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if new_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot move an order from {order.status} to {new_status}",
        )
    order.status = new_status
    order.status_history.append(
        OrderStatusHistory(status=new_status, note=note[:300], actor=actor[:30])
    )
    db.commit()
    db.refresh(order)
    return order


def advance_order(db: Session, user: User, order_id: int) -> Order:
    order = get_owned_order(db, user.id, order_id)
    try:
        next_status = ORDER_STEPS[ORDER_STEPS.index(order.status) + 1]
    except (ValueError, IndexError):
        raise HTTPException(status_code=409, detail=f"Order is already {order.status}")
    return transition_order(
        db, user, order_id, next_status, actor="simulator", note="Status advanced by local simulator"
    )


def cancel_order(db: Session, user: User, order_id: int, actor: str = "customer") -> Order:
    return transition_order(
        db, user, order_id, "cancelled", actor=actor, note="Cancelled by customer"
    )


def order_query(user_id: int):
    return (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.status_history))
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
    )
