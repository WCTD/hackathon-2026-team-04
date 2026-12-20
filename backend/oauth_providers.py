"""Unified multi-provider OAuth 2.0 / OIDC registry for ScholarGo.

Wraps backend/oauth_google.py and adds config-driven support for:
GitHub and Discord.
"""

import base64
import hashlib
import os
import secrets
from urllib.parse import urlencode

import requests

from oauth_google import (
    build_google_authorize_url,
    exchange_google_code,
    generate_oauth_state_pair,
    get_google_oauth_config,
    is_google_oauth_configured,
    verify_google_id_token,
)
from security import is_placeholder_value

SUPPORTED_OAUTH_PROVIDERS = (
    "google",
    "github",
    "discord",
)


def _b64url_encode(raw_bytes):
    return base64.urlsafe_b64encode(raw_bytes).rstrip(b"=").decode("ascii")


def generate_pkce_pair():
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, _b64url_encode(digest)


PROVIDER_REGISTRY = {
    "google": {
        "id": "google",
        "name": "Google",
        "supports_email": True,
        "configured_hint": "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET",
    },
    "github": {
        "id": "github",
        "name": "GitHub",
        "supports_email": True,
        "configured_hint": "GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET",
    },
    "discord": {
        "id": "discord",
        "name": "Discord",
        "supports_email": True,
        "configured_hint": "DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET",
    },
}


def normalize_provider_id(provider):
    key = str(provider or "").strip().lower()
    return key if key in PROVIDER_REGISTRY else None


def get_provider_config(provider):
    key = normalize_provider_id(provider)
    if not key:
        return None
    if key == "google":
        return get_google_oauth_config()
    if key == "github":
        return {
            "client_id": (os.environ.get("GITHUB_CLIENT_ID") or "").strip(),
            "client_secret": (os.environ.get("GITHUB_CLIENT_SECRET") or "").strip(),
            "redirect_uri": (os.environ.get("GITHUB_REDIRECT_URI") or "").strip(),
        }
    if key == "discord":
        return {
            "client_id": (os.environ.get("DISCORD_CLIENT_ID") or "").strip(),
            "client_secret": (os.environ.get("DISCORD_CLIENT_SECRET") or "").strip(),
            "redirect_uri": (os.environ.get("DISCORD_REDIRECT_URI") or "").strip(),
        }
    return None


def is_provider_configured(provider):
    key = normalize_provider_id(provider)
    if not key:
        return False
    if key == "google":
        return is_google_oauth_configured()
    cfg = get_provider_config(key) or {}
    return (
        bool(cfg.get("client_id"))
        and bool(cfg.get("client_secret"))
        and not is_placeholder_value(cfg.get("client_id"))
        and not is_placeholder_value(cfg.get("client_secret"))
    )


def list_provider_metadata(next_path="/pages/account.html"):
    items = []
    for key in SUPPORTED_OAUTH_PROVIDERS:
        meta = PROVIDER_REGISTRY[key]
        items.append({
            "id": meta["id"],
            "name": meta["name"],
            "enabled": is_provider_configured(key),
            "configured_hint": meta["configured_hint"],
            "start_url": f"/api/auth/{key}/start?next={urlencode({'n': next_path})[2:]}",
            "supports_email": meta["supports_email"],
        })
    return items


def build_provider_authorize_url(provider, redirect_uri, state, nonce=None, code_challenge=None):
    key = normalize_provider_id(provider)
    if not key:
        raise ValueError("Unsupported OAuth provider.")
    if key == "google":
        return build_google_authorize_url(redirect_uri, state, nonce)

    cfg = get_provider_config(key)
    if key == "github":
        params = {
            "client_id": cfg["client_id"],
            "redirect_uri": redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        }
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "S256"
        return f"https://github.com/login/oauth/authorize?{urlencode(params)}"

    if key == "discord":
        params = {
            "client_id": cfg["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "identify email",
            "state": state,
        }
        if code_challenge:
            params["code_challenge"] = code_challenge
            params["code_challenge_method"] = "S256"
        return f"https://discord.com/api/oauth2/authorize?{urlencode(params)}"

    raise ValueError("Unsupported OAuth provider.")


def exchange_provider_code(provider, code, redirect_uri, code_verifier=None, timeout=10):
    key = normalize_provider_id(provider)
    if not key:
        raise ValueError("Unsupported OAuth provider.")
    if key == "google":
        return exchange_google_code(code, redirect_uri, timeout=timeout)

    cfg = get_provider_config(key)
    if key == "github":
        data = {
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "code": code,
            "redirect_uri": redirect_uri,
        }
        if code_verifier:
            data["code_verifier"] = code_verifier
        resp = requests.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data=data,
            timeout=timeout,
        )
    elif key == "discord":
        data = {
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
        }
        if code_verifier:
            data["code_verifier"] = code_verifier
        resp = requests.post(
            "https://discord.com/api/oauth2/token",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=data,
            timeout=timeout,
        )
    else:
        raise ValueError("Unsupported OAuth provider.")

    try:
        payload = resp.json() if resp.content else {}
    except ValueError:
        payload = {}

    if resp.status_code != 200 or not isinstance(payload, dict) or payload.get("error"):
        err_msg = (
            payload.get("error_description")
            or payload.get("error_message")
            or payload.get("error")
            if isinstance(payload, dict)
            else None
        ) or f"{PROVIDER_REGISTRY[key]['name']} token exchange failed."
        raise ValueError(str(err_msg))

    if not payload.get("access_token") and not payload.get("id_token"):
        raise ValueError(f"{PROVIDER_REGISTRY[key]['name']} token response missing credentials.")
    return payload


def resolve_provider_identity(provider, tokens, expected_nonce=None, timeout=10):
    """Fetch and normalize user identity from provider tokens.

    Returns:
        {
            "sub": str,
            "email": str,
            "email_verified": bool,
            "full_name": str,
        }
    """
    key = normalize_provider_id(provider)
    if not key:
        raise ValueError("Unsupported OAuth provider.")

    if key == "google":
        return verify_google_id_token(tokens["id_token"], expected_nonce=expected_nonce)

    if key == "github":
        access_token = tokens.get("access_token")
        if not access_token:
            raise ValueError("Missing GitHub access token.")
        headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"}
        u_resp = requests.get("https://api.github.com/user", headers=headers, timeout=timeout)
        user_json = u_resp.json() if u_resp.content else {}
        subject = str(user_json.get("id") or "").strip()
        if u_resp.status_code != 200 or not subject:
            raise ValueError("Unable to fetch GitHub user profile.")

        e_resp = requests.get("https://api.github.com/user/emails", headers=headers, timeout=timeout)
        emails_json = e_resp.json() if (e_resp.status_code == 200 and e_resp.content) else []
        chosen_email = None
        if isinstance(emails_json, list):
            for entry in emails_json:
                if isinstance(entry, dict) and entry.get("primary") and entry.get("verified") is True and entry.get("email"):
                    chosen_email = str(entry["email"]).strip().lower()
                    break
            if not chosen_email:
                for entry in emails_json:
                    if isinstance(entry, dict) and entry.get("verified") is True and entry.get("email"):
                        chosen_email = str(entry["email"]).strip().lower()
                        break

        if not chosen_email:
            raise PermissionError("GitHub account must have a verified email address.")

        full_name = str(user_json.get("name") or user_json.get("login") or chosen_email.split("@", 1)[0]).strip()[:100]
        return {
            "sub": subject,
            "email": chosen_email,
            "email_verified": True,
            "full_name": full_name or "GitHub Student",
        }

    if key == "discord":
        access_token = tokens.get("access_token")
        if not access_token:
            raise ValueError("Missing Discord access token.")
        resp = requests.get(
            "https://discord.com/api/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=timeout,
        )
        profile = resp.json() if resp.content else {}
        subject = str(profile.get("id") or "").strip()
        if resp.status_code != 200 or not subject:
            raise ValueError("Unable to fetch Discord profile.")
        email = str(profile.get("email") or "").strip().lower()
        if not email or profile.get("verified") is not True:
            raise PermissionError("Discord account email must be verified.")
        full_name = str(profile.get("global_name") or profile.get("username") or email.split("@", 1)[0]).strip()[:100]
        return {
            "sub": subject,
            "email": email,
            "email_verified": True,
            "full_name": full_name or "Discord Student",
        }

    raise ValueError("Unsupported OAuth provider.")
