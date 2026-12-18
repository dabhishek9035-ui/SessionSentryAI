from concurrent.futures import ThreadPoolExecutor

import pytest

from sentry.db import one
from sentry.lifecycle import purge
from sentry.worker import claim


def challenge(api):
    browser = api.register()
    browser.burst()
    assert browser.get("session/status")["state"] == "sending"
    browser.post("portal/courses", 423)
    browser.get("summary", 423)
    assert api.tick()
    assert browser.get("session/status")["state"] == "pending"
    return browser, api.code()


def test_approval_and_single_retry(api):
    b, code = challenge(api)
    review = api.client()
    for _ in range(2):
        assert review.post("review/status", code=code)["state"] == "pending"
    b.post("review/decision", 400, decision="allow")
    b.post("review/decision", 410, decision="allow", code="wrong")
    api.advance(119)
    result = review.post("review/decision", code=code, decision="allow")
    assert result == {"result": "approved"}
    review.post("review/decision", 410, code=code, decision="block")
    assert b.get("session/status")["state"] == "active"
    assert b.get("summary")["portal_actions"] == 20
    assert b.get("incidents")["items"][0]["evidence"]["score"] == 65
    assert "transcript" in b.post("portal/export")["result"]
    api.advance(120)
    assert not api.tick()
    assert b.get("summary")["blocked"] == 0


@pytest.mark.parametrize("seconds", [120, 121])
def test_at_deadline_review_cannot_revive_without_worker(api, seconds):
    b, code = challenge(api)
    api.advance(seconds)
    api.client().post("review/decision", 410, code=code, decision="allow")
    b.get("session/status", 401)
    assert b.login().get("summary")["by_reason"] == {"timeout": 1}


def test_held_session_guard_independently_expires(api):
    b, code = challenge(api)
    api.advance(120)
    b.post("portal/export", 401)
    api.client().post("review/status", 410, code=code)


def test_denial_cookie_scope_feedback_and_history(api):
    b, code = challenge(api)
    token = b.http.cookies["sentry_demo"]
    b.http.cookies.set("preference", "dark")
    reviewer = api.client().login()
    reply = reviewer.call("POST", "review/decision", code=code, decision="block")
    assert "Set-Cookie" not in reply.headers
    response = b.call("GET", "session/status", 401)
    assert "Max-Age=0" in response.headers["Set-Cookie"]
    assert b.http.cookies["preference"] == "dark"
    assert "sentry_demo" not in b.http.cookies
    old = api.client()
    old.http.cookies.set("sentry_demo", token)
    old.get("sessions", 401)
    assert reviewer.get("summary")["by_reason"] == {"denied": 1}
    previous = b.sid
    b.login()
    assert previous != b.sid and b.http.cookies["sentry_demo"] != token
    assert b.get("summary")["reported_share"] is None
    incident = b.get("incidents?outcome=denied")["items"][0]
    path = "incidents/" + incident["id"]
    detail = b.get(path)
    assert [x["event"] for x in detail["timeline"]] == ["login", "sending", "pending", "denied"]
    for label in ("unsure", "false_positive"):
        b.call("PUT", path + "/feedback", label=label)
    summary = b.get("summary?range=7d")
    assert summary["false_positives"] == summary["reviewed"] == 1
    assert summary["reported_share"] == 1.0
    assert len(b.get("events?limit=3")["items"]) == 3
    assert b.get(path)["label"] == "false_positive"
    assert b.get("incidents?outcome=approved")["items"] == []
    assert b.get("sessions")["items"]
    old.get("session/status", 401)
    with api.db.transaction() as cur:
        assert (
            one(cur, "SELECT token_digest FROM sessions WHERE id=%s", previous)["token_digest"]
            is None
        )
        assert one(cur, "SELECT digest FROM challenges")["digest"] is None


def test_critical_and_cross_account_isolation(api):
    owner = api.register()
    other = api.register("other@example.test")
    target = api.client("Firefox").login()
    blocked = target.burst(critical=True)
    assert blocked.json() == {"error": "critical_block"}
    assert "Max-Age=0" in blocked.headers["Set-Cookie"]
    assert api.tick()
    assert "Session blocked" in api.smtp.messages[-1]["Subject"]
    assert "#code=" not in api.smtp.messages[-1].get_content()
    summary = owner.get("summary")
    assert summary["challenges"] == 0
    assert summary["blocked"] == 1 and summary["active_sessions"] == 1
    assert owner.get("events")["items"][0]["status"] == 401
    incident = owner.get("incidents?outcome=critical")["items"][0]
    assert incident["score"] == 100
    path = "incidents/" + incident["id"]
    other.get(path, 404)
    other.call("PUT", path + "/feedback", 404, label="false_positive")
    other.call("DELETE", "sessions/" + owner.sid, 404)
    assert other.get("summary")["portal_actions"] == 0
    assert other.get("events")["items"] == []
    assert other.get("incidents")["items"] == []
    assert owner.get("session/status")["state"] == "active"


def test_manual_revoke_cancels_pending(api):
    b, code = challenge(api)
    other = api.client().login()
    other.call("DELETE", "sessions/" + b.sid)
    b.get("session/status", 401)
    other.post("review/decision", 410, decision="allow", code=code)
    assert other.get("summary")["blocked"] == 0


def test_concurrent_email_decisions(api):
    b, code = challenge(api)

    def decide(choice):
        return api.client().call("POST", "review/decision", None, decision=choice, code=code)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(decide, ["block", "allow"]))
    assert sorted(x.status_code for x in results) == [200, 410]
    with api.db.transaction() as cur:
        row = one(
            cur,
            """SELECT count(*) AS n FROM audit_events
                        WHERE session_id=%s AND event IN ('approved','denied')""",
            b.sid,
        )
        assert row["n"] == 1


def test_dispatch_failure_and_worker_recovery(api):
    b = api.register()
    b.burst()
    assert claim(api.db)["kind"] == "challenge"  # Simulate crash while holding lease.
    api.advance(8)
    api.tick()
    code = api.code()
    api.client().post("review/decision", code=code, decision="block")
    b.login()
    b.burst()
    api.smtp.fail = True
    for _ in range(3):
        api.tick()
        api.advance(2)
    b.get("session/status", 401)
    assert b.login().get("summary")["by_reason"]["email_unavailable"] == 1


def test_dispatch_budget_even_if_worker_stopped(api):
    b = api.register()
    b.burst()
    api.advance(15)
    b.get("session/status", 401)
    assert not api.tick()
    assert b.login().get("summary")["by_reason"] == {"email_unavailable": 1}


def test_concurrent_timeout_and_manual_block(api):
    b, code = challenge(api)
    owner = api.client().login()
    api.advance(120)
    with ThreadPoolExecutor(3) as pool:
        expiry = pool.submit(api.tick)
        manual = pool.submit(owner.call, "DELETE", "sessions/" + b.sid)
        late = pool.submit(api.client().post, "review/decision", 410, code=code, decision="allow")
        assert not expiry.result()
        assert manual.result().json()["state"] == "revoked"
        assert late.result()["error"] == "invalid_or_closed"
    assert owner.get("summary")["by_reason"] == {"timeout": 1}
    with api.db.transaction() as cur:
        assert one(cur, "SELECT count(*) AS n FROM audit_events WHERE event='timeout'")["n"] == 1


def test_verification_expiry_and_resend(api):
    browser = api.client()
    account = dict(email="student@example.test", password=api.password)
    browser.post("auth/register", 202, **account)
    api.tick()
    original = api.smtp.messages[-1].get_content().split("Code: ")[1].splitlines()[0]
    api.advance(900)
    browser.post("auth/verify-email", 400, code=original)
    browser.post("auth/register", 202, **account)
    api.tick()
    new = api.smtp.messages[-1].get_content().split("Code: ")[1].splitlines()[0]
    assert new != original
    browser.post("auth/verify-email", code=new)
    browser.login()


def test_learning_and_normal_logout(api):
    b = api.register(baseline=False)
    for _ in range(5):
        assert b.get("session/status")["learning"]
        b.post("portal/courses")
        b.post("auth/logout")
        api.advance(65)
        b.login()
    assert not b.get("session/status")["learning"]
    assert b.get("summary")["blocked"] == 0
    api.advance(8 * 3600)
    b.get("sessions", 401)
    api.advance(31 * 86400)
    purge(api.db)
    with api.db.transaction() as cur:
        assert one(cur, "SELECT count(*) AS n FROM sessions")["n"] == 0


def test_registration_auth_boundaries_and_rate_limit(api):
    b = api.client()
    data = dict(email="student@example.test", password=api.password)
    b.get("session/status", 401)
    b.post("auth/register", 400, email=data["email"], password="short")
    b.post("auth/register", 202, **data)
    b.post("auth/login", 401, **data)
    api.tick()
    code = api.smtp.messages[-1].get_content().split("Code: ")[1].splitlines()[0]
    b.post("auth/verify-email", code=code)
    b.post("auth/verify-email", 400, code=code)
    b.login()
    csrf = b.http.headers.pop("X-CSRF-Token")
    b.post("portal/courses", 403)
    b.http.headers["X-CSRF-Token"] = csrf
    b.http.headers["Origin"] = "https://example.invalid"
    b.post("auth/logout", 403)
    b.http.headers["Origin"] = api.url
    b.post("portal/courses")
    b.post("auth/logout")
    for _ in range(4):
        b.post("auth/login", 401, email=data["email"], password="wrong-password")
    b.post("auth/login", 429, **data)


@pytest.mark.model
def test_real_model_warning_deduplication_and_approved_retry(api):
    b = api.register()
    assert b.get("session/status")["model"] == "loaded"
    for _ in range(21):
        b.post("portal/courses")
    assert len(b.get("incidents")["items"]) == 1
    b.post("portal/export", 423)
    api.tick()
    api.client().post("review/decision", code=api.code(), decision="allow")
    evidence = b.get("incidents?outcome=approved")["items"][0]["evidence"]
    assert evidence["model_version"] == "iforest-1"
    assert evidence["rule_points"] == 65
    assert "transcript" in b.post("portal/export")["result"]
    b.post("portal/export", 423)
    b.post("auth/logout")
    assert not api.tick()
