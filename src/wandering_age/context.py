#!/usr/bin/env python3
"""
Generate a compact briefing pack for a language model's context window.

The full encyclopedia is 125,000 characters and will not fit alongside a conversation.
This produces a dense primer with everything a game master needs to run a session
correctly, and a JSON sidecar for programmatic use.

  python3 -m wandering_age.context            -> docs/CONTEXT_PACK.md and .json
  python3 -m wandering_age.context --budget 20000
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import connect, DOCS_DIR  # noqa: E402


def build(budget: int = 24000):
    con = connect(readonly=True)
    q = con.execute
    L = []
    w = L.append

    w("# The Wandering Age — Game Master Context Pack")
    w("")
    w("Generated from the database. Everything here is canon. Where this pack is silent,")
    w("query the engine rather than inventing.")
    w("")

    # --- premise
    w("## Premise")
    w("")
    w("2677. Three centuries ago the Sundering poisoned the ground and drowned the coasts.")
    w("Survivors mounted their cities on treads, legs, wheels, drills and wings, and have")
    w("been moving ever since — chasing aetherite veins, fleeing storms, and eating each")
    w("other for fuel and parts. There is no magic. Aetherite is a metastable lanthanide-")
    w("hydride lattice storing about 40 MJ/kg, released by acoustic destabilisation. It")
    w("cannot be synthesised, the reserve is finite, and that single fact drives the politics.")
    w("")

    # --- current state
    st = {r["key"]: r["value"] for r in q("SELECT * FROM save")}
    ident = {r["key"]: r["value"] for r in q("SELECT * FROM identity")}
    sb = q("SELECT name,effects FROM bands WHERE kind='sanity' AND ? BETWEEN lo AND hi",
           (int(st.get("sanity", 50)),)).fetchone()
    mb = q("SELECT name,effects FROM bands WHERE kind='morality' AND ? BETWEEN lo AND hi",
           (int(st.get("morality", 50)),)).fetchone()
    w("## Current campaign state")
    w("")
    w(f"**{st.get('character')}** — day {st.get('day')}")
    w("")
    w(f"- HP {st.get('hp')}/{st.get('hp_max')} · Sanity {st.get('sanity')} "
      f"[{sb['name']}] · Morality {st.get('morality')} [{mb['name']}] · {st.get('omega')} Omega")
    w(f"- Sanity effect: {sb['effects']}")
    w(f"- Identity: {ident.get('culture')} culture, {ident.get('bloodline')} bloodline, "
      f"{ident.get('upbringing')} upbringing, formative event: {ident.get('formative')}")
    w(f"- Location: {st.get('location')}")
    inv = ", ".join(f"{r['item']} ({r['qty']})" for r in q("SELECT * FROM inventory"))
    w(f"- Carrying: {inv}")
    thr = "; ".join(f"{r['threat']} [{r['urgency']}]" for r in q("SELECT * FROM threats"))
    w(f"- Threats: {thr}")
    for r in q("SELECT id,clock_days,elapsed FROM hooks WHERE resolved=0 AND clock_days IS NOT NULL"):
        w(f"- Clock: {r['id']} — {r['clock_days'] - r['elapsed']} days remaining")
    w("")

    # --- resolution
    w("## Resolution")
    w("")
    w("`d20 + attribute modifier (+ skill rank)` vs DC. Modifier = `(score - 10) // 2`.")
    w("DCs: trivial 5, easy 8, standard 11, hard 14, very hard 17, heroic 20.")
    w("Natural 20 is a critical with a bonus detail; natural 1 is a fumble with a complication.")
    w("Chases use vehicle speed class difference, not agility. Combat runs in seconds.")
    w("")

    w("### Attributes and skills")
    w("")
    attrs = ", ".join(f"{r['attr']} {r['score']} ({(r['score']-10)//2:+d})"
                      for r in q("SELECT * FROM attributes"))
    w(attrs)
    w("")
    for r in q("SELECT s.id,s.attr,COALESCE(k.rank,0) rank,s.example_dcs FROM skills s "
               "LEFT JOIN skill_ranks k ON k.skill=s.id ORDER BY s.id"):
        w(f"- **{r['id']}** ({r['attr']}, rank {r['rank']}) — {r['example_dcs']}")
    w("")

    # --- bands
    w("## Sanity and morality bands")
    w("")
    w("| Range | Band | Effect |")
    w("|---|---|---|")
    for r in q("SELECT * FROM bands ORDER BY kind, lo DESC"):
        w(f"| {r['kind']} {r['lo']}–{r['hi']} | {r['name']} | {r['effects']} |")
    w("")

    # --- conscience
    w("## Conscience is relative")
    w("")
    w("An act's cost = base weight × culture × bloodline × upbringing × formative history ×")
    w("habituation, and ×1.6 if it is the first act of violence. Sanity moves by ~55% of the")
    w("resolved weight. **Always call `wa api act` rather than judging this yourself.**")
    w("")
    w("| Act | Base |")
    w("|---|---|")
    for r in q("SELECT id,base_weight,name FROM acts ORDER BY base_weight DESC"):
        w(f"| {r['id']} — {r['name']} | {r['base_weight']:+d} |")
    w("")
    w("### The player character's teachings")
    w("")
    for stype in ("culture", "bloodline", "upbringing", "formative"):
        sid = ident.get(stype)
        if not sid:
            continue
        for r in q("SELECT act,multiplier,note FROM conscience_weights "
                   "WHERE source_type=? AND source_id=?", (stype, sid)):
            w(f"- **{r['act']}** ×{r['multiplier']} ({stype}: {sid}) — {r['note']}")
    w("")

    # --- world
    w("## Factions")
    w("")
    for r in q("SELECT * FROM factions"):
        rel = q("SELECT b,rel FROM faction_rel WHERE a=?", (r["id"],)).fetchall()
        allies = ", ".join(x["b"] for x in rel if x["rel"] == "ally") or "none"
        foes = ", ".join(x["b"] for x in rel if x["rel"] == "enemy") or "none"
        rep = r["player_rep"]
        w(f"- **{r['name']}** ({r['id']}, standing {rep:+d}) — \"{r['creed']}\" "
          f"Holds {r['holds']}. Allies: {allies}. Enemies: {foes}.")
    w("")

    w("## Physical constraints")
    w("")
    for r in q("SELECT * FROM physics"):
        w(f"- **{r['topic']}.** {r['statement']} → {r['consequence']}")
    w("")

    w("## Key materials")
    w("")
    for r in q("SELECT * FROM materials LIMIT 6"):
        w(f"- **{r['name']}** — {r['properties']} Limits: {r['limits']}")
    w("")

    w("## Trauma quick reference")
    w("")
    w("| Wound | Severity | Bleed/round | Treatment | Untreated |")
    w("|---|---|---|---|---|")
    for r in q("SELECT * FROM wounds WHERE severity IN ('catastrophic','critical','fatal') ORDER BY blood_rate DESC"):
        w(f"| {r['id']} | {r['severity']} | {r['blood_rate']} | {r['treatment']} | {r['untreated']} |")
    w("")
    w("| Blood loss | Shock state | Effect |")
    w("|---|---|---|")
    for r in q("SELECT * FROM shock_states"):
        w(f"| {r['lo']}–{r['hi']} | {r['name']} | {r['effect']} |")
    w("")

    w("## Called shots")
    w("")
    w("| Zone | DC | ×dmg | Effect |")
    w("|---|---|---|---|")
    for r in q("SELECT * FROM hit_zones ORDER BY dc DESC"):
        w(f"| {r['zone']} | {r['dc']} | {r['dmg_mult']} | {r['effect']} |")
    w("")

    w("## Action costs in seconds")
    w("")
    w(", ".join(f"{r['action']} {r['seconds']}s" for r in q("SELECT * FROM action_costs ORDER BY seconds")))
    w("")

    w("## Named persons")
    w("")
    for r in q("SELECT * FROM npcs"):
        w(f"- **{r['name']}** — {r['status']}, {r['loc'] or 'unknown'}. {r['note']}")
    w("")

    w("## Open threads")
    w("")
    for r in q("SELECT * FROM hooks WHERE resolved=0"):
        clock = f" (clock: {r['clock_days'] - r['elapsed']} days left)" if r["clock_days"] else ""
        w(f"- **{r['id']}**{clock} — {r['hook']}")
    w("")
    for r in q("SELECT * FROM arc_beats WHERE status='active'"):
        w(f"**Current arc beat:** Act {r['act']} — {r['beat']}")
    w("")

    w("## Precedents already set")
    w("")
    rows_p = q("SELECT * FROM precedents").fetchall()
    if rows_p:
        for r in rows_p:
            w(f"- {r['situation']} → {r['ruling']}")
    else:
        w("_none yet_")
    w("")

    w("## Commands")
    w("")
    w("```")
    w("wa api state                                  full state as JSON")
    w("wa api lookup <term>                          search all lore tables")
    w("wa api roll --attr perception --dc 14")
    w("wa api skill --skill engineering --dc 14")
    w("wa api attack --zone throat")
    w("wa api act --act kill_stranger --commit       resolve against this character")
    w("wa api wound --location thigh --mechanism gunshot --commit")
    w('wa api turn --action "I brace and fire" --skill gunplay --dc 14 --commit')
    w("wa api progression                            uncapped per-skill experience")
    w("wa api brief --place X --about Y              zero-config scene packet")
    w("wa api clock draw_weapon aimed_shot")
    w("wa grow act \"id|Name|category|weight|desc\"     new canon mid-session")
    w("wa save                                       persist the session")
    w("```")

    md = "\n".join(L)
    if len(md) > budget:
        md = md[:budget] + "\n\n_[truncated to context budget; query the engine for the rest]_\n"

    con2 = connect(readonly=True)
    sidecar = {
        "state": {r["key"]: r["value"] for r in con2.execute("SELECT * FROM save")},
        "identity": {r["key"]: r["value"] for r in con2.execute("SELECT * FROM identity")},
        "attributes": {r["attr"]: r["score"] for r in con2.execute("SELECT * FROM attributes")},
        "acts": [dict(r) for r in con2.execute("SELECT id,base_weight,category FROM acts")],
        "teachings": [dict(r) for r in con2.execute("SELECT * FROM conscience_weights")],
        "hit_zones": [dict(r) for r in con2.execute("SELECT * FROM hit_zones")],
        "action_costs": [dict(r) for r in con2.execute("SELECT * FROM action_costs")],
        "skill_experience": [dict(r) for r in con2.execute(
            "SELECT se.*,sr.rank FROM skill_experience se JOIN skill_ranks sr ON sr.skill=se.skill")],
        "hooks": [dict(r) for r in con2.execute("SELECT * FROM hooks WHERE resolved=0")],
    }
    con2.close()
    con.close()

    os.makedirs(DOCS_DIR, exist_ok=True)
    mp = os.path.join(DOCS_DIR, "CONTEXT_PACK.md")
    jp = os.path.join(DOCS_DIR, "CONTEXT_PACK.json")
    open(mp, "w", encoding="utf-8").write(md)
    open(jp, "w", encoding="utf-8").write(json.dumps(sidecar, indent=2, ensure_ascii=False))
    return mp, jp, len(md)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--budget", type=int, default=24000,
                   help="maximum size of the pack in CHARACTERS (roughly a quarter as many "
                        "tokens). Note `wa api brief --budget` counts tokens instead.")
    a = p.parse_args()
    mp, jp, n = build(a.budget)
    print(f"wrote {mp} ({n:,} chars, roughly {n // 4:,} tokens)")
    print(f"wrote {jp}")
