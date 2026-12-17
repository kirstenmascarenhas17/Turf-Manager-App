"""Hosted request controls and operations endpoints."""
import logging
import os
import secrets
from time import time
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from starlette.concurrency import run_in_threadpool

from owners import digest, identity, VENUES
from store import bookings, engine, error_reports, request_limits, transaction

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


def hosted():
    return os.getenv("TURF_HOSTED") == "1"


def limit(key, maximum, seconds):
    timestamp = int(time())
    window = timestamp - timestamp % seconds
    upsert = postgres_insert if engine.dialect.name == "postgresql" else sqlite_insert
    with transaction() as db:
        entry = upsert(request_limits).values(bucket=digest(key), window=window, hits=1)
        count = db.scalar(entry.on_conflict_do_update(
            index_elements=["bucket", "window"], set_={"hits": request_limits.c.hits + 1}
        ).returning(request_limits.c.hits))
        if secrets.randbelow(120) == 0:
            db.execute(delete(request_limits).where(request_limits.c.window < timestamp-3600))
    if count > maximum:
        raise HTTPException(429, "Too many requests. Try again shortly.",
                            headers={"Retry-After": str(seconds-timestamp % seconds)})


async def controls(request: Request, next_call):
    request_id = secrets.token_hex(12)
    path = request.url.path
    try:
        if path.startswith("/api/") and hosted():
            if request.method not in ("GET", "HEAD") and path != "/api/razorpay/webhook":
                origin = request.headers.get("origin")
                if origin and origin != public_origin():
                    raise HTTPException(403, "Invalid request origin.")
            client = request.client.host if request.client else "unknown"
            if path.endswith(("/login", "/register", "/phone/start", "/phone/check", "/google", "/google/callback")):
                await run_in_threadpool(limit, "auth:"+client, 20, 600)
            elif request.method == "POST" and path != "/api/razorpay/webhook":
                await run_in_threadpool(limit, "write:"+client, 90, 60)
        response = await next_call(request)
    except HTTPException as error:
        response = JSONResponse({"detail": error.detail}, status_code=error.status_code, headers=error.headers)
    except Exception as error:
        kind = type(error).__name__
        logger.error("Request failed id=%s type=%s", request_id, kind)
        try:
            await run_in_threadpool(record_error, request_id, kind)
        except Exception:
            logger.error("Error report storage unavailable id=%s", request_id)
        response = JSONResponse({"detail": "Something went wrong.", "request_id": request_id}, status_code=500)
    response.headers["X-Request-ID"] = request_id
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if path.startswith("/api/") and path != "/api/health":
        response.headers["Cache-Control"] = "no-store"
    if hosted():
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


def record_error(request_id, kind):
    with transaction() as db:
        db.execute(delete(error_reports).where(error_reports.c.created < int(time())-30*86400))
        db.execute(insert(error_reports).values(id=request_id, created=int(time()), kind=kind))


def public_origin():
    return os.getenv("TURF_PUBLIC_ORIGIN", "").rstrip("/")


@router.get("/api/ready")
def ready():
    try:
        with engine.connect() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Database unavailable.") from None
    return {"ready": True}


@router.get("/api/admin/overview")
def overview(turf_owner: Annotated[str | None, Cookie()] = None):
    user = identity(turf_owner)
    administrators = {email.strip().lower() for email in os.getenv("TURF_ADMIN_EMAILS", "").split(",") if email.strip()}
    if user.role != "owner" or user.actor not in administrators or "@" not in user.actor:
        raise HTTPException(403, "Administrator access required.")
    with engine.connect() as db:
        counts = [dict(venue=name, bookings=db.scalar(select(func.count()).select_from(bookings).where(
            bookings.c.court_id.in_(courts), bookings.c.status.in_(["confirmed", "completed", "no_show"]))))
                  for name, courts in VENUES.values()]
        errors = [dict(row) for row in db.execute(select(error_reports).order_by(
            error_reports.c.created.desc()).limit(30)).mappings()]
    return dict(venues=counts, errors=errors)
