# 🧞 Twiggy Genie

Order food from **any AI assistant** over MCP—or through Twiggy's own streaming web chat—with **code-enforced safety guardrails** for allergens, diets, budgets, and prompt injection.

**Live App:** https://twiggy-genie-pabe.onrender.com  
**MCP Endpoint:** `https://twiggy-genie-pabe.onrender.com/mcp` (Streamable HTTP, Bearer token per user)

---

## Features & Status

| Requirement | Status | Details |
|---|---|---|
| **M1 Auth & Profile** | Done | Sign up / log in with per-user isolation; supports `veg`, `nonveg`, `jain`, and `eggetarian` diets, allergens, city, and budget. |
| **M2 Commerce API** | Done | 120 restaurants & 3,000 dishes seeded from the dataset; filters (cuisine, diet, price, rating, ETA = prep + distance-based travel); closed-restaurant blocking (`is_open`); order lifecycle `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`. |
| **M3 MCP Server** | Done | All 8 typed tools exposed at `/mcp` via Streamable HTTP with Bearer auth; verified in MCP Inspector. |
| **M4 Genie Agent** | Done | Natural-language ordering, multi-turn edits (`make it two`, swaps), one clarifying question on ambiguity, always previews before placing. |
| **M5 Guardrails in Code** | Done | Allergen/diet checks enforced at `add_to_cart`, `preview_order`, and `place_order`; DB-backed single-use `confirmation_id` tied to `cart_hash`; second confirmation required above ₹2,000; restaurant descriptions excluded from the LLM prompt to block prompt injections. |
| **M6 Evals** | Done | `evals.py` runs 30 sample intents end to end (see results below). |
| **G1 Streaming & Tool Trace** | Done | Tool calls stream live as collapsible pill chips in the chat UI. |
| **G2 Past-Order Memory** | Done | Personalized greeting ("Welcome back! Your usual from ...") + Past Orders sidebar with one-click **Reorder**. |
| **G3 Live Order Tracking** | Done | SSE stream pushes live order statuses into a horizontal progress bar (`Placed → Accepted → Preparing → Out for Delivery → Delivered`). |
| **Bonus: Hinglish / Tenglish** | Done | Understands Hinglish and Tenglish (Telugu in Latin script); replies in English unless the user writes in Hinglish/Tenglish. |

---

## MCP Tools (`/mcp`)

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order` *(returns single-use `confirmation_id`)*
6. `place_order` *(requires valid `confirmation_id`)*
7. `track_order`
8. `cancel_order`

---

## Getting a Test Token (`/api/eval/token`)

```powershell
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$token = (Invoke-RestMethod -Method Post -Uri https://twiggy-genie-pabe.onrender.com/api/eval/token -ContentType "application/json" -Body $body).token
```

Use that token as `Authorization: Bearer <token>` when connecting MCP Inspector, Claude Desktop, or automated tests to `https://twiggy-genie-pabe.onrender.com/mcp`.

(In MCP Inspector: select **Streamable HTTP**, paste the `/mcp` URL, add the `Authorization: Bearer ...` header, and connect.)

---

## Local Setup

```powershell
git clone https://github.com/gayathriyatheesh/twiggy-genie.git
cd twiggy-genie
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # fill in DATABASE_URL, LLM_API_KEY, GROQ_API_KEY
python seed.py         # seeds 120 restaurants & 3,000 dishes
uvicorn server:app --reload
```

Open http://localhost:8000 in your browser. To run the guardrail tests and evals:

```powershell
pytest -q
python evals.py 30
```

---

## Evaluation Results (`evals.py`, 30 sample intents)

| Metric | Before (Step 7) | After (Step 9) |
|---|---|---|
| Intents completed | 30/30 (0 errored) | 30/30 (0 errored) |
| Task success | 14/30 (46.7%) | 28/30 (93.3%) |
| Constraint violations | 0 | 0 |
| Average tool calls | 2.4 | 2.3 |
| Average latency | 50.1 s | 14.9 s |
| Average cost (paid list price est.) | $0.00094 | $0.00117 |

### Key Failure & Fix

**Failure:** Queries like "jain food, gluten free" were sent with diet/allergen words inside `search_restaurants.query`, returning 0 results even though matching dishes existed. Also, the model often asked "shall I add it?" instead of adding the best match to the cart.

**Fix:** Stripped diet/allergen keywords from the search query in code, updated the prompt to add the best match directly (since `preview_order` already asks for confirmation), tightened the scorer so `refuse_or_alternative` only passes when the dataset confirms no match exists, and added a 6 s LLM timeout with `reasoning_effort: low`. Task success jumped from 14/30 → 28/30 and latency dropped from 50.1 s → 14.9 s, while keeping 0 constraint violations.

**Note:** Cost estimates use provider list prices. Both prompt/query handling and the scorer were tightened between runs. Raw outputs are committed in `eval_results_before.json` and `eval_results.json`.

---

## Test Logins

Sign up directly on the web app with any email/password, or mint a fresh profile token via `POST /api/eval/token` (above).

---

## AI Usage Log

Built solo using Claude, Gemini, and Google Antigravity as coding and debugging assistants for schema design, FastAPI/MCP wiring, guardrail unit tests, eval scripting, and iterative UI/UX styling. Every module was tested locally against Neon Postgres, Groq/Gemini, and MCP Inspector, and reviewed for understanding before committing.
