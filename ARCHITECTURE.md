# Twiggy Genie — Architecture

## High-Level Diagram

```text
Genie Web UI (static/index.html) ──▶ FastAPI Agent (agent.py) ──(MCP Client)──┐
                                                                              ▼
Claude Desktop / MCP Inspector / Evals ───────────────────────────────▶ /mcp (mcp_server.py)
                                                                              │
REST Clients (/api/*) ────────────────────────────────────────────────────────┼──▶ Services & Guardrails
                                                                              │    (shop.py, guardrails.py, orders.py)
                                                                              ▼
                                                                    Neon Postgres (pg8000)
```

---

## Components

* `server.py` / `main.py`: FastAPI entry point serving the REST API (`/api/*`), MCP Streamable HTTP endpoint (`/mcp`), SSE order-tracking stream (`/api/orders/{id}/stream`), and static chat UI (`static/index.html`).
* `db.py` / `schema.sql` / `seed.py`: Neon Postgres connection wrapper using `pg8000` (returning dict rows with explicit commit/rollback/close per transaction). Seeds 120 restaurants and 3,000 dishes.
* `auth.py`: User registration, login, hashed Bearer tokens (`tokens.token_hash`), and `POST /api/eval/token` for automated evaluation profiles.
* `guardrails.py`: Pure, testable safety functions enforcing diet (`veg`, `nonveg`, `jain`, `eggetarian`), allergens (rejects unknown allergens rather than silently ignoring them), closed restaurants (`is_open`), and the ₹2,000 high-value confirmation rule.
* `shop.py` & `commerce_api.py`: Shared business logic called by both REST and MCP tools so guardrails can never diverge. Handles search, ETA calculation (`prep_time` + distance-based travel), `add_to_cart` (idempotent quantity set; `0` removes), `preview_order`, and `place_order`.
* `orders.py`: Age-based order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` over ~5 minutes) and cancellation rules (allowed before `PREPARING`).
* `mcp_server.py`: Thin MCP SDK v2 wrapper exposing the 8 required tools with typed schemas and per-user Bearer token authentication.
* `agent.py`: Multi-turn tool-calling agent with Gemini primary + Groq fallback (6 s timeout, 5 min cooldown on slow model). Never exposes `place_order` to the LLM—only an explicit user confirmation (`Confirm order` button or `"yes"`) triggers placement.
* `features.py`: Past-order memory and one-click reorder helpers.
* `static/index.html`: Single-file warm dark chat UI with profile/guardrail badges, collapsible tool-call trace pills, quick-prompt chips, live horizontal order tracker, and Past Orders sidebar.

---

## Data Model

* `users`: profile (`diet`, `allergens`, `city`, `budget`, password hash).
* `tokens`: `token_hash` (SHA-256) mapped to `user_id` so raw tokens are never stored.
* `restaurants`: 120 venues with `city`, `is_open`, `open_hours`, `lat`/`lng`, `rating`, `prep_time`, and `description` (never passed to the LLM to prevent prompt injection).
* `dishes`: 3,000 items with `diet`, `jain_friendly`, `allergens`, `spice_level` (0–5), `price`.
* `cart_items`: active per-user cart.
* `confirmations`: single-use `confirmation_id`, `user_id`, `cart_hash` (fingerprint of cart at preview time), and expiry. Uses `FOR UPDATE` row locking on `place_order` to prevent double-ordering.
* `orders` & `order_items`: immutable order snapshot (`price` copied at order time) with unique `confirmation_id` constraint.

---

## Key Trade-Offs

1. **Simulated location (city center):** Without a geocoder, users are positioned at the center of their city's restaurants; ETA uses straight-line distance at an assumed 20 km/h.
2. **Age-based order simulator:** Status advances based on elapsed time since `created_at` rather than a background worker, so it works reliably on free-tier hosting that sleeps when idle.
3. **In-memory chat history:** Keeps the deployment simple for a single instance; server restarts clear conversation turns while carts, orders, and confirmations remain persisted in Postgres.
4. **Plain HTML/CSS/JS frontend:** Served directly by FastAPI so the entire app deploys as a single Render service with zero separate frontend build step.
5. **Closed-restaurant check uses `is_open` only:** Avoids blocking automated tests that run late at night against daytime `open_hours` strings.
6. **`pg8000` instead of `psycopg`:** Pure-Python driver used to avoid Windows Application Control DLL blocks during local development.
