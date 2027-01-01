"""Verify a real PostgreSQL connection through the relay before serving traffic."""
import os
import time

import psycopg2


def main():
    deadline = time.monotonic() + 60
    while True:
        try:
            with psycopg2.connect(
                host="127.0.0.1",
                port=15432,
                dbname=os.environ["POSTGRESQL_ADDON_DB"],
                user=os.environ["POSTGRESQL_ADDON_USER"],
                password=os.environ["POSTGRESQL_ADDON_PASSWORD"],
                connect_timeout=4,
                options="-c statement_timeout=4000",
            ) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT rolsuper, rolcreaterole, rolcreatedb "
                        "FROM pg_roles WHERE rolname = current_user"
                    )
                    privileges = cur.fetchone()
                    if privileges is None or any(privileges):
                        raise SystemExit(
                            "Use a dedicated non-superuser PostgreSQL application role."
                        )
            print("[startup] PostgreSQL authentication and query succeeded")
            return
        except psycopg2.OperationalError:
            if time.monotonic() >= deadline:
                raise SystemExit(
                    "PostgreSQL connection failed. Check Windows service, "
                    "Tailscale grants/Serve, database name, role and password."
                )
            time.sleep(2)


if __name__ == "__main__":
    main()
