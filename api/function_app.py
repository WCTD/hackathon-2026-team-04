import json
import logging
import os
import runpy
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import azure.functions as func

API_DIR = Path(__file__).resolve().parent
BACKEND_DIR = API_DIR / "backend"
RUNTIME_CONFIG_PATH = API_DIR / "runtime_config.json"
SEED_DB_PATH = API_DIR / "database" / "scholargo_seed.db"
DEFAULT_RUNTIME_DB = "/tmp/scholargo.db"
DEFAULT_SITE_ORIGIN = "https://ashy-rock-0e2c7060f.8.azurestaticapps.net"


def _load_bundled_runtime_config() -> None:
    """Load CI-bundled config from GitHub Secrets without overriding Azure App Settings."""
    if not RUNTIME_CONFIG_PATH.exists():
        return
    try:
        data = json.loads(RUNTIME_CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return
        loaded = 0
        for key, value in data.items():
            if not isinstance(key, str) or not isinstance(value, str):
                continue
            cleaned = value.strip()
            if cleaned and not os.environ.get(key):
                os.environ[key] = cleaned
                loaded += 1
        logging.info("Loaded %d runtime config value(s) from runtime_config.json.", loaded)
    except Exception:
        logging.exception("Failed to read bundled runtime_config.json.")


_load_bundled_runtime_config()

for entry in (str(BACKEND_DIR), str(API_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)


def _resolve_writable_db_path() -> str:
    """Use configured absolute writable path, otherwise fall back to /tmp/scholargo.db."""
    configured = (os.environ.get("SCHOLARGO_DATABASE") or "").strip()
    if configured and Path(configured).is_absolute():
        candidate = Path(configured)
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            probe = candidate.parent / ".scholargo_write_probe"
            probe.touch()
            probe.unlink(missing_ok=True)
            return str(candidate)
        except OSError:
            logging.warning(
                "SCHOLARGO_DATABASE=%s is not writable; falling back to %s.",
                configured,
                DEFAULT_RUNTIME_DB,
            )
    elif configured:
        logging.warning(
            "SCHOLARGO_DATABASE=%s is relative (read-only on Azure Functions); using %s.",
            configured,
            DEFAULT_RUNTIME_DB,
        )
    return DEFAULT_RUNTIME_DB


RUNTIME_DB_PATH = _resolve_writable_db_path()
os.environ["SCHOLARGO_DATABASE"] = RUNTIME_DB_PATH
os.environ["SCHOLARGO_SERVE_FRONTEND"] = "0"
os.environ.setdefault("SCHOLARGO_TRUST_PROXY", "1")
os.environ.setdefault("SCHOLARGO_TRUST_PROXY_HOPS", "1")
os.environ.setdefault("SCHOLARGO_COOKIE_SECURE", "1")
os.environ.setdefault("SCHOLARGO_ENABLE_CLEANUP_THREAD", "0")
os.environ.setdefault("SCHOLARGO_ALLOWED_ORIGINS", DEFAULT_SITE_ORIGIN)
os.environ.setdefault("SCHOLARGO_FRONTEND_ORIGIN", DEFAULT_SITE_ORIGIN)


def _bootstrap_database_file(target_db_path: str) -> None:
    """Atomically copy pre-seeded SQLite catalogue into /tmp if missing or empty."""
    target = Path(target_db_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and target.stat().st_size > 0:
        return

    if SEED_DB_PATH.exists() and SEED_DB_PATH.stat().st_size > 0:
        fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".scholargo_init_")
        os.close(fd)
        try:
            shutil.copy2(SEED_DB_PATH, tmp_name)
            os.replace(tmp_name, target)
            logging.info("Copied pre-seeded database to %s.", target)
        except Exception:
            Path(tmp_name).unlink(missing_ok=True)
            raise


_bootstrap_database_file(RUNTIME_DB_PATH)

from app import app as flask_app  # noqa: E402

# azure-functions-python-worker serializes an absent cookie domain ("") as
# NullableString(""), causing Azure SWA to reject/strip Set-Cookie headers.
# Explicitly pin SESSION_COOKIE_DOMAIN to the site hostname when deployed.
_cookie_host = urlsplit(
    os.environ.get("SCHOLARGO_FRONTEND_ORIGIN", DEFAULT_SITE_ORIGIN)
).hostname
if _cookie_host and _cookie_host not in ("localhost", "127.0.0.1"):
    flask_app.config["SESSION_COOKIE_DOMAIN"] = _cookie_host
    flask_app.config["SESSION_COOKIE_PATH"] = "/"


def _seed_if_empty() -> None:
    """Fallback seeder when no pre-seeded DB bundle is present."""
    from db import get_db_connection

    conn = get_db_connection()
    try:
        sch_count = conn.execute("SELECT COUNT(*) FROM scholarships").fetchone()[0]
        portal_count = conn.execute("SELECT COUNT(*) FROM discovery_portals").fetchone()[0]
    finally:
        conn.close()

    if sch_count == 0:
        from import_catalogue import DEFAULT_CATALOGUE_PATH, import_catalogue

        report = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=RUNTIME_DB_PATH,
            dry_run=False,
            create_backup=False,
        )
        if report.get("rejected"):
            raise RuntimeError(f"Catalogue import rejected records: {report['rejected']}")
        logging.info("Seeded scholarship catalogue into %s.", RUNTIME_DB_PATH)

    if portal_count == 0:
        seed_script = BACKEND_DIR / "seed.py"
        if seed_script.exists():
            runpy.run_path(str(seed_script), run_name="__main__")
            logging.info("Seeded discovery portals into %s.", RUNTIME_DB_PATH)


try:
    _seed_if_empty()
except Exception:
    logging.exception("ScholarGO automatic database seeding failed.")


app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.route(
    route="{*route}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
def flask_proxy(
    req: func.HttpRequest,
    context: func.Context,
) -> func.HttpResponse:
    response = func.WsgiMiddleware(flask_app.wsgi_app).handle(req, context)
    cookie_list = (
        response.headers.get_all("Set-Cookie")
        if hasattr(response.headers, "get_all")
        else []
    )
    response.headers["X-ScholarGo-Cookie-Count"] = str(len(cookie_list))
    return response
