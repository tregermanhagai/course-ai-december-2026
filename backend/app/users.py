"""Login and user management. The only module that uses the secret key, which bypasses RLS."""

from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.core import PUBLIC_HEADERS, Admin, User, UserDb, check, first, send, settings
from app.schemas import Login, UserCreate, UserPatch

router = APIRouter(tags=["Users"])


def secret_headers() -> dict:
    return {"apikey": settings.supabase_secret_key.get_secret_value(), "Prefer": "return=representation"}


async def add_user(client: httpx.AsyncClient, email: str, password: str, full_name: str, role: str) -> dict:
    """Callers must already have checked permissions."""
    response = await send(client, "POST", "/auth/v1/admin/users", headers=secret_headers(),
                          json={"email": email, "password": password, "email_confirm": True})
    if not response.is_success:
        raise HTTPException(409, "יצירת המשתמש נכשלה. ייתכן שהמייל כבר קיים או שהסיסמה חלשה")
    user_id = response.json()["id"]
    try:
        return first(check(await send(client, "POST", "/rest/v1/profiles", headers=secret_headers(),
                                      json={"id": user_id, "full_name": full_name, "role": role})))
    except HTTPException:  # do not leave a login without a profile
        await send(client, "DELETE", f"/auth/v1/admin/users/{user_id}", headers=secret_headers())
        raise


@router.post("/auth/login")
async def login(body: Login, request: Request):
    client = request.app.state.supabase
    response = await send(client, "POST", "/auth/v1/token?grant_type=password",
                          headers=PUBLIC_HEADERS, json=body.data())
    if response.status_code == 429:
        raise HTTPException(429, "יותר מדי ניסיונות. יש להמתין מעט")
    if not response.is_success:
        raise HTTPException(401, "המייל או הסיסמה שגויים")
    session = response.json()
    profile = await UserDb(client, session["access_token"]).rpc("me")
    if not profile:
        raise HTTPException(403, "המשתמש אינו פעיל במערכת")
    return {"access_token": session["access_token"], "token_type": "bearer",
            "expires_in": session["expires_in"], "user": profile[0]}


@router.get("/me")
async def me(user: User):
    return user.profile


@router.get("/users")
async def list_users(user: Admin):
    return await user.db.list("profiles", {"order": "full_name"})


@router.post("/users", status_code=201)
async def create_employee(body: UserCreate, request: Request, user: Admin):
    return await add_user(request.app.state.supabase, body.email, body.password, body.full_name, "employee")


@router.patch("/users/{user_id}")
async def update_user(user_id: UUID, body: UserPatch, request: Request, user: Admin):
    """A deactivated user loses access at once: RLS checks is_active on every query."""
    data = body.data()
    if not data:
        raise HTTPException(422, "לא נשלח שדה לעדכון")
    if str(user_id) == user.profile["id"] and data.get("is_active") is False:
        raise HTTPException(409, "אי אפשר להשבית את המשתמש של עצמך")
    return first(check(await send(request.app.state.supabase, "PATCH", "/rest/v1/profiles",
                                  headers=secret_headers(), params={"id": f"eq.{user_id}"}, json=data)))
