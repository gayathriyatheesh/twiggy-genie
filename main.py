from typing import Literal

import pg8000.dbapi
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, field_validator

from auth import check_password, hash_password, issue_token, user_for_token
from db import connect
from guardrails import normalize_allergen

app = FastAPI(title="Twiggy")


class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    address: str = ""
    budget: int = Field(500, gt=0)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, values):
        return [normalize_allergen(v) for v in values]


class Signup(Profile):
    email: str = Field(min_length=3)
    password: str = Field(min_length=8)


class Login(BaseModel):
    email: str
    password: str


def create_user(conn, p: Profile, email=None, password_hash=None) -> int:
    # The user's location starts at the centre of their city's restaurants.
    place = conn.execute(
        "select min(city) as city, avg(lat) as lat, avg(lng) as lng "
        "from restaurants where lower(city) = lower(%s)",
        (p.city,),
    ).fetchone()
    if place["city"] is None:
        raise HTTPException(422, "we do not deliver in that city")
    return conn.execute(
        "insert into users (email, password_hash, diet, allergens, city, address, lat, lng, budget) "
        "values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
        (email, password_hash, p.diet, p.allergens, place["city"], p.address,
         place["lat"], place["lng"], p.budget),
    ).fetchone()["id"]


def current_user(authorization: str = Header("")) -> dict:
    scheme, _, token = authorization.partition(" ")
    with connect() as conn:
        user = user_for_token(conn, token) if scheme.lower() == "bearer" else None
    if not user:
        raise HTTPException(401, "missing or invalid token")
    return user


@app.post("/api/eval/token")
def eval_token(profile: Profile):
    with connect() as conn:
        return {"token": issue_token(conn, create_user(conn, profile))}


@app.post("/api/auth/signup")
def signup(body: Signup):
    try:
        with connect() as conn:
            user_id = create_user(conn, body, body.email.lower(), hash_password(body.password))
            return {"token": issue_token(conn, user_id)}
    except pg8000.dbapi.ProgrammingError as e:
        if getattr(e, "args", None) and "23505" in str(e):
            raise HTTPException(409, "email already registered")
        raise


@app.post("/api/auth/login")
def login(body: Login):
    with connect() as conn:
        user = conn.execute("select * from users where email = %s", (body.email.lower(),)).fetchone()
        if not user or not check_password(body.password, user["password_hash"]):
            raise HTTPException(401, "wrong email or password")
        return {"token": issue_token(conn, user["id"])}


@app.get("/api/me")
def me(user: dict = Depends(current_user)):
    return {k: user[k] for k in ("diet", "allergens", "city", "address", "budget")}

from commerce_api import build_router
app.include_router(build_router(current_user))