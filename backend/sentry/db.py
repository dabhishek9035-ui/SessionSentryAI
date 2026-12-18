import hashlib
import hmac
import secrets
from contextlib import contextmanager
from pathlib import Path

from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool


class Database:
    def __init__(self, config):
        self.key = config["SECRET_KEY"].encode()
        self.clock = config.get("CLOCK")
        self.pool = ThreadedConnectionPool(
            1, 24, config["DATABASE_URL"], options="-c timezone=UTC", connect_timeout=5
        )

    @contextmanager
    def transaction(self):
        conn = self.pool.getconn()
        try:
            with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
        finally:
            self.pool.putconn(conn)

    def now(self, cur):
        if self.clock:
            return self.clock()
        return one(cur, "SELECT clock_timestamp() AS t")["t"]

    def digest(self, purpose, value):
        return hmac.new(self.key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()

    def migrate(self):
        with self.transaction() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(7294115)")
            cur.execute("CREATE TABLE IF NOT EXISTS migrations(name text PRIMARY KEY)")
            for file in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
                if not one(cur, "SELECT name FROM migrations WHERE name=%s", file.name):
                    cur.execute(file.read_text(encoding="utf-8"))
                    cur.execute("INSERT INTO migrations VALUES (%s)", (file.name,))


def one(cur, sql, *params):
    cur.execute(sql, params)
    return cur.fetchone()


def rows(cur, sql, *params):
    cur.execute(sql, params)
    return cur.fetchall()


def audit(cur, sid, now, event):
    cur.execute(
        "INSERT INTO audit_events(session_id,at,event) VALUES (%s,%s,%s)", (sid, now, event)
    )


def enqueue(cur, uid, kind, now, incident=None):
    cur.execute(
        """INSERT INTO mail_jobs(user_id,kind,available_at,incident_id)
                   VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (uid, kind, now, incident),
    )


def secret():
    return secrets.token_urlsafe(32)
