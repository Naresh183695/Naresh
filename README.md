# Twiggy · Genie

A food-ordering assistant for the India AI Open Round 2 brief. The supplied official JSON dataset is embedded in `seed_dataset.py` and restored to `data/official/` during deployment. All orders and delivery estimates in this project are simulated; no real payment or delivery is initiated.

**Public deployment:** https://twiggy-genie-naresh.onrender.com  
**Public MCP endpoint:** https://twiggy-genie-naresh.onrender.com/mcp  
**Live health check:** https://twiggy-genie-naresh.onrender.com/api/health

Detailed system diagram, data model and trade-offs: [ARCHITECTURE.md](ARCHITECTURE.md).

## Architecture

```text
Browser (Genie: chat, visible tool events, live cart)
     | /api/chat — newline-delimited stream
     v
Genie planner (Gemini discovery + guarded transaction planner)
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
python seed_dataset.py
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PORT="8000"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000/**. Alternatively use `START_TWIGGY.bat` (if Windows allows batch files). Linux/macOS: `python3 seed_dataset.py && ./start.sh`.

- REST API documentation: `http://127.0.0.1:8000/docs`.
- Health and catalog count: `GET /api/health`.
- Browser guest access is an isolated account; signup/login uses password hashes and individually generated tokens.
- Set an address, city, diet, allergens, and default budget in the profile. When no latitude/longitude is provided, delivery calculations use the city's representative coordinates. ETA = preparation time + estimated road travel (1.25 × straight-line distance at 22 km/h, minimum 5 minutes) + 3 minutes handling. This is a simulation, not real navigation.

## Reviewer access and test login

Open the live URL in a browser. No account or API key is needed for the isolated guest demo. To test signup/login, select **Your profile**, then **Sign up** with a new test email and a password of at least eight characters; use the same details on Log in. Example test-only input: `reviewer-unique@example.com` and `TestOnly123!` (replace the email with a unique value; this is not a pre-created account or secret). For automated testing, create a fresh bearer token with the route below. Never use a shared production credential.

## Feature status

| Feature | Status |
|---|---|
| M1 Auth and profile | Implemented; guest access plus signup/login, isolated records |
| M2 Commerce API | Implemented; official catalog, cart, search, ETA and simulated lifecycle |
| M3 MCP | Implemented eight typed tools and external SDK-client integration; tested locally and on deployed /mcp |
| M4 Genie | Gemini 3.1 Flash-Lite read-only discovery live; guarded explicit transactions, multi-turn edits, preview and explicit confirmation |
| M5 Guardrails | Implemented in commerce layer; direct MCP security tests passed locally and live |
| M6 Evals | 40 official sample intents exercised by local and deployed hybrid self-authored checker; results below |

## Enable the LLM

The deployed service uses Gemini 3.1 Flash-Lite. Verified on 23 December 2026: the health endpoint reports `llm_configured: true`, the UI displays AI connected, and two actual Gemini completion requests returned HTTP 200 around a successful MCP `search_restaurants` tool call. A vegetarian South Indian request under ₹300 returned model-generated explanations and no cart modification. Without a valid key or when the provider is unavailable, the deterministic planner is the fallback. For local setup, configure a compatible model:

```powershell
$env:LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
$env:LLM_MODEL="gemini-3.1-flash-lite"
$env:LLM_API_KEY="YOUR_OWN_API_KEY"
```

Start the server again. Never commit keys, paste them into public code, or include them in the repository. The LLM can call read-only search, menu, and view_cart through the real MCP client. A guarded transaction planner handles explicit add/order intent, cart edits, preview and order placement. This separation prevents recommendations or negated ordering requests from changing the cart and ensures explicit orders receive a preview. The live provider was verified after configuration. The earlier 40-intent local test run used the rule-based planner. The deployed hybrid run on 23 December also tested all 40 intents; provider usage and outcomes are reported separately below.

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
- The Gemini planner handles open-ended discovery; explicit order/cart transactions use guarded pattern matching. Complex unrecognized natural-language requests may require clarification.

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

**23 December regression update:** Initial live model testing found two explicit ordering requests produced suggestions without cart previews. The transaction path was separated from Gemini discovery and a read-only intent gate added. The corrected local regression run again passed 40/40 official intents, with 0 recorded constraint violations, 1.52 average tool calls and 0.427 s mean latency; all eight typed MCP/security tests passed. The first two previously failing intents were retested in the deployed hybrid mode and both produced valid previews without placing an order. These measurements are self-authored checks, not competition grading.

The evaluator gives credit for safe alternative questions if an exact dish is absent from a city; a passed expectation does not mean every requested dish was ordered. See `official_eval_results.json` for per-intent evidence. No order was placed without an explicit confirmation. Automated security tests passed for eight typed tools, unauthenticated requests, isolation, allergens, diets, closed restaurants, stale/forged/replayed confirmations, order tracking/cancellation, and high-value challenge.


### Deployed hybrid evaluation (23 December 2026)

The same project-authored checker ran all 40 official sample intents against the public deployed application, with a fresh evaluation token and isolated account for each intent. It tested actual chat events, cart contents and orders. This is not an official competition score.

| Metric | Live result |
|---|---:|
| Official intents exercised | 40 |
| Passed project checker | 40/40 |
| Task-success rate | 100.0% |
| Recorded constraint violations | 0 |
| Mean tool calls | 1.5 |
| Mean latency (includes public network; concurrent run) | 21.493 s |
| External model cost | Not metered; exact billed cost unavailable |
| Direct cart previews | 5 |
| Safe alternative responses | 6 |

Provider outcomes: rule-based guarded transaction: 9; configured LLM: 21; rule-based demo: 6; rule-based fallback (LLM unavailable): 4. The order transaction and clarification branches intentionally use deterministic logic; unavailable model requests fall back safely. See [live_eval_results.json](live_eval_results.json) for per-intent evidence. Independent live MCP protocol checks also passed for token authentication, eight typed tools, filters, dietary and allergen guards, closed restaurant, confirmation forgery/ownership/expiry/replay protection, order tracking/cancellation and the two-step high-value challenge. Live multi-turn checks verified updated quantity and a fresh preview, no premature order, explicit yes, tracking and cancellation.

## Deployment

The public repository was created on 23 December 2026. A free Python web service named `twiggy-genie-naresh` is deployed on Render. The live site, official catalog counts, search, preview and simulated order placement were verified on 23 December 2026; an initial cart request failed but the retry succeeded. The deployed service now uses Gemini 3.1 Flash-Lite configured through Render environment secrets. The service health endpoint, AI-connected UI, live Gemini completion requests (HTTP 200), and a real MCP-backed recommendation were verified. Free model quota limits and fallback behaviour still apply.

- Build command: `python seed_dataset.py && pip install -r requirements.txt`
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Health check: `/api/health`
- Optional LLM environment variables: set in Render secrets, never commit credentials.

The included `render.yaml` matches the dataset restoration build and current default model. Supply `LLM_API_KEY` securely in Render. Free hosting may sleep or use ephemeral SQLite storage. Stable production use requires durable storage and monitoring. Availability through the event review period is not guaranteed by the current free plan.

## AI usage log

| Date | AI assistance | Verification / limitations |
|---|---|---|
| 22 Dec 2026 | ChatGPT assisted with project design, Python/FastAPI backend, MCP integration, frontend, guardrails, test scripts and initial documentation. | Local official-data evaluations and SDK security tests run; results are listed above. |
| 23 Dec 2026 | ChatGPT assisted with GitHub repository uploads, compressed dataset restoration, Render deployment, debugging the live demo, and documentation. | Public site and health counts verified; sample search, cart preview and simulated order placement tested. Gemini API key configured as a Render secret by the entrant; actual model tool-calling verified by ChatGPT using live response and provider HTTP 200 logs. |
| 23 Dec 2026 | ChatGPT separated the guarded transaction path from Gemini discovery, ran live official-intent evaluations and independent MCP/multi-turn checks, and recorded the results. | See the deployed hybrid evaluation table and report; exact external model cost not metered. |

The entrant directed the project and uploaded files; substantial implementation and documentation were AI-assisted. The deployed runtime assistant is connected to Gemini 3.1 Flash-Lite for read-only food discovery; guarded deterministic transactions require explicit user intent and preview confirmation. Actual provider requests were verified on 23 December; no key value is stored in this repository. No actual external LLM charges were incurred during the reported local evaluations. The entrant should review the code, explain the implementation, and verify event eligibility and declarations before submission.

## Checkout improvements

See [checkout notes](CHECKOUT_UPDATE.md) and [local test results](tests/checkout_local_results.json). ChatGPT assisted with the checkout changes and tests. Run `python tests/checkout_review.py` against a local server. The new UI labels a configured model as **AI configured**. Earlier live measurements refer to the previous deployment.

## Order tracking UI update

The browser order-history dialog now renders the simulator's five lifecycle stages (PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED), highlights completed/current stages, and shows cancellation separately. While the order dialog remains open, it refreshes the user's own order list every five seconds; the timer is stopped when the dialog closes. This is a visualisation of the existing simulated backend status, not a courier GPS feed or a real delivery ETA. Mobile styles keep the timeline compact and respect reduced-motion preferences.

AI assistance: ChatGPT assisted with the frontend timeline, modal-scoped refresh logic, styling, and this documentation. The existing MCP tool contract and server-side commerce/confirmation checks were not changed by this UI work.

Verification note for this update: GitHub source updates were accepted and Render auto-deploy is enabled for main. A local checkout/security test run and a post-change live browser interaction were not available in this session; do not interpret the earlier evaluation figures above as tests of this UI revision. Verify the currently deployed commit and exercise order history on desktop and mobile before reviewer submission.

## Files
- `main.py`: ASGI application and REST contracts
- `mcp_tools.py`: official SDK server and eight typed tools
- `commerce.py`: guards, persistence, order lifecycle
- `catalog.py`: exact-ID dataset normalization and ETA
- `agent.py`: streaming chat and model planning, explicit confirmation gates
- `static/`: original responsive Genie user interface
- `seed_dataset.py`: restores supplied dataset and sample intents to `data/official/`
- `official_evals.py`, `official_eval_results.json`: local sample evaluation
- `live_eval_results.json`: deployed hybrid per-intent checker evidence and provider mix
- `tests/security_test.py`: direct MCP integration tests
