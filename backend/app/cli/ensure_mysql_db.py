"""Ensure the permanent MySQL 8 database (nexora_db) exists without resetting data.

Reads DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, and DB_NAME strictly from
process environment variables. Exit codes:
  0  - Connected and database verified/created
  10 - MySQL authentication failed (errno 1044/1045)
  11 - MySQL connection or version error
"""

import os
import re
import sys
import pymysql

EXIT_AUTH_FAILED = 10
EXIT_CONN_FAILED = 11


def _parse_version(ver_str: str) -> tuple[int, int, int]:
    nums = [int(x) for x in re.findall(r"\d+", ver_str)[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def main() -> int:
    host = os.environ.get("DB_HOST", "localhost").strip()
    port = int(os.environ.get("DB_PORT", "3306"))
    user = os.environ.get("DB_USER", "root").strip()
    password = os.environ.get("DB_PASSWORD", "")
    db_name = os.environ.get("DB_NAME", "nexora_db").strip()

    if not db_name or not db_name.replace("_", "").isalnum():
        print(f"[ERROR] Invalid database name: {db_name!r}", file=sys.stderr)
        return EXIT_CONN_FAILED

    try:
        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            charset="utf8mb4",
            connect_timeout=5,
        )
    except pymysql.err.OperationalError as exc:
        errno = exc.args[0] if exc.args else None
        msg = exc.args[1] if len(exc.args) > 1 else str(exc)
        if errno in (1044, 1045):
            print(f"[AUTH ERROR] MySQL authentication failed for '{user}@{host}': {msg}", file=sys.stderr)
            return EXIT_AUTH_FAILED
        print(f"[CONNECTION ERROR] Cannot connect to MySQL at {host}:{port}: {msg}", file=sys.stderr)
        return EXIT_CONN_FAILED

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT VERSION()")
            ver = str(cur.fetchone()[0])
            if _parse_version(ver) < (8, 0, 16):
                print(f"[ERROR] MySQL {ver} found; MySQL 8.0.16+ is required.", file=sys.stderr)
                return EXIT_CONN_FAILED
            cur.execute(
                "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME = %s",
                (db_name,),
            )
            exists = cur.fetchone() is not None
            if not exists:
                cur.execute(
                    f"CREATE DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                print(f"      Created persistent database '{db_name}' on MySQL {ver}.")
            else:
                print(f"      Reusing existing persistent database '{db_name}' on MySQL {ver}.")
        conn.commit()
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
