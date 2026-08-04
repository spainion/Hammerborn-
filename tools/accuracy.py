#!/usr/bin/env python3
"""
accuracy.py - does the engine's arithmetic agree with the engine's own claims?

`audit.py` checks that rows point at rows. `scan.py` checks the prose. Neither can
catch a roll whose breakdown does not sum to its own total, a wound that does not
belong to the structure that was struck, damage outside the dice that were rolled,
or a conscience weight that is not the product of the factors printed beside it.

Everything here is a self-consistency check: the engine is compared against what it
said one line earlier, never against a number written into this file. A failure here
means a game master reading the response would be told something untrue.

  python3 wa accuracy            run every check
  python3 wa accuracy --runs 40  more samples per randomized check
"""
import json
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wandering_age.paths import DB_PATH  # noqa: E402

RUNS = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 25
FAIL, PASSED = [], []
WORK = tempfile.mkdtemp(prefix="wa_accuracy_")


def check(label, ok, detail=""):
    (PASSED if ok else FAIL).append(f"{label}" + ("" if ok else f": {detail}"))
    return ok


def fresh(name):
    db = os.path.join(WORK, f"{name}.db")
    shutil.copy(DB_PATH, db)
    return db


def api(db, *args):
    env = dict(os.environ, WANDERING_AGE_DB=db,
               PYTHONPATH=os.path.join(ROOT, "src") + os.pathsep + os.environ.get("PYTHONPATH", ""))
    r = subprocess.run([sys.executable, "-m", "wandering_age.api", *[str(a) for a in args]],
                       capture_output=True, text=True, cwd=ROOT, env=env)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"ok": False, "error": f"non-JSON: {r.stdout[:120]!r}"}


def save_of(db, key):
    con = sqlite3.connect(db)
    try:
        row = con.execute("SELECT value FROM save WHERE key=?", (key,)).fetchone()
        return row[0] if row else None
    finally:
        con.close()


print("ACCURACY - the engine against its own claims")
print("=" * 62)

# ---------------------------------------------------------------- 1. roll arithmetic
print("\n[1] every roll's breakdown sums to the total it reports")
db = fresh("rolls")
for _ in range(RUNS):
    for call in (("resolve", "--skill", "engineering", "--dc", "11"),
                 ("shoot", "--weapon", "slug_revolver", "--distance", "8"),
                 ("skill", "--skill", "gunplay", "--dc", "11"),
                 ("attack", "--zone", "throat", "--skill", "gunplay"),
                 ("roll", "--attr", "perception", "--dc", "11")):
        d = api(db, *call)
        if not d.get("ok"):
            check(f"{call[0]} resolved", False, d.get("error", ""))
            continue
        # every rolling command answers to the same two keys, so a game master never has
        # to know which subset of which list this particular command decided to sum
        check(f"{call[0]}: reports modifier_total and breakdown",
              "modifier_total" in d and "breakdown" in d, str(sorted(d))[:160])
        summed = sum(p["value"] for p in d.get("breakdown", []))
        check(f"{call[0]}: breakdown sums to modifier_total",
              summed == d.get("modifier_total"),
              f"parts={summed} but modifier_total={d.get('modifier_total')} :: {d.get('breakdown')}")
        check(f"{call[0]}: total = die + modifier_total",
              d["total"] == d["die"] + d.get("modifier_total", 0),
              f"{d['die']} + {d.get('modifier_total')} != {d['total']}")
        if d.get("dc") is not None and d.get("outcome") in ("success", "failure"):
            expected = "success" if d["total"] >= d["dc"] else "failure"
            check(f"{call[0]}: outcome matches total against dc", d["outcome"] == expected,
                  f"total {d['total']} vs dc {d['dc']} gave {d['outcome']}")

# ---------------------------------------------------------------- 2. anatomy
print("\n[2] the wound belongs to the structure that was actually struck")
db = fresh("anatomy")
con = sqlite3.connect(db)
con.row_factory = sqlite3.Row
subs = {r["id"]: dict(r) for r in con.execute("SELECT * FROM sub_locations")}
wounds = {r["id"]: dict(r) for r in con.execute("SELECT * FROM wounds")}
weapons = {r["id"]: dict(r) for r in con.execute("SELECT * FROM weapons")}
for aim in [r[0] for r in con.execute("SELECT DISTINCT aim FROM hit_distribution")]:
    covered = set()
    for lo, hi in con.execute("SELECT lo,hi FROM hit_distribution WHERE aim=?", (aim,)):
        covered |= set(range(lo, hi + 1))
    check(f"aim '{aim}' covers d100 exactly once",
          covered == set(range(1, 101)),
          f"missing {sorted(set(range(1, 101)) - covered)[:6]}")

# every structure a shot can land on must offer a wound for every mechanism a weapon
# in this world can deliver, or the engine has to answer a gunshot with a knife wound
DAMAGE_MECHANISM = {"ballistic": "gunshot", "blunt": "blunt", "cutting": "blade",
                    "cleaving": "blade", "impaling": "blade", "hooking": "blade",
                    "energy": "fire/aether"}
armed_with = {DAMAGE_MECHANISM.get((w["damage_type"] or "").lower())
              for w in weapons.values()} - {None}
struck_anywhere = {r[0] for r in sqlite3.connect(db).execute(
    "SELECT DISTINCT sub_location FROM hit_distribution")}
for sub_id in sorted(struck_anywhere):
    hinted = [h.strip() for h in (subs[sub_id]["wound_hint"] or "").split("/") if h.strip()]
    check(f"every hint of '{sub_id}' names a wound that exists",
          all(h in wounds for h in hinted),
          f"{[h for h in hinted if h not in wounds]}")
    offered = {wounds[h]["mechanism"] for h in hinted if h in wounds}
    # fire/aether is one weapon and one wound row in the whole world; the mechanisms the
    # wound library actually models must be reachable at every structure a shot can find
    modelled = armed_with & {"gunshot", "blade", "blunt"}
    missing = sorted(m for m in modelled if m not in offered and "any" not in offered)
    check(f"'{sub_id}' offers a wound for every mechanism the library models",
          not missing, f"nothing for {missing}; hints {hinted}")
con.close()

for weapon_id, weapon in weapons.items():
    for _ in range(max(4, RUNS // 4)):
        d = api(db, "shoot", "--weapon", weapon_id, "--distance", 1)
        if d.get("outcome") != "hit" or not d.get("wound"):
            continue
        struck, wound = d["hit_location"], d["wound"]
        hinted = [h.strip() for h in (subs[struck["id"]]["wound_hint"] or "").split("/") if h.strip()]
        check("the wound is one the struck structure offers",
              wound["id"] in hinted,
              f"{weapon_id} -> {struck['id']} gave {wound['id']}, hints {hinted}")
        # a slug-rifle must not produce a wound the tables say only a blade or a club
        # can inflict; the struck structure has to offer one this weapon could cause
        want = DAMAGE_MECHANISM.get((weapon["damage_type"] or "").lower())
        cause = d.get("cause") or {}
        check("the response names what the weapon delivered",
              cause.get("weapon_delivers") == want, f"{weapon_id}: {cause}")
        check("the response admits when the wound row's mechanism is not the cause",
              cause.get("exact") == (wound["mechanism"] in (want, "any")), str(cause))
        if want in ("gunshot", "blade", "blunt"):
            check("a modelled mechanism finds a wound that matches it",
                  cause.get("exact"),
                  f"{weapon_id} ({weapon['damage_type']}) at {struck['id']} gave "
                  f"{wound['id']} (mechanism {wound['mechanism']}); hints {hinted}")
        # the damage block carries its own working: the individual dice, the flat term
        # (which already absorbs +STR), and the maximum those dice could reach
        dmg = d["damage_roll"]
        count, sides = (int(x) for x in re.search(r"(\d+)d(\d+)", dmg["expression"]).groups())
        check("the dice rolled are the dice the expression names",
              len(dmg["rolls"]) == count and all(1 <= r <= sides for r in dmg["rolls"]),
              f"{dmg['expression']} -> rolls {dmg['rolls']}")
        check("the maximum is those dice at their highest plus the flat term",
              dmg["maximum"] == count * sides + dmg.get("fixed", 0),
              f"{dmg['expression']} fixed={dmg.get('fixed')} maximum={dmg['maximum']}")
        if dmg.get("critical"):
            check("a critical deals the weapon's maximum, not a fresh roll",
                  dmg["raw"] >= dmg["maximum"], str(dmg))
        else:
            check("damage is the dice plus the flat term, floored at zero",
                  dmg["raw"] == max(0, sum(dmg["rolls"]) + dmg.get("fixed", 0)), str(dmg))

# ---------------------------------------------------------------- 3. conscience
print("\n[3] a resolved act is the product of the factors printed beside it")
db = fresh("conscience")
acts = [r[0] for r in sqlite3.connect(db).execute("SELECT id FROM acts")]
for act_id in acts:
    d = api(db, "act", "--act", act_id, "--victim", "someone")
    if not d.get("ok"):
        check(f"act {act_id} resolves", False, d.get("error", ""))
        continue
    product = 1.0
    for f in d["factors"]:
        product *= f["multiplier"]
    check(f"{act_id}: multiplier is the product of its factors",
          abs(product - d["multiplier"]) < 0.01,
          f"factors give {product:.3f}, reported {d['multiplier']}")
    check(f"{act_id}: resolved weight is base x multiplier",
          d["resolved_weight"] == round(d["base_weight"] * d["multiplier"]),
          f"{d['base_weight']} x {d['multiplier']} != {d['resolved_weight']}")
    for move in d["axis_movements"]:
        check(f"{act_id}: axis stays inside 0..100",
              0 <= move["after"] <= 100, str(move))
        check(f"{act_id}: axis delta matches before and after",
              move["after"] == max(0, min(100, move["before"] + move["delta"])), str(move))
    san = d["sanity"]
    check(f"{act_id}: sanity after is before plus delta, clamped",
          san["after"] == max(0, min(100, san["before"] + san["delta"])), str(san))

# ---------------------------------------------------------------- 4. time and the body
print("\n[4] elapse charges exactly what it says it charged")
for trial in range(6):
    db = fresh(f"time{trial}")
    api(db, "wound", "--location", "thigh", "--mechanism", "gunshot", "--commit")
    before = int(save_of(db, "hp"))
    d = api(db, "elapse", "--hours", random.choice([4, 6, 12, 24]), "--commit")
    if not d.get("ok") or d.get("dead"):
        continue
    billed = sum(e["hp_lost"] for e in d["events"] if "hp_lost" in e)
    after = int(save_of(db, "hp"))
    check("hit points lost equal the sum of the charges reported",
          after == max(0, before - billed),
          f"{before} - {billed} != {after} :: {[e for e in d['events'] if 'hp_lost' in e]}")

print("\n[5] a committed wound costs what its own damage block states")
for trial in range(6):
    db = fresh(f"wound{trial}")
    before = int(save_of(db, "hp"))
    d = api(db, "wound", "--location", random.choice(["thigh", "chest", "upper_arm", "shin"]),
            "--mechanism", "gunshot", "--commit")
    if not d.get("ok"):
        continue
    after = int(save_of(db, "hp"))
    hp_block = d.get("hp") or {}
    check("the wound's reported before/after matches the save",
          hp_block.get("after") == after and hp_block.get("before") == before,
          f"reported {hp_block}, actual {before}->{after}")
    check("damage applied equals damage reported",
          hp_block.get("after") == max(0, hp_block.get("before", 0) - hp_block.get("damage", 0)),
          str(hp_block))

# ---------------------------------------------------------------- 6. survival curve
print("\n[6] the survival penalty is the worst single track, never their sum")
db = fresh("survival")
for _ in range(12):
    api(db, "elapse", "--hours", 12, "--commit")
    v = api(db, "vitals")
    if not v.get("ok"):
        break
    listed = [p["value"] for p in v["penalties"]]
    if not listed:
        continue
    check("worst_single_penalty is the minimum of the listed penalties",
          v["worst_single_penalty"] == min(listed), f"{listed} -> {v['worst_single_penalty']}")
    check("applied_to_rolls equals worst_single_penalty",
          v.get("applied_to_rolls") == v["worst_single_penalty"], str(v)[:120])

# ---------------------------------------------------------------- 7. progression
print("\n[7] experience and rank move by the engine's own thresholds")
db = fresh("progression")
con = sqlite3.connect(db)
con.execute("DELETE FROM active_conditions")
con.execute("UPDATE save SET value='400' WHERE key='hp'")
con.commit()
con.close()
seen = []
for _ in range(RUNS):
    d = api(db, "turn", "--action", "I work the line", "--skill", "engineering",
            "--dc", "11", "--commit")
    if not d.get("ok"):
        break
    con = sqlite3.connect(db)
    row = con.execute("SELECT attempts,successes,failures,xp FROM skill_experience "
                      "WHERE skill='engineering'").fetchone()
    con.close()
    seen.append(row)
if seen:
    check("attempts increase by exactly one per committed turn",
          all(b[0] - a[0] == 1 for a, b in zip(seen, seen[1:])),
          str([r[0] for r in seen]))
    check("successes plus failures never exceed attempts",
          all(r[1] + r[2] <= r[0] for r in seen), str(seen[-1]))
    check("experience never decreases", all(b[3] >= a[3] for a, b in zip(seen, seen[1:])),
          str([r[3] for r in seen]))

# ---------------------------------------------------------------- 8. range and cover
print("\n[8] range bands and cover integrity follow their own tables")
db = fresh("bands")
con = sqlite3.connect(db)
con.row_factory = sqlite3.Row
weapon = con.execute("SELECT * FROM weapons WHERE id='slug_rifle'").fetchone()
bands = [dict(r) for r in con.execute("SELECT * FROM range_bands ORDER BY ratio")]
covers = [dict(r) for r in con.execute("SELECT * FROM cover_types")]
con.close()
for distance in (1, 5, 15, 40, 90, 200):
    d = api(db, "shoot", "--weapon", "slug_rifle", "--distance", distance)
    if not d.get("ok"):
        continue
    if d.get("outcome") == "out_of_range":
        check("out of range only beyond the weapon's maximum",
              distance > weapon["max_m"], f"{distance}m vs max {weapon['max_m']}")
        continue
    check("the reported band is one the table defines",
          d["range_band"] in {b["band"] for b in bands}, str(d.get("range_band")))
for cover in [c for c in covers if c["integrity"] > 0][:4]:
    db2 = fresh("cover_" + cover["id"])
    taken = api(db2, "cover", "--take", cover["id"])
    rate = taken["hits_per_integrity"]
    promised = taken["hits_it_will_still_absorb"]
    hits, last = 0, cover["integrity"] + 1
    while hits < promised + 3:
        d = api(db2, "cover", "--hit", 1)
        hits += 1
        if not d.get("ok"):
            break
        check(f"{cover['id']}: integrity never rises", d["integrity_now"] <= last, str(d)[:140])
        last = d["integrity_now"]
        if d["failed"]:
            break
    check(f"{cover['id']}: fails on the hit its own degrade rule predicts",
          hits == promised, f"'{cover['degrades']}' (one per {rate}) promised {promised}, took {hits}")

# ---------------------------------------------------------------- 9. the ordinary world
print("\n[9] the world moves on its own, and reports only what moved")
db = fresh("society")
con = sqlite3.connect(db)
con.execute("DELETE FROM active_conditions")
con.execute("UPDATE save SET value='400' WHERE key='hp'")
con.commit()
appetites = dict(con.execute("SELECT city,appetite FROM city_state"))
start_pressure = dict(con.execute("SELECT surname,pressure FROM households"))
authored = dict(con.execute("SELECT npc,insight FROM npc_development"))
con.close()
check("every city states the appetite its hunger returns to",
      all(v is not None for v in appetites.values()), str(appetites))
moved = set()
for _ in range(12):
    con = sqlite3.connect(db)
    con.execute("UPDATE save SET value='400' WHERE key='hp'")
    con.execute("DELETE FROM active_conditions")
    con.commit()
    con.close()
    d = api(db, "elapse", "--hours", 240, "--commit")
    if not d.get("ok") or d.get("dead"):
        break
    for event in d.get("society_events", []):
        moved.add(event["actor"])
        m = re.search(r"(\d+) -> (\d+)", event.get("consequence", ""))
        check("a reported change is a change that happened",
              not (m and m.group(1) == m.group(2)), str(event))
con = sqlite3.connect(db)
end_pressure = dict(con.execute("SELECT surname,pressure FROM households"))
settled = dict(con.execute("SELECT city,hunger FROM city_state"))
grown = dict(con.execute("SELECT npc,insight FROM npc_development"))
con.close()
for surname, was in start_pressure.items():
    check(f"the {surname} household is able to act at all",
          end_pressure[surname] != was or surname in moved,
          f"pressure stayed at {was} and it never appeared in society_events")
for city, hunger in settled.items():
    check(f"{city}'s hunger settles at its own appetite, not at a rail",
          hunger == appetites[city], f"settled at {hunger}, appetite {appetites[city]}")
for npc, original in authored.items():
    check(f"{npc} keeps the prose that was written about them",
          grown[npc].startswith(original), grown[npc][:110])
    parts = grown[npc].split(" | ")
    check(f"{npc} does not conclude the same thing twice",
          len(parts) == len(set(parts)), str(parts))

# ---------------------------------------------------------------- 10. a fight, and a shift
print("\n[10] a fight knows who is standing, and a shift pays what it says")
db = fresh("fighting")
con = sqlite3.connect(db)
con.execute("UPDATE save SET value='400' WHERE key='hp'")
con.execute("UPDATE save SET value='90' WHERE key='sanity'")
con.execute("DELETE FROM active_conditions")
con.commit()
con.close()
band = api(db, "foe", "--add", "clan_reaver", "--count", 3, "--leader")
check("a band enters the fight at the hit points its own row states",
      all(f["hp"] == f["hp_max"] for f in band["fighters"]) and len(band["fighters"]) == 3,
      str(band.get("fighters"))[:160])
check("outnumbering is the same arithmetic `group` reports",
      band["defence_modifier"] == api(db, "group", "--enemies", 3)["defence_modifier"],
      f"{band['defence_modifier']} vs group")
target = band["fighters"][0]["id"]
for _ in range(RUNS * 2):
    before = api(db, "foe")
    standing = {f["id"]: f["hp"] for f in before["fighters"]}
    if standing.get(target, 0) <= 0:
        break
    shot = api(db, "shoot", "--weapon", "slug_rifle", "--distance", 10, "--at", target, "--commit")
    if shot.get("outcome") != "hit":
        continue
    effect = shot["target_effect"]
    check("the damage spent is the damage that got through the armour",
          effect["damage"] == shot["trauma"]["tissue_damage"], str(effect))
    check("the combatant's hit points fall by exactly that",
          effect["hp_after"] == max(0, effect["hp_before"] - effect["damage"]), str(effect))
    after = api(db, "foe")
    live = {f["id"]: f["hp"] for f in after["fighters"]}
    check("the sheet holds what the shot reported",
          live[target] == effect["hp_after"], f"{live[target]} vs {effect}")
    check("nobody else in the band was touched",
          all(live[k] == v for k, v in standing.items() if k != target), str(live))
final = api(db, "foe")
down = [f for f in final["fighters"] if f["state"] == "down"]
check("a combatant at zero is down", all(f["hp"] == 0 for f in down), str(down))
check("morale breaks when the leader does",
      final["morale_broken"] == (final["leader_down"] or final["enemies_lost"] * 3 >= 3),
      str({k: final[k] for k in ("enemies_lost", "leader_down", "morale_broken")}))

db = fresh("shift")
con = sqlite3.connect(db)
con.execute("UPDATE save SET value='400' WHERE key='hp'")
con.execute("DELETE FROM active_conditions")
con.commit()
con.close()
for job in [r[0] for r in sqlite3.connect(db).execute("SELECT id FROM work ORDER BY id")]:
    omega_before = int(save_of(db, "omega"))
    awake_before = float(save_of(db, "hours_awake"))
    d = api(db, "work", "--take", job, "--commit")
    if not d.get("ok"):
        check(f"work {job} resolves", False, d.get("error", ""))
        continue
    check(f"{job}: total = die + modifier_total",
          d["total"] == d["die"] + d["modifier_total"], str(d)[:140])
    check(f"{job}: breakdown sums to modifier_total",
          sum(p["value"] for p in d["breakdown"]) == d["modifier_total"], str(d["breakdown"]))
    check(f"{job}: the shift's own hours passed",
          abs(float(save_of(db, "hours_awake")) - (awake_before + d["hours"])) < 0.01,
          f"{awake_before} + {d['hours']} != {save_of(db, 'hours_awake')}")
    # a job whose row states no wage - "share of salvage" - must say so rather than
    # quietly paying nothing for a shift that went well
    unpriced = not re.search(r"\d", d["work"]["pay"])
    if unpriced:
        check(f"{job}: unpaid work says what settles it, rather than paying zero",
              d["pay"]["earned"] == 0 and ("salvage" in d["pay"]["note"]
                                           or "bargain" in d["pay"]["note"]),
              str(d["pay"]))
    else:
        check(f"{job}: pay follows the outcome",
              (d["pay"]["earned"] > 0) == (d["outcome"] in ("success", "critical")),
              f"{d['outcome']} earned {d['pay']['earned']}")
    check(f"{job}: the hours are the hours the row states",
          d["hours"] >= 1.0 and (d["hours"] >= 24 if "day" in d["work"]["duration"]
                                 or "week" in d["work"]["duration"] else True),
          f"'{d['work']['duration']}' resolved to {d['hours']}h")
    check(f"{job}: the purse moved by exactly what was earned",
          int(save_of(db, "omega")) == omega_before + d["pay"]["earned"],
          f"{omega_before} + {d['pay']['earned']} != {save_of(db, 'omega')}")
    con = sqlite3.connect(db)
    con.execute("UPDATE save SET value='400' WHERE key='hp'")
    con.execute("DELETE FROM active_conditions")
    con.commit()
    con.close()

# ---------------------------------------------------------------- report
print("\n" + "=" * 62)
print(f"{len(PASSED) + len(FAIL)} accuracy checks")
if FAIL:
    seen_labels = set()
    print(f"\n{len(FAIL)} INACCURACY(S):")
    for item in FAIL:
        key = item.split(":")[0]
        if key in seen_labels:
            continue
        seen_labels.add(key)
        print(f"  X  {item[:200]}")
    print(f"\n({len(FAIL)} total, {len(seen_labels)} distinct)")
    raise SystemExit(1)
print("\nEvery number the engine reported agreed with the engine's own working.")
