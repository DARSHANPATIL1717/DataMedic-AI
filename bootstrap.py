"""One-shot PostgreSQL provisioning, never invoked from HTTP handlers."""

import os

from psycopg import sql

import database as db


def main():
    secret = os.environ["RUNTIME_PASSWORD"]
    if len(secret) < 32:
        raise RuntimeError("Generate the application credential with init_env.py.")
    db.schema()
    with db.connect() as c:
        if not c.execute(
            "SELECT 1 FROM pg_roles WHERE rolname='datamedic_app'"
        ).fetchone():
            c.execute(
                "CREATE ROLE datamedic_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT"
            )
        verifier = c.pgconn.encrypt_password(
            secret.encode(), b"datamedic_app", b"scram-sha-256"
        ).decode()
        c.execute(
            sql.SQL("ALTER ROLE datamedic_app PASSWORD {}").format(
                sql.Literal(verifier)
            )
        )
        c.execute("""
          REVOKE CREATE ON SCHEMA public FROM PUBLIC;
          GRANT USAGE ON SCHEMA public TO datamedic_app;
          GRANT SELECT, INSERT, UPDATE, DELETE ON users, sessions, datasets, garbage TO datamedic_app;
          GRANT SELECT, INSERT ON versions, migrations TO datamedic_app;
          ALTER ROLE datamedic_app SET statement_timeout='20s';
          ALTER ROLE datamedic_app SET idle_in_transaction_session_timeout='60s';
        """)


if __name__ == "__main__":
    main()
