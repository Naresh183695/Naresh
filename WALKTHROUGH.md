# AI walkthrough preparation

Review the source and explain actual tested behavior. ChatGPT substantially assisted implementation, tests, and deployment; the entrant should describe that honestly and explain the technical choices in their own words.

## Short live demonstration (2–3 minutes)

1. Open https://twiggy-genie-naresh.onrender.com. The header shows **AI connected**. In the profile choose Bengaluru, vegetarian, peanut allergy, and ₹300 budget.
2. Ask: "Suggest two spicy vegetarian options under ₹300 with no peanuts, without adding anything." Show model-generated recommendations and visible search_restaurants tool activity. Gemini performs read-only discovery.
3. Ask: "Order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian." Show search_restaurants → add_to_cart → preview_order, matching dish and total. The guarded transaction planner creates the preview.
4. Show that no order has been placed yet. Say "yes" and show the simulated order ID. Track or cancel it before the simulated out-for-delivery transition.
5. Explain the public MCP endpoint `/mcp`, the fresh-key evaluation route `POST /api/eval/token`, and the eight typed tools. The README contains the exact test-token procedure.
6. Show ARCHITECTURE.md, official_eval_results.json and the separate live validation report. Do not present the self-authored checks as an official competition grade.

## Key interview explanations

- **What is MCP?** A standardized Streamable HTTP interface through which different clients discover and invoke the same authenticated commerce tools. Genie itself uses the official MCP client.
- **Why hybrid AI?** Gemini interprets open-ended food discovery and explains actual eligible options. Deterministic code handles explicit order and cart changes. The model is not given write tools, so a recommendation cannot silently modify the cart.
- **Where are guardrails?** commerce.py validates diet, allergens, city, restaurant availability, quantities, and supplied constraints on mutation, preview and order placement. No prompt-only safety.
- **How do you avoid prompt injection?** Restaurant descriptions are untrusted data and excluded from tool responses; validation happens independently of model output.
- **Why confirm?** A five-minute single-use ID is tied to the user, cart fingerprint and profile. Cart/profile changes invalidate it; order placement consumes it atomically.
- **Why ask twice above ₹2,000?** Explicit extra consent; the backend rejects placement until the second challenge is satisfied.
- **How is ETA calculated?** Prep time plus estimated road travel and handling based on catalog and profile coordinates; city-center fallback. Delivery is simulated.
- **What was tested?** Local 40-intent regression passed all 40 under the self-authored checker, with zero recorded constraints; real Gemini HTTP 200 and tool search were verified. Live MCP authentication, isolation, typed outputs, diet/allergy, closed restaurants, confirmation freshness and ownership, tracking, cancellation and high-value challenge all passed. Live chat preview, quantity update, explicit order and cancellation passed.
- **What is next?** Durable managed database, stronger rate limits, usage and latency telemetry, production monitoring, reliable real logistics and better language understanding. Render free service can sleep and storage is ephemeral; model free-tier quotas apply.

## Practice questions

- Explain why a forged, expired, reused or cross-user confirmation fails.
- Explain why a vegetarian user cannot add a nonveg dish through direct MCP.
- Explain how two users have isolated carts and orders.
- Explain why AI discovery is read-only and how explicit transaction handling works.
- Explain which checks were run locally and which were verified against the live deployment.
