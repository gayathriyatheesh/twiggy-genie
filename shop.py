"""Commerce logic. REST now, MCP next: both call these functions."""
import hashlib
import json
import math
import uuid

from guardrails import dish_violations, needs_second_confirmation

SPEED_KMPH = 20


class RuleError(Exception):
    """A request we refuse, with a reason that is safe to show the user."""


def travel_minutes(lat1, lng1, lat2, lng2) -> int:
    # Haversine: straight-line distance on a sphere.
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return math.ceil(2 * 6371 * math.asin(math.sqrt(a)) / SPEED_KMPH * 60)


def cart_hash(lines) -> str:
    key = sorted((x["dish_id"], x["quantity"], x["price"]) for x in lines)
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()


def _lock_user(conn, user):
    # One cart change at a time per user, held until the transaction ends.
    conn.execute("select id from users where id = %s for update", (user["id"],))


def search_restaurants(conn, user, cuisine=None, veg_only=False, max_price=None,
                       min_rating=None, max_eta=None, query=None):
    rows = conn.execute(
        "select d.id, d.name, d.price, d.veg_type, d.jain_friendly, d.allergens, "
        "d.spice_level, d.prep_minutes, r.id as rid, r.name as rname, r.cuisine, "
        "r.rating, r.lat, r.lng from dishes d join restaurants r on r.id = d.restaurant_id "
        "where r.city = %s and r.is_open order by d.rating desc",
        (user["city"],),
    ).fetchall()
    skip = {"jain", "veg", "vegetarian", "vegan", "gluten", "dairy", "soy", "free", "food", "light", "spicy", "lunch", "dinner"}
    words = [w.removesuffix("s") for w in (query or "").lower().replace("-", " ").split() if w not in skip]
    found = {}
    for d in rows:
        eta = d["prep_minutes"] + travel_minutes(d["lat"], d["lng"], user["lat"], user["lng"])
        if (dish_violations(user, d)
                or (cuisine and cuisine.lower() != d["cuisine"].lower())
                or (veg_only and d["veg_type"] != "veg")
                or (max_price is not None and d["price"] > max_price)
                or (min_rating is not None and float(d["rating"]) < min_rating)
                or (max_eta is not None and eta > max_eta)
                or not all(w in f"{d['name']} {d['rname']}".lower() for w in words)):
            continue
        r = found.setdefault(d["rid"], {
            "restaurant_id": d["rid"], "name": d["rname"], "cuisine": d["cuisine"],
            "rating": float(d["rating"]), "dishes": []})
        if len(r["dishes"]) < 3:
            r["dishes"].append({"dish_id": d["id"], "name": d["name"], "price": d["price"],
                                "spice_level": d["spice_level"], "eta_minutes": eta})
    return sorted(found.values(), key=lambda r: -r["rating"])[:10]


def get_menu(conn, user, restaurant_id):
    r = conn.execute(   # accepts an id, or an exact name in the user's city
        "select id, name, is_open from restaurants where id = %s "
        "or (lower(name) = lower(%s) and city = %s) order by id limit 1",
        (restaurant_id, restaurant_id, user["city"])).fetchone()
    if not r:
        raise RuleError("restaurant not found")
    dishes = conn.execute(
        "select id, name, price, veg_type, jain_friendly, allergens, spice_level "
        "from dishes where restaurant_id = %s order by id", (r["id"],)).fetchall()
    return {"restaurant_id": r["id"], "name": r["name"], "is_open": r["is_open"],
            "dishes": [{**d, "violations": dish_violations(user, d)} for d in dishes]}


def _cart_lines(conn, user):
    return conn.execute(
        "select c.dish_id, c.quantity, d.name, d.price, d.veg_type, d.jain_friendly, "
        "d.allergens, d.prep_minutes, r.id as restaurant_id, r.city, r.is_open, r.lat, r.lng "
        "from cart_items c join dishes d on d.id = c.dish_id "
        "join restaurants r on r.id = d.restaurant_id where c.user_id = %s order by c.dish_id",
        (user["id"],)).fetchall()


def _check_orderable(user, dish):
    if not dish["is_open"]:
        raise RuleError("this restaurant is closed")
    if dish["city"] != user["city"]:
        raise RuleError("this restaurant does not deliver to your city")
    problems = dish_violations(user, dish)
    if problems:
        raise RuleError(f"{dish['name']}: {'; '.join(problems)}")


def view_cart(conn, user):
    lines = _cart_lines(conn, user)
    total = sum(x["price"] * x["quantity"] for x in lines)
    eta = max((x["prep_minutes"] + travel_minutes(x["lat"], x["lng"], user["lat"], user["lng"])
               for x in lines), default=None)
    return {"items": [{k: x[k] for k in ("dish_id", "name", "price", "quantity")} for x in lines],
            "total": total, "eta_minutes": eta, "over_budget": total > user["budget"],
            "high_value": needs_second_confirmation(total)}


def add_to_cart(conn, user, dish_id, quantity=1):
    """Sets the quantity of a dish (0 removes it), so a retry never doubles an order."""
    if not 0 <= quantity <= 50:
        raise RuleError("quantity must be between 0 and 50")
    _lock_user(conn, user)
    if quantity == 0:
        conn.execute("delete from cart_items where user_id = %s and dish_id = %s",
                     (user["id"], dish_id))
        return view_cart(conn, user)
    dish = conn.execute(
        "select d.*, r.city, r.is_open from dishes d "
        "join restaurants r on r.id = d.restaurant_id where d.id = %s", (dish_id,)).fetchone()
    if not dish:
        raise RuleError("dish not found")
    _check_orderable(user, dish)
    if any(x["restaurant_id"] != dish["restaurant_id"] for x in _cart_lines(conn, user)):
        raise RuleError("cart has items from another restaurant; set them to 0 first")
    conn.execute(
        "insert into cart_items (user_id, dish_id, quantity) values (%s, %s, %s) "
        "on conflict (user_id, dish_id) do update set quantity = excluded.quantity",
        (user["id"], dish_id, quantity))
    return view_cart(conn, user)


def preview_order(conn, user):
    _lock_user(conn, user)
    lines = _cart_lines(conn, user)
    if not lines:
        raise RuleError("cart is empty")
    for line in lines:
        _check_orderable(user, line)
    cart = view_cart(conn, user)
    row = conn.execute(
        "insert into confirmations (user_id, cart_hash, total, expires_at) "
        "values (%s, %s, %s, now() + interval '10 minutes') returning id",
        (user["id"], cart_hash(lines), cart["total"])).fetchone()
    return {**cart, "confirmation_id": str(row["id"])}


def place_order(conn, user, confirmation_id, confirm_high_value=False):
    try:
        cid = str(uuid.UUID(confirmation_id))
    except ValueError:
        raise RuleError("invalid confirmation id")
    _lock_user(conn, user)
    conf = conn.execute(
        "select cart_hash, total from confirmations where id = %s and user_id = %s "
        "and used_at is null and expires_at > now()", (cid, user["id"])).fetchone()
    if not conf:
        raise RuleError("confirmation is unknown, used or expired; preview again")
    lines = _cart_lines(conn, user)
    if cart_hash(lines) != conf["cart_hash"]:
        raise RuleError("cart changed since the preview; preview again")
    for line in lines:
        _check_orderable(user, line)
    if needs_second_confirmation(conf["total"]) and not confirm_high_value:
        raise RuleError(f"total is Rs {conf['total']}, above Rs 2000: ask the user again, "
                        "then retry with confirm_high_value=true")
    order_id = conn.execute(
        "insert into orders (user_id, confirmation_id, total) values (%s, %s, %s) returning id",
        (user["id"], cid, conf["total"])).fetchone()["id"]
    for x in lines:
        conn.execute("insert into order_items values (%s, %s, %s, %s)",
                     (order_id, x["dish_id"], x["quantity"], x["price"]))
    conn.execute("update confirmations set used_at = now() where id = %s", (cid,))
    conn.execute("delete from cart_items where user_id = %s", (user["id"],))
    return {"order_id": order_id, "status": "PLACED", "total": conf["total"]}
