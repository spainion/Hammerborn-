#!/usr/bin/env python3
"""
wa.py - The Wandering Age gameplay console.
Reads and writes wandering_age.db during play.

QUERY      wa.py look <text>            search everything
           wa.py city <name>            city record
           wa.py term <word>            glossary definition
           wa.py lore [category]        deep lore entries
           wa.py timeline               world history
           wa.py faction <id>           faction + relations
           wa.py npc [id]               NPC registry
           wa.py rules [category]       system rules
           wa.py price <item>           cost, adjusted for reputation
           wa.py status                 full character sheet + clocks

PLAY       wa.py roll <attr> [dc]       d20 + modifier vs DC
           wa.py check <dc>             flat d20
           wa.py encounter <table>      roll ashlands|cloudsea
           wa.py hurt <n> / heal <n>
           wa.py sanity <+/-n> [reason]
           wa.py morality <+/-n> [reason]
           wa.py omega <+/-n>
           wa.py day [n]                advance days, ticks all clocks
           wa.py move "<location>"
           wa.py log "<entry>"
           wa.py history [n]

WRITE      wa.py add-city "<name>|<family>|<class>|<souls>|<speed>|<faction>|<standing>|<note>"
           wa.py add-term "<term>|<category>|<definition>"
           wa.py add-lore "<id>|<category>|<title>|<body>"
           wa.py add-npc  "<id>|<name>|<status>|<loc>|<disposition>|<note>"
           wa.py add-rule "<category>|<rule>"
           wa.py add-hook "<id>|<hook>|<clock_days or ->"
           wa.py item <name> <qty> [note]      add/update inventory
           wa.py drop <name>
           wa.py threat <text> <urgency> | wa.py clear-threat <text>
           wa.py rep <faction> <+/-n>
           wa.py dump                          write wandering_age.sql
"""
import sqlite3, sys, random, os

import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
                if os.path.basename(os.path.dirname(os.path.abspath(__file__))) in ("tools",)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import DB_PATH, OMEGA
DB = DB_PATH
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
q = con.execute

def get(k):
    r = q("SELECT value FROM save WHERE key=?", (k,)).fetchone()
    return r[0] if r else None
def setv(k, v):
    q("INSERT INTO save VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
    con.commit()
def band(kind, val):
    r = q("SELECT name,effects FROM bands WHERE kind=? AND ? BETWEEN lo AND hi", (kind, val)).fetchone()
    return (r["name"], r["effects"]) if r else ("?", "")
def logit(entry):
    q("INSERT INTO log(day,entry) VALUES(?,?)", (int(get("day")), entry)); con.commit()
def rule(text): print("  " + text)

def cmd_status():
    hp, mx = get("hp"), get("hp_max")
    san, mor = int(get("sanity")), int(get("morality"))
    sb, se = band("sanity", san); mb, me = band("morality", mor)
    print(f"\n{get('character')}    day {get('day')}")
    print("-" * 66)
    print(f"  HP {hp}/{mx}    Sanity {san} [{sb}]    Morality {mor} [{mb}]    {get('omega')} Omega")
    print(f"  Sanity effect : {se}")
    print(f"  Morality effect: {me}")
    print(f"  Location: {get('location')}")
    print("\n  ATTRIBUTES")
    for r in q("SELECT * FROM attributes"):
        m = (r["score"] - 10) // 2
        print(f"    {r['attr']:20} {r['score']:>3}  {m:+d}")
    print("\n  CARRYING")
    for r in q("SELECT * FROM inventory"):
        print(f"    {r['item']:22} {r['qty']:<14} {r['note'] or ''}")
    print("\n  THREATS")
    for r in q("SELECT * FROM threats ORDER BY CASE urgency WHEN 'immediate' THEN 0 WHEN 'clock' THEN 1 ELSE 2 END"):
        print(f"    [{r['urgency']:>10}] {r['threat']}")
    print("\n  CLOCKS")
    for r in q("SELECT * FROM hooks WHERE resolved=0"):
        if r["clock_days"]:
            left = r["clock_days"] - r["elapsed"]
            print(f"    {r['id']:22} {left} days remaining")
        else:
            print(f"    {r['id']:22} (no clock)")
    print("\n  FACTION STANDING")
    for r in q("SELECT id,player_rep FROM factions ORDER BY player_rep"):
        print(f"    {r['id']:22} {r['player_rep']:+d}")
    print()

def cmd_look(text):
    t = f"%{text}%"; hits = 0
    for r in q("SELECT term,category,definition FROM terms WHERE term LIKE ? OR definition LIKE ?", (t, t)):
        print(f"\nTERM  {r['term']}  ({r['category']})\n  {r['definition']}"); hits += 1
    for r in q("SELECT * FROM cities WHERE name LIKE ? OR note LIKE ?", (t, t)):
        print(f"\nCITY  #{r['id']} {r['name']}  [{r['class']}, {r['family']}]"
              f"\n  souls {r['souls']}  speed {r['speed']}  {r['faction']}  ({r['standing']})\n  {r['note']}"); hits += 1
    for r in q("SELECT * FROM lore WHERE title LIKE ? OR body LIKE ?", (t, t)):
        print(f"\nLORE  {r['title']}  ({r['category']})\n  {r['body']}"); hits += 1
    for r in q("SELECT * FROM factions WHERE name LIKE ? OR structure LIKE ?", (t, t)):
        print(f"\nFACTION  {r['name']}\n  \"{r['creed']}\"\n  {r['structure']}"); hits += 1
    for r in q("SELECT * FROM npcs WHERE name LIKE ? OR note LIKE ?", (t, t)):
        print(f"\nNPC  {r['name']} [{r['status']}] {r['loc'] or ''}\n  {r['note']}"); hits += 1
    for r in q("SELECT * FROM timeline WHERE event LIKE ? OR detail LIKE ?", (t, t)):
        print(f"\nHISTORY  {r['year']}  {r['event']}\n  {r['detail']}"); hits += 1
    if not hits: print(f"nothing found for '{text}'")

def cmd_roll(attr, dc=None):
    r = q("SELECT score FROM attributes WHERE attr LIKE ?", (f"{attr}%",)).fetchone()
    if not r: print("no such attribute"); return
    mod = (r["score"] - 10) // 2
    d = random.randint(1, 20); tot = d + mod
    line = f"d20={d} {mod:+d} = {tot}"
    if dc:
        dc = int(dc)
        out = "CRITICAL" if d == 20 else "FUMBLE" if d == 1 else ("SUCCESS" if tot >= dc else "FAILURE")
        line += f"  vs DC {dc}  ->  {out}"
    print(line); logit(f"roll {attr}: {line}")

def cmd_sanity(delta, reason=""):
    old = int(get("sanity")); new = max(0, min(100, old + int(delta)))
    setv("sanity", new)
    ob, _ = band("sanity", old); nb, ne = band("sanity", new)
    print(f"Sanity {old} -> {new}  [{nb}]")
    if nb != ob: print(f"  BAND CHANGE: {ob} -> {nb}\n  {ne}")
    logit(f"sanity {int(delta):+d} ({reason}) -> {new} [{nb}]")

def cmd_morality(delta, reason=""):
    old = int(get("morality")); new = max(0, min(100, old + int(delta)))
    setv("morality", new)
    ob, _ = band("morality", old); nb, ne = band("morality", new)
    print(f"Morality {old} -> {new}  [{nb}]")
    if nb != ob: print(f"  BAND CHANGE: {ob} -> {nb}\n  {ne}")
    logit(f"morality {int(delta):+d} ({reason}) -> {new} [{nb}]")

def cmd_day(n=1):
    d = int(get("day")) + int(n); setv("day", d)
    print(f"Day {d}")
    for r in q("SELECT * FROM hooks WHERE resolved=0 AND clock_days IS NOT NULL"):
        e = r["elapsed"] + int(n)
        q("UPDATE hooks SET elapsed=? WHERE id=?", (e, r["id"]))
        left = r["clock_days"] - e
        if left <= 0: print(f"  ** CLOCK EXPIRED: {r['id']} -- {r['hook']}")
        else: print(f"  {r['id']}: {left} days remaining")
    con.commit(); logit(f"day advanced to {d}")

def cmd_price(item):
    r = q("SELECT omega FROM prices WHERE key LIKE ?", (f"%{item}%",)).fetchone()
    if not r:
        r = q("SELECT omega FROM items WHERE id LIKE ?", (f"%{item}%",)).fetchone()
    if not r:
        r = q("SELECT omega FROM vehicles WHERE id LIKE ?", (f"%{item}%",)).fetchone()
    if not r: print("no price on file"); return
    base = r["omega"]; mor = int(get("morality")); mb, _ = band("morality", mor)
    print(f"base {base} Omega")
    if mb == "Dreaded":
        try:
            lo = int(str(base).split("-")[0].replace("+", ""))
            print(f"Dreaded surcharge +25%  ->  {int(lo*1.25)} Omega and up")
        except ValueError: print("Dreaded surcharge +25% applies")
    elif mb == "Honored": print("Honored discount -10% applies")

def cmd_encounter(tbl):
    d = random.randint(1, 20)
    r = q("SELECT result FROM encounters WHERE tbl=? AND ? BETWEEN lo AND hi", (tbl, d)).fetchone()
    print(f"d20={d}  {r['result'] if r else 'no table'}")
    if r: logit(f"encounter {tbl} d20={d}: {r['result']}")


def cmd_skill(name, dc=None):
    r = q("""SELECT s.id,s.attr,s.description,s.example_dcs,COALESCE(k.rank,0) rank
             FROM skills s LEFT JOIN skill_ranks k ON k.skill=s.id
             WHERE s.id LIKE ?""", (f"%{name}%",)).fetchone()
    if not r: print("no such skill"); return
    a = q("SELECT score FROM attributes WHERE attr=?", (r["attr"],)).fetchone()
    mod = (a["score"] - 10) // 2 + r["rank"]
    # condition penalties
    pen = 0; notes = []
    for x in q("""SELECT c.name,c.effect FROM active_conditions ac JOIN conditions c ON c.id=ac.condition"""):
        if "-2 to all" in x["effect"] or "-2 everything" in x["effect"]: pen -= 2; notes.append(x["name"])
    d = random.randint(1,20); tot = d + mod + pen
    line = f"{r['id']} (d20={d} {mod:+d}"
    if pen: line += f" {pen:+d} [{', '.join(notes)}]"
    line += f") = {tot}"
    if dc:
        dc = int(dc)
        out = "CRITICAL" if d==20 else "FUMBLE" if d==1 else ("SUCCESS" if tot>=dc else "FAILURE")
        line += f"  vs DC {dc}  ->  {out}"
    print(line); print(f"  typical DCs: {r['example_dcs']}")
    logit(f"skill {line}")

def cmd_attack(zone, skill="gunplay"):
    z = q("SELECT * FROM hit_zones WHERE zone LIKE ?", (f"%{zone}%",)).fetchone()
    if not z: print("unknown zone. see: wa.py zones"); return
    r = q("""SELECT s.attr,COALESCE(k.rank,0) rank FROM skills s
             LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id=?""", (skill,)).fetchone()
    a = q("SELECT score FROM attributes WHERE attr=?", (r["attr"],)).fetchone()
    mod = (a["score"]-10)//2 + r["rank"]
    san = int(get("sanity")); sb,_ = band("sanity", san)
    rangepen = -4 if (sb=="Insane" and skill=="gunplay") else 0
    d = random.randint(1,20); tot = d + mod + rangepen
    print(f"called shot: {z['zone']} ({z['region']})  DC {z['dc']}")
    line = f"  d20={d} {mod:+d}" + (f" {rangepen:+d} [{sb}]" if rangepen else "") + f" = {tot}"
    if d==1: print(line + "  FUMBLE"); logit(f"attack {z['zone']}: fumble"); return
    if tot >= z["dc"] or d==20:
        print(line + ("  CRITICAL HIT" if d==20 else "  HIT"))
        print(f"  damage x{z['dmg_mult']}   {z['effect']}")
        if z["condition"]:
            cd = q("SELECT * FROM conditions WHERE id=?", (z["condition"],)).fetchone()
            print(f"  inflicts [{cd['name']}]: {cd['effect']} ({cd['duration']}; cure: {cd['cure']})")
    else:
        print(line + "  MISS")
    logit(f"attack {z['zone']}: {tot} vs DC {z['dc']}")

def cmd_condition(cid, remove=False):
    if remove:
        q("DELETE FROM active_conditions WHERE condition LIKE ?", (f"%{cid}%",)); con.commit()
        print("condition cleared"); logit(f"condition cleared: {cid}"); return
    cd = q("SELECT * FROM conditions WHERE id LIKE ?", (f"%{cid}%",)).fetchone()
    if not cd: print("unknown condition"); return
    q("INSERT OR REPLACE INTO active_conditions VALUES(?,?,?)", (cd["id"], int(get("day")), ""))
    con.commit()
    print(f"[{cd['name']}] applied\n  {cd['effect']}\n  duration {cd['duration']}; cure: {cd['cure']}")
    logit(f"condition applied: {cd['id']}")

def cmd_enemy(eid):
    for r in q("SELECT * FROM enemies WHERE id LIKE ? OR name LIKE ?", (f"%{eid}%", f"%{eid}%")):
        print(f"\n{r['name']}  [{r['faction']}]")
        print(f"  HP {r['hp']}  attack {r['attack']}  damage {r['dmg']}  armour {r['armour']}  morale {r['morale']}")
        print(f"  {r['tactics']}")

def cmd_travel(dest):
    r = q("SELECT * FROM routes WHERE dest LIKE ? OR origin LIKE ?", (f"%{dest}%", f"%{dest}%")).fetchall()
    if not r: print("no route on file"); return
    for x in r:
        print(f"{x['origin']} -> {x['dest']}: {x['days']} days, min speed class {x['min_speed']}")
        print(f"  hazard: {x['hazard']}\n  {x['note']}")

def cmd_weather():
    d = random.randint(1,20)
    r = q("SELECT * FROM weather WHERE ? BETWEEN d20_lo AND d20_hi", (d,)).fetchone()
    print(f"d20={d}  {r['name']}\n  {r['effect']}")
    logit(f"weather d20={d}: {r['name']}")

def cmd_market(loc):
    rows = q("SELECT * FROM markets WHERE location LIKE ?", (f"%{loc}%",)).fetchall()
    if not rows: print("no market on file for that place"); return
    mor = int(get("morality")); mb,_ = band("morality", mor)
    rep_mult = 1.25 if mb=="Dreaded" else (0.9 if mb=="Honored" else 1.0)
    print(f"market: {rows[0]['location']}   (reputation multiplier x{rep_mult})")
    for r in rows:
        base = q("SELECT omega FROM prices WHERE key=?", (r["item"],)).fetchone()
        if not base: base = q("SELECT omega FROM items WHERE id=?", (r["item"],)).fetchone()
        if not base: base = q("SELECT omega FROM vehicles WHERE id=?", (r["item"],)).fetchone()
        b = base["omega"] if base else "?"
        try:
            lo = int(str(b).split("-")[0].replace("+",""))
            final = int(lo * r["price_mod"] * rep_mult)
            shown = f"{final} Omega"
        except ValueError: shown = f"{b} (x{r['price_mod']*rep_mult:.2f})"
        print(f"  {r['item']:24} {r['stock']:<12} {shown:<16} {r['note'] or ''}")

def cmd_contracts(loc=None):
    rows = (q("SELECT * FROM contracts WHERE status='open' AND location LIKE ?", (f"%{loc}%",))
            if loc else q("SELECT * FROM contracts WHERE status='open'"))
    for r in rows:
        print(f"\n{r['id']}  [{r['risk']} risk]  pays {r['pay_omega']} Omega")
        print(f"  from {r['giver']} at {r['location']} ({r['faction']})")
        print(f"  {r['description']}")

def cmd_rumor():
    r = q("SELECT * FROM rumors ORDER BY RANDOM() LIMIT 1").fetchone()
    print(f"heard from {r['source']}:\n  \"{r['text']}\"")
    print(f"  [GM only - truth: {r['truth']}; leads to: {r['leads_to']}]")

def cmd_ghosts():
    for r in q("SELECT * FROM ghosts"):
        n = q("SELECT name FROM npcs WHERE id=?", (r["npc_id"],)).fetchone()
        print(f"\n{r['id']} (intensity {r['intensity']}) - {n['name'] if n else r['npc_id']}")
        print(f"  {r['manifestation']}\n  quieted by: {r['quieted_by']}")

def cmd_arc():
    for r in q("SELECT * FROM arc_beats ORDER BY act"):
        mark = {"complete":"[x]","active":"[>]","pending":"[ ]"}.get(r["status"],"[?]")
        print(f"  Act {r['act']} {mark} {r['beat']}   ({r['trigger']})")

def cmd_xp(n):
    cur = int(get("xp") or 0) + int(n); setv("xp", cur)
    lvl = q("SELECT MAX(level) l FROM progression WHERE xp_needed<=?", (cur,)).fetchone()["l"]
    old = int(get("level") or 1)
    print(f"XP {cur}   level {lvl}")
    if lvl > old:
        b = q("SELECT benefit FROM progression WHERE level=?", (lvl,)).fetchone()["benefit"]
        setv("level", lvl); print(f"  *** LEVEL UP: {b}")
    logit(f"xp +{n} -> {cur} (level {lvl})")

def cmd_rest(hours=8):
    hours = int(hours)
    hp, mx = int(get("hp")), int(get("hp_max"))
    heal = min(mx - hp, max(1, hours // 4)); q("UPDATE save SET value=? WHERE key='hp'", (hp + heal,))
    san = int(get("sanity")); gain = 2 if hours >= 8 else 0
    q("UPDATE save SET value=? WHERE key='sanity'", (min(100, san + gain),))
    q("DELETE FROM active_conditions WHERE condition='exhaustion'")
    con.commit()
    print(f"rested {hours}h: HP +{heal}, sanity +{gain}")
    logit(f"rested {hours}h")

def split(s, n):
    p = s.split("|")
    return p + [""] * (n - len(p))

# Commands that index their arguments positionally: how many they need, and what they are.
# Without this the console answers a missing argument with an IndexError traceback.
USAGE = {
    "roll": (1, "<attr> [dc]"),
    "check": (1, "<dc>"),
    "encounter": (1, "<region>"),
    "hurt": (1, "<amount>"),
    "heal": (1, "<amount>"),
    "sanity": (1, "<delta> [reason]"),
    "morality": (1, "<delta> [reason]"),
    "omega": (1, "<delta>"),
    "item": (2, "<item> <qty> [note]"),
    "drop": (1, "<item>"),
    "threat": (2, "<threat> <detail>"),
    "rep": (2, "<faction> <delta>"),
    "skill": (1, "<skill> [dc]"),
    "attack": (1, "<zone> [skill]"),
    "condition": (1, "<condition> [clear]"),
    "enemy": (1, "<name>"),
    "travel": (1, "<region>"),
    "region": (1, "<region>"),
    "market": (1, "<city>"),
    "xp": (1, "<amount>"),
    "train": (1, "<skill>"),
    "repair": (1, "<system>"),
}

# Console commands the character performs, or that would restore them. Mirrors
# REQUIRES_A_LIVING_CHARACTER in api.py. `hurt`, `day`, `log`, `rep` and every read-only
# command stay open, so a death can still be recorded and narrated.
NEEDS_A_LIVING_CHARACTER = {
    "heal", "rest", "roll", "check", "skill", "attack", "travel",
    "encounter", "enemy", "train", "xp", "move",
}


def main():
    a = sys.argv[1:]
    if not a: print(__doc__); return
    k = a[0]
    if k in USAGE and len(a) - 1 < USAGE[k][0]:
        needed, shape = USAGE[k]
        print(f"usage: wa {k} {shape}")
        print(f"  {k} needs {needed} argument{'s' if needed > 1 else ''}; got {len(a) - 1}.")
        sys.exit(1)
    # The JSON API refuses these at zero hit points; the console has to agree, or `wa rest`
    # and `wa heal` quietly undo a permadeath the rest of the engine has already recorded.
    if k in NEEDS_A_LIVING_CHARACTER and int(get("hp") or 0) <= 0:
        print(f"{get('character') or 'the character'} is at zero hit points; '{k}' is refused.")
        print("  permadeath applies. `wa status` to confirm, `wa api roster` for who has played,")
        print("  then `wa api origins` and `wa api create --origin <id> --successor --commit`")
        print("  --fate '...' --epitaph '...' to continue the campaign.")
        sys.exit(1)
    if   k == "status": cmd_status()
    elif k == "look": cmd_look(" ".join(a[1:]))
    elif k == "city":
        r = q("SELECT * FROM cities WHERE name LIKE ?", (f"%{' '.join(a[1:])}%",)).fetchone()
        print(dict(r) if r else "no such city")
    elif k == "term":
        r = q("SELECT * FROM terms WHERE term LIKE ?", (f"%{' '.join(a[1:])}%",)).fetchone()
        print(f"{r['term']} ({r['category']})\n  {r['definition']}" if r else "not in glossary")
    elif k == "lore":
        rows = q("SELECT * FROM lore WHERE category LIKE ?", (f"%{a[1]}%",)) if len(a) > 1 else q("SELECT * FROM lore")
        for r in rows: print(f"\n[{r['category']}] {r['title']}\n  {r['body']}")
    elif k == "timeline":
        for r in q("SELECT * FROM timeline"): print(f"{r['year']:12} {r['era']:10} {r['event']}\n             {r['detail']}\n")
    elif k == "faction":
        r = q("SELECT * FROM factions WHERE id LIKE ?", (f"%{a[1]}%",)).fetchone()
        if r:
            print(f"{r['name']}\n  \"{r['creed']}\"\n  holds: {r['holds']}\n  {r['structure']}\n  player rep: {r['player_rep']:+d}")
            for x in q("SELECT b,rel FROM faction_rel WHERE a=?", (r["id"],)): print(f"    {x['rel']}: {x['b']}")
    elif k == "npc":
        rows = q("SELECT * FROM npcs WHERE id LIKE ?", (f"%{a[1]}%",)) if len(a) > 1 else q("SELECT * FROM npcs")
        for r in rows: print(f"{r['name']:26} [{r['status']}] {r['loc'] or ''}\n   {r['note']}")
    elif k == "rules":
        rows = q("SELECT * FROM rules WHERE category LIKE ?", (f"%{a[1]}%",)) if len(a) > 1 else q("SELECT * FROM rules")
        for r in rows: print(f"[{r['category']}] {r['rule']}")
    elif k == "price": cmd_price(" ".join(a[1:]))
    elif k == "roll": cmd_roll(a[1], a[2] if len(a) > 2 else None)
    elif k == "check":
        d = random.randint(1, 20); dc = int(a[1])
        print(f"d20={d} vs DC {dc} -> {'SUCCESS' if d >= dc else 'FAILURE'}")
    elif k == "encounter": cmd_encounter(a[1])
    elif k in ("hurt", "heal"):
        n = int(a[1]); hp = int(get("hp")); mx = int(get("hp_max"))
        new = max(0, min(mx, hp - n if k == "hurt" else hp + n)); setv("hp", new)
        print(f"HP {hp} -> {new}/{mx}" + ("   *** DEAD - permadeath applies ***" if new == 0 else ""))
        logit(f"{k} {n}: hp {new}/{mx}")
    elif k == "sanity": cmd_sanity(a[1], " ".join(a[2:]))
    elif k == "morality": cmd_morality(a[1], " ".join(a[2:]))
    elif k == "omega":
        # print what was stored, not what was asked for: this used to report a debt the
        # database had already clamped away, and every later price came off a phantom number
        o = max(0, int(get("omega")) + int(a[1])); setv("omega", o); print(f"{o} Omega")
    elif k == "day": cmd_day(a[1] if len(a) > 1 else 1)
    elif k == "move": setv("location", " ".join(a[1:])); print("moved:", get("location")); logit("moved to " + get("location"))
    elif k == "log": logit(" ".join(a[1:])); print("logged")
    elif k == "history":
        n = int(a[1]) if len(a) > 1 else 15
        for r in q("SELECT * FROM log ORDER BY ts DESC LIMIT ?", (n,)): print(f"  d{r['day']}  {r['entry']}")
    elif k == "add-city":
        p = split(a[1], 8)
        nid = (q("SELECT MAX(id) FROM cities").fetchone()[0] or 0) + 1
        q("INSERT INTO cities VALUES(?,?,?,?,?,?,?,?,?)", (nid, *p)); con.commit()
        print(f"city #{nid} {p[0]} added")
    elif k == "add-term":
        p = split(a[1], 3); q("INSERT OR REPLACE INTO terms VALUES(?,?,?)", p); con.commit(); print("term added")
    elif k == "add-lore":
        p = split(a[1], 4); q("INSERT OR REPLACE INTO lore VALUES(?,?,?,?)", p); con.commit(); print("lore added")
    elif k == "add-npc":
        # name the columns: a positional INSERT breaks the moment the table grows one
        p = split(a[1], 6)
        q("INSERT OR REPLACE INTO npcs(id,name,status,loc,disposition,ghost,note) "
          "VALUES(?,?,?,?,?,0,?)", p); con.commit(); print("npc added")
    elif k == "add-rule":
        p = split(a[1], 2); q("INSERT INTO rules(category,rule) VALUES(?,?)", p); con.commit(); print("rule added")
    elif k == "add-hook":
        p = split(a[1], 3); cd = None if p[2] in ("-", "") else int(p[2])
        q("INSERT OR REPLACE INTO hooks(id,hook,clock_days) VALUES(?,?,?)", (p[0], p[1], cd)); con.commit(); print("hook added")
    elif k == "item":
        # `wa item glorpwidget 5` used to succeed and leave the audit warning about an
        # inventory row nothing defines. Trade goods are legitimate stock too, so accept
        # either and refuse the rest while the GM is still here to fix it.
        known = q("SELECT 1 FROM items WHERE id=? UNION SELECT 1 FROM trade_goods WHERE id=?",
                  (a[1], a[1])).fetchone()
        if not known:
            print(f"no item or trade good '{a[1]}'")
            print("  define it first: wa api forge define --table items --data '{...}' --why '...'")
            print("  or list what exists: wa api lookup " + a[1])
            sys.exit(1)
        q("INSERT INTO inventory VALUES(?,?,?) ON CONFLICT(item) DO UPDATE SET qty=excluded.qty,note=excluded.note",
          (a[1], a[2], " ".join(a[3:]))); con.commit(); print("inventory updated")
    elif k == "drop":
        q("DELETE FROM inventory WHERE item LIKE ?", (f"%{a[1]}%",)); con.commit(); print("dropped")
    elif k == "threat":
        q("INSERT OR REPLACE INTO threats VALUES(?,?)", (a[1], a[2])); con.commit(); print("threat added")
    elif k == "clear-threat":
        q("DELETE FROM threats WHERE threat LIKE ?", (f"%{' '.join(a[1:])}%",)); con.commit(); print("threat cleared")
    elif k == "rep":
        hits = q("SELECT id,player_rep FROM factions WHERE id LIKE ?", (f"%{a[1]}%",)).fetchall()
        if not hits:
            print(f"no faction matching '{a[1]}'")
            print("  known: " + ", ".join(r["id"] for r in q("SELECT id FROM factions")))
            sys.exit(1)
        delta = int(a[2])
        for r in hits:
            # standing runs -100..100; letting it drift past that breaks the audit
            new = max(-100, min(100, r["player_rep"] + delta))
            q("UPDATE factions SET player_rep=? WHERE id=?", (new, r["id"]))
            clamped = "  (clamped; standing runs -100..100)" if new != r["player_rep"] + delta else ""
            print(f"{r['id']} rep now {new:+d}{clamped}")
            logit(f"rep {r['id']} {delta:+d} -> {new}")
        con.commit()
    elif k == "skill": cmd_skill(a[1], a[2] if len(a) > 2 else None)
    elif k == "attack": cmd_attack(a[1], a[2] if len(a) > 2 else "gunplay")
    elif k == "zones":
        for r in q("SELECT * FROM hit_zones ORDER BY region,dc"):
            print(f"  {r['zone']:14} {r['region']:6} DC {r['dc']:<3} x{r['dmg_mult']:<5} {r['effect']}")
    elif k == "condition": cmd_condition(a[1], remove=(len(a) > 2 and a[2] == "clear"))
    elif k == "conditions":
        for r in q("""SELECT c.* FROM active_conditions ac JOIN conditions c ON c.id=ac.condition"""):
            print(f"  [{r['name']}] {r['effect']}  ({r['duration']}; cure: {r['cure']})")
    elif k == "enemy": cmd_enemy(a[1])
    elif k == "travel": cmd_travel(a[1])
    elif k == "region":
        r = q("SELECT * FROM regions WHERE id LIKE ? OR name LIKE ?", (f"%{a[1]}%", f"%{a[1]}%")).fetchone()
        if r: print(f"{r['name']}\n  terrain: {r['terrain']}\n  hazard: {r['hazard']}\n  travel: {r['travel_note']}\n  {r['lore']}")
    elif k == "weather": cmd_weather()
    elif k == "market": cmd_market(a[1])
    elif k == "contracts": cmd_contracts(a[1] if len(a) > 1 else None)
    elif k == "rumor": cmd_rumor()
    elif k == "ghosts": cmd_ghosts()
    elif k == "arc": cmd_arc()
    elif k == "xp": cmd_xp(a[1])
    elif k == "rest": cmd_rest(a[1] if len(a) > 1 else 8)
    elif k == "skills":
        for r in q("""SELECT s.id,s.attr,COALESCE(k.rank,0) rank FROM skills s
                      LEFT JOIN skill_ranks k ON k.skill=s.id ORDER BY s.id"""):
            print(f"  {r['id']:16} {r['attr']:20} rank {r['rank']}")
    elif k == "train":
        q("INSERT INTO skill_ranks VALUES(?,1) ON CONFLICT(skill) DO UPDATE SET rank=rank+1", (a[1],))
        con.commit(); print(f"{a[1]} rank increased")
    elif k == "repair":
        for r in q("SELECT * FROM repairs WHERE id LIKE ? OR target LIKE ?", (f"%{a[1]}%", f"%{a[1]}%")):
            print(f"  {r['id']:16} DC {r['dc']}  {r['time']:<9} {r['omega']} Omega   needs: {r['needs']}")
    elif k == "dump":
        with open("wandering_age.sql", "w", encoding="utf-8") as f:
            f.write("-- Wandering Age canonical dump. Rebuild: sqlite3 wandering_age.db < wandering_age.sql\n")
            for line in con.iterdump(): f.write(line + "\n")
        print("wrote wandering_age.sql")
    else: print(__doc__)
    con.close()

if __name__ == "__main__":
    main()
