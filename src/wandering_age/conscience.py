#!/usr/bin/env python3
"""
conscience.py - resolves an act against WHO THIS CHARACTER IS, not a fixed morality scale.
Also holds the anatomical wound resolver and the real-time action clock.

  python3 conscience.py act <act_id> [victim] [--commit]
  python3 conscience.py wound <location> <mechanism>   [--commit]
  python3 conscience.py bleed [rounds]
  python3 conscience.py clock <action> [action ...]
  python3 conscience.py identity
  python3 conscience.py tech [faction]
"""
import sqlite3, sys, random, math

import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
                if os.path.basename(os.path.dirname(os.path.abspath(__file__))) in ("tools",)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import DB_PATH, OMEGA
from wandering_age.mechanics import axis_movements
con = sqlite3.connect(DB_PATH); con.row_factory = sqlite3.Row; q = con.execute
def ident(k):
    r = q("SELECT value FROM identity WHERE key=?", (k,)).fetchone(); return r[0] if r else None
def sav(k):
    r = q("SELECT value FROM save WHERE key=?", (k,)).fetchone(); return r[0] if r else None
def setsav(k, v):
    q("INSERT INTO save VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v))); con.commit()

# ---------------------------------------------------------------- CONSCIENCE
def resolve_act(act_id, victim="", commit=False):
    a = q("SELECT * FROM acts WHERE id=?", (act_id,)).fetchone()
    if not a: print("unknown act. list: " + ", ".join(r["id"] for r in q("SELECT id FROM acts"))); return
    base = a["base_weight"]
    sources = [("culture", ident("culture")), ("bloodline", ident("bloodline")),
               ("upbringing", ident("upbringing")), ("formative", ident("formative"))]
    mult, lines = 1.0, []
    for stype, sid in sources:
        if not sid: continue
        r = q("""SELECT multiplier,note FROM conscience_weights
                 WHERE source_type=? AND source_id=? AND act=?""", (stype, sid, act_id)).fetchone()
        if r:
            mult *= r["multiplier"]
            lines.append(f"  {stype:10} {sid:16} x{r['multiplier']:<5} {r['note']}")
        else:
            lines.append(f"  {stype:10} {sid:16} x1.00  (no specific teaching)")
    # habituation: repetition numbs, and that is itself a cost
    h = q("SELECT * FROM habituation WHERE act=?", (act_id,)).fetchone()
    n = h["count"] if h else 0
    hab = 1.0 if n == 0 else max(0.35, 1.0 - 0.14 * math.log(n + 1, 1.6))
    if n:
        lines.append(f"  habituation  {n} time(s) before  x{hab:.2f}  it lands lighter each time, which is the danger")
    mult *= hab
    # first kill is disproportionate
    first = ""
    if a["category"] == "violence" and n == 0:
        mult *= 1.6; first = "  FIRST TIME: x1.60  nothing prepares anyone for the first one"
        lines.append(first)
    final = round(base * mult)

    print(f"\nACT   {a['name']}   ({a['category']})")
    print(f"      {a['description']}")
    if victim: print(f"      victim: {victim}")
    print(f"\nBASE WEIGHT  {base:+d}")
    print("MODIFIERS")
    for l in lines: print(l)
    print(f"\nRESOLVED     {final:+d} conscience weight   (x{mult:.2f} for this character)")

    # axis movement
    print("\nAXIS MOVEMENT")
    moves = []
    current_axes = {r["axis"]: r["value"] for r in q("SELECT axis,value FROM conscience_axes")}
    for movement in axis_movements(a["category"], final, current_axes):
        moves.append((movement["axis"], movement["before"], movement["after"], movement["delta"]))
        print(f"  {movement['axis']:10} {movement['before']:>3} -> {movement['after']:<3} "
              f"({movement['delta']:+d})")

    # sanity is now driven by resolved weight, not a flat table
    san_hit = -round(final * 0.55) if base > 0 else round(abs(final) * 0.35)
    cur_san = int(sav("sanity")); new_san = max(0, min(100, cur_san + san_hit))
    b = q("SELECT name,effects FROM bands WHERE kind='sanity' AND ? BETWEEN lo AND hi", (new_san,)).fetchone()
    ob = q("SELECT name FROM bands WHERE kind='sanity' AND ? BETWEEN lo AND hi", (cur_san,)).fetchone()
    print(f"\nSANITY       {cur_san} -> {new_san} ({san_hit:+d})   [{b['name']}]")
    if b["name"] != ob["name"]: print(f"  BAND CHANGE: {ob['name']} -> {b['name']}\n  {b['effects']}")

    if commit:
        for axis, cur, new, d in moves:
            q("UPDATE conscience_axes SET value=? WHERE axis=?", (new, axis))
        setsav("sanity", new_san)
        q("UPDATE habituation SET count=count+1, current_mult=? WHERE act=?", (hab, act_id))
        day = int(sav("day") or 1)
        q("""INSERT INTO conscience_log(day,act,victim,base,modified,reasoning)
             VALUES(?,?,?,?,?,?)""", (day, act_id, victim, base, final,
             f"culture={ident('culture')} bloodline={ident('bloodline')} upbringing={ident('upbringing')} hab={n}"))
        q("INSERT INTO log(day,entry) VALUES(?,?)", (day, f"act: {act_id} ({victim}) weight {final:+d}, sanity -> {new_san}"))
        con.commit()
        print("\n[committed]")
    else:
        print("\n[preview only - add --commit to apply]")

# ---------------------------------------------------------------- WOUNDS
def resolve_wound(location, mechanism, commit=False):
    an = q("SELECT * FROM anatomy WHERE location LIKE ?", (f"%{location}%",)).fetchone()
    if not an: print("unknown location. list: " + ", ".join(r["location"] for r in q("SELECT location FROM anatomy"))); return
    ws = q("""SELECT * FROM wounds WHERE location=? AND (mechanism LIKE ? OR mechanism='any')""",
           (an["location"], f"%{mechanism}%")).fetchall()
    if not ws:
        ws = q("SELECT * FROM wounds WHERE location=?", (an["location"],)).fetchall()
    if not ws: print("no wound table for that location yet"); return
    w = random.choice(ws)
    print(f"\nHIT   {an['location']} ({an['region']})   mechanism: {mechanism}")
    print(f"      structures at risk: {an['structures']}")
    print(f"      typical armour {an['armour_typical']}   size modifier {an['size_mod']:+d}")
    print(f"\nWOUND {w['id']}  [{w['severity']}]")
    print(f"  immediate : {w['immediate']}")
    print(f"  ongoing   : {w['ongoing']}   (blood rate {w['blood_rate']}/round)")
    print(f"  treatment : {w['treatment']}")
    print(f"  untreated : {w['untreated']}")
    print(f"\n  incapacitation profile: {an['incapacitation']}")
    if commit:
        q("INSERT INTO active_wounds(wound,location,day_taken) VALUES(?,?,?)",
          (w["id"], an["location"], int(sav("day") or 1)))
        bl = int(sav("blood_loss") or 0) + w["blood_rate"]
        setsav("blood_loss", bl)
        con.commit(); print("\n[wound recorded]"); show_shock()

def show_shock():
    bl = int(sav("blood_loss") or 0)
    s = q("SELECT * FROM shock_states WHERE ? BETWEEN lo AND hi", (bl,)).fetchone()
    print(f"BLOOD LOSS {bl}  ->  [{s['name']}]  {s['effect']}")

def bleed(rounds=1):
    rows = q("SELECT aw.id, w.blood_rate, w.id wid FROM active_wounds aw JOIN wounds w ON w.id=aw.wound WHERE aw.treated=0").fetchall()
    if not rows: print("no open wounds"); return
    total = sum(r["blood_rate"] for r in rows) * int(rounds)
    hp = int(sav("hp")); new = max(0, hp - total); setsav("hp", new)
    bl = int(sav("blood_loss") or 0) + total; setsav("blood_loss", bl)
    print(f"{len(rows)} open wound(s) bleed for {rounds} round(s): -{total} HP  ->  {new}")
    for r in rows: print(f"   {r['wid']} at {r['blood_rate']}/round")
    show_shock()
    if new == 0: print("*** UNCONSCIOUS - death follows without immediate intervention ***")

# ---------------------------------------------------------------- REAL TIME
def clock(actions):
    total, lines = 0.0, []
    for a in actions:
        r = q("SELECT * FROM action_costs WHERE action LIKE ?", (f"%{a}%",)).fetchone()
        if not r: lines.append(f"  {a:18} ?      unknown action"); continue
        total += r["seconds"]; lines.append(f"  {r['action']:18} {r['seconds']:>5.1f}s  {r['note']}")
    print("\nREAL-TIME SEQUENCE")
    for l in lines: print(l)
    print(f"  {'TOTAL':18} {total:>5.1f}s")
    print(f"\n  In that window an opponent at conversational distance closes ~{total*1.4:.0f}m,")
    print(f"  or fires roughly {int(total//1.0)} snap shots, or {int(total//2.5)} aimed shots.")
    el = float(q("SELECT value FROM combat_clock WHERE key='elapsed'").fetchone()[0]) + total
    q("UPDATE combat_clock SET value=? WHERE key='elapsed'", (str(el),)); con.commit()
    print(f"  scene clock now {el:.1f}s")

def show_identity():
    print("\nWHO THIS CHARACTER IS")
    for k in ("name", "culture", "bloodline", "upbringing", "formative"):
        v = ident(k)
        if not v: continue
        tbl = {"culture": "cultures", "bloodline": "bloodlines",
               "upbringing": "upbringings", "formative": "formative_events"}.get(k)
        if tbl:
            r = q(f"SELECT * FROM {tbl} WHERE id=?", (v,)).fetchone()
            print(f"\n  {k.upper()}: {r['name'] if r else v}")
            for col in r.keys():
                if col in ("id", "name"): continue
                if r[col]: print(f"    {col:14} {r[col]}")
        else:
            print(f"\n  {k.upper()}: {v}")
    print("\n  CONSCIENCE AXES")
    for r in q("SELECT * FROM conscience_axes"):
        bar = "#" * (r["value"] // 5)
        print(f"    {r['axis']:10} {r['value']:>3} {bar}")
    print("\n  HABITUATION (what you have grown used to)")
    for r in q("SELECT * FROM habituation WHERE count>0 ORDER BY count DESC"):
        print(f"    {r['act']:18} {r['count']}x   now lands at x{r['current_mult']:.2f}")

def tech(faction=None):
    rows = q("SELECT * FROM faction_tech WHERE faction LIKE ?", (f"%{faction}%",)) if faction else q("SELECT * FROM faction_tech")
    cur = None
    for r in rows:
        if r["faction"] != cur:
            cur = r["faction"]; print(f"\n=== {cur.upper()} ===")
        print(f"\n  {r['name']}  [{r['category']}]   {r['omega']} Omega   ({r['availability']})")
        print(f"    principle : {r['principle']}")
        print(f"    effect    : {r['effect']}")
        print(f"    weakness  : {r['weakness']}")

if __name__ == "__main__":
    a = sys.argv[1:]
    commit = "--commit" in a
    a = [x for x in a if x != "--commit"]
    if not a: print(__doc__)
    elif a[0] == "act": resolve_act(a[1], " ".join(a[2:]), commit)
    elif a[0] == "wound": resolve_wound(a[1], a[2] if len(a) > 2 else "any", commit)
    elif a[0] == "bleed": bleed(a[1] if len(a) > 1 else 1)
    elif a[0] == "clock": clock(a[1:])
    elif a[0] == "identity": show_identity()
    elif a[0] == "tech": tech(a[1] if len(a) > 1 else None)
    elif a[0] == "acts":
        for r in q("SELECT * FROM acts ORDER BY base_weight DESC"):
            print(f"  {r['id']:20} {r['base_weight']:+3d}  {r['name']}")
    else: print(__doc__)
    con.close()
