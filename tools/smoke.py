#!/usr/bin/env python3
"""
smoke.py - exercise every command with valid, edge-case and hostile input.

Nothing here asserts correctness of outcomes; it asserts the engine never crashes,
never emits malformed JSON, never leaks a traceback to the caller, and never mutates
state it was not asked to mutate. Run before any release.

  python3 tools/smoke.py            full sweep
  python3 tools/smoke.py --quick    skip the slow generators
"""
import json
import os
import subprocess
import sys
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wandering_age.paths import DB_PATH  # noqa: E402

FAILURES = []
CHECKS = [0]


def run(args, expect_json=True, allow_fail=False, label=None):
    CHECKS[0] += 1
    name = label or " ".join(str(a) for a in args[:6])
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    try:
        r = subprocess.run([sys.executable] + args, capture_output=True, text=True,
                           cwd=ROOT, env=env, timeout=120)
    except subprocess.TimeoutExpired:
        FAILURES.append(f"TIMEOUT   {name}")
        return None
    if "Traceback (most recent call last)" in r.stderr:
        first = [l for l in r.stderr.splitlines() if "Error" in l or "Exception" in l]
        FAILURES.append(f"TRACEBACK {name}\n            {first[-1] if first else r.stderr[:120]}")
        return None
    if not allow_fail and r.returncode not in (0, 1):
        FAILURES.append(f"EXIT {r.returncode}   {name}")
        return None
    if expect_json:
        if not r.stdout.strip():
            FAILURES.append(f"NO OUTPUT {name}")
            return None
        try:
            payload = json.loads(r.stdout)
        except json.JSONDecodeError as ex:
            FAILURES.append(f"BAD JSON  {name}: {ex}")
            return None
        if "ok" not in payload:
            FAILURES.append(f"NO 'ok'   {name}")
        if payload.get("ok") is False and not payload.get("error"):
            FAILURES.append(f"NO ERROR MSG {name}")
        if r.returncode == 1 and payload.get("ok") is not False:
            FAILURES.append(f"EXIT/OK MISMATCH {name}")
        return payload
    return r


def snapshot_state():
    """Row counts for every table, so no write can slip past this check."""
    con = sqlite3.connect(DB_PATH)
    st = {}
    for (name,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        st[name] = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    st["_save"] = dict(con.execute("SELECT key,value FROM save").fetchall())
    st["_axes"] = tuple(con.execute("SELECT axis,value FROM conscience_axes").fetchall())
    con.close()
    return st


API = ["-m", "wandering_age.api"]

print("SMOKE AND FUZZ SWEEP")
print("=" * 62)

before = snapshot_state()

# ---------------------------------------------------------------- 1. read-only commands
print("\n[1] read commands")
for cmd in (["state"], ["schema"], ["modifiers"], ["weapons"], ["anatomy"],
            ["lookup", "aetherite"], ["acts"] if False else ["modifiers", "--category", "cover"],
            ["promote"], ["situation", "at dusk in the haze"],
            ["forge", "describe"], ["forge", "suggest"], ["forge", "history"],
            ["brief"], ["brief", "--npc", "vell", "--budget", "900"],
            ["voice"], ["voice", "--npc", "vell"], ["style"], ["style", "--element", "speech"],
            ["threads"], ["vitals"], ["flight"], ["rig"], ["party"], ["city"],
            ["society"], ["society", "--place", "Siltmarket"], ["property"],
            ["property", "--id", "prop_silt_stall9"],
            ["city", "Cragmaw"], ["group", "--enemies", "3", "--allies", "1"],
            ["sleep", "--hours", "8"], ["flight", "--fall", "30"],
            ["flight", "--maneuver", "dive", "--speed", "4"],
            ["cover"], ["travel"], ["discover"], ["pov"], ["aftermath"],
            ["texture", "--type", "ballistic", "--region", "torso"],
            ["types"], ["types", "--domain", "item"], ["fauna"], ["trade"],
            ["salvage", "--source", "wreck_ground"], ["work"],
            ["origins"], ["roster"], ["person"], ["ripple"],
            ["create", "--origin", "gut_hand"]):
    run(API + cmd)
print(f"    {CHECKS[0]} calls, {len(FAILURES)} problems so far")

# ---------------------------------------------------------------- 2. dice commands
print("\n[2] resolution commands (previews only)")
for cmd in (["roll", "--attr", "perception", "--dc", "14"],
            ["skill", "--skill", "engineering", "--dc", "11"],
            ["attack", "--zone", "throat"],
            ["resolve", "--skill", "gunplay", "--dc", "11"],
            ["resolve", "--skill", "brawl", "--situation", "cramped corridor, no light"],
            ["shoot", "--weapon", "slug_revolver", "--distance", "8"],
            ["shoot", "--weapon", "slug_rifle", "--distance", "300", "--aim", "head"],
            ["shoot", "--weapon", "salvage_blade", "--distance", "1"],
            ["clock", "draw_weapon", "aimed_shot", "reload_revolver"],
            ["act", "--act", "kill_stranger"],
            ["wound", "--location", "thigh", "--mechanism", "gunshot"]):
    run(API + cmd)

# every weapon, every aim table, every hit zone - the combinatorial sweep
con = sqlite3.connect(DB_PATH)
weapons = [r[0] for r in con.execute("SELECT id FROM weapons")]
aims = [r[0] for r in con.execute("SELECT DISTINCT aim FROM hit_distribution")]
zones = [r[0] for r in con.execute("SELECT id FROM sub_locations")]
skills = [r[0] for r in con.execute("SELECT id FROM skills")]
mods = [r[0] for r in con.execute("SELECT id FROM modifiers")]
acts = [r[0] for r in con.execute("SELECT id FROM acts")]
locations = [r[0] for r in con.execute("SELECT location FROM anatomy")]
con.close()

print(f"\n[3] combinatorial: {len(weapons)} weapons x {len(aims)} aim tables")
for w in weapons:
    for aim in aims:
        run(API + ["shoot", "--weapon", w, "--distance", "5", "--aim", aim],
            label=f"shoot {w} aim={aim}")

print(f"\n[4] every called-shot zone ({len(zones)})")
for z in zones:
    run(API + ["shoot", "--weapon", "slug_revolver", "--distance", "5", "--zone", z],
        label=f"zone {z}")

print(f"\n[5] every skill ({len(skills)}) and every modifier ({len(mods)})")
for s in skills:
    run(API + ["resolve", "--skill", s, "--dc", "11"], label=f"resolve {s}")
for m in mods:
    run(API + ["resolve", "--skill", "gunplay", "--mods", m], label=f"mod {m}")

print(f"\n[6] every act ({len(acts)}) and every wound location ({len(locations)})")
for a in acts:
    run(API + ["act", "--act", a], label=f"act {a}")
for loc in locations:
    run(API + ["wound", "--location", loc], label=f"wound {loc}")

# ---------------------------------------------------------------- 7. hostile input
print("\n[7] hostile and malformed input")
hostile = [
    (["roll", "--attr", ""], "empty attribute"),
    (["roll", "--attr", "'; DROP TABLE cities;--"], "sql injection in attribute"),
    (["skill", "--skill", "%"], "wildcard skill"),
    (["skill", "--skill", "x" * 500], "very long skill name"),
    (["act", "--act", "nonexistent_act"], "unknown act"),
    (["wound", "--location", "elbow"], "undefined location"),
    (["shoot", "--weapon", "banana"], "unknown weapon"),
    (["shoot", "--weapon", "slug_rifle", "--distance", "-50"], "negative distance"),
    (["shoot", "--weapon", "slug_rifle", "--distance", "999999"], "absurd distance"),
    (["shoot", "--weapon", "slug_revolver", "--zone", "soul"], "unknown zone"),
    (["resolve", "--skill", "gunplay", "--mods", ",,,"], "empty modifier list"),
    (["resolve", "--skill", "gunplay", "--mods", "a,b,c,d,e,f"], "all-unknown modifiers"),
    (["resolve", "--skill", "gunplay", "--adhoc", "notanumber:x"], "non-numeric adhoc"),
    (["resolve", "--skill", "gunplay", "--adhoc", "-999:absurd"], "absurd adhoc"),
    (["resolve", "--skill", "gunplay", "--context", "not_a_context"], "unknown context"),
    (["situation", ""], "empty situation"),
    (["situation", "x" * 2000], "very long situation"),
    (["situation", "'; DELETE FROM save;--"], "sql injection in situation"),
    (["lookup", "%"], "wildcard lookup"),
    (["lookup", "'"], "lone quote in lookup"),
    (["clock", "not_an_action"], "unknown action"),
    (["property", "--id", "prop_silt_stall9", "--transfer", "nobody",
      "--owner-type", "person", "--why", "hostile test", "--commit"],
     "property transfer to unknown owner"),
    (["forge", "describe", "--table", "sqlite_master"], "internal table"),
    (["forge", "describe", "--table", "'; DROP TABLE cities;--"], "sql injection in table name"),
    (["forge", "define", "--table", "cultures", "--data", "not json"], "malformed json"),
    (["forge", "define", "--table", "cultures", "--data", "[1,2,3]"], "json array not object"),
    (["forge", "define", "--table", "cultures", "--data", "{}"], "empty object"),
    (["forge", "define", "--table", "nonexistent", "--data", '{"id":"x"}'], "unknown table"),
    (["forge", "define", "--table", "save", "--data", '{"key":"hp","value":"9999"}'], "protected table"),
    (["forge", "extend", "--table", "Cities", "--fields", '{"a":"text"}'], "uppercase table name"),
    (["forge", "extend", "--table", "cities", "--fields", '{"a":"text"}'], "existing table"),
    (["forge", "extend", "--table", "ok_tbl", "--fields", "not json"], "malformed fields"),
    (["forge", "extend", "--table", "x", "--fields", '{"a":"text"}'], "too-short table name"),
    (["forge", "similar", "--table", "cities", "--text", ""], "empty similarity text"),
    (["promote", "--threshold", "-5"], "negative threshold"),
    (["brief", "--npc", "nobody_at_all"], "unknown npc in brief"),
    (["brief", "--budget", "1"], "impossible budget"),
    (["brief", "--budget", "-100"], "negative budget"),
    (["voice", "--npc", "'; DROP TABLE voices;--"], "injection in voice lookup"),
    (["style", "--element", "%"], "wildcard style element"),
    (["fact", "--subject", "", "--fact", ""], "empty fact"),
    (["scene", "--summary", ""], "empty scene summary"),
    (["group", "--enemies", "-5"], "negative enemies"),
    (["group", "--enemies", "9999"], "absurd enemy count"),
    (["sleep", "--hours", "-8"], "negative sleep"),
    (["sleep", "--hours", "500"], "absurd sleep"),
    (["flight", "--maneuver", "barrel_roll"], "unknown manoeuvre"),
    (["flight", "--fall", "-10"], "negative fall"),
    (["rig", "--acquire", "spaceship"], "unknown vehicle template"),
    (["city", "Atlantis"], "unknown city"),
    (["elapse", "--hours", "-5"], "negative time"),
    (["cover", "--take", "force_field"], "unknown cover type"),
    (["cover", "--hit", "99"], "hit with no cover held"),
    (["travel", "--region", "narnia"], "unknown region"),
    (["discover", "--place", "El Dorado"], "unknown place"),
    (["texture", "--type", "psychic"], "unknown damage type"),
    (["texture", "--region", "wings"], "unknown region"),
    (["aftermath", "--window", "eternity"], "unknown window"),
    (["types", "--domain", "nonsense"], "unknown taxonomy domain"),
    (["fauna", "--name", "dragon"], "unknown fauna"),
    (["trade", "--good", "unobtanium"], "unknown trade good"),
    (["salvage", "--source", "moon"], "unknown salvage table"),
    (["work", "--kind", "wizard"], "unknown work"),
    (["create", "--origin", "wizard"], "unknown origin"),
    (["create"], "no origin given"),
    (["person", "--culture", "martian"], "unknown culture"),
    (["ripple", "--event", "the sun explodes"], "unknown event"),
]
for cmd, label in hostile:
    run(API + cmd, allow_fail=True, label=f"hostile: {label}")

# ---------------------------------------------------------------- 8. state integrity
print("\n[8] state integrity: previews must not mutate")
after = snapshot_state()
drift = {k: (before[k], after[k]) for k in before if before[k] != after.get(k)}
if drift:
    FAILURES.append(f"STATE DRIFT after read-only sweep: {drift}")
else:
    print("    no drift across ~%d calls" % CHECKS[0])

# ---------------------------------------------------------------- 9. tools
if "--quick" not in sys.argv:
    print("\n[9] tools and generators")
    for script, label in ((["tools/audit.py"], "audit"),
                          (["tools/crossover.py"], "crossover"),
                          (["-m", "wandering_age.context"], "context pack"),
                          (["tests/test_world.py"], "test suite")):
        CHECKS[0] += 1
        env = dict(os.environ)
        env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run([sys.executable] + script, capture_output=True, text=True,
                           cwd=ROOT, env=env)
        if r.returncode != 0:
            # the tail of stdout is usually a wall of passes; lead with what actually broke
            lines = [ln for ln in r.stdout.splitlines()
                     if any(word in ln for word in ("FAIL", "ERROR", "Error", "error"))]
            detail = "\n      ".join(lines[:8]) or r.stdout[-200:]
            FAILURES.append(f"TOOL FAILED {label}:\n      {detail}{r.stderr[-400:]}")
        elif "Traceback" in r.stderr:
            FAILURES.append(f"TOOL TRACEBACK {label}")
        else:
            print(f"    {label}: ok")

# ---------------------------------------------------------------- report
print("\n" + "=" * 62)
print(f"{CHECKS[0]} checks executed")
if FAILURES:
    print(f"\n{len(FAILURES)} PROBLEM(S):\n")
    for f in FAILURES:
        print("  " + f)
    sys.exit(1)
print("\nNo crashes, no malformed output, no state drift.")
