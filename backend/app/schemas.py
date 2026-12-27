from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationInfo, field_validator


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    delivery_address: str | None = Field(default=None, min_length=5, max_length=300)
    city: str | None = Field(default=None, min_length=1, max_length=80)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    allergens: list[str] = Field(default_factory=list, max_length=20)
    budget: float | None = Field(default=None, gt=0, le=100000)

    @field_validator("delivery_address", "city")
    @classmethod
    def trim_optional_profile_text(
        cls,
        value: str | None,
        info: ValidationInfo,
    ) -> str | None:
        normalized = value.strip() if value is not None else None
        if normalized == "":
            raise ValueError("This field cannot be blank")
        if (
            info.field_name == "delivery_address"
            and normalized is not None
            and len(normalized) < 5
        ):
            raise ValueError("Delivery address must contain at least 5 non-space characters")
        return normalized


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr

    model_config = ConfigDict(from_attributes=True)


class ProfileOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    delivery_address: str | None = None
    city: str | None
    diet: str | None
    budget: float | None = None
    allergens: list[str]


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    delivery_address: str | None = Field(default=None, min_length=5, max_length=300)
    city: str | None = Field(default=None, min_length=1, max_length=80)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    budget: float | None = Field(default=None, gt=0, le=100000)
    allergens: list[str] | None = Field(default=None, max_length=20)

    @field_validator("delivery_address", "city")
    @classmethod
    def trim_optional_profile_text(
        cls,
        value: str | None,
        info: ValidationInfo,
    ) -> str | None:
        normalized = value.strip() if value is not None else None
        if normalized == "":
            raise ValueError("This field cannot be blank")
        if (
            info.field_name == "delivery_address"
            and normalized is not None
            and len(normalized) < 5
        ):
            raise ValueError("Delivery address must contain at least 5 non-space characters")
        return normalized


class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class MenuItemOut(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    city: str
    cuisine: str
    restaurant_rating: float
    name: str
    description: str
    category: str
    price: float
    image_url: str
    dietary_tags: list[str]
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    rating: float
    available: bool


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class CartAddRequest(BaseModel):
    menu_item_id: str = Field(min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=20)


class CartUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=20)


class CartLineOut(BaseModel):
    menu_item_id: str
    restaurant_id: str
    restaurant_name: str
    name: str
    price: float
    quantity: int
    line_total: float
    image_url: str


class CartOut(BaseModel):
    items: list[CartLineOut]
    subtotal: float


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    delivery_address: str
    subtotal: float
    requires_reconfirmation: bool
    items: list[CartLineOut]


class OrderPreviewRequest(BaseModel):
    delivery_address: str = Field(min_length=5, max_length=300)

    @field_validator("delivery_address")
    @classmethod
    def trim_delivery_address(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 5:
            raise ValueError("Delivery address must contain at least 5 non-space characters")
        return normalized


class OrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=36, max_length=36)
    secondary_confirmation_token: str | None = Field(default=None, min_length=32, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str = Field(min_length=1, max_length=80)
    budget: float = Field(gt=0, le=100000)

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        city = value.strip()
        if not city:
            raise ValueError("City cannot be blank")
        return city

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values: list[str]) -> list[str]:
        normalized = sorted({
            item.strip().lower().replace(" ", "_")
            for item in values
            if item.strip()
        })
        if any(len(item) > 50 for item in normalized):
            raise ValueError("Allergen names may not exceed 50 characters")
        return normalized


class OrderItemOut(BaseModel):
    item_name: str
    unit_price: float
    quantity: int


class OrderStatusHistoryOut(BaseModel):
    status: str
    note: str
    actor: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderOut(BaseModel):
    id: int
    status: str
    total: float
    delivery_address: str
    created_at: datetime
    items: list[OrderItemOut]
    status_history: list[OrderStatusHistoryOut] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class MCPRestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool


class MCPMenuItemOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    price: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    rating: float


class MCPOrderItemOut(BaseModel):
    name: str
    quantity: int
    unit_price: float


class MCPOrderHistoryOut(BaseModel):
    status: str
    note: str
    actor: str | None = None
    created_at: datetime


class MCPOrderOut(BaseModel):
    id: int
    status: str
    total: float
    delivery_address: str
    created_at: datetime
    items: list[MCPOrderItemOut]
    status_history: list[MCPOrderHistoryOut]


class MCPOrderStatusOut(BaseModel):
    id: int
    status: str


class MCPPreviewResult(BaseModel):
    confirmation_id: str
    expires_at: datetime
    delivery_address: str | None = None
    subtotal: float | None = None
    requires_reconfirmation: bool | None = None
    secondary_confirmation_token: str | None = None
    items: list[CartLineOut] = Field(default_factory=list)


class MCPReconfirmationOut(BaseModel):
    confirmation_id: str
    secondary_confirmation_token: str
    expires_at: datetime


class CustomerProfile(BaseModel):
    diet: str | None = Field(default=None, max_length=30)
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str | None = Field(default=None, max_length=80)
    restaurant_id: str | None = Field(default=None, max_length=20)
    budget: float | None = Field(default=None, gt=0, le=100000)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)
    suggested_item_ids: list[Annotated[str, Field(min_length=1, max_length=20)]] = Field(
        default_factory=list,
        max_length=3,
    )


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    profile: CustomerProfile | None = None
    conversation: list[ConversationTurn] = Field(default_factory=list, max_length=12)


class ChatResponse(BaseModel):
    reply: str
    suggested_item_ids: list[str] = []
    suggestions: list[MenuItemOut] = []
    suggested_quantity: int = 1
    replace_menu_item_id: str | None = None
