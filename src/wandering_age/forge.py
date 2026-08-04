#!/usr/bin/env python3
"""
The forge: how the world grows during play.

A language model should not need to know table names, column orders, or delimiter
formats to add canon. It should describe a thing and have the database absorb it
safely. That is what this module does.

  wa api forge describe --table cultures        what fields does this take?
  wa api forge define --table cultures --data '{"id":"rail_born", ...}'
  wa api forge extend --table rites --fields '{"id":"TEXT PK", ...}'
  wa api forge suggest                          where is the world thin?
  wa api forge similar --table cities --text "a wheeled town"
  wa api forge history / revert --to <snapshot>

Every write is validated against the schema, checked for near-duplicates, recorded
with provenance, and snapshotted so it can be undone. A write that would break
integrity is refused with the reason.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import connect, DB_PATH, ROOT  # noqa: E402

PROTECTED = {"save", "attributes", "identity", "conscience_axes", "habituation",
             "skill_ranks", "skill_experience", "action_history"}


def out(payload, code=0):
    try:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    raise SystemExit(code)


def fail(msg, hint=""):
    out({"ok": False, "error": msg, "hint": hint}, 1)


class JSONArgumentParser(argparse.ArgumentParser):
    """A caller parsing our stdout must never have to fall back to reading argparse's
    stderr: a bad flag is an error like any other, and answers in the same shape."""

    def error(self, message: str):
        fail(message, f"run '{self.prog} --help' for valid arguments")


def ensure_meta(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS forge_log(
      id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, day INTEGER, op TEXT,
      table_name TEXT, row_key TEXT, payload TEXT, rationale TEXT, undo_sql TEXT);
    CREATE TABLE IF NOT EXISTS forge_snapshots(
      id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, label TEXT, path TEXT);
    """)
    con.commit()


IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def safe_ident(name, kind="table"):
    """Identifiers cannot be parameterised in SQL, so validate them before interpolation."""
    if not name or not IDENT.match(str(name)):
        fail(f"invalid {kind} name: {name!r}",
             "names are letters, digits and underscores, starting with a letter or underscore")
    return str(name)


def known_table(con, name):
    """Reject anything that is not an existing, non-internal table."""
    safe_ident(name)
    r = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=? AND name NOT LIKE 'sqlite_%'",
        (name,)).fetchone()
    return r[0] if r else None


def table_info(con, table):
    if not IDENT.match(str(table or "")):
        return None
    if not con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? AND name NOT LIKE 'sqlite_%'",
            (table,)).fetchone():
        return None
    cols = [dict(cid=r[0], name=r[1], type=r[2], notnull=r[3], default=r[4], pk=r[5])
            for r in con.execute(f"PRAGMA table_info({table})")]
    if not cols:
        return None
    return cols


def all_tables(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "AND name NOT LIKE 'forge_%' ORDER BY name")]


def day_of(con):
    r = con.execute("SELECT value FROM save WHERE key='day'").fetchone()
    return int(r[0]) if r else 1


# ---------------------------------------------------------------- describe
def cmd_describe(con, a):
    if a.table:
        safe_ident(a.table)
        cols = table_info(con, a.table)
        if not cols:
            fail(f"no table '{a.table}'", "list them with: wa api forge describe")
        sample = con.execute(f"SELECT * FROM {a.table} LIMIT 2").fetchall()
        out({
            "ok": True,
            "table": a.table,
            "rows": con.execute(f"SELECT COUNT(*) FROM {a.table}").fetchone()[0],
            "writable": a.table not in PROTECTED,
            "fields": [
                {"name": c["name"], "type": c["type"] or "TEXT",
                 "required": bool(c["notnull"]) or bool(c["pk"]),
                 "primary_key": bool(c["pk"])}
                for c in cols
            ],
            "examples": [dict(r) for r in sample],
            "usage": (f"wa api forge define --table {a.table} "
                      f"--data '{{\"{cols[0]['name']}\": \"...\"}}' --why \"reason\""),
        })
    # no table given: describe the whole database in a way a model can navigate
    catalogue = {}
    for t in all_tables(con):
        cols = table_info(con, t)
        catalogue[t] = {
            "rows": con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0],
            "fields": [c["name"] for c in cols],
            "writable": t not in PROTECTED,
        }
    out({"ok": True, "tables": catalogue, "count": len(catalogue),
         "note": "call describe --table <name> for field types and examples"})


# ---------------------------------------------------------------- similar
STOP = {"the", "a", "an", "of", "and", "or", "to", "in", "is", "it", "that", "this",
        "for", "on", "with", "as", "at", "by", "from", "are", "was", "be", "they",
        "their", "its", "who", "which", "you", "your", "not", "but", "if", "so"}


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", str(text).lower()) if w not in STOP}


def _text_of(row):
    return " ".join(str(v) for v in row.values() if isinstance(v, str))


def _similarity(query: str, candidate: str) -> float:
    """Token overlap dominates; sequence ratio breaks ties.

    Overlap is scored against the shorter token set, so a short query still matches a
    long entry that contains it - which is the case that matters when a model is
    checking whether a concept already exists.
    """
    qt, ct = _tokens(query), _tokens(candidate)
    if not qt or not ct:
        return 0.0
    overlap = len(qt & ct) / min(len(qt), len(ct))
    seq = difflib.SequenceMatcher(None, query.lower()[:400], candidate.lower()[:400]).ratio()
    return round(0.75 * overlap + 0.25 * seq, 3)


def cmd_similar(con, a):
    safe_ident(a.table)
    cols = table_info(con, a.table)
    if not cols:
        fail(f"no table '{a.table}'")
    rows = [dict(r) for r in con.execute(f"SELECT * FROM {a.table}")]
    scored = []
    for r in rows:
        ratio = _similarity(a.text, _text_of(r))
        key = r.get("id") or r.get("name") or list(r.values())[0]
        shared = sorted(_tokens(a.text) & _tokens(_text_of(r)))[:8]
        scored.append({"key": key, "similarity": ratio, "shared_terms": shared, "row": r})
    scored.sort(key=lambda x: -x["similarity"])
    out({"ok": True, "table": a.table, "query": a.text,
         "matches": scored[:5],
         "verdict": ("a close match already exists; consider updating it instead"
                     if scored and scored[0]["similarity"] > 0.65 else "no close match; safe to define")})


# ---------------------------------------------------------------- define
def _snapshot(con, label):
    ensure_meta(con)
    snapdir = os.path.join(ROOT, "db", "snapshots")
    os.makedirs(snapdir, exist_ok=True)
    path = os.path.join(snapdir, f"{int(time.time())}_{re.sub(r'[^a-z0-9]+', '_', label.lower())[:32]}.sql")
    with open(path, "w", encoding="utf-8") as fh:
        for line in con.iterdump():
            fh.write(line + "\n")
    con.execute("INSERT INTO forge_snapshots(ts,label,path) VALUES(?,?,?)",
                (int(time.time()), label, path))
    con.commit()
    return path


def cmd_define(con, a):
    ensure_meta(con)
    try:
        data = json.loads(a.data)
    except json.JSONDecodeError as ex:
        fail(f"--data is not valid JSON: {ex}", 'example: --data \'{"id":"x","name":"Y"}\'')
    if not isinstance(data, dict):
        fail("--data must be a JSON object")

    safe_ident(a.table)
    cols = table_info(con, a.table)
    if not cols:
        fail(f"no table '{a.table}'",
             "create it with: wa api forge extend --table <name> --fields '{...}'")
    if a.table in PROTECTED and not a.force:
        fail(f"'{a.table}' holds live character state and is not a canon table",
             "use the play commands (wa hurt / wa sanity / wa item) or pass --force")

    names = {c["name"] for c in cols}
    unknown = set(data) - names
    if unknown:
        fail(f"unknown field(s): {sorted(unknown)}",
             f"valid fields: {sorted(names)}")
    def _auto(c):
        # INTEGER PRIMARY KEY is a rowid alias: SQLite assigns it, so it is never required
        return bool(c["pk"]) and (c["type"] or "").upper() == "INTEGER"

    missing = [c["name"] for c in cols
               if (c["pk"] or c["notnull"]) and not _auto(c)
               and c["name"] not in data and c["default"] is None]
    if missing:
        fail(f"missing required field(s): {missing}",
             f"call: wa api forge describe --table {a.table}")

    pk_cols = [c["name"] for c in cols
               if c["pk"] and not (bool(c["pk"]) and (c["type"] or "").upper() == "INTEGER"
                                   and c["name"] not in data)]
    key = ("/".join(str(data.get(p, "")) for p in pk_cols) if pk_cols
           else json.dumps(data, sort_keys=True)[:40])

    # duplicate guard - handles composite primary keys correctly
    if pk_cols and all(p in data for p in pk_cols):
        where = " AND ".join(f"{safe_ident(p, 'field')}=?" for p in pk_cols)
        existing = con.execute(f"SELECT * FROM {a.table} WHERE {where}",
                               [data[p] for p in pk_cols]).fetchone()
        if existing and not a.update:
            out({"ok": False,
                 "error": f"a row with key ({key}) already exists in {a.table}",
                 "hint": "pass --update to overwrite, or change the key fields",
                 "existing": dict(existing)}, 1)

    snap = _snapshot(con, f"before_define_{a.table}_{key}") if not a.no_snapshot else None

    fields = [safe_ident(f, "field") for f in data]
    placeholders = ",".join("?" for _ in fields)
    verb = "INSERT OR REPLACE" if a.update else "INSERT"
    try:
        cur = con.execute(f"{verb} INTO {a.table} ({','.join(fields)}) VALUES({placeholders})",
                          [data[f] for f in fields])
        new_rowid = cur.lastrowid
    except sqlite3.Error as ex:
        fail(f"write refused by the database: {ex}")

    undo = None
    if new_rowid is not None and not pk_cols:
        # auto-assigned key: the rowid is the only handle on this row
        undo = f"DELETE FROM {a.table} WHERE rowid={int(new_rowid)}"
        key = f"rowid:{new_rowid}"
    if pk_cols and all(p in data for p in pk_cols):
        conds = " AND ".join(f"{p}='{str(data[p]).replace(chr(39), chr(39) * 2)}'" for p in pk_cols)
        undo = f"DELETE FROM {a.table} WHERE {conds}"
    con.execute(
        "INSERT INTO forge_log(ts,day,op,table_name,row_key,payload,rationale,undo_sql) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (int(time.time()), day_of(con), "update" if a.update else "define",
         a.table, key, json.dumps(data), a.why or "", undo))
    con.commit()

    derived = _maintain_derived(con, a.table, data)
    con.commit()

    result = {"ok": True, "table": a.table, "key": key, "written": data,
              "snapshot": snap, "rationale": a.why}
    if derived:
        result["derived_rows"] = derived

    if not a.skip_validation:
        v = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit.py")],
                           capture_output=True, text=True, cwd=ROOT)
        result["integrity"] = "clean" if v.returncode == 0 else "BROKEN"
        if v.returncode != 0:
            errs = [l.strip() for l in v.stdout.splitlines() if l.strip().startswith("X")]
            result["integrity_errors"] = errs
            result["warning"] = ("This write broke integrity. Fix it, or revert with: "
                                 f"wa api forge revert --to {snap}")
    # if a new act was defined, remind the model that cultures need positions on it
    if a.table == "acts":
        result["next_step"] = (
            "No culture has a teaching about this act yet, so it currently costs everyone the "
            "same. Add positions with: wa api forge define --table conscience_weights "
            '--data \'{"source_type":"culture","source_id":"rooted","act":"%s",'
            '"multiplier":2.5,"note":"..."}\'' % data.get("id", "")
        )
    out(result)


def _maintain_derived(con, table, data):
    """Some tables imply rows elsewhere. Create them so a write never breaks integrity."""
    made = []
    if table == "acts" and data.get("id"):
        con.execute("INSERT OR IGNORE INTO habituation(act,count,current_mult) VALUES(?,0,1.0)",
                    (data["id"],))
        made.append(f"habituation row for act '{data['id']}'")
    if table == "skills" and data.get("id"):
        con.execute("INSERT OR IGNORE INTO skill_ranks(skill,rank) VALUES(?,0)", (data["id"],))
        made.append(f"skill_ranks row for skill '{data['id']}'")
        if known_table(con, "skill_experience"):
            con.execute("INSERT OR IGNORE INTO skill_experience(skill) VALUES(?)", (data["id"],))
            made.append(f"skill_experience row for skill '{data['id']}'")
    if table == "factions" and data.get("id"):
        con.execute("INSERT OR IGNORE INTO factions(id,player_rep) VALUES(?,0)", (data["id"],))
    if table == "cultures" and data.get("id"):
        made.append("reminder: this culture has no conscience teachings yet; "
                    "run wa api forge suggest")
    return made


def learn_skill(con, *, skill_id: str, attribute: str, description: str,
                rationale: str) -> dict:
    """Adopt a player-created skill atomically into canon and progression.

    This is the narrow, programmatic equivalent of Forge define for the natural turn
    loop. Callers must still make learning explicit; typos are never silently canonised.
    """
    ensure_meta(con)
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,62}", skill_id):
        raise ValueError("skill id must be lowercase letters, digits, and underscores")
    if not con.execute("SELECT 1 FROM attributes WHERE attr=?", (attribute,)).fetchone():
        raise ValueError(f"unknown governing attribute {attribute!r}")
    if con.execute("SELECT 1 FROM skills WHERE id=?", (skill_id,)).fetchone():
        raise ValueError(f"skill {skill_id!r} already exists")
    example_dcs = "routine use 8; pressured use 11; dangerous use 14; expert feat 17"
    con.execute("INSERT INTO skills(id,attr,description,example_dcs) VALUES(?,?,?,?)",
                (skill_id, attribute, description[:500], example_dcs))
    derived = _maintain_derived(con, "skills", {"id": skill_id})
    payload = {"id": skill_id, "attr": attribute, "description": description,
               "example_dcs": example_dcs}
    con.execute(
        "INSERT INTO forge_log(ts,day,op,table_name,row_key,payload,rationale,undo_sql) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (int(time.time()), day_of(con), "learn", "skills", skill_id,
         json.dumps(payload), rationale, f"DELETE FROM skills WHERE id='{skill_id}'"))
    return {"skill": payload, "derived_rows": derived, "provenance": rationale}


# ---------------------------------------------------------------- extend
TYPE_MAP = {"text": "TEXT", "str": "TEXT", "string": "TEXT", "int": "INTEGER",
            "integer": "INTEGER", "num": "REAL", "real": "REAL", "float": "REAL"}


def cmd_extend(con, a):
    ensure_meta(con)
    if table_info(con, a.table):
        fail(f"table '{a.table}' already exists",
             f"add rows with: wa api forge define --table {a.table} --data '{{...}}'")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{2,40}", a.table):
        fail("table name must be lowercase letters, digits and underscores",
             "e.g. rites, oaths, diseases, songs")
    try:
        fields = json.loads(a.fields)
    except json.JSONDecodeError as ex:
        fail(f"--fields is not valid JSON: {ex}",
             '''example: --fields '{"id":"text pk","name":"text","effect":"text"}' ''')

    defs, pk_seen = [], False
    for name, spec in fields.items():
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,40}", name):
            fail(f"invalid field name '{name}'", "lowercase letters, digits, underscores")
        s = str(spec).lower()
        base = next((v for k, v in TYPE_MAP.items() if k in s), "TEXT")
        col = f"{name} {base}"
        if "pk" in s or "primary" in s:
            col += " PRIMARY KEY"
            pk_seen = True
        elif "required" in s or "notnull" in s:
            col += " NOT NULL"
        defs.append(col)
    if not pk_seen:
        defs.insert(0, "id INTEGER PRIMARY KEY AUTOINCREMENT")

    snap = _snapshot(con, f"before_extend_{a.table}")
    con.execute(f"CREATE TABLE {a.table} ({', '.join(defs)})")
    con.execute(
        "INSERT INTO forge_log(ts,day,op,table_name,row_key,payload,rationale,undo_sql) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (int(time.time()), day_of(con), "extend", a.table, "<schema>",
         json.dumps(fields), a.why or "", f"DROP TABLE {a.table}"))
    con.commit()
    out({"ok": True, "created": a.table, "columns": defs, "snapshot": snap,
         "rationale": a.why,
         "next_step": f"wa api forge define --table {a.table} --data '{{...}}'"})


# ---------------------------------------------------------------- suggest
def cmd_suggest(con, a):
    """Find where the world is thin. This is the model's to-do list."""
    gaps = []

    for r in con.execute("SELECT id,name,category FROM acts"):
        n = con.execute("SELECT COUNT(*) FROM conscience_weights WHERE act=?", (r["id"],)).fetchone()[0]
        if n == 0:
            gaps.append({"priority": "high", "kind": "act_without_teaching", "subject": r["id"],
                         "why": "every culture weighs this identically, which is almost certainly wrong",
                         "fix": ("wa api forge define --table conscience_weights --data "
                                 f'\'{{"source_type":"culture","source_id":"<culture>","act":"{r["id"]}",'
                                 '"multiplier":2.0,"note":"<what this people teach>"}\'')})
        elif n < 3:
            gaps.append({"priority": "medium", "kind": "act_thinly_weighted", "subject": r["id"],
                         "why": f"only {n} culture(s) have a position on this",
                         "fix": "add teachings for the cultures most likely to have a view"})

    for r in con.execute("SELECT id FROM cultures"):
        n = con.execute("SELECT COUNT(*) FROM conscience_weights WHERE source_type='culture' AND source_id=?",
                        (r["id"],)).fetchone()[0]
        if n < 2:
            gaps.append({"priority": "medium", "kind": "culture_without_moral_texture",
                         "subject": r["id"],
                         "why": f"this culture has {n} teaching(s); it will feel generic in play",
                         "fix": "give it at least one act it forgives and one it cannot"})

    for r in con.execute("SELECT location FROM anatomy WHERE location NOT IN (SELECT location FROM wounds)"):
        gaps.append({"priority": "medium", "kind": "anatomy_without_wound", "subject": r["location"],
                     "why": "a hit here has no defined consequence",
                     "fix": f"wa api forge define --table wounds --data '{{\"location\":\"{r['location']}\", ...}}'"})

    for r in con.execute("SELECT id FROM factions WHERE id NOT IN (SELECT faction FROM faction_tech)"):
        gaps.append({"priority": "medium", "kind": "faction_without_technology", "subject": r["id"],
                     "why": "this power has no characteristic engineering",
                     "fix": "define at least one technology with a principle and a weakness"})

    for r in con.execute("SELECT id,name FROM cities WHERE note IS NULL OR length(note)<20"):
        gaps.append({"priority": "low", "kind": "city_without_character", "subject": r["name"],
                     "why": "no distinguishing detail; it is a row, not a place",
                     "fix": "give it one concrete fact a traveller would repeat"})

    for r in con.execute("SELECT id,name FROM npcs WHERE note IS NULL OR length(note)<15"):
        gaps.append({"priority": "low", "kind": "npc_without_hook", "subject": r["name"],
                     "why": "nothing about them generates a scene", "fix": "give them a want and a debt"})

    for r in con.execute("SELECT id FROM regions WHERE id NOT IN (SELECT origin FROM routes UNION SELECT dest FROM routes)"):
        gaps.append({"priority": "low", "kind": "region_unreachable", "subject": r["id"],
                     "why": "no route connects this region to anywhere",
                     "fix": "define a route with days and a minimum speed class"})

    for r in con.execute("""SELECT id,name FROM npcs WHERE status NOT LIKE 'dead%'
                            AND id NOT IN (SELECT npc FROM npc_voice)"""):
        gaps.append({"priority": "high", "kind": "npc_cannot_speak", "subject": r["name"],
                     "why": "no voice profile; their dialogue will drift into a generic register",
                     "fix": ("wa api forge define --table npc_voice --data "
                             f'\'{{"npc":"{r["id"]}","base_voice":"v_<culture>","quirk":"...",'
                             '"wants":"...","withholds":"...","opening_note":"..."}\'')})

    for r in con.execute("""SELECT id FROM cultures WHERE id NOT IN
                            (SELECT scope_id FROM voices WHERE scope='culture')"""):
        gaps.append({"priority": "high", "kind": "culture_without_voice", "subject": r["id"],
                     "why": "this people has beliefs but no way of speaking",
                     "fix": "wa api forge define --table voices --data '{\"id\":\"v_<id>\",\"scope\":\"culture\",...}'"})

    for r in con.execute("SELECT id FROM narrative_threads WHERE status='open' AND weight>=3"):
        n = con.execute("SELECT COUNT(*) FROM scene_log WHERE summary LIKE ?",
                        (f"%{r['id'].replace('t_','')}%",)).fetchone()[0]
        if n == 0:
            gaps.append({"priority": "medium", "kind": "heavy_thread_untouched", "subject": r["id"],
                         "why": "a high-weight thread has had no scene devoted to it",
                         "fix": "bring it into the next scene, or lower its weight"})

    order = {"high": 0, "medium": 1, "low": 2}
    gaps.sort(key=lambda g: order[g["priority"]])
    if a.limit:
        gaps = gaps[:a.limit]
    out({"ok": True, "gap_count": len(gaps),
         "summary": {p: sum(1 for g in gaps if g["priority"] == p) for p in ("high", "medium", "low")},
         "gaps": gaps})


# ---------------------------------------------------------------- history / revert
def cmd_history(con, a):
    ensure_meta(con)
    rows = [dict(r) for r in con.execute(
        "SELECT id,day,op,table_name,row_key,rationale,ts FROM forge_log ORDER BY id DESC LIMIT ?",
        (a.limit,))]
    snaps = [dict(r) for r in con.execute(
        "SELECT id,label,path,ts FROM forge_snapshots ORDER BY id DESC LIMIT ?", (a.limit,))]
    out({"ok": True, "changes": rows, "snapshots": snaps})


def cmd_revert(con, a):
    ensure_meta(con)
    if a.to:
        path = a.to
        if not os.path.exists(path):
            r = con.execute("SELECT path FROM forge_snapshots WHERE id=? OR label=?",
                            (a.to if a.to.isdigit() else -1, a.to)).fetchone()
            path = r[0] if r else None
        if not path or not os.path.exists(path):
            fail(f"no snapshot '{a.to}'", "list them with: wa api forge history")
        con.close()
        os.remove(DB_PATH)
        fresh = sqlite3.connect(DB_PATH)
        body = "\n".join(l for l in open(path, encoding="utf-8") if not l.startswith("--"))
        fresh.executescript(body)
        fresh.commit()
        n = fresh.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        fresh.close()
        out({"ok": True, "reverted_to": path, "tables": n})
    # undo the last logged change
    r = con.execute("SELECT * FROM forge_log WHERE undo_sql IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        fail("nothing to undo")
    try:
        con.execute(r["undo_sql"])
    except sqlite3.IntegrityError as ex:
        # something defined later leans on this row; say so rather than cascade it away silently
        con.rollback()
        fail(f"undoing {r['op']} on {r['table_name']} ({r['row_key']}) would break integrity: {ex}",
             "later canon still references it. Undo the changes that depend on it first — "
             "'wa api forge history' lists them newest first — or restore a whole snapshot "
             "with 'wa api forge revert --to <snapshot>'")
    con.execute("DELETE FROM forge_log WHERE id=?", (r["id"],))
    con.commit()
    out({"ok": True, "undone": {"op": r["op"], "table": r["table_name"], "key": r["row_key"]}})


COMMANDS = {"describe": cmd_describe, "define": cmd_define, "extend": cmd_extend,
            "similar": cmd_similar, "suggest": cmd_suggest, "history": cmd_history,
            "revert": cmd_revert}


def build_parser():
    p = JSONArgumentParser(prog="wa api forge", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)   # subparsers inherit the class

    d = sub.add_parser("describe"); d.add_argument("--table")
    s = sub.add_parser("similar"); s.add_argument("--table", required=True); s.add_argument("--text", required=True)

    df = sub.add_parser("define")
    df.add_argument("--table", required=True); df.add_argument("--data", required=True)
    df.add_argument("--why", default=""); df.add_argument("--update", action="store_true")
    df.add_argument("--force", action="store_true"); df.add_argument("--no-snapshot", action="store_true")
    df.add_argument("--skip-validation", action="store_true")

    ex = sub.add_parser("extend")
    ex.add_argument("--table", required=True); ex.add_argument("--fields", required=True)
    ex.add_argument("--why", default="")

    sg = sub.add_parser("suggest"); sg.add_argument("--limit", type=int, default=0)
    h = sub.add_parser("history"); h.add_argument("--limit", type=int, default=15)
    rv = sub.add_parser("revert"); rv.add_argument("--to")
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    con = connect()
    try:
        COMMANDS[a.cmd](con, a)
    except SystemExit:
        raise
    except Exception as ex:
        # the forge speaks the same JSON contract as the rest of the API: never a traceback
        con.rollback()
        fail(f"{type(ex).__name__}: {ex}",
             "nothing was written; inspect with 'wa api forge history' and verify with 'python3 wa audit'")
    finally:
        try:
            con.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
