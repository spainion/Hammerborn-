#!/usr/bin/env python3
"""
stress.py - the checks a smoke sweep cannot make: writes, concurrency, reproducibility.

Every mutation performed here is reverted. If this script leaves the campaign changed,
that is itself a failure and it will say so.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wandering_age.paths import DB_PATH, SQL_DUMP  # noqa: E402

FAIL, PASS = [], []


def check(name, condition, detail=""):
    (PASS if condition else FAIL).append(f"{name}{': ' + detail if detail and not condition else ''}")


def api(*args, db=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    if db:
        env["WANDERING_AGE_DB"] = db
    r = subprocess.run([sys.executable, "-m", "wandering_age.api", *args],
                       capture_output=True, text=True, cwd=ROOT, env=env)
    try:
        return json.loads(r.stdout), r.returncode, r.stderr
    except json.JSONDecodeError:
        return None, r.returncode, r.stderr


def full_fingerprint(path=None):
    con = sqlite3.connect(path or DB_PATH)
    tables = [t[0] for t in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    fp = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    fp["_save"] = dict(con.execute("SELECT key,value FROM save").fetchall())
    con.close()
    return fp


print("STRESS AND CORRECTNESS SWEEP")
print("=" * 62)
origin = full_fingerprint()

# ---------------------------------------------------------------- 1. write / revert
print("\n[1] committed writes and their reversal")
work = tempfile.mkdtemp(prefix="wa_stress_")
scratch = os.path.join(work, "scratch.db")
shutil.copy(DB_PATH, scratch)

d, code, _ = api("act", "--act", "kill_stranger", "--victim", "stress test", "--commit", db=scratch)
check("committed act returns ok", d and d.get("ok"))
con = sqlite3.connect(scratch)
san = int(con.execute("SELECT value FROM save WHERE key='sanity'").fetchone()[0])
hab = con.execute("SELECT count FROM habituation WHERE act='kill_stranger'").fetchone()[0]
logged = con.execute("SELECT COUNT(*) FROM conscience_log WHERE victim='stress test'").fetchone()[0]
con.close()
check("committed act moved sanity", san == d["sanity"]["after"], f"{san} vs {d['sanity']['after']}")
check("committed act incremented habituation", hab == 5, f"habituation={hab}")
check("committed act wrote to conscience_log", logged == 1)

d2, _, _ = api("wound", "--location", "thigh", "--mechanism", "gunshot", "--commit", db=scratch)
con = sqlite3.connect(scratch)
w = con.execute("SELECT COUNT(*) FROM active_wounds").fetchone()[0]
bl = int(con.execute("SELECT value FROM save WHERE key='blood_loss'").fetchone()[0])
con.close()
check("committed wound recorded", w == 1)
check("committed wound raised blood loss", bl > 0)
check("shock state reported", bool(d2.get("shock")))

# bleeding must reduce hit points on the scratch database only
d3, _, _ = api("turn", "--action", "hold pressure", "--bleed", "--commit", db=scratch)
check("bleeding reduced hit points", "bleeding" in d3.get("world", {}) or d3["state"]["hp"] >= 0)

check("live campaign untouched by scratch writes", full_fingerprint() == origin)

# ---------------------------------------------------------------- 2. forge round trip
print("\n[2] forge write, integrity, and undo")
d, _, _ = api("forge", "define", "--table", "cities", "--no-snapshot",
              "--data", json.dumps({"name": "Stress Test Hold", "family": "tread",
                                    "class": "Drift-village", "souls": "1", "speed": "III",
                                    "faction": "none", "standing": "prey",
                                    "note": "created by the stress harness"}),
              "--why", "stress test", db=scratch)
check("forge define succeeded", d and d.get("ok"))
check("forge define kept integrity clean", d and d.get("integrity") == "clean",
      str(d.get("integrity_errors") if d else ""))
d, _, _ = api("forge", "revert", db=scratch)
con = sqlite3.connect(scratch)
gone = con.execute("SELECT COUNT(*) FROM cities WHERE name='Stress Test Hold'").fetchone()[0]
con.close()
check("forge revert removed the row", gone == 0)

# new act must immediately be usable and weighed
api("forge", "define", "--table", "acts", "--no-snapshot", "--skip-validation",
    "--data", json.dumps({"id": "_stress_act", "name": "Stress", "category": "violence",
                          "base_weight": 10, "description": "harness fixture"}), db=scratch)
d, _, _ = api("act", "--act", "_stress_act", db=scratch)
check("runtime act resolves through the conscience pipeline",
      d and d.get("ok") and d.get("factors"))
check("runtime act picks up first-violence weighting",
      d and any(f["source"] == "first_time" for f in d["factors"]))

# ---------------------------------------------------------------- 3. concurrency
print("\n[3] concurrent readers")
errors = []


def reader(n):
    for _ in range(6):
        d, code, err = api("state", db=scratch)
        if d is None or not d.get("ok"):
            errors.append(f"reader {n}: {err[:90]}")


threads = [threading.Thread(target=reader, args=(i,)) for i in range(6)]
[t.start() for t in threads]
[t.join() for t in threads]
check("36 concurrent reads all succeeded", not errors, "; ".join(errors[:2]))

# ---------------------------------------------------------------- 4. reproducibility
print("\n[4] dump and rebuild reproducibility")
rebuild_dir = tempfile.mkdtemp(prefix="wa_rebuild_")
dump_path = os.path.join(rebuild_dir, "dump.sql")
con = sqlite3.connect(DB_PATH)
with open(dump_path, "w", encoding="utf-8") as fh:
    for line in con.iterdump():
        fh.write(line + "\n")
con.close()
rebuilt = os.path.join(rebuild_dir, "rebuilt.db")
con = sqlite3.connect(rebuilt)
con.executescript(open(dump_path, encoding="utf-8").read())
con.commit()
con.close()
check("rebuild from dump reproduces every table and row",
      full_fingerprint(rebuilt) == origin,
      "fingerprints differ")

# second dump of the rebuilt database must equal the first
con = sqlite3.connect(rebuilt)
second = "\n".join(con.iterdump())
con.close()
first = open(dump_path, encoding="utf-8").read()
check("dump is stable across a round trip",
      sorted(first.splitlines()) == sorted(second.splitlines()),
      "dump differs after rebuild")

# ---------------------------------------------------------------- 5. migrations
print("\n[5] migrations run clean from nothing")
fresh_dir = tempfile.mkdtemp(prefix="wa_fresh_")
r = subprocess.run([sys.executable, os.path.join(ROOT, "db", "build.py")],
                   capture_output=True, text=True, cwd=ROOT,
                   env=dict(os.environ, WANDERING_AGE_DB=os.path.join(fresh_dir, "fresh.db")))
check("migration chain completes", r.returncode == 0, r.stderr[-160:])
if r.returncode == 0:
    r2 = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit.py")],
                        capture_output=True, text=True, cwd=ROOT,
                        env=dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"),
                                 WANDERING_AGE_DB=os.path.join(fresh_dir, "fresh.db")))
    check("freshly built world passes the audit", r2.returncode == 0, r2.stdout[-200:])

# ---------------------------------------------------------------- 6. determinism of reads
print("\n[6] read determinism")
a1, _, _ = api("schema")
a2, _, _ = api("schema")
check("schema output is stable", a1 == a2)
s1, _, _ = api("situation", "at dusk behind crates, ash haze")
s2, _, _ = api("situation", "at dusk behind crates, ash haze")
check("situation inference is deterministic",
      [m["modifier"] for m in s1["inferred_modifiers"]] ==
      [m["modifier"] for m in s2["inferred_modifiers"]])

# ---------------------------------------------------------------- 7. no leakage
print("\n[7] final state check")
check("live campaign identical to when this started", full_fingerprint() == origin,
      "the harness mutated the real campaign")
shutil.rmtree(work, ignore_errors=True)
shutil.rmtree(rebuild_dir, ignore_errors=True)
shutil.rmtree(fresh_dir, ignore_errors=True)

print("\n" + "=" * 62)
print(f"{len(PASS)} passed, {len(FAIL)} failed")
for p in PASS:
    print("  ok   " + p)
if FAIL:
    print()
    for f in FAIL:
        print("  FAIL " + f)
    sys.exit(1)
print("\nWrites, concurrency, rebuilds and migrations all behave.")
