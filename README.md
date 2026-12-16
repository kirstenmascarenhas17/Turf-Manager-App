# Turf Manager

Turf Manager is a mobile-friendly football booking and cost-sharing app. Five Yard Football Club is a fictional Mumbai venue with 5-a-side and 6-a-side pitches.

## Run the demo

From the repository root in PowerShell, with Python and Node installed:

```powershell
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The first launch creates and seeds `backend/turf.sqlite3`. For frontend development, run the same API command and use `npm --prefix frontend run dev` in a second terminal.

## Demo walkthrough

1. Pick a future slot on either pitch. Use a fictional ten-digit Indian mobile number and verification code **123456**. The slot is held for ten minutes.
2. Confirm the simulated 25% advance. The resulting game link opens without a sign-up or install. The organizer's controls stay in the originating browser tab.
3. Copy the link to a private window to join as a second player. RSVP, review your share, and try simulated checkout. Add a third player to see the paid player's credit change. Share and reminder buttons open a prefilled WhatsApp message for you to send.
4. Open **Owner desk** with PIN **246810**. Review the booked slot and amounts. Try blocking, unblocking, manually booking an open slot, or editing a pitch rate for future bookings. Completed and no-show actions become available after a session ends.

The demo keeps amounts in paise. The full pitch cost is divided among players marked In, with any remainder assigned in RSVP creation order. For example, splitting ₹1,200 among seven players assigns one player ₹171.42 and six players ₹171.43. When the roster changes, past payments stay in the ledger and the current difference appears as a balance or credit. A non-playing organizer's advance stays visible as a separate credit. Demo credits have no payout mechanism.

## How it works

```mermaid
flowchart LR
    Web["React booking, game and owner pages"] --> API["FastAPI routes"]
    API --> Tx["Booking and payment transactions"]
    Tx --> DB["PostgreSQL or local SQLite"]
    API --> Ledger["Append-only payment events"]
    Ledger --> DB
```

The local demo serializes writes with SQLite transactions. Its triggers enforce non-overlapping active bookings and an append-only ledger. In PostgreSQL the API locks the slot row and the initial Alembic migration adds an exclusion constraint on overlapping active court bookings. Late advances are rejected, each demo payment has a unique event key, and RSVP and payment writes use the same slot lock. The PostgreSQL migration also prevents ledger row updates and deletes.

Date and time are displayed in IST. Payment confirmation and OTP are simulated. Keep this demo on loopback. The owner PIN, single venue, and local payment endpoint are for demonstrations. Live gateway callbacks, owner onboarding, refund settlement, automated messaging and hosted deployment require separate implementation and configuration.

## Run with PostgreSQL

```powershell
docker compose up -d --wait
python -m pip install -r backend/requirements-postgres.txt
$env:DATABASE_URL = 'postgresql+psycopg://turf:turf_local@127.0.0.1:5432/turf'
python -m alembic -c backend/alembic.ini upgrade head
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## Checks

```powershell
npm --prefix frontend run lint
npm --prefix frontend run build
```

Run `python backend/test_flow.py -v` for the booking, owner and payment checks. The suite creates a temporary SQLite database when no `DATABASE_URL` is set. For a disposable PostgreSQL database, apply the migration first and set `TURF_TEST_DATABASE=1`. The GitHub Actions workflow uses PostgreSQL.

To start the demo afresh without touching existing data, set `DATABASE_URL` to a new SQLite path before starting the server.
