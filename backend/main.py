import accounts
import production
import provider_auth
import intelligence
from store import availability, ratings, results, private_matches, match_passes
import csv
import io
import gateway
import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from time import time
from typing import Annotated, Literal

from fastapi import Cookie, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from roster import vacancies, update_queue
from store import activity, arrivals, invites, series
from worker import schedule
from store import gateway_events, orders, reminders
from owners import audit, identity, VENUES, login, pitch_ids, require_owner, revoke
from store import policies, rules, IST, bookings, courts, engine, ledger, players, prepare_sqlite, ensure_calendar, slots, transaction

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Key = Annotated[str, StringConstraints(min_length=16, max_length=80)]
ACTIVE = ("held", "confirmed", "blocked", "completed", "no_show")
DEMO_OTP = "123456"
HOLD_SECONDS = 10 * 60


def now():
    return int(time())


@asynccontextmanager
async def lifespan(_):
    if production.hosted() and not production.public_origin().startswith("https://"):
        raise RuntimeError("Set TURF_PUBLIC_ORIGIN to the public HTTPS origin.")
    if os.getenv("TURF_HOSTED") == "1" and engine.dialect.name != "postgresql":
        raise RuntimeError("Hosted demos require a PostgreSQL DATABASE_URL.")
    if engine.dialect.name == "sqlite":
        prepare_sqlite()
    ensure_calendar(datetime.now(IST).date())
    yield


app = FastAPI(title="Turf Manager", lifespan=lifespan)
app.include_router(accounts.router)
app.include_router(provider_auth.router)
app.include_router(production.router)
app.middleware("http")(production.controls)


class OwnerLogin(BaseModel):
    pin: str = Field(default="", max_length=64)
    email: str = Field(default="", max_length=160)
    password: str = Field(default="", max_length=256)


class Reservation(BaseModel):
    slot_id: int
    name: Name
    phone: Annotated[str, StringConstraints(pattern=r"^[6-9][0-9]{9}$")]
    otp: Annotated[str, StringConstraints(pattern=r"^(?:[0-9]{6})?$")] = ""
    playing: bool = True
    private: bool = False
    expected_total: int | None = None
    request_key: Key


class RSVP(BaseModel):
    name: Name
    status: Literal["in", "out", "waiting"]
    substitute: Key | None = None
    player_token: Key | None = None


class Payment(BaseModel):
    event_key: Key
    player_token: Key | None = None
    expected_amount: int | None = None


class PitchPrice(BaseModel):
    evening_rupees: int | None = Field(default=None, ge=100, le=50000)
    free_hours: int = Field(default=24, ge=0, le=168)
    hourly_rupees: Annotated[int, Field(ge=100, le=50000)]


class SlotChange(BaseModel):
    action: Literal["block", "unblock", "complete", "no_show", "cancel", "manual"]
    organizer: Name | None = None


def fail(code, message):
    raise HTTPException(code, message)


def token():
    return secrets.token_urlsafe(32)


def equal_secret(value, expected):
    return bool(value and secrets.compare_digest(value.encode(), expected.encode()))


def one(connection, query, message):
    result = connection.execute(query).mappings().first()
    if result is None:
        fail(404, message)
    return result


def insert_id(connection, table, **values):
    return connection.execute(insert(table).values(**values)).inserted_primary_key[0]


def lock_slot(connection, slot_id):
    return one(
        connection,
        select(slots).where(slots.c.id == slot_id).with_for_update(),
        "Slot not found.",
    )


def expire(connection, slot_id):
    connection.execute(
        update(bookings)
        .where(bookings.c.slot_id == slot_id, bookings.c.status == "held", bookings.c.expires <= now())
        .values(status="expired")
    )


def slot_booking(connection, slot_id):
    return connection.execute(
        select(bookings).where(bookings.c.slot_id == slot_id, bookings.c.status.in_(ACTIVE))
    ).mappings().first()


def get_booking(connection, share_token):
    return one(connection, select(bookings).where(bookings.c.share_token == share_token), "Game link not found.")


def lock_booking(connection, share_token):
    before = get_booking(connection, share_token)
    lock_slot(connection, before["slot_id"])
    expire(connection, before["slot_id"])
    return get_booking(connection, share_token)


def get_court(connection, court_id):
    return one(connection, select(courts).where(courts.c.id == court_id), "Pitch not found.")


def received(connection, booking_id):
    return connection.execute(
        select(ledger).where(ledger.c.booking_id == booking_id)
    ).mappings().all()


def split_shares(total, participant_ids):
    if not participant_ids:
        return {}
    share, remainder = divmod(total, len(participant_ids))
    return {
        player_id: share + int(position < remainder)
        for position, player_id in enumerate(participant_ids)
    }


def cancellation_window(connection, booking):
    hours = connection.scalar(select(policies.c.free_hours).where(policies.c.booking_id == booking["id"]))
    return 24 if hours is None else hours


def net_amount(entry):
    return -entry["amount"] if entry["kind"] == "refund" else entry["amount"]


def is_private(db, booking):
    return db.scalar(select(private_matches.c.booking_id).where(private_matches.c.booking_id == booking["id"]))


def valid_pass(db, booking, invitation):
    return bool(invitation and db.scalar(select(match_passes.c.digest).where(
        match_passes.c.digest == accounts.digest(invitation), match_passes.c.booking_id == booking["id"],
        match_passes.c.expires > now())))


def game_view(connection, booking, manager=None, viewer=None, invitation=None):
    managing = equal_secret(manager, booking["manager_token"])
    private = bool(is_private(connection, booking))
    if private and not managing:
        known = viewer and connection.scalar(select(players.c.id).where(
            players.c.booking_id == booking["id"], players.c.token == viewer))
        if not known and not valid_pass(connection, booking, invitation):
            fail(404, "Private match invitation required.")
    if booking["status"] in ("held", "expired", "blocked") and not managing:
        fail(404, "This game link is not available yet.")
    court = get_court(connection, booking["court_id"])
    available, offers, invite = 0, {}, None
    if booking["status"] == "confirmed" and booking["starts"] > now():
        available, offers, invite = vacancies(connection, booking, court["capacity"], now())
    roster = connection.execute(
        select(players).where(players.c.booking_id == booking["id"]).order_by(players.c.id)
    ).mappings().all()
    confirmed = [player["id"] for player in roster if player["status"] == "in"]
    shares = split_shares(booking["total"], confirmed) if booking["status"] != "cancelled" else {}
    entries = received(connection, booking["id"])
    balances = {}
    for entry in entries:
        player_id = entry["player_id"]
        balances[player_id] = balances.get(player_id, 0) + net_amount(entry)

    def public_player(player):
        player_id = player["id"]
        share = shares.get(player_id, 0)
        paid = balances.get(player_id, 0)
        return {
            "offer": offers.get(player_id), "name": player["name"], "status": player["status"], "share": share, "paid": paid,
            "balance": share - paid, "organizer": bool(player["organizer"]),
        }

    own = next((player for player in roster if equal_secret(viewer, player["token"])), None)
    if own is None and managing:
        own = next((player for player in roster if player["organizer"]), None)
    return {
        "venue": next(name for name, ids in VENUES.values() if court["id"] in ids),
        "key": booking["share_token"], "status": booking["status"], "starts": booking["starts"],
        "ends": booking["ends"], "expires": booking["expires"], "pitch": court["name"],
        "gateway": gateway.enabled(),
        "free_hours": cancellation_window(connection, booking),
        "capacity": court["capacity"], "total": booking["total"], "advance": booking["advance"],
        "received": sum(net_amount(entry) for entry in entries),
        "unassigned_credit": balances.get(None, 0) if managing else None,
        "series": bool(managing and connection.scalar(select(series.c.root).where(series.c.booking_id == booking["id"]))),
        "available": available, "waiting": len(offers),
        "substitute": invite.code if managing and invite else None,
        "count": len(confirmed), "manage": managing, "private": private,
        "ended": booking["ends"] <= now(), "upcoming": booking["starts"] > now(),
        "rsvp_open": booking["status"] == "confirmed" and booking["starts"] > now(),
        "settlements": [
            {"kind": entry["kind"], "amount": net_amount(entry)}
            for entry in entries
        ] if managing else None,
        "roster": [public_player(player) for player in roster] if managing else None,
        "player": public_player(own) if own else None,
        "player_token": own["token"] if own and managing and own["organizer"] else None,
    }


def quote(court, start, rule):
    evening = rule.evening_price if rule else None
    peak = datetime.fromtimestamp(start, IST).hour >= 18
    return {
        "base_price": court["price"], "evening_price": evening,
        "price": evening if peak and evening else court["price"],
        "free_hours": rule.free_hours if rule else 24,
    }


def slot_views(connection, venue, owner=False):
    midnight = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = connection.execute(
        select(slots, courts.c.name.label("pitch"), courts.c.price, courts.c.capacity)
        .join(courts, courts.c.id == slots.c.court_id)
        .where(courts.c.id.in_(pitch_ids(venue)), slots.c.starts >= int(midnight.timestamp())).order_by(slots.c.starts, courts.c.id)
    ).mappings().all()
    settings = {row.court_id: row for row in connection.execute(select(rules))}
    current = now()
    active = connection.execute(
        select(bookings).where(
            bookings.c.court_id.in_(pitch_ids(venue)),
            bookings.c.status.in_(ACTIVE),
            (bookings.c.status != "held") | (bookings.c.expires > current),
        )
    ).mappings().all()
    by_slot = {item["slot_id"]: item for item in active}
    totals = {}
    if owner:
        scoped_ledger = select(ledger).join(bookings).where(bookings.c.court_id.in_(pitch_ids(venue)))
        for item in connection.execute(scoped_ledger).mappings():
            totals[item["booking_id"]] = totals.get(item["booking_id"], 0) + net_amount(item)
    response = []
    for row in rows:
        booking = by_slot.get(row["id"])
        status = booking["status"] if booking else ("past" if row["starts"] <= current else "open")
        item = {**row, **quote(row, row["starts"], settings.get(row["court_id"])), "venue": VENUES[venue][0], "status": status, "ended": row["ends"] <= current}
        if owner and booking:
            item.update(
                cancellable=booking["starts"] > current, booking_total=booking["total"], received=totals.get(booking["id"], 0),
                organizer=booking["organizer"],
                game_key=booking["share_token"] if status == "confirmed" else None,
            )
        response.append(item)
    return response


@app.get("/api/health")
def health():
    return {"database": engine.dialect.name, "mode": "hosted-demo" if os.getenv("TURF_HOSTED") == "1" else "local-demo"}


@app.get("/api/slots")
def public_slots(venue: str = "five-yard"):
    ensure_calendar(datetime.now(IST).date())
    with engine.connect() as connection:
        return slot_views(connection, venue)


@app.post("/api/owner/login", status_code=204)
def owner_login(body: OwnerLogin, response: Response):
    value = login(body.email, body.password, body.pin)
    response.set_cookie("turf_owner", value, httponly=True, samesite="strict",
                        secure=os.getenv("TURF_HOSTED") == "1", max_age=28800)


@app.post("/api/owner/logout", status_code=204)
def owner_logout(response: Response, turf_owner: Annotated[str | None, Cookie()] = None):
    revoke(turf_owner)
    response.delete_cookie("turf_owner")


@app.get("/api/owner/slots")
def owner_slots(turf_owner: Annotated[str | None, Cookie()] = None):
    user = identity(turf_owner)
    venue = user.venue
    ensure_calendar(datetime.now(IST).date())
    with engine.connect() as connection:
        rows = slot_views(connection, venue, owner=True)
        for row in rows:
            row["role"] = user.role
            if user.role == "staff":
                row.pop("received", None)
                row.pop("booking_total", None)
        return rows


Session = Annotated[str | None, Cookie()]


@app.get("/api/owner/report")
def report(turf_owner: Session = None, download: bool = False):
    venue = require_owner(turf_owner)
    start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=27)
    stop = start + timedelta(days=35)
    with engine.connect() as db:
        calendar = db.execute(select(slots).where(
            slots.c.court_id.in_(pitch_ids(venue)), slots.c.starts >= start.timestamp(),
            slots.c.starts < stop.timestamp()
        ).order_by(slots.c.starts)).all()
        buckets = {}
        slot_keys = {}
        for slot in calendar:
            moment = datetime.fromtimestamp(slot.starts, IST)
            key = (moment.strftime("%a"), moment.strftime("%H:%M"))
            slot_keys[slot.id] = key
            row = buckets.setdefault(key, dict(day=key[0], hour=key[1], slots=0, booked=0,
                                               cancelled=0, no_shows=0, net_paise=0))
            row["slots"] += 1
        for booking in db.execute(select(bookings).where(bookings.c.slot_id.in_(list(slot_keys)))):
            row = buckets[slot_keys[booking.slot_id]]
            if booking.status == "blocked":
                row["slots"] -= 1
            elif booking.status in ("confirmed", "completed", "no_show"):
                row["booked"] += 1
                row["no_shows"] += int(booking.status == "no_show")
            elif booking.status == "cancelled" and booking.total:
                row["cancelled"] += 1
        for entry in db.execute(select(ledger, bookings.c.slot_id).join(bookings).where(
            bookings.c.slot_id.in_(list(slot_keys))
        )).mappings():
            buckets[slot_keys[entry["slot_id"]]]["net_paise"] += net_amount(entry)
    rows = list(buckets.values())
    for row in rows:
        row["occupancy_pct"] = round(100 * row["booked"] / row["slots"], 1) if row["slots"] else 0
    if not download:
        return rows
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["day", "hour", "slots", "booked", "occupancy_pct",
                                               "cancelled", "no_shows", "net_paise"])
    writer.writeheader()
    writer.writerows(rows)
    return Response(output.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="turf-demo-revenue.csv"'
    })


@app.get("/api/owner/activity")
def activity_log(turf_owner: Session = None):
    venue = require_owner(turf_owner)
    with engine.connect() as db:
        return [dict(row) for row in db.execute(select(activity).where(
            activity.c.venue == venue
        ).order_by(activity.c.id.desc()).limit(100)).mappings()]


@app.get("/api/checkin/{key}")
def attendance(key: str, turf_owner: Session = None):
    user = identity(turf_owner)
    with engine.connect() as db:
        booking = get_booking(db, key)
        if booking["court_id"] not in pitch_ids(user.venue):
            fail(404, "Game not found.")
        rows = db.execute(select(players.c.id, players.c.name, arrivals.c.created).outerjoin(arrivals).where(
            players.c.booking_id == booking["id"], players.c.status == "in"
        ).order_by(players.c.id))
        return {"pitch": get_court(db, booking["court_id"])["name"], "starts": booking["starts"],
                "status": booking["status"], "players": [dict(row) for row in rows.mappings()]}


@app.post("/api/checkin/{key}/{player_id}", status_code=204)
def arrive(key: str, player_id: int, turf_owner: Session = None):
    user = identity(turf_owner)
    with transaction() as db:
        booking = lock_booking(db, key)
        if booking["court_id"] not in pitch_ids(user.venue):
            fail(404, "Game not found.")
        if booking["status"] != "confirmed" or booking["ends"] <= now():
            fail(409, "Check-in is closed.")
        player = one(db, select(players).where(players.c.id == player_id,
                     players.c.booking_id == booking["id"], players.c.status == "in"), "Player not found.")
        if not db.scalar(select(arrivals.c.created).where(arrivals.c.player_id == player_id)):
            db.execute(insert(arrivals).values(player_id=player_id, created=now()))
            audit(db, user, f"Checked in {player['name']} · slot {booking['slot_id']}")


@app.get("/api/owner/reminders")
def reminder_log(turf_owner: Annotated[str | None, Cookie()] = None):
    venue = require_owner(turf_owner)
    with engine.connect() as db:
        return [dict(row) for row in db.execute(
            select(reminders, bookings.c.organizer, bookings.c.starts)
            .join(bookings).where(bookings.c.court_id.in_(pitch_ids(venue)))
            .order_by(reminders.c.due.desc()).limit(50)
        ).mappings()]


@app.post("/api/owner/pitches/{court_id}/price", status_code=204)
def set_pitch_price(court_id: int, body: PitchPrice, turf_owner: Annotated[str | None, Cookie()] = None):
    venue = require_owner(turf_owner)
    user = identity(turf_owner)
    with transaction() as connection:
        audit(connection, user, f"Pitch {court_id} · rate ₹{body.hourly_rupees}, evening ₹{body.evening_rupees or body.hourly_rupees}, cutoff {body.free_hours}h")
        changed = connection.execute(
            update(courts).where(courts.c.id == court_id, courts.c.id.in_(pitch_ids(venue))).values(price=body.hourly_rupees * 100)
        )
        if changed.rowcount != 1:
            fail(404, "Pitch not found.")
        connection.execute(delete(rules).where(rules.c.court_id == court_id))
        connection.execute(insert(rules).values(
            court_id=court_id, evening_price=body.evening_rupees * 100 if body.evening_rupees else None,
            free_hours=body.free_hours,
        ))


def create_booking(connection, slot, status, organizer, **values):
    court = get_court(connection, slot["court_id"])
    rule = connection.execute(select(rules).where(rules.c.court_id == court["id"])).first()
    rate = quote(court, slot["starts"], rule)
    total = 0 if status == "blocked" else rate["price"]
    booking_id = insert_id(
        connection, bookings, total=total, advance=total // 4 if status == "held" else 0, slot_id=slot["id"], court_id=slot["court_id"],
        starts=slot["starts"], ends=slot["ends"], status=status, organizer=organizer,
        share_token=token(), manager_token=token(), **values,
    )
    connection.execute(insert(policies).values(booking_id=booking_id, free_hours=rate["free_hours"]))
    if status == "confirmed":
        schedule(connection, {"id": booking_id, "starts": slot["starts"]})
    return booking_id


@app.post("/api/owner/slots/{slot_id}", status_code=204)
def change_slot(slot_id: int, body: SlotChange, turf_owner: Annotated[str | None, Cookie()] = None):
    user = identity(turf_owner)
    venue = user.venue
    if user.role == "staff" and body.action not in ("manual", "complete", "no_show"):
        fail(403, "Only owners can block or cancel slots.")
    with transaction() as connection:
        audit(connection, user, f"{body.action} · slot {slot_id}")
        slot = lock_slot(connection, slot_id)
        if slot["court_id"] not in pitch_ids(venue):
            fail(404, "Slot not found.")
        expire(connection, slot_id)
        existing = slot_booking(connection, slot_id)
        if body.action in ("block", "manual"):
            if existing or slot["starts"] <= now():
                fail(409, "Only future open slots can be changed.")
            if body.action == "manual" and not body.organizer:
                fail(422, "Enter an organizer name for a manual booking.")
            is_block = body.action == "block"
            create_booking(
                connection, slot, "blocked" if is_block else "confirmed",
                body.organizer or "Owner block",
            )
            return
        allowed_status, new_status = {
            "unblock": ("blocked", "cancelled"),
            "complete": ("confirmed", "completed"),
            "no_show": ("confirmed", "no_show"),
            "cancel": ("confirmed", "cancelled"),
        }[body.action]
        if not existing or existing["status"] != allowed_status:
            fail(409, "That action is no longer available for this slot.")
        if body.action in ("complete", "no_show") and slot["ends"] > now():
            fail(409, "This session has not ended yet.")
        if body.action == "cancel":
            cancel_booking(connection, existing)
            return
        connection.execute(update(bookings).where(bookings.c.id == existing["id"]).values(status=new_status))


def cancel_booking(connection, existing):
    if existing["starts"] <= now():
        fail(409, "Kick-off has passed.")
    if connection.scalar(select(orders.c.id).where(orders.c.booking_id == existing["id"])):
        fail(409, "Review this test gateway order and refunds in Razorpay before cancellation.")
    free = existing["starts"] - now() >= 3600 * cancellation_window(connection, existing)
    for entry in received(connection, existing["id"]):
        if entry["kind"] == "share" or (free and entry["kind"] == "advance"):
            insert_id(connection, ledger, booking_id=existing["id"], player_id=entry["player_id"],
                      kind="refund", amount=entry["amount"], event_key="refund-" + str(entry["id"]))
    connection.execute(update(bookings).where(bookings.c.id == existing["id"]).values(status="cancelled"))


class Repeat(BaseModel):
    weeks: int = Field(ge=1, le=4)
    prices: list[int] | None = None
    duplicate: bool = False


def managed(db, key, secret):
    booking = get_booking(db, key)
    if not equal_secret(secret, booking["manager_token"]):
        fail(403, "Organizer access required.")
    return booking


@app.post("/api/games/{key}/repeat")
def repeat(key: str, body: Repeat, manager: Annotated[str, Header(alias="X-Game-Manager")], cookie: accounts.Session = None):
    with transaction() as db:
        original = lock_booking(db, key)
        managed(db, key, manager)
        if original["status"] != "confirmed" or original["starts"] <= now():
            fail(409, "Choose an upcoming confirmed match.")
        if gateway.enabled():
            fail(409, "Weekly checkout is available in simulated payment mode.")
        court = get_court(db, original["court_id"])
        rule = db.execute(select(rules).where(rules.c.court_id == court["id"])).first()
        preview = []
        selected = []
        for week in range(1, body.weeks + 1):
            start = original["starts"] + week * 604800
            slot = db.execute(select(slots).where(
                slots.c.court_id == court["id"], slots.c.starts == start
            ).with_for_update()).mappings().first()
            if slot:
                expire(db, slot["id"])
            free = bool(slot and not slot_booking(db, slot["id"]))
            preview.append({"starts": start, "open": free, "price": quote(court, start, rule)["price"]})
            if free:
                selected.append(slot)
        if body.prices is None:
            return preview
        if len(selected) != body.weeks or body.prices != [row["price"] for row in preview]:
            fail(409, "Dates or rates changed. Preview again.")
        root = db.scalar(select(series.c.root).where(series.c.booking_id == original["id"]))
        if not root and not body.duplicate:
            root = original["id"]
            db.execute(insert(series).values(booking_id=root, root=root))
        playing = db.scalar(select(players.c.id).where(
            players.c.booking_id == original["id"], players.c.organizer == 1, players.c.status == "in"
        ))
        games = []
        for slot, price in zip(selected, body.prices):
            identifier = create_booking(db, slot, "held", original["organizer"])
            row = db.execute(select(bookings).where(bookings.c.id == identifier)).mappings().one()
            if row["total"] != price:
                fail(409, "Rates changed. Preview again.")
            player_id = None
            if playing:
                player_id = insert_id(db, players, booking_id=identifier, name=original["organizer"],
                                      token=token(), status="in", organizer=1)
            insert_id(db, ledger, booking_id=identifier, player_id=player_id, amount=row["advance"],
                      event_key=token(), kind="advance")
            confirm(db, row)
            if not body.duplicate:
                db.execute(insert(series).values(booking_id=identifier, root=root))
            if is_private(db, original):
                db.execute(insert(private_matches).values(booking_id=identifier))
            accounts.link_booking(db, cookie, identifier, player_id)
            games.append({"key": row["share_token"], "manager": row["manager_token"]})
        return games


@app.post("/api/games/{key}/cancel", status_code=204)
def cancel_dates(key: str, manager: Annotated[str, Header(alias="X-Game-Manager")], following: bool = False):
    with transaction() as db:
        original = lock_booking(db, key)
        managed(db, key, manager)
        if original["status"] != "confirmed":
            fail(409, "This booking is no longer confirmed.")
        root = db.scalar(select(series.c.root).where(series.c.booking_id == original["id"]))
        cancel_booking(db, original)
        if following and root:
            later = db.scalars(select(bookings.c.share_token).join(
                series, bookings.c.id == series.c.booking_id
            ).where(series.c.root == root, bookings.c.starts > original["starts"]).order_by(bookings.c.starts)).all()
            for share in later:
                booking = lock_booking(db, share)
                if booking["status"] == "confirmed":
                    cancel_booking(db, booking)


@app.post("/api/demo/player")
def sample_match():
    if production.hosted():
        fail(404, "The sample booking is available in the local demo.")
    if os.getenv("TURF_HOSTED") == "1" or gateway.enabled():
        fail(403, "Use a shared game link or launch the local demo.")
    ensure_calendar(datetime.now(IST).date())
    with transaction() as db:
        tomorrow = datetime.now(IST).date() + timedelta(days=1)
        start = int(datetime(tomorrow.year, tomorrow.month, tomorrow.day, 18, tzinfo=IST).timestamp())
        candidates = db.scalars(select(slots.c.id).where(
            slots.c.court_id == 1, slots.c.starts >= start
        ).order_by(slots.c.starts).limit(8)).all()
        for slot_id in candidates:
            slot = lock_slot(db, slot_id)
            expire(db, slot_id)
            existing = slot_booking(db, slot_id)
            if existing:
                if existing["status"] == "confirmed" and (existing["request_key"] or "").startswith("sample:"):
                    return {"key": existing["share_token"]}
                continue
            identifier = create_booking(db, slot, "confirmed", "Demo squad", request_key="sample:" + token())
            for name in ("Sam", "Alex", "Dev", "Mia", "Isha", "Jay", "Tara", "Raj", "Adi"):
                insert_id(db, players, booking_id=identifier, token=token(), name=name, status="in")
            return {"key": db.scalar(select(bookings.c.share_token).where(bookings.c.id == identifier))}
        fail(409, "No free sample slots. Restart the temporary walkthrough.")


@app.post("/api/reservations")
def reserve(body: Reservation, cookie: accounts.Session = None):
    if body.request_key.startswith("sample:"):
        fail(422, "Reserved request key.")
    if not production.hosted() and not equal_secret(body.otp, DEMO_OTP):
        fail(403, "Use the six-digit local demo verification code.")
    try:
        with transaction() as connection:
            if production.hosted() and not provider_auth.verified_phone(connection, cookie, body.phone):
                fail(403, "Verify your mobile number before booking.")
            slot = lock_slot(connection, body.slot_id)
            expire(connection, body.slot_id)
            previous = connection.execute(
                select(bookings).where(bookings.c.request_key == body.request_key)
            ).mappings().first()
            if previous:
                if production.hosted() and not connection.scalar(select(accounts.memberships.c.profile_id).where(
                    accounts.memberships.c.booking_id == previous["id"], accounts.memberships.c.managing == 1,
                    accounts.memberships.c.profile_id == accounts.current(connection, cookie)
                )):
                    fail(409, "This reservation request is already in use.")
                if previous["slot_id"] != body.slot_id or previous["organizer"] != body.name:
                    fail(409, "This request key belongs to another reservation.")
                return {"key": previous["share_token"], "manager": previous["manager_token"]}
            if slot["starts"] <= now() or slot_booking(connection, body.slot_id):
                fail(409, "This slot is no longer open. Choose another time.")
            booking_id = create_booking(
                connection, slot, "held", body.name,
                expires=now() + HOLD_SECONDS, request_key=body.request_key,
            )
            if body.expected_total is not None:
                total = connection.scalar(select(bookings.c.total).where(bookings.c.id == booking_id))
                if body.expected_total != total:
                    fail(409, "The rate changed. Refresh availability and check the new price.")
            player_id = None
            if body.playing:
                player_id = insert_id(connection, players, booking_id=booking_id, name=body.name,
                          token=token(), status="in", organizer=1)
            if body.private:
                connection.execute(insert(private_matches).values(booking_id=booking_id))
            accounts.link_booking(connection, cookie, booking_id, player_id)
            result = one(connection, select(bookings).where(bookings.c.id == booking_id), "Reservation not found.")
            return {"key": result["share_token"], "manager": result["manager_token"]}
    except IntegrityError:
        fail(409, "This slot or reservation request is already taken.")


@app.get("/api/games/{share_token}")
def game(
    share_token: str,
    manager: Annotated[str | None, Header(alias="X-Game-Manager")] = None,
    viewer: Annotated[str | None, Header(alias="X-Game-Player")] = None,
    invitation: Annotated[Key | None, Header(alias="X-Match-Invite")] = None,
):
    with transaction() as connection:
        booking = lock_booking(connection, share_token)
        return game_view(connection, booking, manager, viewer, invitation)


@app.post("/api/games/{share_token}/substitute")
def substitute(share_token: str, manager: Annotated[str, Header(alias="X-Game-Manager")]):
    with transaction() as db:
        booking = lock_booking(db, share_token)
        if not equal_secret(manager, booking["manager_token"]):
            fail(403, "Organizer access required.")
        if is_private(db, booking):
            fail(409, "Use the private invitation for this match.")
        view = game_view(db, booking, manager)
        if not view["available"]:
            fail(409, "No unreserved spot available.")
        code = view["substitute"] or token()
        if not view["substitute"]:
            db.execute(insert(invites).values(booking_id=booking["id"], code=code,
                                              expires=min(booking["starts"], now() + 900)))
        return {"code": code}


@app.post("/api/games/{share_token}/rsvp")
def rsvp(share_token: str, body: RSVP, cookie: accounts.Session = None,
         invitation: Annotated[Key | None, Header(alias="X-Match-Invite")] = None):
    with transaction() as connection:
        booking = lock_booking(connection, share_token)
        if booking["status"] != "confirmed" or booking["starts"] <= now():
            fail(409, "RSVPs are closed for this booking.")
        court = get_court(connection, booking["court_id"])
        available, offers, invite = vacancies(connection, booking, court["capacity"], now())
        result = connection.execute(
            select(players).where(players.c.booking_id == booking["id"])
        ).mappings().all()
        existing = next((row for row in result if equal_secret(body.player_token, row["token"])), None)
        if body.player_token and not existing:
            fail(403, "That player session is invalid.")
        if is_private(connection, booking) and not existing and not valid_pass(connection, booking, invitation):
            fail(404, "Private match invitation required.")
        already_in = existing and existing["status"] == "in"
        offered = existing and offers.get(existing["id"], {}).get("expires")
        if body.substitute:
            if not invite or not equal_secret(body.substitute, invite.code) or already_in or body.status != "in":
                fail(409, "This substitute link cannot be claimed.")
            connection.execute(delete(invites).where(invites.c.booking_id == booking["id"]))
        if body.status == "waiting" and (already_in or available or offered):
            fail(409, "Check the latest roster and confirm your place.")
        if body.status == "in" and not (available or offered or already_in):
            fail(409, "This game is full. Join the waitlist.")
        player_token = existing["token"] if existing else token()
        if existing:
            connection.execute(
                update(players).where(players.c.id == existing["id"]).values(name=body.name, status=body.status)
            )
        else:
            insert_id(connection, players, booking_id=booking["id"], name=body.name,
                      token=player_token, status=body.status, organizer=0)
        player_id = connection.scalar(select(players.c.id).where(players.c.token == player_token))
        uid = accounts.current(connection, cookie)
        if existing:
            owner = connection.scalar(select(accounts.memberships.c.profile_id).where(
                accounts.memberships.c.player_id == player_id))
            if owner and owner != uid:
                fail(403, "Sign in to the original player account.")
        accounts.link_rsvp(connection, uid, booking["id"], player_id)
        update_queue(connection, player_id, body.status, offers)
        if body.status != "in" and connection.scalar(select(arrivals.c.created).where(arrivals.c.player_id == player_id)):
            fail(409, "Already checked in.")
        vacancies(connection, booking, court["capacity"], now())
        return {"player_token": player_token}


@app.post("/api/games/{share_token}/payments")
def payment(
    share_token: str, body: Payment,
    manager: Annotated[str | None, Header(alias="X-Game-Manager")] = None,
):
    try:
        with transaction() as connection:
            booking = lock_booking(connection, share_token)
            managing = equal_secret(manager, booking["manager_token"])
            if body.player_token:
                participant = one(
                    connection, select(players).where(
                        players.c.token == body.player_token, players.c.booking_id == booking["id"],
                    ), "Player session not found.",
                )
                player_id = participant["id"]
                kind = "share"
            elif managing:
                player_id = connection.scalar(select(players.c.id).where(
                    players.c.booking_id == booking["id"], players.c.organizer == 1,
                ))
                kind = "advance"
            else:
                fail(403, "Open checkout from your booking or player session.")
            previous = connection.execute(
                select(ledger).where(ledger.c.event_key == body.event_key)
            ).mappings().first()
            if previous:
                if (previous["booking_id"], previous["player_id"], previous["kind"]) != (booking["id"], player_id, kind):
                    fail(409, "This event key belongs to another payment.")
                return Response(status_code=204)
            if kind == "advance":
                if booking["status"] != "held" or booking["starts"] <= now():
                    fail(409, "This hold is no longer payable.")
                amount = booking["advance"]
            else:
                if booking["status"] != "confirmed" or booking["starts"] <= now():
                    fail(409, "Checkout is closed for this booking.")
                view = game_view(connection, booking, viewer=body.player_token)
                amount = view["player"]["balance"]
                if amount <= 0:
                    fail(409, "There is no outstanding balance.")
            if amount != body.expected_amount:
                fail(409, "The amount changed. Review the current balance before trying again.")
            if gateway.enabled():
                return gateway.checkout(connection, booking["id"], player_id, kind, amount, body.event_key)
            if kind == "advance":
                confirm(connection, booking)
            insert_id(connection, ledger, booking_id=booking["id"], player_id=player_id,
                      kind=kind, amount=amount, event_key=body.event_key)
            return Response(status_code=204)
    except IntegrityError:
        fail(409, "This payment event has already been used.")


def confirm(db, booking):
    schedule(db, booking)
    db.execute(update(bookings).where(bookings.c.id == booking["id"]).values(status="confirmed"))


@app.post("/api/razorpay/webhook", status_code=204)
async def webhook(request: Request):
    event = gateway.verify(await request.body(), request.headers.get("x-razorpay-signature", ""))
    if not event:
        return
    with transaction() as db:
        order = gateway.resolve_order(db, event)
        if not order:
            return
        share = db.scalar(select(bookings.c.share_token).where(bookings.c.id == order.booking_id))
        booking = lock_booking(db, share)
        payable = booking["starts"] > now()
        if order.kind == "advance":
            payable = payable and booking["status"] == "held"
        else:
            viewer = db.scalar(select(players.c.token).where(players.c.id == order.player_id))
            payable = payable and booking["status"] == "confirmed" and (
                game_view(db, booking, viewer=viewer)["player"]["balance"] == order.amount
            )
        if gateway.apply_event(db, event, order, payable):
            confirm(db, booking)


@app.get("/api/owner/events")
def payment_history(turf_owner: Annotated[str | None, Cookie()] = None):
    venue = require_owner(turf_owner)
    with engine.connect() as db:
        query = select(gateway_events.c.status, gateway_events.c.amount, bookings.c.organizer,
                       bookings.c.starts).select_from(gateway_events.join(orders).join(bookings)).where(
            bookings.c.court_id.in_(pitch_ids(venue))
        )
        return [dict(row) for row in db.execute(query.order_by(bookings.c.starts.desc()).limit(100)).mappings()]


recordings = Path(__file__).resolve().parent.parent / "walkthrough"


@app.get("/api/demo/clips")
def clips():
    return [name for name in ("organizer-owner", "player") if (recordings / f"{name}.webm").is_file()]


@app.get("/api/demo/clips/{name}")
def recording(name: str):
    if name not in clips():
        fail(404, "Recording unavailable.")
    return FileResponse(recordings / f"{name}.webm", media_type="video/webm")


@app.get("/api/suggestions")
def suggestions(date: str, size: int = 10, hour: int = 19, budget: int = 0, cookie: accounts.Session = None):
    if not 1 <= size <= 12 or not 0 <= hour <= 23 or budget < 0:
        fail(422, "Check player count, time and budget.")
    ensure_calendar(datetime.now(IST).date())
    with engine.connect() as db:
        uid = accounts.current(db, cookie)
        history = []
        if uid:
            history = [(court, datetime.fromtimestamp(start, IST)) for court, start in db.execute(
                select(bookings.c.court_id, bookings.c.starts).select_from(bookings.join(accounts.memberships, bookings.c.id == accounts.memberships.c.booking_id))
                .outerjoin(players, players.c.id == accounts.memberships.c.player_id)
                .where(accounts.memberships.c.profile_id == uid, bookings.c.ends <= now(),
                       bookings.c.status.in_(["confirmed", "completed"]),
                       (accounts.memberships.c.managing == 1) | (players.c.status == "in"))
                .order_by(bookings.c.starts.desc()).limit(30))]
        options = [dict(s, venue_key=venue) for venue in VENUES for s in slot_views(db, venue)
                   if datetime.fromtimestamp(s["starts"], IST).date().isoformat() == date]
        return dict(history=len(history), picks=intelligence.recommend(options, history, size, hour, budget))


@app.get("/api/owner/forecast")
def owner_forecast(turf_owner: Session = None):
    venue = require_owner(turf_owner)
    ensure_calendar(datetime.now(IST).date())
    with engine.connect() as db:
        return intelligence.forecast(db, pitch_ids(venue), now())


ManagerKey = Annotated[str | None, Header(alias="X-Game-Manager")]
PlayerKey = Annotated[str | None, Header(alias="X-Game-Player")]


def confirmed_player(db, booking, viewer, manager):
    if viewer:
        return db.scalar(select(players.c.id).where(players.c.booking_id == booking["id"],
                          players.c.token == viewer, players.c.status == "in"))
    if manager:
        return db.scalar(select(players.c.id).where(players.c.booking_id == booking["id"],
                          players.c.organizer == 1, players.c.status == "in"))


@app.post("/api/games/{key}/private-invite")
def private_invite(key: str, manager: ManagerKey = None):
    with transaction() as db:
        booking = lock_booking(db, key)
        managed(db, key, manager)
        if not is_private(db, booking) or booking["status"] != "confirmed" or booking["starts"] <= now():
            fail(409, "This match cannot issue invitations.")
        db.execute(delete(match_passes).where(match_passes.c.booking_id == booking["id"]))
        value = token()
        expires = min(now()+86400, booking["starts"])
        db.execute(insert(match_passes).values(digest=accounts.digest(value), booking_id=booking["id"], expires=expires))
        return {"code": value, "expires": expires}


@app.post("/api/games/{key}/private-invite/revoke", status_code=204)
def revoke_invite(key: str, manager: ManagerKey = None):
    with transaction() as db:
        booking = lock_booking(db, key)
        managed(db, key, manager)
        db.execute(delete(match_passes).where(match_passes.c.booking_id == booking["id"]))


@app.get("/api/games/{key}/coach")
def coach(key: str, manager: ManagerKey = None, viewer: PlayerKey = None):
    ensure_calendar(datetime.now(IST).date())
    with engine.connect() as db:
        booking = get_booking(db, key)
        managing = equal_secret(manager, booking["manager_token"])
        player = confirmed_player(db, booking, viewer, managing)
        if not (player or managing) or booking["status"] not in ("confirmed", "completed"):
            fail(403, "Only confirmed players and the organizer can open this panel.")
        roster = intelligence.squad(db, booking)
        ended = booking["ends"] <= now()
        return dict(count=len(roster), can_vote=bool(player),
                    teams=intelligence.teams(roster) if managing and not ended else [],
                    experienced=sum(bool(p["samples"]) for p in roster) if managing else None,
                    summary=intelligence.review(db, booking, roster, managing) if ended else None,
                    options=intelligence.candidates(db, booking, roster, player, now()))


class Vote(BaseModel):
    slots: list[int] = Field(max_length=300)


@app.post("/api/games/{key}/availability", status_code=204)
def vote(key: str, body: Vote, manager: ManagerKey = None, viewer: PlayerKey = None):
    with transaction() as db:
        booking = lock_booking(db, key)
        player = confirmed_player(db, booking, viewer, equal_secret(manager, booking["manager_token"]))
        if not player or booking["status"] not in ("confirmed", "completed"):
            fail(403, "A confirmed player is required.")
        options = intelligence.candidates(db, booking, [], player, now())
        if not set(body.slots).issubset({s["id"] for s in options}):
            fail(409, "Availability changed. Refresh and try again.")
        db.execute(delete(availability).where(availability.c.player_id == player))
        for slot in set(body.slots):
            db.execute(insert(availability).values(player_id=player, slot_id=slot))


class MatchResult(BaseModel):
    home: int = Field(ge=0, le=99)
    away: int = Field(ge=0, le=99)
    stars: dict[int, int] = Field(default_factory=dict, max_length=12)


@app.post("/api/games/{key}/result", status_code=204)
def save_result(key: str, body: MatchResult, manager: ManagerKey = None):
    with transaction() as db:
        booking = lock_booking(db, key)
        managed(db, key, manager)
        if booking["ends"] > now() or booking["status"] not in ("confirmed", "completed"):
            fail(409, "Only finished matches can be rated.")
        ids = [p["id"] for p in intelligence.squad(db, booking)]
        if not set(body.stars).issubset(ids) or any(not 1 <= v <= 5 for v in body.stars.values()):
            fail(422, "Rate only confirmed players from 1 to 5.")
        db.execute(delete(results).where(results.c.booking_id == booking["id"]))
        db.execute(insert(results).values(booking_id=booking["id"], home=body.home, away=body.away))
        db.execute(delete(ratings).where(ratings.c.player_id.in_(ids)))
        for player, stars in body.stars.items():
            db.execute(insert(ratings).values(player_id=player, stars=stars))



web = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if web.is_dir():
    app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")

    @app.get("/{page:path}", include_in_schema=False)
    def frontend(page: str):
        if page.startswith("api/"):
            fail(404, "API route not found.")
        if re.fullmatch(r"[\w.-]+", page) and (web / page).is_file():
            return FileResponse(web / page)
        return FileResponse(web / "index.html")
