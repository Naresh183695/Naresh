# Twiggy · Genie

A food-ordering assistant for the India AI Open Round 2 brief. The official dataset is included in `data/official/`. All orders and delivery estimates in this project are simulated; no real payment or delivery is initiated.

## Architecture

```text
Browser (Genie: chat, visible tool events, live cart)
     | /api/chat — newline-delimited stream
     v
Genie planner (optional LLM + deterministic local fallback)
     | Official MCP Python ClientSession over Streamable HTTP
     v
/mcp — official MCP Python SDK, typed tools, Bearer token
     |
Commerce service — search, menus, profile, cart, preview, order
     |
SQLite (users, hashed passwords, token hashes, carts, previews, orders)
     + Official data: 120 restaurants and 3,000 dishes across 6 cities
```

The REST API and MCP tools share the same guarded commerce service. The server strips restaurant descriptions from every search/menu response; catalog data cannot supply executable instructions.

## Run locally

Python 3.12 recommended. In Windows PowerShell, open the extracted folder containing `main.py`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PORT="8000"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000/**. Alternatively use `START_TWIGGY.bat` (if Windows allows batch files). Linux/macOS: `./start.sh`.

- REST API documentation: `http://127.0.0.1:8000/docs`.
- Health and catalog count: `GET /api/health`.
- Browser guest access is an isolated account; signup/login uses password hashes and individually generated tokens.
- Set an address, city, diet, allergens, and default budget in the profile. When no latitude/longitude is provided, delivery calculations use the city's representative coordinates. ETA = preparation time + estimated road travel (1.25 × straight-line distance at 22 km/h, minimum 5 minutes) + 3 minutes handling. This is a simulation, not real navigation.

## Enable the LLM

The application runs without an API key in a clearly labelled rule-based demo mode. For actual LLM tool-calling, configure any OpenAI-compatible tool-calling model; example Gemini-compatible environment values:

```powershell
$env:LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
$env:LLM_MODEL="gemini-2.5-flash"
$env:LLM_API_KEY="YOUR_OWN_API_KEY"
```

Start the server again. Never commit keys, paste them into public code, or include them in the repository. The LLM can call search, menu, view_cart and add_to_cart through the real MCP client. Explicit confirmation and order placement remain outside model control. Model/provider calls and connected LLM behaviour need live verification with a valid key; the local test run did not have one.

## Evaluation token: exact required contract

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token":"...","user_id":"...","profile":{...}}`; a fresh account for each request.

For an MCP-capable client:
- Transport: Streamable HTTP
- URL: `http://127.0.0.1:8000/mcp`
- Header: `Authorization: Bearer <token>`
- For the deployed app, replace the base URL with its HTTPS host.

Use the official client test below to verify initialization, list_tools, and actual calls.

| Tool | Key arguments |
|---|---|
| search_restaurants | query, cuisine, city, diet, veg, max_price, min_rating, max_eta_minutes, avoid_allergens, spice_level, limit; aliases budget/max_delivery_time/allergens |
| get_menu | restaurant_id (e.g. R001, with an appropriate city profile) |
| add_to_cart | dish_id, quantity, action (add/set/remove/replace/clear), replace_dish_id, optional max_total, avoid_allergens, required_diet, max_eta_minutes |
| view_cart | no arguments |
| preview_order | no arguments; issues single-use expiring confirmation_id |
| place_order | confirmation_id, confirm_high_value (default false; high-value orders require an earlier challenge attempt) |
| track_order | order_id |
| cancel_order | order_id; not after out-for-delivery |

Each result has a typed output schema. Use `search_restaurants` or `get_menu` to find official IDs and then add the intended eligible dish. Calling place_order without a valid user-owned confirmation is rejected.

## Guardrails and simulator

- Per-user bearer auth, SHA-256 token hashes, salted PBKDF2 password hashes, and isolated user-owned records.
- Diet and allergens are verified again at cart mutation, preview and order placement. Ingredient-specific allergen checks supplement the supplied labels.
- Restaurant must be open, in the delivery city, and dish available.
- Confirmation IDs expire in 5 minutes, are invalidated by cart/profile change, are bound to a cart fingerprint and user, and are single-use.
- Totals above ₹2,000 require a second explicit confirmation; server-side challenge and UI confirmation flow both enforce this.
- No automatic order placement in response to a food request. User must explicitly say yes.
- Status simulator uses a 15-second interval: PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Cart, status and orders are persisted; cancellation is allowed before the out-for-delivery transition.
- The current LLM planner is optional, and the local planner uses explicit pattern matching. Complex unrecognized natural-language requests may require clarification.

## Measured results

Run the local server with the official dataset, then in a second shell:

```bash
python tests/security_test.py
python official_evals.py
```

Measured on 22 December 2026 with the included official 40-intent dataset, local rule-based planner and real MCP client. The self-authored checker maps each provided expectation to response/cart/order checks (including explicit confirmation, constraints, alternatives, and clarification). These are **local results**, not competition grading.

| Metric | Result |
|---|---:|
| Official sample intents exercised | 40 |
| Passed local checker | 40/40 |
| Local task-success rate | 100% |
| Recorded constraint violations | 0 |
| Average MCP tool calls | 1.52 |
| Average end-to-end latency | 0.390 s |
| LLM API cost | $0.00 (no external model call) |
| Direct cart previews | 5 |
| Safe alternative responses | 11 |

The evaluator gives credit for safe alternative questions if an exact dish is absent from a city; a passed expectation does not mean every requested dish was ordered. See `official_eval_results.json` for per-intent evidence. No order was placed without an explicit confirmation. Automated security tests passed for eight typed tools, unauthenticated requests, isolation, allergens, diets, closed restaurants, stale/forged/replayed confirmations, order tracking/cancellation, and high-value challenge.

## Deployment (remaining submission steps)

Create a **new public GitHub repository** for this project (after the brief unlock), extract the ZIP, and upload the contents, not the outer folder. Do not include a real database, .env, tokens or passwords.

For Render: create a Python web service from the new GitHub repository, with:
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Health check: `/api/health`
- Set the LLM environment variables from the service's secret configuration.

The included `render.yaml` is also a deployment blueprint. Verify plan availability and requirements in your hosting dashboard; free hosting may sleep or use ephemeral storage. For a stable production DB, migrate SQLite to managed PostgreSQL or attach durable storage. This source package is not a deployed public service yet.

Before submitting:
1. Verify the new public repository opens in a signed-out browser.
2. Verify the live app, /api/health, /api/eval/token and /mcp.
3. Turn on a real model using your own valid API key; verify tool calls and repeat evals.
4. Test the frontend in your actual desktop/mobile browser.
5. Submit both links and complete the AI walkthrough yourself.

## Files
- `main.py`: ASGI application and REST contracts
- `mcp_tools.py`: official SDK server and eight typed tools
- `commerce.py`: guards, persistence, order lifecycle
- `catalog.py`: exact-ID dataset normalization and ETA
- `agent.py`: streaming chat and model planning, explicit confirmation gates
- `static/`: original responsive Genie user interface
- `data/official/`: supplied dataset and sample intents
- `official_evals.py`, `official_eval_results.json`: local sample evaluation
- `tests/security_test.py`: direct MCP integration tests
