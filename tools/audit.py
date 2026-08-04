#!/usr/bin/env python3
"""audit.py - checks the whole database for conflicts, gaps, and orphan references."""
import sqlite3, sys
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
                if os.path.basename(os.path.dirname(os.path.abspath(__file__))) in ("tools",)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import DB_PATH, OMEGA
con = sqlite3.connect(DB_PATH); con.row_factory = sqlite3.Row; q = con.execute
errors, warnings, ok = [], [], []

def check(label, rows, level="error", fmt=lambda r: str(dict(r))):
    if rows:
        (errors if level == "error" else warnings).extend([f"{label}: {fmt(r)}" for r in rows])
    else:
        ok.append(label)

# ---- 1. orphan references ----
check("city faction not in factions",
      q("""SELECT name,faction FROM cities WHERE faction NOT IN (SELECT id FROM factions)
           AND faction NOT IN ('none','')""").fetchall(),
      fmt=lambda r: f"{r['name']} -> '{r['faction']}'")
check("faction relation points at unknown faction",
      q("SELECT * FROM faction_rel WHERE b NOT IN (SELECT id FROM factions)").fetchall())
check("npc location is not a known city or region",
      q("""SELECT id,loc FROM npcs WHERE loc IS NOT NULL AND loc<>''
           AND loc NOT IN (SELECT id FROM regions)
           AND lower(replace(loc,' ','_')) NOT IN (SELECT lower(replace(name,' ','_')) FROM cities)""").fetchall(),
      fmt=lambda r: f"{r['id']} -> '{r['loc']}'")
check("hit zone condition not in conditions",
      q("""SELECT zone,condition FROM hit_zones WHERE condition IS NOT NULL
           AND condition NOT IN (SELECT id FROM conditions)""").fetchall(),
      fmt=lambda r: f"{r['zone']} -> {r['condition']}")
check("ghost references unknown npc",
      q("SELECT id,npc_id FROM ghosts WHERE npc_id NOT IN (SELECT id FROM npcs)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['npc_id']}")
check("market item not in items/vehicles/prices",
      q("""SELECT location,item FROM markets WHERE item NOT IN (SELECT id FROM items)
           AND item NOT IN (SELECT id FROM vehicles) AND item NOT IN (SELECT key FROM prices)""").fetchall(),
      level="warn", fmt=lambda r: f"{r['location']}/{r['item']}")
check("market location unknown",
      q("""SELECT DISTINCT location FROM markets WHERE lower(replace(location,' ','_'))
           NOT IN (SELECT lower(replace(name,' ','_')) FROM cities)""").fetchall(),
      level="warn", fmt=lambda r: r['location'])
check("contract faction unknown",
      q("""SELECT id,faction FROM contracts WHERE faction NOT IN (SELECT id FROM factions)
           AND faction<>'none'""").fetchall(), fmt=lambda r: f"{r['id']} -> {r['faction']}")
check("route endpoint unknown",
      q("""SELECT origin,dest FROM routes WHERE
           (origin NOT IN (SELECT id FROM regions) AND lower(replace(origin,' ','_')) NOT IN (SELECT lower(replace(name,' ','_')) FROM cities))
           OR (dest NOT IN (SELECT id FROM regions) AND lower(replace(dest,' ','_')) NOT IN (SELECT lower(replace(name,' ','_')) FROM cities))""").fetchall(),
      level="warn", fmt=lambda r: f"{r['origin']} -> {r['dest']}")
check("skill references unknown attribute",
      q("SELECT id,attr FROM skills WHERE attr NOT IN (SELECT attr FROM attributes)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['attr']}")
check("skill_rank references unknown skill",
      q("SELECT skill FROM skill_ranks WHERE skill NOT IN (SELECT id FROM skills)").fetchall())
check("skill missing an experience record",
      q("SELECT id FROM skills WHERE id NOT IN (SELECT skill FROM skill_experience)").fetchall())
check("skill experience references unknown skill",
      q("SELECT skill FROM skill_experience WHERE skill NOT IN (SELECT id FROM skills)").fetchall())
check("skill experience has invalid counters",
      q("SELECT skill FROM skill_experience WHERE xp<0 OR attempts<0 OR successes<0 OR failures<0 "
        "OR successes+failures<>attempts").fetchall())
check("action history has impossible rolls",
      q("SELECT id FROM action_history WHERE die NOT BETWEEN 1 AND 20 OR xp_awarded<0 "
        "OR rank_after<rank_before").fetchall())
check("active condition not defined",
      q("SELECT condition FROM active_conditions WHERE condition NOT IN (SELECT id FROM conditions)").fetchall())
# carrying stock you intend to sell is the point of a trading run, so a trade good in
# inventory is as legitimate as a piece of gear; only something nothing defines is a fault
check("inventory item defined nowhere",
      q("""SELECT item FROM inventory WHERE item NOT IN (SELECT id FROM items)
           AND item NOT IN (SELECT id FROM trade_goods)""").fetchall(),
      level="warn", fmt=lambda r: r['item'])
check("hook referenced by rumor does not exist",
      q("""SELECT id,leads_to FROM rumors WHERE leads_to NOT IN (SELECT id FROM hooks)
           AND leads_to NOT IN (SELECT id FROM lore)""").fetchall(),
      level="warn", fmt=lambda r: f"rumor {r['id']} -> {r['leads_to']}")

# ---- 2. band coverage: gaps and overlaps ----
for kind, lo_bound, hi_bound in (("sanity", 0, 100), ("morality", 0, 100)):
    rows = q("SELECT lo,hi,name FROM bands WHERE kind=? ORDER BY lo", (kind,)).fetchall()
    covered = set()
    overlap = []
    for r in rows:
        rng = set(range(r["lo"], r["hi"] + 1))
        if covered & rng: overlap.append(r["name"])
        covered |= rng
    gaps = sorted(set(range(lo_bound, hi_bound + 1)) - covered)
    if overlap: errors.append(f"{kind} bands overlap: {overlap}")
    elif gaps: errors.append(f"{kind} bands leave gaps at: {gaps[:12]}")
    else: ok.append(f"{kind} bands cover 0-100 with no overlap")

rows = q("SELECT lo,hi,name FROM rep_tiers ORDER BY lo").fetchall()
cov, ov = set(), []
for r in rows:
    rng = set(range(r["lo"], r["hi"] + 1))
    if cov & rng: ov.append(r["name"])
    cov |= rng
gaps = sorted(set(range(-100, 101)) - cov)
if ov: errors.append(f"rep tiers overlap: {ov}")
elif gaps: warnings.append(f"rep tiers leave gaps at: {gaps[:12]}")
else: ok.append("rep tiers cover -100..100")

# ---- 3. encounter table coverage ----
for tbl in [r[0] for r in q("SELECT DISTINCT tbl FROM encounters")]:
    cov, ov = set(), False
    for r in q("SELECT lo,hi FROM encounters WHERE tbl=?", (tbl,)):
        rng = set(range(r["lo"], r["hi"] + 1))
        if cov & rng: ov = True
        cov |= rng
    gaps = sorted(set(range(1, 21)) - cov)
    if ov: errors.append(f"encounter table '{tbl}' has overlapping ranges")
    elif gaps: errors.append(f"encounter table '{tbl}' missing rolls: {gaps}")
    else: ok.append(f"encounter table '{tbl}' covers 1-20")

cov = set()
for r in q("SELECT d20_lo,d20_hi FROM weather"): cov |= set(range(r["d20_lo"], r["d20_hi"] + 1))
gaps = sorted(set(range(1, 21)) - cov)
if gaps: errors.append(f"weather table missing rolls: {gaps}")
else: ok.append("weather table covers 1-20")

# ---- 4. logical consistency ----
r = q("SELECT value FROM save WHERE key='hp'").fetchone()[0]
mx = q("SELECT value FROM save WHERE key='hp_max'").fetchone()[0]
if int(r) > int(mx): errors.append(f"hp {r} exceeds hp_max {mx}")
else: ok.append("hp within max")

for k, lo, hi in (("sanity", 0, 100), ("morality", 0, 100)):
    v = int(q("SELECT value FROM save WHERE key=?", (k,)).fetchone()[0])
    if not lo <= v <= hi: errors.append(f"{k} out of range: {v}")
    else: ok.append(f"{k} in range ({v})")

bad = q("SELECT id,player_rep FROM factions WHERE player_rep < -100 OR player_rep > 100").fetchall()
check("faction rep out of range", bad, fmt=lambda r: f"{r['id']}={r['player_rep']}")

# dead NPC still holding a live disposition
check("dead npc marked with an active disposition",
      q("""SELECT id,status,disposition FROM npcs WHERE status LIKE 'dead%'
           AND disposition NOT IN ('-','') AND disposition IS NOT NULL""").fetchall(),
      level="warn", fmt=lambda r: f"{r['id']} ({r['disposition']})")

# devoured cities should have zero souls and 'devoured' standing
check("devoured city still lists living souls",
      q("SELECT name,souls FROM cities WHERE standing='devoured' AND souls NOT IN ('0','')").fetchall(),
      fmt=lambda r: f"{r['name']}={r['souls']}")

# duplicate city names
check("duplicate city names",
      q("SELECT name,COUNT(*) n FROM cities GROUP BY lower(name) HAVING n>1").fetchall(),
      fmt=lambda r: r['name'])

# every faction the player has rep with must exist in rep_tiers range
check("threat with unknown urgency",
      q("SELECT threat,urgency FROM threats WHERE urgency NOT IN ('immediate','clock','background')").fetchall(),
      fmt=lambda r: f"{r['threat']} ({r['urgency']})")

# hooks with clocks must have elapsed <= clock
check("hook elapsed exceeds its clock",
      q("SELECT id,clock_days,elapsed FROM hooks WHERE clock_days IS NOT NULL AND elapsed > clock_days").fetchall(),
      level="warn", fmt=lambda r: f"{r['id']} {r['elapsed']}/{r['clock_days']}")

# arc beats: no more than one 'active'
n = q("SELECT COUNT(*) FROM arc_beats WHERE status='active'").fetchone()[0]
if n > 1: warnings.append(f"{n} arc beats marked active simultaneously")
else: ok.append("arc has a single active beat")


# ---- 5. conscience / identity integrity ----
check("identity references an unknown culture",
      q("SELECT value FROM identity WHERE key='culture' AND value NOT IN (SELECT id FROM cultures)").fetchall(),
      fmt=lambda r: r['value'])
check("identity references an unknown bloodline",
      q("SELECT value FROM identity WHERE key='bloodline' AND value NOT IN (SELECT id FROM bloodlines)").fetchall(),
      fmt=lambda r: r['value'])
check("identity references an unknown upbringing",
      q("SELECT value FROM identity WHERE key='upbringing' AND value NOT IN (SELECT id FROM upbringings)").fetchall(),
      fmt=lambda r: r['value'])
check("conscience weight references an unknown act",
      q("SELECT source_id,act FROM conscience_weights WHERE act NOT IN (SELECT id FROM acts)").fetchall(),
      fmt=lambda r: f"{r['source_id']} -> {r['act']}")
check("conscience weight references an unknown source",
      q("""SELECT source_type,source_id FROM conscience_weights WHERE
           (source_type='culture'    AND source_id NOT IN (SELECT id FROM cultures)) OR
           (source_type='bloodline'  AND source_id NOT IN (SELECT id FROM bloodlines)) OR
           (source_type='upbringing' AND source_id NOT IN (SELECT id FROM upbringings)) OR
           (source_type='formative'  AND source_id NOT IN (SELECT id FROM formative_events))""").fetchall(),
      fmt=lambda r: f"{r['source_type']}:{r['source_id']}")
check("habituation entry without a defined act",
      q("SELECT act FROM habituation WHERE act NOT IN (SELECT id FROM acts)").fetchall(), fmt=lambda r: r['act'])
check("act missing a habituation row",
      q("SELECT id FROM acts WHERE id NOT IN (SELECT act FROM habituation)").fetchall(), fmt=lambda r: r['id'])
check("conscience axis out of range",
      q("SELECT axis,value FROM conscience_axes WHERE value<0 OR value>100").fetchall(),
      fmt=lambda r: f"{r['axis']}={r['value']}")

# ---- 6. trauma integrity ----
check("wound references an unknown anatomical location",
      q("SELECT id,location FROM wounds WHERE location NOT IN (SELECT location FROM anatomy)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['location']}")
check("active wound not defined in the wound table",
      q("SELECT wound FROM active_wounds WHERE wound NOT IN (SELECT id FROM wounds)").fetchall(),
      fmt=lambda r: r['wound'])
check("faction tech belongs to an unknown faction",
      q("SELECT id,faction FROM faction_tech WHERE faction NOT IN (SELECT id FROM factions)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['faction']}")
cov=set()
for r in q("SELECT lo,hi FROM shock_states"): cov |= set(range(r["lo"], r["hi"]+1))
gaps = sorted(set(range(0,101)) - cov)
if gaps: errors.append(f"shock states leave gaps at: {gaps[:10]}")
else: ok.append("shock states cover 0-100")
check("anatomy location with no wound defined",
      q("SELECT location FROM anatomy WHERE location NOT IN (SELECT location FROM wounds)").fetchall(),
      level="warn", fmt=lambda r: r['location'])


# ---- 7. combat resolution integrity ----
check("sub-location with no parent anatomy",
      q("SELECT id,parent FROM sub_locations WHERE parent NOT IN (SELECT location FROM anatomy)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['parent']}")
check("hit distribution points at an undefined sub-location",
      q("""SELECT DISTINCT sub_location FROM hit_distribution
           WHERE sub_location NOT IN (SELECT id FROM sub_locations)""").fetchall(),
      fmt=lambda r: r['sub_location'])
check("weapon with a damage type that is not defined",
      q("SELECT id,damage_type FROM weapons WHERE damage_type NOT IN (SELECT id FROM damage_types)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['damage_type']}")
check("weapon with no cycle time",
      q("SELECT id FROM weapons WHERE cycle_seconds IS NULL OR cycle_seconds<=0").fetchall(),
      fmt=lambda r: r['id'])
check("weapon whose maximum range is below its effective range",
      q("SELECT id FROM weapons WHERE max_m < effective_m").fetchall(), fmt=lambda r: r['id'])
check("modifier with no guidance on when it applies",
      q("SELECT id FROM modifiers WHERE guidance IS NULL OR length(guidance)<10").fetchall(),
      fmt=lambda r: r['id'])
for (aim,) in q("SELECT DISTINCT aim FROM hit_distribution").fetchall():
    cov = set()
    for lo, hi in q("SELECT lo,hi FROM hit_distribution WHERE aim=?", (aim,)).fetchall():
        cov |= set(range(lo, hi + 1))
    missing = sorted(set(range(1, 101)) - cov)
    if missing:
        errors.append(f"hit distribution '{aim}' missing rolls {missing[:8]}")
    else:
        ok.append(f"hit distribution '{aim}' covers d100")
check("sub-location pointing at an undefined wound",
      [r for r in q("SELECT id,wound_hint FROM sub_locations").fetchall()
       if not q("SELECT 1 FROM wounds WHERE id=?", (str(r['wound_hint']).split(' / ')[0].strip(),)).fetchone()],
      fmt=lambda r: f"{r['id']} -> {r['wound_hint']}")


# ---- 8. adaptive adjudication integrity ----
check("cue pointing at an undefined modifier",
      q("SELECT DISTINCT modifier FROM modifier_cues WHERE modifier NOT IN (SELECT id FROM modifiers)").fetchall(),
      fmt=lambda r: r['modifier'])
check("effect with an undefined context",
      q("""SELECT source_id,context FROM effects WHERE context IS NOT NULL
           AND context NOT IN (SELECT key FROM context_rules)""").fetchall(),
      fmt=lambda r: f"{r['source_id']} -> {r['context']}")
check("effect targeting an unknown skill or attribute",
      [r for r in q("SELECT source_id,applies_to FROM effects").fetchall()
       if r['applies_to'] not in
          ({x[0] for x in q('SELECT id FROM skills').fetchall()} |
           {x[0] for x in q('SELECT attr FROM attributes').fetchall()} |
           {'any', 'ranged', 'melee', 'skill'})],
      fmt=lambda r: f"{r['source_id']} -> {r['applies_to']}")
check("effect referencing a source that does not exist",
      [r for r in q("SELECT source_type,source_id FROM effects").fetchall()
       if r['source_type'] in ('trait', 'bloodline', 'upbringing', 'formative', 'culture')
       and not q(f"SELECT 1 FROM {({'trait':'traits','bloodline':'bloodlines','upbringing':'upbringings','formative':'formative_events','culture':'cultures'})[r['source_type']]} WHERE id=?",
                 (r['source_id'],)).fetchone()],
      fmt=lambda r: f"{r['source_type']}:{r['source_id']}")
_orphan_traits = q("""SELECT id FROM traits WHERE id NOT IN (SELECT source_id FROM effects WHERE source_type='trait')""").fetchall()
check("trait with no mechanical effect defined", _orphan_traits, level="warn", fmt=lambda r: r['id'])


# ---- 9. narrative and voice integrity ----
check("culture with no voice profile",
      q("SELECT id FROM cultures WHERE id NOT IN (SELECT scope_id FROM voices WHERE scope='culture')").fetchall(),
      fmt=lambda r: r['id'])
check("npc voice pointing at an undefined register",
      q("SELECT npc,base_voice FROM npc_voice WHERE base_voice NOT IN (SELECT id FROM voices)").fetchall(),
      fmt=lambda r: f"{r['npc']} -> {r['base_voice']}")
check("voice profile for an npc that does not exist",
      q("SELECT npc FROM npc_voice WHERE npc NOT IN (SELECT id FROM npcs)").fetchall(),
      fmt=lambda r: r['npc'])
check("typography convention with no example",
      q("SELECT id FROM typography WHERE example IS NULL OR length(example)<5").fetchall(),
      fmt=lambda r: r['id'])
check("open thread with no next beat",
      q("SELECT id FROM narrative_threads WHERE status='open' AND (next_beat IS NULL OR length(next_beat)<10)").fetchall(),
      fmt=lambda r: r['id'])
check("named npc with no voice profile",
      q("""SELECT id FROM npcs WHERE status NOT LIKE 'dead%'
           AND id NOT IN (SELECT npc FROM npc_voice)""").fetchall(),
      level="warn", fmt=lambda r: r['id'])


# ---- 10. domain integrity ----
check("wound severity with no healing timeline",
      q("SELECT DISTINCT severity FROM wounds WHERE severity NOT IN (SELECT severity FROM healing)").fetchall(),
      fmt=lambda r: r['severity'])
check("condition progressing into an undefined state",
      q("""SELECT condition,becomes FROM condition_progression
           WHERE becomes<>'healed' AND becomes NOT IN (SELECT id FROM conditions)""").fetchall(),
      fmt=lambda r: f"{r['condition']} -> {r['becomes']}")
check("vehicle damage entry for a realm no vehicle uses",
      q("""SELECT DISTINCT realm FROM vehicle_damage
           WHERE realm NOT IN (SELECT DISTINCT realm FROM vehicles)""").fetchall(),
      level="warn", fmt=lambda r: r['realm'])
check("district belonging to a city that does not exist",
      q("SELECT id,city FROM districts WHERE city NOT IN (SELECT name FROM cities)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['city']}")
check("city_state for an unregistered city",
      q("SELECT city FROM city_state WHERE city NOT IN (SELECT name FROM cities)").fetchall(),
      fmt=lambda r: r['city'])
check("city services for a class no city has",
      q("""SELECT DISTINCT city_class FROM city_services
           WHERE city_class NOT IN (SELECT DISTINCT class FROM cities)""").fetchall(),
      level="warn", fmt=lambda r: r['city_class'])
check("clan_state for an unknown faction",
      q("SELECT clan FROM clan_state WHERE clan NOT IN (SELECT id FROM factions)").fetchall(),
      fmt=lambda r: r['clan'])
check("air manoeuvre with no failure consequence",
      q("SELECT id FROM air_maneuvers WHERE failure IS NULL OR length(failure)<10").fetchall(),
      fmt=lambda r: r['id'])
check("vehicle upgrade with no cost",
      q("SELECT id FROM vehicle_upgrades WHERE cost_omega IS NULL OR cost_omega=''").fetchall(),
      fmt=lambda r: r['id'])
for _t, _lo, _hi in (("fatigue_levels", 0, 72), ("fall_damage", 0, 40)):
    _cov = set()
    _col = "lo_m" if _t == "fall_damage" else "lo"
    _col2 = "hi_m" if _t == "fall_damage" else "hi"
    for _a, _b in q(f"SELECT {_col},{_col2} FROM {_t}").fetchall():
        _cov |= set(range(_a, min(_b, _hi) + 1))
    _gaps = sorted(set(range(_lo, _hi + 1)) - _cov)
    if _gaps:
        errors.append(f"{_t} leaves gaps at {_gaps[:6]}")
    else:
        ok.append(f"{_t} covers its range without gaps")


# ---- 11. narration material ----
check("weapon damage type with no violence texture",
      q("""SELECT DISTINCT damage_type FROM weapons
           WHERE damage_type NOT IN (SELECT damage_type FROM violence_texture)""").fetchall(),
      fmt=lambda r: r['damage_type'])
check("violence texture missing a required field",
      q("""SELECT id FROM violence_texture WHERE the_moment IS NULL OR their_body IS NULL
           OR your_body IS NULL OR length(the_moment)<20""").fetchall(),
      fmt=lambda r: r['id'])
check("stress response with no mechanical effect",
      q("SELECT id FROM stress_responses WHERE mechanical IS NULL OR length(mechanical)<8").fetchall(),
      fmt=lambda r: r['id'])
check("craft principle that does not say what to avoid",
      q("SELECT id FROM pov_craft WHERE not_this IS NULL OR length(not_this)<10").fetchall(),
      fmt=lambda r: r['id'])
_beats = [r[0] for r in q("SELECT beat FROM killing_beats ORDER BY beat").fetchall()]
if _beats != list(range(1, len(_beats) + 1)):
    errors.append(f"killing beats are not a contiguous sequence: {_beats}")
else:
    ok.append("killing beats form an ordered sequence")


# ---- 12. types, world and economy ----
check("weapon damage type not declared in the taxonomy",
      q("""SELECT DISTINCT damage_type FROM weapons WHERE damage_type NOT IN
           (SELECT type_id FROM taxonomy WHERE domain='damage')""").fetchall(),
      fmt=lambda r: r['damage_type'])
check("item kind not declared in the taxonomy",
      q("""SELECT DISTINCT kind FROM items WHERE kind IS NOT NULL AND kind NOT IN
           (SELECT type_id FROM taxonomy WHERE domain='item')""").fetchall(),
      fmt=lambda r: r['kind'])
check("city family not declared as a locomotion type",
      q("""SELECT DISTINCT family FROM cities WHERE family<>'exotic' AND family NOT IN
           (SELECT type_id FROM taxonomy WHERE domain='locomotion')""").fetchall(),
      fmt=lambda r: r['family'])
check("taxonomy entry with no definition",
      q("SELECT domain,type_id FROM taxonomy WHERE definition IS NULL OR length(definition)<15").fetchall(),
      fmt=lambda r: f"{r['domain']}/{r['type_id']}")
check("fauna with no adaptation stated",
      q("SELECT id FROM fauna WHERE adaptation IS NULL OR length(adaptation)<20").fetchall(),
      fmt=lambda r: r['id'])
check("trade route naming an undefined good",
      q("SELECT origin,good FROM trade_routes WHERE good NOT IN (SELECT id FROM trade_goods)").fetchall(),
      fmt=lambda r: f"{r['origin']} -> {r['good']}")
check("work entry referencing an unknown skill",
      q("""SELECT id,skill FROM work WHERE skill IS NOT NULL
           AND skill NOT IN (SELECT id FROM skills)""").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['skill']}")
check("crafting recipe referencing an unknown skill",
      q("""SELECT id,skill FROM crafting WHERE skill NOT IN (SELECT id FROM skills)""").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['skill']}")
for (_src,) in q("SELECT DISTINCT source FROM salvage_tables").fetchall():
    _cov = set()
    for _lo, _hi in q("SELECT lo,hi FROM salvage_tables WHERE source=?", (_src,)).fetchall():
        _cov |= set(range(_lo, _hi + 1))
    _g = sorted(set(range(1, 101)) - _cov)
    if _g:
        errors.append(f"salvage table '{_src}' misses rolls {_g[:6]}")
    else:
        ok.append(f"salvage table '{_src}' covers d100")


# ---- 13. succession and population ----
check("origin with no starting skills or kit",
      q("SELECT id FROM origins WHERE starting_skills IS NULL OR starting_kit IS NULL "
        "OR length(hook)<15").fetchall(), fmt=lambda r: r['id'])
check("origin referencing an unknown culture",
      q("SELECT id,culture FROM origins WHERE culture NOT IN (SELECT id FROM cultures)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['culture']}")
check("origin referencing an unknown bloodline or upbringing",
      q("""SELECT id FROM origins WHERE bloodline NOT IN (SELECT id FROM bloodlines)
           OR upbringing NOT IN (SELECT id FROM upbringings)""").fetchall(), fmt=lambda r: r['id'])
check("culture with a voice but no names",
      q("""SELECT scope_id FROM voices WHERE scope='culture' AND scope_id NOT IN
           (SELECT DISTINCT culture FROM name_pools)""").fetchall(), fmt=lambda r: r['scope_id'])
check("relationship pointing at an unknown entity",
      [r for r in q("SELECT a,b FROM relationships").fetchall()
       if not (q("SELECT 1 FROM npcs WHERE id=?", (r['a'],)).fetchone()
               or q("SELECT 1 FROM factions WHERE id=?", (r['a'],)).fetchone()
               or q("SELECT 1 FROM hooks WHERE id=?", (r['a'],)).fetchone())
       or not (q("SELECT 1 FROM npcs WHERE id=?", (r['b'],)).fetchone()
               or q("SELECT 1 FROM factions WHERE id=?", (r['b'],)).fetchone()
               or q("SELECT 1 FROM hooks WHERE id=?", (r['b'],)).fetchone())],
      fmt=lambda r: f"{r['a']} -> {r['b']}")
check("propagation rule with no stated effect",
      q("SELECT id FROM propagation_rules WHERE effect IS NULL OR length(effect)<15").fetchall(),
      fmt=lambda r: r['id'])
check("npc_seeds category with too few entries to vary",
      q("SELECT category FROM npc_seeds GROUP BY category HAVING COUNT(*) < 6").fetchall(),
      level="warn", fmt=lambda r: r['category'])

# ---- 14. living society ----
check("property owner cannot be resolved",
      q("""SELECT id,owner_type,owner_id FROM properties WHERE
           (owner_type='person' AND owner_id NOT IN (SELECT id FROM npcs)) OR
           (owner_type='household' AND owner_id NOT IN (SELECT id FROM households)) OR
           (owner_type='group' AND owner_id NOT IN (SELECT id FROM social_groups UNION SELECT id FROM political_bodies)) OR
           (owner_type='faction' AND owner_id NOT IN (SELECT id FROM factions)) OR
           owner_type NOT IN ('person','household','group','faction')""").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['owner_type']}:{r['owner_id']}")
check("household has impossible population or pressure",
      q("SELECT id FROM households WHERE adults<0 OR children<0 OR dependents<0 "
        "OR pressure NOT BETWEEN 0 AND 100").fetchall(), fmt=lambda r: r['id'])
check("political body points at unknown faction",
      q("SELECT id,faction FROM political_bodies WHERE faction IS NOT NULL "
        "AND faction NOT IN (SELECT id FROM factions)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['faction']}")
check("social subgroup points at unknown parent",
      q("SELECT id,parent_group FROM social_groups WHERE parent_group IS NOT NULL "
        "AND parent_group NOT IN (SELECT id FROM social_groups UNION SELECT id FROM political_bodies)").fetchall(),
      fmt=lambda r: f"{r['id']} -> {r['parent_group']}")
check("business has no owner, workers, stock, or politics",
      q("SELECT id FROM businesses WHERE length(owner)=0 OR staff<0 OR length(stock)=0 "
        "OR length(politics)=0").fetchall(), fmt=lambda r: r['id'])
check("developing NPC lacks motive or intellectual state",
      q("SELECT npc FROM npc_development WHERE length(aspiration)<10 OR length(belief)<10 "
        "OR length(autonomy)<10 OR length(insight)<10").fetchall(), fmt=lambda r: r['npc'])
check("world pulse has invalid chronology or no consequence",
      q("SELECT id FROM world_pulses WHERE day<1 OR length(action)<5 OR length(consequence)<5").fetchall(),
      fmt=lambda r: r['id'])

# ---- report ----
print(f"\nWANDERING AGE - INTEGRITY AUDIT")
print("=" * 60)
tables = [t[0] for t in q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
total = sum(q(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables)
print(f"{len(tables)} tables, {total} rows\n")
print(f"PASSED ({len(ok)})")
for o in ok: print(f"   ok   {o}")
if warnings:
    print(f"\nWARNINGS ({len(warnings)})")
    for w in warnings: print(f"   !    {w}")
if errors:
    print(f"\nERRORS ({len(errors)})")
    for e in errors: print(f"   X    {e}")
else:
    print("\nNo errors. Database is internally consistent.")
con.close()
sys.exit(1 if errors else 0)
