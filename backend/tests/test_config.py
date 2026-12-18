"""Exercise the HTTPS-only configuration with a simulated TLS origin."""

import pytest

from sentry.api import create_app
from sentry.config import validate

ORIGIN = "https://portal.example.test"


def test_secure_settings_and_disabled_demo_overrides(api):
    api.register()
    config = dict(
        TESTING=True,
        LOCAL_DEMO=False,
        PORTAL_ORIGIN=ORIGIN,
        REVIEW_URL=ORIGIN + "/review",
        SECRET_KEY=api.app.config["SECRET_KEY"],
        DATABASE_URL=api.app.config["DATABASE_URL"],
        MODEL_PATH=None,
        SMTP_TLS=True,
    )
    with pytest.raises(ValueError):
        validate(dict(config, SMTP_TLS=False))
    with pytest.raises(ValueError):
        validate(dict(config, PORTAL_ORIGIN="http://portal.example.test"))
    app = create_app(config)
    try:
        client = app.test_client()
        headers = {"Origin": ORIGIN}
        login = client.post(
            "/api/auth/login",
            base_url=ORIGIN,
            headers=headers,
            json={"email": "student@example.test", "password": api.password},
        )
        assert login.status_code == 200
        cookie = login.headers["Set-Cookie"]
        assert cookie.startswith("__Host-sentry=")
        for attribute in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
            assert attribute in cookie
        assert "Domain=" not in cookie
        headers["X-CSRF-Token"] = login.json["csrf"]
        attempt = client.post(
            "/api/portal/export", base_url=ORIGIN, headers=headers, json={"demo_network": "B"}
        )
        assert attempt.status_code == 400
        assert attempt.json == {"error": "invalid_network"}
        assert client.get("/api/events", base_url=ORIGIN).json["items"] == []
    finally:
        app.extensions["database"].pool.closeall()
