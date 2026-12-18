"""Settings, access to Supabase, and the signed-in user."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment variables first, then backend/.env."""

    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parent.parent / ".env",
                                      env_file_encoding="utf-8-sig", extra="ignore")
    supabase_url: str
    supabase_publishable_key: str
    supabase_secret_key: SecretStr
    # Addresses of the frontend that browsers may call this API from, separated by commas.
    frontend_origins: str = "http://127.0.0.1:5500,http://localhost:5500"


settings = Settings()
PUBLIC_HEADERS = {"apikey": settings.supabase_publishable_key}

# PostgreSQL error code -> (HTTP status, message)
PG_ERRORS = {
    "23503": (409, "הרשומה המקושרת לא קיימת"),
    "23505": (409, "רשומה כזו כבר קיימת"),
    "23514": (422, "הנתונים לא עומדים בכללי המערכת"),
    "23502": (422, "חסר שדה חובה"),
    "22003": (422, "המספר גדול מדי"),
    "42501": (403, "אין לך הרשאה לפעולה הזו"),
}


async def send(client: httpx.AsyncClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
    try:
        response = await client.request(method, path, **kwargs)
    except httpx.TransportError as error:
        raise HTTPException(503, "השירות אינו זמין כרגע") from error
    if response.status_code >= 500:
        raise HTTPException(503, "השירות אינו זמין כרגע")
    return response


def check(response: httpx.Response) -> Any:
    """Return the JSON body, or turn a database error into an HTTP error."""
    if response.is_success:
        return response.json() if response.content else None
    body = response.json()
    code = str(body.get("code", ""))
    if code.startswith("PT"):  # raised by private.fail() in the database
        raise HTTPException(int(code[2:]), body["message"])
    if response.status_code == 401:
        raise HTTPException(401, "יש להתחבר מחדש")
    raise HTTPException(*PG_ERRORS.get(code, (400, "הבקשה לא תקינה")))


class UserDb:
    """Queries run with the user's own token, so RLS applies to all of them."""

    def __init__(self, client: httpx.AsyncClient, token: str):
        self.client = client
        self.headers = {**PUBLIC_HEADERS, "Authorization": f"Bearer {token}", "Prefer": "return=representation"}

    async def call(self, method: str, path: str, **kwargs: Any) -> Any:
        return check(await send(self.client, method, f"/rest/v1/{path}", headers=self.headers, **kwargs))

    async def rpc(self, name: str, args: dict | None = None) -> Any:
        return await self.call("POST", f"rpc/{name}", json=args or {})

    async def list(self, table: str, params: dict) -> list[dict]:
        return await self.call("GET", table, params=params)

    async def get(self, table: str, row_id: Any, select: str = "*") -> dict:
        return first(await self.list(table, {"id": f"eq.{row_id}", "select": select}))

    async def insert(self, table: str, data: dict) -> dict:
        return first(await self.call("POST", table, json=data))

    async def update(self, table: str, row_id: Any, data: dict) -> dict:
        if not data:
            raise HTTPException(422, "לא נשלח שדה לעדכון")
        return first(await self.call("PATCH", table, params={"id": f"eq.{row_id}"}, json=data))


def first(rows: list[dict]) -> dict:
    # A row hidden by RLS looks the same as a row that does not exist.
    if not rows:
        raise HTTPException(404, "הרשומה לא נמצאה")
    return rows[0]


@dataclass
class CurrentUser:
    profile: dict
    db: UserDb


bearer = HTTPBearer(auto_error=False, description="access_token from /auth/login")


async def current_user(request: Request,
                       token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> CurrentUser:
    if token is None:
        raise HTTPException(401, "יש להתחבר למערכת")
    db = UserDb(request.app.state.supabase, token.credentials)
    try:
        rows = await db.rpc("me")  # Supabase verifies the token before running this
    except HTTPException as error:
        if error.status_code == 503:
            raise
        raise HTTPException(401, "יש להתחבר מחדש") from error
    if not rows:
        raise HTTPException(403, "המשתמש אינו פעיל במערכת")
    return CurrentUser(rows[0], db)


async def admin_user(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if user.profile["role"] != "admin":
        raise HTTPException(403, "הפעולה מותרת למנהל בלבד")
    return user


User = Annotated[CurrentUser, Depends(current_user)]
Admin = Annotated[CurrentUser, Depends(admin_user)]
