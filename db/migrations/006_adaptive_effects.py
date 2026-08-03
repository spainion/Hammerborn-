#!/usr/bin/env python3
"""Expansion 6.0 - adaptive adjudication.

Three problems this fixes:
  1. Traits, bloodlines and upbringings were prose. They never reached a roll.
     Now they carry machine-readable effects that apply themselves in the right context.
  2. A game master had to know modifier ids. Now every modifier carries trigger phrases,
     so a scene described in plain language resolves to the right modifiers.
  3. Repeated ad hoc rulings vanished. Now they are counted and promoted.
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
-- what a trait, bloodline, upbringing or condition actually does to a roll
CREATE TABLE IF NOT EXISTS effects(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_type TEXT,          -- trait | bloodline | upbringing | formative | culture | condition
  source_id   TEXT,
  applies_to  TEXT,          -- skill id, 'ranged', 'melee', 'any', or a category
  context     TEXT,          -- NULL, or a condition key the engine can evaluate
  value       INTEGER,
  note        TEXT);

-- natural-language cues that map a described scene onto modifier ids
CREATE TABLE IF NOT EXISTS modifier_cues(
  modifier TEXT, phrase TEXT, weight REAL DEFAULT 1.0,
  PRIMARY KEY(modifier, phrase));

-- conditions the engine can evaluate itself at roll time
CREATE TABLE IF NOT EXISTS context_rules(
  key TEXT PRIMARY KEY, description TEXT, sql_test TEXT);

-- ad hoc rulings, counted so repeats can be promoted into the library
CREATE TABLE IF NOT EXISTS adhoc_log(
  phrase TEXT PRIMARY KEY, value INTEGER, uses INTEGER DEFAULT 1,
  first_day INTEGER, last_day INTEGER);
""")

# ------------------------------------------------------------------ EFFECTS
# Traits from the existing table, translated into things that actually modify rolls.
effects = [
 ("trait", "technomancer", "aetherics", None, 3, "Reads a live core by touch"),
 ("trait", "technomancer", "engineering", "touching_machinery", 2, "Diagnosis by vibration signature"),
 ("trait", "iron_will", "any", "resisting_madness", 3, "Holds when others come apart"),
 ("trait", "iron_will", "any", "intimidated", 3, "Does not flinch"),
 ("trait", "enhanced_reflexes", "any", "initiative", 2, "First to move"),
 ("trait", "enhanced_reflexes", "any", "dodging", 2, "Gets out of the way"),
 ("trait", "enhanced_reflexes", "engineering", "patient_work", -1, "Too jumpy for fine work"),
 ("trait", "stealth_master", "stealth", None, 3, "Moves unheard"),
 ("trait", "stealth_master", "intimidate", None, -1, "Poor at open confrontation"),
 ("trait", "aetheric_insight", "aetherics", None, 2, "Sees the shimmer at distance"),
 ("trait", "aetheric_insight", "perception", "in_storm", -1, "Migraines in a storm"),
 ("trait", "sky_raider", "brawl", "boarding", 3, "Bred to the boarding action"),
 ("trait", "sky_raider", "piloting", "rigging", 3, "At home on a line"),
 ("trait", "mechanical_savant", "engineering", None, 3, "Repairs at speed"),
 ("trait", "pyro_engineer", "engineering", "fire_or_demolition", 3, "Knows what burns and how fast"),
 ("trait", "frail_lungs", "any", "exertion_round_3", -3, "Sky-lungs give out in a long fight"),
 ("trait", "frail_lungs", "survival", "in_ashlands", -2, "The air costs more"),

 # bloodlines
 ("bloodline", "thin_lung", "aetherics", None, 1, "Heritable resonator sensitivity"),
 ("bloodline", "thin_lung", "any", "exertion_round_3", -3, "Endurance capped by ancestry"),
 ("bloodline", "engine_blood", "steamcraft", None, 2, "Twelve generations of stokers"),
 ("bloodline", "engine_blood", "perception", "hearing", -2, "Deafened by inheritance"),
 ("bloodline", "ash_walker", "survival", "in_ashlands", 2, "Bodies half-adapted to the poison"),
 ("bloodline", "ash_walker", "any", "enclosed_deck", -2, "Cities feel like a trap"),
 ("bloodline", "patent_line", "negotiate", "with_technocrats", 3, "The name is on the machinery"),
 ("bloodline", "drowned_stock", "survival", "underwater", 3, "Spleen and haemoglobin of a diver"),
 ("bloodline", "drowned_stock", "perception", "in_daylight", -1, "Surface light hurts"),
 ("bloodline", "wyrm_get", "lore_reading", "underground", 2, "Drilled on direction from infancy"),
 ("bloodline", "wyrm_get", "any", "open_sky_first_round", -1, "Vertigo under an open sky"),

 # upbringings
 ("upbringing", "apprenticed", "engineering", None, 1, "Placed with a master young"),
 ("upbringing", "orphaned_yards", "scavenge", None, 2, "Yard foundling"),
 ("upbringing", "orphaned_yards", "negotiate", None, -1, "Never learned the words"),
 ("upbringing", "crewed", "piloting", None, 2, "Raised on a working hull"),
 ("upbringing", "clan_raised", "survival", None, 2, "Reads ash like a page"),
 ("upbringing", "clan_raised", "perception", "tracking", 2, "Knows what the ground says"),
 ("upbringing", "crown_schooled", "lore_reading", None, 2, "Tutors and patent courts"),
 ("upbringing", "crown_schooled", "negotiate", None, 2, "Trained to the ledger"),
 ("upbringing", "shrine_raised", "any", "resisting_madness", 2, "Pressure-priests taught steadiness"),
 ("upbringing", "conscripted", "brawl", None, 2, "Drilled for exactly this"),
 ("upbringing", "sheltered", "lore_reading", None, 1, "Books instead of weather"),
 ("upbringing", "sheltered", "any", "first_violence", -2, "Nothing prepared them"),

 # formative events
 ("formative", "city_eaten", "negotiate", "with_technocrats", -2, "Cannot keep the hatred out of it"),
 ("formative", "betrayed_by_kin", "perception", "detecting_deception", 2, "Checks the door twice"),
 ("formative", "survived_alone", "survival", None, 2, "Learned it the hard way"),
 ("formative", "survived_alone", "negotiate", None, -1, "Out of practice with people"),
 ("formative", "killed_young", "any", "first_violence", 3, "That threshold was crossed long ago"),
 ("formative", "saw_rootstead", "negotiate", "with_rooted", 3, "They treat you as blessed"),
]
# idempotent: a migration must be safe to re-run
c.execute("CREATE UNIQUE INDEX IF NOT EXISTS effects_unique "
          "ON effects(source_type, source_id, applies_to, IFNULL(context,''))")
c.executemany("INSERT OR REPLACE INTO effects(source_type,source_id,applies_to,context,value,note) "
              "VALUES(?,?,?,?,?,?)", effects)

# ------------------------------------------------------------------ CONTEXT RULES
# Conditions the engine can test against live state, so the game master need not remember.
c.executemany("INSERT OR REPLACE INTO context_rules VALUES(?,?,?)", [
 ("exertion_round_3", "Third round or later of sustained physical effort",
  "SELECT CAST(value AS INT)>=3 FROM combat_clock WHERE key='round'"),
 ("in_ashlands", "Currently on the poisoned surface",
  "SELECT lower(value) LIKE '%ashland%' OR lower(value) LIKE '%ash flat%' FROM save WHERE key='location'"),
 ("in_storm", "An ash-storm or black-fall is running", None),
 ("resisting_madness", "A will check against sanity loss or hallucination", None),
 ("first_violence", "The character's first act of violence",
  "SELECT COALESCE(SUM(count),0)=0 FROM habituation WHERE act LIKE 'kill%'"),
 ("touching_machinery", "Hands on a live aether core or engine", None),
 ("initiative", "Determining who acts first", None),
 ("dodging", "Avoiding an incoming attack", None),
 ("patient_work", "Fine, slow, careful work", None),
 ("boarding", "A boarding action between hulls", None),
 ("rigging", "Working lines, masts or gantries aloft", None),
 ("fire_or_demolition", "Deliberate use of fire, fuel or charges", None),
 ("hearing", "The check depends on hearing something", None),
 ("enclosed_deck", "Inside a sealed or windowless deck", None),
 ("with_technocrats", "Dealing with Technocrat officials", None),
 ("with_rooted", "Dealing with the Rooted", None),
 ("underwater", "Submerged", None),
 ("in_daylight", "Open surface daylight", None),
 ("underground", "Below the ash", None),
 ("open_sky_first_round", "First round after emerging under open sky", None),
 ("tracking", "Following a trail", None),
 ("detecting_deception", "Judging whether someone is lying", None),
 ("intimidated", "Someone is trying to frighten the character", None),
])

# ------------------------------------------------------------------ CUES
# Phrases a game master might actually write, mapped to modifier ids.
cues = {
 "aimed_2s": ["took aim", "steadied", "lined up", "sighted", "aimed briefly", "two seconds"],
 "aimed_5s": ["careful aim", "took his time", "deliberate shot", "settled the sights", "long aim"],
 "snap": ["snap shot", "fired from the hip", "hurried shot", "as it came up", "reflexive shot", "no time to aim"],
 "braced": ["braced", "rested on", "propped", "against the rail", "bipod", "steadied on cover"],
 "prone": ["prone", "lying flat", "on his belly", "flat on the deck"],
 "moving_walk": ["while walking", "on the move", "advancing"],
 "moving_run": ["while running", "at a sprint", "as i ran", "while sprinting"],
 "from_vehicle": ["from the crawler", "from a moving", "from the cab", "from the rig", "from the deck of"],
 "off_hand": ["off hand", "wrong hand", "left-handed", "weak hand"],
 "two_targets": ["two of them", "both of them", "split attention", "two threats"],
 "target_still": ["standing still", "unmoving", "stationary", "frozen"],
 "target_running": ["running", "sprinting", "fleeing", "bolting", "a man running",
                    "running away", "him running"],
 "target_evading": ["dodging", "weaving", "using cover", "ducking", "evading", "zigzag"],
 "target_prone": ["lying down", "on the ground", "prone target", "flat"],
 "target_grappled": ["grappled", "held", "pinned", "in a hold"],
 "target_unaware": ["unaware", "back turned", "did not see", "hasn't noticed", "unsuspecting", "asleep"],
 "target_wounded": ["already wounded", "bleeding", "hurt", "limping"],
 "cover_partial": ["behind crates", "half behind", "partial cover", "behind a barrel", "waist-high"],
 "cover_heavy": ["only his head", "heavy cover", "behind a wall", "barely exposed", "head and shoulders"],
 "cover_firing_slit": ["firing slit", "gun port", "through a gap", "murder hole"],
 "cover_soft": ["behind a tarp", "through smoke", "in the haze", "obscured"],
 "light_dim": ["dusk", "lamplight", "dim", "gloom", "half-light", "twilight", "engine glow"],
 "light_dark": ["pitch dark", "no light", "blackness", "utter dark", "blind"],
 "ash_haze": ["ash haze", "grey air", "dust in the air", "hazy"],
 "dust_squall": ["dust squall", "grit", "blowing dust", "squall"],
 "storm": ["ash-storm", "in the storm", "black-fall", "the scour"],
 "footing_loose": ["deep ash", "loose scree", "spoil", "shifting ground", "sand"],
 "footing_treacherous": ["ice", "slick", "wet brass", "rime", "slippery"],
 "deck_pitching": ["pitching deck", "hard turn", "rough air", "the hull lurched", "listing"],
 "confined": ["cramped", "narrow corridor", "no room to swing", "tight space", "crawlspace"],
 "exhausted": ["exhausted", "no sleep", "worn out", "spent"],
 "winded_frail": ["out of breath", "gasping", "lungs burning", "winded"],
 "bleeding_badly": ["bleeding badly", "losing blood", "blood soaking"],
 "filter_failing": ["filter failing", "bad air", "can't breathe", "hypoxic", "cartridge spent"],
 "drugged_numb": ["drugged", "numb", "feels nothing", "medicated"],
 "fear_unblooded": ["first fight", "terrified", "never done this", "unblooded"],
 "higher_ground": ["from the gantry", "above them", "higher ground", "from the roof", "looking down"],
 "flanking": ["from the side", "flanking", "while distracted", "engaged with"],
 "ambush": ["ambush", "lying in wait", "prepared position", "walked into it", "trap"],
 "point_blank": ["point blank", "arm's reach", "muzzle against", "inches away", "close enough to touch"],
 "familiar_ground": ["own workshop", "familiar", "knows this deck", "home ground"],
 "proper_tools": ["proper tools", "full kit", "right tool", "workshop"],
 "improvised_tools": ["improvised", "makeshift", "with a blade and a prayer", "no proper tools", "bare hands"],
 "no_light": ["by feel", "in the dark", "without light", "blind work"],
 "assisted": ["with help", "someone holding", "second pair of hands", "assisted"],
 "rushed": ["rushed", "no time", "seconds to spare", "hurried", "under pressure"],
 "unhurried": ["all the time", "unhurried", "at leisure", "no rush", "safely"],
 "known_machine": ["knows this engine", "built it", "serviced before", "familiar machine", "own rig"],
 "unfamiliar_pattern": ["foreign build", "unfamiliar", "never seen this pattern", "wrong threads"],
}
cues.setdefault("target_unaware", []).extend(
    ["has not seen", "hasn't seen", "never saw me", "with his back to", "facing away"])
cues.setdefault("target_evading", []).append("jinking")
cues.setdefault("cover_heavy", []).extend(["behind the bulkhead", "behind iron"])
cues.setdefault("point_blank", []).extend(["muzzle to", "close enough to smell"])
cues.setdefault("confined", []).extend(["inside the crawler", "in the ducting"])
cues.setdefault("higher_ground", []).extend(["from the catwalk", "from above"])
cues.setdefault("exhausted", []).extend(["dead on my feet", "hours without rest"])
cues.setdefault("winded_frail", []).extend(["chest tight", "cannot get air"])
cues.setdefault("footing_treacherous", []).extend(["rime slick", "greasy deck"])
cues.setdefault("known_machine", []).extend(["my own engine", "i built this"])
cues.setdefault("assisted", []).extend(["while he holds", "someone steadying"])
cues.setdefault("moving_walk", []).append("as i walked")

rows = [(m, p.lower(), 1.0) for m, ps in cues.items() for p in ps]
# hyphenated phrases are also stored unhyphenated, because the matcher normalises punctuation
rows += [(m, p.lower().replace("-", " "), 1.0) for m, ps in cues.items() for p in ps if "-" in p]
# a cue removed here must not survive from an earlier run
c.execute("DELETE FROM modifier_cues WHERE modifier='moving_run' AND phrase='running'")
c.executemany("INSERT OR REPLACE INTO modifier_cues VALUES(?,?,?)", rows)

# a combat round counter so exertion rules can evaluate
c.execute("INSERT OR IGNORE INTO combat_clock VALUES('round','0')")

con.commit()
for t in ("effects", "modifier_cues", "context_rules", "adhoc_log"):
    print(f"  {t:16}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
con.close()
