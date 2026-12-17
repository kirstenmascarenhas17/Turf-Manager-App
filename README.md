# Turf Manager

Turf Manager is a mobile-friendly football booking and cost-sharing app. The demo uses two fictional Mumbai venues. Five Yard Football Club has 5-a-side and 6-a-side pitches. Harbour Football Park has a separate calendar and owner account.

**Booking race result** — 12 synchronized requests targeted the same slot on SQLite. One acquired the hold and 11 returned HTTP 409. The test releases all contenders from a barrier, retries the winning request, and checks that the same reservation comes back. This is a correctness check on the local demo, not a throughput benchmark.

## Local match intelligence

The features run in the browser and FastAPI without external AI credentials. The assistant matches questions to examples using TF-IDF similarity. It reads only the games already visible to the viewer and cannot change bookings or transfer money. Text summaries and owner advice use data-driven templates, not a cloud language model.

- **My games** or a match page — open the payment assistant. Try “Who has not paid?”, “My share”, “How much have we collected?” or “Upcoming bookings”. Individual balances are available only to organizers. The assistant covers a small set of questions, not arbitrary date filters or database queries.
- **Find my best pitch** — select a date and enter group size, preferred kickoff and optional total budget. The ranking uses time, unused capacity, price and up to 30 past bookings for signed-in players. A selection opens the normal reservation form. It does not reserve or charge automatically.
- **Match planner** — organizers see a proposed split for two or more confirmed players. The optimizer searches equal or near-equal team sizes and balances estimated performance and positions. Ratings follow signed-in profiles. Guests and unrated players start at 3/5. Two neutral observations smooth early ratings. Suggestions can change as players join.
- **Next match availability** — confirmed players select open future slots on the same pitch. Saving replaces their previous choices for this squad. Refresh to see the highest overlap. Ties favour familiar kickoff times and weekdays. Organizers can review a booking for the suggested slot. The vote itself creates no hold.
- **Match recap** — after the booking ends, the panel shows recorded check-ins and payments. The organizer can add the final A/B score and optional private ratings from one to five. The recap then includes the result. Missing check-ins are not proof of absence.
- **Owner desk** — request a seven-day estimate of booked pitch slots. Confirmed bookings count directly. Other slots use weekday/hour occupancy over up to 84 days, smoothed toward venue occupancy with four prior observations. Blocked slots are excluded. The estimate needs eight past slots. Window comparisons require at least two past observations per window. Suggestions consider cancellations, no-shows, strong and weak periods. This estimates booked inventory, not unmet demand or guaranteed revenue.

Use persistent storage to accumulate history. The isolated demo starts empty on every restart. SQLite creates the new tables at startup. PostgreSQL installations should upgrade through revision `0005_match_intelligence`.

## Booking interface

Choose English, Hindi or Marathi in the header. The app remembers language and theme choices on this device. The first visit uses the device colour scheme. Browser motion preferences also apply.

- **Explore venues** opens a zoomable, illustrative map of the two fictional Mumbai turfs. Select either pin to check availability for the selected day. Following the booking link carries that date across venues.
- **Calendar** expands the scrolling strip into a grid. Green means more than 30% of slots are open, amber means up to 30% are open and red means none are available. Each day shows the remaining count or a closed label.
- **Invitations** appear in the organizer's share panel after booking confirmation. Download the PNG or share it on supported devices. The QR encodes the public game link. A localhost link works only on the machine running the demo.
- **Install** is available from the header or browser menu on supported browsers. Use the built frontend on localhost or HTTPS. Offline mode shows a reconnect screen. Booking and payment data are never cached by the service worker.
- **Checks** run with `node test-ui.mjs` inside the frontend directory after a production build. The browser walkthrough also checks a 390px viewport, the map, language and theme persistence, date selection and PNG export.

## Explore match management

Start the isolated demo with `python scripts/demo.py` after building the frontend. Open [the demo page](http://127.0.0.1:8790/demo). Try as player creates or reuses a fictional nine-player booking on the local server. To test several players use separate browser profiles.

- **Player accounts** are optional. Visit /profile to create a demo username and password (12+ characters), set your name and preferred position, or sign out. Use fictional credentials. Sessions last seven days. The isolated demo loses all accounts when restarted. Password recovery and login throttling are pending.
- **My games** lists matches booked or joined while signed in, including weekly copies. Sign in from another browser on the same server to recover them. Guest organizer keys stay in the original tab. Guest games are separate and never imported by name or phone number. Duplicate next week copies the pitch and kick-off time into a separate match. Preview weekly dates checks up to four additional dates in the 35-day calendar. The entire selection must be free before simulated advances are confirmed. Each new game starts with a fresh roster. Cancel one date or that date and later matches in its series.
- **Waitlist** offers an open spot in queue order for up to ten minutes. Opening the game or changing an RSVP refreshes offers. Keep the page open for five-second polling. An organizer can also create one single-use substitute link for an unreserved vacancy. It expires after fifteen minutes or at kick-off. A regular RSVP can fill the vacancy first.
- **Check-in** opens through the match QR code or the owner calendar. A signed-in owner or staff member marks each confirmed player present. With a loopback URL, click the QR on the same computer. A separate phone needs a reachable deployment.
- **Staff access** on a persistent installation uses `python backend/owners.py staff@example.test five-yard --staff` and the password prompt. Staff can enter manual bookings, mark attendance, complete sessions and log no-shows. The owner controls rates, blocks, cancellations and financial reports. Calendar edits, rate updates and check-ins appear in the activity log.
- **Analytics** groups available inventory by weekday and hour in IST, excluding blocks. The report covers 27 prior days through six days ahead, limited to generated calendar data. Net simulated receipts include refunds. CSV amounts are integer paise.
- **Recordings** appear on the demo page when `walkthrough/organizer-owner.webm` and `walkthrough/player.webm` are present. Extract a successful CI artifact into that directory or run the recorder below.

The local SQLite suite also tests four concurrent claims against one substitute link. Exactly one claim succeeds. Repeat with `python backend/test_flow.py -v`.

## Quick walkthrough

After installing dependencies and building the frontend below, run `python scripts/demo.py`. Open [the fresh demo](http://127.0.0.1:8790) or [Harbour](http://127.0.0.1:8790/harbour). Stop with Ctrl+C and restart for a clean walkthrough. The temporary database is independent of saved bookings.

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
    Worker["Reminder worker"] --> DB
    Checkout["Razorpay test webhook"] --> API
    API --> Ledger["Append-only payment events"]
    Ledger --> DB
```

The local demo serializes writes with SQLite transactions. Its triggers enforce non-overlapping active bookings and an append-only ledger. In PostgreSQL the API locks the slot row and the initial Alembic migration adds an exclusion constraint on overlapping active court bookings. Late advances are rejected, each demo payment has a unique event key, and RSVP and payment writes use the same slot lock. The PostgreSQL migration also prevents ledger row updates and deletes.

Date and time are displayed in IST. Payment confirmation and OTP are simulated. Keep this demo on loopback. The PIN opens Five Yard locally. Owner accounts use scrypt password hashes and expiring, revocable sessions. Provision one account per venue using the commands below. Each command prompts privately for a password.

```powershell
python backend/owners.py owner@example.test five-yard
python backend/owners.py harbour@example.test harbour
```

Use the normal persistent server for provisioned accounts. Open `/owner` and enter the email to reveal password sign-in. Owners can save a daytime rate, a rate from 6 PM IST and a cancellation window per pitch. Each booking stores its price and policy at reservation time. Simulated cancellations before kick-off refund player shares, with the advance retained inside the cutoff. The payment log records reversals as additional entries.

## Background reminders

Start the server first, then run `python backend/worker.py` in another terminal against the same database. Use `--once` for a single pass. The worker checks every 30 seconds. Confirmations schedule future 24-hour and 3-hour jobs. The owner desk shows previews, attempts are capped at three, and cancelled or past games are skipped. WhatsApp sharing opens a draft. No automated messages go to real recipients.

## Payment testing

The default checkout simulates payments. To exercise Razorpay with a test account, set `TURF_CHECKOUT=razorpay-test`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` in the server environment. Use test credentials only. Configure the test dashboard to send `payment.failed`, `payment.captured` and `refund.processed` to the public HTTPS endpoint `/api/razorpay/webhook`.

The API creates orders and verifies HMAC-SHA256 against the original webhook bytes. It deduplicates captures by payment ID and refunds by refund ID. A late capture or changed balance enters review. Check owner payment events before resolving it manually. Gateway refunds must be initiated in the provider dashboard. The demo blocks owner cancellation for bookings with gateway orders. Live settlement, production OTP, and automatic payouts are outside this build.

## Container deployment

Build the root Dockerfile. Set `DATABASE_URL` to a managed PostgreSQL database that allows the btree_gist extension. Use HTTPS termination and route traffic to the configured PORT (default 8000). The container applies migrations on startup and disables PIN sign-in. Provision owners from a service shell with the commands above. Run a separate worker with `python backend/worker.py` using the same database after migration. Use fictional demo data. The shared game URL is a bearer link, and self-service owner registration, rate limiting and production OTP delivery are pending.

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


## Browser recording

The CI workflow rebuilds the schema, checks migration rollback and reapplication, and runs the API suite on PostgreSQL. The browser job uses Playwright to exercise booking, mobile RSVP, checkout, owner sign-in and the reminder log. A successful run attaches the organizer and player WebM recordings as `football-demo`.

For a local recording, install Playwright with `python -m pip install playwright` and `python -m playwright install chromium`. Start `python scripts/demo.py` and run `python scripts/walkthrough.py` in a second terminal. Recordings are written under `walkthrough/`.

## Production release

The Render Blueprint in `render.yaml` defines a Docker web service and paid PostgreSQL. Review the plan in Render before creating resources. Select the `v2` branch. Set `TURF_PUBLIC_ORIGIN` to the exact public HTTPS origin, including the scheme and excluding routes. The container runs the PostgreSQL migrations before starting and Render checks `/api/ready`. Secure cookies, verified phone booking and write limits apply in hosted mode. Checkout remains a demo or test checkout under the existing configuration.

Configure the following values through your hosting provider's secret settings.

| Setting | Use |
| --- | --- |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VERIFY_SID` | Twilio Verify SMS for Indian mobile numbers. Configure six-digit verification and enable India in the Twilio account. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | A Google OAuth web application with the exact callback `<public-origin>/api/auth/google/callback`. |
| `TURF_ADMIN_EMAILS` | Comma-separated existing owner account emails allowed to use `/admin`. Provision the owner first with `backend/owners.py`. |
| `FORWARDED_ALLOW_IPS` | Trusted reverse proxy addresses for Uvicorn when the deployment needs per-client IP limits. Configure only known proxy addresses. |

A verified phone can be attached to an existing signed-in profile. Previously linked numbers sign into their existing profile. Google uses the provider's stable subject. Private bookings use a separate invitation which expires after at most 24 hours. Rotating or revoking it prevents further joins using the old link. Existing player sessions continue to work. Server failures generate a request reference and log a sanitized error type. Authorized administrators can see recent errors and aggregate venue bookings.

### Backups and recovery

Render paid PostgreSQL provides managed point-in-time recovery. The repository also includes a PostgreSQL custom archive command for separate off-host storage. Schedule it daily on a trusted host with a PostgreSQL client compatible with the database, standard libpq connection variables and protected storage. Store the credentials in the host's secret store or a protected PostgreSQL password file. Restrict read access to the archive, apply your retention policy and keep a copy outside the database host.

```sh
umask 077
python scripts/database_backup.py backup /path/to/protected-storage
python scripts/database_backup.py verify /path/to/protected-storage/turf-TIMESTAMP.dump turf_restore_drill
```

The verification command creates a new temporary database, restores the archive, queries the schema version and critical tables, and drops only that newly created database. Use an isolated recovery instance for production drills. GitHub Actions runs a weekly restore drill using disposable test data. Check the workflow result after pushing the branch.

### Android and iOS

The `mobile` directory contains a React Native / Expo companion. Set `EXPO_PUBLIC_TURF_ORIGIN` to the V2 HTTPS origin and install the Expo dependencies from that directory. Use `npm run android` with the Android SDK or `npm run ios` on macOS with Xcode. The app reads live venue availability directly from V2. It opens bookings, checkout, profile and match history in the system browser so those flows use the existing web session and OAuth setup. Update the application identifiers for your organization before signing a release. Test Android and iOS builds and submit them through your store accounts if distribution is required.
