
<h1 align="center">TWIGGY GENIE</h1>

<h3 align="center">
  MCP-Powered AI Restaurant Discovery, Personalized Recommendations & Intelligent Commerce Platform
</h3>

<p align="center">
  <b>Discover restaurants, explore menus, and order through intelligent AI interactions — powered by secure agent-to-commerce integration.</b>
</p>

<p align="center">
  <a href="https://twiggy-genie-navy-one-65.vercel.app">
    <img src="https://img.shields.io/badge/LIVE%20DEMO-Visit%20Application-16A34A?style=for-the-badge" />
  </a>
  <a href="https://twiggy-genie-zqet.onrender.com/docs">
    <img src="https://img.shields.io/badge/API-Swagger%20Docs-009688?style=for-the-badge&logo=fastapi&logoColor=white" />
  </a>
  <a href="https://github.com/Sai-Likitha-Madisetty/TWIGGY_GENIE">
    <img src="https://img.shields.io/badge/GITHUB-Repository-24292F?style=for-the-badge&logo=github&logoColor=white" />
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20Python-009688?style=flat-square&logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/Frontend-Next.js%20%2B%20React-000000?style=flat-square&logo=next.js&logoColor=white" />
  <img src="https://img.shields.io/badge/Database-PostgreSQL%20%2F%20SQLite-4169E1?style=flat-square&logo=postgresql&logoColor=white" />
  <img src="https://img.shields.io/badge/Protocol-MCP%20Streamable%20HTTP-7451C8?style=flat-square" />
  <img src="https://img.shields.io/badge/Deployment-Vercel-000000?style=flat-square&logo=vercel&logoColor=white" />
  <img src="https://img.shields.io/badge/Backend%20Hosting-Render-46E3B7?style=flat-square&logo=render&logoColor=black" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Intent%20Evaluation-40%2F40%20Passed-16A34A?style=flat-square" />
  <img src="https://img.shields.io/badge/Constraint%20Checks-116%2F116%20Passed-16A34A?style=flat-square" />
  <img src="https://img.shields.io/badge/MCP%20Tools-8%20Implemented-7451C8?style=flat-square" />
</p>

---

## Overview

**Twiggy Genie** is an MCP-enabled restaurant discovery and ordering platform built for the **India AI Open Round 2 – AI Engineer (Build)** track.

Unlike conventional restaurant discovery applications, Twiggy Genie connects conversational AI interactions with real commerce operations through an authenticated **Model Context Protocol (MCP)** server.

The platform combines personalized restaurant discovery, dietary and allergen-aware recommendations, interactive cart management, and secure order confirmation with an agent-ready backend architecture.

Its core engineering focus is on **secure AI-tool integration, per-user authorization, server-enforced business guardrails, and transaction integrity** — ensuring that conversational convenience never compromises commerce security.

## Quick Start & Verification

### Run Locally

From the repository root, start the local PostgreSQL service:

```powershell
docker compose up -d db
```

In a second PowerShell window, install and start the backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `JWT_SECRET` in `backend/.env` to a fresh random value, then run:

```powershell
python -m alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

`app.seed` imports the bundled `dataset/twiggy_genie_v1` dataset when available. In another window, start the frontend:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

The app is then available at `http://localhost:3000`; the API docs are at `http://localhost:8000/docs`. The checked-in `.env.example` files are templates, not production credentials. No shared demo login is configured; create an account in the app or issue a fresh isolated evaluation user:

```powershell
$testUser = Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/eval/token `
  -ContentType application/json `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$token = $testUser.token
```

Keep `$token` private. Use it as `Authorization: Bearer <token>` for API and MCP requests. To connect MCP Inspector, run `npx @modelcontextprotocol/inspector`, select **Streamable HTTP**, enter `http://localhost:8000/mcp`, and configure that Authorization header with the token. The server requires authentication and exposes only the eight tools listed below.

### Reproduce Checks

Run these commands from `backend/` (with its virtual environment activated):

```powershell
python -m pytest -v
python -m app.evaluate_intents --limit 40
python -m app.smoke_check --base-url https://twiggy-genie-zqet.onrender.com --web-url https://twiggy-genie-navy-one-65.vercel.app
```

Run frontend checks from `frontend/`:

```powershell
npm run lint
npm run build
```

### Feature Status & AI Usage

- Implemented: account/profile preferences, user-scoped carts and orders, diet/allergen/budget guardrails, MCP ordering tools, streamed Genie responses, and explicit checkout confirmation.
- Conversational preference memory beyond the persisted user profile, live order tracking in chat, voice, Hinglish, payments, geocoding, and live traffic routing are not implemented.
- Evaluation AI usage log: the reported 40-case run used the deterministic local evaluator with the hosted model provider disabled; hosted model calls **0**, estimated hosted-model cost **$0.00**. Latency is local TestClient timing, not a live-service benchmark.

## Tech Stack

### Frontend

<p>
  <img src="https://skillicons.dev/icons?i=nextjs,react,ts,tailwind" height="48" />
</p>

| Technology | Purpose |
|---|---|
| Next.js | Application framework for the restaurant storefront and Genie conversational interface |
| React | Component-driven UI for restaurant discovery, menus, cart management, and checkout |
| TypeScript | Type-safe frontend development and maintainable application logic |
| Tailwind CSS | Responsive layouts, styling, and consistent UI design |

### Backend & API Engineering

<p>
  <img src="https://skillicons.dev/icons?i=python,fastapi" height="48" />
</p>

| Technology | Purpose |
|---|---|
| Python | Core backend application and commerce business logic |
| FastAPI | Asynchronous REST API, authentication, assistant streaming, and MCP integration |
| SQLAlchemy | ORM-based relational persistence and database operations |
| Pydantic | Typed request/response validation and structured API contracts |
| Argon2 | Secure password hashing |
| JWT | Bearer-token authentication and per-user authorization |
| SSE | Streaming Genie responses with status, token, and completion events |

### AI & Agent Integration

<p>
  <img src="https://img.shields.io/badge/Model_Context_Protocol-MCP-7451C8?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Streamable-HTTP-1677C8?style=for-the-badge" />
  <img src="https://img.shields.io/badge/AI-Optional-64748B?style=for-the-badge" />
</p>

| Technology | Purpose |
|---|---|
| Model Context Protocol | Exposes restaurant discovery and commerce operations to external AI clients |
| Streamable HTTP | Transport mechanism for the authenticated MCP server |
| Typed MCP Tools | Eight structured tools with defined input and output schemas |
| OpenAI-compatible API | Optional hosted response phrasing; disabled during the reported evaluation run |

### Database & Persistence

<p>
  <img src="https://skillicons.dev/icons?i=postgres,sqlite" height="48" />
</p>

| Technology | Purpose |
|---|---|
| PostgreSQL | Production relational database |
| SQLite | Lightweight local development fallback |
| SQLAlchemy | User, restaurant, menu, cart, and order persistence |
| Alembic | Database schema migrations |
| Dataset Importer | Batched, repeatable dataset imports and upserts |

### Infrastructure & Deployment

<p>
  <img src="https://skillicons.dev/icons?i=vercel,git,github,docker" height="48" />
  <img src="https://img.shields.io/badge/Render-Backend%20Hosting-46E3B7?style=for-the-badge&logo=render&logoColor=black" height="28" />
</p>

| Technology | Purpose |
|---|---|
| Vercel | Frontend hosting and deployment |
| Render | FastAPI backend and hosted MCP endpoint |
| Git & GitHub | Version control and source code management |
| Docker Compose | Optional local PostgreSQL development environment |
| Alembic | Version-controlled database migrations |

### Testing & Verification

<p>
  <img src="https://img.shields.io/badge/Pytest-Testing-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" />
  <img src="https://img.shields.io/badge/Integration-Tests-16A34A?style=for-the-badge" />
</p>

| Technology | Purpose |
|---|---|
| Pytest | Backend unit and integration testing |
| MCP TestClient | Verification of authenticated MCP tool execution |
| Intent Evaluator | Deterministic evaluation against 40 supplied intent cases |
| Live Smoke Tests | Hosted API, CORS, authentication, and isolation checks |
| npm lint | Frontend code quality verification |
| npm build | Production frontend build validation |

---

## System Architecture

Twiggy Genie follows a layered client-server architecture connecting a Next.js storefront and external MCP clients to a shared FastAPI commerce backend.

The backend separates REST operations, MCP tool execution, authentication, business guardrails, and checkout workflows while maintaining a shared service layer for consistent validation and transaction handling.

### Architecture Overview

```mermaid
flowchart TB

    subgraph CLIENT["CLIENT LAYER"]
        direction LR
        WEB["Customer Browser<br/>Next.js · React · TypeScript"]
        EXT["External MCP Clients<br/>Claude Desktop · Cursor · Inspector"]
    end

    subgraph TRANSPORT["COMMUNICATION LAYER"]
        direction LR
        REST_API["HTTPS REST API<br/>JSON Requests / Responses"]
        SSE["Server-Sent Events<br/>Genie Streaming"]
        MCP_HTTP["MCP Streamable HTTP<br/>Bearer JWT"]
    end

    subgraph APP["APPLICATION LAYER · FASTAPI / RENDER"]
        direction TB
        API["Commerce REST API<br/>Authentication · Profiles · Cart · Orders"]
        ASSISTANT["Genie Assistant<br/>Multi-turn Context · SSE Events"]
        MCP["MCP Server · /mcp<br/>8 Typed Tools · Input / Output Schemas"]
    end

    subgraph SERVICES["SHARED BACKEND SERVICES"]
        direction LR

        AUTH["Authentication &<br/>User Isolation<br/>Argon2 · JWT"]

        DISCOVERY["Restaurant &<br/>Menu Discovery<br/>Diet · Price · ETA"]

        GUARD["Guardrail Engine<br/>Jain · Allergens<br/>Budget · Availability"]

        CART["Cart Service<br/>User-scoped<br/>Cart Management"]

        CHECKOUT["Checkout Service<br/>Order Preview<br/>Confirmation IDs"]

        ORDER["Order Management<br/>Placement · Tracking<br/>Cancellation"]
    end

    subgraph PERSISTENCE["PERSISTENCE LAYER"]
        direction LR
        DB[("PostgreSQL<br/>Production")]
        SQLITE[("SQLite<br/>Local Fallback")]
        MIG["Alembic<br/>Migrations"]
    end

    subgraph OPTIONAL["OPTIONAL AI INTEGRATION"]
        LLM["OpenAI-Compatible API<br/>Response Phrasing<br/>Disabled in Evaluator Run"]
    end

    WEB --> REST_API
    WEB --> SSE
    EXT --> MCP_HTTP

    REST_API --> API
    SSE --> ASSISTANT
    MCP_HTTP --> MCP

    API --> AUTH
    ASSISTANT --> AUTH
    MCP --> AUTH

    API --> DISCOVERY
    ASSISTANT --> DISCOVERY
    MCP --> DISCOVERY

    DISCOVERY --> GUARD
    GUARD --> CART
    CART --> CHECKOUT
    CHECKOUT --> ORDER

    API --> CART
    MCP --> CART
    MCP --> CHECKOUT
    MCP --> ORDER
    ASSISTANT --> MCP

    AUTH --> DB
    DISCOVERY --> DB
    CART --> DB
    CHECKOUT --> DB
    ORDER --> DB

    DB --- MIG
    DB -.-> SQLITE

    ASSISTANT -.-> LLM

    classDef client fill:#EDE9FE,stroke:#7C3AED,color:#312E81
    classDef transport fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    classDef application fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef services fill:#FEF3C7,stroke:#D97706,color:#78350F
    classDef database fill:#E0E7FF,stroke:#4F46E5,color:#312E81
    classDef optional fill:#F3F4F6,stroke:#6B7280,color:#374151

    class WEB,EXT client
    class REST_API,SSE,MCP_HTTP transport
    class API,ASSISTANT,MCP application
    class AUTH,DISCOVERY,GUARD,CART,CHECKOUT,ORDER services
    class DB,SQLITE,MIG database
    class LLM optional
```

### Core Backend Services

| Service | Responsibility |
|---|---|
| Authentication | Password hashing, JWT validation, and user isolation |
| Restaurant Discovery | Restaurant search, menu retrieval, and filtering |
| Guardrail Engine | Dietary, Jain, allergen, budget, and availability enforcement |
| Cart Management | Authenticated user-specific cart operations |
| Checkout Service | Order preview and single-use confirmation management |
| Order Management | Order placement, lifecycle tracking, and cancellation |
| MCP Server | Exposes commerce operations to external AI clients |
| Genie Assistant | Multi-turn conversational interactions and streamed tool traces |

### MCP Tool Architecture

The MCP endpoint exposes exactly eight tools:

| MCP Tool | Operation |
|---|---|
| `search_restaurants` | Restaurant discovery |
| `get_menu` | Menu retrieval |
| `add_to_cart` | Cart modification |
| `view_cart` | Cart inspection |
| `preview_order` | Checkout validation and preview |
| `place_order` | Confirmed order placement |
| `track_order` | Order tracking |
| `cancel_order` | Eligible order cancellation |

### Secure Checkout Workflow

```mermaid
flowchart TD
    A["Customer Cart"] --> B["Order Preview"]
    B --> C["Validate Profile, Budget & Availability"]
    C --> D["Generate Expiring Confirmation ID"]

    D --> E{"Order Total > ₹2,000?"}

    E -->|Yes| F["Separate Re-confirmation"]
    E -->|No| G["Explicit Customer Confirmation"]

    F --> H["Generate One-use Re-confirmation"]
    H --> I["Place Order"]
    G --> I

    I --> J["Verify User, Cart, Address & Prices"]
    J --> K{"Confirmation Valid?"}

    K -->|Yes| L["Create Order"]
    K -->|No| M["Reject Transaction"]
```

---

## Verification & Quality Gates

Twiggy Genie was validated through automated backend tests, deterministic intent evaluation, frontend build checks, and hosted integration checks.

### Evaluation Results

<p align="center">
  <img src="https://img.shields.io/badge/Intent%20Evaluation-40%2F40%20Passed-16A34A?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Constraint%20Checks-116%2F116-16A34A?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Violations-0-16A34A?style=for-the-badge" />
</p>

| Metric | Measured Result |
|---|---:|
| Successful intent cases | **40 / 40 (100%)** |
| Constraint checks passed | **116 / 116** |
| Checked constraint violations | **0** |
| Average MCP tool calls per case | 2.20 |
| Mean end-to-end latency | 675.00 ms |
| Estimated hosted AI/API cost | $0.00 |
| Hosted provider enabled | No |

### Automated Verification

| Verification | Result |
|---|---|
| Backend unit & integration tests | 55 passed |
| Non-blocking test warnings | 1 |
| Frontend ESLint | Passed |
| Frontend production build | Passed |
| Alembic migration check | Passed |
| Hosted smoke checks | 10 / 10 passed |
| Additional live checks | Passed (auth, isolation, guardrails, lifecycle) |
| MCP authentication | Verified |
| Cross-user data isolation | Verified |
| Missing-confirmation rejection | Verified |

### Evaluation Scope

- The 40 intent cases exercise discovery, cart operations, and order previews.
- The evaluator does not execute `place_order` because the supplied intents do not contain explicit post-preview confirmation.
- Checkout rejection, adversarial scenarios, and confirmation security are covered separately by automated tests.
- The reported 675.00 ms latency is a local in-memory TestClient measurement, not a hosted production latency benchmark.
- Hosted LLM calls were disabled during the reported evaluation.

