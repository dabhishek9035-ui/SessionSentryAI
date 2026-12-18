"""Isolated HTTP, PostgreSQL and SMTP fixture. Only the parent process controls time."""

import json
import secrets
import socketserver
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

backend = Path(__file__).resolve().parents[2] / "backend"
sys.path[:0] = [str(backend), str(backend / "tests")]
from cluster import cluster
from conftest import Inbox, Quiet
from sentry.api import PASSWORDS, create_app
from sentry.worker import tick
from sentry.train import train
from werkzeug.serving import make_server


def run(url, folder, smtp):
    key = secrets.token_hex(32)
    model = Path(folder) / "model.sentrymodel"
    train(model, key)
    offset = timedelta()
    clock = lambda: datetime.now(timezone.utc) + offset
    app = create_app(
        dict(
            LOCAL_DEMO=True,
            DATABASE_URL=url,
            SECRET_KEY=key,
            MODEL_PATH=model,
            PORTAL_ORIGIN="http://127.0.0.1:5000",
            REVIEW_URL="http://127.0.0.1:5000/review",
            SMTP_TLS=False,
            SMTP_HOST="127.0.0.1",
            SMTP_PORT=smtp.server_address[1],
            SMTP_USER=None,
            CLOCK=clock,
            EXTENSION_ORIGIN=None,
        )
    )
    db = app.extensions["database"]
    db.migrate()
    password = secrets.token_hex(12)
    with db.transaction() as cur:
        cur.execute(
            """INSERT INTO users(email,password_hash,created_at,verified_at,fixed_baseline)
          VALUES ('student@example.test',%s,%s,%s,
          '{"samples":8,"browsers":["Chrome"],"exported":false,"p95":6}')""",
            (PASSWORDS.hash(password), clock(), clock()),
        )
    server = make_server("127.0.0.1", 5000, app, threaded=True, request_handler=Quiet)
    smtp.messages, smtp.fail = [], False
    for service in (server, smtp):
        threading.Thread(target=service.serve_forever, daemon=True).start()
    try:
        print(json.dumps({"password": password}), flush=True)
        for line in sys.stdin:
            command = line.strip()
            if command == "quit":
                break
            if command == "expire":
                offset += timedelta(seconds=121)
            if command == "offline":
                server.shutdown()
                server.server_close()
            while tick(db, app.config):
                pass
            body = smtp.messages[-1].get_content() if smtp.messages else ""
            print(json.dumps({"mail": body}), flush=True)
    finally:
        for service in (server, smtp):
            service.shutdown()
            service.server_close()
        db.pool.closeall()


with cluster() as pg, tempfile.TemporaryDirectory() as temp, socketserver.TCPServer(
    ("127.0.0.1", 0), Inbox
) as inbox:
    run(pg, temp, inbox)
