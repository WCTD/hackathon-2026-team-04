import hashlib
import json
import logging
import os
import runpy
import sys
import urllib.error
import urllib.request
from pathlib import Path

import azure.functions as func

API_DIR = Path(__file__).resolve().parent
BACKEND_DIR = API_DIR / "backend"

for p in (str(BACKEND_DIR), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("SCHOLARGO_DATABASE", "/tmp/scholargo.db")
os.environ.setdefault("SCHOLARGO_TRUST_PROXY", "1")
os.environ.setdefault("SCHOLARGO_COOKIE_SECURE", "1")
os.environ.setdefault(
    "SCHOLARGO_ALLOWED_ORIGINS",
    "https://ashy-rock-0e2c7060f.8.azurestaticapps.net",
)
os.environ.setdefault(
    "SCHOLARGO_FRONTEND_ORIGIN",
    "https://ashy-rock-0e2c7060f.8.azurestaticapps.net",
)

if not os.environ.get("SCHOLARGO_SECRET_KEY"):
    seed_text = (
        os.environ.get("WCTD_AI_KEY", "") + "|scholargo-azure-2026"
    ).encode("utf-8")
    os.environ["SCHOLARGO_SECRET_KEY"] = hashlib.sha256(seed_text).hexdigest()

from app import app as flask_app
from flask import jsonify, request


def _seed_if_empty():
    from db import get_db_connection

    conn = get_db_connection()
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM scholarships"
        ).fetchone()[0]
    finally:
        conn.close()

    if count == 0:
        seed_path = BACKEND_DIR / "seed.py"
        if seed_path.exists():
            runpy.run_path(str(seed_path), run_name="__main__")

        # Call directly instead of runpy/__main__ because Azure Functions
        # passes worker flags in sys.argv, which breaks argparse with SystemExit(2).
        from seed_reviewer_demo import seed_reviewer_demo_database

        seed_reviewer_demo_database(
            db_path=os.environ["SCHOLARGO_DATABASE"]
        )


try:
    _seed_if_empty()
except Exception:
    logging.exception("ScholarGO automatic database seeding failed.")


if "/api/chat" not in {rule.rule for rule in flask_app.url_map.iter_rules()}:

    @flask_app.route("/api/chat", methods=["POST"])
    def wctd_ai_chat():
        payload = request.get_json(silent=True) or {}
        message = payload.get("message", "")

        if (
            not isinstance(message, str)
            or not message.strip()
            or len(message) > 2000
        ):
            return jsonify({
                "error": "Send a message of 1 to 2000 characters."
            }), 400

        api_key = os.environ.get("WCTD_AI_KEY")
        if not api_key:
            return jsonify({
                "error": "The AI key has not been set up for this site yet."
            }), 503

        body = json.dumps({
            "model": "wctd-gpt-4.1-mini",
            "max_tokens": 500,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are ScholarGO's helpful student "
                        "scholarship advisor. Keep answers clear and concise."
                    ),
                },
                {
                    "role": "user",
                    "content": message.strip(),
                },
            ],
        }).encode("utf-8")

        req_obj = urllib.request.Request(
            "https://ashy-field-0117ace0f.4.azurestaticapps.net/api/v1/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "api-key": api_key,
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req_obj, timeout=40) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return jsonify({
                "reply": data["choices"][0]["message"]["content"]
            }), 200
        except urllib.error.HTTPError as exc:
            try:
                err_data = json.loads(exc.read().decode("utf-8"))
                code = (err_data.get("error") or {}).get("code")
            except Exception:
                code = None
            if code == "team_budget_reached":
                msg = "This team has used its AI allowance."
            elif exc.code == 401:
                msg = "This team's AI key is not working. Ask an administrator."
            elif exc.code == 429:
                msg = "The AI is busy. Please try again in a minute."
            else:
                msg = "The AI could not answer right now."
            return jsonify({"error": msg}), exc.code
        except Exception:
            return jsonify({
                "error": "The AI could not answer right now."
            }), 502


app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.route(
    route="{*route}",
    methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
        "HEAD",
    ],
)
def flask_proxy(
    req: func.HttpRequest,
    context: func.Context,
) -> func.HttpResponse:
    return func.WsgiMiddleware(flask_app.wsgi_app).handle(req, context)
