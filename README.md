# Twiggy Genie

Twiggy Genie is a local-first restaurant discovery and ordering demo: a responsive Next.js storefront, FastAPI service, SQLAlchemy persistence, an optional OpenAI-compatible assistant, and an authenticated MCP Streamable HTTP endpoint.

## Run locally

Requirements: Node.js 20+, Python 3.11+, and optionally PostgreSQL 15+ or Docker Compose.

1. Copy the root `.env.example` to `backend/.env`. Replace `JWT_SECRET` with a long random secret before sharing or deploying. AI is optional; set `OPENAI_API_KEY` and `OPENAI_MODEL` to enable hosted phrasing.
2. Start the API and import the included official dataset:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python -m alembic upgrade head
   python -m app.seed
   uvicorn app.main:app --reload
   ```

3. In another terminal, start the storefront:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

Open <http://localhost:3000>. API/OpenAPI docs are at <http://localhost:8000/docs>; the MCP endpoint is <http://localhost:8000/mcp>.

By default the API uses `sqlite:///./twiggy.db` relative to the backend working directory. To use PostgreSQL, set `DATABASE_URL` in `backend/.env`. `docker compose up -d db` starts the configured local PostgreSQL service.

## Dataset

The supplied `dataset/twiggy_genie_v1` package contains 120 restaurants, 3,000 dishes and 40 intent cases. Importing preserves official restaurant (`R…`) and dish (`D…`) IDs. Seed/import is repeatable:

```powershell
cd backend
python -m app.import_dataset --file ..\dataset\twiggy_genie_v1
```

If the official dataset is not present, `python -m app.seed` provides a compact demo fallback.

## Checkout, auth and MCP

- Passwords use Argon2; API and MCP requests use signed bearer JWTs. Cart, profile and order data are scoped to the authenticated user.
- The browser and MCP both use a server-issued preview and explicit placement confirmation. A preview binds an expiring, single-use confirmation ID to the caller, delivery address, current cart, and server-side item prices. Orders above ₹2,000 require a separately issued, one-use reconfirmation token bound to the same user and unchanged cart. REST clients call `POST /api/orders/preview/{confirmation_id}/reconfirm`; MCP clients call `preview_order` again with `reconfirm: true`. Placement rejects a changed cart, expired/replayed confirmation, or a token belonging to another user.
- `POST /api/eval/token` creates a fresh isolated user for an evaluation profile and returns a bearer token accepted by REST and MCP. Diet, allergens, city, and budget are stored on that user's profile.
- `POST /api/assistant/chat/stream` exposes the assistant response as SSE (`status`, `token`, and `done` events). With a configured model provider, the server uses its streaming API and validates the complete response against the deterministic guardrails before emitting text; without a key, it streams the deterministic fallback. The dashboard renders the SSE response while its real MCP calls remain in the collapsible trace.
- Order history records each accepted lifecycle transition. The authenticated order simulator advances local demo orders; cancellation is only allowed before preparation.
- The MCP Streamable HTTP endpoint at `/mcp` exposes exactly `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`. Supply an access JWT in `Authorization: Bearer …`; tool arguments never accept a user ID.
- This demo does not collect card data, process payments, geocode addresses, or use live traffic data.

More detail: [architecture](ARCHITECTURE.md), [API documentation](API_DOCUMENTATION.md).

## Verification

```powershell
cd backend
python -m pytest
python -m app.evaluate_intents --limit 40
python -m alembic check

cd ..\frontend
npm run lint
npm run build
```

The intent evaluator runs the supplied cases against an in-memory copy of the bundled dataset; it does not call a hosted AI service.

## Round 2 evaluation (measured 2026-12-25)

The full official offline evaluator was run against all 40 supplied intents. A case is counted successful when all deterministic checks configured for that intent pass.

| Metric | Measured result |
|---|---:|
| Cases successful | 40 / 40 (100%) |
| Constraint checks passed | 64 / 64 |
| Checked constraint violations | 0 |
| Average MCP tool calls per case | 0.00 |
| Average REST chat requests per case | 1.00 |
| Mean `/api/assistant/chat` latency | 18.78 ms |
| Evaluation wall time | 3.51 s |
| Estimated hosted model/API cost | $0.00 |
| Backend tests | 21 passed |

Latency is a single local in-memory TestClient run and is not a production latency estimate. The evaluator disables the hosted model provider; its cost is zero because no paid model calls were made. It evaluates chat recommendations and constraints, not real MCP tool-call planning or checkout.

The landing page downloads no image at runtime. Existing editorial JPEGs are bundled from Unsplash: [biryani](https://images.unsplash.com/photo-1589302168068-964664d93dc0), [North Indian](https://images.unsplash.com/photo-1603894584373-5ac82b2ae398), [South Indian](https://images.unsplash.com/photo-1668236543090-82eba5ee5976), [seafood](https://images.unsplash.com/photo-1559737558-2f5a35f4523b), [healthy](https://images.unsplash.com/photo-1512621776951-a57141f2eefd), [desserts](https://images.unsplash.com/photo-1551024506-0bccd828d307), [street food](https://images.unsplash.com/photo-1601050690597-df0568f70950), and the [hero bowl](https://images.unsplash.com/photo-1546069901-ba9599a7e63c). Dish cards use a deterministic name-keyed image resolver and locally bundled photos under `frontend/public/images/dishes/`.

Dish-specific Wikimedia Commons assets and attribution:

- [Chilli Paneer](https://commons.wikimedia.org/wiki/File:Paneer_Chilli,_Bengaluru_(2026)_02.jpg) — Gpkp, CC BY-SA 4.0.
- [Vegetable Fried Rice](https://commons.wikimedia.org/wiki/File:Vegetable_fried_rice_with_green_peas_and_carrots.jpg) — Gkm563, CC0.
- [Fruit Custard](https://commons.wikimedia.org/wiki/File:Fruit_Custard_2.jpg) — Aliva Sahoo, CC BY-SA 4.0.
- [Khichdi](https://commons.wikimedia.org/wiki/File:Dall_Khichdi.jpg) — Rpande, CC BY-SA 4.0.
- [Butter Chicken](https://commons.wikimedia.org/wiki/File:Chicken_makhani.jpg) — stu_spivack, CC BY-SA 2.0.
- [Chole Bhature](https://commons.wikimedia.org/wiki/File:Chole_bhature_delhi.jpg) — Krishnav25, CC0.
- [Aloo Paratha](https://commons.wikimedia.org/wiki/File:Aloo_Paratha_North_Indian.jpg) — Onef9day (author assumed by Commons), CC BY-SA 3.0.
- [Fish Fry](https://commons.wikimedia.org/wiki/File:Silver_Fish_Fry(Boljenjer_fish_fry).jpg) — Yakshitha, CC BY-SA 4.0.
- [Crab Masala](https://commons.wikimedia.org/wiki/File:Crab_Masala_Curry.jpg) — Sunshinegal10, CC BY-SA 4.0.
- [Idli Sambar](https://commons.wikimedia.org/wiki/File:Idli_Sambar.JPG) — Soumya dey, CC BY-SA 3.0.
- [Kathi Rolls](https://commons.wikimedia.org/wiki/File:Kolkata_Rolls.jpg) — Satyajit Dhawale, CC BY-SA 4.0.
- [Samosas](https://commons.wikimedia.org/wiki/File:Samosas,_snack_food_at_Wikipedia%27s_16th_Birthday_celebration_in_Chittagong_(01).jpg) — Moheen Reeyad, CC BY-SA 4.0.
- [Bhel Puri](https://commons.wikimedia.org/wiki/File:Behael_Puri_(6105489342).jpg) — Barry Pousman, CC BY 2.0.

### Evaluation scope

- The offline evaluator makes no MCP calls, so its metrics should not be read as MCP tool success or model-agent performance.
- High-value order reconfirmation and SSE fallback/provider paths have dedicated API/MCP tests; the 64 evaluator checks remain focused on their configured chat constraints.
