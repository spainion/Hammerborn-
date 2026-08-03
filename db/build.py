#!/usr/bin/env python3
"""
Build the campaign database.

  python3 db/build.py              run all migrations in order (fresh world)
  python3 db/build.py --from-dump  restore from db/wandering_age.sql (resume a campaign)
  python3 db/build.py --verify     build, then run the audit and crossover scans

The SQL dump is the version-controlled source of truth. Migrations are kept so the
world can be rebuilt from scratch and so the schema history is auditable.
"""
import os
import sys
import glob
import shutil
import sqlite3
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

from wandering_age.paths import DB_PATH, SQL_DUMP, MIGRATIONS  # noqa: E402


def from_dump():
    if not os.path.exists(SQL_DUMP):
        raise SystemExit(f"No dump at {SQL_DUMP}")
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    if os.path.exists(DB_PATH):
        shutil.copy(DB_PATH, DB_PATH + ".bak")
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    with open(SQL_DUMP, encoding="utf-8") as fh:
        con.executescript(fh.read())
    con.commit()
    n = sum(
        con.execute(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0]
        for t in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    )
    tables = con.execute(
        "SELECT COUNT(*) FROM sqlite_master "
        "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchone()[0]
    con.close()
    print(f"restored {DB_PATH}: {tables} tables, {n} rows")


def run_migrations():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    files = sorted(glob.glob(os.path.join(MIGRATIONS, "*.py")))
    if not files:
        raise SystemExit("no migrations found")
    for f in files:
        print(f"-> {os.path.basename(f)}")
        r = subprocess.run([sys.executable, f], cwd=os.path.dirname(DB_PATH),
                           capture_output=True, text=True)
        out = (r.stdout or "").strip()
        if out:
            print("   " + out.replace("\n", "\n   "))
        if r.returncode != 0:
            print(r.stderr)
            raise SystemExit(f"migration failed: {f}")
    print(f"built {DB_PATH}")


def verify():
    for tool in ("audit.py", "crossover.py"):
        p = os.path.join(ROOT, "tools", tool)
        print(f"\n=== {tool} ===")
        subprocess.run(
            [sys.executable, p], cwd=os.path.dirname(DB_PATH), check=True
        )


if __name__ == "__main__":
    if "--from-dump" in sys.argv:
        from_dump()
    else:
        run_migrations()
    if "--verify" in sys.argv:
        verify()
