# AI walkthrough preparation

Understand your code before submitting. Do not claim external deployment or model integration was tested until you have actually done so.

## Demonstration (2 minutes)
1. Open Genie. Set Bengaluru, vegetarian, peanut allergy, ₹300 budget.
2. Ask: "Order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian."
3. Show search_restaurants → add_to_cart → preview_order tool activity, safe dish and total.
4. Show no order yet. Say "yes" and show placed order.
5. Track it and show simulated progression. Repeat using a Jain profile to show diet constraints.
6. Present /docs and use the MCP client test, then open official_eval_results.json.

## Explain these design choices
- Why MCP? One standardized Streamable HTTP interface allows different clients to discover and invoke commerce tools. Genie is itself an authenticated MCP client.
- Where are guardrails? commerce.py checks profile, allergen list, diet, city, open status, quantities and requested constraints. Model instructions alone are not trusted.
- How do you avoid prompt injection? Restaurant descriptions are untrusted and never returned to the agent. Tool inputs are validated, permissions enforced, and order placement stays outside the LLM.
- Why confirm? The server stores a confirmation ID with user, expiry and fingerprint. Any cart/profile change invalidates it; a successful order consumes it atomically.
- Why ask twice above ₹2,000? Explicit additional consent for high-value purchases, enforced in both the backend and Genie.
- How is ETA computed? Prep minutes + road-distance travel estimate + handling using catalog coordinates and profile coordinates (city center fallback).
- What was measured? Local checker over all 40 official intents. It awards safe alternatives where exact dishes are unavailable. No provider cost in local fallback mode. The real-model run remains to be performed.
- What would you improve? Production DB and migrations, address geocoding, rate limiting, model cost telemetry, persistent sessions and explicit audit logs, full LLM evals, operational monitoring.

## Practice tasks
- Explain why a forged confirmation ID fails.
- Explain why a vegetarian user cannot add a nonveg dish even through direct MCP.
- Explain how two users have isolated carts and orders.
- Show how the frontend displays tool status and streaming responses.
- Explain which parts you tested and which parts are still pending. Be honest about using AI assistance.
