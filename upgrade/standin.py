"""The outside world on a network without a way out. `proxy`: takes CONNECT for the hosts the services call and answers as
a flat, invented paper account and as two paging services that take every page (and writes each page down). `nodata`: a
market-data service that runs and has nothing (503 to everything). Invented data; nothing here reaches the internet."""
import datetime as dt
import json
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import StreamRequestHandler, ThreadingTCPServer
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SHUT = {"2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15"}
HALF = {"2026-11-27", "2026-12-24"}
OUT, LOCK = "/log/outside.jsonl", threading.Lock()


def note(**k):
    with LOCK, open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": dt.datetime.now(dt.UTC).isoformat(), **k}) + "\n")


def days(a, b):
    d, out = dt.date.fromisoformat(a), []
    while d <= dt.date.fromisoformat(b):
        if d.weekday() < 5 and d.isoformat() not in SHUT:
            out.append({"date": d.isoformat(), "open": "09:30", "close": "13:00" if d.isoformat() in HALF else "16:00"})
        d += dt.timedelta(days=1)
    return out


def clock():
    now = dt.datetime.now(NY)
    t = [(dt.datetime.combine(dt.date.fromisoformat(x["date"]), dt.time.fromisoformat(x[k]), NY), k)
         for x in days((now.date() - dt.timedelta(days=5)).isoformat(), (now.date() + dt.timedelta(days=10)).isoformat())
         for k in ("open", "close")]
    no, nc = (min(x for x, k in t if k == w and x > now) for w in ("open", "close"))
    return {"timestamp": now.isoformat(), "is_open": nc < no, "next_open": no.isoformat(), "next_close": nc.isoformat()}


ACCOUNT = {"account_number": "PA0000000042", "status": "ACTIVE", "equity": "5000", "last_equity": "5000", "cash": "5000",
           "buying_power": "5000", "options_buying_power": "5000", "regt_buying_power": "5000", "maintenance_margin": "0",
           "last_maintenance_margin": "0", "multiplier": "1", "shorting_enabled": False, "options_approved_level": 2,
           "options_trading_level": 2, "trading_blocked": False, "account_blocked": False}


def answer(host, method, path, q, body):
    if host == "api.telegram.org":
        return 200, {"ok": True, "result": {"message_id": 1, "id": 1, "is_bot": True, "date": 1, "chat": {"id": 1}}}
    if host == "api.pushover.net":
        return 200, {"status": 1, "request": "x" * 36, "receipt": "r" * 30, "devices": ["phone"], "group": 0}
    if host == "hc-ping.com":
        return 200, "OK"
    if host == "paper-api.alpaca.markets" and method == "GET":
        if path == "/v2/account":
            return 200, ACCOUNT
        if path == "/v2/clock":
            return 200, clock()
        if path == "/v2/calendar":
            return 200, days(q["start"][0], q["end"][0])
        if path in ("/v2/positions", "/v2/orders") or path.startswith("/v2/account/activities"):
            return 200, []
    return 404, {"message": "not here"}


class Reply(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    host = ""

    def log_message(self, *a):
        pass

    def _do(self):
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        u = urlsplit(self.path)
        code, doc = answer(self.host, self.command, u.path, parse_qs(u.query), body)
        kind = "page" if self.host in ("api.telegram.org", "api.pushover.net") else "ping" if self.host == "hc-ping.com" else "broker"
        if kind == "page":
            try:
                f = json.loads(body) if body.startswith("{") else {k: v[0] for k, v in parse_qs(body).items()}
            except ValueError:
                f = {}
            note(kind=kind, host=self.host, call=u.path.rsplit("/", 1)[-1], client=self.client_address[0],
                 text=str(f.get("text") or f"{f.get('title', '')} | {f.get('message', '')}")[:300],
                 silent=str(f.get("disable_notification", "")), priority=str(f.get("priority", "")))
        elif kind == "broker" and (self.command != "GET" or code != 200):
            note(kind="broker", method=self.command, path=u.path, code=code, client=self.client_address[0])
        raw = (doc if isinstance(doc, str) else json.dumps(doc)).encode()
        self.send_response(code)
        self.send_header("content-type", "text/plain" if isinstance(doc, str) else "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = do_DELETE = do_HEAD = _do


class Connect(StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline(4096).decode("latin1").split()
        while self.rfile.readline(4096).strip():
            pass
        if len(line) < 2 or line[0] != "CONNECT":
            return
        host = line[1].rsplit(":", 1)[0]
        self.wfile.write(b"HTTP/1.1 200 ok\r\n\r\n")
        try:
            s = CTX.wrap_socket(self.request, server_side=True)
            type("R", (Reply,), {"host": host})(s, self.client_address, self.server)
        except OSError as e:
            note(kind="tls", host=host, error=str(e)[:120])


class NoData(Reply):
    def _do(self):
        n = int(self.headers.get("content-length") or 0)
        self.rfile.read(n)
        self.send_response(503)
        self.send_header("content-length", "0")
        self.end_headers()

    do_GET = do_POST = _do


ThreadingTCPServer.allow_reuse_address = True
ThreadingTCPServer.daemon_threads = True
if sys.argv[1] == "proxy":
    CTX = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    CTX.load_cert_chain("/tls/leaf.pem", "/tls/leaf.key")
    ThreadingTCPServer(("0.0.0.0", 3128), Connect).serve_forever()
ThreadingHTTPServer(("0.0.0.0", 8081), NoData).serve_forever()
