"""Drive an installed Chrome or Chromium over its debugging pipe, standard library only."""
from __future__ import annotations

import base64
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
         "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# key: (code, Windows key code, text)
KEYS = {
    "Tab": ("Tab", 9, ""), "Enter": ("Enter", 13, "\r"), "Space": ("Space", 32, " "),
    "Escape": ("Escape", 27, ""), "ArrowDown": ("ArrowDown", 40, ""), "ArrowUp": ("ArrowUp", 38, ""),
    "ArrowRight": ("ArrowRight", 39, ""), "ArrowLeft": ("ArrowLeft", 37, ""),
    "Home": ("Home", 36, ""), "End": ("End", 35, ""),
}
# Chrome reads commands on descriptor 3 and answers on 4.
WIRE = """import os, sys
r, w = os.dup(int(sys.argv[1])), os.dup(int(sys.argv[2]))
while min(r, w) < 5: r, w = os.dup(r), os.dup(w)
os.dup2(r, 3); os.dup2(w, 4)
os.execv(sys.argv[3], sys.argv[3:])"""
MODIFIERS = {"Alt": 1, "Control": 2, "Shift": 8}


class BrowserError(RuntimeError):
    pass


def find_chrome() -> str | None:
    chosen = os.environ.get("TASKPATH_CHROME")
    if chosen:
        return chosen
    return next((p for p in map(shutil.which, NAMES) if p), None)


class Browser:
    """One headless browser with one open page."""

    def __init__(self, width: int = 1100, height: int = 900, offline: bool = False):
        path = find_chrome()
        if not path:
            raise BrowserError("Chrome or Chromium was not found. Set TASKPATH_CHROME to its path.")
        # Offline: only this machine can be reached, so outside links fail fast.
        extra = ["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"] if offline else []
        self.profile = tempfile.mkdtemp(prefix="taskpath-")
        to_child, self._out = os.pipe()
        self._in, from_child = os.pipe()
        self.proc = subprocess.Popen(
            [sys.executable, "-c", WIRE, str(to_child), str(from_child), path,
             "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={self.profile}",
             "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--disable-extensions",
             "--disable-background-networking", "--disable-sync", "--mute-audio",
             f"--window-size={width},{height}", *extra, "about:blank"],
            pass_fds=(to_child, from_child), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for fd in (to_child, from_child):
            os.close(fd)
        self._id, self._buf, self.session = 0, b"", None
        target = self.send("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.send("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        for domain in ("Page", "Runtime"):
            self.send(f"{domain}.enable")

    def __enter__(self) -> Browser:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        try:
            self.session = None
            self.send("Browser.close", timeout=3)
        except (BrowserError, OSError):
            pass
        try:
            self.proc.wait(3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        for fd in (self._in, self._out):
            os.close(fd)
        for _ in range(40):  # Chrome's helper processes may still be writing for a moment
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.exists(self.profile):
                break
            time.sleep(0.05)

    # -- messages -----------------------------------------------------------

    def _read(self, timeout: float) -> dict | None:
        end = time.monotonic() + timeout
        while b"\0" not in self._buf:
            left = end - time.monotonic()
            if left <= 0 or not select.select([self._in], [], [], left)[0]:
                return None
            chunk = os.read(self._in, 1 << 16)
            if not chunk:
                raise BrowserError("the browser closed")
            self._buf += chunk
        raw, self._buf = self._buf.split(b"\0", 1)
        return json.loads(raw)

    def send(self, method: str, timeout: float = 15, **params) -> dict:
        self._id += 1
        msg = {"id": self._id, "method": method, "params": params}
        if self.session:
            msg["sessionId"] = self.session
        os.write(self._out, json.dumps(msg).encode() + b"\0")
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            got = self._read(left)
            if got is None:
                break
            if got.get("id") == self._id:
                if "error" in got:
                    raise BrowserError(f"{method}: {got['error'].get('message')}")
                return got["result"]
            if got.get("method") == "Page.javascriptDialogOpening":
                self._id += 1
                answer = {"id": self._id, "method": "Page.handleJavaScriptDialog", "params": {"accept": True},
                          "sessionId": self.session}
                os.write(self._out, json.dumps(answer).encode() + b"\0")
        raise BrowserError(f"{method}: no answer in {timeout} seconds")

    # -- page ---------------------------------------------------------------

    def js(self, expression: str):
        """Evaluate in the page. Retries when the page is being replaced under us."""
        for attempt in range(20):
            try:
                got = self.send("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
            except BrowserError as err:
                if "context" in str(err).lower() or "navigated" in str(err).lower():
                    time.sleep(0.05)
                    continue
                raise
            if "exceptionDetails" in got:
                detail = got["exceptionDetails"]
                raise BrowserError(detail.get("exception", {}).get("description") or detail["text"])
            return got["result"].get("value")
        raise BrowserError("the page kept reloading")

    def on_new_page(self, source: str) -> None:
        self.send("Page.addScriptToEvaluateOnNewDocument", source=source)

    def goto(self, url: str) -> None:
        got = self.send("Page.navigate", url=url)
        if got.get("errorText"):
            raise BrowserError(f"{url}: {got['errorText']}")
        self.settle()

    def settle(self, timeout: float = 8) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.js("document.readyState") == "complete":
                return
            time.sleep(0.02)

    def press(self, key: str) -> None:
        """Press a named key or type one character. 'Shift+Tab' style is allowed."""
        *mods, name = key.split("+") if len(key) > 1 else [key]
        flags = sum(MODIFIERS[m] for m in mods)
        if name in KEYS:
            code, number, text = KEYS[name]
            name = " " if name == "Space" else name
        else:
            code, number, text = "", ord(name.upper()) if name.isalnum() and name.isascii() else 0, name
        base = {"key": name, "code": code, "windowsVirtualKeyCode": number, "modifiers": flags}
        down = {"type": "keyDown" if text and not mods else "rawKeyDown", **base}
        if text and not mods:
            down["text"] = text
        self.send("Input.dispatchKeyEvent", **down)
        self.send("Input.dispatchKeyEvent", type="keyUp", **base)

    def click(self, x: float, y: float) -> None:
        self.send("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        for kind in ("mousePressed", "mouseReleased"):
            self.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

    def screenshot(self, box: list | None = None, kind: str = "jpeg", scale: float = 1) -> bytes:
        """Picture of the window, or of a box [x, y, width, height] in document coordinates."""
        more = {"quality": 60} if kind == "jpeg" else {}
        if box:
            x, y, w, h = box
            more |= {"clip": {"x": x, "y": y, "width": w, "height": h, "scale": scale}, "captureBeyondViewport": True}
        got = self.send("Page.captureScreenshot", format=kind, **more)
        return base64.b64decode(got["data"])
