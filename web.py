"""Serve Day Slot's offline browser interface on localhost."""

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from scheduler import parse, solve, timetable


ROOT = Path(__file__).resolve().parent
ASSETS = {"/", "/app.js", "/styles.css", "/tokens.css"}
MAX_BODY = 256 * 1024


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "www"), **kwargs)

    def send_json(self, status, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/example":
            data = json.loads((ROOT / "fixtures/studio.json").read_text(encoding="utf-8"))
            self.send_json(200, data)
        elif path in ASSETS:
            super().do_GET()
        else:
            self.send_error(404)

    def do_HEAD(self):
        if urlsplit(self.path).path in ASSETS:
            super().do_HEAD()
        else:
            self.send_error(404)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/schedule":
            self.send_error(404)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Send an application/json scheduling problem."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                raise ValueError("The scheduling problem must fit within 256 KiB.")
            problem = parse(json.loads(self.rfile.read(size)))
            result = solve(problem)
        except (ValueError, RecursionError) as error:
            detail = "The scheduling problem is nested too deeply." if isinstance(error, RecursionError) else str(error)
            self.send_json(400, {"error": detail})
            return
        self.send_json(200, {
            "status": result.status,
            "states": result.states,
            "reason": result.reason,
            "schedule": timetable(problem, result),
        })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8041)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Day Slot is ready at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
