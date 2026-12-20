"""Security helpers: CSRF/Origin verification, rate limiting, secret checks, and headers."""

from collections import defaultdict, deque
import hmac
import ipaddress
import os
import re
import secrets
import threading
import time
from urllib.parse import urlparse

PLACEHOLDER_PATTERNS = (
    "replace_with_",
    "replace-with-",
    "your_",
    "your-",
    "changeme",
    "change-me",
    "paste_your",
    "paste-your",
    "example_key",
    "placeholder",
)

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


WEAK_SECRET_VALUES = frozenset({
    "dev",
    "development",
    "secret",
    "secret_key",
    "supersecret",
    "password",
    "123456",
    "12345678",
    "scholargo",
    "test",
    "testing",
    "default",
})


def is_placeholder_value(value):
    if not isinstance(value, str):
        return True
    cleaned = value.strip()
    if not cleaned:
        return True
    folded = cleaned.casefold()
    return any(folded.startswith(pat) or pat in folded for pat in PLACEHOLDER_PATTERNS)


def validate_secret_strength(value, min_length=32):
    """Validate that a production secret is non-empty, non-placeholder, and has sufficient length/entropy."""
    if not isinstance(value, str):
        return False, "Secret key must be a string."
    cleaned = value.strip()
    if not cleaned or is_placeholder_value(cleaned):
        return False, "Secret key is missing or still a placeholder value."
    if cleaned.casefold() in WEAK_SECRET_VALUES:
        return False, "Secret key uses a known weak default value."
    if len(cleaned) < min_length:
        return False, f"Secret key must be at least {min_length} characters long."
    if len(set(cleaned)) < 8:
        return False, "Secret key must contain at least 8 distinct characters."
    return True, None


def clean_plain_text(value, max_length=1000, preserve_newlines=False):
    if not isinstance(value, str):
        return ""
    stripped = CONTROL_CHARS_RE.sub("", value)
    if preserve_newlines:
        lines = [" ".join(line.split()) for line in stripped.splitlines()]
        cleaned = "\n".join(lines).strip()
    else:
        cleaned = " ".join(stripped.split())
    return cleaned[:max_length]


def is_valid_https_url(value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc) and not any(ch.isspace() for ch in value.strip())


def is_safe_relative_redirect(target):
    if not isinstance(target, str) or not target.strip():
        return False
    cleaned = target.strip()
    if not cleaned.startswith("/") or cleaned.startswith("//") or "\\" in cleaned:
        return False
    parsed = urlparse(cleaned)
    return not parsed.scheme and not parsed.netloc


def get_or_create_csrf_token(session):
    token = session.get("_csrf_token")
    if not isinstance(token, str) or len(token) < 24:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def extract_request_origin(request):
    origin = (request.headers.get("Origin") or "").strip()
    if origin:
        return origin.rstrip("/")
    referer = (request.headers.get("Referer") or "").strip()
    if referer:
        try:
            parsed = urlparse(referer)
            if parsed.scheme and parsed.netloc:
                return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        except ValueError:
            return None
    return None


def validate_browser_csrf(request, session, allowed_origins):
    """Validate Origin/Sec-Fetch-Site and X-CSRF-Token for browser-initiated mutating requests."""
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return True, None

    sec_fetch_site = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        return False, "Cross-site state-changing request rejected."

    req_origin = extract_request_origin(request)
    host_origin = request.host_url.rstrip("/") if request.host_url else None
    valid_origins = {o.rstrip("/") for o in allowed_origins if o}
    if host_origin:
        valid_origins.add(host_origin)

    if req_origin and req_origin not in valid_origins:
        return False, "Origin not allowed."

    is_browser_context = bool(
        request.headers.get("Origin")
        or request.headers.get("Referer")
        or sec_fetch_site
    )
    if is_browser_context:
        expected = session.get("_csrf_token")
        provided = (request.headers.get("X-CSRF-Token") or "").strip()
        if not expected or not provided or not hmac.compare_digest(expected, provided):
            return False, "Missing or invalid CSRF token. Refresh the page and try again."

    return True, None


class RateLimiter:
    """Thread-safe, bounded, process-local in-memory sliding-window rate limiter.

    Note: Because state is held in process memory, multi-worker deployments
    must use a shared store (e.g. Redis) or reverse-proxy rate limiting.
    """

    def __init__(self, max_keys=10000):
        self._lock = threading.Lock()
        self._hits = {}
        self._windows = {}
        self._max_keys = max(100, int(max_keys))

    def _prune_locked(self, now):
        expired_keys = []
        for k, dq in self._hits.items():
            win = self._windows.get(k, 3600)
            cutoff = now - win
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                expired_keys.append(k)
        for k in expired_keys:
            self._hits.pop(k, None)
            self._windows.pop(k, None)

        while len(self._hits) >= self._max_keys:
            oldest_key = next(iter(self._hits))
            self._hits.pop(oldest_key, None)
            self._windows.pop(oldest_key, None)

    def check(self, bucket, client_key, limit, window_seconds):
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, str(client_key or "unknown")[:256])
        with self._lock:
            dq = self._hits.get(key)
            if dq is not None:
                while dq and dq[0] <= cutoff:
                    dq.popleft()
                if not dq:
                    self._hits.pop(key, None)
                    self._windows.pop(key, None)
                    dq = None

            if dq is None:
                if len(self._hits) >= self._max_keys:
                    self._prune_locked(now)
                dq = deque()
                self._hits[key] = dq
                self._windows[key] = window_seconds

            if len(dq) >= limit:
                retry_after = max(1, int(dq[0] + window_seconds - now))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._hits.clear()
            self._windows.clear()


class AccountLoginGuard:
    """Thread-safe, bounded account-level brute-force protection independent of client IP.

    Tracks failed login attempts per normalized existing account identifier so rotating
    IP addresses cannot bypass account-level lockouts, while automatically expiring
    stale lockouts and bounding memory usage so attackers cannot cause indefinite DoS
    or unbounded memory growth.
    """

    def __init__(self, max_entries=10000):
        self._lock = threading.Lock()
        self._records = {}
        self._max_entries = max(100, int(max_entries))

    def _prune_locked(self, now, default_ttl=3600):
        stale_keys = []
        for k, rec in self._records.items():
            if rec["locked_until"] <= now and not rec["failures"] and (now - rec.get("last_activity", now)) > default_ttl:
                stale_keys.append(k)
            elif rec["locked_until"] <= now and (now - rec.get("last_activity", now)) > default_ttl:
                stale_keys.append(k)
        for k in stale_keys:
            self._records.pop(k, None)

        while len(self._records) >= self._max_entries:
            oldest_key = next(iter(self._records))
            self._records.pop(oldest_key, None)

    def _entry(self, account_key, now):
        rec = self._records.get(account_key)
        if rec is None:
            if len(self._records) >= self._max_entries:
                self._prune_locked(now)
            rec = {"failures": deque(), "locked_until": 0.0, "lockout_count": 0, "last_activity": now}
            self._records[account_key] = rec
        return rec

    def check_locked(self, account_key):
        """Return (allowed, retry_after_seconds) without recording a failure."""
        key = str(account_key or "").strip().casefold()[:254]
        if not key:
            return True, 0
        now = time.monotonic()
        with self._lock:
            rec = self._records.get(key)
            if not rec:
                return True, 0
            if rec["locked_until"] > now:
                retry_after = max(1, int(rec["locked_until"] - now + 0.999))
                return False, retry_after
            if not rec["failures"] and (now - rec.get("last_activity", now)) > 3600:
                self._records.pop(key, None)
            return True, 0

    def record_failure(self, account_key, max_failures=10, window_seconds=900, base_lockout_seconds=300, max_lockout_seconds=900):
        """Record a failed login attempt for account_key and trigger bounded progressive lockout if exceeded."""
        key = str(account_key or "").strip().casefold()[:254]
        if not key:
            return True, 0
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            rec = self._entry(key, now)
            if rec["locked_until"] > now:
                retry_after = max(1, int(rec["locked_until"] - now + 0.999))
                return False, retry_after

            # Reset escalation tier if enough quiet time has elapsed since last failure/lockout
            if rec["lockout_count"] > 0 and (now - rec.get("last_activity", now)) > max(window_seconds, base_lockout_seconds * 2):
                rec["lockout_count"] = 0

            rec["last_activity"] = now
            dq = rec["failures"]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            dq.append(now)

            if len(dq) >= max_failures:
                rec["lockout_count"] += 1
                multiplier = 2 ** min(rec["lockout_count"] - 1, 2)
                lock_duration = min(max_lockout_seconds, base_lockout_seconds * multiplier)
                rec["locked_until"] = now + lock_duration
                dq.clear()
                return False, max(1, int(lock_duration))
            return True, 0

    def record_success(self, account_key):
        """Clear failure counters and lockouts upon successful login."""
        key = str(account_key or "").strip().casefold()[:254]
        if not key:
            return
        with self._lock:
            self._records.pop(key, None)

    def reset(self):
        with self._lock:
            self._records.clear()


def _normalize_ip(raw_value):
    if not raw_value or not isinstance(raw_value, str):
        return None
    candidate = raw_value.strip()
    if not candidate:
        return None
    if candidate.startswith("[") and "]" in candidate:
        candidate = candidate[1:candidate.index("]")]
    elif candidate.count(":") == 1 and "." in candidate:
        candidate = candidate.split(":", 1)[0]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def client_ip_for_request(request, trust_proxy=False, trusted_hops=1):
    """Resolve client IP safely.

    When trust_proxy is False (default), X-Forwarded-For is ignored completely.
    When trust_proxy is True, extracts the rightmost untrusted hop appended by
    the reverse proxy (rather than leftmost, which is client-spoofable).
    """
    remote = _normalize_ip(request.remote_addr or "") or "127.0.0.1"
    if not trust_proxy:
        return remote

    raw_xff = request.headers.get("X-Forwarded-For") or ""
    if not raw_xff.strip():
        return remote

    hops = [part.strip() for part in raw_xff.split(",") if part.strip()]
    if not hops:
        return remote

    hop_offset = max(1, int(trusted_hops or 1))
    target_idx = max(0, len(hops) - hop_offset)
    parsed_ip = _normalize_ip(hops[target_idx])
    return parsed_ip or remote


def apply_security_headers(response, path="", is_production=None):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=(), payment=()")
    if is_production is None:
        is_production = os.environ.get("SCHOLARGO_ENV", "").strip().lower() == "production"
    if path.startswith("/api/"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    else:
        connect_src = "'self'" if is_production else "'self' http://localhost:5000 http://127.0.0.1:5000"
        response.headers.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src {connect_src}; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
        )
    sensitive_prefixes = (
        "/api/me",
        "/api/login",
        "/api/register",
        "/api/logout",
        "/api/account",
        "/api/csrf-token",
        "/api/auth/",
        "/api/assistant/profile",
        "/api/assistant/memory",
        "/api/assistant/consent",
        "/api/assistant/guest-consent",
        "/api/admin/",
    )
    if any(path.startswith(prefix) for prefix in sensitive_prefixes):
        response.headers["Cache-Control"] = "no-store"
    return response
