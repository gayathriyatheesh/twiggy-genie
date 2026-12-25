"""G2 order memory with reorder, and G3 live tracking over server-sent events."""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

import orders
import shop
from db import connect


def past_orders(user, limit=3):
    with connect() as conn:
        rows = conn.execute(
            "select o.id, o.total, r.name as restaurant, d.id as dish_id, d.name, i.quantity "
            "from orders o join order_items i on i.order_id = o.id join dishes d on d.id = i.dish_id "
            "join restaurants r on r.id = d.restaurant_id "
            "where o.user_id = %s and o.status <> 'CANCELLED' order by o.id desc limit 30",
            (user["id"],)).fetchall()
    found = {}
    for x in rows:
        order = found.setdefault(x["id"], {"order_id": x["id"], "restaurant": x["restaurant"],
                                           "total": x["total"], "items": []})
        order["items"].append({k: x[k] for k in ("dish_id", "name", "quantity")})
    return list(found.values())[:limit]


def run(fn, *args):
    try:
        with connect() as conn:   # a refused rule rolls the whole action back
            return fn(conn, *args)
    except shop.RuleError as e:
        raise HTTPException(422, str(e))


def _reorder(conn, user, order_id):
    items = conn.execute(
        "select i.dish_id, i.quantity from order_items i join orders o on o.id = i.order_id "
        "where o.id = %s and o.user_id = %s", (order_id, user["id"])).fetchall()
    if not items:
        raise shop.RuleError("order not found")
    conn.execute("delete from cart_items where user_id = %s", (user["id"],))
    for x in items:   # every guardrail runs again
        shop.add_to_cart(conn, user, x["dish_id"], x["quantity"])
    return shop.preview_order(conn, user)


def _clear(conn, user):
    conn.execute("delete from cart_items where user_id = %s", (user["id"],))


def build_features(current_user, pending, summary):
    router = APIRouter(prefix="/api")

    @router.get("/orders/recent")
    def recent(user=Depends(current_user)):
        return past_orders(user)

    @router.post("/orders/{order_id}/reorder")
    def reorder(order_id: int, user=Depends(current_user)):
        p = run(_reorder, user, order_id)
        pending[user["id"]] = {"id": p["confirmation_id"], "high_value": p["high_value"], "asked_again": False}
        return {"text": summary(p), "cart": p}

    @router.post("/cart/clear")
    def clear(user=Depends(current_user)):
        pending.pop(user["id"], None)
        run(_clear, user)
        return {"ok": True}

    @router.post("/orders/{order_id}/cancel")
    def cancel(order_id: int, user=Depends(current_user)):
        return run(orders.cancel_order, user, order_id)

    @router.get("/orders/{order_id}/stream")
    async def stream(order_id: int, user=Depends(current_user)):
        first = await run_in_threadpool(run, orders.track_order, user, order_id)

        async def events():
            order, last = first, None
            while True:
                if order["status"] != last:
                    last = order["status"]
                    yield f"data: {json.dumps(order)}\n\n"
                if last in ("DELIVERED", "CANCELLED"):
                    return
                await asyncio.sleep(5)
                order = await run_in_threadpool(run, orders.track_order, user, order_id)

        return StreamingResponse(events(), media_type="text/event-stream")

    return router
