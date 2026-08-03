#!/usr/bin/env python3
"""Expansion 7.0 - backport of fixes made during play.

Two classes of change were applied to a live campaign and never written into the
migration chain, so a world rebuilt from scratch failed the audit while the campaign
passed it. That divergence is the thing this migration exists to prevent.

  1. NPC locations were prose. They are now references to a real place, with the
     descriptive part moved to loc_detail.
  2. Three anatomical sub-locations pointed at wounds that had only ever been created
     at runtime through the forge.
"""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB   # honours --db and WANDERING_AGE_DB

con = sqlite3.connect(DB)
c = con.cursor()

# ---- 1. npcs: a place reference plus a human description -------------------
cols = [r[1] for r in c.execute("PRAGMA table_info(npcs)")]
if "loc_detail" not in cols:
    c.execute("ALTER TABLE npcs ADD COLUMN loc_detail TEXT")

for npc_id, loc, detail in [
    ("vell", "cloudsea", "aboard the Cinderlark"),
    ("wick", "tallow_run", "the rise above the port, where he fell"),
    ("cinderkin_clan", "ashflats", "following Cragmaw's wake"),
    ("skiff_captain", "cloudsea", "airborne, fled Tallow Run"),
    ("harrow", "gutterlight", "keeps a vault behind the market"),
]:
    c.execute("UPDATE npcs SET loc=?, loc_detail=? WHERE id=?", (loc, detail, npc_id))

# ---- 2. wounds referenced by sub-locations but never defined ---------------
c.executemany("INSERT OR REPLACE INTO wounds VALUES(?,?,?,?,?,?,?,?,?)", [
    ("pelvis_shatter", "pelvis", "any", "catastrophic", 5,
     "Cannot stand; the pelvis is a blood sponge",
     "5 HP/round",
     "Binder and DC 16; surgery beyond most",
     "Death in 5-15 minutes"),
    ("shin_break", "shin", "blunt", "moderate", 1,
     "Bone through the boot",
     "cannot run",
     "Splint DC 12; 8 weeks",
     "Infection near-certain in ash"),
    ("foot_crush", "foot", "blunt", "moderate", 1,
     "Every step is a decision",
     "-2 all movement",
     "Bind and stay off it",
     "Rot if you keep walking on it"),
])

# ---- 3. pressure-pearls were traded but never defined as an item -----------
c.execute("INSERT OR REPLACE INTO items VALUES('pressure_pearl','trade','-',"
          "'Undersea barter currency. Grown, not mined; nobody surface-side knows how.','50')")
c.execute("INSERT OR REPLACE INTO prices VALUES('pressure_pearl','50')")

# ---- 4. cultures need positions on killing the helpless --------------------
c.executemany("INSERT OR REPLACE INTO conscience_weights VALUES('culture',?,'kill_helpless',?,?)", [
    ("rooted", 2.5, "There is no circumstance in which this is anything but murder."),
    ("corsair", 2.8, "The articles make no distinction between a prisoner and the surrendered."),
    ("cinderkin", 1.6, "Outside the clan it is work, but the helpless are owed a clean end and a name."),
    ("penal", 0.5, "Inside, it was Tuesday."),
    ("technocrat_born", 0.7, "An untidy resolution of a systemic problem."),
    ("gut_born", 0.9, "You have seen the yards do worse to the living."),
    ("guild_raised", 1.4, "Off-contract and unwitnessed - a scandal as much as a sin."),
    ("skyborn", 1.5, "There is no altitude that excuses this one."),
    ("deep_born", 2.6, "Subtraction from a finite whole, performed on someone who could not object."),
])

# ---- 5. a spinal hit kills by immobility, not blood loss -------------------
c.execute("""UPDATE wounds SET severity='crippling',
             immediate='Legs simply stop. No pain from below the injury.',
             ongoing='paralysed below the level of injury; no bleeding rate - this kills by immobility',
             untreated='Permanent. In the Ashlands, immobility is usually fatal within days.'
             WHERE id='spine_hit'""")

# ---- 6. every act needs a habituation row, or the conscience engine breaks --
c.execute("INSERT OR IGNORE INTO habituation(act,count,current_mult) "
          "SELECT id,0,1.0 FROM acts WHERE id NOT IN (SELECT act FROM habituation)")

# ---- 7. every skill needs a rank row ---------------------------------------
c.execute("INSERT OR IGNORE INTO skill_ranks(skill,rank) "
          "SELECT id,0 FROM skills WHERE id NOT IN (SELECT skill FROM skill_ranks)")

con.commit()
print("  npcs normalised, 3 wounds defined, 9 teachings added, derived rows filled")
con.close()
