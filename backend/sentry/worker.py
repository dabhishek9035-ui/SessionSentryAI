"""Persistent outbox. The SMTP call runs outside all database transactions."""

import logging
import smtplib
import ssl
import time
from datetime import timedelta
from email.message import EmailMessage

from .db import audit, one, secret
from .lifecycle import enforce, lock, pending, purge, settle, sweep


def claim(db):
    with db.transaction() as cur:
        now = db.now(cur)
        return one(
            cur,
            """
            WITH candidate AS (
              SELECT id FROM mail_jobs WHERE status='queued' AND available_at<=%s
              ORDER BY (kind='challenge') DESC, available_at,id LIMIT 1
              FOR UPDATE SKIP LOCKED
            )
            UPDATE mail_jobs j SET attempts=attempts+1,lease=gen_random_uuid(),available_at=%s
            FROM candidate c,users u
            WHERE j.id=c.id AND j.user_id=u.id
            RETURNING j.*,u.email,
                (SELECT session_id FROM incidents WHERE id=j.incident_id) AS sid,
                (SELECT evidence->'rules' FROM incidents WHERE id=j.incident_id) AS reasons,
                (SELECT at FROM incidents WHERE id=j.incident_id) AS detected_at,
                (SELECT browser FROM sessions s JOIN incidents x ON x.session_id=s.id
                    WHERE x.id=j.incident_id) AS browser""",
            now,
            now + timedelta(seconds=8),
        )


def message(config, job, code):
    mail = EmailMessage()
    mail["To"] = job["email"]
    mail["From"] = config["MAIL_FROM"]
    if job["kind"] == "verify":
        mail["Subject"] = "SessionSentry | Verify your email"
        body = (
            "Use this code to finish registration within 15 minutes.\n"
            f"Code: {code}\nIgnore this email if you did not register."
        )
    else:
        details = (
            f"Student portal | {job['browser']} | {job['detected_at'].isoformat()}\n"
            + ", ".join(key.replace("_", " ") for key in job["reasons"])
        )
        if job["kind"] == "challenge":
            mail["Subject"] = "SessionSentry | Review within two minutes"
            body = (
                details + "\nAccess paused. Approve or block within 120 seconds. "
                "Without a decision this session will be signed out.\n"
                + config["REVIEW_URL"]
                + "#code="
                + code
            )
        else:
            mail["Subject"] = "SessionSentry | Session blocked"
            body = details + "\nWe signed this session out. Sign in again to review the incident."
    mail.set_content(body)
    return mail


def send(config, mail):
    with smtplib.SMTP(config["SMTP_HOST"], config["SMTP_PORT"], timeout=3) as smtp:
        if config["SMTP_TLS"]:
            smtp.starttls(context=ssl.create_default_context())
        if config.get("SMTP_USER"):
            smtp.login(config["SMTP_USER"], config["SMTP_PASSWORD"])
        smtp.send_message(mail)


def finalize(db, job, code, sent):
    with db.transaction() as cur:
        session = lock(cur, job["sid"]) if job["kind"] == "challenge" else None
        now = db.now(cur)
        if session:
            enforce(cur, session, now)
            challenge = pending(cur, session["id"])
            if not challenge or challenge["incident_id"] != job["incident_id"]:
                return
        if not one(
            cur,
            """SELECT id FROM mail_jobs WHERE id=%s AND lease=%s
                   AND status='queued' FOR UPDATE""",
            job["id"],
            job["lease"],
        ):
            return
        if not sent:
            status = "failed" if job["attempts"] >= 3 else "queued"
            cur.execute(
                """UPDATE mail_jobs SET status=%s,lease=NULL,available_at=%s
                        WHERE id=%s""",
                (status, now + timedelta(seconds=2), job["id"]),
            )
            if session and status == "failed":
                settle(cur, session, now, "email_unavailable")
            return

        if job["kind"] == "verify":
            cur.execute(
                """UPDATE users SET verify_digest=%s,verify_until=%s
                        WHERE id=%s AND verified_at IS NULL""",
                (db.digest("verify", code), now + timedelta(minutes=15), job["user_id"]),
            )
        if session:
            cur.execute(
                """UPDATE challenges SET sent_at=%s,deadline=%s,digest=%s
                        WHERE incident_id=%s""",
                (now, now + timedelta(seconds=120), db.digest("review", code), job["incident_id"]),
            )
            cur.execute("UPDATE sessions SET state='pending' WHERE id=%s", (session["id"],))
            cur.execute("UPDATE incidents SET outcome='pending' WHERE id=%s", (job["incident_id"],))
            audit(cur, session["id"], now, "pending")
        cur.execute("UPDATE mail_jobs SET status='sent',lease=NULL WHERE id=%s", (job["id"],))


def tick(db, config):
    sweep(db)
    job = claim(db)
    if not job:
        return False
    code = secret()
    try:
        send(config, message(config, job, code))
    except (OSError, smtplib.SMTPException):
        logging.warning("SMTP handoff failed for job %s", job["id"])
        finalize(db, job, code, False)
    else:
        finalize(db, job, code, True)
    return True


def run(db, config):
    next_purge = 0
    while True:
        if time.monotonic() >= next_purge:
            purge(db)
            next_purge = time.monotonic() + 3600
        if not tick(db, config):
            time.sleep(1)
