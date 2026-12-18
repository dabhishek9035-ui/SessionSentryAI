"""Disposable, loopback-only PostgreSQL for integration tests. Never uses DATABASE_URL."""

import os
import secrets
import shutil
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def cluster():
    path = os.getenv("PG_BIN") or shutil.which("initdb")
    if path:
        bin_dir = Path(path) if os.getenv("PG_BIN") else Path(path).parent
    else:
        bin_dir = Path("C:/Program Files/PostgreSQL/16/bin")

    def run(program, *args):
        subprocess.run(
            [str(bin_dir / program), *args], check=True, timeout=45, stdout=subprocess.DEVNULL
        )

    with tempfile.TemporaryDirectory(prefix="sentry-pg-") as folder:
        data = str(Path(folder) / "pg")
        password = secrets.token_hex(24)
        pw = Path(folder) / "password"
        pw.write_text(password + "\n", encoding="ascii")
        run(
            "initdb",
            "-D",
            data,
            "-U",
            "test_user",
            "-A",
            "scram-sha-256",
            "--pwfile",
            str(pw),
            "--no-sync",
            "-E",
            "UTF8",
            "--locale=C",
        )
        pw.unlink()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        opts = f"-F -p {port} -h 127.0.0.1"
        if os.name != "nt":
            opts += f" -k '{folder}'"
        log = Path(folder) / "server.log"
        try:
            run("pg_ctl", "-D", data, "-l", str(log), "-o", opts, "-w", "start")
        except Exception:
            if log.exists():
                print(log.read_text(errors="replace"))
            raise
        try:
            yield f"postgresql://test_user:{password}@127.0.0.1:{port}/postgres"
        finally:
            run("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    import psycopg2

    with cluster() as url:
        conn = psycopg2.connect(url)
        print("PostgreSQL connected", conn.server_version)
        conn.close()
