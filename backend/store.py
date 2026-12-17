import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import (
    BigInteger, CheckConstraint, Column, ForeignKey, Integer, MetaData, String, Table,
    UniqueConstraint, create_engine, event,
)

IST = ZoneInfo("Asia/Kolkata")
DATABASE_URL = os.getenv(
    "DATABASE_URL", f"sqlite:///{Path(__file__).with_name('turf.sqlite3').as_posix()}"
)
for prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(prefix):]
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
metadata = MetaData()

courts = Table(
    "courts", metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(80), nullable=False),
    Column("capacity", Integer, nullable=False),
    Column("price", Integer, nullable=False),
)
slots = Table(
    "slots", metadata,
    Column("id", Integer, primary_key=True),
    Column("court_id", ForeignKey("courts.id"), nullable=False),
    Column("starts", BigInteger, nullable=False),
    Column("ends", BigInteger, nullable=False),
    UniqueConstraint("court_id", "starts"),
    CheckConstraint("ends > starts"),
)
bookings = Table(
    "bookings", metadata,
    Column("id", Integer, primary_key=True),
    Column("slot_id", ForeignKey("slots.id"), nullable=False, index=True),
    Column("court_id", ForeignKey("courts.id"), nullable=False),
    Column("starts", BigInteger, nullable=False),
    Column("ends", BigInteger, nullable=False),
    Column("status", String(16), nullable=False),
    Column("expires", BigInteger),
    Column("organizer", String(60), nullable=False),
    Column("total", Integer, nullable=False),
    Column("advance", Integer, nullable=False),
    Column("share_token", String(80), nullable=False, unique=True),
    Column("manager_token", String(80), nullable=False, unique=True),
    Column("request_key", String(80), unique=True),
)
players = Table(
    "players", metadata,
    Column("id", Integer, primary_key=True),
    Column("booking_id", ForeignKey("bookings.id"), nullable=False, index=True),
    Column("name", String(60), nullable=False),
    Column("token", String(80), nullable=False, unique=True),
    Column("status", String(8), nullable=False),
    Column("organizer", Integer, nullable=False, default=0),
)
ledger = Table(
    "ledger", metadata,
    Column("id", Integer, primary_key=True),
    Column("booking_id", ForeignKey("bookings.id"), nullable=False, index=True),
    Column("player_id", ForeignKey("players.id")),
    Column("kind", String(12), nullable=False),
    Column("amount", Integer, nullable=False),
    Column("event_key", String(80), nullable=False, unique=True),
    CheckConstraint("amount > 0"),
)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")


@contextmanager
def transaction():
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            connection.begin()
        try:
            yield connection
        except BaseException:
            connection.rollback()
            raise
        else:
            connection.commit()


def prepare_sqlite():
    metadata.create_all(engine)
    with engine.begin() as connection:
        for action in ("INSERT", "UPDATE"):
            connection.exec_driver_sql(f"""
                CREATE TRIGGER IF NOT EXISTS active_court_booking_{action.lower()}
                BEFORE {action} ON bookings
                WHEN NEW.status IN ('held', 'confirmed', 'blocked')
                BEGIN
                    SELECT RAISE(ABORT, 'Overlapping active court booking')
                    WHERE EXISTS (
                        SELECT 1 FROM bookings
                        WHERE status IN ('held', 'confirmed', 'blocked')
                          AND court_id = NEW.court_id
                          AND id != NEW.id
                          AND starts < NEW.ends
                          AND ends > NEW.starts
                    );
                END
            """)
        for action in ("UPDATE", "DELETE"):
            connection.exec_driver_sql(f"""
                CREATE TRIGGER IF NOT EXISTS append_only_ledger_{action.lower()}
                BEFORE {action} ON ledger
                BEGIN
                    SELECT RAISE(ABORT, 'Ledger entries are append-only');
                END
            """)


@lru_cache(maxsize=1)
def ensure_calendar(day):
    with transaction() as db:
        seed(db, day)


def seed(connection, today=None):
    if connection.dialect.name == 'postgresql':
        from sqlalchemy.dialects.postgresql import insert as upsert
    else:
        from sqlalchemy.dialects.sqlite import insert as upsert

    connection.execute(upsert(courts).on_conflict_do_nothing(index_elements=['id']), [
        {"id": 1, "name": "Pitch A", "capacity": 10, "price": 120000},
        {"id": 2, "name": "Pitch B", "capacity": 12, "price": 150000},
        {"id": 3, "name": "Harbour Pitch", "capacity": 12, "price": 180000},
    ])
    today = today or datetime.now(IST).date()
    available = []
    for offset in range(35):
        day = today + timedelta(days=offset)
        for court_id in (1, 2, 3):
            for hour in (7, 8, 16, 17, 18, 19, 20, 21):
                start = datetime(day.year, day.month, day.day, hour, tzinfo=IST)
                available.append({
                    "court_id": court_id,
                    "starts": int(start.timestamp()),
                    "ends": int((start + timedelta(hours=1)).timestamp()),
                })
    connection.execute(
        upsert(slots).on_conflict_do_nothing(index_elements=['court_id', 'starts']), available,
    )

accounts = Table(
    "accounts", metadata,
    Column("email", String(160), primary_key=True),
    Column("password_hash", String(160), nullable=False),
    Column("venue", String(64), nullable=False, unique=True),
)
sessions = Table(
    "owner_sessions", metadata,
    Column("digest", String(64), primary_key=True),
    Column("venue", String(64), nullable=False),
    Column("expires", BigInteger, nullable=False),
)
rules = Table(
    "pitch_rules", metadata,
    Column("court_id", ForeignKey("courts.id"), primary_key=True),
    Column("evening_price", Integer),
    Column("free_hours", Integer, nullable=False),
)
policies = Table(
    "booking_policies", metadata,
    Column("booking_id", ForeignKey("bookings.id"), primary_key=True),
    Column("free_hours", Integer, nullable=False),
)
reminders = Table(
    "reminders", metadata,
    Column("id", Integer, primary_key=True),
    Column("booking_id", ForeignKey("bookings.id"), nullable=False),
    Column("hours", Integer, nullable=False),
    Column("due", BigInteger, nullable=False, index=True),
    Column("attempts", Integer, nullable=False, default=0),
    Column("status", String(16), nullable=False, default="pending"),
    Column("message", String(240)),
    UniqueConstraint("booking_id", "hours"),
)
orders = Table(
    "gateway_orders", metadata,
    Column("id", String(80), primary_key=True),
    Column("request_key", String(80), unique=True, nullable=False),
    Column("booking_id", ForeignKey("bookings.id"), nullable=False),
    Column("player_id", ForeignKey("players.id")),
    Column("kind", String(12), nullable=False),
    Column("amount", Integer, nullable=False),
)
gateway_events = Table(
    "gateway_events", metadata,
    Column("key", String(100), primary_key=True),
    Column("order_id", ForeignKey("gateway_orders.id"), nullable=False),
    Column("status", String(24), nullable=False),
    Column("amount", Integer, nullable=False),
    Column("payment_id", String(80), nullable=False),
)

queue = Table(
    "waitlist", metadata,
    Column("id", Integer, primary_key=True),
    Column("player_id", ForeignKey("players.id"), unique=True, nullable=False),
    Column("expires", BigInteger),
)
invites = Table(
    "substitutes", metadata,
    Column("booking_id", ForeignKey("bookings.id"), primary_key=True),
    Column("code", String(64), unique=True, nullable=False),
    Column("expires", BigInteger, nullable=False),
)
series = Table(
    "series", metadata,
    Column("booking_id", ForeignKey("bookings.id"), primary_key=True),
    Column("root", ForeignKey("bookings.id"), nullable=False, index=True),
)
staff = Table(
    "staff", metadata,
    Column("email", String(160), primary_key=True),
    Column("password_hash", String(160), nullable=False),
    Column("venue", String(64), nullable=False),
)
identities = Table(
    "identities", metadata,
    Column("digest", ForeignKey("owner_sessions.digest", ondelete="CASCADE"), primary_key=True),
    Column("actor", String(160), nullable=False),
    Column("role", String(16), nullable=False),
)
activity = Table(
    "activity", metadata,
    Column("id", Integer, primary_key=True),
    Column("venue", String(64), nullable=False),
    Column("actor", String(160), nullable=False),
    Column("action", String(300), nullable=False),
    Column("created", BigInteger, nullable=False),
)
arrivals = Table(
    "arrivals", metadata,
    Column("player_id", ForeignKey("players.id"), primary_key=True),
    Column("created", BigInteger, nullable=False),
)

profiles = Table(
    "profiles", metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String(32), unique=True, nullable=False),
    Column("name", String(60), nullable=False),
    Column("position", String(20), nullable=False),
    Column("password_hash", String(180), nullable=False),
)
player_sessions = Table(
    "player_sessions", metadata,
    Column("digest", String(64), primary_key=True),
    Column("profile_id", ForeignKey("profiles.id"), nullable=False),
    Column("expires", BigInteger, nullable=False),
)
memberships = Table(
    "memberships", metadata,
    Column("profile_id", ForeignKey("profiles.id"), primary_key=True),
    Column("booking_id", ForeignKey("bookings.id"), primary_key=True),
    Column("player_id", ForeignKey("players.id"), unique=True),
    Column("managing", Integer, nullable=False),
)

ratings = Table(
    "match_ratings", metadata,
    Column("player_id", ForeignKey("players.id"), primary_key=True),
    Column("stars", Integer, CheckConstraint("stars BETWEEN 1 AND 5"), nullable=False),
)
results = Table(
    "match_results", metadata,
    Column("booking_id", ForeignKey("bookings.id"), primary_key=True),
    Column("home", Integer, nullable=False),
    Column("away", Integer, nullable=False),
)
availability = Table(
    "player_availability", metadata,
    Column("player_id", ForeignKey("players.id"), primary_key=True),
    Column("slot_id", ForeignKey("slots.id"), primary_key=True),
)

external_identities = Table(
    "external_identities", metadata,
    Column("provider", String(16), primary_key=True),
    Column("subject", String(160), primary_key=True),
    Column("profile_id", ForeignKey("profiles.id"), nullable=False),
)
request_limits = Table(
    "request_limits", metadata,
    Column("bucket", String(64), primary_key=True),
    Column("window", BigInteger, primary_key=True),
    Column("hits", Integer, nullable=False),
)
private_matches = Table(
    "private_matches", metadata,
    Column("booking_id", ForeignKey("bookings.id"), primary_key=True),
)
match_passes = Table(
    "match_passes", metadata,
    Column("digest", String(64), primary_key=True),
    Column("booking_id", ForeignKey("private_matches.booking_id"), nullable=False, index=True),
    Column("expires", BigInteger, nullable=False),
)
error_reports = Table(
    "error_reports", metadata,
    Column("id", String(32), primary_key=True),
    Column("created", BigInteger, nullable=False),
    Column("kind", String(80), nullable=False),
)
