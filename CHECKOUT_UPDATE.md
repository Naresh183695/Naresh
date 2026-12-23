# Checkout update · 23 December 2026

Apply the contents at the repository root, keeping the static and tests folders. Deploy the resulting commit on Render. No new dependencies or secrets are needed.

ChatGPT assisted with this change and its regression tests. Resetting a conversation clears conversation state and revokes outstanding previews for this account. Declining revokes pending previews too. Both preserve cart contents. A casual OK asks for explicit approval. Expired or changed high-value previews no longer trigger a misleading second confirmation. Gemini planning has a 12-second timeout before catalog fallback. The UI shows itemized previews, expiry time and catalog allergy labels.

Local test run without a Gemini key: 40/40 sample cases, 0 recorded violations, 1.52 mean tool calls, 0.541 seconds mean latency, zero model cost. Run python tests/checkout_review.py and python tests/security_test.py with the server running on port 8000. The earlier live report covers the previous release. Browser rendering and live Gemini behavior need verification after deploying this patch.
