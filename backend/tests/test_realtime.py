import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from sentry.db import one


@pytest.fixture
def worker(api):
    env = dict(
        os.environ,
        LOCAL_DEMO="1",
        SMTP_HOST="127.0.0.1",
        SMTP_TLS="0",
        SMTP_PORT=str(api.smtp.server_address[1]),
        SMTP_USER="",
        DATABASE_URL=api.app.config["DATABASE_URL"],
        SESSION_HMAC_KEY=api.app.config["SECRET_KEY"],
        PORTAL_ORIGIN="http://127.0.0.1",
        REVIEW_URL="http://127.0.0.1/review",
        MAIL_FROM="sentry@example.test",
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "sentry", "worker"],
        env=env,
        cwd=Path(__file__).resolve().parents[1],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        yield process
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.realtime
def test_real_two_minute_timeout(api, worker):
    browser = api.client()
    browser.post("auth/register", 202, email="student@example.test", password=api.password)
    started = time.monotonic()
    while True:
        with api.db.transaction() as cur:
            if one(cur, "SELECT id FROM users WHERE verify_digest IS NOT NULL"):
                cur.execute("""UPDATE users SET fixed_baseline=
                            '{"samples":8,"browsers":["Chrome"],"exported":false,"p95":6}'""")
                break
        assert worker.poll() is None and time.monotonic() - started < 45
        time.sleep(0.1)
    code = api.smtp.messages[-1].get_content().split("Code: ")[1].splitlines()[0]
    browser.post("auth/verify-email", code=code)
    browser.login()
    other = api.client().login()
    browser.burst()
    status = browser.get("session/status")
    started = time.monotonic()
    while status["state"] == "sending":
        assert worker.poll() is None and time.monotonic() - started < 15
        time.sleep(0.1)
        status = browser.get("session/status")
    assert status["state"] == "pending"
    print("SMTP accepted. Waiting without browser requests", status["deadline"], flush=True)
    started = time.monotonic()
    while True:
        time.sleep(1)
        assert worker.poll() is None
        with api.db.transaction() as cur:
            record = one(
                cur,
                """SELECT result,deadline,sent_at,decided_at
                                 FROM challenges WHERE session_id=%s""",
                browser.sid,
            )
        if record["result"]:
            break
        assert time.monotonic() - started < 130
    assert record["result"] == "timeout"
    assert (record["deadline"] - record["sent_at"]).total_seconds() == 120
    lag = (record["decided_at"] - record["deadline"]).total_seconds()
    print(f"Revoked {lag:.3f}s after deadline", flush=True)
    assert 0 <= lag < 5
    browser.get("session/status", 401)
    assert other.get("summary")["by_reason"] == {"timeout": 1}
