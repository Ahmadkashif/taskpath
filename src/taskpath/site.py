"""Serve the W3C Before and After Demo from its zip file, on this machine only."""
from __future__ import annotations

import html
import mimetypes
import posixpath
import re
import threading
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
ZIP = ROOT / "examples" / "w3c-bad" / "bad.zip"


def survey_errors(form: dict[str, str]) -> list[str]:
    """The same checks as the demo's own survey.php, which needs PHP and so cannot run here."""
    errors = []
    if not form.get("res"):
        errors.append("no park chosen")
    if form.get("cc", "0") == "0":
        errors.append("no city chosen")
    name, mail, again = (form.get(k, "") for k in ("n", "em", "ev"))
    if name or mail or again:
        if not name:
            errors.append("no name")
        if not form.get("t"):
            errors.append("no title")
        if len(mail) < 6 or not re.match(r"^[a-zA-Z0-9_.-]+@[a-zA-Z0-9-]+.[a-zA-Z0-9-.]+$", mail):
            errors.append("mail address not valid")
        if len(again) < 6 or mail != again:
            errors.append("mail addresses differ")
    return errors


def make_handler(pages: dict[str, bytes]):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, body: bytes, kind: str = "text/html; charset=utf-8") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = posixpath.normpath(unquote(urlsplit(self.path).path)).lstrip("/")
            if path not in pages:
                return self.reply(404, b"not found")
            kind = mimetypes.guess_type(path)[0] or "application/octet-stream"
            self.reply(200, pages[path], "text/html" if kind == "text/html" else kind)

        def do_POST(self) -> None:
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("latin-1")
            path = urlsplit(self.path).path.lstrip("/")
            if not path.endswith("survey.php"):
                return self.reply(200, pages[path]) if path in pages else self.reply(404, b"not found")
            errors = survey_errors({k: v[0] for k, v in parse_qs(raw).items()})
            text = "Submission Failed: " + ", ".join(errors) if errors else "Submission Completed"
            self.reply(200, f"<!doctype html><title>Survey</title><h1>{html.escape(text)}</h1>".encode())

        def log_message(self, *args) -> None:
            pass

    return Handler


@contextmanager
def serve(pages: dict[str, bytes] | None = None):
    """Yields the base address, such as http://127.0.0.1:40123/"""
    if pages is None:
        with zipfile.ZipFile(ZIP) as z:
            pages = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(pages))
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
