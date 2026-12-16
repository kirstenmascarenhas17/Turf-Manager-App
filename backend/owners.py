import argparse
import hashlib
import os
import secrets
from getpass import getpass
from time import time

from fastapi import HTTPException
from sqlalchemy import delete, insert, select

from store import activity, identities, staff, accounts, engine, prepare_sqlite, sessions, transaction

VENUES = {
    "five-yard": ("Five Yard Football Club", (1, 2)),
    "harbour": ("Harbour Football Park", (3,)),
}


def pitch_ids(venue):
    if venue not in VENUES:
        raise HTTPException(404, "Venue not found.")
    return VENUES[venue][1]


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def provision(email, venue, password, is_staff=False):
    if len(password) < 12 or "@" not in email:
        raise ValueError("Enter an email and a password of at least 12 characters.")
    salt = secrets.token_hex(16)
    with transaction() as db:
        if db.scalar(select(accounts.c.email).where(accounts.c.email == email.lower().strip())) or db.scalar(
            select(staff.c.email).where(staff.c.email == email.lower().strip())
        ):
            raise HTTPException(409, "This email is already registered.")
        db.execute(insert(staff if is_staff else accounts).values(
            email=email.lower().strip(), venue=venue,
            password_hash=salt + ":" + password_hash(password, salt),
        ))


def digest(value):
    return hashlib.sha256((value or "").encode()).hexdigest()


def login(email, password, pin):
    with transaction() as db:
        role = "owner"
        if email:
            account = db.execute(select(accounts).where(accounts.c.email == email.lower().strip())).first()
            if not account:
                role = "staff"
                account = db.execute(select(staff).where(staff.c.email == email.lower().strip())).first()
            salt, expected = account.password_hash.split(":") if account else ("00" * 16, "")
            if not secrets.compare_digest(password_hash(password, salt), expected):
                raise HTTPException(401, "Check your credentials.")
            venue = account.venue
        elif os.getenv("TURF_HOSTED") != "1" and secrets.compare_digest(
            pin.encode(), os.getenv("TURF_OWNER_PIN", "246810").encode()
        ) and pin:
            venue = "five-yard"
        else:
            raise HTTPException(401, "Check your credentials.")
        value = secrets.token_urlsafe(32)
        db.execute(delete(sessions).where(sessions.c.expires <= int(time())))
        db.execute(insert(sessions).values(digest=digest(value), venue=venue, expires=int(time()) + 28800))
        db.execute(insert(identities).values(digest=digest(value), role=role,
                                            actor=email.lower().strip() or "Demo owner"))
        return value


def identity(value):
    with engine.connect() as db:
        user = db.execute(select(sessions.c.venue, identities.c.actor, identities.c.role).join(identities).where(
            sessions.c.digest == digest(value), sessions.c.expires > int(time()),
        )).first()
    if not user:
        raise HTTPException(401, "Sign in to the owner desk.")
    return user


def require_owner(value):
    user = identity(value)
    if user.role != "owner":
        raise HTTPException(403, "Owner access required.")
    return user.venue


def audit(db, user, action):
    db.execute(insert(activity).values(actor=user.actor, venue=user.venue, action=action, created=int(time())))


def revoke(value):
    with transaction() as db:
        db.execute(delete(sessions).where(sessions.c.digest == digest(value)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("venue", choices=VENUES)
    parser.add_argument("--staff", action="store_true")
    args = parser.parse_args()
    if engine.dialect.name == "sqlite":
        prepare_sqlite()
    provision(args.email, args.venue, getpass("Account password: "), args.staff)
