import hmac
import ipaddress
import re
from datetime import timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .config import settings, validate
from .db import Database, audit, enqueue, one, secret
from .lifecycle import enforce, pending, settle
from .reports import reports
from .risk import Detector, history, monitor

PASSWORDS = PasswordHasher()
DUMMY_HASH = PASSWORDS.hash(secret())


def error(code, status):
    return jsonify(error=code), status


def client_network():
    ip = ipaddress.ip_address(request.remote_addr)
    return str(ipaddress.ip_network((ip, 24 if ip.version == 4 else 48), strict=False))


def browser():
    ua = request.user_agent.string
    for marker, name in (
        ("Edg/", "Edge"),
        ("Firefox/", "Firefox"),
        ("Chrome/", "Chrome"),
        ("Safari/", "Safari"),
    ):
        if marker in ua:
            return name
    return "Other"


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(settings())
    app.config.update(overrides or {})
    cfg = app.config
    validate(cfg)
    db = Database(cfg)
    app.extensions["database"] = db
    detector = Detector(cfg["MODEL_PATH"], cfg["SECRET_KEY"])
    cookie = "sentry_demo" if cfg["LOCAL_DEMO"] else "__Host-sentry"
    secure = not cfg["LOCAL_DEMO"]
    review = urlsplit(cfg["REVIEW_URL"])
    review_origin = f"{review.scheme}://{review.netloc}"
    origins = {cfg["PORTAL_ORIGIN"]}
    if cfg["LOCAL_DEMO"]:
        origins.add("chrome-extension://jhhnoemoahmljkocejhnonobefkodnac")
    if cfg["EXTENSION_ORIGIN"]:
        origins.add(cfg["EXTENSION_ORIGIN"])

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return error(exc.name.lower().replace(" ", "_"), exc.code)

    @app.errorhandler(Exception)
    def unexpected(exc):
        # SQL exceptions can contain bound parameters, including sensitive fields.
        app.logger.error("Request failed (%s)", type(exc).__name__)
        if app.testing:
            raise exc
        return error("internal_error", 500)

    @app.before_request
    def boundary():
        if cfg["LOCAL_DEMO"] and not ipaddress.ip_address(request.remote_addr).is_loopback:
            return error("loopback_only", 403)
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return
        allowed = {review_origin} if request.path.startswith("/api/review/") else origins
        if request.headers.get("Origin") not in allowed:
            return error("origin", 403)
        if not request.is_json:
            return error("json_required", 415)
        g.body = request.get_json()
        if not isinstance(g.body, dict):
            return error("invalid_body", 400)

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
            }
        )
        if request.endpoint == "portal_page":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'self'"
            )
        if g.get("clear_cookie"):
            response.delete_cookie(cookie, path="/", secure=secure, httponly=True, samesite="Lax")
        return response

    def limited(operation, count, subject=None):
        key = db.digest("limit", operation + ":" + (subject or request.remote_addr))
        with db.transaction() as cur:
            now = db.now(cur)
            result = one(
                cur,
                """INSERT INTO rate_limits AS r(bucket,until_at,hits) VALUES (%s,%s,1)
                ON CONFLICT(bucket) DO UPDATE SET
                  hits=CASE WHEN r.until_at<=%s THEN 1 ELSE r.hits+1 END,
                  until_at=CASE WHEN r.until_at<=%s THEN excluded.until_at ELSE r.until_at END
                RETURNING hits""",
                key,
                now + timedelta(minutes=1),
                now,
                now,
            )
            return result["hits"] > count

    def authenticated(view):
        @wraps(view)
        def wrapped(**kwargs):
            token = request.cookies.get(cookie)
            if not token:
                return error("sign_in_required", 401)
            csrf = db.digest("csrf", token)
            if request.method not in ("GET", "HEAD"):
                supplied = request.headers.get("X-CSRF-Token", "")
                if not hmac.compare_digest(csrf.encode(), supplied.encode()):
                    return error("csrf", 403)
            with db.transaction() as cur:
                digest = db.digest("session", token)
                # Serialize owner actions before taking individual session locks.
                # This prevents two profiles deadlocking when revoking each other.
                if request.endpoint == "revoke":
                    one(
                        cur,
                        """SELECT pg_advisory_xact_lock(hashtextextended(user_id::text,1))
                                FROM sessions WHERE token_digest=%s""",
                        digest,
                    )
                session = one(
                    cur, "SELECT * FROM sessions WHERE token_digest=%s FOR UPDATE", digest
                )
                now = db.now(cur)
                if session:
                    enforce(cur, session, now)
                if not session or not session["token_digest"]:
                    g.clear_cookie = True
                    return error("sign_in_required", 401)
                if session["state"] != "active" and request.endpoint not in ("status", "logout"):
                    return error("verification_required", 423)
                g.session, g.cur, g.now, g.csrf = session, cur, now, csrf
                return view(**kwargs)

        return wrapped

    bundle = Path(__file__).resolve().parents[2] / "extension" / "dist"

    @app.get("/")
    @app.get("/review")
    def portal_page():
        return send_from_directory(bundle, "portal.html")

    @app.get("/assets/<path:filename>")
    def portal_assets(filename):
        return send_from_directory(bundle / "assets", filename)

    @app.get("/health")
    def health():
        with db.transaction() as cur:
            one(cur, "SELECT count(*) FROM migrations")
        return jsonify(status="ok", model="loaded" if detector.artifact else "rules_only")

    @app.post("/api/auth/<operation>")
    def auth(operation):
        if operation not in ("register", "login", "verify-email"):
            return error("not_found", 404)
        if limited(operation, {"register": 8, "login": 20, "verify-email": 20}[operation]):
            return error("rate_limited", 429)
        if operation == "verify-email":
            code = g.body.get("code")
            if not isinstance(code, str) or not code:
                return error("invalid_code", 400)
            with db.transaction() as cur:
                now = db.now(cur)
                user = one(
                    cur,
                    """UPDATE users SET verified_at=%s,verify_digest=NULL,verify_until=NULL
                        WHERE verify_digest=%s AND verify_until>%s RETURNING id""",
                    now,
                    db.digest("verify", code),
                    now,
                )
                return jsonify(verified=True) if user else error("invalid_code", 400)
        email, password = g.body.get("email"), g.body.get("password")
        if not isinstance(email, str) or not isinstance(password, str):
            return error("invalid_credentials", 400)
        email = email.strip().lower()
        if (
            len(email) > 254
            or not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", email)
            or not 12 <= len(password) <= 256
        ):
            return error("invalid_credentials", 400)
        if limited(operation + "-account", 6, email):
            return error("rate_limited", 429)
        if operation == "register":
            encoded = PASSWORDS.hash(password)
            with db.transaction() as cur:
                now = db.now(cur)
                user = one(
                    cur,
                    """INSERT INTO users(email,password_hash,created_at)
                    VALUES (%s,%s,%s) ON CONFLICT(email) DO NOTHING RETURNING id""",
                    email,
                    encoded,
                    now,
                )
                if not user:
                    user = one(
                        cur,
                        """SELECT id,password_hash FROM users WHERE email=%s
                                      AND verified_at IS NULL FOR UPDATE""",
                        email,
                    )
                    if user:
                        try:
                            PASSWORDS.verify(user["password_hash"], password)
                        except VerifyMismatchError:
                            user = None
                if user:
                    enqueue(cur, user["id"], "verify", now)
            return jsonify(message="check_inbox"), 202

        with db.transaction() as cur:
            user = one(cur, "SELECT * FROM users WHERE email=%s", email)
        try:
            PASSWORDS.verify(user["password_hash"] if user else DUMMY_HASH, password)
        except VerifyMismatchError:
            return error("invalid_credentials", 401)
        if not user or not user["verified_at"]:
            return error("invalid_credentials", 401)
        token = secret()
        with db.transaction() as cur:
            now = db.now(cur)
            old = one(
                cur,
                "SELECT * FROM sessions WHERE token_digest=%s FOR UPDATE",
                db.digest("session", request.cookies.get(cookie, "")),
            )
            if old:
                enforce(cur, old, now)
                settle(cur, old, now, "replaced")
            session = one(
                cur,
                """INSERT INTO sessions(user_id,token_digest,browser,network,
                       started_at,last_seen,expires_at,state) VALUES (%s,%s,%s,%s,%s,%s,%s,'active')
                       RETURNING id""",
                user["id"],
                db.digest("session", token),
                browser(),
                client_network(),
                now,
                now,
                now + timedelta(hours=8),
            )
            audit(cur, session["id"], now, "login")
        response = jsonify(session_id=session["id"], csrf=db.digest("csrf", token))
        response.set_cookie(
            cookie, token, secure=secure, httponly=True, samesite="Lax", path="/", max_age=8 * 3600
        )
        return response

    @app.post("/api/auth/logout")
    @authenticated
    def logout():
        settle(g.cur, g.session, g.now, "logout")
        g.clear_cookie = True
        return jsonify(signed_out=True)

    @app.get("/api/session/status")
    @authenticated
    def status():
        s = g.session
        data = dict(state=s["state"], server_time=g.now.isoformat(), csrf=g.csrf)
        if s["state"] != "active":
            challenge = pending(g.cur, s["id"])
            deadline = challenge["deadline"]
            return jsonify(
                **data,
                deadline=deadline.isoformat() if deadline else None,
                challenge_id=challenge["incident_id"],
            )
        account = one(g.cur, "SELECT email FROM users WHERE id=%s", s["user_id"])
        latest = one(
            g.cur,
            """SELECT id,action,outcome,at,evidence->'rules' AS rules
                                FROM incidents WHERE session_id=%s
                                ORDER BY at DESC LIMIT 1""",
            s["id"],
        )
        return jsonify(
            **data,
            email=account["email"],
            session_id=s["id"],
            score=s["risk"],
            latest=latest,
            learning=history(g.cur, s["user_id"])["samples"] < 5,
            model="loaded" if detector.artifact else "rules_only",
            demo=cfg["LOCAL_DEMO"],
        )

    @app.delete("/api/sessions/<uuid:sid>")
    @authenticated
    def revoke(sid):
        target = one(
            g.cur,
            "SELECT * FROM sessions WHERE id=%s AND user_id=%s FOR UPDATE",
            str(sid),
            g.session["user_id"],
        )
        if not target:
            return error("not_found", 404)
        now = db.now(g.cur)
        enforce(g.cur, target, now)
        settle(g.cur, target, now, "manual")
        g.clear_cookie = str(sid) == g.session["id"]
        return jsonify(state=target["state"])

    @app.post("/api/review/<operation>")
    def review_action(operation):
        if operation not in ("decision", "status"):
            return error("not_found", 404)
        if limited("review", 40):
            return error("rate_limited", 429)
        code = g.body.get("code")
        decision = g.body.get("decision")
        if not isinstance(code, str) or not code:
            return error("invalid_code", 400)
        if operation == "decision" and decision not in ("allow", "block"):
            return error("invalid_decision", 400)
        with db.transaction() as cur:
            digest = db.digest("review", code)
            session = one(
                cur,
                """SELECT s.* FROM challenges c JOIN sessions s ON s.id=c.session_id
                          WHERE c.digest=%s FOR UPDATE OF s""",
                digest,
            )
            if session:
                now = db.now(cur)
                enforce(cur, session, now)
                ch = pending(cur, session["id"])
                if ch and ch["digest"] == digest and session["state"] == "pending":
                    if operation == "status":
                        return jsonify(
                            state="pending",
                            server_time=now.isoformat(),
                            deadline=ch["deadline"].isoformat(),
                            browser=session["browser"],
                        )
                    reason = "approved" if decision == "allow" else "denied"
                    settle(cur, session, now, reason)
                    return jsonify(result=reason)
            return error("invalid_or_closed", 410)

    resources = {
        "profile": {"name": "Test Student"},
        "courses": ["Networks", "Databases"],
        "grades": {"Networks": "A", "Databases": "B"},
        "export": {"transcript": "Synthetic transcript | Networks A | Databases B"},
    }

    @app.post("/api/portal/<resource>")
    @authenticated
    def portal(resource):
        if resource not in resources:
            return error("not_found", 404)
        network = client_network()
        if "demo_network" in g.body:
            if not cfg["LOCAL_DEMO"] or g.body["demo_network"] not in ("A", "B", "C"):
                return error("invalid_network", 400)
            network = {"A": "127.0.0.0/24", "B": "192.0.2.0/24", "C": "198.51.100.0/24"}[
                g.body["demo_network"]
            ]
        status_code, evidence = monitor(g.cur, g.session, g.now, resource, network, detector)
        if status_code == 401:
            g.clear_cookie = True
            return error("critical_block", 401)
        if status_code == 423:
            return error("verification_required", 423)
        return jsonify(result=resources[resource], score=evidence["score"])

    reports(app, authenticated)
    return app
