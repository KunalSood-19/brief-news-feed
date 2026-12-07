"""Container entrypoint helper: wait until the service database accepts queries."""
from __future__ import annotations

import os
import sys
import time

from sqlalchemy import create_engine, text

from .db import normalize_database_url


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 1
    timeout = int(os.environ.get("DB_WAIT_TIMEOUT_SECONDS", "90"))
    deadline = time.monotonic() + timeout
    engine = create_engine(normalize_database_url(url), pool_pre_ping=True)
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            print("database is ready")
            return 0
        except Exception as exc:  # noqa: BLE001 - retry loop
            last_error = exc
            time.sleep(2)
    print(f"database did not become ready: {last_error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
