#!/usr/bin/env python3
"""Expansion 10.0 - the last four gaps.

Cover becomes a position that is taken and lost rather than a per-shot choice. Travel
becomes a per-day procedure rather than one roll for a four-day crossing. Places are
either found or not. And being lost has consequences, which in this world means running
out of filter-time while you work out where you are.
"""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB

con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
CREATE TABLE IF NOT EXISTS cover_state(
  who TEXT PRIMARY KEY, cover TEXT, quality TEXT, integrity INTEGER DEFAULT 3, note TEXT);
CREATE TABLE IF NOT EXISTS cover_types(
  id TEXT PRIMARY KEY, name TEXT, modifier INTEGER, stops TEXT, integrity INTEGER,
  degrades TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS travel_steps(
  step INTEGER PRIMARY KEY, name TEXT, procedure TEXT, skill TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS journeys(
  id INTEGER PRIMARY KEY AUTOINCREMENT, origin TEXT, dest TEXT, day_started INTEGER,
  days_total INTEGER, days_done INTEGER DEFAULT 0, status TEXT DEFAULT 'under way',
  events TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS discoveries(
  place TEXT PRIMARY KEY, day_found INTEGER, how TEXT, notes TEXT);
""")

# ---------------------------------------------------------------- COVER
c.executemany("INSERT OR REPLACE INTO cover_types VALUES(?,?,?,?,?,?,?)", [
 ("none", "Open ground", 0, "nothing", 0, "-", "Everyone can see you and most can reach you."),
 ("soft", "Tarp, crates, ash-haze", -1, "sight only", 2,
  "Degrades on any hit; stops nothing after the first burst.",
  "It hides you. It does not protect you, and people forget the difference."),
 ("wood_crate", "Packing crates, bedding, cargo", -2, "light rounds sometimes", 2,
  "One integrity per hit that passes through.",
  "Better than nothing, which is exactly how good it is."),
 ("partial_iron", "Plate, a rail, a doorframe", -2, "most ballistic", 4,
  "One integrity per two hits.",
  "Half the body behind something that will hold."),
 ("heavy_iron", "Bulkhead, tread-housing, engine block", -4, "everything short of a lance", 8,
  "One integrity per three hits; an aether-lance takes two.",
  "Only head and shoulders exposed, and the thing you are behind is a machine."),
 ("firing_slit", "Gun port, murder hole, hatch gap", -6, "everything", 10,
  "Effectively permanent unless the structure fails.",
  "You can be shot only by someone very good or very lucky."),
 ("hull_void", "Behind a hull's gas cells", -2, "nothing - and it is worse than nothing", 1,
  "A hit here vents lift, or ignites it.",
  "Taking cover behind hydrogen is a decision people make exactly once."),
])

# ---------------------------------------------------------------- TRAVEL
c.executemany("INSERT OR REPLACE INTO travel_steps VALUES(?,?,?,?,?)", [
 (1, "Weather", "Roll d20 on the weather table for the region and apply it for the day.",
  None, "Weather sets the difficulty of everything else that follows."),
 (2, "Navigation", "Navigation check. DC 9 on a known route with a chart, 13 by dead reckoning, "
     "17 uncharted. Failure means the lost condition and a day added.",
  "navigation", "A chart is worth more than a rifle because of this step."),
 (3, "Supplies", "Consume one day of rations and water per person; one filter per 48 hours "
     "in the Ashlands. Missing any of these advances the matching need clock.",
  None, "This is where journeys actually fail."),
 (4, "Vehicle", "If mounted: fuel and water burn by speed class and terrain. "
     "A damaged system needs a handling check at DC 11 or worsens.",
  "piloting", "Rigs break on the road, not in the garage."),
 (5, "Encounter", "Roll d20 on the region's encounter table. Disposition set by reputation.",
  None, "One roll per day, not one per journey."),
 (6, "Rest", "Camp or press on. Pressing on adds hours awake and skips recovery.",
  None, "The decision that kills most travellers is made here."),
])

# ---------------------------------------------------------------- LOST
c.executemany("INSERT OR REPLACE INTO conditions VALUES(?,?,?,?,?,?)", [
 ("lost", "Lost", "severe",
  "Each further day of travel has a 50% chance of adding another day. Filters and water "
  "burn regardless. -2 to navigation until a fix is made.",
  "until a position is fixed",
  "Navigation at DC 13 to fix a position, or reach a landmark, or buy a chart."),
 ("in_cover", "In cover", "beneficial",
  "Attacks against you take the cover modifier. Cover degrades as it is hit.",
  "until you move or it fails",
  "Moving out of cover is a choice; being driven out is not."),
])

# runtime state keys
for k, v in [("cover", "none"), ("journey", "")]:
    c.execute("INSERT OR IGNORE INTO save VALUES(?,?)", (k, v))

# discoveries: the places the campaign has actually visited so far
c.executemany("INSERT OR REPLACE INTO discoveries VALUES(?,?,?,?)", [
 ("Tallow Run", 4, "arrived by crawler as Cragmaw took it", "Destroyed. Cannot be revisited."),
 ("Cragmaw", 4, "seen from the ash; not boarded", "Course known. The Throat is the way aboard."),
 ("ashflats", 1, "landed in it", "The road of the Haul."),
 ("the_throat", 4, "learned of it from Wick", "Known but not visited."),
 ("Gutterlight", 1, "known by reputation from the charts", "Not yet visited."),
])

# navigation and travel modifiers
c.executemany("INSERT OR REPLACE INTO modifiers VALUES(?,?,?,?,?,?)", [
 ("has_chart", "equipment", 3, "skill", "A current Chartist chart for this route.", "yes"),
 ("stale_chart", "equipment", 1, "skill", "An old chart. The veins have moved since.", "yes"),
 ("no_chart", "equipment", -3, "skill", "Dead reckoning and hope.", "yes"),
 ("landmark_visible", "position", 2, "skill", "A city, a wreck, or a ridge you know.", "yes"),
 ("is_lost", "condition", -2, "any", "No fixed position. Every choice compounds.", "yes"),
 ("in_cover_mod", "cover", 0, "any", "Cover currently held; the value comes from the cover type.", "no"),
])
for m, p in [("has_chart", "with the chart"), ("no_chart", "no chart"), ("no_chart", "without a chart"),
             ("landmark_visible", "the ridge"), ("landmark_visible", "in sight of"),
             ("is_lost", "we are lost"), ("is_lost", "turned around")]:
    c.execute("INSERT OR REPLACE INTO modifier_cues(modifier,phrase,weight) VALUES(?,?,1.0)", (m, p))

con.commit()
for t in ("cover_types", "travel_steps", "discoveries"):
    print(f"  {t:16}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
con.close()
