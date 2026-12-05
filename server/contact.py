"""Loopback-only Hemplopedia contact handler."""
import argparse
import json
import os
import re
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

PATH = "/api/contact"
EMAIL = re.compile(r"[a-zA-Z0-9_.+%-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")
EMAIL_API = "http://127.0.0.1:8100/v1/send"


def valid_email(value):
    return len(value) <= 254 and EMAIL.fullmatch(value)


def handler_for(origin, recipient, key):
    attempts = deque()
    lock = threading.Lock()

    class ContactHandler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(10)
            super().setup()

        def respond(self, status, message):
            body = json.dumps({"message": message}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != PATH:
                return self.respond(404, "Page not found.")
            if self.headers.get("Origin") != origin:
                return self.respond(403, "Open the form on the Hemplopedia website.")
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                return self.respond(415, "Submit the Hemplopedia contact form.")
            try:
                length = int(self.headers.get("Content-Length", ""))
                if not 0 < length <= 65536:
                    return self.respond(413, "The submission is too large.")
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError("Incomplete submission")
                fields = parse_qs(body.decode("utf-8"), keep_blank_values=True,
                                  max_num_fields=4, errors="strict")
                if any(len(values) != 1 for values in fields.values()):
                    raise ValueError("Duplicate fields")
                name, email, message, website = (
                    fields.get(field, [""])[0].strip()
                    for field in ("name", "email", "message", "website")
                )
            except (ValueError, TimeoutError):
                return self.respond(400, "The submission could not be read.")
            if website:
                return self.respond(200, "Thank you. Your message was sent.")
            if not (0 < len(name) <= 100 and name.isprintable()
                    and valid_email(email) and 0 < len(message) <= 4000
                    and all(char.isprintable() or char in "\r\n\t" for char in message)):
                return self.respond(400, "Enter your name, a valid email address, and a message.")

            with lock:
                now = time.monotonic()
                while attempts and attempts[0] <= now - 60:
                    attempts.popleft()
                limited = len(attempts) >= 5
                if not limited:
                    attempts.append(now)
            if limited:
                return self.respond(429, "The form is busy. Please try again in a minute.")

            data = {"to": recipient, "subject": "Hemplopedia contact form",
                    "text": f"Name: {name}\nEmail: {email}\n\n{message}", "reply_to": email}
            request = Request(EMAIL_API, data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
                              headers={"Content-Type": "application/json",
                                       "X-Project-Id": "hemplopedia",
                                       "Authorization": f"Bearer {key}"})
            try:
                with urlopen(request, timeout=70) as response:
                    result = json.load(response)
                if result["status"] != "smtp_accepted":
                    raise ValueError("SMTP acceptance not confirmed")
            except (URLError, OSError, ValueError, KeyError, TypeError) as error:
                self.log_error("Email service delivery failed (%s, status %s)",
                               type(error).__name__, getattr(error, "code", "-"))
                return self.respond(502, "We could not confirm delivery. Please try again later.")
            return self.respond(200, "Thank you. Your message was sent.")

    return ContactHandler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8110)
    args = parser.parse_args()
    origin = os.getenv("HEMPLOPEDIA_CONTACT_ORIGIN", "")
    recipient = os.getenv("HEMPLOPEDIA_CONTACT_TO", "")
    key = os.getenv("EMAIL_KEY_HEMPLOPEDIA", "")
    url = urlsplit(origin)
    if url.scheme not in {"http", "https"} or not url.hostname or origin != f"{url.scheme}://{url.netloc}" or url.username:
        parser.error("HEMPLOPEDIA_CONTACT_ORIGIN must be a site origin with no trailing slash")
    if not valid_email(recipient) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", key):
        parser.error("Set HEMPLOPEDIA_CONTACT_TO and EMAIL_KEY_HEMPLOPEDIA")
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(origin, recipient, key)) as server:
        print(f"Hemplopedia contact handler on http://127.0.0.1:{args.port}{PATH}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
