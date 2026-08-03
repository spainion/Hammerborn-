#!/usr/bin/env python3
"""crossover.py - scans every text field for supernatural language and cross-table contradictions."""
import sqlite3, re
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
                if os.path.basename(os.path.dirname(os.path.abspath(__file__))) in ("tools",)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import DB_PATH, OMEGA
con = sqlite3.connect(DB_PATH); con.row_factory = sqlite3.Row; q = con.execute

MAGIC = [
 (r"\bmagic(al)?\b", "explicit magic"),
 (r"\bspell(s|casting)?\b", "spellcasting"),
 (r"\benchant(ed|ment)\b", "enchantment"),
 (r"\bsupernatural\b", "supernatural"),
 (r"\bmystical?\b", "mysticism"),
 (r"\bsorcer", "sorcery"),
 (r"\bcurse[sd]?\b", "curses"),
 (r"\bwraith\b", "undead entity"),
 (r"\bhaunt(ed|ing)\b", "literal haunting"),
 (r"\bsoul[s]?\b(?!\s|,|\.)", "metaphysical soul"),  # headcount usage is standard idiom here
 (r"\bpsychic\b", "psychic power"),
 (r"\bpotion\b", "potion"),
 (r"\bdivine\b", "divinity"),
 (r"\bimmortal\b", "immortality"),
 (r"\bunexplainable\b", "unexplained mechanism"),
]
ALLOWED_BELIEF = {"cultures","lore","terms","factions","rumors","medicine"}  # belief is allowed as reported belief

print("\nCROSSOVER SCAN - supernatural language")
print("=" * 70)
hits = 0
LOG_TABLES = {"forge_log", "growth_log", "log", "conscience_log", "forge_snapshots",
              "precedents", "adhoc_log", "event_log"}
for t in [r[0] for r in q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]:
    if t in LOG_TABLES:      # logs record what happened; they are not canon
        continue
    cols = [r[1] for r in q(f"PRAGMA table_info({t})")]
    tcols = [cl for cl in cols if cl.lower() not in ("id","rowid")]
    for row in q(f"SELECT * FROM {t}"):
        for cl in tcols:
            v = row[cl]
            if not isinstance(v, str): continue
            for pat, label in MAGIC:
                if t=="physics" and row["id"]=="no_supernatural": continue
                if cl in ("note","souls") and re.search(r"\d+\s+souls|per soul|souls\.", v, re.I): continue
                if re.search(pat, v, re.I):
                    ctx = re.search(r".{0,45}" + pat + r".{0,45}", v, re.I).group(0).strip()
                    flag = "belief-ok" if t in ALLOWED_BELIEF else "REVIEW"
                    print(f"  [{flag}] {t}.{cl}: {label}\n            ...{ctx}...")
                    hits += 1
print(f"  {hits} occurrence(s)" if hits else "  none found")

print("\nCROSSOVER SCAN - cross-table contradictions")
print("=" * 70)
issues = []

# every faction tech should name a physical principle, not an effect restated
for r in q("SELECT id,name,principle FROM faction_tech"):
    if not r["principle"] or len(r["principle"]) < 20:
        issues.append(f"faction_tech {r['id']}: principle is thin or missing")

# materials referenced by tech/items should exist
mats = {r["id"] for r in q("SELECT id FROM materials")}
for r in q("SELECT id,principle,effect FROM faction_tech"):
    txt = (r["principle"] or "") + (r["effect"] or "")
    if "aether" in txt.lower() and "aetherite" not in txt.lower() and "cell" not in txt.lower():
        issues.append(f"faction_tech {r['id']}: says 'aether' without naming the material or cell")

# engineering entries must cite a real-world basis
for r in q("SELECT id,real_basis FROM engineering"):
    if not r["real_basis"] or len(r["real_basis"]) < 15:
        issues.append(f"engineering {r['id']}: no real-world basis cited")

# city speed classes must be consistent with their gait's engineering
gait_max = {"hover":5,"fly":5,"wheel":5,"tread":3,"segment":3,"leg":4,"bore":1,"water":3,"buoy":0,"deep":0,"exotic":9}
for r in q("SELECT name,family,speed FROM cities"):
    try: sp = int(r["speed"])
    except (TypeError, ValueError): continue
    mx = gait_max.get(r["family"])
    if mx is not None and sp > mx:
        issues.append(f"city {r['name']}: speed {sp} exceeds plausible max {mx} for {r['family']} gait")

# vehicles: price should scale with capability
for r in q("SELECT id,speed,hp,omega FROM vehicles"):
    try: p = int(str(r["omega"]).split("-")[0].replace("+",""))
    except ValueError: continue
    if r["speed"] and r["hp"] and p and (r["speed"] >= 4 and r["hp"] >= 30 and p < 500):
        issues.append(f"vehicle {r['id']}: fast and tough but priced at {p}")

# wounds must not exceed anatomy severity logic
for r in q("""SELECT w.id,w.location,w.severity,w.blood_rate FROM wounds w"""):
    if r["severity"] == "catastrophic" and r["blood_rate"] < 4:
        issues.append(f"wound {r['id']}: catastrophic but bleeds only {r['blood_rate']}/round")
    if r["severity"] == "moderate" and r["blood_rate"] > 3:
        issues.append(f"wound {r['id']}: moderate but bleeds {r['blood_rate']}/round")

# conscience: any act with violence category should have at least one cultural teaching
for r in q("SELECT id FROM acts WHERE category='violence'"):
    n = q("SELECT COUNT(*) c FROM conscience_weights WHERE act=?", (r["id"],)).fetchone()["c"]
    if n == 0:
        issues.append(f"act {r['id']}: no culture has a teaching about it (defaults to x1.00 for everyone)")

# timeline should not contradict material discovery dates
disc = q("SELECT discovered FROM materials WHERE id='aetherite'").fetchone()["discovered"]
if "2247" not in disc:
    issues.append("aetherite discovery date does not match the timeline entry for 2247")

# physics no_supernatural entry must exist
if not q("SELECT 1 FROM physics WHERE id='no_supernatural'").fetchone():
    issues.append("physics: missing the explicit statement that nothing violates physics")

if issues:
    for i in issues: print("  !", i)
else:
    print("  no contradictions found")
print()
con.close()
