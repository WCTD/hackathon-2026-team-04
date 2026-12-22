import logging
from urllib.parse import urlsplit

import azure.functions as func
import requests

RENDER_BACKEND_ORIGIN = "https://scholargo-staging.onrender.com"

HOP_BY_HOP_HEADERS = frozenset({
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
    "accept-encoding",
})

RESPONSE_SKIP_HEADERS = frozenset({
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "content-encoding",
})

REQUEST_TIMEOUT_SECONDS = 55

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.route(
    route="{*route}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
def proxy_to_render(req: func.HttpRequest) -> func.HttpResponse:
    raw_route = (req.route_params.get("route") or "").lstrip("/")
    query = urlsplit(req.url).query
    target_url = (
        f"{RENDER_BACKEND_ORIGIN}/api/{raw_route}"
        if raw_route
        else f"{RENDER_BACKEND_ORIGIN}/api"
    )
    if query:
        target_url = f"{target_url}?{query}"

    forward_headers = {
        key: value
        for key, value in req.headers.items()
        if key.lower() not in HOP_BY_HOP_HEADERS
    }
    req_url = urlsplit(req.url)
    forward_headers["X-Forwarded-Proto"] = "https"
    if req_url.netloc:
        forward_headers["X-Forwarded-Host"] = req_url.netloc

    body = (
        req.get_body()
        if req.method in ("POST", "PUT", "PATCH", "DELETE")
        else None
    )

    try:
        upstream = requests.request(
            method=req.method,
            url=target_url,
            headers=forward_headers,
            data=body if body else None,
            allow_redirects=False,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        logging.warning("Render proxy timed out for %s %s", req.method, target_url)
        return func.HttpResponse(
            '{"status":"error","message":"Backend is waking up. Please try again in a few seconds."}',
            status_code=504,
            mimetype="application/json",
        )
    except Exception:
        logging.exception("Render proxy failed for %s %s", req.method, target_url)
        return func.HttpResponse(
            '{"status":"error","message":"Could not reach backend service."}',
            status_code=502,
            mimetype="application/json",
        )

    response_headers = {
        key: value
        for key, value in upstream.headers.items()
        if key.lower() not in RESPONSE_SKIP_HEADERS
    }

    return func.HttpResponse(
        body=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )
    
    response_headers = {
        key: value
        for key, value in upstream.headers.items()
        if key.lower() not in RESPONSE_SKIP_HEADERS
        and key.lower() != "set-cookie"
    }

    response = func.HttpResponse(
        body=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )

    cookies = []
    if hasattr(upstream.raw.headers, "getlist"):
        cookies = upstream.raw.headers.getlist("Set-Cookie")
    elif upstream.headers.get("Set-Cookie"):
        cookies = [upstream.headers.get("Set-Cookie")]

    for cookie in cookies:
        response.headers.add("Set-Cookie", cookie)

    response.headers["X-Proxy-Cookie-Count"] = str(len(cookies))
    return response
