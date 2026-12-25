from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import shop
from db import connect


class CartItem(BaseModel):
    dish_id: str
    quantity: int = 1


class PlaceOrder(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


def run(fn, *args, **kwargs):
    """One request = one transaction. A refused rule becomes a 422."""
    try:
        with connect() as conn:
            return fn(conn, *args, **kwargs)
    except shop.RuleError as e:
        raise HTTPException(422, str(e))


def build_router(current_user):
    router = APIRouter(prefix="/api")

    @router.get("/restaurants")
    def search(cuisine: str | None = None, veg_only: bool = False, max_price: int | None = None,
               min_rating: float | None = None, max_eta: int | None = None,
               query: str | None = None, user=Depends(current_user)):
        return run(shop.search_restaurants, user, cuisine, veg_only, max_price,
                   min_rating, max_eta, query)

    @router.get("/restaurants/{restaurant_id}/menu")
    def menu(restaurant_id: str, user=Depends(current_user)):
        return run(shop.get_menu, user, restaurant_id)

    @router.get("/cart")
    def cart(user=Depends(current_user)):
        return run(shop.view_cart, user)

    @router.post("/cart")
    def add(item: CartItem, user=Depends(current_user)):
        return run(shop.add_to_cart, user, item.dish_id, item.quantity)

    @router.post("/orders/preview")
    def preview(user=Depends(current_user)):
        return run(shop.preview_order, user)

    @router.post("/orders")
    def place(body: PlaceOrder, user=Depends(current_user)):
        return run(shop.place_order, user, body.confirmation_id, body.confirm_high_value)

    return router
