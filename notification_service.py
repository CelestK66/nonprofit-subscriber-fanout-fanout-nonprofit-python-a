"""POST a notification request to this local service to enqueue subscriber messages."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from receipt_fanout import InfraiError, NotificationRequest, fan_out


class NotificationHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/notifications":
            self.respond(404, {"error": "route not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            request = NotificationRequest.from_dict(json.loads(self.rfile.read(length)))
            self.respond(202, fan_out(request))
        except (ValueError, KeyError, TypeError) as exc:
            self.respond(400, {"error": str(exc)})
        except InfraiError as exc:
            self.respond(exc.status if 400 <= exc.status < 500 else 502, {"error": exc.code})

    def respond(self, status: int, body: dict) -> None:
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8080), NotificationHandler).serve_forever()
