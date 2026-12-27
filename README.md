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

The seeder imports in 300-row PostgreSQL/SQLite upsert batches, prints progress after each batch, and can be rerun safely. Standard `postgresql://` and legacy `postgres://` `DATABASE_URL` values use the installed psycopg 3 driver; query options such as `?sslmode=require` are preserved for remote Postgres.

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
- Cart additions, quantity changes, preview, and placement enforce the saved dietary profile, Jain flag, allergen tags, budget, restaurant schedule, and item availability in shared service code. Restaurants use their seeded `is_open` flag and `open_hours` in India Standard Time. The search APIs can filter approximate ETA using prep time plus distance-based travel when latitude/longitude are provided; address geocoding and live traffic are not implemented.
- `POST /api/eval/token` creates a fresh isolated user for an evaluation profile and returns a bearer token accepted by REST and MCP. Diet, allergens, city, and budget are stored on that user's profile.
- `POST /api/assistant/chat/stream` exposes the assistant response as SSE (`status`, `token`, and `done` events). The dashboard keeps bounded turn context for simple edits such as “make it two” and a less-spicy swap. Recommendations are checked against live MCP search/menu tools; cart edits, previews, and checkout call the same authenticated MCP tools exposed to external clients. The UI never interprets free-text replies as checkout confirmation.
- Order history persists `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`; the authenticated simulator advances only through those transitions. Cancellation is only allowed from `PLACED` or `ACCEPTED`.
- The MCP Streamable HTTP endpoint at `/mcp` exposes exactly `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`, each with a generated input and output schema. Supply an access JWT in `Authorization: Bearer …`; tool arguments never accept a user ID. Discovery tools support dietary/allergen, price, rating, spice, and coordinate-based ETA filters.
- This demo does not collect card data, process payments, geocode addresses, or use live traffic data.

More detail: [architecture](ARCHITECTURE.md), [API documentation](API_DOCUMENTATION.md).

### Test access and feature status

There are no shared default test usernames or passwords. Use the registration page for a persistent test login, or mint an isolated profile token for API/MCP checks. From PowerShell, run this against the local API (replace the URL for a deployment):

```powershell
$testProfile = Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/eval/token `
  -ContentType application/json `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$testProfile.token | Set-Clipboard
```

The token is a bearer credential; avoid printing or sharing it. `/api/eval/token` creates a fresh isolated user and returns `{"token":"..."}`. Root `.env.example` lists supported variables; copy it to `backend/.env` and set a unique production `JWT_SECRET`.

| Feature | Status |
|---|---|
| Authenticated REST and MCP ordering | Implemented; guarded by backend tests |
| Streamed Genie replies and visible MCP tool trace | Implemented in the dashboard |
| Profile-aware recommendations and deterministic diet/allergen/budget checks | Implemented |
| Preview, explicit confirmation, and >₹2,000 re-confirmation | Implemented |
| Payment processing, geocoding, live traffic ETA | Not implemented |
| Hosted AI phrasing | Optional; disabled in the reported evaluator run |

### MCP Inspector and Claude Desktop

1. Start the API and create an isolated evaluation token. The token is a bearer credential; keep it local and do not paste it into a public issue or shared transcript.

   ```powershell
   $token = (Invoke-RestMethod -Method Post `
     -Uri http://localhost:8000/api/eval/token `
     -ContentType application/json `
     -Body '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":3000}').token
   ```

2. Launch the official Inspector with `npx @modelcontextprotocol/inspector`. In its connection form choose **Streamable HTTP**, enter `http://localhost:8000/mcp`, and add `Authorization: Bearer <token>` as a request header. Connect and use **Tools** to list or call the eight Twiggy tools. The Inspector supports custom headers for remote HTTP connections; see the [official Inspector guide](https://modelcontextprotocol.io/docs/tools/inspector).
3. For Claude Desktop versions that only support local stdio servers, use the `mcp-remote` bridge. In `%APPDATA%\Claude\claude_desktop_config.json`, add the server entry below, replacing the token locally. The environment-variable form avoids putting the bearer token directly in process arguments on Windows:

   ```json
   {
     "mcpServers": {
       "twiggy-genie": {
         "command": "npx",
         "args": [
           "-y",
           "mcp-remote",
           "http://localhost:8000/mcp",
           "--header",
           "Authorization:${TWIGGY_AUTH_HEADER}",
           "--no-oauth"
         ],
         "env": {
           "TWIGGY_AUTH_HEADER": "Bearer <token>"
         }
       }
     }
   }
   ```

   Restart Claude Desktop after saving the config. For an internet-facing deployment, use HTTPS and a short-lived, customer-specific JWT. `mcp-remote` details: [project README](https://github.com/punkpeye/mcp-remote).

## Verification

```powershell
cd backend
PYTHONPATH=. .venv\Scripts\python.exe -m pytest -v
python -m app.evaluate_intents --limit 40
python -m alembic check

cd ..\frontend
npm run lint
npm run build
```

The evaluator uses an in-memory copy of the bundled dataset and real `/mcp` calls for restaurant/menu discovery, cart actions, and previews. It deliberately does not call `place_order`: the supplied intents do not provide explicit post-preview confirmation. Hosted AI is disabled, so the measured hosted model cost is zero.

## Round 2 evaluation

The full evaluator was run against all 40 supplied intents on the local in-memory TestClient. A case counts as successful only when every applicable response, constraint, MCP discovery, and (where ordering is requested) cart/preview check passes.

| Metric | Measured result |
|---|---:|
| Cases successful | 40 / 40 (100%) |
| Constraint checks passed | 116 / 116 |
| Checked constraint violations | 0 |
| Average MCP tool calls per case | 2.20 |
| Mean end-to-end latency | 325.13 ms |
| Estimated hosted model/API cost | $0.00 |
| Hosted provider enabled | No |

Latency is one local run, includes an in-memory database plus chat and MCP TestClient calls, and is not a production latency estimate. The evaluator does not measure hosted-model planning or place orders. The 15 adversarial traps are covered by pytest separately.

### AI usage log

| Run date | Provider | Intents | Hosted model calls | Estimated hosted cost | Notes |
|---|---|---:|---:|---:|---|
| 2026-12-27 | Disabled | 40 | 0 | $0.00 | Deterministic local chat fallback; MCP commerce tools exercised by the evaluator |

This is the reproducible evaluator's usage record, not a production usage ledger. The application does not currently persist per-user/provider token-usage telemetry.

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

- These are one-run local measurements, not production latency or hosted-model planning benchmarks.
- High-value order reconfirmation and SSE fallback/provider paths have dedicated API/MCP tests; the 116 evaluator checks cover the configured chat constraints and MCP-backed commerce flow.
