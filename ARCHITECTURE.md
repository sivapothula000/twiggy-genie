# Twiggy Genie Architecture

## 1. Project Overview

### Problem statement

Food discovery and ordering applications must combine restaurant and menu data, personal dietary constraints, cart and order state, and conversational assistance. Twiggy Genie addresses this as a full-stack ordering platform where an assistant can select backend MCP tools but commerce restrictions and persistence remain enforced by the backend.

### Proposed solution

Twiggy Genie provides:

- JWT-authenticated REST APIs and evaluation tokens.
- 120 restaurants and 3000 dishes from the supplied dataset.
- Restaurant/menu search, carts, previews, confirmation-based placement, tracking and cancellation.
- Backend diet/allergen and budget safety checks.
- A Streamable HTTP MCP server with authenticated tools.
- A backend-hosted agent that discovers and invokes MCP tools.
- Gemini-compatible OpenAI-style provider configuration for the agent.
- A React/Vite/Tailwind interface for discovery, chat, cart and order flows.

### Main capabilities

- Signup, login, evaluation-token creation and profile management.
- City/cuisine/rating/price/open/vegetarian ETA search.
- Menu and dish retrieval.
- Backend-priced, authenticated carts.
- Preview confirmations with expiry and cart fingerprint checks.
- Order placement, lifecycle and cancellation.
- MCP tool discovery and invocation.

## 2. High-Level Architecture

```mermaid
flowchart LR
    U[User]
    FE[React/Vite frontend]
    FA[FastAPI backend]
    AG[Backend agent API]
    GEM[Gemini-compatible external AI provider]
    MC[MCP official Python client]
    MP[In-process MCP server /mcp/]
    CS[Commerce and safety services]
    DB[(SQLAlchemy database)]

    U --> FE
    FE -->|REST requests and Bearer JWT| FA
    FE -->|POST /api/agent/chat| AG
    AG -->|OpenAI-compatible chat and tools| GEM
    GEM -->|Selected tool calls| AG
    AG -->|Bearer JWT| MC
    MC -->|Streamable HTTP /mcp/| MP
    MP --> CS
    FA --> CS
    CS --> DB
```

Authentication is performed by FastAPI JWT dependencies before protected REST/MCP/agent operations. The frontend never supplies a user ID as an authorization decision. MCP tool calls run in the FastAPI process and use the authenticated subject resolved from the Bearer JWT.

## 3. Technology Stack

### Frontend

- React
- Vite
- JavaScript
- Tailwind CSS
- Lucide React
- React Markdown, Remark GFM and Rehype Sanitize
- Vitest

### Backend

- Python 3.12 runtime pin
- FastAPI
- Pydantic and Pydantic Settings
- SQLAlchemy
- SQLite local default
- PostgreSQL/psycopg2 deployment support
- python-jose JWT handling
- Passlib/bcrypt password hashing
- Uvicorn
- Pytest

### AI and MCP

- OpenAI-compatible Gemini configuration
- Official Python MCP SDK `mcp==1.28.1`
- Streamable HTTP MCP transport
- Backend agent MCP client

### Deployment

- Vercel frontend
- Render FastAPI/MCP backend
- SQLite for local use and PostgreSQL for production-style DATABASE_URL configuration

## 4. System Workflow

### Authentication

1. A user signs up or logs in through FastAPI.
2. The backend returns a JWT.
3. Protected requests send `Authorization: Bearer <token>`.
4. Evaluation tokens create an evaluation user/profile and use the same JWT mechanism.

### Restaurant discovery

1. The frontend or agent requests restaurant search.
2. FastAPI/MCP commerce code queries SQLAlchemy.
3. Filters include city, cuisine, rating, price band, open status and vegetarian availability.
4. Representative/search ETA is returned when coordinates permit.

### Menu retrieval

1. The caller requests a restaurant menu or dish.
2. MCP or REST services query actual Dish records.
3. Returned fields come from stored restaurant/dish data.

### AI tool selection and invocation

1. `/api/agent/chat` validates the JWT and loads the authenticated user's conversation.
2. The backend discovers MCP tools over Streamable HTTP.
3. The provider receives tool schemas and conversation context.
4. Selected tool calls are routed to the official MCP client.
5. MCP results are returned to the provider for the final response.

### Cart management

- `add_to_cart` increments by the supplied quantity.
- `update_cart_item` sets an absolute quantity.
- `remove_cart_item` removes the exact dish.
- Cart totals are recalculated from database dish prices.

### Preview and placement

1. Preview validates cart safety and restaurant availability.
2. Preview stores a cart snapshot/fingerprint and expiry.
3. Placement requires the matching confirmation.
4. The backend revalidates cart, prices, safety and availability.
5. Total above ₹2000 requires explicit backend confirmation.
6. Orders and status history are persisted.

## 5. MCP Tool Reference

MCP endpoint:

- `http://127.0.0.1:8000/mcp/` locally
- `https://<backend-host>/mcp/` in deployment
- Transport: official Python MCP SDK Streamable HTTP
- Authentication: Bearer JWT enforced around MCP requests

| Tool | Input | Output / behavior |
|---|---|---|
| `search_restaurants` | `city` required; optional `cuisine`, `minimum_rating`, `price_band`, `vegetarian_only`, `maximum_eta_minutes` | Real Restaurant records and available search ETA fields |
| `get_menu` | `restaurant_id` required; optional vegetarian, Jain, spice, allergens, and maximum price filters | Actual dishes for the restaurant |
| `add_to_cart` | `dish_id`, `quantity` | Increments an existing cart quantity or adds the dish; safety and restaurant availability checked |
| `update_cart_item` | `dish_id`, absolute `quantity` | Sets the existing cart item's final quantity |
| `remove_cart_item` | `dish_id` | Removes exact dish from authenticated user's cart |
| `view_cart` | No arguments | Authenticated user's cart items, quantities, prices, totals and selected-cart ETA |
| `preview_order` | No arguments | Validates cart and creates expiring confirmation plus preview details |
| `place_order` | `confirmation_id`, optional `high_value_confirmed` | Creates order only with valid preview confirmation and required approvals |
| `track_order` | `order_id` | Owned order items, status, total and ETA |
| `cancel_order` | `order_id` | Cancels owned eligible order according to lifecycle restrictions |

All 10 tools are registered in the MCP server. The agent's MCP client may discover them over the mounted Streamable HTTP transport.

## 6. Data Model

```mermaid
erDiagram
    USER ||--o| USER_PROFILE : has
    USER ||--o{ CART : owns
    CART ||--o{ CART_ITEM : contains
    RESTAURANT ||--o{ DISH : serves
    DISH ||--o{ CART_ITEM : referenced_by
    USER ||--o{ ORDER : places
    ORDER ||--o{ ORDER_ITEM : contains
    DISH ||--o{ ORDER_ITEM : referenced_by
    ORDER ||--o| ORDER_CONFIRMATION : confirmed_by
    ORDER_CONFIRMATION }o--|| USER : belongs_to
    ORDER ||--o{ ORDER_STATUS_HISTORY : has
    USER ||--o{ AGENT_CONVERSATION : has

    USER {
      int id PK
      string email
      string password_hash
      string name
      datetime created_at
    }
    USER_PROFILE {
      int id PK
      int user_id FK
      text delivery_address
      float delivery_latitude
      float delivery_longitude
      string diet
      json allergens
      float default_budget
      string city
    }
    RESTAURANT {
      string id PK
      string name
      string city
      string cuisine
      float lat
      float lng
      boolean is_open
    }
    DISH {
      string id PK
      string restaurant_id FK
      string name
      float price
      string veg_type
      boolean jain_friendly
      json allergens
    }
    CART {
      int id PK
      int user_id FK
    }
    CART_ITEM {
      int id PK
      int cart_id FK
      string dish_id FK
      int quantity
    }
    ORDER {
      int id PK
      int user_id FK
      float total
      string status
      int delivery_eta_minutes
    }
    ORDER_ITEM {
      int id PK
      int order_id FK
      string dish_id FK
      int quantity
      float price
    }
    ORDER_CONFIRMATION {
      int id PK
      int user_id FK
      int order_id FK
      string confirmation_code
      json cart_snapshot
      string cart_fingerprint
      datetime expires_at
      boolean used
    }
    ORDER_STATUS_HISTORY {
      int id PK
      int order_id FK
      string status
      datetime changed_at
    }
    AGENT_CONVERSATION {
      int id PK
      int user_id FK
      string conversation_id
      json history
    }
```

Restaurant and dish IDs are preserved from the dataset (`R001`, `D0001`, and similar). Relationships and ownership are enforced through foreign keys and application checks.

## 7. API Design

### Authentication/profile

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/signup` | Create user and return JWT |
| POST | `/api/auth/login` | Validate credentials and return JWT |
| GET | `/api/auth/me` | Authenticated profile |
| GET | `/api/profile` | Authenticated profile |
| PUT | `/api/profile` | Update authenticated profile |
| POST | `/api/eval/token` | Create evaluation user/profile and return JWT |

### Restaurants/menu

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/restaurants` | Filter/search real restaurants |
| GET | `/api/restaurants/{restaurant_id}/menu` | Restaurant menu filtering |
| GET | `/api/dishes/{dish_id}` | Dish detail |

### Cart

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/cart/items` | Add dish and quantity |
| GET | `/api/cart` | View authenticated user's cart |
| PUT | `/api/cart/items/{item_id}` | Set quantity |
| DELETE | `/api/cart/items/{item_id}` | Remove cart item |

### Orders

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/orders/preview` | Create preview/confirmation |
| POST | `/api/orders/place` | Place confirmed order |
| GET | `/api/orders` | List owned orders |
| GET | `/api/orders/{order_id}` | Owned order detail |
| POST | `/api/orders/{order_id}/cancel` | Cancel eligible owned order |
| POST | `/api/orders/{order_id}/advance` | Manual lifecycle advance/testing |

### Agent/MCP

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/agent/chat` | Backend-hosted Gemini-compatible agent |
| Streamable HTTP | `/mcp/` | Official MCP transport; `/mcp` redirects to trailing-slash endpoint |

OpenAPI and Swagger are available through `/openapi.json` and `/docs`.

## 8. Authentication and Security

### JWT

- FastAPI Bearer dependencies validate JWT signature and expiration.
- The subject resolves to a database user.
- Agent and MCP operations use the verified JWT subject and do not accept a user ID as authorization.

### MCP

- MCP SDK 1.28.1 Streamable HTTP transport.
- DNS-rebinding protection remains enabled.
- Transport security allows explicit localhost, production Render hostname/port pattern and the Vercel origin.
- MCP authentication is also performed by FastAPI middleware.

### CORS

FastAPI CORS is explicitly configured, including the Vercel origin and local development origins. Credentials are enabled with explicit origins, not wildcard origins.

### Secrets

Secrets belong in environment variables and secret managers: JWT, database URL, LLM key and provider settings. `.env` and database files are not source-controlled. Frontend code contains no Gemini key or JWT secret.

## 9. Deployment Architecture

### Frontend

- React/Vite deployed on Vercel.
- `VITE_API_BASE_URL` is required for production and should point to the Render backend.

### Backend

- FastAPI/Uvicorn on Render.
- MCP runs in-process in the FastAPI application rather than as a separate MCP service.
- PostgreSQL can be selected with DATABASE_URL and psycopg2 support.
- SQLite remains the local default.

### Gemini

- Backend agent sends OpenAI-compatible requests to configured provider/base URL/model.
- Provider key is server-side only.
- MCP tool selection and invocation remain backend operations.

## 10. Technical Trade-offs and Limitations

### Why MCP

MCP provides discoverable, typed tool contracts and separates provider tool selection from commerce implementation. MCP tools reuse backend services instead of duplicating them in frontend or agent code.

### Tool-based orchestration

Tool schemas allow Gemini/OpenAI-compatible providers to select operations. Backend ownership, safety and confirmation checks remain authoritative.

### Current limitations

- Agent chat currently has JSON request/response behavior rather than provider-native UI streaming.
- MCP runs in-process and is not a separate/distributed MCP service.
- The process-local lifecycle/synchronization mechanisms are not a distributed solution.
- Provider/model availability can vary by account/project.
- A live public deployment depends on correct host/origin, DNS/TLS and environment configuration.
- SQLite is suitable for local use; production PostgreSQL behavior requires deployment configuration.
- MCP TaskGroup/SDK transport failures require process and leaf-exception diagnostics.
- Browser and provider live integration may require further end-to-end verification.

No component should be described as deployed or fully verified unless a live test establishes it.

## 11. Future Improvements

- Distributed/conversation locking and idempotency for concurrent mutations.
- Provider-native streaming to the frontend.
- Stronger production observability and metrics.
- Managed migrations and database backup.
- Broader browser and deployment integration tests.
