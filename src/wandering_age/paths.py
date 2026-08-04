"""Shared paths and database connection for The Wandering Age.

Resolves the repository root regardless of where a script is invoked from, so
`wa status`, `python -m wandering_age.console status`, and `tools/audit.py` all
find the same database.
"""
import os
import sqlite3
import sys

if sys.version_info < (3, 11):
    raise SystemExit(
        f"The Wandering Age needs Python 3.11 or newer (found {sys.version.split()[0]})."
    )

# src/wandering_age/paths.py -> repo root is two levels up from this file's dir
PKG_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(PKG_DIR))

DB_DIR = os.path.join(ROOT, "db")
MIGRATIONS = os.path.join(DB_DIR, "migrations")
BOOK_DIR = os.path.join(ROOT, "book")
DOCS_DIR = os.path.join(ROOT, "docs")

def _resolve_db() -> str:
    """Database location, in priority order: --db flag, env var, repo default."""
    argv = sys.argv
    if "--db" in argv:
        i = argv.index("--db")
        if i + 1 < len(argv):
            return os.path.abspath(os.path.expanduser(argv[i + 1]))
    env = os.environ.get("WANDERING_AGE_DB")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(DB_DIR, "wandering_age.db")


DEFAULT_DB = os.path.join(DB_DIR, "wandering_age.db")
DB_PATH = _resolve_db()
SQL_DUMP = os.path.join(DB_DIR, "wandering_age.sql")


def dump_path_for(db_path: str) -> str:
    """Where saving `db_path` writes its dump.

    The canonical dump belongs to the canonical database. A session played on an
    isolated `--db` or WANDERING_AGE_DB must never overwrite the repository's
    source of truth, so it saves beside its own database instead.
    """
    if os.path.abspath(db_path) == os.path.abspath(DEFAULT_DB):
        return SQL_DUMP
    return os.path.splitext(db_path)[0] + ".sql"


OMEGA = "\u03a9"


def connect(readonly: bool = False) -> sqlite3.Connection:
    """Open the campaign database with row access by column name."""
    if not os.path.exists(DB_PATH):
        raise SystemExit(
            f"No database at {DB_PATH}.\n"
            f"Build it with:  python3 db/build.py\n"
            f"or restore the canonical dump:  python3 db/build.py --from-dump"
        )
    if readonly:
        uri = "file:" + DB_PATH.replace("\\", "/").replace("?", "%3f").replace("#", "%23")
        con = sqlite3.connect(uri + "?mode=ro", uri=True)
    else:
        con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def dump(path: str = None) -> str:
    """Write the canonical SQL dump. This file is the source of truth in version control."""
    path = path or dump_path_for(DB_PATH)
    con = connect()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("-- The Wandering Age - canonical database dump\n")
        fh.write("-- Rebuild:  python3 db/build.py --from-dump\n")
        for line in con.iterdump():
            fh.write(line + "\n")
    con.close()
    return path
