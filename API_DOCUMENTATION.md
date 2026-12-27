# API documentation

The REST API defaults to `http://localhost:8000`; interactive OpenAPI is available at `/docs`. JSON endpoints use bearer authentication where noted. OAuth form clients can use `/api/auth/token`.

## Authentication and profile

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| `POST` | `/api/auth/register` | No | Create an account and return an access token and user |
| `POST` | `/api/auth/login` | No | Sign in with JSON email/password |
| `POST` | `/api/auth/token` | No | OAuth2 password-form token endpoint (`username`, `password`) |
| `GET` | `/api/auth/me` | Yes | Get the authenticated user |
| `GET` | `/api/profile` | Yes | Read city, diet and allergen preferences |
| `PATCH` | `/api/profile` | Yes | Partially update name, address, city, diet, budget, or allergen list |
| `POST` | `/api/eval/token` | No | Create an isolated user from diet/allergens/city/budget; return `{"token":"..."}` |

## Discovery and assistant

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| `GET` | `/api/restaurants` | No | Filter by city/cuisine/query/open status |
| `GET` | `/api/restaurants/{restaurant_id}` | No | Restaurant details |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | No | Available restaurant dishes |
| `GET` | `/api/menu` | No | Search/filter dishes; supports city, restaurant, diet, Jain, allergen exclusions, price, prep time, spice, rating, coordinate-based ETA and pagination |
| `GET` | `/api/menu/categories` | No | Available menu categories |
| `POST` | `/api/assistant/chat` | Yes | Return a guarded answer and deterministic menu suggestions; optional bounded `conversation` turns support edits |
| `GET` | `/api/eval` | No | Report imported restaurant/dish totals and bundled intent-case count |

## Cart and orders

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| `GET` | `/api/cart` | Yes | Read the authenticated user’s cart |
| `POST` | `/api/cart/items` | Yes | Add `{ "menu_item_id": "D0001", "quantity": 1 }` |
| `PUT` / `PATCH` | `/api/cart/items/{menu_item_id}` | Yes | Set quantity (`0` removes the line); dietary, allergen and budget limits are rechecked |
| `DELETE` | `/api/cart/items/{menu_item_id}` | Yes | Remove a line |
| `POST` | `/api/orders/preview` | Yes | Accept `{ "delivery_address": "..." }`; return exact cart lines, subtotal, expiry and `confirmation_id` |
| `POST` | `/api/orders` | Yes | Accept `{ "confirmation_id": "..." }`; place the order only if the preview remains valid and unused |
| `GET` | `/api/orders` | Yes | List own orders with line items and persisted status history |
| `GET` | `/api/orders/{order_id}` | Yes | Read one owned order; another user receives `404` |
| `POST` | `/api/orders/{order_id}/cancel` | Yes | Cancel only while `PLACED` or `ACCEPTED` |
| `POST` | `/api/orders/{order_id}/simulate` | Yes | Advance one step in the local demo lifecycle |

### Checkout example

```http
POST /api/orders/preview
Authorization: Bearer <access-token>
Content-Type: application/json

{"delivery_address":"20 Garden Lane, Bengaluru"}
```

Review the returned subtotal and items with the customer, then submit its confirmation ID:

```http
POST /api/orders
Authorization: Bearer <access-token>
Content-Type: application/json

{"confirmation_id":"<confirmation-id-from-preview>"}
```

Confirmation IDs expire after 10 minutes, are customer-specific and single-use, and are invalidated by changes to the cart, address binding, current item/orderability state, or saved profile constraints. A saved budget is a hard subtotal limit; totals over ₹2,000 additionally require a separately issued one-use server token. Common failures use `401` for missing/invalid authentication, `404` for inaccessible resources, `409` for stale/replayed confirmations or invalid lifecycle transitions, and `410` for expired confirmations.

The order simulator persists `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`; customer cancellation is allowed only from `PLACED` or `ACCEPTED`.

REST restaurant and dish responses use summaries derived from structured cuisine, category, spice and preparation fields. Source free-text descriptions are not returned, to prevent untrusted description content from reaching customers or assistant context.

## MCP Streamable HTTP

Endpoint: `http://localhost:8000/mcp` (configurable with `MCP_RESOURCE_URL`). Authenticate with the same access JWT:

```http
Authorization: Bearer <access-token>
Accept: application/json, text/event-stream
```

Exactly eight tools are exposed:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Discover restaurants |
| `get_menu` | Read a restaurant’s available, profile-compatible menu |
| `add_to_cart` | Add a menu item to the caller’s cart |
| `view_cart` | View caller’s cart |
| `preview_order` | Issue a short-lived, exact-cart-bound confirmation |
| `place_order` | Place an order from that confirmation |
| `track_order` | Read caller’s order and status history |
| `cancel_order` | Cancel an eligible caller-owned order |

Tool arguments do not include a user ID. Ownership is derived from the verified JWT. All eight tools publish typed input and output schemas. Discovery filters include diet, allergens, price, restaurant rating, minimum spice and (when coordinates are supplied) approximate prep-plus-travel ETA. Source descriptions are omitted from MCP output and assistant context. `place_order` requires a prior preview and never performs a one-call unreviewed checkout.

## Live smoke check

After deploying the API and frontend, run from `backend/`:

```powershell
python -m app.smoke_check --base-url https://<api-host> --web-url https://<web-host>
```

The script checks API health, dataset counts, token/profile auth, unauthenticated MCP rejection, the exact typed eight-tool set, MCP search/menu responses, frontend HTML, and its CSS asset.

## Response conventions

Menu and order IDs preserve the bundled source dataset identifiers (`R…` and `D…`). Monetary values and quantities are computed from server-side records. This demo records orders but does not collect payment details or claim payment processing.
