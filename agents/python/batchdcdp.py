#!/usr/bin/env python3
"""batchdcdp.py — a minimal Chrome DevTools Protocol client for the lab
box's chromium (156, headless). The CT has no node, no playwright, no
websocket library; chromium's --remote-debugging-port speaks CDP over a
plain websocket, so this hand-rolls the RFC 6455 client side (masked
frames, no extensions) over a raw socket.

Session model: the client connects to the BROWSER-level websocket
(/json/version) and attaches to a page target with
Target.attachToTarget(flatten). All page commands carry the session id;
the browser-level connection stays alive for the browser's whole life,
so a page target being recreated (which kills a page-level connection)
never wedges the client. (The first draft connected to the page
target's own URL and observed exactly that death: the initial
about:blank target is replaced shortly after launch and the page-level
websocket closes on it.)

What the batch-D lanes use of it:
  * Emulation.setDeviceMetricsOverride  (phone 390x844 / desktop 1440x900)
  * Page.navigate + loadEventFired wait
  * Runtime.evaluate                    (JS asserts, DOM edits, reads)
  * Input.dispatchMouseEvent           (trusted clicks and drags — the
                                        events go through the real input
                                        pipeline, not a JS dispatchEvent)
  * Network.enable + request counting   (the coordinator skip proof)
  * Page.captureScreenshot              (receipts)

A trusted click on a canvas coordinate is the point: the page's
property-assigned onclick handler must receive it and the game must
change, which a markup-only check can never prove (the exact class of
test that missed F09/F10, 2026-11-28 review).
"""
import base64
import json
import os
import re
import socket
import struct
import subprocess
import time
import urllib.request

CHROMIUM = "/usr/bin/chromium"


class CDPError(Exception):
    pass


class _WS:
    """WebSocket client with the bare minimum a CDP session needs."""

    def __init__(self, host, port, path, timeout=60):
        self.s = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n" % (path, host, port, key)
        )
        self.s.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise CDPError("handshake closed early")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise CDPError("bad handshake: %r" % head[:200])
        self.buf = rest

    def _read_exactly(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise CDPError("socket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _read_frame(self):
        b0, b1 = self._read_exactly(2)
        if (b0 & 0x0F) == 0x8:  # close opcode (b0 & 0x80 is the FIN bit!)
            ln = b1 & 0x7F
            reason = b""
            if ln == 126:
                ln = struct.unpack(">H", self._read_exactly(2))[0]
            if ln:
                reason = self._read_exactly(ln)
            code = 0
            if len(reason) >= 2:
                code = struct.unpack(">H", reason[:2])[0]
            raise CDPError("websocket close frame code=%d reason=%r"
                           % (code, reason[2:]))
        masked = b1 & 0x80
        ln = b1 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self._read_exactly(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self._read_exactly(8))[0]
        key = self._read_exactly(4) if masked else b""
        payload = self._read_exactly(ln)
        if masked:
            payload = bytes(b ^ key[i % 4] for i, b in enumerate(payload))
        return payload

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        hdr = bytearray([0x81])  # fin + text
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        hdr += mask
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.s.sendall(bytes(hdr) + data)

    def recv(self):
        while True:
            p = self._read_frame()
            if not p:
                continue
            return json.loads(p)

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass


class CDP:
    """A browser-level CDP connection with one attached page session."""

    def __init__(self, browser_ws_url):
        m = re.match(r"ws://([^:]+):(\d+)(/.+)$", browser_ws_url)
        self.ws = _WS(m.group(1), int(m.group(2)), m.group(3))
        self._id = 0
        self._events = []
        self.session = None
        self.target = None

    def _send_cmd(self, method, params, timeout, want_session=True):
        self._id += 1
        mid = self._id
        msg = {"id": mid, "method": method, "params": params or {}}
        if want_session:
            if self.session is None:
                raise CDPError("no attached page session")
            msg["sessionId"] = self.session
        self.ws.send(msg)
        t0 = time.time()
        while True:
            if time.time() - t0 > timeout:
                raise CDPError("no response to %s" % method)
            msg = self.ws.recv()
            if msg.get("id") == mid:
                if "error" in msg:
                    raise CDPError("%s: %r" % (method, msg["error"]))
                return msg.get("result")
            if "method" in msg:
                if self.session and msg.get("sessionId") == self.session:
                    self._events.append(msg)

    def new_page(self, url="about:blank"):
        """Create a page target and attach a flattened session to it."""
        r = self._send_cmd("Target.createTarget", {"url": url},
                           30, want_session=False)
        self.target = r.get("targetId")
        r = self._send_cmd("Target.attachToTarget",
                           {"targetId": self.target, "flatten": True},
                           30, want_session=False)
        self.session = r.get("sessionId")
        self._send_cmd("Runtime.enable", {}, 30)
        self._send_cmd("Log.enable", {}, 30)
        return self.session

    def cmd(self, method, params=None, timeout=60):
        return self._send_cmd(method, params, timeout, want_session=True)

    def cmd_browser(self, method, params=None, timeout=30):
        return self._send_cmd(method, params, timeout, want_session=False)

    # -- convenient pieces ------------------------------------------------

    def evaluate(self, expression, timeout=60):
        r = self.cmd("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": False,
        }, timeout=timeout)
        if r.get("exceptionDetails"):
            raise CDPError("evaluate exception: %r" % r["exceptionDetails"])
        return r.get("result", {}).get("value")

    def eval_await(self, expression, timeout=90):
        r = self.cmd("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        }, timeout=timeout)
        if r.get("exceptionDetails"):
            raise CDPError("eval_await exception: %r" % r["exceptionDetails"])
        return r.get("result", {}).get("value")

    def navigate(self, url, timeout=90):
        self.cmd("Page.enable")
        self.cmd("Page.navigate", {"url": url})
        # This box's chromium delivers the frame-started events but not
        # (reliably) the load event, so wait on the document's own
        # readyState instead — the load event is only an early exit.
        t0 = time.time()
        while time.time() - t0 < timeout:
            while self._events:
                ev = self._events.pop(0)
                if ev.get("method") == "Page.loadEventFired":
                    return
            try:
                rs = self.evaluate("document.readyState", timeout=10)
            except CDPError:
                rs = None
            if rs == "complete":
                return
            time.sleep(0.2)
        raise CDPError("no load/complete for %s" % url)

    def set_metrics(self, w, h, mobile=False):
        self.cmd("Emulation.setDeviceMetricsOverride", {
            "width": w, "height": h,
            "deviceScaleFactor": 1,
            "mobile": mobile,
        })

    def click(self, x, y, steps=1):
        self.cmd("Input.dispatchMouseEvent", {
            "type": "mousePressed", "x": x, "y": y,
            "button": "left", "clickCount": steps,
        })
        self.cmd("Input.dispatchMouseEvent", {
            "type": "mouseReleased", "x": x, "y": y,
            "button": "left", "clickCount": steps,
        })

    def drag(self, x0, y0, x1, y1, n=8):
        self.cmd("Input.dispatchMouseEvent", {
            "type": "mousePressed", "x": x0, "y": y0,
            "button": "left", "clickCount": 1,
        })
        for i in range(1, n + 1):
            x = x0 + (x1 - x0) * i / n
            y = y0 + (y1 - y0) * i / n
            self.cmd("Input.dispatchMouseEvent", {
                "type": "mouseMoved", "x": x, "y": y, "button": "left",
            })
        self.cmd("Input.dispatchMouseEvent", {
            "type": "mouseReleased", "x": x1, "y": y1,
            "button": "left", "clickCount": 1,
        })

    def screenshot(self, path):
        r = self.cmd("Page.captureScreenshot", {"format": "png"}, timeout=60)
        with open(path, "wb") as f:
            f.write(base64.b64decode(r.get("data", "")))

    def element_box(self, selector):
        v = self.evaluate(
            "(function(){var e=document.querySelector(%r);if(!e)return null;"
            "var r=e.getBoundingClientRect();"
            "return {x:r.left,y:r.top,w:r.width,h:r.height,"
            "vis:e.offsetParent!==null};"
            "})()" % selector)
        if not v:
            return None
        return (v["x"] + v["w"] / 2.0, v["y"] + v["h"] / 2.0, v)

    def click_element(self, selector):
        v = self.evaluate(
            "(function(){var e=document.querySelector(%r);if(!e)return null;"
            "e.scrollIntoView({block:'center'});"
            "var r=e.getBoundingClientRect();"
            "return {x:r.left,y:r.top,w:r.width,h:r.height,"
            "vis:e.offsetParent!==null};"
            "})()" % selector)
        if not v:
            raise CDPError("element %s not found/visible" % selector)
        if not v.get("vis"):
            raise CDPError("element %s not visible" % selector)
        self.click(v["x"] + v["w"] / 2.0, v["y"] + v["h"] / 2.0)

    def close(self):
        self.ws.close()

    def console_messages(self):
        """Console errors/warnings and Log.entryAdded seen so far —
        the page's own complaint channel, for lane diagnostics."""
        out = []
        for ev in self._events:
            m = ev.get("method")
            p = ev.get("params", {})
            if m == "Runtime.consoleAPICalled":
                txt = " ".join(
                    (a.get("value")
                     if isinstance(a.get("value"), str)
                     else str(a.get("description") or a.get("type")))
                    for a in p.get("args", []))
                out.append("%s: %s" % (p.get("type"), txt))
            elif m == "Runtime.exceptionThrown":
                d = p.get("exceptionDetails", {})
                out.append("EXCEPTION: %s %r"
                           % (d.get("text"),
                              (d.get("exception") or {}).get("description")))
            elif m == "Log.entryAdded":
                e = p.get("entry", {})
                out.append("%s: %s %s"
                           % (e.get("level"), e.get("source"),
                              e.get("message")))
        return out

    def requests_matching(self, path_substring):
        """Paths of Network.requestWillBeSent seen so far (this session)
        matching a substring — the CDP session's own record, active
        since Network.enable."""
        out = []
        for ev in self._events:
            if ev.get("method") == "Network.requestWillBeSent":
                u = ev.get("params", {}).get("request", {}).get("url", "")
                if path_substring in u:
                    out.append(u)
        return out


def count_requests(cdp, path_substring, seconds):
    """Enable CDP Network, wait, and return how many requests to a path
    substring were sent during the window. This is how the lanes prove
    the refresh coordinator's skip behaviour from the outside: during an
    unchanged-revision wait the /observation poll still goes out but NO
    panel fetch does; after a remote revision change the panel fetches
    do go out. No test hooks in the production code.

    Note: event frames only enter the client's record while a command
    response loop drains the socket, so the count drains with a cheap
    command first (otherwise a quiet window reads as zero)."""
    cdp.cmd("Network.enable")
    time.sleep(seconds)
    cdp.cmd("Browser.getVersion")  # drain the socket into _events
    return len(cdp.requests_matching(path_substring))


def launch_chromium(debug_port, window_w=1440, window_h=900, user_data=None):
    """chromium --headless=new with a CDP port. Returns (Popen,
    CDP) with a fresh page already created and attached. A fresh
    user-data-dir per launch by default: the page persists view state
    in localStorage, and lane runs must not inherit each other's."""
    if user_data is None:
        import tempfile
        user_data = tempfile.mkdtemp(prefix="chromium-batchd-")
    args = [
        CHROMIUM, "--headless=new", "--no-sandbox", "--disable-gpu",
        "--disable-dev-shm-usage",
        "--remote-debugging-port=%d" % debug_port,
        "--window-size=%d,%d" % (window_w, window_h),
        "about:blank",
    ]
    if user_data:
        args += ["--user-data-dir=%s" % user_data]
    p = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    ver_url = None
    for _ in range(60):
        if p.poll() is not None:
            raise CDPError("chromium exited early (rc %s)" % p.returncode)
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/json/version" % debug_port, timeout=2) as r:
                ver = json.loads(r.read())
            ver_url = ver.get("webSocketDebuggerUrl")
        except Exception:
            pass
        if ver_url:
            break
        time.sleep(0.5)
    if not ver_url:
        p.terminate()
        raise CDPError("no CDP endpoint on port %d" % debug_port)
    # The devtools endpoint answers /json/version slightly before its
    # websocket is ready; a connection in that window gets closed.
    # (Measured on this box, chromium 156: immediate connect dies,
    # a settled one works. Retry with a settle delay.)
    time.sleep(1.5)
    cdp = None
    for attempt in range(6):
        try:
            cdp = CDP(ver_url)
            cdp.new_page("about:blank")
            return p, cdp
        except CDPError as e:
            if attempt == 5:
                p.terminate()
                raise
            time.sleep(0.5)
    raise CDPError("unreachable")


def wait_for(cdp, js_condition, timeout=90, name="condition"):
    """Poll a boolean JS expression until truthy (or timeout)."""
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        last = cdp.evaluate(js_condition, timeout=15)
        if last:
            return last
        time.sleep(0.5)
    raise CDPError("%s not met within %ds (last: %r)" % (name, timeout, last))
