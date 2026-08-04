#!/usr/bin/env python3
"""Expansion 18 - the people the player is actually fighting, and whether they are still up.

`enemies` says a clan reaver has 16 hit points and flees at half strength. Nothing held
the hit points of *this* reaver, on *this* rise, so `shoot` resolved a wound against a
target with no sheet and told the game master to track it in narration. Every rule the
tables already carry - morale breaking at a third lost, a leader going down, tactics that
say when a band runs - was unreachable, because nothing knew who was standing.
"""

import os
import sqlite3

DB = os.environ.get("WANDERING_AGE_DB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wandering_age.db")
con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys=ON")
con.executescript("""
CREATE TABLE IF NOT EXISTS combatants(
  id TEXT PRIMARY KEY,
  enemy TEXT NOT NULL,
  name TEXT NOT NULL,
  side TEXT NOT NULL DEFAULT 'enemy' CHECK(side IN ('enemy','ally')),
  hp INTEGER NOT NULL CHECK(hp>=0),
  hp_max INTEGER NOT NULL CHECK(hp_max>0),
  armour INTEGER NOT NULL DEFAULT 0,
  morale INTEGER NOT NULL DEFAULT 10,
  leader INTEGER NOT NULL DEFAULT 0 CHECK(leader IN (0,1)),
  state TEXT NOT NULL DEFAULT 'standing' CHECK(state IN ('standing','down','fled')),
  note TEXT NOT NULL DEFAULT '',
  day_joined INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS idx_combatants_state ON combatants(state);
""")
con.commit()
print("expansion 18 applied: live combatants")
con.close()
