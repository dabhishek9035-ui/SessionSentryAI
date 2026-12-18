"""Take the session lock first, then challenge, then mail job in all state transitions."""

from datetime import timedelta

from .db import audit, one, rows


def lock(cur, sid):
    return one(cur, "SELECT * FROM sessions WHERE id=%s FOR UPDATE", sid)


def pending(cur, sid):
    return one(
        cur,
        """SELECT * FROM challenges WHERE session_id=%s
                       AND result IS NULL FOR UPDATE""",
        sid,
    )


def settle(cur, session, now, reason):
    sid = session["id"]
    if session["state"] in ("revoked", "expired"):
        return
    challenge = pending(cur, sid)
    if challenge:
        iid = challenge["incident_id"]
        cur.execute(
            """UPDATE challenges SET digest=NULL,result=%s,decided_at=%s
                       WHERE incident_id=%s""",
            (reason, now, iid),
        )
        cur.execute(
            """UPDATE incidents SET outcome=%s,resolved_at=%s WHERE id=%s""", (reason, now, iid)
        )
        cur.execute(
            """UPDATE mail_jobs SET status='cancelled',lease=NULL
                       WHERE incident_id=%s AND status='queued'""",
            (iid,),
        )
    if reason == "approved":
        if not challenge:
            raise ValueError("Missing challenge")
        cur.execute("UPDATE sessions SET state='active' WHERE id=%s", (sid,))
        session["state"] = "active"
    else:
        state = "expired" if reason == "expired" else "revoked"
        # Only uneventful, completed sessions with real activity feed user history.
        cur.execute(
            """UPDATE sessions SET state=%s,ended_at=%s,reason=%s,token_digest=NULL,
                    trusted=(%s AND EXISTS (SELECT 1 FROM session_events WHERE session_id=%s)
                    AND NOT EXISTS (SELECT 1 FROM incidents WHERE session_id=%s))
                    WHERE id=%s""",
            (state, now, reason, reason == "logout", sid, sid, sid),
        )
        session.update(state=state, reason=reason, token_digest=None)
    audit(cur, sid, now, reason)


def enforce(cur, session, now):
    if session["state"] in ("revoked", "expired"):
        return
    if session["expires_at"] <= now:
        settle(cur, session, now, "expired")
    elif session["state"] in ("pending", "sending"):
        challenge = pending(cur, session["id"])
        if now >= (challenge["deadline"] or challenge["dispatch_until"]):
            settle(cur, session, now, "timeout" if challenge["deadline"] else "email_unavailable")


def hold(cur, session, iid, now):
    sid = session["id"]
    cur.execute("UPDATE sessions SET state='sending' WHERE id=%s", (sid,))
    cur.execute(
        """INSERT INTO challenges(incident_id,session_id,dispatch_until)
                   VALUES (%s,%s,%s)""",
        (iid, sid, now + timedelta(seconds=15)),
    )
    audit(cur, sid, now, "sending")


def sweep(db):
    with db.transaction() as cur:
        now = db.now(cur)
        due = rows(
            cur,
            """SELECT s.* FROM sessions s WHERE token_digest IS NOT NULL
            AND (expires_at<=%s OR EXISTS (
                SELECT 1 FROM challenges c WHERE c.session_id=s.id AND c.result IS NULL
                AND coalesce(deadline,dispatch_until)<=%s))
            ORDER BY s.id LIMIT 100 FOR UPDATE OF s SKIP LOCKED""",
            now,
            now,
        )
        for session in due:
            enforce(cur, session, db.now(cur))
        cur.execute("DELETE FROM rate_limits WHERE until_at<=%s", (now,))
        cur.execute(
            """UPDATE users SET verify_digest=NULL,verify_until=NULL
                       WHERE verify_until<=%s""",
            (now,),
        )


def purge(db):
    with db.transaction() as cur:
        now = db.now(cur)
        cutoff = now - timedelta(days=30)
        cur.execute("DELETE FROM session_events WHERE at<%s", (now - timedelta(days=7),))
        for table in ("alert_feedback", "mail_jobs", "challenges"):
            cur.execute(
                f"""DELETE FROM {table} WHERE incident_id IN
                        (SELECT id FROM incidents WHERE at<%s)""",
                (cutoff,),
            )
        cur.execute("DELETE FROM incidents WHERE at<%s", (cutoff,))
        cur.execute("DELETE FROM audit_events WHERE at<%s", (cutoff,))
        cur.execute("DELETE FROM mail_jobs WHERE available_at<%s", (cutoff,))
        cur.execute("DELETE FROM sessions WHERE ended_at<%s", (cutoff,))
