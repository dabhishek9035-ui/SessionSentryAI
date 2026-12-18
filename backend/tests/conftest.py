import secrets
import socketserver
import threading
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from types import SimpleNamespace

import pytest
import requests
from werkzeug.serving import WSGIRequestHandler, make_server

from cluster import cluster
from sentry.api import create_app
from sentry.worker import tick


class Inbox(socketserver.StreamRequestHandler):
    def handle(self):
        def reply(message):
            self.wfile.write((message + "\r\n").encode())

        reply("220 localhost")
        while line := self.rfile.readline():
            op = line.split()[0].upper()
            if op == b"DATA":
                if self.server.fail:
                    reply("451 unavailable")
                    continue
                reply("354 send")
                data = b"".join(iter(self.rfile.readline, b".\r\n"))
                self.server.messages.append(BytesParser(policy=policy.default).parsebytes(data))
                reply("250 delivered")
            elif op == b"QUIT":
                reply("221 bye")
                break
            else:
                reply("250 OK")


class Quiet(WSGIRequestHandler):
    def log_request(self, *args):
        pass


class Client:
    def __init__(self, api, browser="Chrome"):
        self.api = api
        self.http = requests.Session()
        self.http.trust_env = False
        self.http.headers.update({"Origin": api.url, "User-Agent": browser + "/100"})

    def call(self, method, path, expected=200, **data):
        result = self.http.request(
            method,
            self.api.url + "/api/" + path,
            json=data if method != "GET" else None,
            timeout=10,
        )
        if expected:
            assert result.status_code == expected, (path, result.status_code, result.text[:150])
        return result

    def get(self, path, expected=200):
        return self.call("GET", path, expected).json()

    def post(self, path, expected=200, **kwargs):
        return self.call("POST", path, expected, **kwargs).json()

    def login(self, email="student@example.test"):
        result = self.post("auth/login", email=email, password=self.api.password)
        self.http.headers["X-CSRF-Token"] = result["csrf"]
        self.sid = result["session_id"]
        return self

    def burst(self, critical=False):
        for i in range(19):
            network = "B" if critical and i >= 10 else "A"
            self.post("portal/courses", demo_network=network)
        return self.call(
            "POST", "portal/export", 401 if critical else 423, demo_network="C" if critical else "A"
        )


@pytest.fixture(scope="session")
def pg():
    with cluster() as url:
        yield url


@pytest.fixture
def api(pg, request, tmp_path):
    smtp = socketserver.TCPServer(("127.0.0.1", 0), Inbox)
    smtp.messages, smtp.fail = [], False
    current = [datetime.now(timezone.utc)]
    api = SimpleNamespace(smtp=smtp, password=secrets.token_urlsafe(24))
    clock = None if request.node.get_closest_marker("realtime") else lambda: current[0]
    key = secrets.token_hex(32)
    model = None
    if request.node.get_closest_marker("model"):
        from sentry.train import train

        model = tmp_path / "model.sentrymodel"
        train(model, key)
    server = make_server("127.0.0.1", 0, None, threaded=True, request_handler=Quiet)
    api.url = f"http://127.0.0.1:{server.server_port}"
    app = create_app(
        dict(
            TESTING=True,
            DATABASE_URL=pg,
            SECRET_KEY=key,
            LOCAL_DEMO=True,
            PORTAL_ORIGIN=api.url,
            REVIEW_URL=api.url + "/review",
            MODEL_PATH=model,
            SMTP_HOST="127.0.0.1",
            SMTP_PORT=smtp.server_address[1],
            SMTP_TLS=False,
            SMTP_USER=None,
            EXTENSION_ORIGIN=None,
            CLOCK=clock,
        )
    )
    db = app.extensions["database"]
    db.migrate()
    with db.transaction() as cur:
        cur.execute("TRUNCATE users,rate_limits CASCADE")
    server.app = app
    api.db = db
    api.app = app
    api.tick = lambda: tick(db, app.config)
    api.client = lambda *args: Client(api, *args)
    api.advance = lambda seconds: current.__setitem__(0, current[0] + timedelta(seconds=seconds))
    api.code = lambda: smtp.messages[-1].get_content().split("#code=")[1].strip()
    api.now = lambda: current[0]

    def register(email="student@example.test", baseline=True):
        c = api.client()
        c.post("auth/register", 202, email=email, password=api.password)
        api.tick()
        code = smtp.messages[-1].get_content().split("Code: ")[1].splitlines()[0]
        c.post("auth/verify-email", code=code)
        if baseline:
            with db.transaction() as cur:
                cur.execute(
                    """UPDATE users SET fixed_baseline=
                            '{"samples":8,"browsers":["Chrome"],"exported":false,"p95":6}'
                            WHERE email=%s""",
                    (email,),
                )
        return c.login(email)

    api.register = register
    for service in (smtp, server):
        threading.Thread(target=service.serve_forever, daemon=True).start()
    try:
        yield api
    finally:
        for service in (server, smtp):
            service.shutdown()
            service.server_close()
        db.pool.closeall()
