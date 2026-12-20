"""Static frontend development server for ScholarGo with Cache-Control: no-store.

Prevents stale Chromium/browser caching of HTML, CSS, and JS across updates.
Run from project root:
    python backend/serve_frontend.py
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()


def main(port=8000):
    handler = partial(NoCacheHandler, directory=str(FRONTEND_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"Serving ScholarGo frontend (no-store cache) at http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    chosen_port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    main(chosen_port)
