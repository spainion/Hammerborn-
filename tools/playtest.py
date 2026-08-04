#!/usr/bin/env python3
"""
playtest.py - play the game, not the unit tests.

Each scenario runs a complete sequence the way a session actually would, against a
throwaway copy of the campaign, and asserts that the outcome is causally coherent: that
consequences follow, that state moves the way the fiction says it moved, and that the
engine never produces a result a game master could not narrate.

  python3 tools/playtest.py
  python3 tools/playtest.py --scenario firefight
  python3 tools/playtest.py --seed 7        reproducible run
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

FAILS, NOTES = [], []
SEED = None
if "--seed" in sys.argv:
    SEED = int(sys.argv[sys.argv.index("--seed") + 1])
    random.seed(SEED)


class Session:
    """A throwaway campaign to play in."""

    def __init__(self, label):
        self.dir = tempfile.mkdtemp(prefix=f"wa_play_{label}_")
        self.db = os.path.join(self.dir, "play.db")
        shutil.copy(DB_PATH, self.db)
        self.label = label
        self.transcript = []

    def api(self, *args):
        env = dict(os.environ)
        env["PYTHONPATH"] = os.path.join(ROOT, "src")
        env["WANDERING_AGE_DB"] = self.db
        r = subprocess.run([sys.executable, "-m", "wandering_age.api", *args],
                           capture_output=True, text=True, cwd=ROOT, env=env)
        if "Traceback" in r.stderr:
            FAILS.append(f"[{self.label}] crash on {' '.join(args[:3])}: "
                         f"{r.stderr.strip().splitlines()[-1]}")
            return {}
        try:
            payload = json.loads(r.stdout)
        except json.JSONDecodeError:
            FAILS.append(f"[{self.label}] unparseable output from {' '.join(args[:3])}")
            return {}
        self.transcript.append((" ".join(args[:4]), payload.get("ok")))
        return payload

    def state(self, key):
        con = sqlite3.connect(self.db)
        r = con.execute("SELECT value FROM save WHERE key=?", (key,)).fetchone()
        con.close()
        return r[0] if r else None

    def count(self, table, where="1=1"):
        con = sqlite3.connect(self.db)
        n = con.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]
        con.close()
        return n

    def set(self, key, value):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO save VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, str(value)))
        con.commit()
        con.close()

    def audit(self):
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"), WANDERING_AGE_DB=self.db)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit.py")],
                           capture_output=True, text=True, cwd=ROOT, env=env)
        return r.returncode == 0, r.stdout

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def check(label, condition, detail=""):
    if condition:
        NOTES.append(f"  ok   {label}")
    else:
        FAILS.append(f"  FAIL {label}{': ' + detail if detail else ''}")


# ============================================================ SCENARIO 1
def scenario_firefight():
    """Four Cinderkin reavers catch the player in the open. Cover, wounds, ammunition, morale."""
    print("\n[firefight] four reavers, one engineer, no rig")
    s = Session("firefight")

    opening = s.api("situation", "They come out of the dust in a line, no cover anywhere, ash haze thick")
    check("scene description yields modifiers", bool(opening.get("inferred_modifiers")),
          str(opening.get("inferred_modifiers")))

    grp = s.api("group", "--enemies", "4", "--morale", "18")
    check("outnumbering is punishing", grp.get("defence_modifier", 0) <= -4,
          f"defence modifier was {grp.get('defence_modifier')}")

    cover = s.api("cover", "--take", "partial_iron")
    check("cover can be taken", cover.get("modifier", 0) < 0, str(cover))
    integrity_start = cover.get("integrity")

    # they shoot at the cover; it degrades
    for _ in range(3):
        s.api("cover", "--hit", "1")
    after = s.api("cover")
    check("cover degrades under fire",
          after.get("integrity", 99) < integrity_start or after.get("cover") == "none",
          f"{integrity_start} -> {after.get('integrity')}")

    # the player returns fire until the revolver is empty
    hits = 0
    for shot in range(6):
        r = s.api("shoot", "--weapon", "slug_revolver", "--distance", "18",
                  "--aim", "centre_mass", "--situation", "braced on the wreck, they are running")
        if r.get("outcome") in ("hit", "critical"):
            hits += 1
            check(f"hit {shot} resolves to a structure", bool(r.get("hit_location")), str(r)[:120])
            check(f"hit {shot} produces a wound with a prognosis",
                  bool(r.get("wound", {}).get("untreated")), "")
    NOTES.append(f"       {hits} of 6 shots connected")
    check("weapon timing reported", "timing" in r, "")

    # the player takes one
    w = s.api("wound", "--location", "thigh", "--mechanism", "gunshot", "--commit")
    check("the wound is anatomical", bool(w.get("wound", {}).get("blood_rate")), "")
    check("shock is tracked separately from hit points", bool(w.get("shock")), "")

    hp_before = int(s.state("hp"))
    s.api("elapse", "--hours", "1", "--commit")
    hp_after = int(s.state("hp"))
    check("an untreated wound costs blood over time", hp_after < hp_before,
          f"hp {hp_before} -> {hp_after}")

    okay, report = s.audit()
    check("the world is still consistent after a firefight", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 2
def scenario_journey():
    """Four days across the Ash Flats with no chart. Navigation, supplies, weather, encounters."""
    print("\n[journey] four days across the flats, no chart")
    s = Session("journey")
    s.set("hours_awake", 8)
    s.set("thirst_hours", 4)

    day_start = int(s.state("day"))
    lost_days, encounters = 0, []
    for d in range(4):
        t = s.api("travel", "--region", "ashflats", "--commit")
        check(f"day {d + 1} runs the full procedure", len(t.get("steps", [])) >= 6,
              f"{len(t.get('steps', []))} steps")
        nav = [x for x in t["steps"] if x["step"] == "navigation"][0]
        if nav["outcome"] == "failure":
            lost_days += 1
        enc = [x for x in t["steps"] if x["step"] == "encounter"][0]
        encounters.append(enc["result"][:40])
    NOTES.append(f"       {lost_days} day(s) lost; encounters: {len(set(encounters))} distinct")

    day_end = int(s.state("day"))
    check("time actually passed", day_end > day_start, f"{day_start} -> {day_end}")
    check("being lost costs days", day_end - day_start >= 4, f"{day_end - day_start} days for a 4-day crossing")

    v = s.api("vitals")
    check("four days without water is dangerous", v["thirst"]["name"] != "Watered", str(v["thirst"]))
    check("four days without sleep tells", v["fatigue"]["name"] != "Rested", str(v["fatigue"]))
    check("survival penalties are surfaced", v["worst_single_penalty"] < 0, str(v))

    slept = s.api("sleep", "--hours", "8", "--rough", "--commit")
    check("rough sleep is worse than none is better", slept["quality"] < 1.0, str(slept["quality"]))
    v2 = s.api("vitals")
    check("sleep reduces fatigue", float(v2["fatigue"]["hours_awake"]) < float(v["fatigue"]["hours_awake"]),
          f"{v['fatigue']['hours_awake']} -> {v2['fatigue']['hours_awake']}")

    okay, report = s.audit()
    check("the world survives a journey", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 3
def scenario_wound_arc():
    """A gut shot, untreated, over five days. The slow death this world specialises in."""
    print("\n[wounds] a gut shot left untreated for five days")
    s = Session("wounds")
    s.set("hp", 22)

    w = s.api("wound", "--location", "abdomen", "--mechanism", "gunshot", "--commit")
    check("a gut wound states its untreated course", "day" in w["wound"]["untreated"].lower()
          or "sepsis" in w["wound"]["untreated"].lower(), w["wound"]["untreated"])

    con = sqlite3.connect(s.db)
    con.execute("INSERT OR REPLACE INTO active_conditions VALUES('bleeding',?,?)",
                (int(s.state("day")), "gut shot"))
    con.commit()
    con.close()

    timeline = []
    for day in range(5):
        s.api("elapse", "--hours", "24", "--commit")
        con = sqlite3.connect(s.db)
        con.execute("UPDATE save SET value=CAST(value AS INT)+1 WHERE key='day'")
        con.commit()
        conds = [r[0] for r in con.execute("SELECT condition FROM active_conditions").fetchall()]
        con.close()
        timeline.append((day + 1, int(s.state("hp")), conds))

    NOTES.append("       day / hp / conditions")
    for d, hp, cs in timeline:
        NOTES.append(f"         {d}   {hp:>3}   {','.join(cs) or '-'}")

    check("hit points fall while untreated", timeline[-1][1] < 22,
          f"hp ended at {timeline[-1][1]}")
    dead_days = [d for d, hp, _ in timeline if hp == 0]
    if dead_days:
        first_dead = dead_days[0]
        after = [cs for d, _, cs in timeline if d > first_dead]
        grew = any(len(cs) > len(timeline[first_dead - 1][2]) for cs in after)
        check("a body at zero does not keep developing new conditions", not grew,
              "conditions progressed after death")
    progressed = any("infection" in c or "sepsis" in c for _, _, cs in timeline for c in cs)
    check("an untreated wound progresses to infection or sepsis", progressed,
          f"conditions never advanced: {timeline[-1][2]}")

    heal = None
    con = sqlite3.connect(s.db)
    heal = con.execute("SELECT * FROM healing WHERE severity='critical'").fetchone()
    con.close()
    check("a healing timeline exists for critical wounds", heal is not None, "")

    okay, report = s.audit()
    check("the world survives a slow death", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 4
def scenario_boarding():
    """An airship boarding: manoeuvre, harpoon across, fight on a pitching deck, and the drop."""
    print("\n[boarding] taking a skiff in the cloud-sea")
    s = Session("boarding")

    come = s.api("flight", "--maneuver", "come_alongside", "--speed", "4")
    check("the manoeuvre resolves with a stated consequence",
          bool(come.get("result")), str(come)[:120])
    check("manoeuvres cost real time", come.get("seconds", 0) > 0, "")

    board = s.api("flight", "--maneuver", "board", "--speed", "4")
    check("boarding has a failure consequence", bool(board.get("result")), "")

    fight = s.api("shoot", "--weapon", "boarding_axe", "--distance", "1",
                  "--situation", "on a pitching deck, cramped, he has not seen me")
    check("melee on a deck picks up situational modifiers",
          any("deck" in str(p["source"]) or "confined" in str(p["source"])
              or "unaware" in str(p["source"]) for p in fight.get("breakdown", [])),
          str([p["source"] for p in fight.get("breakdown", [])]))

    fall = s.api("flight", "--fall", "300")
    check("falling from the cloud-sea is not survivable", fall.get("damage") == "death",
          str(fall))

    dmg = s.api("flight")
    systems = {v["system"] for v in dmg["vehicle_damage"]}
    check("an airship can be damaged system by system", len(systems) >= 5, str(systems))
    check("hydrogen fire is modelled as terminal",
          any("fire" in v["id"] for v in dmg["vehicle_damage"]), "")

    okay, report = s.audit()
    check("the world survives a boarding", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 5
def scenario_conscience():
    """The same act by three different people, committed, with the consequences kept."""
    print("\n[conscience] one killing, three upbringings")
    s = Session("conscience")
    results = {}
    for culture in ("rooted", "penal", "corsair"):
        con = sqlite3.connect(s.db)
        con.execute("INSERT OR REPLACE INTO identity VALUES('culture',?)", (culture,))
        con.execute("UPDATE habituation SET count=0")
        con.execute("UPDATE save SET value='70' WHERE key='sanity'")
        con.commit()
        con.close()
        d = s.api("act", "--act", "kill_surrendered", "--victim", "a bound reaver", "--commit")
        results[culture] = (d["resolved_weight"], int(s.state("sanity")))
        NOTES.append(f"       {culture:9} weight {d['resolved_weight']:>3}  sanity 70 -> {s.state('sanity')}")

    check("the same act costs different people differently",
          len({v[0] for v in results.values()}) == 3, str(results))
    check("a corsair pays most for killing the surrendered",
          results["corsair"][0] > results["penal"][0],
          f"corsair {results['corsair'][0]} vs penal {results['penal'][0]}")
    check("committing an act moves sanity", all(v[1] < 70 for v in results.values()), str(results))

    logged = s.count("conscience_log")
    check("every committed act is recorded", logged >= 3, f"{logged} entries")

    okay, report = s.audit()
    check("the world survives moral consequence", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 6
def scenario_scene_and_continuity():
    """Write a scene, record what it established, and confirm the next brief inherits it."""
    print("\n[continuity] a scene, a fact, and the next brief")
    s = Session("continuity")

    b1 = s.api("brief", "--npc", "vell", "--budget", "1600")
    check("the brief fits its budget", b1["budget"]["used_tokens"] <= 1700,
          str(b1["budget"]))
    check("the brief carries voice", bool(b1.get("speaker", {}).get("voice")), "")
    check("the brief carries what the speaker withholds",
          bool(b1.get("speaker", {}).get("withholds")), "")

    s.api("fact", "--scope", "npc", "--subject", "vell",
          "--fact", "Vell has agreed to meet at Gutterlight in six days, alone.",
          "--check", "The meeting is arranged and she expects the player alone.")
    s.api("scene", "--place", "cloudsea", "--participants", "vell",
          "--summary", "A relay conversation that ended in an arrangement rather than a shot.",
          "--unresolved", "Neither of them said the saboteur's name.",
          "--thread", "t_saboteur", "--next-beat", "The meeting at Gutterlight, or the ambush it turns into.")

    b2 = s.api("brief", "--npc", "vell", "--budget", "1600")
    facts = " ".join(f["fact"] for f in b2["established_facts"])
    check("a fact recorded in play reaches the next brief", "Gutterlight in six days" in facts,
          facts[:120])
    prev = json.dumps(b2.get("previously", []))
    check("the last scene is handed back", "arrangement rather than a shot" in prev, prev[:120])

    threads = s.api("threads")
    saboteur = [t for t in threads["threads"] if t["id"] == "t_saboteur"][0]
    check("the thread's next beat was updated", "Gutterlight" in (saboteur["next_beat"] or ""),
          str(saboteur["next_beat"]))

    okay, report = s.audit()
    check("the world survives being written about", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 7
def scenario_expansion():
    """The player does something the schema never anticipated, mid-session."""
    print("\n[expansion] inventing an act, a culture and a table during play")
    s = Session("expansion")

    s.api("forge", "define", "--table", "acts", "--no-snapshot",
          "--data", json.dumps({"id": "flood_a_deck", "name": "Flood a sealed deck",
                                "category": "violence", "base_weight": 22,
                                "description": "Open the ballast to a compartment with people in it."}),
          "--why", "playtest")
    d = s.api("act", "--act", "flood_a_deck")
    check("a runtime act resolves through the full pipeline", bool(d.get("factors")), str(d)[:120])
    check("a runtime act gets first-violence weighting",
          any(f["source"] == "first_time" for f in d["factors"]), "")

    s.api("forge", "define", "--table", "conscience_weights", "--no-snapshot", "--skip-validation",
          "--data", json.dumps({"source_type": "culture", "source_id": "deep_born",
                                "act": "flood_a_deck", "multiplier": 4.0,
                                "note": "Breaching a seal against a compartment of people is the deep-hold's one unforgivable act."}))
    con = sqlite3.connect(s.db)
    con.execute("INSERT OR REPLACE INTO identity VALUES('culture','deep_born')")
    con.commit()
    con.close()
    d2 = s.api("act", "--act", "flood_a_deck")
    check("teaching a culture changes the weight immediately",
          d2["resolved_weight"] > d["resolved_weight"],
          f"{d['resolved_weight']} -> {d2['resolved_weight']}")

    s.api("forge", "extend", "--table", "debts",
          "--fields", json.dumps({"id": "text pk", "owed_to": "text", "owed_by": "text",
                                  "amount": "text", "terms": "text"}),
          "--why", "playtest: the world needed to track obligations")
    r = s.api("forge", "define", "--table", "debts", "--no-snapshot",
              "--data", json.dumps({"id": "harrow_1", "owed_to": "harrow", "owed_by": "player",
                                    "amount": "40 Omega and a favour", "terms": "called in at his discretion"}))
    check("a table invented mid-session accepts rows", r.get("ok"), str(r)[:120])
    check("the invented row does not break the world", r.get("integrity") == "clean",
          str(r.get("integrity_errors")))

    okay, report = s.audit()
    check("the world survives its own expansion", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 8
def scenario_death():
    """Permadeath. The engine must not soften it."""
    print("\n[death] running the character to zero")
    s = Session("death")
    s.set("hp", 4)
    con = sqlite3.connect(s.db)
    con.execute("INSERT INTO active_wounds(wound,location,day_taken) VALUES('femoral','thigh',1)")
    con.commit()
    con.close()

    for _ in range(4):
        s.api("elapse", "--hours", "1", "--commit")
        if int(s.state("hp")) == 0:
            break
    check("a femoral bleed kills without treatment", int(s.state("hp")) == 0,
          f"hp ended at {s.state('hp')}")

    st = s.api("state")
    check("state still reports coherently at zero", st.get("ok"), "")
    check("death is reported plainly", st.get("dead") is True, str(st.get("dead")))
    halted = s.api("elapse", "--hours", "24", "--commit")
    check("time does not advance a corpse", halted.get("dead") is True, str(halted)[:120])
    check("the wound is still on the record", len(st.get("open_wounds", [])) >= 1, "")

    okay, report = s.audit()
    check("the world is consistent after a death", okay, report[-200:])
    s.close()




# ============================================================ SCENARIO 9
def scenario_narration():
    """A killing, checked for whether the engine hands back what the prose needs."""
    print("\n[narration] one killing, and the material to write it")
    s = Session("narration")

    pov = s.api("pov")
    check("the killing has a beat structure", len(pov.get("beats", [])) >= 6, "")
    check("craft rules say what to avoid", all(c["not_this"] for c in pov["craft"]), "")

    seen = {}
    for zone, label in (("carotid", "throat"), ("brachial_sub", "arm"),
                        ("femoral_sub", "leg"), ("lung_left", "torso")):
        for _ in range(12):
            r = s.api("shoot", "--weapon", "slug_revolver", "--distance", "5",
                      "--zone", zone, "--dc", "1")
            if r.get("outcome") in ("hit", "critical"):
                break
        if r.get("texture"):
            seen[label] = r["texture"]["the_moment"]
    check("a hit anywhere returns its own texture", len(seen) >= 3, str(list(seen)))
    check("different regions produce different prose",
          len(set(seen.values())) == len(seen), str(seen.keys()))
    for label, moment in seen.items():
        NOTES.append(f"       {label:6} {moment[:64]}")

    blade = s.api("shoot", "--weapon", "salvage_blade", "--distance", "1",
                  "--zone", "carotid", "--dc", "1")
    gun = s.api("shoot", "--weapon", "slug_revolver", "--distance", "5",
                "--zone", "carotid", "--dc", "1")
    if blade.get("texture") and gun.get("texture"):
        check("a blade and a revolver do not read the same",
              blade["texture"]["the_moment"] != gun["texture"]["the_moment"], "")

    aft = s.api("aftermath")
    check("the aftermath is documented", len(aft.get("aftermath", [])) >= 6, "")
    check("stress after a killing is modelled",
          any(x["phase"] in ("after", "later") for x in aft.get("stress_after", [])), "")

    okay, report = s.audit()
    check("the world survives being narrated", okay, report[-200:])
    s.close()



# ============================================================ SCENARIO 10
def scenario_economy():
    """A week of ordinary life: work, salvage, trade, and buying a way out."""
    print("\n[economy] earning a hull the slow way")
    s = Session("economy")

    work = s.api("work")
    check("there is work to be had", work.get("count", 0) >= 8, "")
    paid = [w for w in work["work"] if "Omega" in str(w["pay"])]
    check("work states pay, duration and risk", len(paid) >= 6, "")

    found, worthless = 0, 0
    for _ in range(12):
        r = s.api("salvage", "--source", "wreck_ground")
        if not r.get("ok"):
            check("salvage always resolves", False, str(r)[:100])
            break
        if r["value"] in ("0", "-"):
            worthless += 1
        else:
            found += 1
    NOTES.append(f"       12 wrecks searched: {found} yielded something, {worthless} did not")
    # assert the property of the table, not the outcome of a sample - a sample is a coin toss
    con = sqlite3.connect(s.db)
    dud_span = con.execute("""SELECT COALESCE(SUM(hi - lo + 1), 0) FROM salvage_tables
                              WHERE source='wreck_ground' AND value IN ('0','-')""").fetchone()[0]
    con.close()
    check("salvage is not a reliable income", dud_span >= 10,
          f"only {dud_span}% of wrecks yield nothing")

    trade = s.api("trade", "--good", "charts")
    check("a good carries its legality", trade["good"]["legality"] in ("monopoly", "restricted",
                                                                      "legal", "heresy",
                                                                      "licensed",
                                                                      "legal in Technocrat law"),
          str(trade["good"]["legality"]))
    check("smuggling routes state their risk",
          all(r["risk"] for r in trade.get("routes", [])), "")

    fauna = s.api("fauna", "--name", "flats")
    check("the flats have living hazards", fauna.get("count", 0) >= 1, "")

    types = s.api("types", "--domain", "item")
    check("item categories are declared", len(types.get("types", [])) >= 7, "")

    okay, report = s.audit()
    check("the world survives ordinary life", okay, report[-200:])
    s.close()



# ============================================================ SCENARIO 11
def scenario_succession():
    """The character dies. The campaign does not."""
    print("\n[succession] a death, and the next one into the same world")
    s = Session("succession")

    con = sqlite3.connect(s.db)
    facts_before = con.execute("SELECT COUNT(*) FROM canon_facts").fetchone()[0]
    places_before = con.execute("SELECT COUNT(*) FROM discoveries").fetchone()[0]
    rep_before = dict(con.execute("SELECT id,player_rep FROM factions").fetchall())
    con.execute("UPDATE save SET value='0' WHERE key='hp'")
    con.commit()
    con.close()

    st = s.api("state")
    check("death is visible in state", st.get("dead") is True, "")

    new = s.api("create", "--origin", "penal_release", "--name", "Ninety",
                "--successor", "--commit", "--fate", "killed at the tread-line",
                "--epitaph", "Owed the Cinderkin a boy and never paid it.")
    check("a successor can be created", new.get("ok") and new.get("now_active"), str(new)[:120])
    check("the successor starts whole", int(s.state("hp")) == int(s.state("hp_max")), "")
    check("the successor starts sane", int(s.state("sanity")) == 100, s.state("sanity"))

    con = sqlite3.connect(s.db)
    facts_after = con.execute("SELECT COUNT(*) FROM canon_facts").fetchone()[0]
    places_after = con.execute("SELECT COUNT(*) FROM discoveries").fetchone()[0]
    rep_after = dict(con.execute("SELECT id,player_rep FROM factions").fetchall())
    ghosts = con.execute("SELECT COUNT(*) FROM ghosts").fetchone()[0]
    hab = con.execute("SELECT COALESCE(SUM(count),0) FROM habituation").fetchone()[0]
    dead = con.execute("SELECT name,epitaph FROM characters WHERE status='dead'").fetchall()
    as_npc = con.execute("SELECT COUNT(*) FROM npcs WHERE id LIKE 'late_%'").fetchone()[0]
    con.close()

    check("the world's facts survive the character", facts_after == facts_before,
          f"{facts_before} -> {facts_after}")
    check("places found stay found", places_after == places_before, "")
    check("reputation is inherited but halved",
          all(abs(rep_after[k]) <= abs(rep_before[k]) for k in rep_before)
          and any(rep_after[k] != rep_before[k] for k in rep_before if rep_before[k]),
          f"{rep_before} -> {rep_after}")
    check("hallucinations are not inherited", ghosts == 0, f"{ghosts} ghosts carried over")
    check("the new character has killed nobody", hab == 0, f"habituation {hab}")
    check("the dead character is on the roster with their epitaph",
          dead and dead[0][1], str(dead))
    check("the dead character enters the world as an NPC", as_npc >= 1, "")

    d = s.api("act", "--act", "kill_stranger")
    check("the successor's conscience is their own, not the last one's",
          any(f["source"] == "first_time" for f in d.get("factors", [])),
          "the new character inherited the old one's numbness")

    okay, report = s.audit()
    check("the world survives a change of protagonist", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 12
def scenario_hard_limits():
    """Reckless actions happen, but luck cannot repeal physics or missing expertise."""
    print("\n[limits] impossible, untrained, and lethal player choices")
    s = Session("limits")
    cases = [
        ("I leap unaided from the flats onto a cloud-city", "physics", "lethal", "bodily"),
        ("I breathe ash without a filter because I refuse the need for air", "physics", "lethal", "bodily"),
        ("I stop the crawler by catching its tread in my bare hands", "ability", "lethal", "bodily"),
        ("I reconstruct a sealed Guild process I was never taught", "knowledge", "severe", "social"),
        ("I order a hostile city to surrender though nobody knows my name", "ability", "severe", "social"),
    ]
    for action, limit, risk, domain in cases:
        result = s.api("turn", "--action", action, "--skill", "brawl", "--dc", "20",
                       "--limit", limit, "--risk", risk, "--consequence", domain)
        assessment = result.get("resolution", {}).get("attempt_assessment", {})
        check(f"{limit} attempt remains an action", assessment.get("declared_action_allowed") is True,
              str(result)[:160])
        check(f"{limit} failure returns concrete stakes",
              assessment.get("consequence", {}).get("domain") == domain, str(assessment)[:160])
        if limit == "physics":
            check("physical law survives the die roll", assessment.get("final_outcome") == "impossible",
                  str(assessment))
        if domain == "bodily":
            check("bodily stakes demand anatomical resolution",
                  "wound" in assessment.get("consequence", {}).get("required_followup", ""), "")
    okay, report = s.audit()
    check("the world survives reckless attempts", okay, report[-200:])
    s.close()


# ============================================================ SCENARIO 13
def scenario_living_society():
    """A shop changes hands while families, councils, and NPCs keep moving."""
    print("\n[society] ownership, households, politics, and lives beyond the player")
    s = Session("society")
    before = s.api("society", "--place", "Siltmarket")
    check("a city contains households including children", before.get("households", [{}])[0].get("children", 0) > 0,
          str(before)[:160])
    check("shops have owners, workers, stock, and politics",
          all(b.get("owner") and b.get("staff", 0) and b.get("stock") and b.get("politics")
              for b in before.get("businesses", [])), str(before.get("businesses")))
    transfer = s.api("property", "--id", "prop_silt_stall9", "--transfer", "hh_quill",
                     "--owner-type", "household", "--why", "inheritance witnessed at the Food Line",
                     "--commit")
    check("ownership changes only with a stated basis", transfer.get("committed") is True,
          str(transfer))
    elapsed = s.api("elapse", "--hours", "192", "--commit")
    domains = {event["domain"] for event in elapsed.get("society_events", [])}
    check("families and politics move while the player is absent", {"family", "politics"} <= domains,
          str(domains))
    check("named people think and act without waiting", "development" in domains, str(domains))
    after = s.api("society", "--place", "Siltmarket")
    check("world motion remains queryable canon", bool(after.get("recent_world_motion")), "")
    okay, report = s.audit()
    check("the evolving society remains relationally sound", okay, report[-200:])
    s.close()

SCENARIOS = {
    "firefight": scenario_firefight, "journey": scenario_journey, "wounds": scenario_wound_arc,
    "boarding": scenario_boarding, "conscience": scenario_conscience,
    "continuity": scenario_scene_and_continuity, "expansion": scenario_expansion,
    "death": scenario_death, "narration": scenario_narration,
    "economy": scenario_economy, "succession": scenario_succession,
    "limits": scenario_hard_limits,
    "society": scenario_living_society,
}

only = None
if "--scenario" in sys.argv:
    only = sys.argv[sys.argv.index("--scenario") + 1]

print("GAMEPLAY SIMULATION")
print("=" * 70)
if SEED is not None:
    print(f"seed {SEED}")

for name, fn in SCENARIOS.items():
    if only and only != name:
        continue
    try:
        fn()
    except Exception as ex:
        import traceback
        FAILS.append(f"[{name}] harness error: {type(ex).__name__}: {ex}")
        traceback.print_exc()

print("\n" + "=" * 70)
for n in NOTES:
    print(n)
print("\n" + "=" * 70)
print(f"{len(NOTES)} checks passed, {len(FAILS)} failed")
if FAILS:
    print()
    for f in FAILS:
        print(f)
    sys.exit(1)
print("\nEvery scenario played through coherently.")
