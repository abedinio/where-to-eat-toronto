"""Local server: static dashboard (web/) + the live-ratings endpoint (Phase 2).

    .venv/bin/python serve.py            # http://localhost:8000
    GOOGLE_MAPS_API_KEY=... .venv/bin/python serve.py

Endpoints
  GET  /api/status  -> which providers are enabled (keys present), shortlist size
  POST /api/live    {"ids": [rid, ...]} -> {"results": {rid: {google|yelp|tripadvisor: {...}}}, "note": str|null}
API keys stay on the server. Nothing but platform IDs and call counts is written to disk.
"""
import json
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from api import live  # noqa: E402

WEB = ROOT / "web"
_rows = None


def rows_by_id():
    global _rows
    if _rows is None:
        _rows = {r["id"]: r for r in json.loads((WEB / "data" / "restaurants.json").read_text())}
    return _rows


class Handler(SimpleHTTPRequestHandler):
    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("cache-control", "no-store")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/status":
            import yaml
            n = yaml.safe_load((ROOT / "config" / "score.yaml").read_text())["shortlist_n"]
            return self._json(200, {"providers": live.enabled(), "shortlist_n": n})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/live":
            return self._json(404, {"error": "not found"})
        try:
            n = int(self.headers.get("content-length", 0))
            ids = json.loads(self.rfile.read(min(n, 100_000)) or b"{}").get("ids", [])
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "bad request"})
        if not any(live.enabled().values()):
            return self._json(200, {"results": {}, "note": "No provider keys set."})
        rows = [rows_by_id()[i] for i in ids if i in rows_by_id()]
        results, note = live.live_for(rows)
        return self._json(200, {"results": results, "note": note})

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            super().log_message(fmt, *args)


def main():
    port = int(os.environ.get("PORT", 8000))
    print(f"Serving http://localhost:{port}  providers={live.enabled()}")
    ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(WEB))).serve_forever()


if __name__ == "__main__":
    main()
