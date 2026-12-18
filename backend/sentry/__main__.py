import argparse
import getpass

from psycopg2.extras import Json

from .config import settings, validate
from .db import Database, one


def seed(db, email):
    from .api import PASSWORDS

    password = getpass.getpass("New demo password (12-256 characters): ")
    if not 12 <= len(password) <= 256 or not email.endswith("@example.test"):
        raise SystemExit("Use a test identity at example.test and a valid password")
    with db.transaction() as cur:
        now = db.now(cur)
        fixed = Json(dict(samples=8, browsers=["Chrome"], exported=False, p95=6))
        created = one(
            cur,
            """INSERT INTO users(email,password_hash,created_at,verified_at,fixed_baseline)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            email.lower(),
            PASSWORDS.hash(password),
            now,
            now,
            fixed,
        )
    print("Created demo account" if created else "Account already exists, unchanged")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["migrate", "worker", "serve", "seed"])
    parser.add_argument("--email", default="student@example.test")
    args = parser.parse_args()
    cfg = settings()
    validate(cfg)
    if args.command == "serve":
        from .api import create_app

        create_app(cfg).run(host="127.0.0.1", port=5000, debug=False)
        return
    db = Database(cfg)
    if args.command == "migrate":
        db.migrate()
    elif args.command == "worker":
        from .worker import run

        run(db, cfg)
    elif args.command == "seed":
        if not cfg["LOCAL_DEMO"]:
            raise SystemExit("Seeding requires LOCAL_DEMO=1")
        seed(db, args.email)


if __name__ == "__main__":
    main()
