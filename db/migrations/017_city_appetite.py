#!/usr/bin/env python3
"""Expansion 17 - a city's appetite, so the ordinary world has a driver instead of a constant.

Households and political bodies both read `city_state.hunger` and nothing ever wrote it,
so the only motion in the ordinary world came from `day % k` rules that aliased against
the index picking who acted: two of four households could never act on any day of any
campaign. Hunger now rises while a city pursues, falls when it reaches what it hunts, and
relaxes toward the appetite its own nature gives it — which is what this column is.
"""

import os
import sqlite3

DB = os.environ.get("WANDERING_AGE_DB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wandering_age.db")
con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys=ON")

columns = [r[1] for r in con.execute("PRAGMA table_info(city_state)")]
if "appetite" not in columns:
    con.execute("ALTER TABLE city_state ADD COLUMN appetite INTEGER DEFAULT 10")

# A Devourer is never sated for long; a market's need is the season's; a city holding a
# fixed circuit barely has one. This is where a city's hunger returns to between hunts.
con.executemany("UPDATE city_state SET appetite=? WHERE city=?", [
    (34, "Cragmaw"),
    (8, "Gutterlight"),
    (6, "Ironhaven"),
    (4, "The Auger"),
    (22, "The Many Mile"),
    (30, "Siltmarket"),
    (16, "Loomspire"),
])
con.commit()
print("expansion 17 applied: city appetite drives the ordinary world")
con.close()
