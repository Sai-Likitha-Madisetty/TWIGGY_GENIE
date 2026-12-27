# Twiggy Genie architecture

## Components

- **Next.js App Router (`frontend/`)** serves the preserved storefront and focused pages for account access, profile preferences, restaurant discovery, Genie chat, order tracking, and MCP usage.
- **FastAPI (`backend/app/main.py`)** owns authentication, discovery, assistant responses, cart mutation, order previews, checkout, and order history.
- **SQLAlchemy + Alembic** persist users, the imported official restaurant/menu data, carts, confirmations, orders, line-item snapshots, and status history. SQLite is the local fallback; `DATABASE_URL` can point at PostgreSQL.
- **FastMCP** is mounted under `/mcp` on the API origin and uses the same signed access JWTs as the REST API.
- **Dataset package (`dataset/twiggy_genie_v1/`)** is the source of restaurant/dish identity and the supplied assistant-evaluation cases.

## Request and data flow

1. The browser registers or signs in through REST and stores the returned bearer JWT for subsequent API calls.
2. Restaurant/menu queries return only available dishes from currently open restaurants. Discovery filters cover city, cuisine, diet, Jain status, allergens, price, rating, spice, prep time, and approximate ETA when coordinates are supplied. Source restaurant/menu descriptions are not returned publicly; REST display summaries are derived from structured fields, and MCP/recommendation context excludes free text.
3. Cart and order operations use shared service functions from both REST and MCP. Saved diet, allergen, Jain, budget, schedule, availability, ownership, and confirmation checks run in that service layer. Prices are looked up server-side; the browser never supplies a trusted total.
4. Checkout is a two-step process. `POST /api/orders/preview` stores a 10-minute confirmation containing the exact cart fingerprint, address, and subtotal. `POST /api/orders` accepts only that confirmation ID. The service rechecks user ownership, expiry, replay state, current availability, prices, and cart contents before atomically consuming the confirmation, snapshotting the order, writing initial history, and clearing the cart.
5. Order lifecycle updates persist an event per accepted transition: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`. The local simulator advances only along those transitions; cancellation is limited to `PLACED` and `ACCEPTED`.
6. MCP uses the same commerce services and database models, with user identity derived from the verified JWT. It offers exactly eight tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.

## Data model

- `User` owns profile preferences, cart rows, orders, and confirmations.
- `Restaurant` has many `MenuItem` rows; dataset IDs are preserved during imports.
- `CartItem` is uniquely constrained by `(user_id, menu_item_id)` and references a menu row.
- `Order` belongs to one user and stores server-computed total/address. `OrderItem` snapshots names, prices, and quantities so later menu changes do not rewrite history.
- `OrderConfirmation` is a persisted, expiring, single-use record bound to the user, normalized cart hash, address, and subtotal. A high-value order's second confirmation is separately hashed and consumed.
- `OrderStatusHistory` records each accepted lifecycle transition for an order.

## Safety and interaction policy

The confirmation ID lives in server-side code and the database—not in a prompt—because it is an authorization capability. The service can atomically check its owner, expiry, cart fingerprint, current orderability, and replay state before consuming it. An assistant saying “confirmed” is not a substitute for these checks.

Genie follows an ask-vs-act rule: it asks one clarifying question when a required preference or target is ambiguous, presents recommendations and a full current cart preview, and only calls `place_order` after the customer explicitly confirms that preview. Free-text acknowledgements are not treated as checkout authorization.

One real evaluation-check failure and fix (from a focused interaction regression test, not the 40-intent corpus): the phrase “less spicy” initially matched the general `spicy` filter and could return dishes at the same or higher heat. The swap query was changed to require a spice level strictly below the cart item's level; the focused test and 40-intent evaluator then passed.

Live deployment hardening: MCP transport security rejected requests from an unlisted deployment host/origin. The Render host is explicitly allowed, and browser origins are sourced from the comma-separated `FRONTEND_ORIGINS` setting (`Settings.cors_origins`) and passed into `TransportSecuritySettings.allowed_origins` by `mcp_allowed_origins`. The configured-origin behavior is covered by `test_mcp_allowed_origins_include_configured_frontends`.

## Security boundaries and demo limitations

- Passwords are Argon2-hashed. JWT signing requires a long, deployment-specific `JWT_SECRET` in production.
- The MCP verifier checks JWT signature/expiry and confirms the subject still maps to an existing account. It never trusts a user ID supplied as a tool argument.
- The MCP server publishes typed input/output schemas for exactly eight tools. Dataset descriptions and user prompts are treated as untrusted; source descriptions are excluded from public responses and deterministic filtering, and tool calls do not bypass the preview/confirmation boundary.
- The demo does not collect card data, process payments, geocode addresses, or use live traffic data. Delivery estimates are explicitly approximate.
- ETA filtering requires caller-supplied latitude/longitude and estimates prep plus straight-line distance adjusted by a road factor; it does not geocode addresses or claim live routing accuracy.
- Frontend browser storage is used for the demo session token. A production deployment should consider an HttpOnly secure-cookie/BFF design, CSRF protections, rate limiting, structured audit logging, secret rotation, and operational monitoring.

## Local topology

```text
Browser :3000 ── REST/JWT ──> FastAPI :8000 ── SQLAlchemy ──> SQLite/PostgreSQL
MCP client ── Streamable HTTP + user JWT ──> FastAPI /mcp ──┘
```

See [API_DOCUMENTATION.md](API_DOCUMENTATION.md) for endpoint contracts and [README.md](README.md) for setup and validation commands.
