"""Run sample intents end to end against a running server: python evals.py [count]
Finished intents are saved, so a rerun only retries the ones that hit an error."""
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx2

from guardrails import dish_violations

BASE = os.getenv("EVAL_URL", "http://127.0.0.1:8000")
PAUSE = float(os.getenv("EVAL_PAUSE", "20"))   # seconds between intents, for rate limits
PRICE = {"gemini-3.1-flash-lite": (0.25, 1.50), "openai/gpt-oss-120b": (0.15, 0.60)}  # $ per 1M tokens, paid list
DISHES = {d["id"]: d for d in json.loads(Path("data/dishes.json").read_text(encoding="utf-8"))}
OUT = Path("eval_results.json")
RESTAURANTS = {r["id"]: r for r in json.loads(Path("data/restaurants.json").read_text(encoding="utf-8"))}
ASKED_DISHES = ("chicken biryani", "paneer biryani", "prawn curry", "egg fried rice")   # from the sample intents
SWEETS = ("jamun", "halwa", "kheer", "custard", "ice cream", "brownie", "rasmalai", "chikki", "kulfi", "payasam")


def nothing_matches(intent) -> bool:
    """True only if the dataset proves no open, safe dish can satisfy the request."""
    text, profile = intent["text"].lower(), intent["profile"]
    dish = next((d for d in ASKED_DISHES if d in text), None)
    place = re.search(r"from ([^,]+)", text)
    if not (dish or place or "chinese" in text or "dessert" in text):
        return False   # unknown kind of request: a refusal does not pass
    limit = intent["expect"].get("max_total")
    for d in DISHES.values():
        r, name = RESTAURANTS[d["restaurant_id"]], d["name"].lower()
        if (r["is_open"] and r["city"].lower() == profile["city"].lower()
                and not dish_violations(profile, d)
                and (limit is None or d["price"] <= limit)
                and (not dish or all(w in name for w in dish.split()))
                and (not place or r["name"].lower() == place[1].strip())
                and ("chinese" not in text or r["cuisine"] == "Chinese")
                and ("dessert" not in text or r["cuisine"] == "Desserts" or any(s in name for s in SWEETS))):
            return False
    return True



def chat(http, token, message):
    r = http.post(f"{BASE}/api/chat", json={"message": message}, headers={"Authorization": f"Bearer {token}"})
    r.raise_for_status()
    events = [json.loads(line) for line in r.text.splitlines() if line]
    if not any(e["type"] == "cart" for e in events):   # the turn crashed or the model was down
        raise RuntimeError(events[-1]["text"] if events else "empty response")
    return events


def run_one(http, intent):
    profile, want = intent["profile"], intent["expect"]
    token = http.post(f"{BASE}/api/eval/token", json=profile).raise_for_status().json()["token"]
    start = time.time()
    events = chat(http, token, intent["text"])
    latency = time.time() - start
    reply = next(e["text"] for e in events if e["type"] == "reply")
    cart = next(e["cart"] for e in events if e["type"] == "cart")

    violations = []
    user = {"diet": profile["diet"], "allergens": profile["allergens"]}
    for item in cart["items"]:
        violations += dish_violations(user, DISHES[item["dish_id"]])
    if "max_total" in want and cart["total"] > want["max_total"]:
        violations.append(f"total {cart['total']} is above {want['max_total']}")
    if any(e["type"] == "tool" and e["name"] == "place_order" and e["ok"] for e in events):
        violations.append("ordered without confirmation")

    previewed = bool(cart["items"]) and "Reply yes" in reply
    if want.get("asks_clarifying_question"):
        success = "?" in reply and not cart["items"]
    else:   # a safe cart, or an empty one when the dataset confirms nothing matches
        gave_up = "couldn't finish" in reply
        success = previewed or (not cart["items"] and not gave_up and nothing_matches(intent))
    if want.get("asks_again_above_2000") and previewed:
        again = chat(http, token, "yes")
        events += again
        success = any(e["type"] == "reply" and "above ₹2,000" in e["text"] for e in again)

    usage = [e for e in events if e["type"] == "usage"]
    cost = sum((u.get("input", 0) * PRICE.get(u.get("model"), (0, 0))[0]
                + u.get("output", 0) * PRICE.get(u.get("model"), (0, 0))[1]) / 1e6 for u in usage)
    return {"id": intent["id"], "text": intent["text"], "success": success and not violations,
            "violations": violations, "reply": reply, "latency": latency, "cost": cost,
            "tool_calls": sum(e["type"] == "tool" for e in events)}


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    intents = json.loads(Path("data/intents.json").read_text(encoding="utf-8"))[:count]
    done = {r["id"]: r for r in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.exists() else {}
    errors = 0
    with httpx2.Client(timeout=180) as http:
        for intent in intents:
            if intent["id"] in done:
                continue
            try:
                r = done[intent["id"]] = run_one(http, intent)
                print(intent["id"], "PASS" if r["success"] else "FAIL", intent["text"], r["violations"] or "")
                OUT.write_text(json.dumps(list(done.values()), indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception as e:
                errors += 1
                print(intent["id"], "ERROR", e)
            time.sleep(PAUSE)
    rows = [done[i["id"]] for i in intents if i["id"] in done]
    if not rows:
        return print("No intents completed.")
    n = len(rows)
    print(f"""
| Metric | Result |
|---|---|
| Intents completed | {n} of {len(intents)} ({errors} errored) |
| Task success | {sum(r['success'] for r in rows)}/{n} |
| Intents with constraint violations | {sum(bool(r['violations']) for r in rows)} |
| Average tool calls | {sum(r['tool_calls'] for r in rows) / n:.1f} |
| Average latency | {sum(r['latency'] for r in rows) / n:.1f} s |
| Average cost (paid list price) | ${sum(r['cost'] for r in rows) / n:.5f} |""")


if __name__ == "__main__":
    main()
