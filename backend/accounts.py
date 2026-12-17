import os
import secrets
from time import time
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from owners import digest, password_hash
from store import bookings, memberships, players, player_sessions, profiles, transaction

router = APIRouter(prefix="/api/player")
Session = Annotated[str | None, Cookie(alias="turf_player")]
LIFETIME = 7 * 86400


class Details(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    position: Literal["Any", "Goalkeeper", "Defender", "Midfielder", "Forward"] = "Any"


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    password: str = Field(min_length=12, max_length=128)


class Registration(Credentials, Details):
    pass


def current(db, cookie):
    if not cookie:
        return None
    return db.scalar(select(player_sessions.c.profile_id).where(
        player_sessions.c.digest == digest(cookie), player_sessions.c.expires > int(time())
    ))


def start(db, response, profile_id, previous):
    value = secrets.token_urlsafe(32)
    db.execute(delete(player_sessions).where(
        (player_sessions.c.expires <= int(time())) | (player_sessions.c.digest == digest(previous))
    ))
    db.execute(insert(player_sessions).values(
        digest=digest(value), profile_id=profile_id, expires=int(time()) + LIFETIME
    ))
    response.set_cookie("turf_player", value, httponly=True, samesite="lax", max_age=LIFETIME,
                        secure=os.getenv("TURF_HOSTED") == "1", path="/api")


@router.post("/register", status_code=204)
def register(body: Registration, response: Response, cookie: Session = None):
    salt = secrets.token_hex(16)
    encoded = salt + ":" + password_hash(body.password, salt)
    try:
        with transaction() as db:
            profile_id = db.execute(insert(profiles).values(
                username=body.username.lower(), password_hash=encoded, name=body.name, position=body.position
            )).inserted_primary_key[0]
            start(db, response, profile_id, cookie)
    except IntegrityError:
        raise HTTPException(409, "That username is taken.")


@router.post("/login", status_code=204)
def sign_in(body: Credentials, response: Response, cookie: Session = None):
    with transaction() as db:
        row = db.execute(select(profiles).where(profiles.c.username == body.username.lower())).first()
    salt, expected = row.password_hash.split(":") if row and row.password_hash else ("00" * 16, "")
    if not secrets.compare_digest(password_hash(body.password, salt), expected):
        raise HTTPException(401, "Check your username and password.")
    with transaction() as db:
        start(db, response, row.id, cookie)


@router.post("/logout", status_code=204)
def sign_out(response: Response, cookie: Session = None):
    with transaction() as db:
        db.execute(delete(player_sessions).where(player_sessions.c.digest == digest(cookie)))
    response.delete_cookie("turf_player", path="/api")


@router.post("/profile", status_code=204)
def edit(body: Details, cookie: Session = None):
    with transaction() as db:
        uid = current(db, cookie)
        if not uid:
            raise HTTPException(401, "Please sign in again.")
        db.execute(update(profiles).where(profiles.c.id == uid).values(name=body.name, position=body.position))


@router.get("/me")
def me(response: Response, cookie: Session = None):
    response.headers["Cache-Control"] = "private, no-store"
    if not cookie:
        return None
    with transaction() as db:
        uid = current(db, cookie)
        if not uid:
            return None
        profile = db.execute(select(profiles).where(profiles.c.id == uid)).one()
        rows = db.execute(select(bookings.c.share_token, bookings.c.manager_token, memberships.c.managing,
                                 players.c.token).select_from(memberships.join(bookings).outerjoin(
                                     players, players.c.id == memberships.c.player_id
                                 )).where(memberships.c.profile_id == uid))
        return dict(username=profile.username, name=profile.name, position=profile.position, games={
            row.share_token: dict(manager=row.manager_token if row.managing else None, player=row.token)
            for row in rows
        })


def link_booking(db, cookie, booking_id, player_id):
    uid = current(db, cookie)
    if uid:
        db.execute(insert(memberships).values(profile_id=uid, booking_id=booking_id,
                                              player_id=player_id, managing=1))


def link_rsvp(db, uid, booking_id, player_id):
    if not uid:
        return
    condition = (memberships.c.profile_id == uid) & (memberships.c.booking_id == booking_id)
    existing = db.execute(select(memberships).where(condition)).first()
    if existing:
        if existing.player_id and existing.player_id != player_id:
            raise HTTPException(409, "Reopen the game to use your existing RSVP.")
        db.execute(update(memberships).where(condition).values(player_id=player_id))
    else:
        db.execute(insert(memberships).values(profile_id=uid, booking_id=booking_id,
                                              player_id=player_id, managing=0))
