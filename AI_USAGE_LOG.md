# AI Usage Log — Twiggy Genie

This log records material AI assistance used to build, test, document and deploy the project. The entrant directed the project, supplied the project brief and dataset, reviewed the work, and remains responsible for understanding and verifying the submitted implementation.

| Date | AI assistance | Verification and limitations |
|---|---|---|
| 22 December 2026 | ChatGPT assisted with project design, Python/FastAPI backend, MCP integration, frontend, guardrails, test scripts and initial documentation. | Local official-data evaluations and MCP SDK security tests were run. The self-authored evaluation results are not an official competition score. |
| 23 December 2026 | ChatGPT assisted with GitHub repository uploads, official dataset restoration, Render deployment, live-demo debugging and documentation. | Public site, health/catalog counts, sample search, cart preview and simulated order placement were checked. Gemini was configured by the entrant as a Render environment secret; provider HTTP 200 responses and MCP-backed discovery were verified. No secret value is stored in the repository. |
| 23 December 2026 | ChatGPT assisted in separating guarded transaction handling from Gemini discovery, running deployed sample-intent evaluations and MCP/multi-turn checks, and recording results. | The project-authored checker exercised 40 supplied intents. Its 40/40 result is a project test result, not an official competition grade. Provider billing was not metered by the checker. |
| 24 December 2026 | ChatGPT assisted with checkout safety/regression updates and documentation. | The repository records local checkout and security regression tests. These tests do not establish real payment or delivery functionality; all orders and delivery progress are simulated. |
| 25 December 2026 | ChatGPT assisted with order-progress UI refinements, mobile presentation, refresh behavior documentation and deployment verification. | The updated commit was deployed to Render. Deployment status was confirmed live and Render logs showed successful application startup and HTTP 200 health checks. A full independent browser interaction pass for this latest UI change was not completed in this session. |

## AI and system boundaries

- The deployed assistant uses Gemini 3.1 Flash-Lite for read-only food discovery when the provider is available.
- Guarded deterministic application code handles cart mutations, order previews and order placement; explicit user confirmation is required.
- Provider unavailability can activate a deterministic fallback.
- The application is a prototype: payments, dispatch, delivery tracking and delivery estimates are simulated. It does not initiate real payments or deliveries.
- No API key, password, token or other credential is included in this log.

The entrant should review the source code, be able to explain the architecture and safety decisions, and confirm the event's disclosure and declaration requirements before submission.
