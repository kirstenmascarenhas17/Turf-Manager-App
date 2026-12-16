import base64
import hashlib
import hmac
import json
import os
from urllib.request import Request, urlopen

from fastapi import HTTPException
from sqlalchemy import func, insert, select

from store import gateway_events, ledger, orders


def enabled():
    return os.getenv("TURF_CHECKOUT") == "razorpay-test"


def key_id():
    value = os.getenv("RAZORPAY_KEY_ID", "")
    if not value.startswith("rzp_test_") or not all(
        os.getenv(name) for name in ("RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET")
    ):
        raise HTTPException(503, "Configure Razorpay test keys and webhook secret.")
    return value


def create_order(amount, receipt):
    credentials = f"{key_id()}:{os.environ['RAZORPAY_KEY_SECRET']}"
    auth = base64.b64encode(credentials.encode()).decode()
    request = Request("https://api.razorpay.com/v1/orders",
                      data=json.dumps({"amount": amount, "currency": "INR", "receipt": receipt}).encode(),
                      headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=8) as response:
            return json.load(response)["id"]
    except (OSError, ValueError, KeyError):
        raise HTTPException(502, "Could not create a test order.")


def checkout(db, booking_id, player_id, kind, amount, request_key):
    public_key = key_id()
    existing = db.execute(select(orders).where(orders.c.request_key == request_key)).first()
    if existing:
        if (existing.booking_id, existing.player_id, existing.kind, existing.amount) != (
            booking_id, player_id, kind, amount
        ):
            raise HTTPException(409, "Start a new checkout for the changed balance.")
        order_id = existing.id
    else:
        order_id = create_order(amount, hashlib.sha256(request_key.encode()).hexdigest()[:40])
        db.execute(insert(orders).values(id=order_id, request_key=request_key, booking_id=booking_id,
                                         player_id=player_id, kind=kind, amount=amount))
    return {"order_id": order_id, "amount": amount, "currency": "INR", "key": public_key}


def verify(raw, signature):
    if not enabled():
        raise HTTPException(404, "Test gateway disabled.")
    key_id()
    secret = os.environ["RAZORPAY_WEBHOOK_SECRET"].encode()
    expected = hmac.new(secret, raw, "sha256").hexdigest()
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(400, "Invalid webhook signature.")
    try:
        event = json.loads(raw)
        kind = event["event"]
        if kind not in ("payment.captured", "payment.failed", "refund.processed"):
            return None
        refund = kind == "refund.processed"
        entity = event["payload"]["refund" if refund else "payment"]["entity"]
        if entity["currency"] != "INR" or entity["status"] != kind.split(".")[1]:
            raise ValueError
        if type(entity["amount"]) is not int or entity["amount"] <= 0:
            raise ValueError
        return {
            "key": kind + ":" + entity["id"], "status": kind, "amount": entity["amount"],
            "payment_id": entity["payment_id"] if refund else entity["id"],
            "order_id": None if refund else entity["order_id"],
        }
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Malformed gateway event.")


def resolve_order(db, event):
    if event["status"] == "refund.processed":
        event["order_id"] = db.scalar(select(gateway_events.c.order_id).where(
            gateway_events.c.key == "payment.captured:" + event["payment_id"],
        ))
        if not event["order_id"]:
            raise HTTPException(409, "Capture pending. Retry delivery.")
    return db.execute(select(orders).where(orders.c.id == event["order_id"])).first()


def apply_event(db, event, order, payable):
    if db.scalar(select(gateway_events.c.key).where(gateway_events.c.key == event["key"])):
        return False
    kind = order.kind
    if event["status"] == "refund.processed":
        kind = "refund"
        refunded = db.scalar(select(func.sum(gateway_events.c.amount)).where(
            gateway_events.c.payment_id == event["payment_id"], gateway_events.c.status == "refund.processed",
        )) or 0
        if refunded + event["amount"] > order.amount:
            raise HTTPException(409, "Refund exceeds capture.")
    elif event["amount"] != order.amount:
        raise HTTPException(409, "Order amount mismatch.")
    elif event["status"] == "payment.captured" and not payable:
        event["status"] = "review"
    db.execute(insert(gateway_events).values(**event))
    if event["status"] in ("payment.failed", "review"):
        return False
    db.execute(insert(ledger).values(
        booking_id=order.booking_id, player_id=order.player_id, kind=kind,
        amount=event["amount"], event_key=event["key"],
    ))
    return kind == "advance"
