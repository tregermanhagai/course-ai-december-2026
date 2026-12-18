import json
import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import business, users
from app.core import PUBLIC_HEADERS, send, settings

logger = logging.getLogger("app")
logger.addHandler(logging.StreamHandler(sys.stdout))
logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(base_url=settings.supabase_url, timeout=15) as client:
        app.state.supabase = client
        yield


app = FastAPI(title="Avi Ginun API", version="1.0.0", lifespan=lifespan)
app.include_router(users.router)
app.include_router(business.router)


@app.middleware("http")
async def log_request(request: Request, call_next):
    """One JSON line per request. No query strings, bodies, tokens or customer details."""
    entry = {"request_id": str(uuid.uuid4()), "method": request.method, "path": request.url.path}
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as error:
        entry["error"] = type(error).__name__
        response = JSONResponse({"detail": "אירעה שגיאה בשרת"}, status_code=500)
    entry["status"] = response.status_code
    entry["duration_ms"] = round((time.perf_counter() - started) * 1000)
    logger.info(json.dumps(entry))
    response.headers["X-Request-ID"] = entry["request_id"]
    return response


# Added last, so it wraps everything above and error answers reach the frontend too.
# No cookies are used: the frontend sends the token in the Authorization header.
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.frontend_origins.split(",") if o.strip()],
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    # The rejected input is left out: it may be a password.
    errors = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": "הנתונים שנשלחו לא תקינים", "errors": errors}, status_code=422)


@app.get("/health", tags=["System"])
async def health(request: Request):
    """Checks that the server and the database are available."""
    response = await send(request.app.state.supabase, "POST", "/rest/v1/rpc/health", headers=PUBLIC_HEADERS, json={})
    if not response.is_success:
        raise HTTPException(503, "מסד הנתונים אינו זמין")
    return {"status": "ok", "database": "ok"}
