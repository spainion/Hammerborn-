#!/usr/bin/env python3
"""
JSON interface to the engine.

Every command returns a single JSON object on stdout and exits 0 on success or 1 on
error. This exists so a language model, a script, or another program can drive the
world deterministically instead of parsing prose.

  python3 -m wandering_age.api state
  python3 -m wandering_age.api roll --attr perception --dc 14
  python3 -m wandering_age.api act --act kill_stranger --victim "a gleaner" --commit
  python3 -m wandering_age.api turn --action "I cut the choke-valve free" --skill engineering --dc 14

Errors are returned as {"ok": false, "error": "...", "hint": "..."} rather than raised,
so a caller never has to interpret a traceback.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wandering_age.paths import connect, DB_PATH, OMEGA  # noqa: E402
from wandering_age.mechanics import axis_movements  # noqa: E402
from wandering_age.progression import award_for, record_skill_use, xp_threshold  # noqa: E402
from wandering_age.combat import roll_damage, resolve_trauma, trauma_observation  # noqa: E402
from wandering_age.rolls import related_skill_modifiers  # noqa: E402


def out(payload: dict, code: int = 0):
    try:
        print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    raise SystemExit(code)


def fail(msg: str, hint: str = ""):
    out({"ok": False, "error": msg, "hint": hint}, 1)


class JSONArgumentParser(argparse.ArgumentParser):
    """Argument parser that preserves the API's one-JSON-object contract."""

    def error(self, message: str):
        fail(message, f"run '{self.prog} --help' for valid arguments")


def rows(con, sql, params=()):
    return [dict(r) for r in con.execute(sql, params)]


def one(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return dict(r) if r else None


def save_get(con, key, default=None):
    r = con.execute("SELECT value FROM save WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def save_set(con, key, value):
    con.execute(
        "INSERT INTO save VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def band(con, kind, value):
    return one(
        con,
        "SELECT name,effects FROM bands WHERE kind=? AND ? BETWEEN lo AND hi",
        (kind, int(value)),
    ) or {"name": "unknown", "effects": ""}


def modifier(score: int) -> int:
    return (score - 10) // 2


def _place_anchor(con, where, culture=None):
    """Resolve free prose about where someone is to a region id or a city key.

    `npcs.loc` and the audit both require a real place reference; the prose belongs in
    `loc_detail`. A culture is the fallback because everyone comes from somewhere.
    """
    where = (where or "").strip()
    place = None
    if where:
        place = one(con, "SELECT id FROM regions WHERE ? LIKE '%' || name || '%' "
                         "OR ? LIKE '%' || id || '%' LIMIT 1", (where, where))
        if not place:
            place = one(con, "SELECT lower(replace(name,' ','_')) id FROM cities "
                             "WHERE ? LIKE '%' || name || '%' LIMIT 1", (where,))
    if not place and culture:
        # a culture's home is sometimes a region and sometimes a city; both are real places
        cul = one(con, "SELECT region FROM cultures WHERE id=?", (culture,))
        home = (cul or {}).get("region")
        if home and one(con, "SELECT 1 FROM regions WHERE id=?", (home,)):
            return home
        if home and one(con, "SELECT 1 FROM cities WHERE lower(replace(name,' ','_'))=?", (home,)):
            return home
    return place["id"] if place else None


def _place_name(con, place_id):
    """The name a person would say for a place key, for prose that a player reads."""
    if not place_id:
        return ""
    named = one(con, "SELECT name FROM regions WHERE id=?", (place_id,)) or \
        one(con, "SELECT name FROM cities WHERE lower(replace(name,' ','_'))=?", (place_id,))
    return named["name"] if named else place_id


def _player_npc_id(con):
    """The id the living character holds, or would hold, in the world's registry of people.

    Shared so a preview names exactly the id a commit would write, collision and all.
    """
    recorded = save_get(con, "player_npc")
    if recorded:
        return recorded
    ident = {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")}
    name = save_get(con, "character") or ident.get("name") or "the character"
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "the_character"
    # somebody else may already answer to that name; the player does not overwrite them
    return base if not one(con, "SELECT 1 FROM npcs WHERE id=?", (base,)) else f"{base}_pc"


def _ensure_player_npc(con):
    """Register the living character as a person in the world, and return their npc id.

    A character who is nowhere in `npcs` cannot hold a claim, be named in a transfer, or
    be found by whoever comes after. Ownership resolves against `npcs`, so this is what
    makes the player a possible owner rather than a special case bolted onto property.
    Idempotent: it refreshes the row it already wrote rather than making a second one.
    """
    ident = {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")}
    name = save_get(con, "character") or ident.get("name") or "the character"
    npc_id = _player_npc_id(con)
    where = save_get(con, "location", "") or ""
    loc = _place_anchor(con, where, ident.get("culture")) or "ashflats"
    con.execute(
        "INSERT INTO npcs(id,name,status,loc,disposition,ghost,note,loc_detail) "
        "VALUES(?,?,'alive',?,'player',0,?,?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, status=excluded.status, "
        "loc=excluded.loc, note=excluded.note, loc_detail=excluded.loc_detail",
        (npc_id, name, loc, "The living player character.", where))
    voice = one(con, "SELECT id FROM voices WHERE scope='culture' AND scope_id=?",
                (ident.get("culture"),))
    if voice and not one(con, "SELECT 1 FROM npc_voice WHERE npc=?", (npc_id,)):
        # the register is the culture's; the wants are the player's own and the engine
        # does not presume to write them
        con.execute("INSERT INTO npc_voice(npc,base_voice,quirk,wants,withholds,opening_note) "
                    "VALUES(?,?,'','','',?)",
                    (npc_id, voice["id"],
                     "The player speaks for this character; the register is their culture's."))
    save_set(con, "player_npc", npc_id)
    return npc_id


def advance_world_days(con, days: int) -> dict:
    """Advance the calendar and every unresolved hook through one shared path."""
    if days < 0:
        fail("time only runs forwards", "days must be zero or greater")
    start_day = int(save_get(con, "day", 1))
    day = start_day + days
    save_set(con, "day", day)
    expired = []
    for hook in rows(con, "SELECT * FROM hooks WHERE resolved=0 AND clock_days IS NOT NULL"):
        elapsed = hook["elapsed"] + days
        if elapsed >= hook["clock_days"]:
            # A clock comes due once. Marking it resolved is what stops the same blood-feud
            # being narrated on every later elapse, and clamping elapsed to the clock keeps
            # the hook inside its own span instead of drifting past it forever.
            con.execute("UPDATE hooks SET elapsed=?, resolved=1 WHERE id=?",
                        (hook["clock_days"], hook["id"]))
            expired.append(hook["id"])
        else:
            con.execute("UPDATE hooks SET elapsed=? WHERE id=?", (elapsed, hook["id"]))
    society_events = _advance_society(con, start_day, day) if days else []
    return {"day": day, "expired_clocks": expired, "society_events": society_events}


# ----------------------------------------------------------------- commands
def _move_character(con, a, ident):
    """Record where the character now is. Returns the move, or None if none was asked for.

    Where someone stands is state like any other, and the engine owned no way to change
    it: `travel` resolves a journey, `discover` records that a place exists, and neither
    moves the body. This does, and it moves the character's registered person with them
    so ownership and society keep pointing at the same place.
    """
    where = getattr(a, "location", None)
    if where is None:
        if getattr(a, "commit", False):
            fail("state --commit writes nothing on its own",
                 'pass --location "<where the character is>" to record a move')
        return None
    where = where.strip()
    if not where:
        fail("a location must say where the character is",
             'example: --location "The Many Mile, Silt Market, under the awnings"')
    previous = save_get(con, "location")
    move = {"from": previous, "to": where,
            "place": _place_anchor(con, where, ident.get("culture")),
            "committed": bool(a.commit)}
    if not move["place"]:
        # not a refusal: the world is bigger than the tables, and a named nowhere is still
        # somewhere. The GM is told the engine could not anchor it, and can name a region.
        move["unanchored"] = ("no region or city in this name; the move is recorded as prose. "
                              "Include a known place if later commands should resolve it.")
    if a.commit:
        save_set(con, "location", where)
        _ensure_player_npc(con)
        con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                    (int(save_get(con, "day", 1)), f"moved to {where}"))
        con.commit()
    else:
        move["preview"] = "nothing was written; add --commit to record the move"
    return move


def cmd_state(con, a):
    hp, hp_max = int(save_get(con, "hp", 0)), int(save_get(con, "hp_max", 1))
    san, mor = int(save_get(con, "sanity", 50)), int(save_get(con, "morality", 50))
    ident = {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")}
    moved = _move_character(con, a, ident)
    payload = {
        "ok": True,
        "day": int(save_get(con, "day", 1)),
        "character": save_get(con, "character"),
        "location": save_get(con, "location"),
        "dead": hp <= 0,
        "vitals": {
            "hp": hp,
            "hp_max": hp_max,
            "blood_loss": int(save_get(con, "blood_loss", 0) or 0),
            "sanity": san,
            "sanity_band": band(con, "sanity", san),
            "morality": mor,
            "morality_band": band(con, "morality", mor),
            "omega": int(save_get(con, "omega", 0)),
        },
        "identity": ident,
        "attributes": {r["attr"]: r["score"] for r in con.execute("SELECT * FROM attributes")},
        "modifiers": {
            r["attr"]: modifier(r["score"]) for r in con.execute("SELECT * FROM attributes")
        },
        "skills": {
            r["id"]: r["rank"]
            for r in con.execute(
                "SELECT s.id, COALESCE(k.rank,0) rank FROM skills s "
                "LEFT JOIN skill_ranks k ON k.skill=s.id"
            )
        },
        "conscience_axes": {r["axis"]: r["value"] for r in con.execute("SELECT * FROM conscience_axes")},
        "inventory": rows(con, "SELECT * FROM inventory"),
        "conditions": rows(
            con,
            "SELECT c.id,c.name,c.effect,c.duration FROM active_conditions ac "
            "JOIN conditions c ON c.id=ac.condition",
        ),
        "open_wounds": rows(
            con,
            "SELECT aw.id, aw.wound, aw.location, w.blood_rate, w.severity, w.untreated "
            "FROM active_wounds aw JOIN wounds w ON w.id=aw.wound WHERE aw.treated=0",
        ),
        "threats": rows(con, "SELECT * FROM threats"),
        "clocks": rows(
            con,
            "SELECT id, hook, clock_days, elapsed, clock_days-elapsed AS days_left "
            "FROM hooks WHERE resolved=0 AND clock_days IS NOT NULL",
        ),
        "faction_standing": {
            r["id"]: r["player_rep"] for r in con.execute("SELECT id,player_rep FROM factions")
        },
        "arc": rows(con, "SELECT act,beat,status FROM arc_beats WHERE status IN ('active','pending') LIMIT 6"),
        "ghosts": rows(con, "SELECT id,intensity,manifestation FROM ghosts"),
    }
    if one(con, "SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_experience'"):
        payload["skill_progress"] = {
            r["skill"]: {"rank": r["rank"], "xp": r["xp"],
                         "next_rank_xp": xp_threshold(r["rank"]),
                         "attempts": r["attempts"], "successes": r["successes"],
                         "failures": r["failures"], "last_action": r["last_action"]}
            for r in con.execute(
                "SELECT se.*,COALESCE(sr.rank,0) rank FROM skill_experience se "
                "LEFT JOIN skill_ranks sr ON sr.skill=se.skill ORDER BY se.skill"
            )
        }
    if moved:
        payload["moved"] = moved
    drain = _hp_drain(con)
    if drain and not payload["dead"]:
        # the opening state of a campaign can already be fatal; say so at the top of the
        # session rather than letting the game master discover it on the first elapse
        payload["losing_hit_points"] = drain
    out(payload)


def _first_person_packet(con, action: str, resolution: dict | None, progression=None) -> dict:
    """Build a model-neutral narrative handoff entirely from resolved facts."""
    text = (action or "I hold still").strip().rstrip(".")
    first = text if text.lower().startswith("i ") else f"I {text[:1].lower() + text[1:]}"
    outcome = (resolution or {}).get("outcome")
    endings = {"critical": "It happens cleanly, faster than thought.",
               "success": "It works. I have the next second to live with it.",
               "failure": "It does not work. The lost second is already gone.",
               "fumble": "It goes wrong in my hands.",
               "impossible": "I try. The world does not bend for me."}
    violent = any(word in text.lower() for word in
                  ("fight", "fire", "shoot", "stab", "strike", "kill", "blade", "gun", "wound", "hit"))
    stress = (one(con, "SELECT first_person FROM stress_responses WHERE id='tunnel_vision'")
              if violent else None)
    assessment = (resolution or {}).get("attempt_assessment")
    return {"perspective": "first_person", "tense": "present", "player_action": action,
            "first_person": f"{first}. {endings.get(outcome, 'I wait for what follows.')}",
            "perceived_fact": stress["first_person"] if stress else None,
            "mechanical_outcome": outcome, "attempt_assessment": assessment,
            "experience": progression,
            "instruction": ("Continue in first-person present. Flat, exact, physical. Use one "
                            "bodily detail, never an external view, and never alter the roll."),
            "adapter": "This packet works with any LLM directly; no provider configuration is required."}


def cmd_roll(con, a):
    attr = one(con, "SELECT * FROM attributes WHERE attr LIKE ?", (f"{a.attr}%",))
    if not attr:
        fail(f"no attribute matching '{a.attr}'",
             "valid: " + ", ".join(r["attr"] for r in con.execute("SELECT attr FROM attributes")))
    # wounds, sanity and survival apply themselves to `resolve` and `shoot`; a bare
    # attribute check is the same body under the same conditions and must agree.
    # skill_id is None because the sanity band's penalty is specifically to ranged work.
    auto = _automatic_mods(con, None)
    breakdown = [{"source": f"{attr['attr']} {attr['score']}", "value": modifier(attr["score"])}]
    breakdown += [{"source": p["source"], "value": p["value"]} for p in auto]
    mod = sum(p["value"] for p in breakdown)
    die = random.randint(1, 20)
    total = die + mod
    res = {
        "ok": True, "attribute": attr["attr"], "score": attr["score"], "modifier": mod,
        # the same two keys every other rolling command uses: the parts, and the number
        # that added to the die gives the total. Nothing here has to be inferred.
        "modifier_total": mod, "breakdown": breakdown,
        "automatic_penalties": auto, "die": die, "total": total,
    }
    if a.dc is not None:
        res["dc"] = a.dc
        res["outcome"] = ("critical" if die == 20 else "fumble" if die == 1
                          else "success" if total >= a.dc else "failure")
    out(res)


def cmd_skill(con, a):
    sk = one(
        con,
        "SELECT s.*, COALESCE(k.rank,0) rank FROM skills s "
        "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id LIKE ?",
        (f"%{a.skill}%",),
    )
    if not sk:
        fail(f"no skill matching '{a.skill}'",
             "valid: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM skills")))
    attr = one(con, "SELECT * FROM attributes WHERE attr=?", (sk["attr"],))
    mod = modifier(attr["score"]) + sk["rank"]
    # this used to catch only "-2 to all" conditions, so the same character scored several
    # points better here than through `resolve`. One implementation, one answer.
    penalties = _automatic_mods(con, sk["id"])
    pen = sum(p["value"] for p in penalties)
    breakdown = [{"source": f"{sk['attr']} {attr['score']}", "value": modifier(attr["score"])},
                 {"source": f"{sk['id']} rank", "value": sk["rank"]}]
    breakdown += [{"source": p["source"], "value": p["value"]} for p in penalties]
    die = random.randint(1, 20)
    total = die + mod + pen
    res = {
        "ok": True, "skill": sk["id"], "attribute": sk["attr"], "rank": sk["rank"],
        # `modifier` is attribute and rank alone, which is not what was added to the die;
        # `modifier_total` is, and the breakdown shows every part of it. Reading `modifier`
        # beside `die` used to give a total the engine never rolled.
        "modifier": mod, "modifier_total": mod + pen, "breakdown": breakdown,
        "penalties": penalties,
        # same list under the name every other rolling command uses, so a caller does not
        # have to know which key this particular command chose
        "automatic_penalties": penalties, "die": die, "total": total,
        "example_dcs": sk["example_dcs"],
    }
    if a.dc is not None:
        res["dc"] = a.dc
        res["outcome"] = ("critical" if die == 20 else "fumble" if die == 1
                          else "success" if total >= a.dc else "failure")
    out(res)


def cmd_attack(con, a):
    z = one(con, "SELECT * FROM hit_zones WHERE zone LIKE ?", (f"%{a.zone}%",))
    if not z:
        fail(f"no hit zone matching '{a.zone}'",
             "valid: " + ", ".join(r["zone"] for r in con.execute("SELECT zone FROM hit_zones")))
    sk = one(
        con,
        "SELECT s.attr, COALESCE(k.rank,0) rank FROM skills s "
        "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id=?",
        (a.skill,),
    )
    if not sk:
        fail(f"unknown combat skill '{a.skill}'",
             "valid: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM skills")))
    attr = one(con, "SELECT * FROM attributes WHERE attr=?", (sk["attr"],))
    mod = modifier(attr["score"]) + sk["rank"]
    # a called shot is made by the same wounded, thirsty, unravelling body as every other
    # roll; this used to see only the sanity band, and miss bleeding and survival entirely
    sb = band(con, "sanity", int(save_get(con, "sanity", 50)))["name"]
    auto = _automatic_mods(con, a.skill)
    sanity_penalty = sum(p["value"] for p in auto)
    breakdown = [{"source": f"{sk['attr']} {attr['score']}", "value": modifier(attr["score"])},
                 {"source": f"{a.skill} rank", "value": sk["rank"]}]
    breakdown += [{"source": p["source"], "value": p["value"]} for p in auto]
    die = random.randint(1, 20)
    total = die + mod + sanity_penalty
    hit = die == 20 or (die != 1 and total >= z["dc"])
    res = {
        "ok": True, "zone": z["zone"], "region": z["region"], "dc": z["dc"],
        # `modifier` is skill and attribute; `modifier_total` is what the die was actually
        # added to, so the printed arithmetic works without knowing which keys to sum
        "die": die, "modifier": mod, "modifier_total": mod + sanity_penalty,
        "breakdown": breakdown, "sanity_penalty": sanity_penalty,
        "automatic_penalties": auto, "sanity_band": sb, "total": total,
        "outcome": "critical" if die == 20 else "fumble" if die == 1 else ("hit" if hit else "miss"),
    }
    if hit:
        res["damage_multiplier"] = z["dmg_mult"]
        res["effect"] = z["effect"]
        if z["condition"]:
            res["inflicts"] = one(con, "SELECT * FROM conditions WHERE id=?", (z["condition"],))
    out(res)


def cmd_act(con, a):
    act = one(con, "SELECT * FROM acts WHERE id=?", (a.act,))
    if not act:
        fail(f"unknown act '{a.act}'",
             "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM acts")))
    ident = {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")}
    base = act["base_weight"]
    mult, factors = 1.0, []
    for stype in ("culture", "bloodline", "upbringing", "formative"):
        sid = ident.get(stype)
        if not sid:
            continue
        w = one(
            con,
            "SELECT multiplier,note FROM conscience_weights "
            "WHERE source_type=? AND source_id=? AND act=?",
            (stype, sid, a.act),
        )
        m = w["multiplier"] if w else 1.0
        mult *= m
        factors.append({"source": stype, "id": sid, "multiplier": m,
                        "teaching": w["note"] if w else "no specific teaching"})
    hab = one(con, "SELECT * FROM habituation WHERE act=?", (a.act,)) or {"count": 0}
    n = hab["count"]
    hab_mult = 1.0 if n == 0 else max(0.35, 1.0 - 0.14 * math.log(n + 1, 1.6))
    mult *= hab_mult
    factors.append({"source": "habituation", "id": f"{n} prior", "multiplier": round(hab_mult, 3),
                    "teaching": "each repetition lands lighter, which is the danger"})
    # "nothing prepares anyone for the first one" is not a fact about violence in
    # particular. Keyed to that one category, a first torture, a first enslavement and a
    # first betrayal all reported "0 prior" and carried no first-time weight at all. What
    # marks the acts it should cover is that they cost the character something, which the
    # table already states as a positive base weight; restorative acts carry a negative one.
    first = base > 0 and n == 0
    if first:
        mult *= 1.6
        factors.append({"source": "first_time", "id": "never before", "multiplier": 1.6,
                        "teaching": "nothing prepares anyone for the first one"})
    resolved = round(base * mult)

    san = int(save_get(con, "sanity", 50))
    delta = -round(resolved * 0.55) if base > 0 else round(abs(resolved) * 0.35)
    new_san = max(0, min(100, san + delta))
    axes = {r["axis"]: r["value"] for r in con.execute("SELECT axis,value FROM conscience_axes")}
    movements = axis_movements(act["category"], resolved, axes)

    res = {
        "ok": True, "act": act["id"], "name": act["name"], "category": act["category"],
        "victim": a.victim, "base_weight": base, "multiplier": round(mult, 3),
        "resolved_weight": resolved, "factors": factors, "first_time": first,
        "sanity": {"before": san, "after": new_san, "delta": delta,
                   "band_before": band(con, "sanity", san)["name"],
                   "band_after": band(con, "sanity", new_san)["name"]},
        "committed": bool(a.commit),
        "axis_movements": movements,
    }
    if a.commit:
        for movement in movements:
            con.execute("UPDATE conscience_axes SET value=? WHERE axis=?",
                        (movement["after"], movement["axis"]))
        save_set(con, "sanity", new_san)
        con.execute("UPDATE habituation SET count=count+1, current_mult=? WHERE act=?",
                    (hab_mult, a.act))
        day = int(save_get(con, "day", 1))
        con.execute(
            "INSERT INTO conscience_log(day,act,victim,base,modified,reasoning) VALUES(?,?,?,?,?,?)",
            (day, a.act, a.victim or "", base, resolved,
             json.dumps({k: ident.get(k) for k in ("culture", "bloodline", "upbringing", "formative")})),
        )
        con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                    (day, f"act {a.act} ({a.victim or 'unnamed'}) weight {resolved:+d}"))
        con.commit()
    out(res)


def _severity_ladder(con):
    """The order the wounds table itself puts its severities in.

    Ranking each severity by the worst bleed any wound of that class carries yields the
    ladder the data already believes in - moderate, crippling, severe, critical,
    catastrophic, fatal - so nothing here is a number of mine.
    """
    return [r["severity"] for r in con.execute(
        "SELECT severity FROM wounds GROUP BY severity ORDER BY MAX(blood_rate),severity")]


def _wound_hp_cost(con, wound):
    """What a wound costs in hit points, read out of the tables rather than invented.

    The immediate cost is the greater of the wound's own blood_rate - the blood it takes
    in its first round - and its rank on the severity ladder above, so a broken rib that
    does not bleed still costs something and a femoral costs what it pours. blood_rate
    then keeps taking more through `elapse`. A severity the healing table calls death
    both untended and treated takes the whole body, because that is what the table says
    such a wound does.
    """
    ladder = _severity_ladder(con)
    rank = ladder.index(wound["severity"]) + 1 if wound["severity"] in ladder else 1
    damage = max(int(wound["blood_rate"] or 0), rank)
    heal = one(con, "SELECT untended_days,treated_days FROM healing WHERE severity=?",
               (wound["severity"],))
    unsurvivable = bool(heal) and all("death" in (heal[k] or "").lower()
                                      for k in ("untended_days", "treated_days"))
    hp = int(save_get(con, "hp", 0) or 0)
    if unsurvivable:
        damage = max(damage, hp)
    return {"damage": damage, "severity": wound["severity"], "severity_rank": rank,
            "severity_ranks": len(ladder), "blood_rate": wound["blood_rate"],
            "unsurvivable": unsurvivable,
            "basis": ("severity rank on the wounds table's own ladder, or the wound's "
                      "blood_rate, whichever is greater; a severity the healing table "
                      "calls death untended and treated takes the whole body")}


def cmd_wound(con, a):
    an = one(con, "SELECT * FROM anatomy WHERE location LIKE ?", (f"%{a.location}%",))
    if not an:
        fail(f"unknown location '{a.location}'",
             "valid: " + ", ".join(r["location"] for r in con.execute("SELECT location FROM anatomy")))
    # A mechanism is validated exactly as a location is: an unrecognised one is refused
    # with the valid values rather than quietly falling through to whatever else matches.
    known = [r["mechanism"] for r in con.execute(
        "SELECT DISTINCT mechanism FROM wounds WHERE mechanism<>'any' ORDER BY mechanism")]
    asked = (a.mechanism or "any").strip().lower()
    # 'any' is what the caller passes when the fiction names no mechanism, and it is the
    # table's own fallback marker; anything else must name a mechanism the table knows.
    mechanism = "any"
    if asked != "any":
        hits = ([m for m in known if m.lower() == asked]
                or [m for m in known if asked in m.lower()])
        if len(hits) != 1:
            fail(f"unknown mechanism '{a.mechanism}'" if not hits
                 else f"ambiguous mechanism '{a.mechanism}'",
                 "valid: " + ", ".join(hits or known))
        mechanism = hits[0]
    cands = rows(con, "SELECT * FROM wounds WHERE location=? AND mechanism=?",
                 (an["location"], mechanism))
    generic = mechanism == "any"
    if not cands and not generic:
        # mechanism='any' is the table's fallback for a location with no entry for this
        # mechanism, not a second roll that can turn a blunt blow into a fatal one.
        cands = rows(con, "SELECT * FROM wounds WHERE location=? AND mechanism='any'",
                     (an["location"],))
        generic = True
    if not cands:
        valid = [r["mechanism"] for r in con.execute(
            "SELECT DISTINCT mechanism FROM wounds WHERE location=? ORDER BY mechanism", (an["location"],)
        )]
        fail(f"no {a.mechanism!r} wound for {an['location']}", "valid mechanisms: " + ", ".join(valid))
    # `incoming` and `shoot` have already rolled which structure was struck and read the
    # wound off it. Re-rolling here would resolve severity twice and let the second roll
    # quietly overrule the first, so a caller may name the row it was handed.
    requested_wound = getattr(a, "wound", None)
    if requested_wound:
        named = one(con, "SELECT * FROM wounds WHERE id=?", (requested_wound,))
        if not named:
            fail(f"unknown wound '{requested_wound}'",
                 "valid for this location: " + ", ".join(sorted(c["id"] for c in cands)))
        if named["location"] != an["location"]:
            fail(f"{named['id']} is a {named['location']} wound, not a {an['location']} one",
                 "pass --location " + named["location"] + ", or drop --wound")
        w = named
        generic = named["mechanism"] == "any"
    else:
        w = random.choice(cands)
    cost = _wound_hp_cost(con, w)
    hp = int(save_get(con, "hp", 0) or 0)
    res = {"ok": True, "anatomy": an, "mechanism": mechanism,
           "wound_row": "any" if generic else mechanism,
           "wound": w, "damage": cost,
           "hp": {"before": hp, "damage": cost["damage"], "after": max(0, hp - cost["damage"])},
           "committed": bool(a.commit)}
    if a.commit:
        con.execute("INSERT INTO active_wounds(wound,location,day_taken) VALUES(?,?,?)",
                    (w["id"], an["location"], int(save_get(con, "day", 1))))
        bl = int(save_get(con, "blood_loss", 0) or 0) + w["blood_rate"]
        save_set(con, "blood_loss", bl)
        save_set(con, "hp", max(0, hp - cost["damage"]))
        con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                    (int(save_get(con, "day", 1)),
                     f"{w['id']} at {an['location']} ({mechanism}) cost {cost['damage']} hp"))
        con.commit()
        res["blood_loss"] = bl
        res["shock"] = one(con, "SELECT * FROM shock_states WHERE ? BETWEEN lo AND hi", (bl,))
        res["dead"] = max(0, hp - cost["damage"]) <= 0
    out(res)


def _stated_dc(text):
    """Every treatment and every cure states its own DC; there is no fallback for one."""
    match = re.search(r"\bDC\s*(\d+)\b", text or "", re.IGNORECASE)
    return int(match.group(1)) if match else None


def _shock_penalty(con):
    """The penalty the character's current blood loss already imposes, from shock_states."""
    state = one(con, "SELECT name,effect FROM shock_states WHERE ? BETWEEN lo AND hi",
                (int(save_get(con, "blood_loss", 0) or 0),))
    match = re.search(r"-(\d+)", (state or {}).get("effect", "") or "")
    return (state or {}).get("name"), (-int(match.group(1)) if match else 0)


def _relieve_blood_loss(con, active):
    """Blood loss is a track that only ever climbed. Closing a bleed has to move it back.

    Every source that raises `blood_loss` — `wound`, `shoot`, a failed `treat` — adds the
    wound's own `blood_rate`, so a successful treatment removes exactly that rate again:
    it is the accrual you just stopped. When nothing is left open — no untreated wound
    that bleeds, no bleeding condition — the track has no source at all and reads zero.
    Hit points are not given back; blood loss is the shock track, not the injury.
    """
    before = int(save_get(con, "blood_loss", 0) or 0)
    after = max(0, before - int((active or {}).get("blood_rate") or 0))
    still_open = one(con, "SELECT COUNT(*) n FROM active_wounds aw JOIN wounds w ON w.id=aw.wound "
                          "WHERE aw.treated=0 AND COALESCE(w.blood_rate,0) > 0")["n"]
    bleeding = one(con, "SELECT 1 FROM active_conditions WHERE condition='bleeding'")
    cleared = not still_open and not bleeding
    if cleared:
        after = 0
    save_set(con, "blood_loss", after)
    state = one(con, "SELECT name,effect FROM shock_states WHERE ? BETWEEN lo AND hi", (after,))
    return {"before": before, "after": after,
            "sources_remaining": {"bleeding_wounds": still_open, "bleeding_condition": bool(bleeding)},
            "cleared": cleared,
            "shock": dict(state) if state else None,
            "note": ("nothing is bleeding now; the shock track has no source left"
                     if cleared else "the rate you stopped is off the track; the rest is still open")}


def cmd_treat(con, a):
    """Attempt real first aid on an active wound or condition, at the DC the table states.

    Two things this refuses to do: invent a difficulty for something the tables say cannot
    be treated, and let a failed attempt be free. A failure costs the patient another
    round of what you were trying to stop, which raises blood loss and shock, so the next
    attempt is harder than the last.
    """
    wanted = getattr(a, "condition", None)
    select = ("SELECT aw.id active_id,aw.wound,aw.location,aw.day_taken,aw.treated,aw.note,"
              "w.severity,w.blood_rate,w.treatment,w.untreated FROM active_wounds aw "
              "JOIN wounds w ON w.id=aw.wound ")
    treatable = "AND TRIM(LOWER(COALESCE(w.treatment,''))) NOT IN ('none','') "
    active = cond = None
    if wanted:
        cond = one(con, "SELECT c.*,ac.day_applied FROM active_conditions ac "
                        "JOIN conditions c ON c.id=ac.condition WHERE ac.condition LIKE ?",
                   (f"%{wanted}%",))
        if not cond:
            live = [r["condition"] for r in con.execute("SELECT condition FROM active_conditions")]
            fail(f"'{wanted}' is not an active condition",
                 "active: " + (", ".join(live) if live else "none"))
    elif a.id is not None:
        active = one(con, select + "WHERE aw.id=? AND aw.treated=0", (a.id,))
        if not active:
            fail(f"no untreated wound with id {a.id}", "use 'wa api state' to list active wounds")
    else:
        active = one(con, select + "WHERE aw.treated=0 " + treatable +
                     "ORDER BY w.blood_rate DESC,aw.id LIMIT 1")
        if not active:
            # first aid falls to the conditions when no wound can be helped, which is how
            # bleeding, infection and sepsis are cleared at all
            cond = one(con, "SELECT c.*,ac.day_applied FROM active_conditions ac "
                            "JOIN conditions c ON c.id=ac.condition "
                            "WHERE c.cure LIKE '%DC%' ORDER BY ac.day_applied,c.id LIMIT 1")
    if not active and not cond:
        beyond = rows(con, select + "WHERE aw.treated=0")
        fail("no matching untreated wound or condition",
             ("beyond treatment: " + ", ".join(f"{r['wound']} ({r['treatment']})" for r in beyond))
             if beyond else "use 'wa api state' to list active wounds and conditions")

    subject = active or cond
    source = (active["treatment"] if active else cond["cure"]) or ""
    dc = _stated_dc(source)
    if dc is None:
        # heart_pen's treatment is "None"; a DC here would be a number the table refuses
        # to give, and a good roll would then undo a wound the table calls fatal.
        fail(f"{subject['wound'] if active else cond['id']} states no treatment check",
             (f"the table gives: {source or 'nothing'}" +
              (f"; untreated: {active['untreated']}" if active else "")))

    sk = one(con, "SELECT s.attr,COALESCE(k.rank,0) rank FROM skills s "
                  "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id='medicine'")
    attr = one(con, "SELECT score FROM attributes WHERE attr=?", (sk["attr"],))
    shock_name, shock_mod = _shock_penalty(con)
    mod = modifier(attr["score"]) + sk["rank"] + shock_mod
    die = random.randint(1, 20)
    total = die + mod
    success = die == 20 or (die != 1 and total >= dc)
    day = int(save_get(con, "day", 1))
    result = {"ok": True, "die": die, "modifier": mod, "total": total, "dc": dc,
              "shock": {"state": shock_name, "modifier": shock_mod},
              "outcome": "critical" if die == 20 else "fumble" if die == 1 else
                         "success" if success else "failure",
              "committed": bool(a.commit and success)}
    if active:
        result.update({"active_wound_id": active["active_id"], "wound": active["wound"],
                       "location": active["location"], "treatment": active["treatment"]})
    else:
        result.update({"condition": cond["id"], "cure": cond["cure"], "effect": cond["effect"]})

    if a.commit and success:
        if active:
            con.execute("UPDATE active_wounds SET treated=1,note=? WHERE id=?",
                        (a.note or "stabilised with medicine", active["active_id"]))
            con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                        (day, f"treated {active['wound']} at {active['location']}"))
        else:
            con.execute("DELETE FROM active_conditions WHERE condition=?", (cond["id"],))
            con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                        (day, f"treated {cond['id']} ({cond['cure']})"))
        result["blood_loss"] = _relieve_blood_loss(con, active)
        con.commit()
    elif a.commit:
        # a failed attempt is not free: the wound bleeds another round under your hands,
        # or the condition takes the toll its own effect text states
        cost = {"blood_loss": 0, "hp": 0}
        if active:
            was = int(save_get(con, "blood_loss", 0) or 0)
            bl = was + int(active["blood_rate"] or 0)
            save_set(con, "blood_loss", bl)
            cost["blood_loss"] = int(active["blood_rate"] or 0)
            shock = one(con, "SELECT name,effect FROM shock_states WHERE ? BETWEEN lo AND hi", (bl,))
            result["blood_loss"] = {"before": was, "after": bl, "cleared": False,
                                    "shock": dict(shock) if shock else None,
                                    "note": "the wound bled another round under your hands"}
        else:
            rate = _condition_hp_rate(cond)
            if rate:
                hp = int(save_get(con, "hp", 0) or 0)
                save_set(con, "hp", max(0, hp - rate["amount"]))
                cost["hp"] = rate["amount"]
                result["hp"] = {"before": hp, "after": max(0, hp - rate["amount"])}
        result["cost_of_failure"] = cost
        con.commit()
    out(result)


def cmd_clock(con, a):
    seq, total, unpriced = [], 0.0, []
    for name in a.actions:
        r = one(con, "SELECT * FROM action_costs WHERE action LIKE ?", (f"%{name}%",))
        if r:
            seq.append(r)
            total += r["seconds"]
        else:
            seq.append({"action": name, "seconds": None, "note": "unknown; GM must price it"})
            unpriced.append(name)
    payload = {"ok": True, "sequence": seq, "total_seconds": round(total, 1),
               "opponent_closes_metres": round(total * 1.4, 1),
               "opponent_snap_shots": int(total // 1.0),
               "opponent_aimed_shots": int(total // 2.5)}
    if unpriced:
        # the totals below are a floor, not an answer; say so rather than let them read as one
        payload["unpriced_actions"] = unpriced
        payload["totals_are_incomplete"] = (
            f"{len(unpriced)} action(s) have no cost in action_costs, so every total here is a "
            "lower bound. Price them with `wa api forge define --table action_costs` before "
            "narrating how far the opponent got.")
    out(payload)


# A weapon's damage type, in the vocabulary the wounds table uses for `mechanism`.
WEAPON_MECHANISM = {
    "ballistic": "gunshot",
    "blunt": "blunt",
    "cutting": "blade",
    "cleaving": "blade",
    "impaling": "blade",
    "hooking": "blade",
    "energy": "fire/aether",
}

RISK_SEVERITY = {"routine": 0, "dangerous": 1, "severe": 2, "lethal": 3}


def _attempt_consequence(*, outcome: str, margin: int, risk: str, consequence: str) -> dict:
    """Translate failure into consequences without inventing anatomical results."""
    base = RISK_SEVERITY[risk]
    escalation = 1 if outcome in {"fumble", "impossible"} or margin <= -10 else 0
    level = min(3, base + escalation) if outcome not in {"success", "critical"} else 0
    labels = ("none", "setback", "serious", "potentially_fatal")
    bodily = level >= 2 and consequence == "bodily"
    packet = {
        "risk": risk, "domain": consequence, "level": level, "severity": labels[level],
        "action_still_attempted": True,
        "world_response": (
            "The attempt succeeds without an additional consequence." if level == 0 else
            "The world takes time, position, equipment, or safety in payment." if level == 1 else
            f"The failure has serious consequences in the {consequence} domain; resolve them explicitly."),
        "immutable": "Failure is not inaction: preserve the attempt and its consequence.",
    }
    if bodily:
        packet["required_followup"] = (
            "Call `wa api wound --location <actual location> --mechanism <actual mechanism> --commit` "
            "or the relevant `shoot` command; do not invent injury, survival, or death.")
    if level == 3:
        packet["mortality"] = "Death is possible if the resolved trauma or elapsed bleeding reaches it."
    return packet


def _constrain_attempt(*, limit: str, risk: str, consequence: str, rank: int,
                       total: int, dc: int, die: int,
                       rolled_outcome: str) -> tuple[str, dict]:
    """Apply hard ceilings without forbidding the character from trying.

    A limit is the game master's standing judgement that the declared *result* is not
    available to this character, so the die must not overturn it. Gating `knowledge` on
    rank and `ability` on a missed roll made both nearly inert — a trained character or a
    lucky one produced the impossible result anyway, which is the "a natural 20 is not
    magic" rule failing exactly where it is needed. All three limits now hold regardless
    of the roll; they differ in how the failure reads, not in whether it applies.
    """
    reason = None
    outcome = rolled_outcome
    if limit == "physics":
        outcome = "impossible"
        reason = "The declared result violates the world's physical laws; luck cannot make it happen."
    elif limit == "knowledge":
        outcome = "fumble" if die == 1 else "failure"
        reason = ("The character lacks the trained knowledge needed to produce the declared result."
                  if rank <= 0 else
                  "The declared result needs knowledge this character was never taught; "
                  "their rank in the skill does not supply it.")
    elif limit == "ability":
        outcome = "fumble" if die == 1 or dc - total >= 10 else "failure"
        reason = "The attempt exceeds this character's present ability under these conditions."
    assessment = {
        "limit": limit, "declared_action_allowed": True,
        "declared_result_possible": limit in (None, "", "none"), "reason": reason,
        "rolled_outcome": rolled_outcome, "final_outcome": outcome,
        "consequence": _attempt_consequence(
            outcome=outcome, margin=total - dc, risk=risk, consequence=consequence),
    }
    return outcome, assessment


def _governing_attribute(con, requested: str | None, text: str) -> str:
    """Choose only from the character's canonical attributes for a new skill."""
    valid = {r["attr"] for r in con.execute("SELECT attr FROM attributes")}
    if requested:
        if requested not in valid:
            fail(f"unknown governing attribute '{requested}'", "valid: " + ", ".join(sorted(valid)))
        return requested
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    cues = {
        "mechanical_prowess": {"machine", "repair", "build", "gear", "engine", "craft"},
        "steam_mastery": {"steam", "boiler", "pressure", "valve", "tread"},
        "aetheric_affinity": {"aether", "resonator", "cell", "technomancy"},
        "intelligence": {"know", "study", "read", "reason", "plan", "language"},
        "perception": {"find", "track", "aim", "notice", "search", "listen"},
        "endurance": {"survive", "resist", "breathe", "march", "hunger", "pain"},
        "strength": {"lift", "break", "wrestle", "strike", "force", "climb"},
        "agility": {"dodge", "balance", "sneak", "jump", "ride", "move"},
    }
    scored = [(len(words & terms), attr) for attr, terms in cues.items() if attr in valid]
    score, choice = max(scored, default=(0, "intelligence"))
    return choice if score else ("intelligence" if "intelligence" in valid else sorted(valid)[0])


def cmd_turn(con, a):
    """Resolve, narrate and optionally persist one player action end to end."""
    if a.advance_days < 0:
        fail("time only runs forwards", "--advance-days must be zero or greater")
    if not a.skill:
        # `--skill` is what makes a turn resolve. Without it nothing is rolled, so a --dc
        # or --attribute here means the GM asked for a test that would never have happened.
        if a.dc is not None:
            fail("a --dc was given but no --skill, so nothing would be rolled",
                 "name the skill being tested: --skill <id>, or use `wa api roll --attr <attr> "
                 "--dc <n>` for a bare attribute check")
        if a.attribute:
            fail("--attribute only chooses which attribute a newly learned skill hangs off",
                 "for a bare attribute check use `wa api roll --attr " + str(a.attribute) +
                 "`; to learn a skill use --skill <name> --learn --commit")
    result = {"ok": True, "action": a.action, "committed": bool(a.commit),
              "resolution": None, "world": {}}
    progression = None
    learned_skill = None
    if not a.skill and (getattr(a, "adhoc", None) or getattr(a, "mods", "")):
        # nothing is rolled without a skill, so named modifiers have nothing to modify —
        # but a ruling was still made, and rulings are counted wherever they are made
        result["adhoc_recorded"] = _log_adhoc(con, getattr(a, "adhoc", None))
        result["note"] = ("no --skill, so nothing was rolled and --mods/--adhoc changed no "
                          "outcome; any ad hoc ruling was still counted for `promote`")
    if a.skill:
        sk = one(con,
                 "SELECT s.*, COALESCE(k.rank,0) rank FROM skills s "
                 "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id LIKE ?",
                 (f"%{a.skill}%",))
        if not sk:
            # an attribute is not a skill; proposing to invent one would bind a duplicate
            # concept to the wrong attribute and pollute the skills table permanently
            if one(con, "SELECT attr FROM attributes WHERE attr=?", (a.skill,)):
                fail(f"'{a.skill}' is an attribute, not a skill",
                     f"for a bare attribute check use `wa api roll --attr {a.skill} --dc <n>`; "
                     "for a trained capability name the skill, e.g. --skill navigation")
            similar = rows(con, "SELECT id,attr,description FROM skills WHERE id LIKE ? LIMIT 5",
                           (f"%{a.skill}%",))
            attr = _governing_attribute(con, a.attribute, f"{a.skill} {a.action}")
            if a.learn:
                if not a.commit:
                    fail("learning a new skill requires --commit",
                         "preview the proposed definition without --learn, or add --commit")
                skill_id = re.sub(r"[^a-z0-9]+", "_", a.skill.lower()).strip("_")
                from wandering_age.forge import learn_skill
                try:
                    learned_skill = learn_skill(
                        con, skill_id=skill_id, attribute=attr,
                        description=f"Learned through play: {a.action.strip()}",
                        rationale=f"Player introduced and used '{a.skill}' during a committed turn")
                except ValueError as ex:
                    fail(str(ex), "choose a unique skill name and a canonical attribute")
                sk = one(con,
                         "SELECT s.*, COALESCE(k.rank,0) rank FROM skills s "
                         "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id=?", (skill_id,))
            else:
                out({"ok": False, "error": f"no skill matching '{a.skill}'", "similar": similar,
                     "adaptive_expansion": {
                         "workflow": ["retry turn with --learn --commit to adopt the proposed skill",
                                      "forge similar --table skills --text ...",
                                      "forge define --table skills --data ... --why ..."],
                         "ready_data": {"id": re.sub(r"[^a-z0-9]+", "_", a.skill.lower()).strip("_"),
                                        "name": a.skill.strip().title(), "attr": attr,
                                        "description": a.action,
                                        "example_dcs": "DC 8 routine; DC 11 pressured; DC 14 dangerous"},
                         "note": "Use --learn --commit for frictionless, explicit adoption; typos remain previews."
                     }}, 1)
        attr = one(con, "SELECT * FROM attributes WHERE attr=?", (sk["attr"],))
        mod = modifier(attr["score"]) + sk["rank"]
        support = related_skill_modifiers(con, primary=sk["id"], action=a.action,
                                          requested=a.support)
        if support["unknown"]:
            fail("unknown supporting skill(s)", ", ".join(support["unknown"]))
        mod += support["total"]
        # the action is itself a description of the scene, and --situation adds whatever
        # the sentence did not say. One inference over both, so a modifier named in the
        # action and repeated in the situation is still applied once.
        scene_text = " ".join(part for part in (a.action, getattr(a, "situation", None)) if part)
        scene = _scene_modifiers(con, mods=getattr(a, "mods", ""), adhoc=getattr(a, "adhoc", None),
                                 situation=scene_text, applies_class=_skill_class(sk["id"]))
        if scene["mismatched"]:
            result["mismatched_modifiers"] = scene["mismatched"]
        if scene["unknown"]:
            result["unknown_modifiers"] = scene["unknown"]
            result["hint"] = "see: wa api modifiers"
        result["adhoc_recorded"] = scene["adhoc_recorded"]
        named = [{"source": m["id"], "value": m["value"], "guidance": m["guidance"]}
                 for m in scene["applied"]]
        inferred = scene["inferred"]
        mod += sum(item["value"] for item in scene["parts"])
        declared = [item.strip() for item in a.context.split(",") if item.strip()]
        action_class = "melee" if sk["id"] == "brawl" else "ranged" if sk["id"] == "gunplay" else "any"
        identity, identity_dormant = _identity_effects(con, sk["id"], action_class, declared)
        mod += sum(item["value"] for item in identity)
        auto = _automatic_mods(con, sk["id"])
        mod += sum(x["value"] for x in auto)
        die = random.randint(1, 20)
        total = die + mod
        dc = a.dc if a.dc is not None else 11
        rolled_outcome = ("critical" if die == 20 else "fumble" if die == 1
                          else "success" if total >= dc else "failure")
        outcome, assessment = _constrain_attempt(
            limit=a.limit, risk=a.risk, consequence=a.consequence,
            rank=sk["rank"], total=total, dc=dc,
            die=die, rolled_outcome=rolled_outcome)
        result["resolution"] = {"skill": sk["id"], "die": die, "modifier": mod,
                                "automatic_penalties": auto, "total": total, "dc": dc,
                                "margin": total - dc, "outcome": outcome,
                                "attempt_assessment": assessment}
        result["resolution"]["supporting_skills"] = support
        result["resolution"]["inferred_from_action"] = inferred
        result["resolution"]["named_modifiers"] = scene["applied"]
        result["resolution"]["identity_effects"] = identity
        crit = _check_critical(con, outcome, dc, total)
        if crit:
            result["resolution"]["critical_effect"] = crit
        if identity_dormant:
            result["resolution"]["identity_dormant"] = identity_dormant
        result["resolution"]["modifier_breakdown"] = (
            [{"source": f"{sk['attr']} {attr['score']}", "value": modifier(attr["score"])},
             {"source": f"{sk['id']} rank", "value": sk["rank"]}]
            + support["applied"]
            + named
            + [{"source": f"{item['modifier']} (action)", "value": item["value"],
                "guidance": item["guidance"]} for item in inferred]
            + [{"source": item["source"], "value": item["value"], "guidance": item["note"]}
               for item in identity]
            + auto)
        projected = award_for(outcome, dc, mod)
        progression = {"committed": False, "projected_xp": projected, "skill": sk["id"]}
        if a.commit:
            progression = record_skill_use(
                con, skill=sk["id"], action=a.action, dc=dc, die=die, total=total,
                outcome=outcome, modifier=mod, day=int(save_get(con, "day", 1)))
            progression["committed"] = True
            con.commit()
        result["progression"] = progression
        if learned_skill:
            result["learned_skill"] = learned_skill
    if a.advance_days:
        if a.commit:
            result["world"].update(advance_world_days(con, a.advance_days))
            con.commit()
        else:
            result["world"]["preview_days"] = a.advance_days
    if a.bleed:
        open_w = rows(con, "SELECT w.blood_rate FROM active_wounds aw JOIN wounds w ON w.id=aw.wound "
                           "WHERE aw.treated=0")
        loss = sum(r["blood_rate"] for r in open_w)
        if loss:
            hp = max(0, int(save_get(con, "hp", 0)) - loss)
            blood_loss = int(save_get(con, "blood_loss", 0) or 0) + loss
            if a.commit:
                save_set(con, "hp", hp); save_set(con, "blood_loss", blood_loss); con.commit()
            result["world"]["bleeding"] = {
                "hp_lost": loss, "hp_now": hp, "blood_loss": blood_loss,
                "shock": one(con, "SELECT * FROM shock_states WHERE ? BETWEEN lo AND hi", (blood_loss,)),
                "dead": hp <= 0, "committed": bool(a.commit)}
    san = int(save_get(con, "sanity", 50))
    result["state"] = {"hp": int(save_get(con, "hp", 0)),
                       "hp_max": int(save_get(con, "hp_max", 1)), "sanity": san,
                       "sanity_band": band(con, "sanity", san)["name"],
                       "day": int(save_get(con, "day", 1))}
    result["narrative"] = _first_person_packet(con, a.action, result["resolution"], progression)
    out(result)


def cmd_progression(con, a):
    detail = rows(con, "SELECT se.*,sr.rank FROM skill_experience se "
                       "JOIN skill_ranks sr ON sr.skill=se.skill ORDER BY sr.rank DESC,se.skill")
    for item in detail:
        item["next_rank_xp"] = xp_threshold(item["rank"])
    history = rows(con, "SELECT * FROM action_history ORDER BY id DESC LIMIT ?", (a.limit,))
    out({"ok": True, "unbounded": True, "skills": detail, "recent_actions": history,
         "rule": "Every committed consequential action trains its individual skill; ranks have no cap."})


# key -> (table, searched columns, row limit). The keys above the rule were the whole of
# lookup once, and stay exactly as they were; everything under it is the rest of the world,
# which a scene needs as often as it needs lore. Each section is capped so a common word
# cannot return the encyclopedia.
LOOKUP_SECTIONS = (
    ("terms", "terms", ("term", "definition"), 8),
    ("cities", "cities", ("name", "note"), 8),
    ("lore", "lore", ("title", "body"), 4),
    ("materials", "materials", ("name", "properties"), 4),
    ("engineering", "engineering", ("system", "principle"), 4),
    ("tech", "faction_tech", ("name", "effect"), 5),
    ("npcs", "npcs", ("name", "note"), 5),
    ("history", "timeline", ("event", "detail"), 5),
    # ---- everything the world is made of, which lookup used to be blind to
    ("regions", "regions", ("id", "name", "terrain", "hazard", "lore"), 3),
    ("cultures", "cultures", ("id", "name", "creed", "sacred", "forbidden", "notes"), 3),
    ("factions", "factions", ("id", "name", "creed", "holds"), 3),
    ("trade", "trade_goods", ("id", "name", "category", "note"), 3),
    ("prices", "prices", ("key",), 3),
    ("items", "items", ("id", "kind", "notes"), 3),
    ("weapons", "weapons", ("id", "name", "class", "notes"), 3),
    ("armour", "armour", ("id", "name", "covers", "notes"), 3),
    ("vehicles", "vehicles", ("id", "realm", "gait", "note"), 3),
    ("work", "work", ("id", "name", "where_found", "skill", "note"), 3),
    ("crafting", "crafting", ("id", "makes", "needs", "skill", "note"), 3),
    ("salvage", "salvage_tables", ("source", "result"), 3),
    ("fauna", "fauna", ("id", "name", "habitat", "adaptation", "behaviour"), 3),
    ("skills", "skills", ("id", "description", "example_dcs"), 3),
    ("acts", "acts", ("id", "name", "category", "description"), 3),
    ("conditions", "conditions", ("id", "name", "effect", "cure"), 3),
    ("wounds", "wounds", ("id", "location", "mechanism", "immediate", "untreated"), 3),
    ("medicine", "medicine", ("id", "topic", "mechanism", "treatment"), 3),
    ("physics", "physics", ("id", "topic", "statement", "consequence"), 3),
    ("services", "city_services", ("service", "availability", "note"), 3),
    ("districts", "districts", ("id", "city", "name", "what_happens_here"), 3),
    ("idiom", "lexicon", ("term", "meaning", "usage"), 3),
    ("types", "taxonomy", ("type_id", "name", "definition", "examples"), 3),
    ("rumours", "rumors", ("text", "source"), 3),
    ("hooks", "hooks", ("id", "hook"), 3),
)


def cmd_lookup(con, a):
    """Search the world, not only its lore. The retrieval call an LLM makes before narrating."""
    if not (a.query or "").strip():
        fail("a lookup needs something to look for", "example: wa api lookup aether_cask")
    cap = getattr(a, "limit", None)
    if cap is not None and cap < 1:
        fail("a lookup needs a positive --limit", "--limit 3, or --limit 20 for a wide search")
    t = f"%{a.query}%"
    present = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    res = {"ok": True, "query": a.query}
    searched = []
    for key, table, columns, limit in LOOKUP_SECTIONS:
        if table not in present:
            continue          # a forge revert can drop a table; a lookup should not crash
        where = " OR ".join(f"{col} LIKE ?" for col in columns)
        rowcap = int(limit if cap is None else cap)
        res[key] = rows(con, f"SELECT * FROM {table} WHERE {where} LIMIT {rowcap}",
                        (t,) * len(columns))
        searched.append(table)
    res["total_hits"] = sum(len(v) for v in res.values() if isinstance(v, list))
    res["searched_tables"] = len(searched)
    res["sections_with_hits"] = sorted(k for k, v in res.items()
                                       if isinstance(v, list) and v)
    if not res["total_hits"]:
        res["note"] = ("nothing in the world tables carries this name. It is not canon yet: "
                       "invent it in register and record it with `wa api fact`, or define it "
                       "properly with `wa api forge define`.")
    out(res)


def cmd_schema(con, a):
    tables = {}
    for (name,) in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ):
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({name})")]
        count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        tables[name] = {"columns": cols, "rows": count}
    out({"ok": True, "database": DB_PATH, "table_count": len(tables), "tables": tables})


# ----------------------------------------------------------------- survival and time

def _level(con, table, value, where="1=1", params=()):
    return one(con, f"SELECT * FROM {table} WHERE ? BETWEEN lo AND hi AND {where}",
               (int(value),) + tuple(params))


def _worst_penalty_on_track(con, table, where="1=1", params=()):
    """The heaviest numeric penalty any band on this track states."""
    worst = 0
    for row in con.execute(f"SELECT effect FROM {table} WHERE {where}", tuple(params)):
        match = re.search(r"-(\d+)", row["effect"] or "")
        if match:
            worst = min(worst, -int(match.group(1)))
    return worst


HP_RATE = re.compile(r"(\d+)\s*HP\s*per\s*(\d+)\s*hours?", re.I)


def _need_hp_rate(con, need, level):
    """The hourly hit-point cost a need's current band imposes, if any.

    Thirst's Failing band says "1 HP per 6 hours"; Terminal says "Unconscious, then dead"
    and names no rate at all, so read literally the deadliest band cost nothing and a
    character parked at Terminal forever at whatever hit points they had. A terminal band
    inherits the harshest rate its own track states, so death actually arrives.
    """
    if not level:
        return None
    found = HP_RATE.search(level.get("effect") or "")
    if found:
        return int(found.group(1)), int(found.group(2))
    if not re.search(r"unconscious|dead", level.get("effect") or "", re.I):
        return None
    harshest = None
    for row in con.execute("SELECT effect FROM need_levels WHERE need=?", (need,)):
        other = HP_RATE.search(row["effect"] or "")
        if other:
            per, window = int(other.group(1)), int(other.group(2))
            if harshest is None or per / window > harshest[0] / harshest[1]:
                harshest = (per, window)
    return harshest


def _survival_penalties(con):
    """Fatigue, thirst and hunger. The worst applies; they do not stack with each other.

    The final band of each track describes collapse rather than a modifier — "Unconscious
    where you stand", "Unconscious, then dead" — and states no number. Read literally that
    made the two deadliest states weigh nothing, so a dying character rolled better than a
    merely exhausted one. A terminal band inherits the heaviest penalty its own track
    defines, which keeps the curve monotonic without inventing a value.
    """
    tracks = (
        (_level(con, "fatigue_levels", float(save_get(con, "hours_awake", 0) or 0)),
         "fatigue_levels", "1=1", ()),
        (_level(con, "need_levels", float(save_get(con, "thirst_hours", 0) or 0), "need='thirst'"),
         "need_levels", "need='thirst'", ()),
        (_level(con, "need_levels", float(save_get(con, "hunger_hours", 0) or 0), "need='hunger'"),
         "need_levels", "need='hunger'", ()),
    )
    penalties = []
    for level, table, where, params in tracks:
        if not level:
            continue
        match = re.search(r"-(\d+)", level.get("effect", ""))
        if match:
            penalties.append({"source": level["name"], "value": -int(match.group(1))})
            continue
        # no number stated: incapacitation, or a band that genuinely costs nothing
        if re.search(r"unconscious|dead|collapse", (level.get("effect") or ""), re.I):
            penalties.append({"source": level["name"],
                              "value": _worst_penalty_on_track(con, table, where, params),
                              "incapacitating": True,
                              "effect": level["effect"]})
    return penalties, min((penalty["value"] for penalty in penalties), default=0)


def cmd_vitals(con, a):
    """Fatigue, thirst and hunger, with the penalties they currently impose."""
    awake = float(save_get(con, "hours_awake", 0) or 0)
    thirst = float(save_get(con, "thirst_hours", 0) or 0)
    hunger = float(save_get(con, "hunger_hours", 0) or 0)
    fat = _level(con, "fatigue_levels", awake)
    thi = _level(con, "need_levels", thirst, "need='thirst'")
    hun = _level(con, "need_levels", hunger, "need='hunger'")
    pen, worst = _survival_penalties(con)
    incapacitating = [p for p in pen if p.get("incapacitating")]
    payload = {"ok": True,
               "fatigue": {"hours_awake": awake, **({k: fat[k] for k in ("name", "effect", "recovery")} if fat else {})},
               "thirst": {"hours": thirst, **({k: thi[k] for k in ("name", "effect")} if thi else {})},
               "hunger": {"hours": hunger, **({k: hun[k] for k in ("name", "effect")} if hun else {})},
               "penalties": pen,
               "worst_single_penalty": worst,
               "applied_to_rolls": worst,
               "note": "survival penalties do not stack with each other; only the worst applies. "
                       "It does stack with injury and tactical penalties."}
    if incapacitating:
        payload["incapacitated"] = incapacitating
        payload["incapacitated_note"] = (
            "This is past a modifier. Narrate unconsciousness, not a hard roll: "
            + "; ".join(f"{p['source']} - {p['effect']}" for p in incapacitating))
    drain = _hp_drain(con)
    if drain:
        payload["losing_hit_points"] = drain
    out(payload)


NEEDS = {
    "water": {"key": "thirst_hours", "supply": "water_skin", "per_use": 0.5, "verb": "drank"},
    "food": {"key": "hunger_hours", "supply": "rations_day", "per_use": 1.0, "verb": "ate"},
}


def cmd_consume(con, a):
    """Drink or eat. Thirst and hunger only ever rose; nothing could bring them down.

    Without this a character could reach Terminal thirst and there was no engine call for
    a drink of water — the game master had to edit the database or invent the relief.
    """
    wanted = [name for name in ("water", "food") if getattr(a, name, False)]
    if not wanted:
        fail("nothing to consume", "--water, --food, or both")
    day = int(save_get(con, "day", 1))
    results = []
    for name in wanted:
        need = NEEDS[name]
        before = float(save_get(con, need["key"], 0) or 0)
        row = one(con, "SELECT item,qty FROM inventory WHERE item LIKE ?", (f"%{need['supply']}%",))
        try:
            carried = float(row["qty"]) if row else 0.0
        except (TypeError, ValueError):
            carried = 0.0
        entry = {"need": name, "hours_before": before, "hours_after": 0.0,
                 "supply": need["supply"], "carried_before": carried}
        if carried >= need["per_use"]:
            entry["carried_after"] = carried - need["per_use"]
            entry["from"] = f"own {need['supply']}"
        else:
            # the engine will not invent water in the flats; the GM has to say where it came from
            entry["carried_after"] = carried
            entry["from"] = a.source or "unstated"
            entry["note"] = (f"No {need['supply']} carried. Say where the {name} came from, or "
                             f"pass --source '<where>' so the scene records it.")
        if a.commit:
            save_set(con, need["key"], 0.0)
            if carried >= need["per_use"]:
                con.execute("UPDATE inventory SET qty=? WHERE item=?",
                            (entry["carried_after"], row["item"]))
            con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                        (day, f"{need['verb']}: {name} from {entry['from']}"))
        results.append(entry)
    if a.commit:
        con.commit()
    out({"ok": True, "consumed": results, "committed": bool(a.commit),
         "next": "call vitals to see what this relieved"})


def cmd_sleep(con, a):
    """Sleep, with the quality the circumstances allow."""
    if not math.isfinite(a.hours) or a.hours <= 0:
        fail("sleep needs a positive number of hours", "--hours 8")
    hours = min(a.hours, 24)
    safe = not a.rough
    bedroll = bool(one(con, "SELECT 1 FROM inventory WHERE item LIKE '%bedroll%'"))
    quality = 1.0
    notes = []
    if not safe:
        quality *= 0.6; notes.append("broken sleep: watch-keeping or exposure")
    if not bedroll:
        quality *= 0.7; notes.append("no bedroll: recovery halved on hard ground")
    san = int(save_get(con, "sanity", 50))
    if san < 50:
        quality *= 0.7; notes.append("nightmares: the sleep is not restful")

    cleared = min(float(save_get(con, "hours_awake", 0) or 0), hours * 2 * quality)
    awake_now = max(0.0, float(save_get(con, "hours_awake", 0) or 0) - cleared)
    hp = int(save_get(con, "hp", 0)); hp_max = int(save_get(con, "hp_max", 1))
    heal = int(round(hours / 8 * quality)) if hours >= 4 else 0
    open_w = con.execute("SELECT COUNT(*) FROM active_wounds WHERE treated=0").fetchone()[0]
    if open_w:
        heal = 0; notes.append("an untreated wound prevents any recovery")
    san_gain = 2 if (hours >= 6 and safe) else 0

    res = {"ok": True, "hours": hours, "quality": round(quality, 2), "notes": notes,
           "fatigue_cleared_hours": round(cleared, 1),
           "hp": {"before": hp, "gain": heal, "after": min(hp_max, hp + heal)},
           "sanity_gain": san_gain, "committed": bool(a.commit)}
    if a.commit:
        save_set(con, "hours_awake", awake_now)
        save_set(con, "hp", min(hp_max, hp + heal))
        save_set(con, "sanity", min(100, san + san_gain))
        save_set(con, "thirst_hours", float(save_get(con, "thirst_hours", 0) or 0) + hours)
        save_set(con, "hunger_hours", float(save_get(con, "hunger_hours", 0) or 0) + hours)
        con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                    (int(save_get(con, "day", 1)), f"slept {hours}h (quality {quality:.2f})"))
        con.commit()
        res["now"] = {"hours_awake": awake_now, "sanity": min(100, san + san_gain)}
    out(res)


HUNT_DAYS_PER_HUNGER = 3   # days of pursuit that put another point on the appetite
FED_HUNGER = 2             # what a city's hunger falls to the day it reaches what it hunts


def _advance_city_hunger(con, day: int, pulses: list) -> dict:
    """Move each city's hunger, and return what every place's hunger now is.

    Nothing moved this number. Households and political bodies both read it and both
    drifted on `day % k` instead, because the one real driver in the model was a
    constant. A city that is hunting something is spending to pursue it, and gets
    hungrier; one that has reached its prey feeds; one that hunts nothing settles.
    """
    hunger_by_place = {}
    for city in rows(con, "SELECT * FROM city_state ORDER BY city"):
        was = hunger = int(city["hunger"] or 0)
        appetite = int(city["appetite"] if city["appetite"] is not None else 10)
        contact, hunting, remaining = city["days_to_contact"], city["hunting"], None
        # "6 days to Gutterlight" counts down and keeps its own sentence; "seasonal",
        # "unknown" and "0 - present" name no countdown and are left exactly as written
        match = re.match(r"\s*(\d+)\s*(day|days)?\b(.*)", contact or "")
        if match and match.group(2):
            remaining = int(match.group(1))
        # A hunt marked consumed is over, whatever the field still says it was for. A hunt
        # with no countdown - "seasonal", "unknown" - is not closing on anything the
        # engine can see, so it must not accumulate: Siltmarket hunts "water and stall
        # fees" forever, and pursuing that forever drove its hunger to 100, its households
        # to breaking point and its Licence Bench to zero legitimacy, permanently.
        consumed = "consumed" in (hunting or "").lower()
        closing = bool(hunting) and not consumed and remaining is not None
        if closing and remaining == 0:
            hunger = FED_HUNGER
            # the hunt is finished, and a finished hunt must stop resolving as an arrival
            # on every later day, or the city stays newly fed for the rest of the campaign
            hunting = f"{hunting} (consumed)"
            _pulse(con, pulses, day=day, place=city["city"], domain="city",
                   actor=city["city"], action=f"reaches what it was hunting: {city['hunting']}",
                   consequence=f"hunger {was} -> {hunger}")
        elif day % HUNT_DAYS_PER_HUNGER == 0:
            # pursuit costs, and between hunts a city returns to the need its own nature
            # gives it rather than to nothing. Without this the whole ordinary world ran
            # down to zero hunger, full legitimacy, and silence.
            hunger = (min(100, hunger + 1) if closing
                      else hunger + (1 if hunger < appetite else -1 if hunger > appetite else 0))
        if closing and remaining > 0:
            remaining -= 1
            contact = f"{remaining} {'day' if remaining == 1 else 'days'}{match.group(3)}"
        if (hunger, contact, hunting) != (was, city["days_to_contact"], city["hunting"]):
            con.execute("UPDATE city_state SET hunger=?, days_to_contact=?, hunting=? WHERE city=?",
                        (hunger, contact, hunting, city["city"]))
        hunger_by_place[city["city"]] = hunger
    return hunger_by_place


def _household_strain(household, hunger: int) -> int:
    """The pressure this family's own circumstances justify, on the 0-100 scale.

    Mouths per earner and the price of food in this city, which is what `hunger` is. A
    lone scavenger with three dependents is under strain in the best-fed city in the
    world; four adults with three children in a fed one are not.
    """
    adults = max(1, int(household["adults"] or 1))
    load = (int(household["children"] or 0) + int(household["dependents"] or 0)) / adults
    return max(0, min(100, round(hunger + 12 * load)))


def _pulse(con, pulses, *, day, place, domain, actor, action, consequence):
    con.execute("INSERT INTO world_pulses(day,place,domain,actor,action,consequence) "
                "VALUES(?,?,?,?,?,?)", (day, place, domain, actor, action, consequence))
    pulses.append({"day": day, "place": place, "domain": domain, "actor": actor,
                   "action": action, "consequence": consequence})


def _advance_society(con, start_day: int, end_day: int) -> list[dict]:
    """Let households, institutions, shops and named people act while time passes.

    Three things were wrong here and all three came from the same habit — deciding who
    acts and what happens to them from `day % k` rather than from anything true about
    them. The selector and the rule aliased, so two of the four households could never
    act on any day of any campaign: the Drail family, one adult and three dependents at
    pressure 73, was the most desperate in the world and frozen there forever. Values
    clamped at 0 and 100 still reported movement, so a body pinned at full legitimacy
    announced that it had won consent every third day for the rest of the campaign. And
    the drift had no driver at all, because nothing ever moved a city's hunger.

    Now everyone is evaluated every day, each moves toward what its own circumstances
    justify, hunger moves with the hunt that causes it, and nothing is reported unless it
    actually happened. A world that has settled goes quiet, which is the honest thing for
    a world that has settled to do.
    """
    pulses = []
    for day in range(start_day + 1, end_day + 1):
        hunger_by_place = _advance_city_hunger(con, day, pulses)

        for body in rows(con, "SELECT * FROM political_bodies ORDER BY id"):
            hunger = hunger_by_place.get(body["place"], 30)
            # consent is withdrawn by a hungry city and granted by a fed one; in between,
            # a body holds what it has, and holding is not news
            delta = -1 if hunger >= 40 else 1 if hunger <= 10 else 0
            was = int(body["legitimacy"])
            legitimacy = max(0, min(100, was + delta))
            if legitimacy == was:
                continue
            con.execute("UPDATE political_bodies SET legitimacy=? WHERE id=?",
                        (legitimacy, body["id"]))
            _pulse(con, pulses, day=day, place=body["place"], domain="politics",
                   actor=body["name"],
                   action=("loses public trust under material pressure" if delta < 0
                           else "wins a narrow measure of consent"),
                   consequence=f"legitimacy {was} -> {legitimacy}; agenda: {body['agenda']}")

        for household in rows(con, "SELECT * FROM households ORDER BY id"):
            hunger = hunger_by_place.get(household["place"], 30)
            was = int(household["pressure"])
            strain = _household_strain(household, hunger)
            # a family closes the gap between what it is under and what it can carry, a
            # point at a time; there is no day of the week on which this is not true
            delta = 1 if strain > was else -1 if strain < was else 0
            if not delta:
                continue
            pressure = max(0, min(100, was + delta))
            con.execute("UPDATE households SET pressure=? WHERE id=?",
                        (pressure, household["id"]))
            _pulse(con, pulses, day=day, place=household["place"], domain="family",
                   actor=household["surname"],
                   action=("cuts consumption and calls in an obligation" if delta > 0
                           else "repays a small debt and restores a relationship"),
                   consequence=f"household pressure {was} -> {pressure} "
                               f"(what {household['livelihood']} bears here is {strain})")

        people = rows(con, "SELECT nd.*,n.name,n.loc FROM npc_development nd "
                           "JOIN npcs n ON n.id=nd.npc ORDER BY nd.npc")
        for person in people:
            if day - int(person["last_change_day"]) < 7:
                continue
            # An insight is authored prose about a person - "has begun separating what
            # machines reveal from what frightened people project onto them". This used to
            # overwrite it with a generated sentence, so a week of elapsed time destroyed
            # the characterisation, and every later week destroyed the previous week's
            # replacement - three hundred days of development left one templated line with
            # a different number in it. What develops is appended, what was written stays
            # written, and a person whose circumstances have not moved concludes nothing,
            # because there is nothing new for them to have concluded.
            grown = _insight_from_circumstance(person, hunger_by_place)
            insight = _extend_insight(person["insight"], grown)
            if insight == person["insight"]:
                continue
            con.execute("UPDATE npc_development SET insight=?,last_change_day=? WHERE npc=?",
                        (insight, day, person["npc"]))
            _pulse(con, pulses, day=day, place=person["loc"], domain="development",
                   actor=person["name"], action=person["autonomy"],
                   consequence=f"new insight: {grown}")
    return pulses


def _insight_from_circumstance(person, hunger_by_place) -> str:
    """What this person has newly worked out, given what is actually happening to them.

    Built from the place they live in rather than from the day number, so the same
    conclusion is not reached again next week under a different date.
    """
    hunger = hunger_by_place.get(person["loc"])
    condition = ("under real scarcity" if hunger is not None and hunger >= 30 else
                 "squeezed and watchful" if hunger is not None and hunger >= 15 else
                 "quiet, and quiet is never free" if hunger is not None else
                 "beyond any market's reach")
    return (f"With {person['loc']} {condition}, the belief that {person['belief'].lower()} "
            f"is weighed against the fear of {person['fear'].lower()}.")


INSIGHT_DEPTH = 4  # how many turns of development a person carries before the oldest goes


def _extend_insight(existing: str, grown: str) -> str:
    """Add what a person has just worked out without discarding who they were.

    Kept bounded, because an NPC who develops for three hundred days must not arrive in
    a brief carrying three hundred sentences. The authored first line is never the one
    dropped: it is the only part nobody generated.
    """
    parts = [p.strip() for p in (existing or "").split(" | ") if p.strip()]
    if grown in parts:
        return " | ".join(parts)
    parts.append(grown)
    if len(parts) > INSIGHT_DEPTH:
        parts = parts[:1] + parts[-(INSIGHT_DEPTH - 1):]
    return " | ".join(parts)


SCENE_HOURS = 4  # the cadence the untreated-bleeding tick below already prices a scene at


def _condition_hp_rate(condition):
    """Read a condition's hit-point cost per unit of time out of its own effect text.

    Conditions state their own price - "Lose 1 HP per scene", "-1 HP per day", "-2
    cumulative per day" - so the number is taken from the table rather than written here,
    the way _survival_penalties reads penalties out of level effects. Dice expressions and
    per-round rates belong to combat tempo, not to elapsed time, and are left alone.
    """
    text = (condition or {}).get("effect", "") or ""
    match = re.search(r"(?<![d\d])(\d+)\s*(?:HP|(cumulative))\s*per\s*(scene|hour|day)", text, re.I)
    if not match:
        return None
    unit = match.group(3).lower()
    return {"amount": int(match.group(1)), "unit": unit,
            "hours": {"scene": SCENE_HOURS, "hour": 1, "day": 24}[unit],
            "cumulative": bool(match.group(2)), "effect": text}


def _hp_drain(con):
    """Everything currently taking hit points, and how long the character has at that rate.

    Bleeding, sepsis and thirst all cost hit points now, and nothing said so until the
    character was already dead: the shipped campaign opens at 10 of 26 with an untreated
    bleed, so a game master following the documented `elapse --hours 24` lost them on the
    first day with no warning. The rates come from the same tables `elapse` bills from, so
    this reports the future rather than inventing one.
    """
    sources = []
    bleed = con.execute("SELECT COALESCE(SUM(w.blood_rate),0) FROM active_wounds aw "
                        "JOIN wounds w ON w.id=aw.wound WHERE aw.treated=0").fetchone()[0]
    if bleed:
        sources.append({"source": "untreated wounds", "hp": bleed, "per_hours": 4,
                        "stop_it_with": "wa api treat --commit"})
    for row in con.execute("SELECT c.id,c.name,c.effect FROM active_conditions ac "
                           "JOIN conditions c ON c.id=ac.condition"):
        rate = _condition_hp_rate(dict(row))
        if rate:
            sources.append({"source": row["name"], "hp": rate["amount"],
                            "per_hours": rate["hours"], "cumulative": rate["cumulative"],
                            "stop_it_with": f"wa api treat --condition {row['id']} --commit"})
    for need in ("thirst", "hunger"):
        level = _level(con, "need_levels", float(save_get(con, f"{need}_hours", 0) or 0),
                       "need=?", (need,))
        rate = _need_hp_rate(con, need, level)
        if rate:
            sources.append({"source": f"{need}: {level['name']}", "hp": rate[0],
                            "per_hours": rate[1],
                            "stop_it_with": f"wa api consume --{'water' if need == 'thirst' else 'food'} --commit"})
    per_hour = sum(s["hp"] / s["per_hours"] for s in sources)
    if not per_hour:
        return None
    hp = int(save_get(con, "hp", 0) or 0)
    return {"sources": sources, "hp_per_hour": round(per_hour, 2),
            "hit_points_now": hp, "hours_until_zero": round(hp / per_hour, 1),
            "note": "at the current rate and with nothing done about it"}


def _pass_time(con, raw_hours, commit: bool) -> dict:
    """Everything that happens to a body and a world while hours go by.

    Extracted from `elapse` so that anything else which takes time - a ten-hour bellows
    shift - passes it through this exact path rather than a second one that agrees today
    and drifts tomorrow.
    """
    if not math.isfinite(raw_hours) or raw_hours <= 0:
        fail("time only runs forwards", "--hours 6")
    hours = min(raw_hours, 720)
    events = []
    if int(save_get(con, "hp", 1)) <= 0:
        return {"ok": True, "hours_passed": 0, "dead": True, "events": [],
                "note": ("The character is at zero hit points. Nothing further progresses. "
                         "Either they were stabilised in the moment, or this is a death and "
                         "permadeath applies."),
                "next": "wa api state to confirm, or record the death and forge a new character"}
    for key, per in (("hours_awake", 1), ("thirst_hours", 1), ("hunger_hours", 1)):
        save_set(con, key, float(save_get(con, key, 0) or 0) + hours * per)
    # Hours left over from earlier calls have to carry, or a session paced in six-hour
    # blocks never reaches a new day: clocks never tick, queued consequences never come
    # due, conditions never progress. The documented example is `--hours 6`, so this was
    # the ordinary way to use the command.
    carried = float(save_get(con, "day_hours", 0) or 0)
    total_hours = carried + hours
    whole_days = int(total_hours // 24)
    remainder_after = total_hours % 24
    if commit:
        save_set(con, "day_hours", remainder_after)
    current_day = int(save_get(con, "day", 1))
    if commit:
        advanced = advance_world_days(con, whole_days)
        day = advanced["day"]
        society_events = advanced["society_events"]
    else:
        advanced = {"day": current_day + whole_days, "expired_clocks": [],
                    "society_events": []}
        day = advanced["day"]
        society_events = []
    # what the active conditions cost the body over these hours, charged before they
    # progress into something else, at the rate each condition's own effect text states
    for r in rows(con, "SELECT condition,day_applied FROM active_conditions ORDER BY condition"):
        cond = one(con, "SELECT * FROM conditions WHERE id=?", (r["condition"],))
        rate = _condition_hp_rate(cond)
        ticks = int(hours // rate["hours"]) if rate else 0
        if not ticks:
            continue
        endured = max(0, int((current_day - int(r["day_applied"] or current_day)) * 24 // rate["hours"]))
        # "-2 cumulative per day" means the second day costs twice what the first did
        loss = (rate["amount"] * sum(range(endured + 1, endured + ticks + 1)) if rate["cumulative"]
                else rate["amount"] * ticks)
        events.append({"condition": r["condition"], "hp_lost": loss, "rate": rate["effect"],
                       "per": f"{rate['amount']} per {rate['unit']}", "ticks": ticks,
                       "cumulative": rate["cumulative"]})
        if commit:
            save_set(con, "hp", max(0, int(save_get(con, "hp", 0)) - loss))
    # condition progression
    for r in con.execute("SELECT ac.condition, ac.day_applied FROM active_conditions ac"):
        elapsed = day - (r["day_applied"] or day)
        step = one(con, "SELECT * FROM condition_progression WHERE condition=? AND day_offset<=? "
                        "ORDER BY day_offset DESC LIMIT 1", (r["condition"], elapsed))
        if step and step["becomes"] != r["condition"]:
            if step["becomes"] == "healed":
                if commit:
                    con.execute("DELETE FROM active_conditions WHERE condition=?", (r["condition"],))
                events.append({"condition": r["condition"], "becomes": "healed", "note": step["note"]})
            else:
                if commit:
                    con.execute("DELETE FROM active_conditions WHERE condition=?", (r["condition"],))
                    con.execute("INSERT OR REPLACE INTO active_conditions VALUES(?,?,?)",
                                (step["becomes"], day, f"progressed from {r['condition']}"))
                events.append({"condition": r["condition"], "becomes": step["becomes"],
                               "note": step["note"]})
    # consequences that have come due
    for pc in con.execute("SELECT * FROM pending_consequences WHERE resolved=0 AND due_day<=?",
                          (day,)).fetchall():
        events.append({"consequence": pc["kind"], "about": pc["source"],
                       "detail": pc["detail"], "due_day": pc["due_day"]})
        if commit:
            con.execute("UPDATE pending_consequences SET resolved=1 WHERE id=?", (pc["id"],))

    # bleeding
    bleed = con.execute("SELECT COALESCE(SUM(w.blood_rate),0) FROM active_wounds aw "
                        "JOIN wounds w ON w.id=aw.wound WHERE aw.treated=0").fetchone()[0]
    if bleed:
        loss = int(bleed * max(1, hours // 4))
        events.append({"condition": "untreated bleeding", "hp_lost": loss})
        if commit:
            save_set(con, "hp", max(0, int(save_get(con, "hp", 0)) - loss))

    # Needs that state an hourly cost of their own. Thirst's Failing band reads
    # "1 HP per 6 hours" and nothing ever charged it, so a character could pass the stated
    # outer limit of human survival at full health. Read the rate out of the band text
    # rather than fixing a number here, so the table stays the authority.
    for need in ("thirst", "hunger"):
        level = _level(con, "need_levels", float(save_get(con, f"{need}_hours", 0) or 0),
                       "need=?", (need,))
        rate = _need_hp_rate(con, need, level)
        if not rate:
            continue
        per, window = rate
        cost = int(per * (hours // window))
        if cost <= 0:
            continue
        events.append({"condition": f"{need}: {level['name']}", "hp_lost": cost,
                       "rate": f"{per} HP per {window} hours"})
        if commit:
            save_set(con, "hp", max(0, int(save_get(con, "hp", 0)) - cost))
    if commit:
        con.commit()
    return {"ok": True, "hours_passed": hours, "events": events,
            "society_events": society_events, "committed": bool(commit),
            "calendar": {"day": day, "hour_remainder": remainder_after,
                         "days_advanced": whole_days, "expired_clocks": advanced["expired_clocks"]},
            "hours_awake": save_get(con, "hours_awake"),
            "thirst_hours": save_get(con, "thirst_hours"),
            "hunger_hours": save_get(con, "hunger_hours"),
            "next": "call vitals to see the penalties this now imposes"}


def cmd_elapse(con, a):
    """Pass time. Clocks tick, needs rise, wounds worsen. The engine's honest bookkeeping."""
    out(_pass_time(con, a.hours, a.commit))


def cmd_society(con, a):
    """Return the people and institutions that make a place continue without the player."""
    place = a.place or ""
    like = f"%{place}%"
    clause = " WHERE place LIKE ?" if place else ""
    params = (like,) if place else ()
    # Properties, households, businesses, politics, groups and developing NPCs are world
    # content: they do not grow with play, so they are returned whole. World pulses do grow,
    # without bound, and this is a per-scene call — so only that one is capped, at the 40 it
    # has always used, and what it left out is reported rather than dropped silently.
    limit = 40 if a.limit is None else a.limit
    if limit < 1:
        fail("a society query needs a positive --limit", "--limit 40, or --limit 500 for the lot")

    complete = {
        "properties": ("SELECT * FROM properties" + clause + " ORDER BY place,name", params),
        "households": ("SELECT * FROM households" + clause + " ORDER BY place,surname", params),
        "businesses": ("SELECT * FROM businesses" + clause + " ORDER BY place,name", params),
        "politics": ("SELECT * FROM political_bodies" + clause + " ORDER BY place,name", params),
        "groups": ("SELECT * FROM social_groups" + clause + " ORDER BY place,name", params),
        "people": ("SELECT nd.*,n.name,n.loc,n.disposition FROM npc_development nd "
                   "JOIN npcs n ON n.id=nd.npc " +
                   ("WHERE n.loc LIKE ? " if place else "") + "ORDER BY n.loc,n.name", params),
    }
    payload = {"ok": True, "place": a.place}
    counts = {}
    for name, (sql, sql_params) in complete.items():
        payload[name] = rows(con, sql, sql_params)
        counts[name] = len(payload[name])

    pulses = rows(con, "SELECT * FROM world_pulses" + clause + " ORDER BY day DESC,id DESC", params)
    counts["recent_world_motion"] = len(pulses)
    payload["recent_world_motion"] = pulses[:limit]
    payload["counts"] = counts
    if len(pulses) > limit:
        payload["omitted_for_size"] = {"recent_world_motion": len(pulses) - limit}
        payload["omitted_note"] = (
            f"Showing the {limit} most recent world pulses of {len(pulses)}. Raise --limit or "
            "narrow with --place before treating the list as the whole history.")
    payload["note"] = ("These actors have property, pressure, agendas and development "
                       "independent of the player.")
    out(payload)


def cmd_property(con, a):
    """Inspect ownership or transfer a real claim with an explicit basis."""
    if not a.id:
        out({"ok": True, "properties": rows(con, "SELECT * FROM properties ORDER BY place,name")})
    prop = one(con, "SELECT * FROM properties WHERE id=?", (a.id,))
    if not prop:
        fail(f"unknown property '{a.id}'", "call `wa api property` to list claims")
    if not a.transfer:
        out({"ok": True, "property": prop, "committed": False})
    if not a.why:
        fail("a property transfer requires --why", "state sale, inheritance, seizure, gift, or judgement")
    owner_type = a.owner_type or "person"
    owner_queries = {
        "person": "SELECT id FROM npcs WHERE id=?",
        "household": "SELECT id FROM households WHERE id=?",
        "group": "SELECT id FROM social_groups WHERE id=? UNION SELECT id FROM political_bodies WHERE id=?",
        "faction": "SELECT id FROM factions WHERE id=?",
    }
    params = (a.transfer, a.transfer) if owner_type == "group" else (a.transfer,)
    resolved = one(con, owner_queries[owner_type], params)
    owner_id = resolved["id"] if resolved else None
    is_player = False
    if owner_type == "person" and not owner_id:
        # A person can be the living character, who is a person in this world like any
        # other. They are matched by id or by the name they are played under, and
        # registered on the spot if the campaign predates that registration.
        wanted = _slug(a.transfer)
        player_name = save_get(con, "character") or ""
        player_id = _player_npc_id(con) if player_name else ""
        if wanted and wanted in (_slug(player_name), _slug(player_id)):
            is_player = True
            owner_id = _ensure_player_npc(con) if a.commit else player_id
        else:
            byname = one(con, "SELECT id FROM npcs WHERE lower(name)=lower(?)", (a.transfer,))
            owner_id = byname["id"] if byname else None
    if not owner_id:
        known = ", ".join(r["id"] for r in con.execute(
            "SELECT id FROM npcs ORDER BY id LIMIT 12")) if owner_type == "person" else ""
        fail(f"unknown {owner_type} owner '{a.transfer}'",
             "inspect `society` and transfer only to a persisted person, household, group, "
             "or faction" + (f"; people: {known}" if known else "") +
             (f"; or the living character, {save_get(con, 'character')}"
              if owner_type == "person" and save_get(con, "character") else ""))
    preview = {"from": {"type": prop["owner_type"], "id": prop["owner_id"]},
               "to": {"type": owner_type, "id": owner_id, "is_player": is_player},
               "basis": a.why}
    if a.commit:
        day = int(save_get(con, "day", 1))
        con.execute("UPDATE properties SET owner_type=?,owner_id=?,claim_basis=? WHERE id=?",
                    (owner_type, owner_id, a.why, a.id))
        con.execute("INSERT INTO world_pulses(day,place,domain,actor,action,consequence) "
                    "VALUES(?,?,?,?,?,?)",
                    (day, prop["place"], "ownership", owner_id, "takes legal possession",
                     f"{prop['name']}: {prop['owner_id']} -> {owner_id}; basis: {a.why}"))
        con.commit()
    out({"ok": True, "property": prop, "transfer": preview, "committed": bool(a.commit)})


# ----------------------------------------------------------------- groups and flight

def _group_defence(con, enemies: int, allies: int):
    """How much harder it is to defend against this many, with this much help.

    Extracted so that a defence penalty computed here and an attacker's bonus computed in
    `incoming` are the same arithmetic read off `group_rules`, rather than two numbers that
    happen to agree today.
    """
    enemies, allies = min(enemies, 200), min(allies, 200)
    mods, notes = [], []
    if enemies >= 3:
        v = -4 - max(0, enemies - 3)
        mods.append({"source": f"outnumbered {enemies}:1", "value": v})
        notes.append(one(con, "SELECT note FROM group_rules WHERE id='outnumbered_3'")["note"])
    elif enemies == 2:
        mods.append({"source": "outnumbered 2:1", "value": -2})
    if allies:
        mods.append({"source": f"{allies} ally/allies engaged", "value": min(3, allies)})
    return enemies, allies, mods, notes, sum(m["value"] for m in mods)


def _foe_slug(con, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", (name or "foe").lower()).strip("_")[:24] or "foe"
    taken = {r["id"] for r in con.execute("SELECT id FROM combatants")}
    if base not in taken:
        return base
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"


def _band_state(con):
    """Who is still standing, and whether the band's morale has already broken.

    Both rules live in the tables and neither could fire before, because nothing recorded
    who was in the fight: `group_rules` breaks a band at a third lost or the leader down,
    and each enemy's `tactics` says in its own words what it does then.
    """
    fighters = rows(con, "SELECT * FROM combatants ORDER BY side DESC, id")
    standing = [f for f in fighters if f["state"] == "standing"]
    enemies = [f for f in fighters if f["side"] == "enemy"]
    up = [f for f in enemies if f["state"] == "standing"]
    lost = len(enemies) - len(up)
    leader_down = any(f["leader"] and f["state"] != "standing" for f in enemies)
    breaks = bool(enemies) and (lost * 3 >= len(enemies) or leader_down)
    return {
        "fighters": [{k: f[k] for k in ("id", "enemy", "name", "side", "hp", "hp_max",
                                        "armour", "morale", "leader", "state", "note")}
                     for f in fighters],
        "standing": len([f for f in standing if f["side"] == "enemy"]),
        "allies_standing": len([f for f in standing if f["side"] == "ally"]),
        "enemies_engaged": len(enemies),
        "enemies_lost": lost,
        "leader_down": leader_down,
        "morale_broken": breaks,
        "breaks_at": f"a third of {len(enemies)} lost, or the leader down",
        "rule": ("Most fights end at the morale check, not in extermination. Roll it, or "
                 "read each enemy's `tactics` and narrate what this band does."),
    }


def cmd_foe(con, a):
    """The people the player is actually fighting: who is up, and at what cost.

    `shoot` resolved a wound against a target that had no sheet, so a game master was told
    to track the reaver's condition in narration - which meant the enemy's own hit points,
    armour, morale and tactics were decoration. This holds them.
    """
    day = int(save_get(con, "day", 1))
    added = []
    if a.add:
        enemy = one(con, "SELECT * FROM enemies WHERE id=? OR id LIKE ? OR name LIKE ?",
                    (a.add, f"%{a.add}%", f"%{a.add}%"))
        if not enemy:
            fail(f"no enemy type matching '{a.add}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM enemies ORDER BY id"))
                 + ". Or add the type: wa api forge define --table enemies")
        count = max(1, min(50, a.count or 1))
        for n in range(count):
            name = a.name or enemy["name"]
            if count > 1:
                name = f"{name} {n + 1}"
            fid = _foe_slug(con, name)
            con.execute("INSERT INTO combatants(id,enemy,name,side,hp,hp_max,armour,morale,"
                        "leader,state,note,day_joined) VALUES(?,?,?,?,?,?,?,?,?,'standing',?,?)",
                        (fid, enemy["id"], name, a.side or "enemy", enemy["hp"], enemy["hp"],
                         enemy["armour"], enemy["morale"], 1 if (a.leader and n == 0) else 0,
                         a.note or enemy["tactics"], day))
            added.append({"id": fid, "name": name, "enemy": enemy["id"], "hp": enemy["hp"],
                          "armour": enemy["armour"], "morale": enemy["morale"],
                          "tactics": enemy["tactics"]})
        con.commit()

    hit = None
    if a.damage is not None:
        if not a.to:
            fail("damage has to land on someone", "--damage 7 --to <foe id>; wa api foe lists them")
        if a.damage < 0:
            fail("damage cannot be negative", "--damage is what got through, after armour")
        foe = one(con, "SELECT * FROM combatants WHERE id=? OR name LIKE ?", (a.to, f"%{a.to}%"))
        if not foe:
            fail(f"nobody in this fight matching '{a.to}'",
                 "in play: " + (", ".join(r["id"] for r in con.execute("SELECT id FROM combatants"))
                                or "nobody; add one with --add <enemy>"))
        was = int(foe["hp"])
        now = max(0, was - a.damage)
        state = "down" if now == 0 else foe["state"]
        con.execute("UPDATE combatants SET hp=?, state=? WHERE id=?", (now, state, foe["id"]))
        con.commit()
        hit = {"id": foe["id"], "name": foe["name"], "hp_before": was, "hp_after": now,
               "damage": a.damage, "state": state,
               "note": (f"{foe['name']} is down." if state == "down" else
                        f"{foe['name']} is still up, at {now} of {foe['hp_max']}.")}
        # half strength is where most of the tables say a band starts thinking about leaving
        if state != "down" and now * 2 <= int(foe["hp_max"]):
            hit["at_half_strength"] = one(con, "SELECT tactics FROM enemies WHERE id=?",
                                          (foe["enemy"],))["tactics"]

    if a.flee:
        foe = one(con, "SELECT * FROM combatants WHERE id=? OR name LIKE ?", (a.flee, f"%{a.flee}%"))
        if not foe:
            fail(f"nobody in this fight matching '{a.flee}'", "wa api foe lists who is in play")
        con.execute("UPDATE combatants SET state='fled' WHERE id=?", (foe["id"],))
        con.commit()

    if a.clear:
        removed = con.execute("SELECT COUNT(*) FROM combatants").fetchone()[0]
        con.execute("DELETE FROM combatants")
        con.commit()
        out({"ok": True, "cleared": removed, "note": "the fight is over; nobody is in play"})

    res = {"ok": True, **_band_state(con)}
    if added:
        res["added"] = added
    if hit:
        res["hit"] = hit
    if not res["fighters"]:
        res["note"] = ("nobody is in play. Put the opposition on the table with "
                       "wa api foe --add clan_reaver --count 2 --leader")
    else:
        enemies_up = res["standing"]
        _e, _a, mods, notes, total = _group_defence(con, enemies_up, res["allies_standing"])
        res["defence_modifier"] = total
        res["defence_components"] = mods
        if notes:
            res["defence_notes"] = notes
        res["next"] = ("wa api incoming --attacker <enemy> --attackers "
                       f"{max(1, enemies_up)} --defender-allies {res['allies_standing']}")
    out(res)


def cmd_group(con, a):
    """Resolve the arithmetic of a fight with more than two people in it."""
    if a.enemies < 0 or a.allies < 0:
        fail("combatant counts cannot be negative", "--enemies 4 --allies 1")
    enemies, allies, mods, notes, total = _group_defence(con, a.enemies, a.allies)
    mor = _level(con, "morale", a.morale) if a.morale is not None else None
    res = {"ok": True, "enemies": enemies, "allies": allies,
           "defence_modifier": total, "components": mods, "notes": notes,
           "rules": rows(con, "SELECT id,situation,effect FROM group_rules")}
    if mor:
        res["enemy_morale"] = dict(mor)
        res["breaks_at"] = f"a third of {enemies} lost, or the leader down"
    out(res)


def cmd_flight(con, a):
    if a.maneuver:
        m = one(con, "SELECT * FROM air_maneuvers WHERE id LIKE ? OR name LIKE ?",
                (f"%{a.maneuver}%", f"%{a.maneuver}%"))
        if not m:
            fail(f"no manoeuvre matching '{a.maneuver}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM air_maneuvers")))
        res = {"ok": True, "maneuver": dict(m)}
        if a.speed is not None and a.speed < m["min_speed"]:
            res["refused"] = f"needs speed class {m['min_speed']}; this rig is {a.speed}"
            out(res)
        die = random.randint(1, 20)
        sk = one(con, "SELECT s.attr, COALESCE(k.rank,0) rank FROM skills s "
                      "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id='piloting'")
        attr = one(con, "SELECT score FROM attributes WHERE attr=?", (sk["attr"],))
        mod = modifier(attr["score"]) + sk["rank"]
        total = die + mod
        res.update({"die": die, "modifier": mod, "total": total, "dc": m["dc"],
                    "outcome": "success" if total >= m["dc"] else "failure",
                    "result": m["effect"] if total >= m["dc"] else m["failure"],
                    "seconds": m["seconds"]})
        out(res)
    if a.fall is not None:
        if a.fall < 0:
            fail("a fall cannot be negative", "give the height in metres, e.g. --fall 12")
        r = one(con, "SELECT * FROM fall_damage WHERE ? BETWEEN lo_m AND hi_m", (a.fall,))
        if not r:
            r = one(con, "SELECT * FROM fall_damage ORDER BY lo_m DESC LIMIT 1")
        out({"ok": True, "fall_metres": a.fall, "damage": r["damage"], "effect": r["effect"]})
    out({"ok": True,
         "altitude_bands": rows(con, "SELECT * FROM altitude_bands"),
         "maneuvers": rows(con, "SELECT id,name,dc,seconds,min_speed,effect FROM air_maneuvers"),
         "vehicle_damage": rows(con, "SELECT * FROM vehicle_damage WHERE realm='air'"),
         "fall_table": rows(con, "SELECT * FROM fall_damage")})


def cmd_rig(con, a):
    """The vehicle actually owned: fuel, water, damage, crew."""
    if a.fuel is not None and (not math.isfinite(a.fuel) or a.fuel < 0):
        fail("fuel cannot be negative or non-finite", "--fuel is a non-negative amount")
    refuelled = None
    if a.fuel is not None and not a.acquire:
        # Refuelling is its own act. Re-acquiring the vehicle to fill it would silently
        # restore its damage as well, which is how a burned rig became a new one.
        st = one(con, "SELECT * FROM vehicle_state WHERE id='current'")
        if not st:
            fail("no vehicle to refuel",
                 "acquire one first: wa api rig --acquire dust_crawler --name 'the Kestrel' --commit")
        before, after = round(float(st["fuel"] or 0), 2), round(a.fuel, 2)
        refuelled = {"before": before, "after": after, "added": round(after - before, 2),
                     "committed": bool(a.commit)}
        if a.commit:
            con.execute("UPDATE vehicle_state SET fuel=? WHERE id='current'", (after,))
            con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                        (int(save_get(con, "day", 1)),
                         f"{st['name']} fuel set to {after} (was {before})"))
            con.commit()
        else:
            refuelled["preview"] = "nothing was written; add --commit to fill the tank"
    if a.acquire:
        tmpl = one(con, "SELECT * FROM vehicles WHERE id LIKE ?", (f"%{a.acquire}%",))
        if not tmpl:
            fail(f"no vehicle template '{a.acquire}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM vehicles")))
        hp = int(str(tmpl["hp"]).split("/")[0] or 10)
        proposed = {"id": "current", "template": tmpl["id"],
                    "name": a.name or tmpl["id"].replace("_", " "), "hp": hp,
                    "hp_max": hp, "fuel": round(a.fuel, 2) if a.fuel is not None else 4.0,
                    "water": 4.0, "cargo_used": 0, "crew": "", "damage": "", "notes": ""}
        if not a.commit:
            out({"ok": True, "committed": False, "proposed_rig": proposed,
                 "template": tmpl,
                 "note": "preview only; pass --commit to acquire and persist this vehicle"})
        con.execute("INSERT OR REPLACE INTO vehicle_state VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    tuple(proposed[key] for key in ("id", "template", "name", "hp", "hp_max",
                                                    "fuel", "water", "cargo_used", "crew",
                                                    "damage", "notes")))
        con.commit()
    st = one(con, "SELECT * FROM vehicle_state WHERE id='current'")
    if not st:
        out({"ok": True, "rig": None,
             "note": "no vehicle. acquire one with: wa api rig --acquire dust_crawler --name 'the Kestrel'"})
    tmpl = one(con, "SELECT * FROM vehicles WHERE id=?", (st["template"],))
    burn = one(con, "SELECT * FROM fuel_burn WHERE realm=? AND speed_class=?",
               (tmpl["realm"] if tmpl else "ground", tmpl["speed"] if tmpl else 2))
    out({"ok": True, "rig": dict(st), "template": dict(tmpl) if tmpl else None,
         "refuelled": refuelled,
         "burn_rate": dict(burn) if burn else None,
         "damage_systems": rows(con, "SELECT * FROM vehicle_damage WHERE realm=?",
                                (tmpl["realm"] if tmpl else "ground",)),
         "upgrades_available": rows(con, "SELECT * FROM vehicle_upgrades WHERE applies_to IN (?,'any')",
                                    (tmpl["realm"] if tmpl else "ground",))})


def cmd_party(con, a):
    if a.add:
        for name in ("hp", "morale", "loyalty"):
            value = getattr(a, name)
            if value is not None and value < 0:
                fail(f"{name} cannot be negative", f"--{name} must be zero or greater")
        hp = 12 if a.hp is None else a.hp
        morale = 12 if a.morale is None else a.morale
        loyalty = 10 if a.loyalty is None else a.loyalty
        con.execute("INSERT OR REPLACE INTO party VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (a.add.lower().replace(" ", "_"), a.add, a.role or "companion",
                     hp, hp, morale, loyalty,
                     a.skills or "", a.wants or "", "with you"))
        con.commit()
    out({"ok": True, "party": rows(con, "SELECT * FROM party"),
         "clans": rows(con, "SELECT * FROM clan_state"),
         "note": "companions have their own morale and loyalty; both move with what you do"})


def cmd_city(con, a):
    name = a.city
    st = one(con, "SELECT * FROM city_state WHERE city LIKE ?", (f"%{name}%",)) if name else None
    city = one(con, "SELECT * FROM cities WHERE name LIKE ?", (f"%{name}%",)) if name else None
    if not (st or city):
        out({"ok": True, "cities_in_motion": rows(con, "SELECT * FROM city_state"),
             "note": "name a city for its districts and services"})
    cls = city["class"] if city else None
    out({"ok": True,
         "city": dict(city) if city else None,
         "state": dict(st) if st else None,
         "districts": rows(con, "SELECT * FROM districts WHERE city LIKE ?", (f"%{name}%",)),
         "services": rows(con, "SELECT * FROM city_services WHERE city_class=?", (cls,)) if cls else [],
         # what is actually for sale here, and at what multiple of the standard price. The
         # JSON API never read this table at all, so a game master running the game through
         # it could not price a filter in a market the play console had always known about.
         "market": rows(con, "SELECT m.*, p.omega AS standard_price FROM markets m "
                             "LEFT JOIN prices p ON p.key=m.item "
                             "WHERE m.location LIKE ? ORDER BY m.item", (f"%{name}%",)),
         "faction_context": (one(con, "SELECT * FROM factions WHERE id=?", (city["faction"],))
                             if city and city["faction"] else None),
         "regional_cultures": (rows(con, "SELECT * FROM cultures WHERE region LIKE ?",
                                     (f"%{st['region']}%",)) if st else []),
         "society": {
             "properties": rows(con, "SELECT * FROM properties WHERE place LIKE ?", (f"%{name}%",)),
             "households": rows(con, "SELECT * FROM households WHERE place LIKE ?", (f"%{name}%",)),
             "businesses": rows(con, "SELECT * FROM businesses WHERE place LIKE ?", (f"%{name}%",)),
             "politics": rows(con, "SELECT * FROM political_bodies WHERE place LIKE ?", (f"%{name}%",)),
             "groups": rows(con, "SELECT * FROM social_groups WHERE place LIKE ?", (f"%{name}%",)),
         },
         "type_context": rows(con, "SELECT class,COUNT(*) count,GROUP_CONCAT(DISTINCT family) families "
                                      "FROM cities WHERE class=? GROUP BY class", (cls,)) if cls else []})


def cmd_map(con, a):
    """Return the traversable world graph rather than inventing fixed coordinates."""
    routes = rows(con, "SELECT * FROM routes ORDER BY origin,dest")
    if a.place:
        key = a.place.lower()
        routes = [route for route in routes if key in route["origin"].lower()
                  or key in route["dest"].lower()]
    out({"ok": True, "map_model": "moving-world route graph",
         "regions": rows(con, "SELECT * FROM regions ORDER BY id"),
         "routes": routes,
         "moving_cities": rows(con, "SELECT cs.*,c.family,c.class,c.faction,c.standing "
                                 "FROM city_state cs LEFT JOIN cities c ON lower(c.name)=lower(cs.city) "
                                 "ORDER BY cs.city"),
         "city_types": rows(con, "SELECT family,class,COUNT(*) count FROM cities "
                                  "GROUP BY family,class ORDER BY family,class"),
         "cultures": rows(con, "SELECT id,name,region,creed,killing_norm,forbidden FROM cultures ORDER BY id"),
         "note": ("Cities move, so routes and current region/course are canonical; fixed map "
                  "coordinates would become false state.")})


# ----------------------------------------------------------------- cover, travel, discovery

_HITS_PER_LOSS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def _cover_rate(degrades):
    """How many hits a cover absorbs before it loses one point of integrity.

    The `degrades` column is the rule, and it is not the same for every cover: a crate
    loses a point to every hit, plate to every second, a bulkhead to every third. The
    engine used to subtract one per hit regardless, so a bulkhead failed after eight
    rounds instead of twenty-four and the table's own sentence was a lie.
    """
    m = re.search(r"per\s+(\w+)\s+hits?", (degrades or ""), re.I)
    if not m:
        return 1
    word = m.group(1).lower()
    if word.isdigit():
        return max(1, int(word))
    return _HITS_PER_LOSS.get(word, 1)


def cmd_cover(con, a):
    """Cover is a position: taken, held, degraded, and lost."""
    if a.hit is not None and a.hit <= 0:
        fail("cover damage must be positive", "--hit is the damage absorbed by cover")
    if a.take:
        ct = one(con, "SELECT * FROM cover_types WHERE id LIKE ? OR name LIKE ?",
                 (f"%{a.take}%", f"%{a.take}%"))
        if not ct:
            fail(f"no cover type matching '{a.take}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM cover_types")))
        con.execute("INSERT OR REPLACE INTO cover_state VALUES('player',?,?,?,?)",
                    (ct["id"], ct["name"], ct["integrity"], a.note or ""))
        save_set(con, "cover", ct["id"])
        save_set(con, "cover_hits", "0")
        con.commit()
    if a.leave:
        con.execute("DELETE FROM cover_state WHERE who='player'")
        save_set(con, "cover", "none")
        save_set(con, "cover_hits", "0")
        con.commit()
    if a.hit is not None:
        st = one(con, "SELECT * FROM cover_state WHERE who='player'")
        if not st:
            fail("no cover currently held", "take cover first: wa api cover --take partial_iron")
        ct = one(con, "SELECT * FROM cover_types WHERE id=?", (st["cover"],))
        rate = _cover_rate(ct["degrades"])
        taken = int(save_get(con, "cover_hits", 0) or 0)
        # --hit counts hits, not points: how many of them a point of integrity is worth
        # is the cover's business, and the table already says.
        lost = ((taken + a.hit) // rate) - (taken // rate)
        taken += a.hit
        left = max(0, st["integrity"] - lost)
        con.execute("UPDATE cover_state SET integrity=? WHERE who='player'", (left,))
        save_set(con, "cover_hits", str(taken))
        if left == 0:
            con.execute("DELETE FROM cover_state WHERE who='player'")
            save_set(con, "cover", "none")
            save_set(con, "cover_hits", "0")
        con.commit()
        out({"ok": True, "cover": ct["name"], "integrity_before": st["integrity"],
             "integrity_now": left, "degrades": ct["degrades"],
             "hits_taken": taken, "hits_per_integrity": rate,
             "hits_until_next_loss": 0 if left == 0 else rate - (taken % rate),
             "failed": left == 0,
             "note": "the cover is gone; you are in the open" if left == 0 else ct["note"]})
    st = one(con, "SELECT * FROM cover_state WHERE who='player'")
    if not st:
        out({"ok": True, "cover": "none", "modifier": 0,
             "available": rows(con, "SELECT id,name,modifier,stops,integrity FROM cover_types"),
             "note": "in the open"})
    ct = one(con, "SELECT * FROM cover_types WHERE id=?", (st["cover"],))
    rate = _cover_rate(ct["degrades"])
    taken = int(save_get(con, "cover_hits", 0) or 0)
    out({"ok": True, "cover": ct["name"], "type": ct["id"], "modifier": ct["modifier"],
         "stops": ct["stops"], "integrity": st["integrity"], "of": ct["integrity"],
         "degrades": ct["degrades"], "hits_taken": taken, "hits_per_integrity": rate,
         "hits_it_will_still_absorb": st["integrity"] * rate - (taken % rate),
         "note": ct["note"]})


def cmd_travel(con, a):
    """One day of a journey, resolved through the full procedure."""
    steps, log = rows(con, "SELECT * FROM travel_steps ORDER BY step"), []
    region = a.region or "ashflats"
    region_row = one(con, "SELECT * FROM regions WHERE id=? OR name LIKE ?",
                     (region, f"%{region}%"))
    if not region_row:
        fail(f"unknown travel region '{region}'",
             "valid: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM regions")))
    region = region_row["id"]
    route = None
    if a.origin or a.destination:
        if not (a.origin and a.destination):
            fail("route travel needs both --origin and --destination")
        route = one(con, "SELECT * FROM routes WHERE lower(origin)=lower(?) AND lower(dest)=lower(?)",
                    (a.origin, a.destination))
        if not route:
            route = one(con, "SELECT * FROM routes WHERE lower(origin)=lower(?) AND lower(dest)=lower(?)",
                        (a.destination, a.origin))
        if not route:
            fail(f"no charted route from '{a.origin}' to '{a.destination}'",
                 "inspect the route graph with: wa api map")
    day = int(save_get(con, "day", 1))
    lost_already = bool(one(con, "SELECT 1 FROM active_conditions WHERE condition='lost'"))

    # 1 weather
    wr = random.randint(1, 20)
    weather = one(con, "SELECT * FROM weather WHERE ? BETWEEN d20_lo AND d20_hi", (wr,))
    log.append({"step": "weather", "roll": wr, "result": weather["name"], "effect": weather["effect"]})

    # 2 navigation
    sk = one(con, "SELECT s.attr, COALESCE(k.rank,0) rank FROM skills s "
                  "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id='navigation'")
    attr = one(con, "SELECT score FROM attributes WHERE attr=?", (sk["attr"],))
    nav_mod = modifier(attr["score"]) + sk["rank"]
    chart_mod = 3 if a.chart else -3
    weather_pen = -2 if wr >= 14 else 0
    lost_pen = -2 if lost_already else 0
    dc = 9 if a.chart else (13 if not a.uncharted else 17)
    die = random.randint(1, 20)
    nav_total = die + nav_mod + chart_mod + weather_pen + lost_pen
    nav_ok = die != 1 and nav_total >= dc
    log.append({"step": "navigation", "die": die, "modifier": nav_mod + chart_mod + weather_pen + lost_pen,
                "total": nav_total, "dc": dc, "outcome": "success" if nav_ok else "failure",
                "consequence": None if nav_ok else "lost: a day added, and the clocks keep running"})

    # 3 supplies
    supplies = {}
    for item, per_day in (("rations_day", 1), ("water_skin", 0.5), ("rebreather_filter", 0.5)):
        have = one(con, "SELECT qty FROM inventory WHERE item LIKE ?", (f"%{item}%",))
        try:
            quantity = float(have["qty"]) if have else 0.0
        except (TypeError, ValueError):
            quantity = 0.0
        supplies[item] = {"carried": quantity,
                          "consumed_today": per_day,
                          "remaining": max(0.0, quantity - per_day),
                          "shortfall": quantity < per_day}
    log.append({"step": "supplies", "detail": supplies,
                "consequence": "need clocks advance for anything missing"})

    # 4 vehicle
    rig = one(con, "SELECT * FROM vehicle_state WHERE id='current'")
    vehicle_block = None
    if rig:
        tmpl = one(con, "SELECT * FROM vehicles WHERE id=?", (rig["template"],))
        burn = one(con, "SELECT * FROM fuel_burn WHERE realm=? AND speed_class=?",
                   (tmpl["realm"], tmpl["speed"]))
        travel_hours = 16.0
        burn_per_hour = (float(re.search(r"[-+]?\d*\.?\d+", str(burn["per_hour"])).group())
                         if burn and re.search(r"[-+]?\d*\.?\d+", str(burn["per_hour"])) else 0.0)
        fuel_needed = round(burn_per_hour * travel_hours, 2)
        route_speed_ok = not route or int(tmpl["speed"]) >= int(route["min_speed"])
        log.append({"step": "vehicle", "rig": rig["name"], "template": tmpl["id"],
                    "fuel_before": rig["fuel"], "fuel_required": fuel_needed,
                    "fuel_after": max(0.0, float(rig["fuel"]) - fuel_needed),
                    "fuel_shortfall": float(rig["fuel"]) < fuel_needed,
                    "route_speed_ok": route_speed_ok,
                    "terrain": burn["terrain_mod"] if burn else None})
        if float(rig["fuel"]) < fuel_needed:
            vehicle_block = (f"{rig['name']} needs {fuel_needed} fuel for the travel day; "
                             f"only {round(float(rig['fuel']), 2)} remains. "
                             f"Refuel with: wa api rig --fuel <amount> --commit")
        elif not route_speed_ok:
            vehicle_block = (f"the route requires speed class {route['min_speed']}; "
                             f"{rig['name']} is class {tmpl['speed']}")
    else:
        log.append({"step": "vehicle", "detail": "on foot", "consequence": "travel is slower and costs more"})

    # 5 encounter
    er = random.randint(1, 20)
    enc = one(con, "SELECT result FROM encounters WHERE tbl=? AND ? BETWEEN lo AND hi", (region, er))
    log.append({"step": "encounter", "roll": er,
                "result": enc["result"] if enc else "nothing today"})

    # 6 rest
    log.append({"step": "rest", "detail": "press on or camp",
                "consequence": "pressing on adds hours awake and forfeits recovery"})

    res = {"ok": True, "region": region, "region_detail": region_row,
           "route": route, "day": day, "steps": log,
           "day_cost": 2 if not nav_ok else 1,
           "committed": bool(a.commit)}
    if vehicle_block:
        res["blocked"] = vehicle_block
        res["committed"] = False
        if a.commit:
            fail("journey cannot begin", vehicle_block)
    if a.commit:
        advanced = advance_world_days(con, 2 if not nav_ok else 1)
        res["day_after"] = advanced["day"]
        res["expired_clocks"] = advanced["expired_clocks"]
        for k in ("hours_awake", "thirst_hours", "hunger_hours"):
            save_set(con, k, float(save_get(con, k, 0) or 0) + 16)
        for item, detail in supplies.items():
            if detail["carried"]:
                con.execute("UPDATE inventory SET qty=? WHERE item LIKE ?",
                            (str(detail["remaining"]), f"%{item}%"))
        if rig and burn:
            # rounded on the way in: a tank does not hold 4.399999999999999 of anything
            con.execute("UPDATE vehicle_state SET fuel=? WHERE id='current'",
                        (round(max(0.0, float(rig["fuel"]) - fuel_needed), 2),))
        if not nav_ok and not lost_already:
            con.execute("INSERT OR REPLACE INTO active_conditions VALUES('lost',?,?)",
                        (day, "navigation failed on the road"))
        if nav_ok and lost_already:
            con.execute("DELETE FROM active_conditions WHERE condition='lost'")
            res["recovered"] = "position fixed; no longer lost"
        con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                    (day, f"travelled in {region}"
                          f"{f' from {a.origin} to {a.destination}' if route else ''}: {weather['name']}, "
                          f"{'navigated' if nav_ok else 'LOST'}, {enc['result'] if enc else 'no encounter'}"))
        con.commit()
    out(res)


def _slug(text):
    """Place and culture keys are typed by hand at the table. 'The Throat', 'the throat'
    and 'the_throat' are one name, and the engine should not argue about which."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def cmd_discover(con, a):
    res = {"ok": True}
    if a.place:
        places = [r["name"] for r in con.execute("SELECT name FROM cities")] + \
                 [r["id"] for r in con.execute("SELECT id FROM regions")]
        key = _slug(a.place)
        name = next((p for p in places if _slug(p) == key), None) or \
            next((p for p in places if key and key in _slug(p)), None)
        if not name:
            fail(f"no such place '{a.place}'", "places: " + ", ".join(sorted(places)))
        prior = one(con, "SELECT * FROM discoveries WHERE place=?", (name,))
        # Finding a place is a fact about the campaign's history. It is not rewritten by
        # a second command that happens to name it, and never without --commit.
        if prior and not a.update:
            fail(f"'{name}' was already found on day {prior['day_found']}",
                 "discoveries are not overwritten by accident; pass --update to revise it")
        entry = {"place": name,
                 "day_found": prior["day_found"] if prior else int(save_get(con, "day", 1)),
                 "how": a.how or (prior or {}).get("how") or "reached it",
                 "notes": a.note if a.note is not None else (prior or {}).get("notes") or ""}
        res.update({"place": name, "revises": prior, "entry": entry,
                    "committed": bool(a.commit)})
        if a.commit:
            con.execute("INSERT OR REPLACE INTO discoveries VALUES(?,?,?,?)",
                        (entry["place"], entry["day_found"], entry["how"], entry["notes"]))
            con.commit()
        else:
            res["preview"] = "nothing was written; add --commit to record this discovery"
    found = rows(con, "SELECT * FROM discoveries ORDER BY day_found")
    known = {f["place"] for f in found}
    unknown = [r["name"] for r in con.execute("SELECT name FROM cities") if r["name"] not in known]
    res.update({"found": found, "found_count": len(found),
                "unfound_count": len(unknown), "unfound_sample": unknown[:8],
                "note": "a place not on this list is one the player has never seen"})
    out(res)


# ----------------------------------------------------------------- succession and population

def cmd_origins(con, a):
    out({"ok": True, "origins": rows(con, "SELECT * FROM origins"),
         "inheritance": rows(con, "SELECT * FROM inheritance"),
         "note": "wa api create --origin <id> --name '<name>' rolls the character"})


def cmd_create(con, a):
    """Roll a new character. Used at the start, and after a death."""
    o = one(con, "SELECT * FROM origins WHERE id LIKE ? OR name LIKE ?",
            (f"%{a.origin}%", f"%{a.origin}%")) if a.origin else None
    if not o:
        fail(f"no origin '{a.origin}'" if a.origin else "an origin is required",
             "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM origins")))

    # 3d6 drop nothing, then the origin's own emphasis
    attrs = {}
    for at in ("strength", "agility", "endurance", "intelligence", "perception"):
        attrs[at] = sum(sorted(random.randint(1, 6) for _ in range(4))[1:])
    for at in ("mechanical_prowess", "steam_mastery", "aetheric_affinity"):
        attrs[at] = sum(sorted(random.randint(1, 6) for _ in range(4))[1:])
    hp_max = 20 + (attrs["endurance"] - 10)

    skills = {}
    for part in (o["starting_skills"] or "").split(","):
        part = part.strip()
        if not part:
            continue
        name, _, rank = part.rpartition(" ")
        if name:
            skills[name.strip()] = int(rank)

    prev = one(con, "SELECT * FROM characters WHERE status='active'")
    unregistered = None
    if not prev and save_get(con, "character"):
        # The outgoing character predates the roster. They are described now so the preview
        # can report them, and written only if this creation is committed - a preview that
        # registered a character would be a write with no --commit behind it.
        ident_prev = {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")}
        unregistered = (save_get(con, "character") or ident_prev.get("name") or "the first",
                        ident_prev.get("culture"), ident_prev.get("bloodline"),
                        ident_prev.get("upbringing"), ident_prev.get("formative") or "", "")
        prev = {"id": None, "name": unregistered[0]}

    # Succession and a fresh start are two different things, and the engine used to do half
    # of each: it killed the predecessor either way, then applied the inheritance rules only
    # when --successor was passed. Which of the two this is, is decided once, here.
    predecessor_died = int(save_get(con, "hp", 0) or 0) <= 0
    if a.successor and prev and not predecessor_died:
        fail(f"{prev['name']} is alive at {save_get(con, 'hp')} hit points",
             "succession follows a death. Resolve the death first, or drop --successor to "
             "retire them and begin a new campaign that inherits nothing")
    if not a.successor and prev and not predecessor_died and (a.fate or a.epitaph):
        fail(f"{prev['name']} is alive; a fate and an epitaph describe a death",
             "pass --successor after they die to record how, or create without --fate/--epitaph "
             "to retire them")

    inherited, discarded = {}, []
    if a.successor and prev:
        for r in con.execute("SELECT id,player_rep FROM factions"):
            new_rep = int(r["player_rep"] / 2)
            inherited.setdefault("faction_rep", {})[r["id"]] = new_rep
        inherited["discoveries"] = con.execute("SELECT COUNT(*) FROM discoveries").fetchone()[0]
        inherited["canon_facts"] = con.execute("SELECT COUNT(*) FROM canon_facts").fetchone()[0]
        inherited["threads"] = [r["id"] for r in con.execute(
            "SELECT id FROM narrative_threads WHERE status='open'")]
    elif prev:
        discarded = [
            {"what": "faction standing", "rule": "zeroed; nobody here knows this face"},
            {"what": "location", "rule": "reset to this origin's own region"},
            {"what": "threats",
             "count": con.execute("SELECT COUNT(*) FROM threats").fetchone()[0],
             "rule": "cleared; they were dangers to a person who is no longer here"},
            {"what": "running clocks",
             "count": con.execute("SELECT COUNT(*) FROM hooks WHERE resolved=0 "
                                  "AND clock_days IS NOT NULL").fetchone()[0],
             "rule": "stopped; nothing has been ticking against this character"},
            {"what": "open threads",
             "count": con.execute("SELECT COUNT(*) FROM narrative_threads "
                                  "WHERE status='open'").fetchone()[0],
             "rule": "closed; none of this is their story. A successor carries them at "
                     "reduced weight, a stranger does not carry them at all"},
            {"what": "arc", "rule": "reset to its first beat"},
        ]

    starting_place = _place_anchor(con, "", o["culture"])
    starting_location = _place_name(con, starting_place)

    result = {"ok": True, "origin": dict(o), "name": a.name or o["name"],
              "attributes": attrs, "modifiers": {k: modifier(v) for k, v in attrs.items()},
              "hp_max": hp_max, "skills": skills,
              "kit": o["starting_kit"], "omega": o["starting_omega"],
              "hook": o["hook"], "successor": bool(a.successor),
              "mode": "successor" if a.successor else "new_campaign",
              "predecessor": ({"name": prev["name"],
                               "becomes": "dead" if predecessor_died else "retired"}
                              if prev else None),
              "inherits": inherited or None,
              "discards": discarded or None,
              "starting_location": starting_location,
              "location_note": ("the new character starts in their own region; set where "
                                'they actually are with: wa api state --location "..." --commit'),
              "committed": bool(a.commit)}

    if a.commit:
        day = int(save_get(con, "day", 1))
        if unregistered:
            con.execute("""INSERT INTO characters(name,culture,bloodline,upbringing,formative,
                           trait,started_day,status) VALUES(?,?,?,?,?,?,1,'active')""",
                        unregistered)
            prev = one(con, "SELECT * FROM characters WHERE status='active'")
        if prev:
            ended = "dead" if predecessor_died else "retired"
            con.execute("UPDATE characters SET status=?, ended_day=?, fate=?, epitaph=? "
                        "WHERE id=?",
                        (ended, day,
                         a.fate or ("unrecorded" if predecessor_died else None),
                         a.epitaph or None, prev["id"]))
            if predecessor_died:
                # the dead enter the world as an NPC; loc must be a place reference and the
                # prose goes in loc_detail. A retired character simply walked out of play.
                where = save_get(con, "location", "") or ""
                con.execute("""INSERT OR REPLACE INTO npcs(id,name,status,loc,loc_detail,
                               disposition,ghost,note) VALUES(?,?,'dead',?,?,'-',0,?)""",
                            (f"late_{prev['id']}", prev["name"],
                             _place_anchor(con, where) or "ashflats", where,
                             (a.epitaph or
                              "A previous character. What they did is still on the record.")))
        con.execute("""INSERT INTO characters(name,culture,bloodline,upbringing,formative,trait,
                       started_day,status) VALUES(?,?,?,?,?,?,?,'active')""",
                    (a.name or o["name"], o["culture"], o["bloodline"], o["upbringing"],
                     "none", "", day))
        for k, v in (("culture", o["culture"]), ("bloodline", o["bloodline"]),
                     ("upbringing", o["upbringing"]), ("formative", "none"),
                     ("name", a.name or o["name"])):
            con.execute("INSERT OR REPLACE INTO identity VALUES(?,?)", (k, v))
        con.execute("DELETE FROM attributes")
        con.executemany("INSERT INTO attributes VALUES(?,?)", list(attrs.items()))
        con.execute("UPDATE skill_ranks SET rank=0")
        if one(con, "SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_experience'"):
            con.execute("UPDATE skill_experience SET xp=0,attempts=0,successes=0,failures=0,"
                        "criticals=0,fumbles=0,last_action='',last_day=NULL")
            con.execute("DELETE FROM action_history")
        for sk, rk in skills.items():
            con.execute("UPDATE skill_ranks SET rank=? WHERE skill LIKE ?", (rk, f"%{sk}%"))
        for k, v in (("character", a.name or o["name"]), ("hp", hp_max), ("hp_max", hp_max),
                     ("sanity", 100), ("morality", 50), ("omega", o["starting_omega"]),
                     ("blood_loss", 0), ("hours_awake", 8), ("thirst_hours", 4),
                     ("hunger_hours", 6),
                     # a new person does not arrive standing where the last one's crawler
                     # was lost. Their own region is the honest default until the GM says
                     # otherwise with `wa api state --location`.
                     ("location", starting_location)):
            save_set(con, k, v)
        con.execute("DELETE FROM save WHERE key='player_npc'")
        con.execute("DELETE FROM active_wounds")
        con.execute("DELETE FROM active_conditions")
        con.execute("UPDATE habituation SET count=0, current_mult=1.0")
        con.execute("UPDATE conscience_axes SET value=50")
        con.execute("DELETE FROM ghosts")
        con.execute("DELETE FROM inventory")
        for item in (o["starting_kit"] or "").split(","):
            item = item.strip()
            if item:
                con.execute("INSERT OR REPLACE INTO inventory VALUES(?,?,?)", (item, "1", ""))
        if a.successor:
            con.execute("UPDATE factions SET player_rep = player_rep / 2")
            con.execute("UPDATE narrative_threads SET weight = MAX(1, weight - 1) WHERE status='open'")
        else:
            con.execute("UPDATE factions SET player_rep = 0")
            if prev:
                # a stranger inherits nothing that belonged to the last character: not the
                # people hunting them, not the clocks running on them, not their story, and
                # not the act they had reached in it.
                con.execute("DELETE FROM threats")
                con.execute("UPDATE hooks SET resolved=1 "
                            "WHERE resolved=0 AND clock_days IS NOT NULL")
                con.execute("UPDATE narrative_threads SET status='closed' WHERE status='open'")
                con.execute("UPDATE arc_beats SET status='pending'")
                first = one(con, "SELECT rowid FROM arc_beats ORDER BY act,rowid LIMIT 1")
                if first:
                    con.execute("UPDATE arc_beats SET status='active' WHERE rowid=?",
                                (first["rowid"],))
        _ensure_player_npc(con)
        con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                    (day, f"new character: {a.name or o['name']} ({o['id']})"
                          f"{' as successor' if a.successor else ' (new campaign)'}"))
        con.commit()
        result["now_active"] = a.name or o["name"]
        result["registered_as"] = save_get(con, "player_npc")
    out(result)


def cmd_roster(con, a):
    out({"ok": True,
         "characters": rows(con, "SELECT * FROM characters ORDER BY id"),
         "note": "the dead stay in the world; their kills and debts remain on the record"})


def cmd_person(con, a):
    """Generate an NPC nobody has written down yet."""
    culture = a.culture or random.choice(
        [r["culture"] for r in con.execute("SELECT DISTINCT culture FROM name_pools")])
    name = one(con, "SELECT name FROM name_pools WHERE culture=? ORDER BY RANDOM() LIMIT 1",
               (culture,))
    if not name:
        known = sorted({r["culture"] for r in con.execute("SELECT culture FROM name_pools")})
        # 'wa api city' names the faction, not the culture, so 'technocrats' is the natural
        # thing to type for technocrat_born. Say so rather than making them read the list.
        want = _slug(culture).replace(" ", "").rstrip("s")
        near = [c for c in known
                if want and (_slug(c).replace(" ", "").startswith(want)
                             or want.startswith(_slug(c).replace(" ", "")))]
        fail(f"no names for culture '{culture}'",
             (f"did you mean {near[0]}? " if near else "") + "cultures: " + ", ".join(known))
    def seed(cat):
        r = one(con, "SELECT seed FROM npc_seeds WHERE category=? ORDER BY RANDOM() LIMIT 1", (cat,))
        return r["seed"] if r else None
    voice = one(con, "SELECT * FROM voices WHERE scope='culture' AND scope_id=?", (culture,))
    workrow = one(con, "SELECT * FROM work ORDER BY RANDOM() LIMIT 1")
    out({"ok": True,
         "name": name["name"], "culture": culture,
         "does": workrow["name"] if workrow else "unclear",
         "wants": seed("wants"), "withholds": seed("withholds"),
         "tell": seed("tells"), "trouble": seed("trouble"),
         "voice": {k: voice[k] for k in ("register", "cadence", "idiom", "oaths",
                                         "address", "never_says")} if voice else None,
         "instruction": ("Play them from the wants and the withholds. Record them with "
                         "wa api forge define --table npcs if they matter.")})


_DELAY_DICE = re.compile(r"(\d+)\s*d\s*(\d+)\s*([+-]\s*\d+)?")
_DELAY_RANGE = re.compile(r"(\d+)\s*(?:-|to)\s*(\d+)")
_DELAY_NUMBER = re.compile(r"(\d+)")


def propagation_delay(text) -> dict:
    """Read a propagation rule's free-text delay as a number of days.

    The column holds the phrasing a GM wrote rather than a number - '1d6+2 days',
    '3-7 days', '1-4 weeks', 'immediate'. Taking the first bare integer token collapsed
    every rule onto the same day, so none of the documented timings held. Dice are
    rolled, ranges are rolled between their ends, and weeks are weeks.
    """
    raw = str(text or "").strip().lower()
    unit = 7 if "week" in raw else 1
    if not raw or "immediate" in raw or "at once" in raw or "hour" in raw:
        return {"days": 0, "text": text, "read_as": "immediate"}
    m = _DELAY_DICE.search(raw)
    if m:
        count, sides = int(m.group(1)), int(m.group(2))
        bonus = int(re.sub(r"\s+", "", m.group(3) or "0"))
        rolled = sum(random.randint(1, sides) for _ in range(count)) + bonus
        return {"days": max(0, rolled) * unit, "text": text,
                "read_as": f"{count}d{sides}" + (f"{bonus:+d}" if bonus else "")}
    m = _DELAY_RANGE.search(raw)
    if m:
        lo, hi = sorted((int(m.group(1)), int(m.group(2))))
        return {"days": random.randint(lo * unit, hi * unit), "text": text,
                "read_as": f"{lo}-{hi} " + ("weeks" if unit == 7 else "days")}
    m = _DELAY_NUMBER.search(raw)
    if m:
        return {"days": int(m.group(1)) * unit, "text": text, "read_as": m.group(1)}
    # A unit with no quantity - a bare 'days' - is still a real interval. Roll it rather
    # than assert a precision the text does not carry.
    return {"days": random.randint(1, 6) * unit, "text": text, "read_as": "1d6"}


def cmd_ripple(con, a):
    """Propagate a consequence outward, so the world reacts without being reminded."""
    day = int(save_get(con, "day", 1))
    catalogue = rows(con, "SELECT * FROM propagation_rules")
    if a.event:
        rules = rows(con, "SELECT * FROM propagation_rules WHERE trigger LIKE ? OR id LIKE ?",
                     (f"%{a.event}%", f"%{a.event}%"))
        # An event nothing recognises must refuse, not report success over an empty queue.
        if not rules:
            fail(f"no propagation rule matches event '{a.event}'",
                 "triggers: " + "; ".join(f"{r['id']} ({r['trigger']})" for r in catalogue))
    else:
        rules = catalogue
    if a.commit and not a.subject:
        fail("a ripple needs a subject to attach the consequence to",
             'example: --event "named character dies" --subject wick --commit')
    queued = []
    if a.subject and a.commit:
        for r in rules:
            delay = propagation_delay(r["delay"])
            due = day + delay["days"]
            con.execute("""INSERT INTO pending_consequences(due_day,source,kind,detail)
                           VALUES(?,?,?,?)""",
                        (due, a.subject, r["id"], r["effect"]))
            queued.append({"rule": r["id"], "due_day": due, "delay_days": delay["days"],
                           "delay": delay["text"], "read_as": delay["read_as"],
                           "effect": r["effect"]})
        con.commit()
    kin = rows(con, "SELECT * FROM relationships WHERE a LIKE ? OR b LIKE ?",
               (f"%{a.subject}%", f"%{a.subject}%")) if a.subject else []
    out({"ok": True, "event": a.event, "subject": a.subject,
         "rules": rules, "relationships_touched": kin,
         "queued": queued,
         "pending": rows(con, "SELECT * FROM pending_consequences WHERE resolved=0 ORDER BY due_day"),
         "note": "pending consequences come due on their day; check them when time passes"})


# ----------------------------------------------------------------- types, trade, salvage

def cmd_types(con, a):
    """Every declared category in the game, so nothing is a bare string."""
    if a.domain:
        rows_ = rows(con, "SELECT * FROM taxonomy WHERE domain LIKE ?", (f"%{a.domain}%",))
        if not rows_:
            fail(f"no taxonomy domain '{a.domain}'",
                 "domains: " + ", ".join(sorted({r["domain"] for r in
                                                 con.execute("SELECT domain FROM taxonomy")})))
        out({"ok": True, "domain": a.domain, "types": rows_})
    grouped = {}
    for r in con.execute("SELECT * FROM taxonomy ORDER BY domain, type_id"):
        grouped.setdefault(r["domain"], []).append(
            {"id": r["type_id"], "name": r["name"], "definition": r["definition"],
             "examples": r["examples"]})
    out({"ok": True, "domains": list(grouped), "count": sum(len(v) for v in grouped.values()),
         "taxonomy": grouped})


def cmd_fauna(con, a):
    rows_ = (rows(con, "SELECT * FROM fauna WHERE id LIKE ? OR name LIKE ? OR habitat LIKE ?",
                  (f"%{a.name}%", f"%{a.name}%", f"%{a.name}%")) if a.name
             else rows(con, "SELECT * FROM fauna"))
    out({"ok": True, "count": len(rows_), "fauna": rows_,
         "note": "nothing here is supernatural; each is an adaptation with a cost"})


def cmd_trade(con, a):
    if a.good:
        g = one(con, "SELECT * FROM trade_goods WHERE id LIKE ? OR name LIKE ?",
                (f"%{a.good}%", f"%{a.good}%"))
        if not g:
            fail(f"no trade good '{a.good}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM trade_goods")))
        out({"ok": True, "good": dict(g),
             "routes": rows(con, "SELECT * FROM trade_routes WHERE good=?", (g["id"],))})
    out({"ok": True, "goods": rows(con, "SELECT * FROM trade_goods"),
         "routes": rows(con, "SELECT * FROM trade_routes"),
         "note": "margin is before reputation; a Dreaded trader pays a quarter more and sells for less"})


def cmd_salvage(con, a):
    source = a.source or "wreck_ground"
    roll = random.randint(1, 100)
    r = one(con, "SELECT * FROM salvage_tables WHERE source=? AND ? BETWEEN lo AND hi", (source, roll))
    if not r:
        fail(f"no salvage table '{source}'",
             "tables: " + ", ".join(sorted({x["source"] for x in
                                            con.execute("SELECT source FROM salvage_tables")})))
    out({"ok": True, "source": source, "d100": roll, "found": r["result"], "value": r["value"],
         "note": "scavenge check first; this is what is there, not whether it is found"})


WORK_RISK_CONSEQUENCE = {
    "low": "routine", "moderate": "dangerous", "high": "severe", "lethal": "lethal",
}


def _parse_pay(pay: str):
    """The Omega a shift is worth, out of the row's own words.

    '3 Omega/shift' is three. '40-150 Omega' is a range and rolls inside it. 'share of
    salvage' is not a wage at all, and returning zero for it would have quietly paid a
    wreck crew nothing for a shift that went well - so it says so instead.
    """
    text = pay or ""
    span = re.search(r"(\d+)\s*-\s*(\d+)", text)
    if span:
        lo, hi = int(span.group(1)), int(span.group(2))
        return random.randint(min(lo, hi), max(lo, hi)), None
    flat = re.search(r"(\d+)", text)
    if flat:
        return int(flat.group(1)), None
    return None, ("this work is not paid in a stated wage. Resolve what it is worth "
                  "through `wa api salvage` or the bargain the fiction struck.")


DURATION_HOURS = {"hour": 1.0, "day": 24.0, "week": 168.0, "shift": 8.0}


def _parse_hours(duration: str, default: float = 8.0) -> float:
    """How long the row says the work takes, in its own units.

    Everything that did not say 'hours' - 'days', 'a week', '1-3 days' - used to pass
    eight hours, so a week-long vein survey cost a working day and the character came
    back neither tired nor thirsty.
    """
    text = (duration or "").lower()
    m = re.search(r"(?:(\d+(?:\.\d+)?)\s*-\s*)?(\d+(?:\.\d+)?)?\s*(hour|day|week|shift)", text)
    if not m:
        return default
    unit = DURATION_HOURS[m.group(3)]
    if m.group(1) and m.group(2):          # "1-3 days"
        lo, hi = float(m.group(1)), float(m.group(2))
        return round(random.uniform(min(lo, hi), max(lo, hi))) * unit
    if m.group(2):                          # "10 hours"
        return float(m.group(2)) * unit
    return unit                             # "a week", "days"


def cmd_work(con, a):
    """The jobs that fill the days between crises - and, now, actually working one.

    This was a catalogue: it listed a bellows shift's skill, DC, pay, hours and risk and
    gave a game master no way to take it, so the whole ordinary economy was reading
    material. Taking a shift resolves the check through the same path as any other roll,
    passes its hours through the same path as `elapse`, and pays what the row says.
    """
    if a.take:
        job = one(con, "SELECT * FROM work WHERE id=? OR id LIKE ? OR name LIKE ?",
                  (a.take, f"%{a.take}%", f"%{a.take}%"))
        if not job:
            fail(f"no work matching '{a.take}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM work ORDER BY id")))
        hours = _parse_hours(job["duration"])
        pay, unpriced = _parse_pay(job["pay"])
        sk = one(con, "SELECT s.*, COALESCE(k.rank,0) rank FROM skills s "
                      "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id=?", (job["skill"],))
        if not sk:
            fail(f"the {job['id']} row names a skill the tables do not have: {job['skill']}",
                 "define it: wa api forge define --table skills")
        attr = one(con, "SELECT * FROM attributes WHERE attr=?", (sk["attr"],))
        breakdown = [{"source": f"{sk['attr']} {attr['score']}", "value": modifier(attr["score"])},
                     {"source": f"{sk['id']} rank", "value": sk["rank"]}]
        scene = _scene_modifiers(con, mods=a.mods, adhoc=a.adhoc, situation=a.situation,
                                 applies_class=_skill_class(sk["id"]))
        breakdown.extend(scene["parts"])
        auto = _automatic_mods(con, sk["id"])
        breakdown.extend(auto)
        total_mod = sum(p["value"] for p in breakdown)
        extras = {"automatic_penalties": auto,
                  "inferred_from_situation": scene["inferred"],
                  "adhoc_recorded": scene["adhoc_recorded"]}
        if scene["unknown"]:
            extras["unknown_modifiers"] = scene["unknown"]
        die = random.randint(1, 20)
        total = die + total_mod
        outcome = ("critical" if die == 20 else "fumble" if die == 1
                   else "success" if total >= job["dc"] else "failure")
        went_well = outcome in ("success", "critical")
        earned = 0 if (unpriced or not went_well) else pay + (pay // 2 if outcome == "critical" else 0)
        res = {"ok": True, "work": dict(job), "hours": hours, "die": die,
               "modifier_total": total_mod, "total": total, "dc": job["dc"],
               "breakdown": breakdown, "outcome": outcome, "committed": bool(a.commit),
               "pay": {"rate": job["pay"], "earned": earned,
                       "note": (unpriced if unpriced else
                                "the shift paid" if earned else
                                "a shift that goes wrong does not pay")},
               **extras}
        if unpriced and went_well:
            res["pay"]["settle_with"] = "wa api salvage --source wreck_ground"
        # a shift that goes wrong on a dangerous job is how most people in this world are
        # hurt; the risk column says how badly, and the attempt machinery prices it
        res["consequence"] = _attempt_consequence(
            outcome=outcome, margin=total - job["dc"],
            risk=WORK_RISK_CONSEQUENCE.get(job["risk"], "routine"), consequence="bodily")
        res["progression"] = (_train_skill(con, skill=job["skill"], action=job["name"],
                                           dc=job["dc"], die=die, total=total,
                                           outcome=outcome, modifier=total_mod)
                              if a.commit else
                              {"committed": False, "skill": job["skill"],
                               "projected_xp": award_for(outcome, job["dc"], total_mod)})
        if a.commit:
            if earned:
                save_set(con, "omega", int(save_get(con, "omega", 0) or 0) + earned)
            con.execute("INSERT INTO log(day,entry) VALUES(?,?)",
                        (int(save_get(con, "day", 1)),
                         f"worked a {job['name'].lower()} ({outcome}); {earned} Omega"))
            con.commit()
            res["omega"] = int(save_get(con, "omega", 0) or 0)
        else:
            res["preview"] = "nothing was written; add --commit to work the shift"
        # the hours are the point of a shift, and they cost what any other hours cost
        res["time"] = _pass_time(con, hours, a.commit)
        out(res)

    rows_ = (rows(con, "SELECT * FROM work WHERE id LIKE ? OR where_found LIKE ?",
                  (f"%{a.kind}%", f"%{a.kind}%")) if a.kind else rows(con, "SELECT * FROM work"))
    out({"ok": True, "count": len(rows_), "work": rows_,
         "crafting": rows(con, "SELECT * FROM crafting"),
         "take": "wa api work --take bellows --commit works the shift: check, hours, and pay",
         "note": "work is what fills the days between crises, and it is where most NPCs are met"})


# ----------------------------------------------------------------- violence texture

def cmd_texture(con, a):
    """Sensory material for narrating a specific act of violence in first person."""
    dt = a.type or "ballistic"
    region = a.region or "torso"
    region = {"upper_arm": "arm", "hand": "arm", "thigh": "leg", "knee": "leg",
              "shin": "leg", "foot": "leg", "skull": "head", "face": "head",
              "throat": "head", "chest": "torso", "abdomen": "torso",
              "pelvis": "torso", "spine": "torso"}.get(region, region)
    tx = one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region=?", (dt, region)) or \
         one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region='any'", (dt,)) or \
         one(con, "SELECT * FROM violence_texture WHERE damage_type=?", (dt,))
    if not tx:
        fail(f"no texture for {dt} to the {region}",
             "types: " + ", ".join(sorted({r["damage_type"] for r in
                                           con.execute("SELECT damage_type FROM violence_texture")})))
    phase = a.phase or "during"
    out({"ok": True,
         "damage_type": dt, "region": region,
         "texture": {k: tx[k] for k in ("the_moment", "the_sound", "their_body",
                                        "your_body", "seconds_after")},
         "stress_now": rows(con, "SELECT id,trigger,first_person,mechanical FROM stress_responses "
                                 "WHERE phase=?", (phase,)),
         "beats": rows(con, "SELECT beat,name,what_happens,length,note FROM killing_beats ORDER BY beat"),
         "craft": rows(con, "SELECT principle,do_this,not_this FROM pov_craft LIMIT 5"),
         "instruction": ("Write it in first person, present tense. Use one detail, not three. "
                         "The killing is short; the consequence is long.")})


def cmd_aftermath(con, a):
    window = a.window
    rows_ = (rows(con, "SELECT * FROM aftermath WHERE window=?", (window,)) if window
             else rows(con, "SELECT * FROM aftermath"))
    out({"ok": True, "count": len(rows_), "aftermath": rows_,
         "stress_after": rows(con, "SELECT * FROM stress_responses WHERE phase IN ('after','later')"),
         "note": "sanity lands after the scene, not during it"})


def cmd_pov(con, a):
    out({"ok": True,
         "craft": rows(con, "SELECT * FROM pov_craft"),
         "beats": rows(con, "SELECT * FROM killing_beats ORDER BY beat"),
         "principle": ("The prose does not enjoy this. Flat, exact, and specific. "
                       "Let the facts carry it.")})


# ----------------------------------------------------------------- narrative scope

def _tok(text):
    """Rough token estimate. Four characters to a token is close enough for budgeting."""
    return max(1, len(str(text)) // 4)


# The number of open threads a brief carries whatever the budget says. It is the old fixed
# LIMIT, kept as a floor rather than a ceiling: below it a scene has nothing to be about.
THREAD_FLOOR = 4


def cmd_brief(con, a):
    """Assemble only what this scene needs, inside a token budget.

    Priority order is deliberate: contradiction risk first, because a scene that
    contradicts established fact is worse than a scene that is thin.
    """
    # `or` would swallow an explicit --budget 0 and hand back the 1800-token default
    budget = 1800 if a.budget is None else a.budget
    if budget <= 0:
        fail("a brief needs a positive token budget", "--budget 1800")
    brief = {"ok": True, "scene": {"place": a.place, "with": a.npc, "about": a.about}}
    candidates = []

    def add(key, payload, priority):
        """Collect the section. Trimming happens at the end, by priority, not arrival."""
        if payload:
            candidates.append((priority, key, payload))
        return True

    # 1. state the scene cannot contradict
    san = int(save_get(con, "sanity", 50))
    sb = band(con, "sanity", san)
    add("player", {
        "identity": {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")},
        "hp": f"{save_get(con,'hp')}/{save_get(con,'hp_max')}",
        "sanity": san, "sanity_band": sb["name"], "sanity_effect": sb["effects"],
        "omega": save_get(con, "omega"), "location": save_get(con, "location"),
        "carrying": [f"{r['item']} ({r['qty']})" for r in con.execute("SELECT * FROM inventory")],
    }, 1)

    # 2. facts already established about the participants and place
    subjects = [x for x in (a.npc, a.place, a.about) if x]
    facts = []
    for subj in subjects:
        for r in con.execute(
                "SELECT day,subject,fact,contradicts_check FROM canon_facts "
                "WHERE subject LIKE ? OR fact LIKE ? ORDER BY day DESC LIMIT 6",
                (f"%{subj}%", f"%{subj}%")):
            if dict(r) not in facts:
                facts.append(dict(r))
    if not subjects:
        facts = [dict(r) for r in con.execute(
            "SELECT day,subject,fact,contradicts_check FROM canon_facts ORDER BY day DESC LIMIT 5")]
    add("established_facts", facts, 1)

    # 3. how the people in this scene speak
    if a.npc:
        nv = one(con, "SELECT * FROM npc_voice WHERE npc LIKE ?", (f"%{a.npc}%",))
        npc = one(con, "SELECT * FROM npcs WHERE id LIKE ? OR name LIKE ?",
                  (f"%{a.npc}%", f"%{a.npc}%"))
        if nv or npc:
            voice = one(con, "SELECT * FROM voices WHERE id=?", (nv["base_voice"],)) if nv else None
            add("speaker", {
                "name": npc["name"] if npc else a.npc,
                "status": npc["status"] if npc else "unknown",
                "where": (npc["loc_detail"] or npc["loc"]) if npc else None,
                "note": npc["note"] if npc else None,
                "quirk": nv["quirk"] if nv else None,
                "wants": nv["wants"] if nv else None,
                "withholds": nv["withholds"] if nv else None,
                "opening": nv["opening_note"] if nv else None,
                "voice": {k: voice[k] for k in
                          ("register", "cadence", "idiom", "oaths", "address", "never_says", "tell")}
                if voice else None,
            }, 1)

    # the player's own culture voice, so their narration stays in register
    ident_culture = one(con, "SELECT value FROM identity WHERE key='culture'")
    if ident_culture:
        pv = one(con, "SELECT * FROM voices WHERE scope='culture' AND scope_id=?",
                 (ident_culture["value"],))
        if pv:
            add("player_voice", {k: pv[k] for k in ("register", "cadence", "idiom", "oaths", "never_says")}, 2)

    # 4. idiom that belongs in this scene
    lex = []
    scopes = [a.npc, ident_culture["value"] if ident_culture else None]
    for r in con.execute("SELECT term,meaning,usage,scope_id FROM lexicon WHERE scope='world'"):
        lex.append(dict(r))
    for sc in [x for x in scopes if x]:
        for r in con.execute("SELECT term,meaning,usage,scope_id FROM lexicon WHERE scope_id LIKE ?",
                             (f"%{sc}%",)):
            if dict(r) not in lex:
                lex.append(dict(r))
    add("idiom", lex[:8], 2)

    # 5. threads this scene could touch, heaviest first. Every open one is a candidate:
    # a fixed LIMIT 4 dropped threads silently at any budget, which is the one thing this
    # command promises not to do. The budget decides how many fit, and the rest are
    # reported rather than disappeared.
    threads = [dict(r) for r in con.execute(
        "SELECT id,title,summary,next_beat,weight FROM narrative_threads "
        "WHERE status='open' ORDER BY weight DESC, id")]
    add("open_threads", threads, 1)

    # 6. the place
    if a.place:
        place = one(con, "SELECT * FROM cities WHERE name LIKE ? OR id LIKE ?",
                    (f"%{a.place}%", f"%{a.place}%"))
        region = one(con, "SELECT * FROM regions WHERE id LIKE ? OR name LIKE ?",
                     (f"%{a.place}%", f"%{a.place}%"))
        if place or region:
            add("place", {
                "city": {k: place[k] for k in ("name", "class", "souls", "faction", "standing", "note")}
                if place else None,
                "region": {k: region[k] for k in ("name", "terrain", "hazard", "lore")} if region else None,
            }, 2)

    # 7. what the last scene left hanging
    last = [dict(r) for r in con.execute(
        "SELECT day,place,summary,unresolved FROM scene_log ORDER BY id DESC LIMIT 2")]
    if last:
        add("previously", last, 2)

    # 8. typography, only the elements likely to be used
    wanted = ["speech", "interior", "choices"]
    if a.about and any(w in str(a.about).lower() for w in
                       ("fight", "kill", "combat", "violence", "ambush", "raid", "board")):
        add("violence_craft", {
            "beats": [dict(r) for r in con.execute(
                "SELECT beat,name,what_happens,length FROM killing_beats ORDER BY beat")],
            "principles": [dict(r) for r in con.execute(
                "SELECT principle,do_this,not_this FROM pov_craft LIMIT 6")],
            "stress": [dict(r) for r in con.execute(
                "SELECT id,first_person FROM stress_responses WHERE phase='during'")],
        }, 1)
    if a.npc == "wick" or san < 60:
        wanted.append("hallucination")
    if a.place and "hold" in str(a.place).lower():
        wanted.append("mechanical")
    typo = [dict(r) for r in con.execute(
        f"SELECT id,convention,example FROM typography WHERE id IN ({','.join('?' * len(wanted))})",
        wanted)]
    add("typography", typo, 1)

    # fill by priority: what a scene cannot do without goes in first
    spent, dropped, omitted_threads = 0, [], []
    for priority, key, payload in sorted(candidates, key=lambda x: x[0]):
        if key == "open_threads":
            # threads are trimmed one at a time, heaviest kept, never as a whole section.
            # THREAD_FLOOR of them go in regardless, because a scene with no thread at all
            # has nothing to be about; the rest go in while the budget lasts.
            kept = []
            for index, thread in enumerate(payload):
                cost = _tok(json.dumps(thread, ensure_ascii=False))
                if index < THREAD_FLOOR or spent + cost <= budget:
                    kept.append(thread)
                    spent += cost
                else:
                    omitted_threads.append(thread)
            brief[key] = kept
            continue
        cost = _tok(json.dumps(payload, ensure_ascii=False))
        if priority > 1 and spent + cost > budget:
            dropped.append({"section": key, "tokens": cost, "priority": priority})
            continue
        brief[key] = payload
        spent += cost
    brief["budget"] = {"limit_tokens": budget, "used_tokens": spent,
                       "dropped_for_budget": dropped}
    if omitted_threads:
        brief["omitted_for_size"] = {"open_threads": len(omitted_threads)}
        brief["omitted_note"] = (
            f"{len(omitted_threads)} open thread(s) did not fit this budget and are named "
            "rather than dropped: " + ", ".join(t["id"] for t in omitted_threads) +
            ". Raise --budget to carry them, or call `wa api threads` for all of them.")
    brief["instruction"] = (
        "Write the scene from this. Do not restate the brief. Anything not covered here, "
        "invent freely in register - then record it with: wa api fact --subject X --fact Y")
    out(brief)


def cmd_voice(con, a):
    if a.npc:
        nv = one(con, "SELECT * FROM npc_voice WHERE npc LIKE ?", (f"%{a.npc}%",))
        if not nv:
            fail(f"no voice profile for '{a.npc}'",
                 "list: " + ", ".join(r["npc"] for r in con.execute("SELECT npc FROM npc_voice")))
        v = one(con, "SELECT * FROM voices WHERE id=?", (nv["base_voice"],))
        out({"ok": True, "npc": dict(nv), "voice": dict(v) if v else None})
    rows_ = rows(con, "SELECT * FROM voices WHERE scope_id LIKE ?", (f"%{a.culture or ''}%",))
    out({"ok": True, "count": len(rows_), "voices": rows_})


def cmd_style(con, a):
    rows_ = (rows(con, "SELECT * FROM typography WHERE id LIKE ? OR element LIKE ?",
                  (f"%{a.element}%", f"%{a.element}%")) if a.element
             else rows(con, "SELECT * FROM typography"))
    out({"ok": True, "count": len(rows_), "conventions": rows_,
         "principle": ("These are the house conventions, not a cage. Depart from them when the "
                       "scene is better for it, and stay departed consistently.")})


def cmd_fact(con, a):
    """Record something the model just invented, so it becomes binding."""
    if not (a.subject or "").strip() or not (a.fact or "").strip():
        fail("a fact needs both a subject and a statement",
             'example: --subject vell --fact "She keeps her dead engineer\'s tools."')
    if len((a.fact or "").strip()) < 12:
        fail("that fact is too short to bind anything",
             "state it as a sentence a later scene could contradict")
    day = int(save_get(con, "day", 1))
    con.execute("INSERT INTO canon_facts(day,scope,subject,fact,source,contradicts_check) "
                "VALUES(?,?,?,?,?,?)",
                (day, a.scope, a.subject, a.fact, a.source or "narration", a.check or ""))
    con.commit()
    out({"ok": True, "recorded": {"day": day, "subject": a.subject, "fact": a.fact},
         "total_facts": con.execute("SELECT COUNT(*) FROM canon_facts").fetchone()[0]})


def cmd_scene(con, a):
    """Close a scene: what happened, what is still hanging."""
    if not (a.summary or "").strip() or len(a.summary.strip()) < 12:
        fail("a scene summary must say what happened",
             'example: --summary "Vell hailed over a relay and did not fire."')
    day = int(save_get(con, "day", 1))
    # Resolve the thread before writing anything: a next-beat aimed at a thread that does
    # not exist used to vanish silently, which is how continuity quietly goes missing.
    thread, opened = None, None
    if a.thread:
        matches = rows(con, "SELECT id FROM narrative_threads WHERE id=?", (a.thread,)) or rows(
            con, "SELECT id FROM narrative_threads WHERE id LIKE ? OR title LIKE ?",
            (f"%{a.thread}%", f"%{a.thread}%"))
        if len(matches) > 1:
            fail(f"'{a.thread}' matches more than one thread",
                 "name one of: " + ", ".join(r["id"] for r in matches))
        if not matches and not a.new_thread:
            fail(f"no narrative thread '{a.thread}'",
                 "threads: " + ", ".join(r["id"] for r in con.execute(
                     "SELECT id FROM narrative_threads ORDER BY id")) +
                 "; pass --new-thread to open this one")
        thread = matches[0]["id"] if matches else a.thread
        opened = None if matches else thread
    con.execute("INSERT INTO scene_log(day,place,participants,summary,unresolved) VALUES(?,?,?,?,?)",
                (day, a.place or "", a.participants or "", a.summary, a.unresolved or ""))
    if opened:
        con.execute("INSERT INTO narrative_threads(id,title,status,introduced_day,"
                    "last_touched_day,summary,next_beat,weight) VALUES(?,?,'open',?,?,?,?,1)",
                    (opened, a.thread_title or opened, day, day, a.summary, a.next_beat))
    elif thread:
        con.execute("UPDATE narrative_threads SET last_touched_day=?, next_beat=COALESCE(?,next_beat) "
                    "WHERE id=?", (day, a.next_beat, thread))
    con.commit()
    out({"ok": True, "logged": {"day": day, "place": a.place, "summary": a.summary},
         "thread": thread, "thread_opened": opened,
         "threads_open": [dict(r) for r in con.execute(
             "SELECT id,title,next_beat FROM narrative_threads WHERE status='open'")]})


def cmd_threads(con, a):
    out({"ok": True, "threads": rows(con, "SELECT * FROM narrative_threads ORDER BY weight DESC"),
         "recent_scenes": rows(con, "SELECT * FROM scene_log ORDER BY id DESC LIMIT 5")})


# ----------------------------------------------------------------- adaptive adjudication

def _infer_modifiers(con, text):
    """Match a plainly described scene against the cue table."""
    t = " " + re.sub(r"[^a-z0-9' ]+", " ", (text or "").lower()) + " "
    found, seen = [], set()
    for r in con.execute("SELECT c.modifier, c.phrase, m.value, m.category, m.guidance "
                         "FROM modifier_cues c JOIN modifiers m ON m.id=c.modifier "
                         "ORDER BY length(c.phrase) DESC"):
        if r["modifier"] in seen:
            continue
        # whole words only: a bare substring made "priced" match the cue "ice", so a
        # negotiation picked up treacherous footing, and "numbers" read as drugged_numb
        hit = re.search(r"(?<![a-z0-9])" + re.escape(r["phrase"]) + r"(?![a-z0-9])", t)
        if not hit:
            continue
        pos = hit.start()
        # a phrase inside a negation means the opposite: "no proper tools" is not proper tools
        preceding = t[max(0, pos - 14):pos]
        if re.search(r"\b(no|not|without|never|lacking|barely any)\s+(\w+\s+)?$", preceding):
            continue
        if True:
            seen.add(r["modifier"])
            found.append({"modifier": r["modifier"], "matched_phrase": r["phrase"],
                          "value": r["value"], "category": r["category"],
                          "guidance": r["guidance"]})
    # Exclusive categories permit one entry - you cannot be behind partial and heavy cover
    # at once. Environment, condition, position and equipment genuinely stack.
    EXCLUSIVE = {"cover", "aim", "posture", "target"}
    best, stacking = {}, []
    for f in found:
        if f["category"] in EXCLUSIVE:
            cur = best.get(f["category"])
            if cur is None or abs(f["value"]) > abs(cur["value"]):
                best[f["category"]] = f
        else:
            stacking.append(f)
    return list(best.values()) + stacking, found


def _context_true(con, key, declared):
    """Is this context active? Declared contexts win; otherwise try the stored test."""
    if key in declared:
        return True, "declared"
    r = one(con, "SELECT sql_test FROM context_rules WHERE key=?", (key,))
    if r and r["sql_test"]:
        try:
            v = con.execute(r["sql_test"]).fetchone()
            if v and v[0]:
                return True, "evaluated from live state"
        except sqlite3.Error:
            pass
    return False, None


def _identity_effects(con, skill_id, applies_class, declared):
    """Effects may target a skill id, an attribute (covering every skill built on it),
    or a broad class such as ranged, melee or any."""
    """Traits, bloodline, upbringing and history that bear on this particular roll."""
    ident = {r["key"]: r["value"] for r in con.execute("SELECT * FROM identity")}
    sources = [("bloodline", ident.get("bloodline")), ("upbringing", ident.get("upbringing")),
               ("formative", ident.get("formative")), ("culture", ident.get("culture"))]
    # traits the character actually holds
    for r in con.execute("SELECT id FROM traits"):
        if r["id"] in (ident.get("traits") or "") or r["id"] == ident.get("trait"):
            sources.append(("trait", r["id"]))
    if ident.get("culture") == "skyborn":
        sources.append(("trait", "technomancer"))   # this character's declared trait
        sources.append(("trait", "frail_lungs"))
    applied, skipped = [], []
    for stype, sid in sources:
        if not sid:
            continue
        for e in con.execute("SELECT * FROM effects WHERE source_type=? AND source_id=?", (stype, sid)):
            targets = {skill_id, applies_class, "any"}
            sk_row = one(con, "SELECT attr FROM skills WHERE id=?", (skill_id,))
            if sk_row:
                targets.add(sk_row["attr"])
            if e["applies_to"] not in targets:
                continue
            if e["context"]:
                active, how = _context_true(con, e["context"], declared)
                if not active:
                    skipped.append({"source": f"{stype}:{sid}", "value": e["value"],
                                    "needs_context": e["context"], "note": e["note"]})
                    continue
                applied.append({"source": f"{stype}:{sid} ({e['context']})", "value": e["value"],
                                "note": e["note"], "context_via": how})
            else:
                applied.append({"source": f"{stype}:{sid}", "value": e["value"], "note": e["note"]})
    return applied, skipped


def cmd_situation(con, a):
    """Describe a scene in plain language; get the modifiers it implies."""
    chosen, all_matches = _infer_modifiers(con, a.text)
    declared = [c.strip() for c in (a.context or "").split(",") if c.strip()]
    assumed = not a.skill
    skill_id = a.skill or "gunplay"
    sk = one(con, "SELECT * FROM skills WHERE id LIKE ?", (f"%{skill_id}%",))
    skill_id = sk["id"] if sk else skill_id
    # A scene described from the enemy's side is not the player's roll. Their traits and
    # the player's bleeding, madness and thirst have no business in it — read literally,
    # that used to hand a raider the player's wounds as a penalty on their own shot.
    incoming = bool(getattr(a, "incoming", False))
    ident_applied, ident_skipped = ([], []) if incoming else _identity_effects(
        con, skill_id, _skill_class(skill_id), declared)
    auto = [] if incoming else _automatic_mods(con, skill_id)
    total = (sum(m["value"] for m in chosen) + sum(e["value"] for e in ident_applied)
             + sum(x["value"] for x in auto))
    mods = ",".join(m["modifier"] for m in chosen)
    res = {"ok": True, "description": a.text, "skill": skill_id,
           # a scene read as gunplay carries ranged penalties a social scene should not;
           # the game master has to be able to see the skill was guessed, not given
           "skill_assumed": assumed,
           "inferred_modifiers": chosen,
           "all_phrase_matches": all_matches,
           "identity_effects": ident_applied,
           "identity_dormant": ident_skipped,
           "automatic_penalties": auto,
           "net_modifier": total,
           # the suggested command must reproduce this reading exactly, so the whole
           # description goes through; only the quoting is adjusted for the shell
           "apply_with": ("wa api resolve --skill %s%s --situation \"%s\""
                          % (skill_id, f" --mods {mods}" if mods else "",
                             (a.text or "").replace('"', "'"))),
           "note": "nothing here is committed; pass the same text to resolve or shoot"}
    if incoming:
        res["reading"] = "incoming"
        res["excluded"] = ("the player character's sanity band, untreated bleeding, survival "
                           "penalties and identity effects. They belong to the player's own "
                           "rolls, not to a shot taken at them.")
        res["apply_with"] = ("wa api incoming --attacker <enemy id> --distance <m> "
                             "--situation \"%s\"" % (a.text or "").replace('"', "'"))
        res["note"] = ("nothing here is committed; pass the same text to `incoming`, which "
                       "resolves the attacker from the enemies table and rolls the hit "
                       "location itself")
    elif assumed:
        res["assumption"] = ("no --skill was given, so gunplay was assumed: ranged "
                             "modifiers and the sanity band's shooting penalty are "
                             "included. Pass --skill for a social or technical scene. "
                             "If this is the enemy shooting at you, pass --incoming.")
    out(res)


def cmd_promote(con, a):
    """Ad hoc rulings that keep recurring should become part of the library."""
    rows_ = rows(con, "SELECT * FROM adhoc_log WHERE uses>=? ORDER BY uses DESC", (a.threshold,))
    out({"ok": True, "threshold": a.threshold, "candidates": rows_,
         "note": ("Define recurring rulings so they are consistent: "
                  "wa api forge define --table modifiers --data '{...}'")})


# ----------------------------------------------------------------- modifiers and combat

def cmd_modifiers(con, a):
    """The library a game master selects from, with guidance on when each applies."""
    clauses, params = [], []
    if a.category:
        clauses.append("category LIKE ?"); params.append(f"%{a.category}%")
    if a.applies:
        clauses.append("(applies_to=? OR applies_to='any')"); params.append(a.applies)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    groups = {}
    for r in con.execute(f"SELECT * FROM modifiers {where} ORDER BY category, value DESC", params):
        groups.setdefault(r["category"], []).append(
            {"id": r["id"], "value": r["value"], "applies_to": r["applies_to"],
             "guidance": r["guidance"], "stacks": r["stacks"]})
    out({"ok": True, "categories": groups,
         "count": sum(len(v) for v in groups.values()),
         "usage": "wa api resolve --skill gunplay --dc 11 --mods aimed_2s,cover_partial,ash_haze",
         "note": "ad hoc modifiers are allowed: --adhoc '-2:improvised grip'"})


def _skill_class(skill_id):
    """Which family of modifiers a check may legitimately draw on. Everything that is
    neither shooting nor a brawl is an ordinary task check."""
    return {"gunplay": "ranged", "brawl": "melee"}.get(skill_id, "skill")


def _collect_mods(con, mod_csv, adhoc_list, applies_class=None):
    applied, total, unknown, seen, mismatched = [], 0, [], set(), []
    for name in [m.strip() for m in (mod_csv or "").split(",") if m.strip()]:
        r = one(con, "SELECT * FROM modifiers WHERE id=?", (name,)) or \
            one(con, "SELECT * FROM modifiers WHERE id LIKE ?", (f"%{name}%",))
        if r:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            # applies_to is a claim about what the modifier means. A ranged cover bonus
            # on a social check is a mistake, and a silent one is worse than a refused one.
            if applies_class and r["applies_to"] not in (applies_class, "any"):
                mismatched.append({"id": r["id"], "value": r["value"],
                                   "applies_to": r["applies_to"], "asked_for": applies_class,
                                   "why": f"{r['id']} applies to {r['applies_to']} checks, "
                                          f"and this is a {applies_class} check"})
                continue
            applied.append({"id": r["id"], "value": r["value"], "guidance": r["guidance"],
                            "category": r["category"], "stacks": r["stacks"]})
            total += r["value"]
        else:
            unknown.append(name)
    for item in adhoc_list or []:
        val, _, why = str(item).partition(":")
        try:
            v = int(val)
        except ValueError:
            unknown.append(item); continue
        applied.append({"id": "adhoc", "value": v, "guidance": why or "game master judgement"})
        total += v
    return applied, total, unknown, mismatched


def _sanity_ranged_penalty(con, san):
    """The ranged penalty the current sanity band carries, and what it must not undercut.

    Bands run from Steady down to Lost. Only 'Insane' states a number ("-4 ranged");
    'Psychotic' and 'Lost' are worse but describe seizure and horror instead. Read
    literally that made a character deeper into madness shoot better than one merely
    Insane. A band therefore inherits the harshest ranged penalty any gentler band
    states, which keeps the curve monotonic without inventing a value.
    """
    here = band(con, "sanity", san)
    rows_ = rows(con, "SELECT lo,name,effects FROM bands WHERE kind='sanity' ORDER BY lo")
    current = next((r for r in rows_ if r["name"] == here["name"]), None)
    if current is None:
        return 0, here
    worst = 0
    for r in rows_:
        if r["lo"] < current["lo"]:
            continue  # more severe than where we are; it does not constrain us
        match = re.search(r"-(\d+)\s*ranged", r["effects"] or "", re.I)
        if match:
            worst = min(worst, -int(match.group(1)))
    return worst, here


def _automatic_mods(con, skill_id):
    """Penalties the world imposes whether or not the game master remembers them."""
    auto = []
    san = int(save_get(con, "sanity", 50))
    ranged_penalty, sanity_band = _sanity_ranged_penalty(con, san)
    if ranged_penalty and skill_id == "gunplay":
        auto.append({"source": f"{sanity_band['name']} band", "value": ranged_penalty})
    for c in con.execute("SELECT c.name,c.effect FROM active_conditions ac "
                         "JOIN conditions c ON c.id=ac.condition"):
        if "-2 to all" in c["effect"] or "-2 everything" in c["effect"]:
            auto.append({"source": c["name"], "value": -2})
    bleed = con.execute("SELECT COALESCE(SUM(w.blood_rate),0) FROM active_wounds aw "
                        "JOIN wounds w ON w.id=aw.wound WHERE aw.treated=0").fetchone()[0]
    if bleed and bleed >= 3:
        auto.append({"source": f"bleeding {bleed}/round", "value": -3})
    survival, worst = _survival_penalties(con)
    if worst:
        source = next(p["source"] for p in survival if p["value"] == worst)
        auto.append({"source": f"survival: {source}", "value": worst})
    return auto


def _log_adhoc(con, adhoc_list):
    """Record every ad hoc ruling so `promote` can see which ones recur.

    A ruling is a fact about the table, not about the world: it costs the character
    nothing and changes no state, so it is logged whether or not the call commits.
    Gating this on --commit meant a game master who previewed a judgement — which is
    what the documented examples do — taught the system nothing, and `promote` only
    ever offered the rows that shipped in the dump. Returns what was recorded so the
    caller can show it rather than writing silently.
    """
    day = int(save_get(con, "day", 1))
    recorded = []
    for item in adhoc_list or []:
        val, _, why = str(item).partition(":")
        try:
            v = int(val)
        except ValueError:
            continue
        key = (why or "unlabelled").strip().lower()[:80]
        con.execute("""INSERT INTO adhoc_log(phrase,value,uses,first_day,last_day)
                       VALUES(?,?,1,?,?)
                       ON CONFLICT(phrase) DO UPDATE SET uses=uses+1, last_day=excluded.last_day""",
                    (key, v, day, day))
        uses = con.execute("SELECT uses FROM adhoc_log WHERE phrase=?", (key,)).fetchone()[0]
        recorded.append({"phrase": key, "value": v, "uses": uses})
    if recorded:
        con.commit()
    return recorded


def _scene_modifiers(con, *, mods, adhoc, situation, applies_class):
    """Everything the scene contributes to one roll: named modifiers, ad hoc rulings,
    and whatever a plainly described situation implies.

    One implementation for `resolve`, `shoot` and `turn`, so the same sentence reads the
    same way whichever route the game master takes, and so an ad hoc ruling is recorded
    from all three rather than from one branch of one command.
    """
    applied, _total, unknown, mismatched = _collect_mods(con, mods, adhoc, applies_class)
    parts = [{"source": m["id"], "value": m["value"], "guidance": m["guidance"]}
             for m in applied]
    inferred = []
    if situation:
        chosen, _all = _infer_modifiers(con, situation)
        have = {m["id"] for m in applied}
        # a named modifier already occupies its exclusive category; inference must not
        # stack a second cover or a second aim on top of the one the GM chose
        exclusive_categories = {m["category"] for m in applied
                                if m.get("category") in {"aim", "cover", "target"}}
        for m in chosen:
            if m["modifier"] not in have and m["category"] not in exclusive_categories:
                inferred.append(m)
                parts.append({"source": f"{m['modifier']} (inferred)", "value": m["value"],
                              "guidance": f"matched '{m['matched_phrase']}'"})
    return {"parts": parts, "applied": applied, "inferred": inferred,
            "unknown": unknown, "mismatched": mismatched,
            "adhoc_recorded": _log_adhoc(con, adhoc)}


def _train_skill(con, *, skill, action, dc, die, total, outcome, modifier):
    """Persist one exercised skill. Every route that resolves a check trains the skill it
    exercised — a committed `resolve` or `shoot` is as much practice as a committed `turn`,
    and a game master should never have to choose between honest modifiers and advancement.
    """
    try:
        progression = record_skill_use(
            con, skill=skill, action=action, dc=dc, die=die, total=total,
            outcome=outcome, modifier=modifier, day=int(save_get(con, "day", 1)))
    except ValueError as ex:
        return {"committed": False, "skill": skill, "error": str(ex)}
    progression["committed"] = True
    con.commit()
    return progression


def _dice_rule(con):
    """What this world says a natural 20 and a natural 1 are, in its own words."""
    r = one(con, "SELECT rule FROM rules WHERE category='dice' AND rule LIKE '%atural 20%'")
    return r["rule"] if r else "Natural 20 is a critical success; natural 1 is a fumble."


def _check_critical(con, outcome, dc, total):
    """A critical on a check that deals no damage. It is still not an ordinary success:
    the die carries the attempt regardless of the total, and it earns more practice."""
    if outcome != "critical":
        return None
    return {"rule": _dice_rule(con),
            "counts_as": "success regardless of the total",
            "carried_the_roll": total < dc,
            "damage": None,
            "note": ("A check inflicts no damage, so the engine has no multiplier to give. "
                     "The mechanical rider is that the total did not have to reach the DC, "
                     "and the attempt trains the skill harder when committed."),
            "narrate": "the bonus detail the rules table asks for: something extra the character gets"}


def _zone_for_sub_location(con, sub):
    """The called-shot zone a struck structure belongs to.

    Matched on the engine's own names rather than a hand-written table: a hit_zones row
    applies when its zone appears in the struck sub-location's id, name or parent region
    — 'temple' in temple_sub, 'throat' in the carotid's parent, 'hand' in hand_sub. Where
    nothing matches, the anatomy tables simply define no zone for that structure and the
    caller must not invent one.
    """
    def hit(token, sub_row):
        pattern = r"(?<![a-z])" + re.escape(token) + r"(?![a-z])"
        for hay in (sub_row["id"].replace("_", " "), (sub_row["name"] or "").lower(),
                    (sub_row["parent"] or "").replace("_", " ")):
            if re.search(pattern, hay):
                return True
        return False

    zones = rows(con, "SELECT * FROM hit_zones")
    for exact in (True, False):
        best = None
        for z in zones:
            token = z["zone"].replace("_", " ")
            if not exact:
                token = token.split(" ")[-1]        # weapon_hand also answers to 'hand'
            if hit(token, sub):
                if best is None or abs(z["dmg_mult"] - 1.0) > abs(best["dmg_mult"] - 1.0):
                    best = z
        if best:
            return best
    return None


def _critical_hit(con, sub, damage_roll):
    """What a natural 20 does to a hit, using only what the tables already state.

    Two facts exist in the data and neither was reaching the shot. The Insane band's
    effects define the world's one notion of an extreme damage result — 'max damage' —
    so a critical takes the weapon's maximum rather than its roll. And `hit_zones` gives
    each zone a damage multiplier and a rider effect, so a critical to the throat is not
    a critical to the foot. A zone whose multiplier is below one never makes a critical
    worse than the roll it replaced; its rider — disarmed, pinned — is the point.
    """
    zone = _zone_for_sub_location(con, sub)
    mult = zone["dmg_mult"] if zone else 1.0
    maximum = damage_roll.get("maximum", damage_roll.get("raw", 0))
    rolled = damage_roll.get("raw", 0)
    applied = max(rolled, int(round(maximum * mult)))
    band_row = one(con, "SELECT name,effects FROM bands WHERE kind='sanity' AND effects LIKE '%max damage%'")
    effect = {
        "rule": _dice_rule(con),
        "max_damage_basis": (f"the {band_row['name']} band states 'max damage'; it is the "
                             "only definition of an extreme damage result this world holds"
                             if band_row else "maximum weapon damage"),
        "rolled_damage": rolled, "maximum_damage": maximum,
        "damage_multiplier": mult, "damage_applied": applied,
        "zone": zone["zone"] if zone else None,
        "zone_effect": zone["effect"] if zone else None,
        # a zone worth less than the weapon's maximum must not turn a good roll into a
        # worse one; when that happens the roll stands and the rider is what the crit gives
        "rolled_damage_kept": rolled > int(round(maximum * mult)),
    }
    if zone and zone["condition"]:
        effect["inflicts"] = one(con, "SELECT * FROM conditions WHERE id=?", (zone["condition"],))
    if not zone:
        effect["note"] = (f"no hit_zones row covers the {sub['name'].lower()}, so the critical "
                          "is maximum damage with no rider; the tables state nothing further")
    damage_roll["rolled_raw"] = rolled
    damage_roll["raw"] = applied
    damage_roll["critical"] = True
    damage_roll["critical_rule"] = ("a natural 20 deals the weapon's maximum, scaled by the "
                                    "struck zone's multiplier, so `raw` may exceed `maximum`")
    return effect


def cmd_resolve(con, a):
    sk = one(con, "SELECT s.*, COALESCE(k.rank,0) rank FROM skills s "
                  "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id LIKE ?", (f"%{a.skill}%",))
    if not sk:
        fail(f"no skill matching '{a.skill}'",
             "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM skills")))
    attr = one(con, "SELECT * FROM attributes WHERE attr=?", (sk["attr"],))
    parts = [{"source": f"{sk['attr']} {attr['score']}", "value": modifier(attr["score"])},
             {"source": f"{sk['id']} rank", "value": sk["rank"]}]
    support = related_skill_modifiers(con, primary=sk["id"],
                                      action=a.situation or "", requested=a.support)
    if support["unknown"]:
        fail("unknown supporting skill(s)", ", ".join(support["unknown"]))
    parts.extend(support["applied"])
    scene = _scene_modifiers(con, mods=a.mods, adhoc=a.adhoc,
                             situation=getattr(a, "situation", None),
                             applies_class=_skill_class(sk["id"]))
    unknown, mismatched, inferred = scene["unknown"], scene["mismatched"], scene["inferred"]
    parts.extend(scene["parts"])

    declared = [c.strip() for c in (getattr(a, "context", "") or "").split(",") if c.strip()]
    ident_applied, ident_skipped = _identity_effects(con, sk["id"], "any", declared)
    for e in ident_applied:
        parts.append({"source": e["source"], "value": e["value"], "guidance": e["note"]})

    auto = _automatic_mods(con, sk["id"])
    parts.extend(auto)
    total_mod = sum(p["value"] for p in parts)
    die = random.randint(1, 20)
    total = die + total_mod
    dc = a.dc if a.dc is not None else 11
    outcome = ("critical" if die == 20 else "fumble" if die == 1
               else "success" if total >= dc else "failure")
    res = {"ok": True, "skill": sk["id"], "die": die, "modifier_total": total_mod,
           "total": total, "dc": dc, "margin": total - dc,
           "outcome": outcome,
           "breakdown": parts, "automatic_penalties": auto,
           "identity_effects": ident_applied, "inferred_from_situation": inferred,
           "supporting_skills": support,
           "adhoc_recorded": scene["adhoc_recorded"], "committed": bool(a.commit)}
    crit = _check_critical(con, outcome, dc, total)
    if crit:
        res["critical_effect"] = crit
    # a committed check is practice. Without this a game master had to run the same
    # action twice — once through `resolve` for the modifiers, once through `turn` for
    # the experience — or give up one of them.
    action = (getattr(a, "action", None) or getattr(a, "situation", None)
              or f"{sk['id']} check")
    res["progression"] = (_train_skill(con, skill=sk["id"], action=action, dc=dc, die=die,
                                       total=total, outcome=outcome, modifier=total_mod)
                          if a.commit else
                          {"committed": False, "skill": sk["id"],
                           "projected_xp": award_for(outcome, dc, total_mod)})
    if ident_skipped:
        res["identity_dormant"] = ident_skipped
    if unknown:
        res["unknown_modifiers"] = unknown; res["hint"] = "see: wa api modifiers"
    if mismatched:
        res["mismatched_modifiers"] = mismatched
        res["hint"] = f"see: wa api modifiers --applies {_skill_class(sk['id'])}"
    if a.seconds:
        res["time_cost_seconds"] = a.seconds
    out(res)


def applies_class_for(wpn):
    return "melee" if wpn["class"] == "melee" else "ranged"


def cmd_shoot(con, a):
    if a.distance is not None and a.distance < 0:
        fail("distance cannot be negative", "--distance is measured in metres")
    valid_aims = {r["aim"] for r in con.execute("SELECT DISTINCT aim FROM hit_distribution")}
    if a.aim not in valid_aims:
        fail(f"unknown aim distribution '{a.aim}'", "valid: " + ", ".join(sorted(valid_aims)))
    wpn = one(con, "SELECT * FROM weapons WHERE id LIKE ? OR name LIKE ?",
              (f"%{a.weapon}%", f"%{a.weapon}%"))
    if not wpn:
        fail(f"no weapon matching '{a.weapon}'",
             "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM weapons")))

    band_row = None
    if a.distance is not None:
        eff, mx = wpn["effective_m"], wpn["max_m"]
        key = ("point_blank" if a.distance <= 2 else "close" if a.distance <= eff / 4
               else "effective" if a.distance <= eff else "long" if a.distance <= eff * 2
               else "extreme" if a.distance <= mx else "beyond")
        band_row = one(con, "SELECT * FROM range_bands WHERE band=?", (key,))
        if band_row["modifier"] == -99:
            out({"ok": True, "weapon": wpn["name"], "range_band": key, "outcome": "out_of_range",
                 "distance_m": a.distance, "max_m": mx, "note": "the round will not reach"})

    skill_id = "brawl" if wpn["class"] == "melee" else "gunplay"
    sk = one(con, "SELECT s.*, COALESCE(k.rank,0) rank FROM skills s "
                  "LEFT JOIN skill_ranks k ON k.skill=s.id WHERE s.id=?", (skill_id,))
    attr = one(con, "SELECT * FROM attributes WHERE attr=?", (sk["attr"],))
    parts = [{"source": f"{sk['attr']} {attr['score']}", "value": modifier(attr["score"])},
             {"source": f"{skill_id} rank", "value": sk["rank"]},
             {"source": f"{wpn['name']} handling", "value": wpn["handling"]}]
    support = related_skill_modifiers(con, primary=skill_id,
                                      action=a.situation or "", requested=a.support)
    if support["unknown"]:
        fail("unknown supporting skill(s)", ", ".join(support["unknown"]))
    parts.extend(support["applied"])
    if band_row:
        parts.append({"source": f"range {band_row['band']} ({a.distance}m)",
                      "value": band_row["modifier"]})
    scene = _scene_modifiers(con, mods=a.mods, adhoc=a.adhoc,
                             situation=getattr(a, "situation", None),
                             applies_class=applies_class_for(wpn))
    unknown, mismatched, inferred = scene["unknown"], scene["mismatched"], scene["inferred"]
    parts.extend(scene["parts"])
    declared = [c.strip() for c in (getattr(a, "context", "") or "").split(",") if c.strip()]
    ident_applied, _skipped = _identity_effects(con, skill_id, applies_class_for(wpn), declared)
    for e in ident_applied:
        parts.append({"source": e["source"], "value": e["value"], "guidance": e["note"]})
    if "spread forgives" in (wpn["notes"] or ""):
        neg = sum(p["value"] for p in parts if p["value"] < 0)
        offset = min(2, abs(neg))
        if offset:
            parts.append({"source": "spread pattern forgives aim", "value": offset})
    parts.extend(_automatic_mods(con, skill_id))

    sub = None
    if a.zone:
        sub = one(con, "SELECT * FROM sub_locations WHERE id LIKE ? OR name LIKE ?",
                  (f"%{a.zone}%", f"%{a.zone}%"))
        if not sub:
            fail(f"no sub-location matching '{a.zone}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM sub_locations")))
        parts.append({"source": f"called shot: {sub['name']}", "value": sub["size_mod"]})

    total_mod = sum(p["value"] for p in parts)
    die = random.randint(1, 20)
    total = die + total_mod
    dc = a.dc if a.dc is not None else 9
    hit = die == 20 or (die != 1 and total >= dc)
    outcome = "critical" if die == 20 else "fumble" if die == 1 else "hit" if hit else "miss"

    res = {"ok": True, "committed": bool(a.commit),
           "weapon": {"id": wpn["id"], "name": wpn["name"], "damage": wpn["damage"],
                      "damage_type": wpn["damage_type"], "cycle_seconds": wpn["cycle_seconds"],
                      "reload_seconds": wpn["reload_seconds"], "capacity": wpn["capacity"],
                      "armour_pierce": wpn["armour_pierce"]},
           "range_band": band_row["band"] if band_row else None,
           "die": die, "modifier_total": total_mod, "total": total, "dc": dc,
           "breakdown": parts,
           "identity_effects": ident_applied,
           "supporting_skills": support,
           "inferred_from_situation": inferred,
           "adhoc_recorded": scene["adhoc_recorded"],
           "outcome": outcome,
           "timing": {"cycle_seconds": wpn["cycle_seconds"],
                      "reload_seconds": wpn["reload_seconds"],
                      "note": f"next shot available after {wpn['cycle_seconds']}s"}}
    if unknown:
        res["unknown_modifiers"] = unknown
    if mismatched:
        res["mismatched_modifiers"] = mismatched
    # a shot is practice at shooting. `turn` was the only route that trained a skill,
    # which forced the game master to choose between a real ballistic resolution and
    # the character ever getting better at it.
    shot_action = (getattr(a, "situation", None)
                   or f"{outcome} with {wpn['name']}"
                   + (f" at {a.distance}m" if a.distance is not None else ""))
    # the progression ledger counts successes and failures, not hits and misses
    trained_outcome = {"hit": "success", "miss": "failure"}.get(outcome, outcome)
    res["progression"] = (_train_skill(con, skill=skill_id, action=shot_action, dc=dc, die=die,
                                       total=total, outcome=trained_outcome, modifier=total_mod)
                          if a.commit else
                          {"committed": False, "skill": skill_id,
                           "projected_xp": award_for(trained_outcome, dc, total_mod)})

    if hit:
        if not sub:
            roll = random.randint(1, 100)
            aim = a.aim or "unaimed"
            d = one(con, "SELECT sub_location FROM hit_distribution WHERE aim=? AND ? BETWEEN lo AND hi",
                    (aim, roll)) or \
                one(con, "SELECT sub_location FROM hit_distribution WHERE aim='unaimed' AND ? BETWEEN lo AND hi",
                    (roll,))
            sub = one(con, "SELECT * FROM sub_locations WHERE id=?", (d["sub_location"],))
            res["location_roll"] = {"aim": aim, "d100": roll}
        res["hit_location"] = {"id": sub["id"], "name": sub["name"], "parent": sub["parent"],
                               "structures": sub["structures"],
                               "armour_typical": sub["armour_typical"], "effect": sub["effect"]}
        damage_roll = roll_damage(wpn["damage"], strength_modifier=modifier(attr["score"]))
        if die == 20:
            # a natural 20 used to reach the wound tables looking exactly like an ordinary
            # hit. It now takes maximum damage by the Insane band's own definition, scaled
            # by the struck zone's multiplier, and carries that zone's rider effect.
            res["critical_effect"] = _critical_hit(con, sub, damage_roll)
        trauma = resolve_trauma(
            damage_type=wpn["damage_type"], parent=sub["parent"],
            raw_damage=damage_roll["raw"], armour=sub["armour_typical"],
            armour_pierce=wpn["armour_pierce"], critical=die == 20)
        res["damage_roll"] = damage_roll
        res["trauma"] = trauma
        dt = one(con, "SELECT * FROM damage_types WHERE id=?", (wpn["damage_type"],))
        if dt:
            res["damage_effect"] = {"type": dt["name"], "against_soft": dt["against_soft"],
                                    "against_armour": dt["against_armour"],
                                    "wound_bias": dt["wound_bias"],
                                    "net_armour": max(0, sub["armour_typical"] - wpn["armour_pierce"])}
        region = sub["parent"]
        broad = ("head" if region in ("skull", "face", "throat")
                 else "torso" if region in ("chest", "abdomen", "pelvis", "spine")
                 else "arm" if region in ("upper_arm", "hand")
                 else "leg" if region in ("thigh", "knee", "shin", "foot")
                 else "limb")
        tx = one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region=?",
                 (wpn["damage_type"], broad)) or \
             one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region='any'",
                 (wpn["damage_type"],))
        if not tx:
            texture_family = {"cleaving": "cutting", "hooking": "cutting"}.get(wpn["damage_type"])
            if texture_family:
                tx = one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region=?",
                         (texture_family, broad)) or one(
                             con, "SELECT * FROM violence_texture WHERE damage_type=? AND region='any'",
                             (texture_family,))
        if tx:
            res["texture"] = {k: tx[k] for k in ("the_moment", "the_sound", "their_body",
                                                 "your_body", "seconds_after")}
            res["first_person"] = {
                "perspective": "first_person", "tense": "present",
                "text": " ".join(part.strip() for part in
                                  (tx["your_body"], trauma_observation(trauma) or tx["the_moment"],
                                   "" if not trauma["penetrated"] or trauma["dismemberment"] else tx["their_body"],
                                   "" if not trauma["penetrated"] else tx["seconds_after"]) if part),
                "constraints": ("The resolved anatomy and outcome are immutable. Keep the violence "
                                "brief, physical, non-celebratory, and limited to observed facts.")}
            res["narrate"] = ("First person, present tense. Sensation, impact, anatomy, consequence. "
                              "Do not add a second wound or revise the mechanical result.")
        # A structure can offer more than one wound — the cranium lists
        # "skull_pen / skull_blunt" — and taking the first regardless of what struck it
        # made a club produce a fatal gunshot wound. Pick by the weapon's damage type,
        # and fall back to the first candidate when nothing in the table matches.
        candidates = [hint.strip() for hint in sub["wound_hint"].split("/") if hint.strip()]
        wanted = WEAPON_MECHANISM.get((wpn["damage_type"] or "").lower())
        wnd = None
        if wanted and len(candidates) > 1:
            for candidate in candidates:
                row = one(con, "SELECT * FROM wounds WHERE id=?", (candidate,))
                if row and row["mechanism"] in (wanted, "any"):
                    wnd = row
                    break
        if wnd is None and candidates:
            wnd = one(con, "SELECT * FROM wounds WHERE id=?", (candidates[0],))
        if wnd:
            res["wound"] = dict(wnd)
            res["cause"] = _cause_block(wnd, wpn["damage_type"], sub)
            res["medical_reality"] = {
                "immediate": wnd["immediate"], "functional_effect": trauma["function"],
                "bleeding_per_round": wnd["blood_rate"] if trauma["penetrated"] else 0,
                "ongoing": wnd["ongoing"] if trauma["penetrated"] else "observe for blunt trauma",
                "treatment": wnd["treatment"] if trauma["penetrated"] else "inspect armour and underlying tissue",
                "untreated": wnd["untreated"] if trauma["penetrated"] else "bruising or occult injury remains possible"}
            res["aftermath"] = {
                "seconds": rows(con, "SELECT subject,detail,sanity_note FROM aftermath WHERE window='seconds'"),
                "minutes": rows(con, "SELECT subject,detail,sanity_note FROM aftermath WHERE window='minutes'"),
                "continuity": ("Dismemberment, destroyed function, treatment, witnesses, and blood debt "
                               "remain true after initiative ends.")}
            if a.commit:
                res["note"] = ("The hit describes the target, not the player character. "
                               "No player wound was persisted; use 'wound --commit' when the player is hit.")
        # the engine rolled this damage and knows what the armour stopped; naming who was
        # shot is enough, and the game master never re-enters a number the engine has
        res["target_effect"] = _spend_damage_on_foe(
            con, getattr(a, "at", None), trauma["tissue_damage"], commit=a.commit)
        if "first_person" not in res:
            observed = trauma_observation(trauma)
            res["first_person"] = {
                "perspective": "first_person", "tense": "present",
                "text": observed or (f"The {wpn['name']} strikes the {sub['name'].lower()}. "
                                     f"{sub['effect']}"),
                "constraints": ("The resolved anatomy, penetration, function, and outcome are immutable. "
                                "Do not invent additional wounds or knowledge unavailable to the actor.")}
    else:
        res["first_person"] = {
            "perspective": "first_person", "tense": "present",
            "text": ("The weapon moves in my hands. The shot is gone before I can correct it. "
                     "The target is still moving."),
            "constraints": "A miss causes no wound; do not invent contact or injury."
        }
    out(res)


def cmd_weapons(con, a):
    ws = rows(con, "SELECT * FROM weapons WHERE id LIKE ? OR class LIKE ?",
              (f"%{a.weapon or ''}%", f"%{a.weapon or ''}%"))
    out({"ok": True, "count": len(ws), "weapons": ws,
         "range_bands": rows(con, "SELECT * FROM range_bands"),
         "damage_types": rows(con, "SELECT * FROM damage_types")})


def cmd_anatomy(con, a):
    subs = (rows(con, "SELECT * FROM sub_locations WHERE parent LIKE ?", (f"%{a.parent}%",))
            if a.parent else rows(con, "SELECT * FROM sub_locations"))
    out({"ok": True, "count": len(subs), "sub_locations": subs,
         "aim_tables": [r["aim"] for r in con.execute("SELECT DISTINCT aim FROM hit_distribution")]})


# ----------------------------------------------------------------- fire coming the other way
#
# `shoot`, `attack`, `resolve` and `situation` all resolve from the player character's
# sheet: their skill ranks, their sanity band, their bleed rate, their thirst. That is
# correct for a shot the player takes and catastrophic for a shot taken at them, because
# it leaves the game master to choose the hit location by hand — and choosing the location
# is choosing the severity, which is choosing whether the player lives.
#
# `incoming` is the other direction. The attacker's competence comes off the `enemies`
# table or is stated outright; the hit location still falls out of the same d100
# `hit_distribution` roll, so the engine decides what was struck and how badly. Nothing
# about the player's madness or dehydration touches the attacker's roll. What the player
# contributes is their defence: the cover they are actually behind, the armour they are
# actually wearing, whether they saw it coming, and how badly they are already hurt.


def _broad_region(parent: str) -> str:
    """The coarse region the texture and armour tables speak in."""
    return ("head" if parent in ("skull", "face", "throat")
            else "torso" if parent in ("chest", "abdomen", "pelvis", "spine")
            else "arm" if parent in ("upper_arm", "hand")
            else "leg" if parent in ("thigh", "knee", "shin", "foot")
            else "limb")


def _violence_texture(con, damage_type: str, parent: str):
    """The narration material for this damage type against this region."""
    broad = _broad_region(parent)
    for dt in (damage_type, {"cleaving": "cutting", "hooking": "cutting"}.get(damage_type)):
        if not dt:
            continue
        tx = one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region=?",
                 (dt, broad)) or \
            one(con, "SELECT * FROM violence_texture WHERE damage_type=? AND region='any'", (dt,))
        if tx:
            return tx
    return None


def _spend_damage_on_foe(con, foe_ref, tissue_damage: int, *, commit: bool):
    """Take a shot's own damage off the combatant it was aimed at.

    The anatomy already resolved what got through the armour at the struck structure, so
    naming who was hit is the whole of it. Without `--at` this reports that the shot has
    no sheet to write to, which is what used to be true of every shot in the game.
    """
    if not foe_ref:
        if con.execute("SELECT COUNT(*) FROM combatants WHERE state='standing'").fetchone()[0]:
            return {"applied": False,
                    "note": "name who was shot with --at <foe id> and the damage lands on them",
                    "standing": [r["id"] for r in
                                 con.execute("SELECT id FROM combatants WHERE state='standing'")]}
        return {"applied": False,
                "note": ("no combatant was named and none is in play, so this hit describes "
                         "someone the engine is not tracking. Put them on the table with "
                         "wa api foe --add <enemy> to have their hit points kept.")}
    foe = one(con, "SELECT * FROM combatants WHERE id=? OR name LIKE ?",
              (foe_ref, f"%{foe_ref}%"))
    if not foe:
        fail(f"nobody in this fight matching '{foe_ref}'",
             "in play: " + (", ".join(r["id"] for r in con.execute("SELECT id FROM combatants"))
                            or "nobody; add one with wa api foe --add <enemy>"))
    was = int(foe["hp"])
    now = max(0, was - max(0, tissue_damage))
    state = "down" if now == 0 else foe["state"]
    effect = {"applied": bool(commit), "id": foe["id"], "name": foe["name"],
              "damage": max(0, tissue_damage), "hp_before": was, "hp_after": now,
              "hp_max": int(foe["hp_max"]), "state": state}
    if not commit:
        effect["note"] = "nothing was written; add --commit to spend this on them"
        return effect
    con.execute("UPDATE combatants SET hp=?, state=? WHERE id=?", (now, state, foe["id"]))
    con.commit()
    if state == "down":
        effect["note"] = f"{foe['name']} is down."
    else:
        effect["note"] = f"{foe['name']} is still up, at {now} of {foe['hp_max']}."
        if now * 2 <= int(foe["hp_max"]):
            row = one(con, "SELECT tactics FROM enemies WHERE id=?", (foe["enemy"],))
            if row:
                effect["at_half_strength"] = row["tactics"]
    effect["band"] = {k: _band_state(con)[k] for k in
                      ("standing", "enemies_lost", "leader_down", "morale_broken")}
    return effect


def _cause_block(wnd, damage_type, sub):
    """What the weapon delivered against what the wound row describes.

    The wound row is the anatomy; the weapon is the cause. Where the tables hold no row
    for this mechanism at this structure the injury is still right and the row's own
    `mechanism` is not what happened — saying so is cheaper than letting a game master
    narrate a bullet hole made by an aether-lance.
    """
    wanted = WEAPON_MECHANISM.get((damage_type or "").lower())
    delivers = wanted or (damage_type or "unknown")
    block = {"weapon_delivers": delivers, "wound_row_describes": wnd["mechanism"],
             "exact": bool(wanted) and wnd["mechanism"] in (wanted, "any")}
    if not block["exact"]:
        block["note"] = (
            f"No {delivers} wound is defined for the {sub['name'].lower()}. The anatomical "
            f"result stands; the cause does not. Narrate a {delivers} injury, and define the "
            f"row with wa api forge define --table wounds if it recurs.")
    return block


def _wound_for_structure(con, sub, damage_type):
    """The wound a structure yields, chosen by what struck it — the same selection
    `shoot` makes, so a club never produces a gunshot wound."""
    candidates = [h.strip() for h in (sub["wound_hint"] or "").split("/") if h.strip()]
    wanted = WEAPON_MECHANISM.get((damage_type or "").lower())
    if wanted and len(candidates) > 1:
        for candidate in candidates:
            row = one(con, "SELECT * FROM wounds WHERE id=?", (candidate,))
            if row and row["mechanism"] in (wanted, "any"):
                return row
    return one(con, "SELECT * FROM wounds WHERE id=?", (candidates[0],)) if candidates else None


def _attacker_profile(con, a):
    """Who is attacking, and how good they are. Read off the `enemies` table, or stated
    outright — never taken from the player's sheet, which is the whole point."""
    listing = ", ".join(r["id"] for r in con.execute("SELECT id FROM enemies ORDER BY id"))
    enemy = None
    if a.attacker:
        enemy = one(con, "SELECT * FROM enemies WHERE id=? OR id LIKE ? OR name LIKE ?",
                    (a.attacker, f"%{a.attacker}%", f"%{a.attacker}%"))
        if not enemy and a.attack_bonus is None:
            fail(f"no enemy type matching '{a.attacker}'",
                 f"list: {listing}. Or state this attacker's competence with --attack-bonus, "
                 "or add the type: wa api forge define --table enemies --data '{...}'")
    if enemy is None and a.attack_bonus is None:
        fail("an incoming attack needs an attacker whose competence the tables know",
             f"--attacker <one of: {listing}>, or --attack-bonus <n> to state it outright")
    if a.attack_bonus is not None:
        name = (enemy["name"] if enemy else a.attacker) or "the attacker"
        return enemy, a.attack_bonus, {"source": f"{name} attack (stated)",
                                       "value": a.attack_bonus,
                                       "guidance": "game master's stated competence for "
                                                   "this attacker, not a table value"}
    match = re.search(r"[-+]?\d+", enemy["attack"] or "")
    if not match:
        fail(f"{enemy['id']} has no readable attack bonus (attack={enemy['attack']!r})",
             "fix the row, or pass --attack-bonus to state it for this exchange")
    bonus = int(match.group())
    return enemy, bonus, {"source": f"{enemy['name']} attack {enemy['attack']}",
                          "value": bonus, "guidance": enemy["tactics"] or ""}


def _weapon_for_attacker(con, con_weapon, enemy):
    """The weapon in the attacker's hands. Stated, or read out of the enemy row's damage
    line, which names it — '2d6 slug-rifle'. Never guessed."""
    listing = ", ".join(r["id"] for r in con.execute("SELECT id FROM weapons ORDER BY id"))
    if con_weapon:
        w = one(con, "SELECT * FROM weapons WHERE id LIKE ? OR name LIKE ?",
                (f"%{con_weapon}%", f"%{con_weapon}%"))
        if not w:
            fail(f"no weapon matching '{con_weapon}'", "list: " + listing)
        return w, "stated with --weapon"
    if not enemy:
        fail("no weapon given and no enemy row to read one from",
             "pass --weapon <id>; list: " + listing)
    text = re.sub(r"[^a-z ]+", " ", re.sub(r"\d+d\d+", " ", (enemy["dmg"] or "").lower()))
    words = set(text.split())
    scored = []
    for w in con.execute("SELECT * FROM weapons"):
        tokens = set(re.split(r"[^a-z]+", (w["id"] + " " + w["name"]).lower())) - {""}
        score = len(tokens & words)
        if score:
            scored.append((score, dict(w)))
    best = max((s for s, _ in scored), default=0)
    top = [w for s, w in scored if s == best]
    if not top:
        fail(f"{enemy['id']}'s damage line {enemy['dmg']!r} names no weapon in the weapons table",
             "pass --weapon <id>, or define the weapon: "
             "wa api forge define --table weapons --data '{...}'. list: " + listing)
    if len(top) > 1:
        fail(f"{enemy['dmg']!r} matches more than one weapon",
             "pass --weapon <id>; candidates: " + ", ".join(w["id"] for w in top))
    return top[0], f"read from {enemy['id']}'s damage line {enemy['dmg']!r}"


ARMOUR_REGION_WORDS = {
    "skull": {"skull", "head"}, "face": {"face", "head"}, "throat": {"throat", "neck", "head"},
    "chest": {"torso", "chest", "shoulders"}, "abdomen": {"torso", "abdomen", "belly"},
    "pelvis": {"torso", "pelvis", "hips"}, "spine": {"torso", "back", "spine"},
    "upper_arm": {"arm", "arms", "shoulders"}, "hand": {"hand", "hands", "arm", "arms"},
    "thigh": {"thigh", "thighs", "leg", "legs"}, "knee": {"knee", "knees", "leg", "legs"},
    "shin": {"shin", "shins", "leg", "legs"}, "foot": {"foot", "feet", "leg", "legs"},
}


def _armour_covers(covers: str, parent: str) -> bool:
    text = (covers or "").lower()
    if "everything but the head" in text:
        return _broad_region(parent) != "head"
    if text.strip() == "everything":
        return True
    words = set(re.split(r"[^a-z]+", text)) - {""}
    return bool(words & ARMOUR_REGION_WORDS.get(parent, {parent}))


def _stated_armour(con, requested):
    """Validate `--defender-armour` before a die is rolled, so a typo is refused rather
    than surfacing only on the hits."""
    if requested is None:
        return None
    if requested.strip().lower() in ("none", "0", "-"):
        return "none"
    r = one(con, "SELECT * FROM armour WHERE id LIKE ? OR name LIKE ?",
            (f"%{requested}%", f"%{requested}%"))
    if not r:
        fail(f"no armour matching '{requested}'",
             "list: none, " + ", ".join(x["id"] for x in con.execute("SELECT id FROM armour")))
    return r["id"]


def _defender_armour(con, requested, sub, worn_from_inventory: bool):
    """What is between the round and the tissue. Stated, or the armour the defender is
    actually carrying where it covers the struck region, or the structure's typical value."""
    if requested is not None:
        if requested == "none":
            return 0, "stated: no armour"
        r = one(con, "SELECT * FROM armour WHERE id=?", (requested,))
        if not _armour_covers(r["covers"], sub["parent"]):
            return 0, f"{r['name']} covers {r['covers']}, not the {sub['name'].lower()}"
        return r["value"], f"stated: {r['name']} ({r['covers']})"
    if worn_from_inventory:
        best = None
        for item in con.execute("SELECT item FROM inventory"):
            r = one(con, "SELECT * FROM armour WHERE id=?", (item["item"],))
            if r and _armour_covers(r["covers"], sub["parent"]):
                if best is None or r["value"] > best["value"]:
                    best = r
        if best:
            return best["value"], f"worn: {best['name']} ({best['covers']})"
    return sub["armour_typical"], (
        f"typical for the {sub['name'].lower()} — nothing in the defender's kit covers it; "
        "pass --defender-armour none if they are in shirtsleeves")


def cmd_incoming(con, a):
    """An attack made *at* the player character, or between two NPCs.

    Everything about the attacker is stated or read from the enemies table. Everything
    about the defence is read from live state or stated. The player's wounds, sanity band
    and survival penalties never reach the attacker's roll — they are the reason the
    player is in trouble, not the reason the raider can shoot.
    """
    if a.distance is not None and a.distance < 0:
        fail("distance cannot be negative", "--distance is measured in metres")
    valid_aims = {r["aim"] for r in con.execute("SELECT DISTINCT aim FROM hit_distribution")}
    if a.aim not in valid_aims:
        fail(f"unknown aim distribution '{a.aim}'", "valid: " + ", ".join(sorted(valid_aims)))
    if a.attackers < 1 or a.defender_allies < 0:
        fail("combatant counts are wrong",
             "--attackers is at least 1; --defender-allies cannot be negative")

    enemy, _bonus, attack_part = _attacker_profile(con, a)
    wpn, weapon_source = _weapon_for_attacker(con, a.weapon, enemy)
    stated_armour = _stated_armour(con, a.defender_armour)
    target = a.target or "player"
    at_the_player = target.strip().lower() in ("player", "me", "the player", "pc")

    band_row = None
    if a.distance is not None:
        eff, mx = wpn["effective_m"], wpn["max_m"]
        key = ("point_blank" if a.distance <= 2 else "close" if a.distance <= eff / 4
               else "effective" if a.distance <= eff else "long" if a.distance <= eff * 2
               else "extreme" if a.distance <= mx else "beyond")
        band_row = one(con, "SELECT * FROM range_bands WHERE band=?", (key,))
        if band_row["modifier"] == -99:
            out({"ok": True, "attacker": enemy["name"] if enemy else (a.attacker or "the attacker"),
                 "weapon": wpn["name"], "range_band": key, "outcome": "out_of_range",
                 "distance_m": a.distance, "max_m": mx,
                 "note": "the round will not reach; narrate the shot falling short, not a miss"})

    applies = applies_class_for(wpn)
    parts = [attack_part, {"source": f"{wpn['name']} handling", "value": wpn["handling"]}]
    if band_row:
        parts.append({"source": f"range {band_row['band']} ({a.distance}m)",
                      "value": band_row["modifier"]})

    applied, _t, unknown, mismatched = _collect_mods(con, a.mods, a.adhoc, applies)
    parts.extend({"source": m["id"], "value": m["value"], "guidance": m["guidance"]}
                 for m in applied)
    categories = {m.get("category") for m in applied}

    inferred = []
    if a.situation:
        chosen, _all = _infer_modifiers(con, a.situation)
        have = {m["id"] for m in applied}
        exclusive = {c for c in categories if c in {"aim", "cover", "target", "posture"}}
        for m in chosen:
            if m["modifier"] in have or m["category"] in exclusive:
                continue
            inferred.append(m)
            categories.add(m["category"])
            parts.append({"source": f"{m['modifier']} (inferred)", "value": m["value"],
                          "guidance": f"matched '{m['matched_phrase']}'"})

    # ---- what the defender brings, which is the only place live player state belongs
    defence, defence_skipped = [], []

    def take_defence(modifier_id, why, category):
        if category in categories:
            defence_skipped.append({"modifier": modifier_id, "reason":
                                    f"a {category} modifier was already given for this attack"})
            return
        row = one(con, "SELECT * FROM modifiers WHERE id=?", (modifier_id,))
        if not row:
            return
        categories.add(category)
        entry = {"source": row["id"], "value": row["value"], "guidance": why}
        defence.append(entry)
        parts.append(entry)

    cover_source = None
    if a.defender_cover is not None:
        want = a.defender_cover.strip().lower()
        if want in ("none", "-", "open"):
            cover_source = "stated: in the open"
        else:
            ct = one(con, "SELECT * FROM cover_types WHERE id LIKE ? OR name LIKE ?",
                     (f"%{a.defender_cover}%", f"%{a.defender_cover}%"))
            if not ct:
                fail(f"no cover type matching '{a.defender_cover}'",
                     "list: " + ", ".join(sorted(r["id"] for r in
                                                 con.execute("SELECT id FROM cover_types"))))
            if "cover" in categories:
                defence_skipped.append({"modifier": ct["id"],
                                        "reason": "a cover modifier was already given"})
            else:
                categories.add("cover")
                entry = {"source": f"{ct['name']} (defender's cover)",
                         "value": ct["modifier"], "guidance": ct["note"]}
                defence.append(entry); parts.append(entry)
                cover_source = f"stated: {ct['id']}"
    elif at_the_player:
        st = one(con, "SELECT * FROM cover_state WHERE who='player'")
        if st:
            ct = one(con, "SELECT * FROM cover_types WHERE id=?", (st["cover"],))
            if ct and "cover" not in categories:
                categories.add("cover")
                entry = {"source": f"{ct['name']} (cover held, integrity {st['integrity']})",
                         "value": ct["modifier"], "guidance": ct["note"]}
                defence.append(entry); parts.append(entry)
                cover_source = f"live cover_state: {ct['id']}"
        else:
            cover_source = "live cover_state: none, the defender is in the open"

    if a.target_unaware:
        take_defence("target_unaware", "the defender has not seen the attacker", "target")
    elif at_the_player:
        hurt = con.execute("SELECT COUNT(*) FROM active_wounds WHERE treated=0").fetchone()[0]
        if hurt:
            take_defence("target_wounded", f"{hurt} untreated wound(s) on the defender", "target")

    if a.attackers > 1 or a.defender_allies:
        _e, _al, gmods, gnotes, gtotal = _group_defence(con, a.attackers, a.defender_allies)
        if gtotal:
            parts.append({"source": f"group: {a.attackers} on the defender, "
                                    f"{a.defender_allies} helping them",
                          "value": -gtotal,
                          "guidance": "the defence modifier from `group`, read the other way: "
                                      "what costs the defender gains the attacker"})
            defence.append({"source": "group arithmetic", "value": -gtotal,
                            "components": gmods, "notes": gnotes})
    if a.focus_fire:
        rule = one(con, "SELECT * FROM group_rules WHERE id='focus_fire'")
        # the bonus is stated in the rule's own effect text; read it rather than repeat it
        match = re.search(r"\+(\d+)", (rule or {}).get("effect", "") if rule else "")
        if not match:
            fail("group_rules has no readable focus-fire bonus",
                 "fix the focus_fire row's effect text, or drop --focus-fire and use --mods")
        parts.append({"source": f"focus fire ({rule['situation'].lower()})",
                      "value": int(match.group(1)), "guidance": rule["note"]})

    if "spread forgives" in (wpn["notes"] or ""):
        neg = sum(p["value"] for p in parts if p["value"] < 0)
        offset = min(2, abs(neg))
        if offset:
            parts.append({"source": "spread pattern forgives aim", "value": offset})

    sub = None
    if a.zone:
        sub = one(con, "SELECT * FROM sub_locations WHERE id LIKE ? OR name LIKE ?",
                  (f"%{a.zone}%", f"%{a.zone}%"))
        if not sub:
            fail(f"no sub-location matching '{a.zone}'",
                 "list: " + ", ".join(r["id"] for r in con.execute("SELECT id FROM sub_locations")))
        parts.append({"source": f"called shot: {sub['name']}", "value": sub["size_mod"]})

    total_mod = sum(p["value"] for p in parts)

    # Settle what the damage expression needs before rolling, not after. Checked further
    # down, a `+STR` weapon with no stated strength passed silently whenever the attack
    # missed, so the game master only found the gap on the shot that landed.
    strength_mod = a.attacker_strength if a.attacker_strength is not None else 0
    strength_source = "stated with --attacker-strength" if a.attacker_strength is not None else None
    damage_expr, damage_source = wpn["damage"], f"{wpn['name']} damage"
    if enemy and not a.weapon and re.search(r"\d+d\d+", enemy["dmg"] or ""):
        damage_expr = enemy["dmg"]
        damage_source = f"{enemy['name']}'s own damage line"
    if re.search(r"\+\s*STR\b", damage_expr or "", re.IGNORECASE) and strength_source is None:
        fail(f"{damage_expr!r} needs the attacker's strength modifier",
             "pass --attacker-strength <n>, or name an enemy whose damage line states a number")
    die = random.randint(1, 20)
    total = die + total_mod
    dc = a.dc if a.dc is not None else 9
    hit = die == 20 or (die != 1 and total >= dc)

    res = {"ok": True, "committed": False, "persists": False,
           "attacker": {"id": enemy["id"] if enemy else None,
                        "name": enemy["name"] if enemy else (a.attacker or "the attacker"),
                        "hp": enemy["hp"] if enemy else None,
                        "armour": enemy["armour"] if enemy else None,
                        "morale": enemy["morale"] if enemy else None,
                        "tactics": enemy["tactics"] if enemy else None,
                        "faction": enemy["faction"] if enemy else None},
           "target": target,
           "resolved_from": ("the attacker's stated capability and the defender's position. "
                             "The player's sanity band, wounds and survival penalties are "
                             "deliberately absent: they are not the attacker's problem."),
           "weapon": {"id": wpn["id"], "name": wpn["name"], "damage": wpn["damage"],
                      "damage_type": wpn["damage_type"], "cycle_seconds": wpn["cycle_seconds"],
                      "reload_seconds": wpn["reload_seconds"], "capacity": wpn["capacity"],
                      "armour_pierce": wpn["armour_pierce"], "source": weapon_source},
           "range_band": band_row["band"] if band_row else None,
           "die": die, "modifier_total": total_mod, "total": total, "dc": dc,
           "breakdown": parts, "defence": defence,
           "inferred_from_situation": inferred,
           "outcome": ("critical" if die == 20 else "fumble" if die == 1
                       else "hit" if hit else "miss"),
           "timing": {"cycle_seconds": wpn["cycle_seconds"],
                      "reload_seconds": wpn["reload_seconds"],
                      "note": f"they can fire again after {wpn['cycle_seconds']}s"}}
    if cover_source:
        res["defender_cover"] = cover_source
    if defence_skipped:
        res["defence_not_applied"] = defence_skipped
    if unknown:
        res["unknown_modifiers"] = unknown
        res["hint"] = "see: wa api modifiers"
    if mismatched:
        res["mismatched_modifiers"] = mismatched
    if enemy:
        res["morale"] = {"value": enemy["morale"],
                         "band": _level(con, "morale", enemy["morale"]),
                         "checks_when": "a third of their number lost, or the leader down"}

    if not hit:
        res["first_person"] = {
            "perspective": "first_person", "tense": "present",
            "text": ("The shot goes somewhere that is not me. I hear where it lands before "
                     "I understand that I am not hit."),
            "constraints": "A miss causes no wound; do not invent contact or injury."}
        out(res)

    # ---- the engine decides what was struck, and therefore how bad it is
    if sub is None:
        roll = random.randint(1, 100)
        d = one(con, "SELECT sub_location FROM hit_distribution WHERE aim=? AND ? BETWEEN lo AND hi",
                (a.aim, roll)) or \
            one(con, "SELECT sub_location FROM hit_distribution WHERE aim='unaimed' AND ? BETWEEN lo AND hi",
                (roll,))
        sub = one(con, "SELECT * FROM sub_locations WHERE id=?", (d["sub_location"],))
        res["location_roll"] = {"aim": a.aim, "d100": roll}
    res["hit_location"] = {"id": sub["id"], "name": sub["name"], "parent": sub["parent"],
                           "structures": sub["structures"],
                           "armour_typical": sub["armour_typical"], "effect": sub["effect"]}

    damage_roll = roll_damage(damage_expr, strength_modifier=strength_mod)
    armour_value, armour_source = _defender_armour(con, stated_armour, sub, at_the_player)
    trauma = resolve_trauma(damage_type=wpn["damage_type"], parent=sub["parent"],
                            raw_damage=damage_roll["raw"], armour=armour_value,
                            armour_pierce=wpn["armour_pierce"], critical=die == 20)
    res["damage_roll"] = dict(damage_roll, source=damage_source)
    if strength_source:
        res["damage_roll"]["strength_modifier"] = {"value": strength_mod, "source": strength_source}
    res["defender_armour"] = {"value": armour_value, "source": armour_source}
    res["trauma"] = trauma
    dt = one(con, "SELECT * FROM damage_types WHERE id=?", (wpn["damage_type"],))
    if dt:
        res["damage_effect"] = {"type": dt["name"], "against_soft": dt["against_soft"],
                                "against_armour": dt["against_armour"],
                                "wound_bias": dt["wound_bias"],
                                "net_armour": max(0, armour_value - wpn["armour_pierce"])}

    tx = _violence_texture(con, wpn["damage_type"], sub["parent"])
    if tx:
        res["texture"] = {k: tx[k] for k in ("the_moment", "the_sound", "their_body",
                                             "your_body", "seconds_after")}
        # The texture table is prose written from the shooter's chair — 'a sound out of
        # him', 'I feel the impact return through the grip'. Coming the other way the
        # columns change owner, and handing them over unlabelled would put the attacker's
        # hands in the player's mouth. Say whose body each one is, and build the player's
        # own line from material that has no viewpoint in it: what the struck structure
        # does, and what the wound does immediately.
        res["texture_perspective"] = {
            "the_moment": f"the attacker watching {target} — re-voice it, do not quote it",
            "the_sound": "shared, but the defender hears it from inside the noise",
            "their_body": f"the defender's body — this is {target}, and this is the column "
                          "to mine for what the player feels",
            "your_body": "the attacker's body; the player cannot see it and must not narrate it",
            "seconds_after": "the scene after, from outside it"}
    wnd = _wound_for_structure(con, sub, wpn["damage_type"])
    # What the player's own line is built from: the wound's immediate effect, which is
    # sensation rather than prognosis. The structure's `effect` and the wound's `untreated`
    # are prognosis — they belong in `medical_reality`, where the game master reads them,
    # not in the mouth of someone who has just been shot and does not know yet.
    if not trauma["penetrated"]:
        voice = ["The armour takes it. The impact still arrives, through the plate, into me.",
                 trauma["function"]]
    else:
        voice = [wnd["immediate"] if wnd else sub["effect"]]
        if trauma["dismemberment"]:
            voice.append(trauma["function"])
    sentences = []
    for fragment in voice:
        fragment = (fragment or "").strip()
        if not fragment:
            continue
        sentences.append(fragment if fragment[-1] in ".!?" else fragment + ".")
    res["first_person"] = {
        "perspective": "first_person", "tense": "present",
        "text": " ".join(sentences),
        "constraints": ("The player character is the one hit. The resolved location, "
                        "penetration, function and wound are immutable. Write the sound and "
                        "the body, not a diagnosis: they do not know which vessel it is. "
                        "Do not add a second wound or revise the mechanical result. The "
                        "`texture` block is the shooter's prose — read it for the physical "
                        "facts, then say them in the voice of the body they happened to.")}
    res["narrate"] = ("First person, present tense, from inside the body that was hit. "
                      "Sensation before understanding. Do not name the wound row.")

    if wnd:
        res["wound"] = dict(wnd)
        res["cause"] = _cause_block(wnd, wpn["damage_type"], sub)
        res["medical_reality"] = {
            "immediate": wnd["immediate"], "functional_effect": trauma["function"],
            "bleeding_per_round": wnd["blood_rate"] if trauma["penetrated"] else 0,
            "ongoing": wnd["ongoing"] if trauma["penetrated"] else "observe for blunt trauma",
            "treatment": wnd["treatment"] if trauma["penetrated"] else "inspect armour and underlying tissue",
            "untreated": wnd["untreated"] if trauma["penetrated"] else
                         "bruising or occult injury remains possible"}
        res["aftermath"] = {
            "seconds": rows(con, "SELECT subject,detail,sanity_note FROM aftermath WHERE window='seconds'"),
            "minutes": rows(con, "SELECT subject,detail,sanity_note FROM aftermath WHERE window='minutes'"),
            "continuity": ("Dismemberment, destroyed function, treatment, witnesses, and blood debt "
                           "remain true after initiative ends.")}
        mech = WEAPON_MECHANISM.get((wpn["damage_type"] or "").lower(), "any")
        if trauma["penetrated"] and at_the_player:
            res["apply_with"] = (f"wa api wound --location {sub['parent']} --mechanism {mech} "
                                 f"--wound {wnd['id']} --commit")
            res["apply_note"] = ("Nothing here is persisted. Run the line above to put this "
                                 "wound on the player through the ordinary wound path, which "
                                 "costs hit points, adds bleed, and can kill.")
        elif trauma["penetrated"]:
            res["apply_note"] = (f"{target} is not the player character, so there is no sheet to "
                                 "write this to. Track the NPC's condition in narration or with "
                                 "`wa api fact`.")
        else:
            res["apply_note"] = ("Nothing penetrated. There is no wound to commit; narrate the "
                                 "impact and the armour.")
    out(res)


# Commands the character themself performs: dice come off their sheet, or their
# body moves through time and place. A corpse does none of it. `act` and `wound`
# are gated only when committing, because their previews are legitimate lookups
# for an NPC. Everything else — state, roster, origins, create, treat, elapse,
# and every world or lore query — stays reachable, so the death can be narrated,
# a crewmate can still try, and a successor can be rolled.
REQUIRES_A_LIVING_CHARACTER = {
    "roll", "skill", "attack", "resolve", "shoot", "turn",
    "sleep", "travel", "discover", "cover",
}
# `work` stays open as a catalogue and refuses only the shift itself: a corpse does not
# clock on, but a game master may still read what the yards pay
REQUIRES_A_LIVING_CHARACTER_TO_COMMIT = {"act", "wound", "state", "work"}


def refuse_if_dead(con, a):
    """Permadeath is real. The engine refuses rather than quietly resolving a corpse's action."""
    cmd = a.cmd
    if cmd in REQUIRES_A_LIVING_CHARACTER_TO_COMMIT and not getattr(a, "commit", False):
        return
    if cmd not in REQUIRES_A_LIVING_CHARACTER and cmd not in REQUIRES_A_LIVING_CHARACTER_TO_COMMIT:
        return
    if int(save_get(con, "hp", 1) or 0) > 0:
        return
    who = save_get(con, "character", "the character")
    fail(f"{who} is at zero hit points and cannot act",
         "permadeath applies: `wa api state` to confirm, `wa api roster` for who has played, "
         "then `wa api origins` and `wa api create --origin <id> --successor --commit "
         "--fate ... --epitaph ...` to continue the campaign")


COMMANDS = {
    "state": cmd_state, "roll": cmd_roll, "skill": cmd_skill, "attack": cmd_attack,
    "act": cmd_act, "wound": cmd_wound, "treat": cmd_treat, "clock": cmd_clock, "turn": cmd_turn,
    "progression": cmd_progression,
    "lookup": cmd_lookup, "schema": cmd_schema,
    "modifiers": cmd_modifiers, "resolve": cmd_resolve, "shoot": cmd_shoot,
    "incoming": cmd_incoming,
    "weapons": cmd_weapons, "anatomy": cmd_anatomy,
    "situation": cmd_situation, "promote": cmd_promote,
    "vitals": cmd_vitals, "consume": cmd_consume, "sleep": cmd_sleep, "elapse": cmd_elapse,
    "group": cmd_group, "foe": cmd_foe, "flight": cmd_flight, "rig": cmd_rig,
    "party": cmd_party,
    "city": cmd_city, "map": cmd_map, "cover": cmd_cover, "travel": cmd_travel,
    "society": cmd_society, "property": cmd_property,
    "discover": cmd_discover,
    "origins": cmd_origins, "create": cmd_create, "roster": cmd_roster,
    "person": cmd_person, "ripple": cmd_ripple,
    "types": cmd_types, "fauna": cmd_fauna, "trade": cmd_trade,
    "salvage": cmd_salvage, "work": cmd_work,
    "texture": cmd_texture, "aftermath": cmd_aftermath, "pov": cmd_pov,
    "brief": cmd_brief, "voice": cmd_voice, "style": cmd_style,
    "fact": cmd_fact, "scene": cmd_scene, "threads": cmd_threads,
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # "--adhoc -2:reason" looks like an option to argparse; rewrite it to "--adhoc=-2:reason"
    normalised = []
    i = 0
    while i < len(argv):
        if argv[i] == "--adhoc" and i + 1 < len(argv):
            normalised.append(f"--adhoc={argv[i + 1]}")
            i += 2
            continue
        normalised.append(argv[i])
        i += 1
    argv = normalised

    if argv and argv[0] == "forge":
        from wandering_age import forge
        return forge.main(argv[1:])

    p = JSONArgumentParser(prog="wandering_age.api", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    stp = sub.add_parser("state")
    stp.add_argument("--location", help="record where the character now is; needs --commit")
    stp.add_argument("--commit", action="store_true")
    sub.add_parser("schema")
    r = sub.add_parser("roll"); r.add_argument("--attr", required=True); r.add_argument("--dc", type=int)
    s = sub.add_parser("skill"); s.add_argument("--skill", required=True); s.add_argument("--dc", type=int)
    k = sub.add_parser("attack"); k.add_argument("--zone", required=True); k.add_argument("--skill", default="gunplay")
    c = sub.add_parser("act"); c.add_argument("--act", required=True)
    c.add_argument("--victim", default=""); c.add_argument("--commit", action="store_true")
    w = sub.add_parser("wound"); w.add_argument("--location", required=True)
    w.add_argument("--mechanism", default="any"); w.add_argument("--commit", action="store_true")
    w.add_argument("--wound", help="the exact wound row `incoming` or `shoot` already resolved, "
                                   "so severity is not rolled a second time")
    trt = sub.add_parser("treat"); trt.add_argument("--id", type=int)
    trt.add_argument("--condition", help="treat an active condition instead of a wound")
    trt.add_argument("--note"); trt.add_argument("--commit", action="store_true")
    cl = sub.add_parser("clock"); cl.add_argument("actions", nargs="+")
    t = sub.add_parser("turn"); t.add_argument("--action", required=True)
    t.add_argument("--skill"); t.add_argument("--dc", type=int)
    t.add_argument("--support", default="", help="comma-separated related skills bearing on the action")
    t.add_argument("--situation", help="describe the scene; modifiers are inferred, as in resolve")
    t.add_argument("--mods", default="", help="comma-separated modifier ids from `wa api modifiers`")
    t.add_argument("--adhoc", action="append",
                   help="game master ruling the library does not cover: '-2:reason'")
    t.add_argument("--context", default="", help="comma-separated active context keys")
    t.add_argument("--attribute", help="attribute proposed when an unknown skill needs forging")
    t.add_argument("--learn", action="store_true",
                   help="with --commit, atomically adopt an unknown skill and use it this turn")
    t.add_argument("--limit", choices=("none", "ability", "knowledge", "physics"), default="none",
                   help="hard ceiling governing the result; the action is still attempted")
    t.add_argument("--risk", choices=("routine", "dangerous", "severe", "lethal"),
                   default="dangerous", help="stakes used to scale consequences on failure")
    t.add_argument("--consequence", choices=("time", "position", "equipment", "social", "bodily"),
                   default="position", help="what the world puts at risk if the action fails")
    t.add_argument("--advance-days", type=int, default=0); t.add_argument("--bleed", action="store_true")
    t.add_argument("--commit", action="store_true")
    pg = sub.add_parser("progression"); pg.add_argument("--limit", type=int, default=20)
    lu = sub.add_parser("lookup"); lu.add_argument("query")
    lu.add_argument("--limit", type=int,
                    help="rows per section; overrides the per-section default for a wider "
                         "or tighter search")

    m = sub.add_parser("modifiers"); m.add_argument("--category"); m.add_argument("--applies")
    rs = sub.add_parser("resolve")
    rs.add_argument("--skill", required=True); rs.add_argument("--dc", type=int)
    rs.add_argument("--mods", default=""); rs.add_argument("--adhoc", action="append")
    rs.add_argument("--seconds", type=float)
    rs.add_argument("--situation", help="describe the scene; modifiers are inferred")
    rs.add_argument("--support", default="", help="comma-separated related skills bearing on the action")
    rs.add_argument("--context", help="comma-separated context keys, e.g. exertion_round_3")
    rs.add_argument("--action", help="what the character is doing, recorded in action_history")
    rs.add_argument("--commit", action="store_true",
                    help="train the skill and record the attempt in action_history")
    sh = sub.add_parser("shoot")
    sh.add_argument("--weapon", required=True); sh.add_argument("--distance", type=int)
    sh.add_argument("--zone"); sh.add_argument("--aim", default="unaimed")
    sh.add_argument("--mods", default=""); sh.add_argument("--adhoc", action="append")
    sh.add_argument("--dc", type=int); sh.add_argument("--commit", action="store_true")
    sh.add_argument("--situation", help="describe the scene; modifiers are inferred")
    sh.add_argument("--support", default="", help="comma-separated related skills bearing on the shot")
    sh.add_argument("--context", help="comma-separated context keys")
    sh.add_argument("--at", help="a combatant from `wa api foe`; --commit spends the damage on them")
    inc = sub.add_parser("incoming", help="an attack made at the player, or between NPCs")
    inc.add_argument("--attacker", help="enemy id or name; supplies the attack bonus")
    inc.add_argument("--attack-bonus", type=int,
                     help="state the attacker's competence when no enemy row fits")
    inc.add_argument("--attacker-strength", type=int,
                     help="only needed when the damage expression carries +STR")
    inc.add_argument("--weapon", help="defaults to the weapon the enemy's damage line names")
    inc.add_argument("--target", default="player", help="'player', or an NPC's name")
    inc.add_argument("--distance", type=float)
    inc.add_argument("--aim", default="centre_mass")
    inc.add_argument("--zone", help="called shot at a named structure")
    inc.add_argument("--dc", type=int)
    inc.add_argument("--mods", default="")
    inc.add_argument("--adhoc", action="append", default=[])
    inc.add_argument("--situation", help="describe the scene; modifiers are inferred")
    inc.add_argument("--defender-cover", help="cover type id, or 'none'; defaults to the "
                                              "player's live cover_state")
    inc.add_argument("--defender-armour", help="armour id, or 'none'; defaults to what the "
                                               "player is carrying")
    inc.add_argument("--target-unaware", action="store_true")
    inc.add_argument("--attackers", type=int, default=1,
                     help="how many are on the defender, for the group defence modifier")
    inc.add_argument("--defender-allies", type=int, default=0)
    inc.add_argument("--focus-fire", action="store_true",
                     help="second or later attacker on the same target this round")
    wp = sub.add_parser("weapons"); wp.add_argument("--weapon")
    an = sub.add_parser("anatomy"); an.add_argument("--parent")
    si = sub.add_parser("situation"); si.add_argument("text"); si.add_argument("--skill")
    si.add_argument("--context")
    si.add_argument("--incoming", action="store_true",
                    help="read the scene as an attack on the player: the player's own "
                         "sanity band, wounds and survival penalties are excluded")
    pr = sub.add_parser("promote"); pr.add_argument("--threshold", type=int, default=2)
    br = sub.add_parser("brief"); br.add_argument("--place"); br.add_argument("--npc")
    br.add_argument("--about")
    br.add_argument("--budget", type=int,
                    help="maximum size of the brief in TOKENS (default 1800). Note "
                         "`wa context --budget` counts characters instead.")
    sub.add_parser("origins")
    cr = sub.add_parser("create"); cr.add_argument("--origin"); cr.add_argument("--name")
    cr.add_argument("--successor", action="store_true"); cr.add_argument("--commit", action="store_true")
    cr.add_argument("--fate"); cr.add_argument("--epitaph")
    sub.add_parser("roster")
    pe = sub.add_parser("person"); pe.add_argument("--culture")
    rp = sub.add_parser("ripple"); rp.add_argument("--event"); rp.add_argument("--subject")
    rp.add_argument("--commit", action="store_true")
    ty = sub.add_parser("types"); ty.add_argument("--domain")
    fn = sub.add_parser("fauna"); fn.add_argument("--name")
    tr = sub.add_parser("trade"); tr.add_argument("--good")
    sv = sub.add_parser("salvage"); sv.add_argument("--source")
    wk = sub.add_parser("work"); wk.add_argument("--kind")
    wk.add_argument("--take", help="work this shift: its check, its hours, and its pay")
    wk.add_argument("--mods", default=""); wk.add_argument("--adhoc", action="append")
    wk.add_argument("--situation", help="describe the shift; modifiers are inferred")
    wk.add_argument("--commit", action="store_true")
    tx = sub.add_parser("texture"); tx.add_argument("--type"); tx.add_argument("--region")
    tx.add_argument("--phase")
    af = sub.add_parser("aftermath"); af.add_argument("--window")
    sub.add_parser("pov")
    vo = sub.add_parser("voice"); vo.add_argument("--npc"); vo.add_argument("--culture")
    st = sub.add_parser("style"); st.add_argument("--element")
    fa = sub.add_parser("fact"); fa.add_argument("--subject", required=True)
    fa.add_argument("--fact", required=True); fa.add_argument("--scope", default="world")
    fa.add_argument("--source"); fa.add_argument("--check")
    sc = sub.add_parser("scene"); sc.add_argument("--summary", required=True)
    sc.add_argument("--place"); sc.add_argument("--participants"); sc.add_argument("--unresolved")
    sc.add_argument("--thread"); sc.add_argument("--next-beat", dest="next_beat")
    sc.add_argument("--new-thread", dest="new_thread", action="store_true")
    sc.add_argument("--thread-title", dest="thread_title")
    sub.add_parser("threads")
    sub.add_parser("vitals")
    cs = sub.add_parser("consume")
    cs.add_argument("--water", action="store_true"); cs.add_argument("--food", action="store_true")
    cs.add_argument("--source", help="where it came from, when none is carried")
    cs.add_argument("--commit", action="store_true")
    sl = sub.add_parser("sleep"); sl.add_argument("--hours", type=float, default=8)
    sl.add_argument("--rough", action="store_true"); sl.add_argument("--commit", action="store_true")
    el = sub.add_parser("elapse"); el.add_argument("--hours", type=float, default=1)
    el.add_argument("--commit", action="store_true")
    gr = sub.add_parser("group"); gr.add_argument("--enemies", type=int, default=1)
    gr.add_argument("--allies", type=int, default=0); gr.add_argument("--morale", type=int)
    fo = sub.add_parser("foe")
    fo.add_argument("--add", help="an enemies-table id: puts this many of them in the fight")
    fo.add_argument("--count", type=int, help="how many of them (default 1)")
    fo.add_argument("--name", help="what the fiction calls them")
    fo.add_argument("--side", choices=("enemy", "ally"), help="default enemy")
    fo.add_argument("--leader", action="store_true", help="the first one added leads the band")
    fo.add_argument("--note")
    fo.add_argument("--damage", type=int, help="hit points that got through, after armour")
    fo.add_argument("--to", help="which combatant the damage lands on")
    fo.add_argument("--flee", help="this combatant leaves the fight")
    fo.add_argument("--clear", action="store_true", help="the fight is over")
    fl = sub.add_parser("flight"); fl.add_argument("--maneuver"); fl.add_argument("--speed", type=int)
    fl.add_argument("--fall", type=int)
    rg = sub.add_parser("rig"); rg.add_argument("--acquire"); rg.add_argument("--name")
    rg.add_argument("--fuel", type=float)
    rg.add_argument("--commit", action="store_true")
    pa = sub.add_parser("party"); pa.add_argument("--add"); pa.add_argument("--role")
    pa.add_argument("--hp", type=int); pa.add_argument("--morale", type=int)
    pa.add_argument("--loyalty", type=int); pa.add_argument("--skills"); pa.add_argument("--wants")
    ci = sub.add_parser("city"); ci.add_argument("city", nargs="?")
    mp = sub.add_parser("map"); mp.add_argument("--place")
    so = sub.add_parser("society"); so.add_argument("--place")
    so.add_argument("--limit", type=int,
                    help="rows shown per section (default 25). Anything beyond it is reported "
                         "under omitted_for_size rather than dropped silently.")
    po = sub.add_parser("property"); po.add_argument("--id"); po.add_argument("--transfer")
    po.add_argument("--owner-type", choices=("person", "household", "group", "faction"))
    po.add_argument("--why"); po.add_argument("--commit", action="store_true")
    cv = sub.add_parser("cover"); cv.add_argument("--take"); cv.add_argument("--leave", action="store_true")
    cv.add_argument("--hit", type=int); cv.add_argument("--note")
    tv = sub.add_parser("travel"); tv.add_argument("--region"); tv.add_argument("--chart", action="store_true")
    tv.add_argument("--origin"); tv.add_argument("--destination")
    tv.add_argument("--uncharted", action="store_true"); tv.add_argument("--commit", action="store_true")
    ds = sub.add_parser("discover"); ds.add_argument("--place"); ds.add_argument("--how")
    ds.add_argument("--note"); ds.add_argument("--commit", action="store_true")
    ds.add_argument("--update", action="store_true",
                    help="deliberately revise a discovery that is already on the record")
    a = p.parse_args(argv)

    try:
        con = connect()
    except SystemExit as ex:
        fail(str(ex), "run: python3 db/build.py --from-dump")
    try:
        refuse_if_dead(con, a)
        COMMANDS[a.cmd](con, a)
    except SystemExit:
        raise
    except Exception as ex:
        con.rollback()
        fail(f"{type(ex).__name__}: {ex}", "the operation was rolled back; verify the database with 'python3 wa audit'")
    finally:
        con.close()


if __name__ == "__main__":
    main()
