#!/usr/bin/env python3
"""Expansion 5.0 - situational modifiers, weapon timing, and anatomical resolution.

Three additions:
  1. A modifier library the game master selects from, with guidance on when each applies,
     so adjudication is consistent instead of improvised.
  2. Weapons with cycle time, reload time, range bands and handling, so speed is a real
     property rather than flavour.
  3. Sub-locations under each body region with their own structures and consequences, plus
     a hit-distribution table for shots that are not called.
"""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB   # honours --db and WANDERING_AGE_DB

con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
CREATE TABLE IF NOT EXISTS modifiers(
  id TEXT PRIMARY KEY, category TEXT, value INTEGER, applies_to TEXT,
  guidance TEXT, stacks TEXT);
CREATE TABLE IF NOT EXISTS weapons(
  id TEXT PRIMARY KEY, name TEXT, class TEXT, damage TEXT, damage_type TEXT,
  cycle_seconds REAL, reload_seconds REAL, capacity TEXT, effective_m INTEGER,
  max_m INTEGER, handling INTEGER, armour_pierce INTEGER, notes TEXT, omega TEXT);
CREATE TABLE IF NOT EXISTS range_bands(
  band TEXT PRIMARY KEY, ratio TEXT, modifier INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS sub_locations(
  id TEXT PRIMARY KEY, parent TEXT, name TEXT, structures TEXT, size_mod INTEGER,
  armour_typical INTEGER, effect TEXT, wound_hint TEXT);
CREATE TABLE IF NOT EXISTS hit_distribution(
  aim TEXT, lo INTEGER, hi INTEGER, sub_location TEXT,
  PRIMARY KEY(aim, lo));
CREATE TABLE IF NOT EXISTS damage_types(
  id TEXT PRIMARY KEY, name TEXT, against_soft TEXT, against_armour TEXT, wound_bias TEXT);
""")

# ------------------------------------------------------------------ MODIFIERS
mods = [
 # --- shooter state
 ("aimed_2s", "aim", 1, "ranged", "Two seconds on the sight picture. Costs the time; ask the clock.", "with brace"),
 ("aimed_5s", "aim", 2, "ranged", "Five seconds, settled and deliberate. Rarely available in a fight.", "with brace"),
 ("snap", "aim", -4, "ranged", "Firing as the weapon comes up. Fast and wild.", "no"),
 ("braced", "posture", 2, "ranged", "Weapon rested on cover, a rail, or a bipod.", "with aim"),
 ("prone", "posture", 1, "ranged", "Steady, but slow to move and hard to see from.", "with brace"),
 ("moving_walk", "posture", -2, "ranged", "Firing while walking.", "no"),
 ("moving_run", "posture", -5, "ranged", "Firing while running. Mostly noise.", "no"),
 ("from_vehicle", "posture", -3, "ranged", "Firing from a moving rig over broken ground.", "with brace"),
 ("off_hand", "posture", -3, "any", "Wrong hand. Applies if the strong arm is wounded.", "yes"),
 ("two_targets", "focus", -3, "any", "Splitting attention between two threats.", "yes"),

 # --- target state
 ("target_still", "target", 2, "ranged", "Stationary and unaware.", "no"),
 ("target_walking", "target", 0, "ranged", "Ordinary movement. The baseline.", "no"),
 ("target_running", "target", -2, "ranged", "Running in a straight line.", "no"),
 ("target_evading", "target", -4, "ranged", "Actively dodging, using cover, changing pace.", "no"),
 ("target_prone", "target", -2, "ranged", "Lying flat. Smaller, but cannot move fast.", "yes"),
 ("target_grappled", "target", 3, "melee", "Held. Called shots become viable.", "yes"),
 ("target_unaware", "target", 4, "any", "Has not registered you. Called shots at full effect.", "yes"),
 ("target_wounded", "target", 2, "any", "Already hurt and slowing.", "yes"),

 # --- cover
 ("cover_none", "cover", 0, "ranged", "Open ground.", "no"),
 ("cover_partial", "cover", -2, "ranged", "Half the body behind something solid.", "no"),
 ("cover_heavy", "cover", -4, "ranged", "Only head and shoulders exposed.", "no"),
 ("cover_firing_slit", "cover", -6, "ranged", "A gap the width of a hand.", "no"),
 ("cover_soft", "cover", -1, "ranged", "Tarp, crates, ash-haze. Obscures but does not stop rounds.", "no"),

 # --- environment
 ("light_dim", "environment", -2, "any", "Dusk, lamplight, engine glow.", "yes"),
 ("light_dark", "environment", -5, "any", "Effectively blind beyond arm's reach.", "yes"),
 ("light_muzzle_flash", "environment", -3, "ranged", "Night-blinded by your own weapon.", "yes"),
 ("ash_haze", "environment", -2, "ranged", "Standard Ashlands visibility.", "yes"),
 ("dust_squall", "environment", -4, "ranged", "Grit in the eyes; the world reduced to shapes.", "yes"),
 ("storm", "environment", -6, "any", "Ash-storm. Nobody should be fighting in this.", "yes"),
 ("footing_loose", "environment", -2, "melee", "Deep ash, scree, spoil.", "yes"),
 ("footing_treacherous", "environment", -4, "any", "Ice, wet brass, a moving deck plate.", "yes"),
 ("deck_pitching", "environment", -3, "any", "A hull under way in rough air or a hard turn.", "yes"),
 ("confined", "environment", -2, "melee", "No room to swing. Long weapons suffer worst.", "yes"),

 # --- condition of the actor
 ("exhausted", "condition", -2, "any", "No rest, or hard exertion beyond your endurance.", "yes"),
 ("winded_frail", "condition", -3, "any", "Frail lungs after exertion. Applies from round three of any fight.", "yes"),
 ("bleeding_badly", "condition", -3, "any", "Open wound above 3 blood per round.", "yes"),
 ("filter_failing", "condition", -4, "any", "Hypoxic. Judgement goes before the body does.", "yes"),
 ("drugged_numb", "condition", -3, "ranged", "Pain gone, fine control with it.", "yes"),
 ("fear_unblooded", "condition", -2, "any", "First real fight, or first time facing this.", "no"),

 # --- advantage
 ("higher_ground", "position", 1, "any", "Above them: gantry, roof, tread-housing.", "yes"),
 ("flanking", "position", 2, "melee", "They are engaged with someone else.", "yes"),
 ("ambush", "position", 4, "any", "Prepared position, they walked into it.", "no"),
 ("point_blank", "position", 2, "ranged", "Within two metres. Hard to miss, easy to be grabbed.", "yes"),
 ("familiar_ground", "position", 1, "any", "Your own deck, your own workshop.", "yes"),

 # --- tools and knowledge
 ("proper_tools", "equipment", 2, "skill", "The right tool for the job, in good order.", "yes"),
 ("improvised_tools", "equipment", -3, "skill", "Making do. Doubles the time as well.", "yes"),
 ("no_light", "equipment", -4, "skill", "Working by feel.", "yes"),
 ("assisted", "equipment", 2, "skill", "A competent second pair of hands.", "yes"),
 ("rushed", "equipment", -3, "skill", "Half the time it should take.", "yes"),
 ("unhurried", "equipment", 2, "skill", "All the time in the world, and safety.", "yes"),
 ("known_machine", "equipment", 3, "skill", "You built it, or you have serviced this one before.", "yes"),
 ("unfamiliar_pattern", "equipment", -2, "skill", "Foreign build, unlabelled, wrong threads.", "yes"),
]
c.executemany("INSERT OR REPLACE INTO modifiers VALUES(?,?,?,?,?,?)", mods)

# ------------------------------------------------------------------ RANGE BANDS
c.executemany("INSERT OR REPLACE INTO range_bands VALUES(?,?,?,?)", [
 ("point_blank", "under 2m", 2, "Close enough to be grabbed. Long weapons are a liability."),
 ("close", "to 1/4 effective", 1, "Comfortable."),
 ("effective", "to effective range", 0, "What the weapon is designed for."),
 ("long", "to 2x effective", -3, "Sights and breathing start to matter."),
 ("extreme", "to max range", -6, "Aimed hope."),
 ("beyond", "past max", -99, "Not possible; the round will not reach."),
])

# ------------------------------------------------------------------ WEAPONS
weapons = [
 ("slug_revolver", "Slug-revolver", "sidearm", "2d6", "ballistic",
  1.2, 6.0, "6", 25, 60, 0, 1,
  "Brass frame, six chambers, hand-loaded. Fast to bring up, slow to fill.", "60-120"),
 ("guild_pistol", "Guild-proofed pistol", "sidearm", "2d6", "ballistic",
  1.0, 4.0, "8 clip", 30, 70, 1, 1,
  "Stamped, interchangeable parts, clip-fed. Traceable on the Guild register.", "150"),
 ("scattergun", "Scattergun", "long", "3d6 close / 1d6 far", "ballistic",
  1.6, 7.0, "2", 12, 35, -1, 0,
  "Devastating inside a compartment. Spread forgives a poor sight picture: ignore up to 2 points of aim penalty.", "150"),
 ("slug_rifle", "Slug-rifle", "long", "3d6", "ballistic",
  2.2, 4.5, "5", 180, 500, 1, 2,
  "The reason gantry watch exists. Useless in a corridor.", "200"),
 ("steam_harpoon", "Steam harpoon-gun", "heavy", "3d6", "impaling",
  3.0, 8.0, "1", 30, 60, -2, 2,
  "One shot, then a crank. Doubles as a terrain tool: it will drop a tower.", "180"),
 ("aether_lance", "Aether-lance", "heavy", "4d6", "energy",
  3.0, 0.0, "12 per cell", 120, 300, -1, 3,
  "Coilgun; the three-second cycle is thermal, not mechanical. A warped coil is scrap.", "900"),
 ("salvage_blade", "Salvage-blade", "melee", "1d6+STR", "cutting",
  1.4, 0.0, "-", 1, 1, 1, 0,
  "Every scavenger carries one. Silent, and it never runs empty.", "25"),
 ("scrap_hook", "Scrap-hook", "melee", "1d8", "hooking",
  1.8, 0.0, "-", 2, 2, 0, 0,
  "Gleaner tool. Will pull a rider off a moving rig.", "15"),
 ("boarding_axe", "Boarding axe", "melee", "2d6", "cleaving",
  2.0, 0.0, "-", 1, 1, -1, 1,
  "Corsair standard. Goes through a hatch as readily as a shoulder.", "70"),
 ("cudgel", "Cudgel", "melee", "1d6", "blunt",
  1.2, 0.0, "-", 1, 1, 1, 0,
  "Fast, non-lethal by default, deniable.", "8"),
 ("harpoon_line_gun", "Boarding harpoon and line", "heavy", "3d6", "impaling",
  3.5, 8.0, "1", 40, 90, -2, 1,
  "Attaches two hulls. Tells everyone in the sky where you are.", "180"),
]
c.executemany("INSERT OR REPLACE INTO weapons VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", weapons)

# ------------------------------------------------------------------ DAMAGE TYPES
c.executemany("INSERT OR REPLACE INTO damage_types VALUES(?,?,?,?,?)", [
 ("ballistic", "Ballistic", "Penetrates; wound channel worsens with range closed",
  "Reduced by armour value; pierce offsets it", "penetrating wounds, internal bleeding"),
 ("energy", "Aether discharge", "Cauterises as it penetrates - less bleeding, more shock",
  "Ignores most plate; pierce 3", "burns, cardiac disruption"),
 ("cutting", "Cutting", "Opens vessels; heavy external bleeding",
  "Turned by rigid plate, defeated by weave", "lacerations, tendon loss"),
 ("cleaving", "Cleaving", "Breaks bone through what it cuts",
  "Crushes light plate", "compound fracture, amputation"),
 ("impaling", "Impaling", "Deep narrow channel; pins the target to what is behind",
  "Excellent against plate", "organ puncture, pinning"),
 ("hooking", "Hooking", "Tears on withdrawal; drags the target",
  "Poor against plate", "avulsion, displacement"),
 ("blunt", "Blunt", "Transfers force without breaking skin",
  "Armour helps but concussion carries through", "fracture, concussion, internal injury"),
])

# ------------------------------------------------------------------ SUB-LOCATIONS
subs = [
 # head
 ("cranium", "skull", "Cranium", "frontal and parietal bone, brain", -4, 1,
  "Penetration is immediately fatal; a glance concusses", "skull_pen / skull_blunt"),
 ("temple_sub", "skull", "Temple", "thin bone, middle meningeal artery", -5, 0,
  "The thinnest bone in the skull. Bleeds inside where nobody can reach it", "skull_blunt"),
 ("orbit", "face", "Eye socket", "globe, optic nerve, orbital floor", -5, 0,
  "Blinds that side permanently. The socket also lets a point into the brain", "eye_loss"),
 ("mandible", "face", "Jaw", "mandible, teeth, tongue", -3, 0,
  "Speech and eating end. Airway threatened by swelling", "skull_blunt"),
 ("carotid", "throat", "Side of the neck", "carotid artery, jugular", -5, 0,
  "Fastest bleed in the body. Two to three minutes, and pressure barely helps", "throat_cut"),
 ("trachea", "throat", "Windpipe", "trachea, cricoid cartilage", -4, 0,
  "Suffocation with an intact body. A rebreather cannot help", "throat_shot"),
 ("cervical_spine", "throat", "Back of the neck", "cervical vertebrae, cord", -5, 1,
  "Instant and complete paralysis, or death", "spine_hit"),
 # torso
 ("heart_sub", "chest", "Centre chest", "heart, great vessels, sternum", -2, 2,
  "Consciousness for a few seconds at most", "heart_pen"),
 ("lung_left", "chest", "Left lung field", "lung, ribs, pleura", -1, 2,
  "Collapse on that side; drowning slowly in your own chest", "chest_pen"),
 ("lung_right", "chest", "Right lung field", "lung, ribs, liver dome", -1, 2,
  "As the left, and the liver is closer than people think", "chest_pen"),
 ("floating_ribs", "chest", "Lower ribs", "floating ribs, diaphragm", -1, 1,
  "Breathing becomes a decision you make each time", "rib_break"),
 ("liver_sub", "abdomen", "Right upper abdomen", "liver, gallbladder", -2, 1,
  "Enormous blood supply. Shock arrives fast and quietly", "liver_tear"),
 ("gut_sub", "abdomen", "Central abdomen", "small bowel, mesentery", -1, 1,
  "Survivable for days, then sepsis. The Ashlands guarantee it", "gut_shot"),
 ("kidney", "abdomen", "Flank", "kidney, renal artery", -3, 1,
  "Deep pain and a bleed nobody sees until they are grey", "gut_slash"),
 ("iliac", "pelvis", "Groin", "iliac artery, femoral head", -3, 0,
  "No tourniquet reaches it. Packing is the only chance", "pelvis_shatter"),
 ("lumbar_spine", "spine", "Lower back", "lumbar vertebrae, cord", -3, 1,
  "Legs stop working. In the ash that is usually the end", "spine_hit"),
 # limbs
 ("shoulder_joint", "upper_arm", "Shoulder", "humeral head, rotator cuff", -2, 1,
  "The arm hangs. It will never be right again", "brachial"),
 ("brachial_sub", "upper_arm", "Inner upper arm", "brachial artery, humerus", -3, 0,
  "A tourniquet works here. It is the difference between hurt and dead", "brachial"),
 ("forearm", "hand", "Forearm", "radius, ulna, flexor tendons", -2, 0,
  "Grip fails even if the hand is untouched", "hand_mangled"),
 ("hand_sub", "hand", "Hand", "metacarpals, tendons", -4, 0,
  "An engineer's career, ended in a second", "hand_mangled"),
 ("femoral_sub", "thigh", "Inner thigh", "femoral artery, femur", -2, 0,
  "Two to five minutes. A tourniquet at DC 12 saves it", "femoral"),
 ("femur_sub", "thigh", "Outer thigh", "femur shaft", -1, 0,
  "The strongest bone in the body. Breaking it means they are not walking out", "femur_break"),
 ("patella", "knee", "Kneecap", "patella, joint capsule", -4, 0,
  "The joint folds. Permanent without a deep-hold surgeon", "knee_destroyed"),
 ("tibia", "shin", "Shin", "tibia, anterior compartment", -2, 0,
  "Bone directly under skin. Breaks come through", "shin_break"),
 ("ankle_foot", "foot", "Ankle and foot", "tarsals, achilles", -4, 0,
  "Every step becomes a decision", "foot_crush"),
]
c.executemany("INSERT OR REPLACE INTO sub_locations VALUES(?,?,?,?,?,?,?,?)", subs)

# ------------------------------------------------------------------ HIT DISTRIBUTION
# d100 tables: where an uncalled shot actually lands, by what the shooter was aiming at.
dist = []
def band(aim, rows):
    lo = 1
    for sub, width in rows:
        dist.append((aim, lo, lo + width - 1, sub))
        lo += width

band("centre_mass", [("lung_right", 18), ("lung_left", 18), ("heart_sub", 10), ("floating_ribs", 12),
                     ("gut_sub", 14), ("liver_sub", 8), ("kidney", 4), ("shoulder_joint", 6),
                     ("brachial_sub", 4), ("carotid", 2), ("cranium", 2), ("femoral_sub", 2)])
band("head", [("cranium", 34), ("mandible", 18), ("orbit", 10), ("temple_sub", 10),
              ("carotid", 12), ("trachea", 8), ("cervical_spine", 4), ("shoulder_joint", 4)])
band("legs", [("femur_sub", 26), ("femoral_sub", 18), ("patella", 14), ("tibia", 22),
              ("ankle_foot", 12), ("iliac", 8)])
band("arms", [("forearm", 28), ("brachial_sub", 22), ("shoulder_joint", 26), ("hand_sub", 24)])
band("unaimed", [("lung_right", 12), ("lung_left", 12), ("gut_sub", 12), ("floating_ribs", 10),
                 ("femur_sub", 10), ("shoulder_joint", 8), ("forearm", 8), ("tibia", 6),
                 ("liver_sub", 5), ("heart_sub", 4), ("cranium", 4), ("mandible", 3),
                 ("carotid", 2), ("hand_sub", 2), ("patella", 2)])
# a unique key on (aim, lo) keeps this migration safe to re-run
c.execute("CREATE UNIQUE INDEX IF NOT EXISTS hit_distribution_key ON hit_distribution(aim, lo)")
c.executemany("INSERT OR REPLACE INTO hit_distribution VALUES(?,?,?,?)", dist)

con.commit()

for t in ("modifiers", "weapons", "sub_locations", "hit_distribution", "range_bands", "damage_types"):
    print(f"  {t:18}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
# verify the d100 tables are complete
for (aim,) in c.execute("SELECT DISTINCT aim FROM hit_distribution"):
    covered = set()
    for lo, hi in c.execute("SELECT lo,hi FROM hit_distribution WHERE aim=?", (aim,)):
        covered |= set(range(lo, hi + 1))
    gaps = sorted(set(range(1, 101)) - covered)
    print(f"  {aim:14} d100 coverage:", "complete" if not gaps else f"GAPS {gaps[:6]}")
con.close()
