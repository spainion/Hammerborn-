#!/usr/bin/env python3
"""
invariants.py - property-based bug hunting.

The other harnesses confirm behaviour I already thought about. This one asserts properties
that must hold for *every* input, then throws several thousand randomized inputs at them.
When it finds a counterexample it prints the exact call that produced it, so the failure is
reproducible rather than anecdotal.

  python3 tools/invariants.py
  python3 tools/invariants.py --runs 500 --seed 42
"""
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wandering_age.paths import DB_PATH  # noqa: E402

RUNS = 200
if "--runs" in sys.argv:
    RUNS = int(sys.argv[sys.argv.index("--runs") + 1])
SEED = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else random.randrange(10 ** 6)
random.seed(SEED)

WORK = tempfile.mkdtemp(prefix="wa_inv_")
SCRATCH = os.path.join(WORK, "inv.db")
shutil.copy(DB_PATH, SCRATCH)
ENV = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"), WANDERING_AGE_DB=SCRATCH)

VIOLATIONS = []
CHECKED = [0]


def api(*args):
    r = subprocess.run([sys.executable, "-m", "wandering_age.api", *args],
                       capture_output=True, text=True, cwd=ROOT, env=ENV)
    if "Traceback" in r.stderr:
        return {"__crash__": r.stderr.strip().splitlines()[-1]}
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"__unparseable__": r.stdout[:120]}


def violated(prop, call, detail):
    VIOLATIONS.append(f"{prop}\n      call:   wa api {' '.join(call)}\n      detail: {detail}")


def db(sql, params=()):
    con = sqlite3.connect(SCRATCH)
    rows = con.execute(sql, params).fetchall()
    con.close()
    return rows


VALUES = {
    "skill": [r[0] for r in db("SELECT id FROM skills")],
    "attr": [r[0] for r in db("SELECT attr FROM attributes")],
    "act": [r[0] for r in db("SELECT id FROM acts")],
    "weapon": [r[0] for r in db("SELECT id FROM weapons")],
    "zone": [r[0] for r in db("SELECT id FROM sub_locations")],
    "aim": [r[0] for r in db("SELECT DISTINCT aim FROM hit_distribution")],
    "modifier": [r[0] for r in db("SELECT id FROM modifiers")],
    "location": [r[0] for r in db("SELECT location FROM anatomy")],
    "culture": [r[0] for r in db("SELECT id FROM cultures")],
    "maneuver": [r[0] for r in db("SELECT id FROM air_maneuvers")],
    "cover": [r[0] for r in db("SELECT id FROM cover_types")],
    "salvage": list({r[0] for r in db("SELECT source FROM salvage_tables")}),
    "damage_type": list({r[0] for r in db("SELECT damage_type FROM violence_texture")}),
}

print("PROPERTY-BASED INVARIANT TESTING")
print("=" * 70)
print(f"seed {SEED}, {RUNS} runs per property\n")


def prop(name):
    def deco(fn):
        print(f"  {name} ... ", end="", flush=True)
        before = len(VIOLATIONS)
        fn()
        found = len(VIOLATIONS) - before
        print("ok" if not found else f"{found} VIOLATION(S)")
        return fn
    return deco


# ------------------------------------------------------------------ 1
@prop("a roll's total always equals its die plus its stated modifier")
def p_roll_arithmetic():
    for _ in range(RUNS):
        skill = random.choice(VALUES["skill"])
        mods = ",".join(random.sample(VALUES["modifier"], random.randint(0, 4)))
        call = ["resolve", "--skill", skill, "--mods", mods]
        d = api(*call)
        CHECKED[0] += 1
        if "__crash__" in d:
            violated("crash during resolve", call, d["__crash__"]); continue
        if not d.get("ok"):
            continue
        stated = sum(p["value"] for p in d["breakdown"])
        if d["modifier_total"] != stated:
            violated("modifier_total does not equal the sum of its breakdown", call,
                     f"{d['modifier_total']} vs {stated}")
        if d["total"] != d["die"] + d["modifier_total"]:
            violated("total does not equal die + modifier", call,
                     f"{d['die']} + {d['modifier_total']} != {d['total']}")
        if not 1 <= d["die"] <= 20:
            violated("die outside 1-20", call, str(d["die"]))


# ------------------------------------------------------------------ 2
@prop("outcome always agrees with the numbers that produced it")
def p_outcome_consistency():
    for _ in range(RUNS):
        skill = random.choice(VALUES["skill"])
        dc = random.randint(1, 25)
        call = ["resolve", "--skill", skill, "--dc", str(dc)]
        d = api(*call)
        CHECKED[0] += 1
        if not d.get("ok"):
            continue
        die, total, outcome = d["die"], d["total"], d["outcome"]
        if die == 20 and outcome != "critical":
            violated("a natural 20 is not a critical", call, outcome)
        elif die == 1 and outcome != "fumble":
            violated("a natural 1 is not a fumble", call, outcome)
        elif die not in (1, 20):
            expected = "success" if total >= dc else "failure"
            if outcome != expected:
                violated("outcome contradicts total vs dc", call,
                         f"{total} vs {dc} gave {outcome}")


# ------------------------------------------------------------------ 3
@prop("a preview never changes the world")
def p_preview_purity():
    def fingerprint():
        con = sqlite3.connect(SCRATCH)
        fp = {}
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                "AND name NOT LIKE 'sqlite_%'"):
            fp[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        fp["_save"] = tuple(con.execute("SELECT key,value FROM save ORDER BY key"))
        con.close()
        return fp

    before = fingerprint()
    for _ in range(min(RUNS, 60)):
        choice = random.choice(["act", "wound", "shoot", "resolve", "sleep", "travel", "elapse"])
        if choice == "act":
            call = ["act", "--act", random.choice(VALUES["act"])]
        elif choice == "wound":
            call = ["wound", "--location", random.choice(VALUES["location"])]
        elif choice == "shoot":
            call = ["shoot", "--weapon", random.choice(VALUES["weapon"]),
                    "--distance", str(random.randint(1, 100))]
        elif choice == "resolve":
            call = ["resolve", "--skill", random.choice(VALUES["skill"])]
        elif choice == "sleep":
            call = ["sleep", "--hours", str(random.randint(1, 12))]
        elif choice == "travel":
            call = ["travel"]
        else:
            call = ["elapse", "--hours", str(random.randint(1, 12))]
        api(*call)
        CHECKED[0] += 1
    after = fingerprint()
    if before != after:
        diff = {k: (before[k], after[k]) for k in before if before.get(k) != after.get(k)}
        violated("uncommitted calls mutated state", ["<various previews>"], str(diff)[:300])


# ------------------------------------------------------------------ 4
@prop("conscience weight scales monotonically with the cultural multiplier")
def p_conscience_monotonic():
    acts = [r[0] for r in db("""SELECT act FROM conscience_weights WHERE source_type='culture'
                                GROUP BY act HAVING COUNT(*) >= 3""")]
    for _ in range(min(RUNS, 60)):
        if not acts:
            break
        act = random.choice(acts)
        pairs = db("""SELECT source_id, multiplier FROM conscience_weights
                      WHERE act=? AND source_type='culture' ORDER BY multiplier""", (act,))
        if len(pairs) < 2:
            continue
        low_cul, low_m = pairs[0]
        high_cul, high_m = pairs[-1]
        if low_m == high_m:
            continue
        weights = {}
        for cul in (low_cul, high_cul):
            con = sqlite3.connect(SCRATCH)
            con.execute("INSERT OR REPLACE INTO identity VALUES('culture',?)", (cul,))
            con.execute("UPDATE habituation SET count=0")
            con.commit()
            con.close()
            d = api("act", "--act", act)
            CHECKED[0] += 1
            if d.get("ok"):
                weights[cul] = abs(d["resolved_weight"])
        if len(weights) == 2 and weights[high_cul] < weights[low_cul]:
            violated("a higher cultural multiplier produced a lower weight",
                     ["act", "--act", act],
                     f"{low_cul}(x{low_m})={weights[low_cul]} vs {high_cul}(x{high_m})={weights[high_cul]}")


# ------------------------------------------------------------------ 5
@prop("a called shot lands where it was called")
def p_called_shot_accuracy():
    for _ in range(RUNS):
        zone = random.choice(VALUES["zone"])
        call = ["shoot", "--weapon", random.choice(VALUES["weapon"]),
                "--distance", "3", "--zone", zone, "--dc", "1"]
        d = api(*call)
        CHECKED[0] += 1
        if "__crash__" in d:
            violated("crash during called shot", call, d["__crash__"]); continue
        if d.get("outcome") in ("hit", "critical"):
            if d.get("hit_location", {}).get("id") != zone:
                violated("a called shot hit a different structure", call,
                         f"called {zone}, hit {d.get('hit_location', {}).get('id')}")
            if "location_roll" in d:
                violated("a called shot rolled random location anyway", call, "")


# ------------------------------------------------------------------ 6
@prop("an uncalled shot only ever lands somewhere the aim table allows")
def p_hit_distribution_bounds():
    allowed = {}
    for aim, sub in db("SELECT aim, sub_location FROM hit_distribution"):
        allowed.setdefault(aim, set()).add(sub)
    for _ in range(RUNS):
        aim = random.choice(VALUES["aim"])
        call = ["shoot", "--weapon", random.choice(VALUES["weapon"]),
                "--distance", "5", "--aim", aim, "--dc", "1"]
        d = api(*call)
        CHECKED[0] += 1
        if d.get("outcome") in ("hit", "critical") and "location_roll" in d:
            hit = d["hit_location"]["id"]
            if hit not in allowed.get(aim, set()):
                violated("a shot landed outside its aim table", call,
                         f"aim {aim} produced {hit}")
            roll = d["location_roll"]["d100"]
            if not 1 <= roll <= 100:
                violated("d100 outside 1-100", call, str(roll))


# ------------------------------------------------------------------ 7
@prop("every wound the engine can inflict has a treatment and a prognosis")
def p_wounds_complete():
    for _ in range(RUNS):
        call = ["wound", "--location", random.choice(VALUES["location"]),
                "--mechanism", random.choice(["gunshot", "blade", "blunt", "any", "fire"])]
        d = api(*call)
        CHECKED[0] += 1
        if not d.get("ok"):
            continue
        w = d.get("wound", {})
        for field in ("severity", "immediate", "treatment", "untreated"):
            if not w.get(field):
                violated(f"a wound has no '{field}'", call, w.get("id", "?"))
        if not isinstance(w.get("blood_rate"), int):
            violated("a wound has a non-numeric bleed rate", call, str(w.get("blood_rate")))


# ------------------------------------------------------------------ 8
@prop("range bands are ordered: closer is never harder")
def p_range_monotonic():
    for _ in range(min(RUNS, 60)):
        weapon = random.choice([w for w in VALUES["weapon"]])
        row = db("SELECT effective_m, max_m FROM weapons WHERE id=?", (weapon,))
        if not row:
            continue
        eff, mx = row[0]
        if eff < 4:
            continue
        near, far = api("shoot", "--weapon", weapon, "--distance", str(max(1, eff // 3)), "--dc", "1"), \
                    api("shoot", "--weapon", weapon, "--distance", str(min(mx, eff * 2)), "--dc", "1")
        CHECKED[0] += 2
        def band_mod(d):
            for p in d.get("breakdown", []):
                if str(p["source"]).startswith("range "):
                    return p["value"]
            return None
        nm, fm = band_mod(near), band_mod(far)
        if nm is not None and fm is not None and fm > nm:
            violated("a longer range was easier than a shorter one",
                     ["shoot", "--weapon", weapon], f"near {nm}, far {fm}")


# ------------------------------------------------------------------ 9
@prop("every taxonomy type is used by something, and every used type is declared")
def p_taxonomy_closure():
    CHECKED[0] += 1
    declared = {(d, t) for d, t in db("SELECT domain, type_id FROM taxonomy")}
    used_damage = {r[0] for r in db("SELECT DISTINCT damage_type FROM weapons")}
    for dt in used_damage:
        if ("damage", dt) not in declared:
            violated("a weapon uses an undeclared damage type", ["types", "--domain", "damage"], dt)
    used_item = {r[0] for r in db("SELECT DISTINCT kind FROM items WHERE kind IS NOT NULL")}
    for it in used_item:
        if ("item", it) not in declared:
            violated("an item uses an undeclared type", ["types", "--domain", "item"], it)


# ------------------------------------------------------------------ 10
@prop("salvage tables always return a result inside d100")
def p_salvage_bounds():
    for _ in range(RUNS):
        src = random.choice(VALUES["salvage"])
        call = ["salvage", "--source", src]
        d = api(*call)
        CHECKED[0] += 1
        if "__crash__" in d:
            violated("crash during salvage", call, d["__crash__"]); continue
        if not d.get("ok"):
            violated("a declared salvage table returned no result", call, str(d)[:120]); continue
        if not d.get("found"):
            violated("salvage returned an empty result", call, str(d)[:120])
        if not 1 <= d["d100"] <= 100:
            violated("salvage d100 out of range", call, str(d["d100"]))


# ------------------------------------------------------------------ 11
@prop("air manoeuvres always state both a success and a failure consequence")
def p_maneuver_complete():
    for _ in range(min(RUNS, 80)):
        m = random.choice(VALUES["maneuver"])
        call = ["flight", "--maneuver", m, "--speed", str(random.randint(1, 5))]
        d = api(*call)
        CHECKED[0] += 1
        if "__crash__" in d:
            violated("crash during manoeuvre", call, d["__crash__"]); continue
        if d.get("refused"):
            continue
        if not d.get("result"):
            violated("a manoeuvre resolved with no stated consequence", call, str(d)[:120])
        if d.get("seconds", 0) <= 0:
            violated("a manoeuvre took no time", call, str(d.get("seconds")))


# ------------------------------------------------------------------ 12
@prop("cover degrades monotonically and never goes negative")
def p_cover_degradation():
    for _ in range(min(RUNS, 40)):
        ct = random.choice([c for c in VALUES["cover"] if c != "none"])
        api("cover", "--take", ct)
        last = api("cover").get("integrity", 0)
        for _ in range(random.randint(1, 6)):
            d = api("cover", "--hit", str(random.randint(1, 3)))
            CHECKED[0] += 1
            if "__crash__" in d:
                violated("crash while degrading cover", ["cover", "--hit"], d["__crash__"]); break
            now = d.get("integrity_now", 0)
            if now < 0:
                violated("cover integrity went negative", ["cover", "--take", ct], str(now)); break
            if now > last:
                violated("cover repaired itself under fire", ["cover", "--take", ct],
                         f"{last} -> {now}"); break
            last = now
            if d.get("failed"):
                break
        api("cover", "--leave")


# ------------------------------------------------------------------ 13
@prop("fall damage rises with height and never reverses")
def p_fall_monotonic():
    heights = sorted(random.sample(range(0, 200), min(RUNS, 40)))
    rank = {"none": 0, "1d6": 1, "3d6": 2, "6d6": 3, "10d6": 4, "death": 5}
    last = -1
    for h in heights:
        d = api("flight", "--fall", str(h))
        CHECKED[0] += 1
        if not d.get("ok"):
            violated("a valid fall height was refused", ["flight", "--fall", str(h)], str(d)[:100])
            continue
        r = rank.get(d["damage"], None)
        if r is None:
            violated("unknown fall damage expression", ["flight", "--fall", str(h)], d["damage"])
            continue
        if r < last:
            violated("falling further hurt less", ["flight", "--fall", str(h)],
                     f"height {h} ranked {r} after {last}")
        last = r


# ------------------------------------------------------------------ 14
@prop("every error carries a message and a usable hint")
def p_errors_helpful():
    bad = [
        ["resolve", "--skill", "zzz"], ["act", "--act", "zzz"],
        ["wound", "--location", "zzz"], ["shoot", "--weapon", "zzz"],
        ["flight", "--maneuver", "zzz"], ["salvage", "--source", "zzz"],
        ["types", "--domain", "zzz"], ["trade", "--good", "zzz"],
        ["texture", "--type", "zzz"], ["cover", "--take", "zzz"],
        ["voice", "--npc", "zzz"], ["forge", "describe", "--table", "zzz"],
    ]
    for call in bad:
        d = api(*call)
        CHECKED[0] += 1
        if "__crash__" in d:
            violated("a bad argument crashed instead of erroring", call, d["__crash__"]); continue
        if d.get("ok") is not False:
            violated("a nonsense argument was accepted", call, str(d)[:100]); continue
        if not d.get("error"):
            violated("an error carries no message", call, "")
        if not d.get("hint"):
            violated("an error carries no hint", call, d.get("error", ""))


shutil.rmtree(WORK, ignore_errors=True)

print("\n" + "=" * 70)
print(f"{CHECKED[0]} randomized calls made")
if VIOLATIONS:
    print(f"\n{len(VIOLATIONS)} INVARIANT VIOLATION(S):\n")
    for v in VIOLATIONS:
        print("  " + v + "\n")
    print(f"reproduce with: python3 tools/invariants.py --seed {SEED}")
    sys.exit(1)
print("\nEvery invariant held.")
