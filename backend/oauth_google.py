"""Google OAuth 2.0 / OpenID Connect helpers for ScholarGo.

Uses Google's official google-auth ID token verification library and never
auto-merges unverified emails into existing password accounts.
"""

import hmac
import os
import secrets
from urllib.parse import urlencode

import requests

from security import is_placeholder_value

try:
    from google.auth.transport import requests as google_auth_requests
    from google.oauth2 import id_token as google_id_token
except ImportError:  # pragma: no cover - surfaced explicitly at runtime
    google_auth_requests = None
    google_id_token = None

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
ALLOWED_GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


def get_google_oauth_config():
    client_id = (os.environ.get("GOOGLE_CLIENT_ID") or "").strip()
    client_secret = (os.environ.get("GOOGLE_CLIENT_SECRET") or "").strip()
    redirect_uri = (os.environ.get("GOOGLE_REDIRECT_URI") or "").strip()
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }


def is_google_oauth_configured():
    cfg = get_google_oauth_config()
    return (
        bool(cfg["client_id"])
        and bool(cfg["client_secret"])
        and not is_placeholder_value(cfg["client_id"])
        and not is_placeholder_value(cfg["client_secret"])
        and google_id_token is not None
        and google_auth_requests is not None
    )


def build_google_authorize_url(redirect_uri, state, nonce):
    cfg = get_google_oauth_config()
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "prompt": "select_account",
        "access_type": "online",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


def exchange_google_code(code, redirect_uri, timeout=10):
    cfg = get_google_oauth_config()
    resp = requests.post(
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=timeout,
    )
    try:
        payload = resp.json() if resp.content else {}
    except ValueError:
        payload = {}
    if resp.status_code != 200 or not isinstance(payload, dict) or not payload.get("id_token"):
        err_desc = (
            (payload.get("error_description") or payload.get("error"))
            if isinstance(payload, dict)
            else None
        ) or "Token exchange failed."
        raise ValueError(str(err_desc))
    return payload


def verify_google_id_token(token_str, expected_nonce=None, client_id=None):
    """Verify Google OIDC ID token signature, issuer, audience, expiry, nonce, and verified email."""
    if not token_str or not isinstance(token_str, str):
        raise ValueError("Missing Google ID token.")
    if google_id_token is None or google_auth_requests is None:
        raise RuntimeError("Google OAuth verification dependencies are not installed.")

    cfg = get_google_oauth_config()
    audience = (client_id or cfg["client_id"] or "").strip()
    if not audience or is_placeholder_value(audience):
        raise RuntimeError("GOOGLE_CLIENT_ID is not configured.")

    req = google_auth_requests.Request()
    idinfo = google_id_token.verify_oauth2_token(token_str, req, audience=audience)
    if not isinstance(idinfo, dict):
        raise ValueError("Invalid Google ID token payload.")

    issuer = str(idinfo.get("iss") or "").strip()
    if issuer not in ALLOWED_GOOGLE_ISSUERS:
        raise ValueError("Invalid Google ID token issuer.")

    aud = str(idinfo.get("aud") or "").strip()
    if not hmac.compare_digest(aud, audience):
        raise ValueError("Google ID token audience mismatch.")

    if expected_nonce is not None:
        token_nonce = str(idinfo.get("nonce") or "")
        if not token_nonce or not hmac.compare_digest(token_nonce, str(expected_nonce)):
            raise ValueError("Google ID token nonce mismatch.")

    subject = str(idinfo.get("sub") or "").strip()
    email = str(idinfo.get("email") or "").strip().lower()
    email_verified = idinfo.get("email_verified")
    if not subject or not email:
        raise ValueError("Google token is missing subject or email claims.")
    if email_verified is not True:
        raise PermissionError("Google account email is not verified.")

    full_name = str(idinfo.get("name") or email.split("@", 1)[0]).strip()[:100]
    return {
        "sub": subject,
        "email": email,
        "email_verified": True,
        "full_name": full_name or "ScholarGo Student",
    }


def generate_oauth_state_pair():
    return secrets.token_urlsafe(32), secrets.token_urlsafe(32)
