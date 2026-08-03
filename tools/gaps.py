#!/usr/bin/env python3
"""
gaps.py - domain coverage analysis.

The audit checks that the data is internally consistent. This checks something different
and harder: whether the engine can actually resolve play in each domain. A table can be
perfectly consistent and still leave a whole area of the game unplayable.

  python3 tools/gaps.py
  python3 tools/gaps.py --domain flight
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wandering_age.paths import connect  # noqa: E402

con = connect(readonly=True)
q = con.execute
REPORT = []


def has_table(name):
    return bool(q("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def count(name, where="1=1", params=()):
    if not has_table(name):
        return 0
    return q(f"SELECT COUNT(*) FROM {name} WHERE {where}", params).fetchone()[0]


def gap(domain, severity, what, why, fix):
    REPORT.append({"domain": domain, "severity": severity, "what": what, "why": why, "fix": fix})


# ---------------------------------------------------------------- FLIGHT
def check_flight():
    d = "flight"
    air = count("vehicles", "realm='air'")
    if air < 3:
        gap(d, "high", "few air vehicles", f"only {air} defined", "add corsair patterns and liners")
    if not has_table("altitude_bands"):
        gap(d, "high", "no altitude model",
            "flight has no vertical dimension: no ceiling, no thin air, no diving",
            "altitude bands with effects on lift, speed and breathing")
    if not has_table("air_maneuvers"):
        gap(d, "high", "no aerial manoeuvres",
            "an airship fight resolves like a ground fight; boarding, ramming and turning away are not modelled",
            "manoeuvre table with speed-class requirements and consequences")
    if not count("modifiers", "id LIKE '%wind%' OR guidance LIKE '%wind%'"):
        gap(d, "medium", "no wind modifiers",
            "wind is the defining variable of flight and does not appear",
            "headwind, crosswind, shear, thermals")
    if not has_table("vehicle_damage"):
        gap(d, "high", "no vehicle damage locations",
            "a hull takes generic hit points; gas cells, engines, rudders and crew cannot be hit specifically",
            "vehicle hit locations mirroring anatomy")
    if not has_table("fall_damage"):
        gap(d, "medium", "falling is not modelled",
            "the long drop is the signature death of this world and has no rules",
            "fall damage by height, with terminal outcomes")


# ---------------------------------------------------------------- VEHICLES
def check_vehicles():
    d = "vehicles"
    if not has_table("vehicle_state"):
        gap(d, "high", "no owned-vehicle state",
            "vehicles exist as templates; the campaign cannot record fuel, water, damage or crew of the rig actually owned",
            "a vehicle_state table tied to the save")
    if not has_table("fuel_burn"):
        gap(d, "high", "no consumption model",
            "rigs are documented as drinking fuel and boiler water, but nothing tracks it",
            "burn rates per speed class and terrain")
    if count("modifiers", "id IN ('night_running','overloaded','damaged_rig','headwind','tailwind','wind_shear')") < 4:
        gap(d, "medium", "thin piloting modifiers",
            "driving has almost no situational modifiers",
            "terrain, load, damage, visibility, night running")
    if not has_table("vehicle_upgrades"):
        gap(d, "medium", "no upgrade path",
            "a named vehicle is meant to be a character that improves; there is no way to improve it",
            "armour, mounts, range, cargo, speed upgrades with costs")


# ---------------------------------------------------------------- COMBAT
def check_combat():
    d = "combat"
    if not has_table("group_rules") or not has_table("morale"):
        gap(d, "high", "no group or party combat",
            "everything resolves one attacker against one target; a five-strong clan raid has no rules for morale, focus fire or being outnumbered",
            "outnumbering modifiers, morale checks, group initiative")
    if not count("modifiers", "id LIKE '%outnumber%' OR guidance LIKE '%outnumber%'"):
        gap(d, "high", "no outnumbering modifier",
            "the commonest tactical fact in a fight is not represented",
            "modifiers for being outnumbered and for having allies")
    if not has_table("armour"):
        gap(d, "medium", "armour is a bare number",
            "armour_typical exists per location but there are no wearable armour items with coverage and penalties",
            "armour items with coverage, value, weight and mobility cost")
    if not count("conditions", "id LIKE '%suppress%' OR id LIKE '%pinned%'"):
        gap(d, "medium", "no suppression",
            "being shot at without being hit has no mechanical effect",
            "suppressed and pinned conditions")
    if not has_table("cover_types"):
        gap(d, "low", "cover is per-roll only",
            "cover is chosen fresh each shot rather than being a position that is taken and lost",
            "track current cover as scene state")


# ---------------------------------------------------------------- HEALTH
def check_health():
    d = "health"
    if not has_table("fatigue_levels"):
        gap(d, "high", "no sleep or fatigue model",
            "sleep exists as a single rest command with no deprivation, no debt, no consequence for going without",
            "fatigue levels driven by hours awake, with penalties")
    if not count("need_levels", "need='thirst'") or not count("need_levels", "need='hunger'"):
        gap(d, "high", "no hunger or thirst",
            "water is stated to be the practical constraint on population and is not tracked for the character",
            "hunger and thirst clocks with real penalties")
    if not has_table("healing"):
        gap(d, "high", "no healing timeline",
            "wounds state a treatment and an untreated prognosis but nothing models recovery over days",
            "healing rates by severity, treatment quality and rest")
    if not count("conditions", "id LIKE '%infect%'") :
        gap(d, "medium", "infection undefined", "Ashlands wounds are said to foul fast", "infection progression")
    if not count("items", "id LIKE '%medic%' OR id LIKE '%bandage%' OR id LIKE '%antisep%'"):
        gap(d, "high", "no medical supplies",
            "treatment difficulties are defined but the items required to attempt them do not exist",
            "bandages, antiseptic, tourniquet, splint, surgical kit, with prices")
    if not count("items", "id LIKE '%water%' OR id LIKE '%ration%'"):
        gap(d, "medium", "no food or water items", "survival is central and unequipped", "rations and water by the day")


# ---------------------------------------------------------------- EXPLORATION
def check_exploration():
    d = "exploration"
    if not has_table("travel_steps"):
        gap(d, "medium", "travel is a single roll",
            "crossing four days of Ashlands produces one encounter roll rather than a journey",
            "a per-day travel procedure: navigation, supplies, weather, encounter")
    if not count("skills", "id LIKE '%navigat%'"):
        gap(d, "medium", "no navigation skill",
            "charts are the most valuable commodity in the world and no skill reads them under pressure",
            "navigation, or extend lore_reading with route contexts")
    if not has_table("discoveries"):
        gap(d, "low", "no discovery record",
            "nothing distinguishes a place the player has found from one they have not",
            "a discovered flag per place with the day found")
    if not count("conditions", "id='lost'"):
        gap(d, "low", "being lost has no mechanics", "no penalty or procedure for losing the route", "a lost condition")


# ---------------------------------------------------------------- GROUPS
def check_groups():
    d = "groups"
    if not has_table("party"):
        gap(d, "high", "no party or companions",
            "the player travels alone by necessity; there is no way to record a companion, their state or their loyalty",
            "a party table with hp, morale, loyalty and skills")
    if not has_table("clan_state"):
        gap(d, "medium", "clans have no strength model",
            "the Cinderkin are described as roughly forty and hunting, but nothing tracks losses, morale or pursuit distance",
            "clan strength, morale and pursuit tracking")
    if not count("modifiers", "id LIKE '%allies%' OR id LIKE '%alone%'"):
        gap(d, "medium", "no allies modifier", "fighting with help is not different from fighting alone", "ally support modifiers")
    if not has_table("reputation_events"):
        gap(d, "low", "reputation has no history",
            "faction standing is a single number with no record of what moved it",
            "log reputation changes with their cause")


# ---------------------------------------------------------------- CITIES
def check_cities():
    d = "cities"
    if not has_table("city_state"):
        gap(d, "high", "cities are static entries",
            "cities are described as moving, hunting and being eaten, but nothing tracks position, course, hunger or current prey",
            "city_state with course, speed, hunger and target")
    if not has_table("districts"):
        gap(d, "medium", "no interior locations",
            "a Devourer has a documented anatomy of decks but the player cannot be in one of them",
            "districts per city with what can be done there")
    if not count("modifiers", "guidance LIKE '%deck%' OR id LIKE '%enclosed%'") > 0:
        gap(d, "low", "no interior modifiers", "fighting inside a city is not different from fighting outside", "deck and corridor modifiers")
    if not has_table("city_services"):
        gap(d, "medium", "no services",
            "markets exist for four places; there is no general model of what a settlement offers",
            "services by city class: repair, medical, berth, water, law")


# ---------------------------------------------------------------- STATUS EFFECTS
def check_status():
    d = "status effects"
    n = count("conditions")
    if n < 20:
        gap(d, "medium", f"only {n} conditions",
            "no exposure, no poisoning, no blindness from flash, no deafness, no drowning",
            "expand the condition set to cover environment and vehicle hazards")
    if not has_table("condition_rules"):
        gap(d, "medium", "no stacking rules",
            "nothing says what happens when a character is exhausted and bleeding and concussed at once",
            "stacking and cap rules for conditions")
    if not has_table("condition_progression"):
        gap(d, "high", "conditions do not progress",
            "an untreated wound has an untreated prognosis in prose but nothing advances it as days pass",
            "progression steps per condition, advanced by the day command")


def check_commands():
    """A table nobody can reach is not a feature. Verify the command surface."""
    import subprocess, json as _json
    d = "command surface"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src")
    for cmd, label in ((["vitals"], "survival state"), (["sleep", "--hours", "8"], "sleep"),
                       (["group", "--enemies", "3"], "group combat"),
                       (["flight"], "flight reference"), (["rig"], "owned vehicle"),
                       (["party"], "party and clans"), (["city"], "cities in motion"),
                       (["elapse", "--hours", "1"], "time passing")):
        r = subprocess.run([sys.executable, "-m", "wandering_age.api", *cmd],
                           capture_output=True, text=True, cwd=ROOT, env=env)
        try:
            ok = _json.loads(r.stdout).get("ok")
        except Exception:
            ok = False
        if not ok:
            gap(d, "high", f"{label} has no working command",
                f"`wa api {' '.join(cmd)}` does not return a usable result",
                "wire the domain into the API")


DOMAINS = {"commands": check_commands, "flight": check_flight, "vehicles": check_vehicles, "combat": check_combat,
           "health": check_health, "exploration": check_exploration, "groups": check_groups,
           "cities": check_cities, "status": check_status}

only = None
if "--domain" in sys.argv:
    only = sys.argv[sys.argv.index("--domain") + 1]

for name, fn in DOMAINS.items():
    if only and only not in name:
        continue
    fn()

order = {"high": 0, "medium": 1, "low": 2}
REPORT.sort(key=lambda g: (order[g["severity"]], g["domain"]))

print("\nDOMAIN COVERAGE ANALYSIS")
print("=" * 74)
by_domain = {}
for g in REPORT:
    by_domain.setdefault(g["domain"], []).append(g)

for domain in sorted(by_domain, key=lambda d: -sum(1 for g in by_domain[d] if g["severity"] == "high")):
    gs = by_domain[domain]
    highs = sum(1 for g in gs if g["severity"] == "high")
    print(f"\n{domain.upper()}  ({len(gs)} gaps, {highs} serious)")
    for g in gs:
        mark = {"high": "!!", "medium": " !", "low": "  "}[g["severity"]]
        print(f"  {mark} {g['what']}")
        print(f"       {g['why']}")
        print(f"       fix: {g['fix']}")

print("\n" + "=" * 74)
tot = {s: sum(1 for g in REPORT if g["severity"] == s) for s in ("high", "medium", "low")}
print(f"{len(REPORT)} gaps: {tot['high']} serious, {tot['medium']} moderate, {tot['low']} minor")
con.close()
