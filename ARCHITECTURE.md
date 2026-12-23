# Twiggy Genie — Architecture

## System diagram

```mermaid
flowchart TD
 U[Browser: chat, profile, cart and orders] -->|REST and NDJSON stream| F[FastAPI main.py]
 F --> G[Genie planner agent.py]
 G -. optional tool-calling model .-> L[OpenAI-compatible API]
 G -->|MCP Streamable HTTP and bearer token| M[MCP server: eight typed tools]
 E[External MCP client] -->|Bearer token| M
 F --> C[Commerce service commerce.py]
 M --> C
 C --> DB[(SQLite)]
 C --> D[Normalized official catalog]
 S[seed_dataset.py] --> D
```

## Components and flow

- `main.py`: FastAPI REST routes, bearer-auth middleware, static UI and MCP endpoint at `/mcp`. The required `POST /api/eval/token` creates a fresh user with the supplied profile.
- `agent.py`: conversational orchestration, official MCP ClientSession, tool event streaming and persisted multi-turn state. Gemini 3.1 Flash-Lite handles read-only search/menu/cart-view discovery and explanations. Guarded deterministic transaction logic handles explicit ordering, cart edits and preview; the model cannot mutate the cart or place orders. Read-only/negated requests are blocked from cart mutations. Explicit confirmation and placement are gated outside the model.
- `mcp_tools.py`: typed input/output contracts for search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.
- `catalog.py`: normalizes 120 restaurants and 3,000 dishes with official IDs. Filters city, diet, allergens, availability, price, ETA and rating. ETA uses preparation time and estimated travel time. Restaurant description instructions are excluded from tool responses.
- `commerce.py`: common REST/MCP validation layer and atomic SQLite write transactions. Records are user-scoped. Each preview creates a single-use confirmation valid for five minutes, bound to cart fingerprint and profile. Changes invalidate previews. Orders above ₹2,000 require a second explicit confirmation. Simulated status advances based on elapsed time; cancellation is allowed before out-for-delivery.
- `static/`: browser chat, profile/auth, menu, cart and order panels. No real payments or dispatch.
- `seed_dataset.py`: restores original compressed official JSON and README; verifies hashes and counts during Render build.

## Data model

| Store | Key fields |
|---|---|
| Users | id (PK), email (unique, nullable for guests), salted password hash, profile JSON |
| Tokens | SHA-256 token hash (PK), user_id (FK) |
| Cart | user_id (FK), dish_id (catalog key), quantity; composite PK |
| Previews | id (PK), user_id (FK), fingerprint, expires, used, high_ack |
| Orders | id (PK), user_id (FK), immutable cart snapshot JSON, created, cancelled |
| Chat state | user_id (PK/FK), state JSON |
| Restaurants (catalog) | id, city, cuisine, location, rating, open status |
| Dishes (catalog) | id, restaurant_id, name, diet/Jain flag, allergens, spice, price, prep time, availability |

```mermaid
erDiagram
 USERS ||--o{ TOKENS : owns
 USERS ||--o{ CART : owns
 USERS ||--o{ PREVIEWS : owns
 USERS ||--o{ ORDERS : owns
 USERS ||--o| CHAT_STATE : has
 RESTAURANTS ||--o{ DISHES : offers
 DISHES ||--o{ CART : referenced_by
```

## Trade-offs and limitations

- Single-service SQLite simplifies deployment and atomic confirmation. Free Render storage is ephemeral; restarts may clear accounts, carts and orders. Production needs managed PostgreSQL or persistent storage, backups, rate limiting and monitoring.
- Catalog is an in-memory snapshot, not live inventory. ETA and lifecycle are simulated.
- Code-level guardrails validate cart changes and order placement; the model cannot directly mutate the cart or place an order. Allergy detection is limited by dataset labels and available ingredient information.
- The deployed assistant now uses Gemini 3.1 Flash-Lite. On 23 December 2026 the health endpoint reported LLM configured, the UI displayed AI connected, two external provider requests returned HTTP 200 and a real MCP search produced recommendations within the specified diet and budget. The deterministic planner remains a fallback. Published 40-intent evaluations used the rule-based path and a self-authored checker, not competition grading; a post-fix local regression passed 40/40 official intents with zero recorded violations, and the two initially failing live explicit orders then produced previews. The full hybrid-mode run is separately tracked. The API key is a Render environment secret; free-tier quotas apply.
- Render free hosting may cold-start and cannot guarantee continuous availability. Live search, order preview and simulated placement were verified; one initial cart request failed and the retry succeeded.
