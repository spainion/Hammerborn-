#!/usr/bin/env python3
"""
grow.py - the dynamic layer. Because players do things the schema did not anticipate,
the GM (the model) writes new canon mid-session and the database absorbs it.

  grow.py act <id>|<name>|<category>|<weight>|<description>
        define a new morally-weighted act the moment a player invents one

  grow.py weigh <culture|bloodline|upbringing|formative> <id> <act> <mult> "<teaching>"
        teach a culture how to feel about an act

  grow.py wound <id>|<location>|<mechanism>|<severity>|<blood>|<immediate>|<ongoing>|<treatment>|<untreated>
  grow.py tech <id>|<faction>|<name>|<category>|<principle>|<effect>|<weakness>|<availability>|<omega>
  grow.py action <name>|<seconds>|<note>
        real-time cost for an improvised action

  grow.py ruling "<situation>" "<how it was resolved>"
        record a precedent so the same situation resolves consistently later

  grow.py culture <id>|<name>|<region>|<creed>|<killing_norm>|<sacred>|<forbidden>|<notes>
  grow.py npc / city / term       (delegated to wa.py equivalents)
  grow.py history [n]             what the world has grown recently
  grow.py precedents              rulings so far
"""
import sqlite3, sys

import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
                if os.path.basename(os.path.dirname(os.path.abspath(__file__))) in ("tools",)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import DB_PATH, OMEGA
con = sqlite3.connect(DB_PATH); con.row_factory = sqlite3.Row
def day():
    r = con.execute("SELECT value FROM save WHERE key='day'").fetchone(); return int(r[0]) if r else 1
def note(table, rid, rationale):
    con.execute("INSERT INTO growth_log(day,table_name,row_id,origin,rationale) VALUES(?,?,?,?,?)",
                (day(), table, rid, "gm-runtime", rationale)); con.commit()
def parts(s, n):
    p = s.split("|"); return p + [""] * (n - len(p))

def die(msg, hint=""):
    """Refuse a write rather than leave the world failing its own audit."""
    print(f"refused: {msg}", file=sys.stderr)
    if hint:
        print(f"  {hint}", file=sys.stderr)
    sys.exit(1)

def require(table, column, value, what):
    """A reference the audit enforces. Writing an unknown one corrupts the world silently."""
    if con.execute(f"SELECT 1 FROM {table} WHERE {column}=?", (value,)).fetchone():
        return
    valid = [str(r[0]) for r in con.execute(f"SELECT DISTINCT {column} FROM {table} ORDER BY 1")]
    die(f"unknown {what} '{value}'", "valid: " + ", ".join(valid[:30]))

def refuse_overwrite(table, column, value, what):
    """`INSERT OR REPLACE` over existing canon destroys it. Make it deliberate."""
    if REPLACE:
        return
    if con.execute(f"SELECT 1 FROM {table} WHERE {column}=?", (value,)).fetchone():
        die(f"{what} '{value}' already exists",
            "pass --replace to overwrite it deliberately, or choose another id. "
            f"Inspect it first: wa api lookup {value}")

a = sys.argv[1:]
REPLACE = "--replace" in a
a = [arg for arg in a if arg != "--replace"]
if not a:
    print(__doc__); sys.exit()
k = a[0]

if k == "act":
    p = parts(a[1], 5)
    refuse_overwrite("acts", "id", p[0], "act")
    con.execute("INSERT OR REPLACE INTO acts VALUES(?,?,?,?,?)", (p[0], p[1], p[2], int(p[3]), p[4]))
    con.execute("INSERT OR IGNORE INTO habituation VALUES(?,0,1.0)", (p[0],))
    con.commit(); note("acts", p[0], f"new act defined in play: {p[1]}")
    print(f"act '{p[0]}' defined at base weight {p[3]}. Cultures now need teachings; default is x1.00.")

elif k == "weigh":
    stype, sid, act, mult, teaching = a[1], a[2], a[3], float(a[4]), " ".join(a[5:])
    SOURCE_TABLES = {"culture": "cultures", "bloodline": "bloodlines",
                     "upbringing": "upbringings", "formative": "formative_events",
                     "trait": "traits"}
    if stype not in SOURCE_TABLES:
        die(f"unknown source type '{stype}'", "valid: " + ", ".join(sorted(SOURCE_TABLES)))
    require(SOURCE_TABLES[stype], "id", sid, stype)
    require("acts", "id", act, "act")
    con.execute("INSERT OR REPLACE INTO conscience_weights VALUES(?,?,?,?,?)", (stype, sid, act, mult, teaching))
    con.commit(); note("conscience_weights", f"{sid}/{act}", teaching)
    print(f"{stype} '{sid}' now weighs '{act}' at x{mult}: {teaching}")

elif k == "wound":
    p = parts(a[1], 9)
    refuse_overwrite("wounds", "id", p[0], "wound")
    require("anatomy", "location", p[1], "anatomical location")
    require("healing", "severity", p[3], "severity")
    con.execute("INSERT OR REPLACE INTO wounds VALUES(?,?,?,?,?,?,?,?,?)",
                (p[0], p[1], p[2], p[3], int(p[4] or 0), p[5], p[6], p[7], p[8]))
    con.commit(); note("wounds", p[0], "new trauma pattern encountered in play")
    print(f"wound '{p[0]}' added to the trauma table")

elif k == "tech":
    p = parts(a[1], 9)
    refuse_overwrite("faction_tech", "id", p[0], "technology")
    require("factions", "id", p[1], "faction")
    con.execute("INSERT OR REPLACE INTO faction_tech VALUES(?,?,?,?,?,?,?,?,?)", p)
    con.commit(); note("faction_tech", p[0], f"{p[1]} technology revealed in play")
    print(f"technology '{p[2]}' added to {p[1]}")

elif k == "action":
    p = parts(a[1], 3)
    refuse_overwrite("action_costs", "action", p[0], "action cost")
    con.execute("INSERT OR REPLACE INTO action_costs VALUES(?,?,?)", (p[0], float(p[1]), p[2]))
    con.commit(); note("action_costs", p[0], "improvised action timed")
    print(f"action '{p[0]}' costs {p[1]}s")

elif k == "culture":
    p = parts(a[1], 8)
    refuse_overwrite("cultures", "id", p[0], "culture")
    con.execute("INSERT OR REPLACE INTO cultures VALUES(?,?,?,?,?,?,?,?)", p)
    con.commit(); note("cultures", p[0], "culture encountered or invented in play")
    print(f"culture '{p[1]}' added")
    if not con.execute("SELECT 1 FROM voices WHERE scope='culture' AND scope_id=?", (p[0],)).fetchone():
        print(f"  incomplete: '{p[0]}' has no voice, so the world now fails 'culture with no voice "
              f"profile'.\n  Give it one before the next save:\n"
              f"    wa api forge define --table voices --data '{{\"id\":\"v_{p[0]}\","
              f"\"scope\":\"culture\",\"scope_id\":\"{p[0]}\",\"register\":\"...\"}}' --why '...'")
    if not con.execute("SELECT 1 FROM conscience_weights WHERE source_type='culture' AND source_id=?",
                       (p[0],)).fetchone():
        print(f"  a culture with no teachings feels every act exactly as everyone else does.\n"
              f"    wa grow weigh culture {p[0]} <act> <multiplier> \"<teaching>\"")

elif k == "ruling":
    con.execute("INSERT INTO precedents(situation,ruling,day) VALUES(?,?,?)", (a[1], a[2], day()))
    con.commit(); note("precedents", a[1][:24], "GM ruling recorded for consistency")
    print("precedent recorded. Future identical situations resolve the same way.")

elif k == "precedents":
    for r in con.execute("SELECT * FROM precedents ORDER BY day"):
        print(f"  d{r['day']}  {r['situation']}\n        -> {r['ruling']}")

elif k == "history":
    n = int(a[1]) if len(a) > 1 else 20
    for r in con.execute("SELECT * FROM growth_log ORDER BY ts DESC LIMIT ?", (n,)):
        print(f"  d{r['day']}  {r['table_name']:20} {r['row_id']:24} {r['rationale']}")

else:
    print(__doc__)
con.close()
