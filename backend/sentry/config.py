import os
from urllib.parse import urlparse


def settings():
    env = os.environ
    local = env.get("LOCAL_DEMO") == "1"
    origin = env.get("PORTAL_ORIGIN", "http://127.0.0.1:5000" if local else "")
    return dict(
        DATABASE_URL=env.get("DATABASE_URL"),
        SECRET_KEY=env.get("SESSION_HMAC_KEY", ""),
        LOCAL_DEMO=local,
        PORTAL_ORIGIN=origin,
        EXTENSION_ORIGIN=env.get("EXTENSION_ORIGIN"),
        REVIEW_URL=env.get("REVIEW_URL", origin + "/review"),
        SMTP_HOST=env.get("SMTP_HOST", "127.0.0.1"),
        SMTP_PORT=int(env.get("SMTP_PORT", "1025" if local else "587")),
        SMTP_USER=env.get("SMTP_USER"),
        SMTP_PASSWORD=env.get("SMTP_PASSWORD"),
        SMTP_TLS=env.get("SMTP_TLS", "0" if local else "1") == "1",
        MAIL_FROM=env.get("MAIL_FROM", "sentry@example.test"),
        MODEL_PATH=env.get("MODEL_PATH", "model.sentrymodel"),
        MAX_CONTENT_LENGTH=8192,
    )


def validate(cfg):
    if not cfg["DATABASE_URL"] or len(cfg["SECRET_KEY"]) < 32:
        raise ValueError("Set DATABASE_URL and a random SESSION_HMAC_KEY of at least 32 characters")
    origin = urlparse(cfg["PORTAL_ORIGIN"])
    review = urlparse(cfg["REVIEW_URL"])
    if not origin.hostname or origin.path or not review.hostname or review.fragment:
        raise ValueError("Invalid portal origin or review URL")
    if cfg["LOCAL_DEMO"]:
        if origin.hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("Demo portal must be loopback only")
    elif origin.scheme != "https" or review.scheme != "https" or not cfg["SMTP_TLS"]:
        raise ValueError("Require HTTPS and SMTP STARTTLS outside local demo mode")
    if not cfg["SMTP_TLS"] and cfg["SMTP_HOST"] not in ("127.0.0.1", "localhost"):
        raise ValueError("Plain SMTP is allowed only on loopback")
