#!/usr/bin/env python3
"""Expansion 15 - unbounded per-skill practice and an append-only action record."""

import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))

from wandering_age.paths import DB_PATH as DB  # noqa: E402

con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys=ON")
con.executescript("""
CREATE TABLE IF NOT EXISTS skill_experience(
  skill TEXT PRIMARY KEY REFERENCES skills(id) ON DELETE CASCADE,
  xp INTEGER NOT NULL DEFAULT 0 CHECK(xp >= 0),
  attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
  successes INTEGER NOT NULL DEFAULT 0 CHECK(successes >= 0),
  failures INTEGER NOT NULL DEFAULT 0 CHECK(failures >= 0),
  criticals INTEGER NOT NULL DEFAULT 0 CHECK(criticals >= 0),
  fumbles INTEGER NOT NULL DEFAULT 0 CHECK(fumbles >= 0),
  last_action TEXT NOT NULL DEFAULT '',
  last_day INTEGER
);
CREATE TABLE IF NOT EXISTS action_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day INTEGER NOT NULL,
  action TEXT NOT NULL,
  skill TEXT NOT NULL REFERENCES skills(id),
  dc INTEGER NOT NULL,
  die INTEGER NOT NULL CHECK(die BETWEEN 1 AND 20),
  total INTEGER NOT NULL,
  outcome TEXT NOT NULL,
  xp_awarded INTEGER NOT NULL CHECK(xp_awarded >= 0),
  rank_before INTEGER NOT NULL,
  rank_after INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_action_history_skill_day
  ON action_history(skill, day, id);
""")
con.execute("INSERT OR IGNORE INTO skill_experience(skill) SELECT id FROM skills")
con.commit()
print("expansion 15 applied: per-action skill experience")
con.close()
