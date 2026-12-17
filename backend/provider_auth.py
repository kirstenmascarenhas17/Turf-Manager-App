"""Provider-backed player login. Identity keys never derive from an email or display name."""
import base64
import hashlib
import json
import os
import secrets
from typing import Annotated
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, Cookie, HTTPException, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

import accounts
from production import hosted, limit, public_origin
from store import external_identities, profiles, transaction

router = APIRouter(prefix="/api/auth")


def provider_call(url, data=None, authorization=None):
    headers = {"Accept": "application/json"}
    if authorization:
        headers["Authorization"] = authorization
    request = Request(url, data=urlencode(data).encode() if data is not None else None, headers=headers)
    try:
        with urlopen(request, timeout=8) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code in (400, 404):
            raise HTTPException(400, "Verification expired or invalid.") from None
        raise HTTPException(502, "Identity service unavailable.") from None
    except (URLError, TimeoutError, ValueError):
        raise HTTPException(502, "Identity service unavailable.") from None


def config(*keys):
    return [os.getenv(key, "") for key in keys]


def twilio():
    return config("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_VERIFY_SID")


def google():
    return config("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")


@router.get("/options")
def options():
    return {"phone": all(twilio()), "google": all(google()) and bool(public_origin()), "hosted": hosted()}


def phone_call(action, data):
    sid, secret, service = twilio()
    if not all([sid, secret, service]):
        raise HTTPException(503, "SMS verification is not configured.")
    auth = base64.b64encode(f"{sid}:{secret}".encode()).decode()
    return provider_call(f"https://verify.twilio.com/v2/Services/{service}/{action}", data, "Basic "+auth)


class Phone(BaseModel):
    phone: str = Field(pattern=r"^[6-9][0-9]{9}$")


class Check(Phone):
    code: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/phone/start", status_code=204)
def phone_start(body: Phone):
    limit("sms:"+body.phone, 3, 600)
    limit("sms:all", 60, 600)
    phone_call("Verifications", {"To": "+91"+body.phone, "Channel": "sms"})


def sign_in(provider, subject, name, response, cookie):
    key = (external_identities.c.provider == provider) & (external_identities.c.subject == subject)
    try:
        with transaction() as db:
            profile = db.scalar(select(external_identities.c.profile_id).where(key))
            if not profile:
                profile = accounts.current(db, cookie) if provider == "phone" else None
                if not profile:
                    # Provider accounts have no usable password.
                    profile = db.execute(insert(profiles).values(username="tm_"+secrets.token_hex(12),
                    name=name[:60], position="Any", password_hash="")).inserted_primary_key[0]
                db.execute(insert(external_identities).values(provider=provider, subject=subject, profile_id=profile))
            accounts.start(db, response, profile, cookie)
    except IntegrityError:
        with transaction() as db:
            profile = db.scalar(select(external_identities.c.profile_id).where(key))
            if not profile:
                raise
            accounts.start(db, response, profile, cookie)


@router.post("/phone/check", status_code=204)
def phone_check(body: Check, response: Response, cookie: accounts.Session = None):
    number = "+91"+body.phone
    limit("verify:"+number, 8, 600)
    verified = phone_call("VerificationCheck", {"To": number, "Code": body.code})
    if verified.get("status") != "approved" or verified.get("to") != number:
        raise HTTPException(403, "Verification expired or invalid.")
    sign_in("phone", number, "Player", response, cookie)


def verified_phone(db, cookie, phone):
    profile = accounts.current(db, cookie)
    return profile and db.scalar(select(external_identities.c.profile_id).where(
        external_identities.c.provider == "phone", external_identities.c.subject == "+91"+phone,
        external_identities.c.profile_id == profile))


def google_redirect():
    return public_origin()+"/api/auth/google/callback"


@router.get("/google")
def google_start():
    client, secret = google()
    if not client or not secret or not public_origin():
        raise HTTPException(503, "Google sign-in is not configured.")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?"+urlencode({
        "client_id": client, "redirect_uri": google_redirect(), "response_type": "code",
        "scope": "openid profile", "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    }), status_code=303)
    response.set_cookie("turf_google", state+"."+verifier, max_age=600, httponly=True,
                        secure=hosted(), samesite="lax", path="/api/auth/google/callback")
    return response


@router.get("/google/callback")
def google_callback(code: str = "", state: str = "", cookie: accounts.Session = None,
                    turf_google: Annotated[str | None, Cookie()] = None):
    expected, _, verifier = (turf_google or "").partition(".")
    if not code or not expected or not secrets.compare_digest(state.encode(), expected.encode()):
        raise HTTPException(400, "Google sign-in expired. Start again.")
    client, secret = google()
    token = provider_call("https://oauth2.googleapis.com/token", dict(
        client_id=client, client_secret=secret, code=code, code_verifier=verifier,
        grant_type="authorization_code", redirect_uri=google_redirect())).get("access_token")
    if not token:
        raise HTTPException(502, "Google did not return an access token.")
    profile = provider_call("https://openidconnect.googleapis.com/v1/userinfo", authorization="Bearer "+token)
    if not profile.get("sub"):
        raise HTTPException(502, "Google did not return an identity.")
    response = RedirectResponse("/profile", status_code=303)
    sign_in("google", profile["sub"], profile.get("name") or "Player", response, cookie)
    response.delete_cookie("turf_google", path="/api/auth/google/callback")
    return response
