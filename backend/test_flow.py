import asyncio
import json
import hmac
from unittest.mock import patch
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.exc import DBAPIError

test_directory = None
if not os.getenv("DATABASE_URL"):
    test_directory = TemporaryDirectory()
    os.environ["DATABASE_URL"] = "sqlite:///" + (test_directory.name.replace(chr(92), "/")) + "/turf.sqlite3"

from main import app
from store import bookings, engine, ledger, queue, transaction


def key():
    return uuid4().hex


class BookingFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        async def start():
            async with app.router.lifespan_context(app):
                pass
        asyncio.run(start())

    def call(self, path, body=None, headers=None, expected=200, web=False):
        async def exchange():
            result = {}
            response_headers = Message()
            response_body = bytearray()
            request_headers = {"content-type": "application/json", **(headers or {})}

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode() if body else b""}

            async def send(message):
                if message["type"] == "http.response.start":
                    result["status"] = message["status"]
                    for name, value in message["headers"]:
                        response_headers[name.decode()] = value.decode()
                elif message["type"] == "http.response.body":
                    response_body.extend(message.get("body", b""))

            await app({
                "type": "http", "method": "POST" if body is not None else "GET",
                "path": path if web else "/api" + path.partition("?")[0], "headers": [
                    (name.lower().encode(), value.encode()) for name, value in request_headers.items()
                ],
                "scheme": "http", "query_string": path.partition("?")[2].encode(), "server": ("localhost", 8000),
            }, receive, send)
            return result["status"], response_body, response_headers

        status, payload, response_headers = asyncio.run(exchange())
        self.assertIn(status, (expected,) if isinstance(expected, int) else expected, payload)
        return status, payload.decode() if web else (json.loads(payload) if payload and status != 303 else None), response_headers

    def test_cross_device_profile(self):
        credentials = dict(username=key(), password=key())
        def auth(action, data):
            headers = self.call("/player/" + action, data, expected=204)[2]
            return {"cookie": headers["set-cookie"].split(";")[0]}

        first = auth("register", dict(**credentials, name="Ria"))
        self.call("/player/register", dict(**credentials, name="Ria"), expected=409)
        self.call("/player/login", dict(credentials, password=key()), expected=401)
        slot = self.available_slot()
        game = self.call("/reservations", self.booking_payload(slot), first)[1]
        _, path, _ = self.create_game()
        joined = self.call(path + "/rsvp", dict(name="Ria", status="in"), first)[1]
        self.call(path + "/rsvp", dict(name="Duplicate", status="in"), first, expected=409)
        second = auth("login", credentials)
        profile = self.call("/player/me", headers=second)[1]
        self.assertEqual(profile["games"][game["key"]]["manager"], game["manager"])
        self.assertEqual(profile["games"][path.split("/")[-1]], dict(manager=None, player=joined["player_token"]))
        other = auth("register", dict(username=key(), password=key(), name="Ria"))
        self.assertEqual(self.call("/player/me", headers=other)[1]["games"], {})
        self.call("/player/profile", dict(name="Riya", position="Forward"), second, expected=204)
        self.assertEqual(self.call("/player/me", headers=first)[1]["position"], "Forward")
        self.call("/player/logout", {}, first, expected=204)
        self.assertIsNone(self.call("/player/me", headers=first)[1])
        self.assertIsNotNone(self.call("/player/me", headers=second)[1])

    def test_match_intelligence(self):
        from datetime import datetime
        from store import IST
        credentials = dict(username=key(), password=key(), name="Organizer")
        cookie = self.call("/player/register", credentials, expected=204)[2]["set-cookie"].split(";")[0]
        auth = {"cookie": cookie}
        slot = self.available_slot()
        date = datetime.fromtimestamp(slot["starts"], IST).date().isoformat()
        picks = self.call("/suggestions?date="+date+"&size=11", headers=auth)[1]["picks"]
        self.assertTrue(picks)
        self.assertTrue(all(p["capacity"] >= 11 and p["status"] == "open" for p in picks))
        self.assertFalse(self.call("/suggestions?date="+date+"&budget=1")[1]["picks"])
        booking = self.call("/reservations", self.booking_payload(slot), auth)[1]
        game = "/games/" + booking["key"]
        manager = {"X-Game-Manager": booking["manager"]}
        self.call(game+"/payments", dict(event_key=key(), expected_amount=slot["price"]//4), manager, expected=204)
        token = self.call(game+"/rsvp", dict(name="Sam", status="in"))[1]["player_token"]
        guest = {"X-Game-Player": token}
        self.call(game+"/coach", expected=403)
        data = self.call(game+"/coach", headers=manager)[1]
        self.assertEqual(sorted(sum(data["teams"], [])), ["Organizer", "Sam"])
        self.assertFalse(self.call(game+"/coach", headers=guest)[1]["teams"])
        vote = {"slots": [data["options"][2]["id"]]}
        for headers in (manager, guest, guest):
            self.call(game+"/availability", vote, headers, expected=204)
        self.assertEqual(self.call(game+"/coach", headers=guest)[1]["options"][0]["votes"], 2)
        self.call(game+"/availability", dict(slots=[slot["id"]]), guest, expected=409)
        result = dict(home=3, away=1)
        self.call(game+"/result", result, manager, expected=409)
        with patch("main.now", return_value=slot["ends"]+1):
            people = self.call(game+"/coach", headers=manager)[1]["summary"]["players"]
            self.call(game+"/result", result, guest, expected=403)
            self.call(game+"/result", dict(result, stars={"-1": 4}), manager, expected=422)
            self.call(game+"/result", dict(result, stars={str(people[0]["id"]): 5}), manager, expected=204)
            summary = self.call(game+"/coach", headers=guest)[1]["summary"]
            self.assertEqual(summary["score"], [3, 1])
            self.assertNotIn("players", summary)
            self.assertEqual(self.call("/suggestions?date="+date, headers=auth)[1]["history"], 1)
        later = next(s for s in self.call("/slots")[1] if s["status"] == "open" and s["starts"] > slot["ends"])
        replay = self.call("/reservations", self.booking_payload(later), auth)[1]
        path = "/games/"+replay["key"]
        access = {"X-Game-Manager": replay["manager"]}
        self.call(path+"/payments", dict(event_key=key(), expected_amount=later["price"]//4), access, expected=204)
        self.assertEqual(self.call(path+"/coach", headers=access)[1]["experienced"], 1)
        self.call("/owner/forecast", expected=401)
        h = self.call("/owner/login", {"pin": os.getenv("TURF_OWNER_PIN", "246810")}, expected=204)[2]
        with patch("main.now", return_value=slot["ends"]+86400*8):
            forecast = self.call("/owner/forecast", headers={"cookie":h["set-cookie"].split(";")[0]})[1]
            self.assertGreater(forecast["history"], 8)
            self.assertTrue(forecast["secured"] <= forecast["expected"] <= forecast["upcoming"])

    def test_balanced_skill(self):
        from intelligence import teams
        roster = [dict(name=str(i), skill=i, role="Any") for i in (1, 2, 4, 5)]
        sides = teams(roster)
        self.assertEqual([sum(map(int, side)) for side in sides], [6, 6])


    def test_private_match_passes(self):
        slot = self.available_slot()
        data = self.call("/reservations", dict(self.booking_payload(slot), private=True))[1]
        path = "/games/" + data["key"]
        manager = {"X-Game-Manager": data["manager"]}
        self.call(path + "/payments", {"event_key": key(), "expected_amount": slot["price"] // 4},
                  manager, expected=204)
        self.call(path, expected=404)
        self.call(path + "/rsvp", {"name": "Uninvited", "status": "in"}, expected=404)
        self.call(path + "/private-invite", {"unused": 1}, expected=403)
        first = self.call(path + "/private-invite", {"unused": 1}, manager)[1]
        invitation = {"X-Match-Invite": first["code"]}
        self.assertTrue(self.call(path, headers=invitation)[1]["private"])
        player = self.call(path + "/rsvp", {"name": "Teammate", "status": "in"}, invitation)[1]
        second = self.call(path + "/private-invite", {"unused": 1}, manager)[1]
        self.call(path, headers=invitation, expected=404)
        self.call(path, headers={"X-Match-Invite": second["code"]})
        self.call(path + "/private-invite/revoke", {"unused": 1}, manager, expected=204)
        self.call(path, headers={"X-Match-Invite": second["code"]}, expected=404)
        self.call(path, headers={"X-Game-Player": player["player_token"]})

    def test_production_boundaries(self):
        import secrets
        from fastapi import HTTPException
        from production import limit
        bucket = key()
        limit(bucket, 1, 600)
        with self.assertRaises(HTTPException) as blocked:
            limit(bucket, 1, 600)
        self.assertEqual(blocked.exception.status_code, 429)
        self.call("/ready")
        self.call("/admin/overview", expected=401)
        headers = self.call("/owner/login", {"pin": os.getenv("TURF_OWNER_PIN", "246810")}, expected=204)[2]
        auth = {"cookie": headers["set-cookie"].split(";")[0]}
        self.call("/admin/overview", headers=auth, expected=403)
        phone = "9" + str(secrets.randbelow(10**9)).zfill(9)
        with patch("provider_auth.phone_call", return_value={"status": "pending"}):
            self.call("/auth/phone/check", {"phone": phone, "code": "123456"}, expected=403)
        with patch("provider_auth.phone_call", return_value={"status": "approved", "to": "+91"+phone}):
            self.call("/auth/phone/start", {"phone": phone}, expected=204)
            auth = self.call("/auth/phone/check", {"phone": phone, "code": "123456"}, expected=204)[2]
        cookie = {"cookie": auth["set-cookie"].split(";")[0]}
        self.assertIsNotNone(self.call("/player/me", headers=cookie)[1])
        slot = self.available_slot()
        with patch.dict(os.environ, {"TURF_HOSTED": "1", "TURF_PUBLIC_ORIGIN": "https://example.test"}):
            other_phone = "8001234567" if phone != "8001234567" else "8001234568"
            self.call("/reservations", dict(self.booking_payload(slot), phone=other_phone), cookie, expected=403)
            untrusted = dict(cookie, origin="https://other.example")
            body = dict(self.booking_payload(slot), phone=phone, otp="")
            self.call("/reservations", body, untrusted, expected=403)
            self.call("/reservations", body, cookie)
            self.call("/demo/player", {"unused": 1}, expected=404)

    def test_google_signin(self):
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "example", "GOOGLE_CLIENT_SECRET": "test",
                                     "TURF_PUBLIC_ORIGIN": "https://example.test"}):
            response = self.call("/auth/google", expected=303)[2]
            cookie = response["set-cookie"].split(";")[0]
            state = cookie.split("=")[1].split(".")[0]
            self.call("/auth/google/callback?code=test&state=wrong", headers={"cookie": cookie}, expected=400)
            with patch("provider_auth.provider_call", side_effect=[
                {"access_token": "test"}, {"sub": key(), "name": "Google Player"}
            ]):
                self.call("/auth/google/callback?code=test&state="+state, headers={"cookie": cookie}, expected=303)


    def available_slot(self):
        _, slots, _ = self.call("/slots")
        return next(slot for slot in slots if slot["status"] == "open")

    def booking_payload(self, slot, name="Organizer", playing=True):
        return {"slot_id": slot["id"], "name": name, "phone": "9000000000", "otp": "123456",
                "request_key": key(), "playing": playing}

    def create_game(self, playing=True):
        slot = self.available_slot()
        booking = self.call("/reservations", self.booking_payload(slot, playing=playing))[1]
        path = "/games/" + booking["key"]
        manager = {"X-Game-Manager": booking["manager"]}
        advance = {"event_key": key(), "expected_amount": slot["price"] // 4}
        self.call(path + "/payments", advance, manager, expected=204)
        self.call(path + "/payments", advance, manager, expected=204)
        return slot, path, manager

    @unittest.skipUnless(
        (Path(__file__).resolve().parent.parent / "frontend" / "dist" / "index.html").is_file(),
        "Build the frontend to verify the production web routes",
    )
    def test_built_web_routes(self):
        for page in ("/", "/owner", "/game/example"):
            _, html, headers = self.call(page, web=True)
            self.assertIn("text/html", headers["content-type"])
            self.assertIn('id="root"', html)
        _, manifest, _ = self.call("/manifest.webmanifest", web=True)
        self.assertEqual(json.loads(manifest)["name"], "Turf Manager")
        _, worker, _ = self.call("/sw.js", web=True)
        self.assertIn("addEventListener", worker)
        _, offline, _ = self.call("/offline.html", web=True)
        self.assertIn("Reconnect", offline)

    def test_concurrent_holds_and_idempotent_retry(self):
        slot = self.available_slot()
        payloads = [self.booking_payload(slot, "Organizer " + str(index)) for index in range(12)]
        barrier = Barrier(len(payloads), timeout=15)

        def compete(body):
            barrier.wait()
            return self.call("/reservations", body, expected=(200, 409))

        started = perf_counter()
        with ThreadPoolExecutor(max_workers=len(payloads)) as pool:
            results = list(pool.map(compete, payloads))
        elapsed = perf_counter() - started
        winners = [(body, result) for body, (status, result, _) in zip(payloads, results) if status == 200]
        self.assertEqual(len(winners), 1)
        print(f"{engine.dialect.name}: {len(payloads)} requests, {len(winners)} hold, "
              f"{len(results) - len(winners)} conflicts, {elapsed:.3f}s")
        body, original = winners[0]
        self.assertEqual(self.call("/reservations", body)[1], original)
        self.call("/games/" + original["key"], expected=404)

    def test_roster_capacity_payments_and_credit(self):
        slot, path, manager = self.create_game()
        public = self.call(path)[1]
        self.assertIsNone(public["roster"])
        self.assertEqual(public["received"], slot["price"] // 4)
        self.assertEqual(public["count"], 1)
        guest = self.call(path + "/rsvp", {"name": "Guest", "status": "in"})[1]["player_token"]
        viewer = {"X-Game-Player": guest}
        player = self.call(path, headers=viewer)[1]["player"]
        self.assertEqual(player["balance"], slot["price"] // 2)
        payment = {"event_key": key(), "player_token": guest, "expected_amount": player["balance"]}
        self.call(path + "/payments", payment, expected=204)
        self.call(path + "/payments", payment, expected=204)
        self.call(path + "/rsvp", {"name": "Third", "status": "in"})
        guest_view = self.call(path, headers=viewer)[1]["player"]
        self.assertLess(guest_view["balance"], 0)
        self.assertEqual(guest_view["paid"], payment["expected_amount"])
        for index in range(slot["capacity"] - 3):
            self.call(path + "/rsvp", {"name": "Player " + str(index), "status": "in"})
        self.call(path + "/rsvp", {"name": "Overflow", "status": "in"}, expected=409)
        roster = self.call(path, headers=manager)[1]["roster"]
        self.assertEqual(sum(player["share"] for player in roster), slot["price"])
        self.call(path + "/rsvp", {"name": "Guest", "status": "out", "player_token": guest})
        self.call(path + "/rsvp", {"name": "Substitute", "status": "in"})
        self.assertEqual(self.call(path, headers=viewer)[1]["player"]["balance"], -payment["expected_amount"])

    def test_owner_and_manual_booking(self):
        self.call("/owner/slots", expected=401)
        self.call("/owner/login", {"pin": "incorrect"}, expected=401)
        headers = self.call(
            "/owner/login", {"pin": os.getenv("TURF_OWNER_PIN", "246810")}, expected=204,
        )[2]
        owner = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        slot = self.available_slot()
        route = "/owner/slots/" + str(slot["id"])
        self.call(route, {"action": "block"}, owner, expected=204)
        self.call("/reservations", self.booking_payload(slot), expected=409)
        self.call(route, {"action": "unblock"}, owner, expected=204)
        self.call(route, {"action": "manual", "organizer": "Phone booking"}, owner, expected=204)
        slots = self.call("/owner/slots", headers=owner)[1]
        result = next(row for row in slots if row["id"] == slot["id"])
        self.assertEqual((result["status"], result["organizer"], result["received"]), ("confirmed", "Phone booking", 0))
        price_route = "/owner/pitches/" + str(slot["court_id"]) + "/price"
        rupees = slot["price"] // 100 + 100
        self.call(price_route, {"hourly_rupees": rupees}, expected=401)
        self.call(price_route, {"hourly_rupees": rupees}, owner, expected=204)
        refreshed = next(row for row in self.call("/owner/slots", headers=owner)[1] if row["id"] == slot["id"])
        self.assertEqual(refreshed["price"], rupees * 100)
        self.assertEqual(refreshed["booking_total"], slot["price"])

    def test_storage_rejects_overlaps_and_ledger_mutation(self):
        slot, path, _ = self.create_game()
        with self.assertRaises(DBAPIError), transaction() as connection:
            connection.execute(insert(bookings).values(
                slot_id=slot["id"], court_id=slot["court_id"],
                starts=slot["starts"] + 60, ends=slot["ends"] + 60,
                status="confirmed", organizer="Second organizer", total=slot["price"],
                advance=0, share_token=key(), manager_token=key(),
            ))
        with self.assertRaises(DBAPIError), transaction() as connection:
            booking_id = connection.scalar(select(bookings.c.id).where(bookings.c.share_token == path.rsplit("/", 1)[1]))
            connection.execute(update(ledger).where(ledger.c.booking_id == booking_id).values(amount=1))

    def test_tenant_boundaries_and_logout(self):
        from owners import provision
        email = "harbour@example.test"
        password = key()
        provision(email, "harbour", password)
        headers = self.call("/owner/login", {"email": email, "password": password}, expected=204)[2]
        auth = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        rows = self.call("/owner/slots", headers=auth)[1]
        self.assertEqual({row["court_id"] for row in rows}, {3})
        other = self.available_slot()
        self.call(f"/owner/slots/{other['id']}", {"action": "block"}, auth, expected=404)
        self.call("/owner/pitches/1/price", {"hourly_rupees": 800}, auth, expected=404)
        self.call("/owner/logout", {"logout": True}, auth, expected=204)
        self.call("/owner/slots", headers=auth, expected=401)

    def test_test_gateway_retries_and_refunds(self):
        config = {
            "TURF_CHECKOUT": "razorpay-test", "RAZORPAY_KEY_ID": "rzp_test_fixture",
            "RAZORPAY_KEY_SECRET": key(), "RAZORPAY_WEBHOOK_SECRET": key(),
        }
        order_id = "order_" + key()
        slot = self.available_slot()
        amount = slot["price"] // 4
        booking = self.call("/reservations", self.booking_payload(slot))[1]
        path = "/games/" + booking["key"]
        manager = {"X-Game-Manager": booking["manager"]}

        def notify(event, identifier, valid=True):
            entity, status = event.split(".")
            data = {"id": identifier, "amount": amount, "currency": "INR",
                    "status": status, "order_id": order_id, "payment_id": "pay_ok"}
            body = {"event": event, "payload": {entity: {"entity": data}}}
            signature = hmac.digest(config["RAZORPAY_WEBHOOK_SECRET"].encode(),
                                    json.dumps(body).encode(), "sha256").hex()
            self.call("/razorpay/webhook", body, {"X-Razorpay-Signature": signature if valid else "wrong"},
                      expected=204 if valid else 400)

        with patch.dict(os.environ, config), patch("gateway.create_order", return_value=order_id) as create:
            payload = {"expected_amount": amount, "event_key": key()}
            for _ in range(2):
                self.assertEqual(self.call(path + "/payments", payload, manager)[1]["order_id"], order_id)
            create.assert_called_once()
            notify("payment.captured", "pay_ok", False)
            notify("payment.failed", "pay_failed")
            self.assertEqual(self.call(path, headers=manager)[1]["status"], "held")
            for _ in range(2):
                notify("payment.captured", "pay_ok")
            self.assertEqual(self.call(path)[1]["received"], amount)
            for _ in range(2):
                notify("refund.processed", "rfnd_ok")
            self.assertEqual(self.call(path)[1]["received"], 0)

    def test_reminder_retry_and_free_cancellation(self):
        from store import reminders
        from worker import run_due
        from time import time

        auth = self.call("/owner/login", {"pin": os.getenv("TURF_OWNER_PIN", "246810")}, expected=204)[2]
        owner = {"Cookie": auth["Set-Cookie"].split(";")[0]}
        slot = next(row for row in self.call("/slots")[1]
                    if row["starts"] > time() + 90000 and row["status"] == "open")
        booking = self.call("/reservations", self.booking_payload(slot))[1]
        path = "/games/" + booking["key"]
        manager = {"X-Game-Manager": booking["manager"]}
        self.call(path + "/payments", {"event_key": key(), "expected_amount": slot["price"] // 4},
                  manager, expected=204)
        with transaction() as db:
            booking_id = db.scalar(select(bookings.c.id).where(bookings.c.share_token == booking["key"]))
            db.execute(update(reminders).where(reminders.c.booking_id == booking_id).values(due=1))
        def unavailable(_):
            raise OSError("Test channel unavailable")
        run_due(1, unavailable)
        run_due(61)
        jobs = self.call("/owner/reminders", headers=owner)[1]
        mine = [row for row in jobs if row["booking_id"] == booking_id]
        self.assertEqual(len(mine), 2)
        self.assertTrue(all(job["attempts"] == 2 and job["status"] == "previewed" for job in mine))
        self.call("/owner/slots/" + str(slot["id"]), {"action": "cancel"}, owner, expected=204)
        self.assertEqual(self.call(path)[1]["received"], 0)
        self.assertEqual(self.call("/owner/events", headers=owner)[0], 200)

    def test_stale_price_releases_slot(self):
        slot = self.available_slot()
        body = self.booking_payload(slot)
        body["expected_total"] = slot["price"] + 100
        self.call("/reservations", body, expected=409)
        body["expected_total"] = slot["price"]
        self.call("/reservations", body)

    def test_waitlist_expiry_and_substitute_race(self):
        slot, path, manager = self.create_game()
        def join(name, status="in", **extra):
            return self.call(path + "/rsvp", dict(name=name, status=status, **extra))[1]["player_token"]

        team = [join(str(index)) for index in range(slot["capacity"] - 1)]
        first = join("First", "waiting")
        second = join("Second", "waiting")
        join("Leaver", "out", player_token=team[0])
        def offer(value):
            return self.call(path, headers={"X-Game-Player": value})[1]["player"]["offer"]
        self.assertTrue(offer(first)["expires"])
        self.assertFalse(offer(second)["expires"])
        self.call(path + "/rsvp", {"name": "Jump", "status": "in"}, expected=409)
        with transaction() as db:
            db.execute(update(queue).where(queue.c.expires.is_not(None)).values(expires=1))
        self.assertTrue(offer(second)["expires"])
        join("Second", player_token=second)
        join("Out", "out", player_token=team[1])
        code = self.call(path + "/substitute", {"create": True}, manager)[1]["code"]
        def claim(index):
            return self.call(path + "/rsvp", {"name": str(index), "status": "in", "substitute": code},
                             expected=(200, 409))[0]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(claim, range(4)))
        self.assertEqual(results.count(200), 1)
        self.assertEqual(self.call(path)[1]["count"], slot["capacity"])

    def test_weekly_conflicts_and_cancellation(self):
        _, path, manager = self.create_game()
        body = {"weeks": 2}
        preview = self.call(path + "/repeat", body, manager)[1]
        self.assertTrue(all(item["open"] for item in preview))
        body["prices"] = [item["price"] for item in preview]
        games = self.call(path + "/repeat", body, manager)[1]
        self.assertEqual(len(games), 2)
        self.call(path + "/repeat", body, manager, expected=409)
        first = games[0]
        self.call("/games/" + first["key"] + "/cancel", {"ok": True},
                  {"X-Game-Manager": first["manager"]}, expected=204)
        self.assertEqual(self.call("/games/" + games[1]["key"])[1]["status"], "confirmed")
        self.call(path + "/cancel?following=true", {"ok": True}, manager, expected=204)
        self.assertEqual(self.call("/games/" + games[1]["key"])[1]["status"], "cancelled")

    def test_staff_attendance_reports_and_sample(self):
        from owners import provision
        password = key()
        email = "staff@example.test"
        provision(email, "five-yard", password, is_staff=True)
        headers = self.call("/owner/login", {"email": email, "password": password}, expected=204)[2]
        auth = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        for target in ("report", "events", "activity"):
            self.call("/owner/" + target, headers=auth, expected=403)
        self.call("/owner/pitches/1/price", {"hourly_rupees": 500}, auth, expected=403)
        self.assertNotIn("received", self.call("/owner/slots", headers=auth)[1][0])
        sample = self.call("/demo/player", {"create": True})[1]["key"]
        path = "/checkin/" + sample
        self.call(path, expected=401)
        roster = self.call(path, headers=auth)[1]["players"]
        self.assertEqual(len(roster), 9)
        for _ in range(2):
            self.call(path + "/" + str(roster[0]["id"]), {"ok": True}, auth, expected=204)
        self.assertTrue(self.call(path, headers=auth)[1]["players"][0]["created"])
        cookie = self.call("/owner/login", {"pin": os.getenv("TURF_OWNER_PIN", "246810")}, expected=204)[2]
        owner = {"Cookie": cookie["Set-Cookie"].split(";")[0]}
        self.assertTrue(self.call("/owner/report", headers=owner)[1])
        self.assertEqual(self.call("/owner/activity", headers=owner)[1][0]["actor"], email)

    def test_hold_expiry_frees_slot(self):
        slot = self.available_slot()
        result = self.call("/reservations", self.booking_payload(slot))[1]
        with transaction() as connection:
            connection.execute(update(bookings).where(bookings.c.share_token == result["key"]).values(expires=1))
        new_booking = self.call("/reservations", self.booking_payload(slot))[1]
        self.assertNotEqual(new_booking["key"], result["key"])
        manager = {"X-Game-Manager": result["manager"]}
        self.assertEqual(self.call("/games/" + result["key"], headers=manager)[1]["status"], "expired")
        self.call(
            "/games/" + result["key"] + "/payments",
            {"event_key": key(), "expected_amount": slot["price"] // 4}, manager, expected=409,
        )


if __name__ == "__main__":
    if test_directory is None and os.getenv("TURF_TEST_DATABASE") != "1":
        sys.exit("Set TURF_TEST_DATABASE=1 only when DATABASE_URL points to a disposable test database.")
    try:
        unittest.main()
    finally:
        engine.dispose()
        if test_directory is not None:
            test_directory.cleanup()
