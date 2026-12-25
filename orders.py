"""Order tracking. The simulator derives status from the order's age, so it needs
no background worker and keeps working after a free host has been asleep."""
from shop import RuleError

# (seconds since the order was placed, status reached)
TIMELINE = [(0, "PLACED"), (30, "ACCEPTED"), (60, "PREPARING"),
            (180, "OUT_FOR_DELIVERY"), (300, "DELIVERED")]


def status_at(seconds: float) -> str:
    return [status for start, status in TIMELINE if seconds >= start][-1]


def track_order(conn, user, order_id: int):
    row = conn.execute(
        "select id, status, total, extract(epoch from now() - created_at) as age "
        "from orders where id = %s and user_id = %s for update",
        (order_id, user["id"])).fetchone()
    if not row:  # same answer for "missing" and "someone else's"
        raise RuleError("order not found")
    status = row["status"]
    if status != "CANCELLED":
        status = status_at(float(row["age"]))
        conn.execute("update orders set status = %s where id = %s", (status, order_id))
    return {"order_id": row["id"], "status": status, "total": row["total"]}


def cancel_order(conn, user, order_id: int):
    order = track_order(conn, user, order_id)
    if order["status"] not in ("PLACED", "ACCEPTED"):
        raise RuleError(f"cannot cancel an order that is {order['status']}")
    conn.execute("update orders set status = 'CANCELLED' where id = %s", (order_id,))
    return {**order, "status": "CANCELLED"}
