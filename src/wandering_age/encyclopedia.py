#!/usr/bin/env python3
"""
encyclopedia.py - generates the complete Wandering Age encyclopedia from the database.

  python3 encyclopedia.py            -> HTML + PDF
  python3 encyclopedia.py --html     -> HTML only

Everything is sourced from wandering_age.db. Edit the database, regenerate the book.
"""
import sqlite3, sys, html, datetime, subprocess, os

import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
                if os.path.basename(os.path.dirname(os.path.abspath(__file__))) in ("tools",)
                else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wandering_age.paths import DB_PATH, OMEGA
DB = DB_PATH
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row; q = con.execute
def e(x): return html.escape(str(x)) if x is not None else ""
OM = "\u03a9"

CSS = """
@page { size: A4; margin: 22mm 18mm 20mm 18mm;
  @bottom-center { content: counter(page); font-family: Georgia, serif; font-size: 9pt; color: #7a6a55; } }
@page :first { @bottom-center { content: ""; } }
body { font-family: Georgia, 'Times New Roman', serif; font-size: 10.5pt; line-height: 1.55; color: #241c14;
       background: #fdfaf4; margin: 0; }
.book { max-width: 780px; margin: 0 auto; padding: 24px; }
.reader-tools { position: sticky; top: 0; z-index: 4; padding: 10px 14px; background: rgba(36,28,20,.96);
                color: #fdfaf4; display: flex; gap: 10px; align-items: center; }
.reader-tools label { font-size: 9pt; letter-spacing: 1px; text-transform: uppercase; }
.reader-tools input { flex: 1; min-width: 120px; padding: 7px 9px; border: 1px solid #8a7558;
                      background: #fdfaf4; color: #241c14; }
.reader-tools a { color: #f0d9ad; text-decoration: none; }
h1.title { font-size: 34pt; letter-spacing: 2px; text-align: center; margin: 90px 0 6px;
           text-transform: uppercase; font-weight: normal; border: none; }
.subtitle { text-align: center; font-style: italic; color: #6b5a44; font-size: 13pt; margin-bottom: 8px; }
.imprint { text-align: center; font-size: 9.5pt; color: #7a6a55; margin-top: 40px; }
.epigraph { max-width: 460px; margin: 60px auto; font-style: italic; text-align: center; color: #4a3c2c; font-size: 11pt; }
h1 { font-size: 19pt; text-transform: uppercase; letter-spacing: 2.5px; font-weight: normal;
     border-bottom: 2.5px solid #241c14; padding-bottom: 6px; margin: 34px 0 4px; page-break-before: always; }
h1.nobreak { page-break-before: avoid; }
.chapno { font-size: 8.5pt; letter-spacing: 3px; color: #8a7558; text-transform: uppercase; margin-bottom: 2px; }
h2 { font-size: 13pt; font-weight: normal; letter-spacing: 1px; margin: 22px 0 6px;
     border-bottom: 1px solid #c9bda6; padding-bottom: 3px; page-break-after: avoid; }
h3 { font-size: 11pt; margin: 14px 0 3px; font-weight: bold; page-break-after: avoid; }
p { margin: 0 0 8px; text-align: justify; }
.lead { font-style: italic; color: #5a4a36; margin-bottom: 12px; }
table { width: 100%; border-collapse: collapse; margin: 10px 0 14px; font-size: 9pt; page-break-inside: avoid; }
th { text-align: left; border-bottom: 1.5px solid #241c14; padding: 4px 6px; font-size: 8.5pt;
     text-transform: uppercase; letter-spacing: 0.8px; font-weight: normal; color: #4a3c2c; }
td { padding: 4px 6px; border-bottom: 0.5px solid #ddd2bd; vertical-align: top; }
td.n { color: #8a7558; width: 26px; }
td.num { text-align: right; white-space: nowrap; color: #5a4a36; }
.entry { margin-bottom: 12px; page-break-inside: avoid; }
.entry .name { font-weight: bold; }
.entry .meta { color: #7a6a55; font-size: 9pt; font-style: italic; }
.spec { margin: 4px 0 0 14px; font-size: 9.5pt; }
.spec b { color: #4a3c2c; font-weight: normal; font-variant: small-caps; letter-spacing: 0.5px; }
.box { border: 1px solid #c9bda6; background: #f6f1e6; padding: 9px 12px; margin: 10px 0; page-break-inside: avoid; }
.box .h { font-variant: small-caps; letter-spacing: 1px; color: #6b5a44; font-size: 9.5pt; margin-bottom: 4px; }
.toc { columns: 2; column-gap: 26px; font-size: 10pt; }
.toc div { margin-bottom: 3px; break-inside: avoid; }
.toc .num { color: #8a7558; margin-right: 6px; }
.quote { font-style: italic; color: #5a4a36; margin: 4px 0 8px 12px; }
.dead { text-decoration: line-through; color: #8a7558; }
.registry-section { scroll-margin-top: 58px; }
.registry-table { display: block; overflow-x: auto; page-break-inside: auto; }
.registry-table tr { page-break-inside: avoid; }
.registry-table th, .registry-table td { min-width: 7rem; overflow-wrap: anywhere; }
.alpha-nav { display: flex; flex-wrap: wrap; gap: 6px; margin: 12px 0; }
.alpha-nav a { border: 1px solid #c9bda6; padding: 2px 7px; text-decoration: none; color: #4a3c2c; }
.index-list { columns: 3; column-gap: 22px; }
.index-list div { break-inside: avoid; margin: 0 0 4px; }
.index-list a { color: #4a3c2c; text-decoration: none; }
.muted { color: #7a6a55; }
@media (max-width: 700px) { .book { padding: 14px; } .toc, .index-list { columns: 1; }
  table { font-size: 8.5pt; } h1.title { margin-top: 42px; font-size: 27pt; } }
@media print { .reader-tools { display: none; } .book { max-width: none; padding: 0; }
  a { color: inherit; text-decoration: none; } }
"""

P = []
def w(s): P.append(s)

# ------------------------------------------------------------------ FRONT
w(f'<div class="book"><h1 class="title">The Wandering Age</h1>')
w('<p class="subtitle">A Complete Account of the Moving World</p>')
w(f'<p class="subtitle" style="font-size:11pt">Compiled by the Chartist Guild &middot; 2677</p>')
w(f'<p class="imprint">Sourced entire from the Guild registry.<br>Generated {datetime.date.today().isoformat()}.</p>')
w('<div class="epigraph">"After the Sundering, the cities that lived were the cities that walked. '
  'We did not choose motion because it was wise. We chose it because the alternative had already been demonstrated."</div>')

chapters = [
 ("I","The World and Its History"), ("II","Materials and Their Making"), ("III","Engineering of the Moving City"),
 ("IV","Physical Constraints"), ("V","The Register of Cities"), ("VI","The Powers"),
 ("VII","Faction Technology"), ("VIII","Regions, Routes and Weather"), ("IX","The Economy"),
 ("X","Medicine and Trauma"), ("XI","Peoples, Bloodlines and Conscience"), ("XII","The Practice of Violence"),
 ("XIII","Persons of Record"), ("XIV","Glossary"),
 ("XV","Character, Skills and Resolution"), ("XVI","Complete Registry"),
 ("XVII","Alphabetical Index"),
]
w('<h1 class="nobreak">Contents</h1><div class="toc">')
for n, t in chapters: w(f'<div><a href="#chapter-{n.lower()}"><span class="num">{n}</span>{e(t)}</a></div>')
w('</div>')

def chapter(num, title, lead=None):
    w(f'<h1 id="chapter-{str(num).lower()}"><span class="chapno">Chapter {num}</span><br>{e(title)}</h1>')
    if lead: w(f'<p class="lead">{e(lead)}</p>')

# ------------------------------------------------------------------ I HISTORY
chapter("I","The World and Its History",
        "What happened, in the order it happened, so far as the Guild can establish it.")
w('<table><tr><th>Year</th><th>Era</th><th>Event</th></tr>')
for r in q("SELECT * FROM timeline"):
    w(f'<tr><td class="num">{e(r["year"])}</td><td>{e(r["era"])}</td>'
      f'<td><b>{e(r["event"])}</b><br><span style="color:#5a4a36">{e(r["detail"])}</span></td></tr>')
w('</table>')
for r in q("SELECT * FROM lore WHERE category IN ('cosmology','doctrine','society','myth','mystery','law','economy','people') ORDER BY category"):
    w(f'<h2>{e(r["title"])}</h2><p class="meta" style="color:#7a6a55;font-size:9pt;font-style:italic">{e(r["category"])}</p>')
    w(f'<p>{e(r["body"])}</p>')

# ------------------------------------------------------------------ II MATERIALS
chapter("II","Materials and Their Making",
        "Nothing in this world is inexplicable. What follows is what things are made of, how they are made, and what they cannot do.")
for r in q("SELECT * FROM materials"):
    w(f'<div class="entry"><span class="name">{e(r["name"])}</span> '
      f'<span class="meta">&mdash; {e(r["discovered"])} &middot; {e(r["omega"])} {OM}</span>')
    w(f'<div class="spec"><b>Composition.</b> {e(r["composition"])}</div>')
    w(f'<div class="spec"><b>Properties.</b> {e(r["properties"])}</div>')
    w(f'<div class="spec"><b>Production.</b> {e(r["production"])}</div>')
    w(f'<div class="spec"><b>Limits.</b> {e(r["limits"])}</div></div>')
w('<h2>Manufacturing Processes</h2><table><tr><th>Process</th><th>Inputs</th><th>Outputs</th><th>Facility</th><th>Throughput</th></tr>')
for r in q("SELECT * FROM manufacturing"):
    w(f'<tr><td><b>{e(r["process"])}</b><br><span style="color:#5a4a36">{e(r["notes"])}</span></td>'
      f'<td>{e(r["inputs"])}</td><td>{e(r["outputs"])}</td><td>{e(r["facility"])}</td><td>{e(r["throughput"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ III ENGINEERING
chapter("III","Engineering of the Moving City",
        "Every system here has a working principle and a corresponding way of killing the people who depend on it.")
for r in q("SELECT * FROM engineering"):
    w(f'<div class="entry"><span class="name">{e(r["system"])}</span>')
    w(f'<div class="spec"><b>Principle.</b> {e(r["principle"])}</div>')
    w(f'<div class="spec"><b>Established basis.</b> {e(r["real_basis"])}</div>')
    w(f'<div class="spec"><b>Specification.</b> {e(r["specifications"])}</div>')
    w(f'<div class="spec"><b>Failure modes.</b> {e(r["failure_modes"])}</div>')
    w(f'<div class="spec"><b>Maintenance.</b> {e(r["maintenance"])}</div></div>')

# ------------------------------------------------------------------ IV PHYSICS
chapter("IV","Physical Constraints","The limits within which everything else must operate.")
for r in q("SELECT * FROM physics"):
    w(f'<div class="box"><div class="h">{e(r["topic"])}</div>')
    w(f'<p>{e(r["statement"])}</p><p><b>Consequence.</b> {e(r["consequence"])}</p></div>')

# ------------------------------------------------------------------ V CITIES
chapter("V","The Register of Cities",
        "Fifty-four confirmed entries. The Guild numbers to ninety and leaves the remainder open; the world keeps making more.")
fams = [("tread","Tread and Track"),("wheel","Wheel and Rim"),("leg","Leg and Joint"),
        ("segment","Segment and Spine"),("bore","Drill and Screw"),("hover","Cushion and Vent"),
        ("fly","Wing and Screw"),("buoy","Ring and Chain"),("water","Hull and Lash"),
        ("deep","Dome and Lock"),("exotic","Neither and Other")]
for fam, label in fams:
    rows = q("SELECT * FROM cities WHERE family=? ORDER BY id", (fam,)).fetchall()
    if not rows: continue
    w(f'<h2>{e(label)}</h2><table><tr><th></th><th>City</th><th>Class</th><th>Souls</th><th>Spd</th><th>Faction</th><th>Standing</th></tr>')
    for r in rows:
        dead = ' class="dead"' if r["standing"] in ("devoured","dead") else ''
        w(f'<tr><td class="n">{r["id"]}</td><td{dead}><b>{e(r["name"])}</b><br>'
          f'<span style="color:#5a4a36">{e(r["note"])}</span></td><td>{e(r["class"])}</td>'
          f'<td class="num">{e(r["souls"])}</td><td class="num">{e(r["speed"])}</td>'
          f'<td>{e(r["faction"])}</td><td>{e(r["standing"])}</td></tr>')
    w('</table>')

# ------------------------------------------------------------------ VI FACTIONS
chapter("VI","The Powers","Six bodies of consequence, and how they regard one another.")
for r in q("SELECT * FROM factions"):
    w(f'<h2>{e(r["name"])}</h2><p class="quote">"{e(r["creed"])}"</p>')
    w(f'<p>{e(r["structure"])}</p>')
    w(f'<div class="spec"><b>Holdings.</b> {e(r["holds"])}</div>')
    al = [x["b"] for x in q("SELECT b FROM faction_rel WHERE a=? AND rel='ally'", (r["id"],))]
    en = [x["b"] for x in q("SELECT b FROM faction_rel WHERE a=? AND rel='enemy'", (r["id"],))]
    if al: w(f'<div class="spec"><b>Allied to.</b> {e(", ".join(al))}</div>')
    if en: w(f'<div class="spec"><b>Opposed to.</b> {e(", ".join(en))}</div>')

# ------------------------------------------------------------------ VII TECH
chapter("VII","Faction Technology",
        "Each power's characteristic engineering, with the physical principle it rests on and the weakness that follows from it.")
cur = None
for r in q("SELECT * FROM faction_tech ORDER BY faction"):
    if r["faction"] != cur:
        cur = r["faction"]
        nm = q("SELECT name FROM factions WHERE id=?", (cur,)).fetchone()
        w(f'<h2>{e(nm["name"] if nm else cur)}</h2>')
    w(f'<div class="entry"><span class="name">{e(r["name"])}</span> '
      f'<span class="meta">{e(r["category"])} &middot; {e(r["omega"])} {OM} &middot; {e(r["availability"])}</span>')
    w(f'<div class="spec"><b>Principle.</b> {e(r["principle"])}</div>')
    w(f'<div class="spec"><b>Effect.</b> {e(r["effect"])}</div>')
    w(f'<div class="spec"><b>Weakness.</b> {e(r["weakness"])}</div></div>')

# ------------------------------------------------------------------ VIII GEOGRAPHY
chapter("VIII","Regions, Routes and Weather","Where things are, how long it takes, and what the sky will do about it.")
for r in q("SELECT * FROM regions"):
    w(f'<div class="entry"><span class="name">{e(r["name"])}</span>')
    w(f'<div class="spec"><b>Terrain.</b> {e(r["terrain"])}</div>')
    w(f'<div class="spec"><b>Hazards.</b> {e(r["hazard"])}</div>')
    w(f'<div class="spec"><b>Travel.</b> {e(r["travel_note"])}</div>')
    w(f'<p style="margin-top:4px">{e(r["lore"])}</p></div>')
w('<h2>Routes</h2><table><tr><th>From</th><th>To</th><th>Days</th><th>Min speed</th><th>Hazard</th><th>Note</th></tr>')
for r in q("SELECT * FROM routes"):
    w(f'<tr><td>{e(r["origin"])}</td><td>{e(r["dest"])}</td><td class="num">{r["days"]}</td>'
      f'<td class="num">{r["min_speed"]}</td><td>{e(r["hazard"])}</td><td>{e(r["note"])}</td></tr>')
w('</table><h2>Weather</h2><table><tr><th>Roll</th><th>Condition</th><th>Effect</th></tr>')
for r in q("SELECT * FROM weather"):
    rng = f'{r["d20_lo"]}' if r["d20_lo"] == r["d20_hi"] else f'{r["d20_lo"]}-{r["d20_hi"]}'
    w(f'<tr><td class="num">{rng}</td><td><b>{e(r["name"])}</b></td><td>{e(r["effect"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ IX ECONOMY
chapter("IX","The Economy", f"The {OM} is brass, Guild-minted, and struck with an omega on both faces: the last letter, for the world after the end.")
w('<h2>Prices and Wages</h2><table><tr><th>Item or labour</th><th>Cost</th></tr>')
for r in q("SELECT * FROM prices ORDER BY key"):
    w(f'<tr><td>{e(r["key"].replace("_"," "))}</td><td class="num">{e(r["omega"])} {OM}</td></tr>')
w('</table><h2>Vehicles</h2><table><tr><th>Rig</th><th>Realm</th><th>Gait</th><th>Spd</th><th>HP</th><th>Cargo</th><th>Mounts</th><th>Price</th></tr>')
for r in q("SELECT * FROM vehicles"):
    w(f'<tr><td><b>{e(r["id"].replace("_"," "))}</b><br><span style="color:#5a4a36">{e(r["note"])}</span></td>'
      f'<td>{e(r["realm"])}</td><td>{e(r["gait"])}</td><td class="num">{e(r["speed"])}</td>'
      f'<td class="num">{e(r["hp"])}</td><td class="num">{e(r["cargo"])}</td><td class="num">{e(r["mounts"])}</td>'
      f'<td class="num">{e(r["omega"])} {OM}</td></tr>')
w('</table><h2>Goods and Arms</h2><table><tr><th>Item</th><th>Damage</th><th>Notes</th><th>Price</th></tr>')
for r in q("SELECT * FROM items"):
    w(f'<tr><td><b>{e(r["id"].replace("_"," "))}</b></td><td>{e(r["dmg"])}</td>'
      f'<td>{e(r["notes"])}</td><td class="num">{e(r["omega"])} {OM}</td></tr>')
w('</table><h2>Markets and Contracts</h2><table><tr><th>Contract</th><th>Giver</th><th>Where</th><th>Risk</th><th>Pay</th></tr>')
for r in q("SELECT * FROM contracts"):
    w(f'<tr><td><b>{e(r["id"].replace("_"," "))}</b><br><span style="color:#5a4a36">{e(r["description"])}</span></td>'
      f'<td>{e(r["giver"])}</td><td>{e(r["location"])}</td><td>{e(r["risk"])}</td><td class="num">{e(r["pay_omega"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ X MEDICINE
chapter("X","Medicine and Trauma","The body, and what the world does to it.")
for r in q("SELECT * FROM medicine"):
    w(f'<div class="entry"><span class="name">{e(r["topic"])}</span>')
    w(f'<div class="spec"><b>Mechanism.</b> {e(r["mechanism"])}</div>')
    w(f'<div class="spec"><b>Treatment.</b> {e(r["treatment"])}</div>')
    w(f'<div class="spec"><b>Prognosis.</b> {e(r["prognosis"])}</div></div>')
w('<h2>Anatomy</h2><table><tr><th>Location</th><th>Structures at risk</th><th>Armour</th><th>Incapacitation</th></tr>')
for r in q("SELECT * FROM anatomy"):
    w(f'<tr><td><b>{e(r["location"])}</b></td><td>{e(r["structures"])}</td>'
      f'<td class="num">{r["armour_typical"]}</td><td>{e(r["incapacitation"])}</td></tr>')
w('</table><h2>Wounds</h2><table><tr><th>Wound</th><th>Severity</th><th>Bleed</th><th>Ongoing</th><th>Treatment</th><th>Untreated</th></tr>')
for r in q("SELECT * FROM wounds ORDER BY location"):
    w(f'<tr><td><b>{e(r["id"])}</b><br><span style="color:#5a4a36">{e(r["immediate"])}</span></td>'
      f'<td>{e(r["severity"])}</td><td class="num">{r["blood_rate"]}</td><td>{e(r["ongoing"])}</td>'
      f'<td>{e(r["treatment"])}</td><td>{e(r["untreated"])}</td></tr>')
w('</table><h2>Shock</h2><table><tr><th>Blood loss</th><th>State</th><th>Effect</th></tr>')
for r in q("SELECT * FROM shock_states"):
    w(f'<tr><td class="num">{r["lo"]}-{r["hi"]}</td><td><b>{e(r["name"])}</b></td><td>{e(r["effect"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ XI PEOPLES
chapter("XI","Peoples, Bloodlines and Conscience",
        "There is no single morality in this world. What an act costs a person depends on who raised them and what they were taught to hold sacred.")
w('<h2>Cultures</h2>')
for r in q("SELECT * FROM cultures"):
    w(f'<div class="entry"><span class="name">{e(r["name"])}</span> <span class="meta">{e(r["region"])}</span>')
    w(f'<p class="quote">"{e(r["creed"])}"</p>')
    w(f'<div class="spec"><b>On killing.</b> {e(r["killing_norm"])}</div>')
    w(f'<div class="spec"><b>Held sacred.</b> {e(r["sacred"])}</div>')
    w(f'<div class="spec"><b>Forbidden.</b> {e(r["forbidden"])}</div>')
    w(f'<div class="spec">{e(r["notes"])}</div></div>')
w('<h2>Bloodlines</h2><table><tr><th>Line</th><th>Inheritance</th><th>Advantage</th><th>Burden</th></tr>')
for r in q("SELECT * FROM bloodlines"):
    w(f'<tr><td><b>{e(r["name"])}</b></td><td>{e(r["inheritance"])}</td><td>{e(r["gift"])}</td><td>{e(r["burden"])}</td></tr>')
w('</table><h2>Upbringings</h2><table><tr><th>Upbringing</th><th>Effect</th><th>First death</th></tr>')
for r in q("SELECT * FROM upbringings"):
    w(f'<tr><td><b>{e(r["name"])}</b><br><span style="color:#5a4a36">{e(r["notes"])}</span></td>'
      f'<td>{e(r["effect"])}</td><td>{e(r["first_death"])}</td></tr>')
w('</table><h2>The Weighing of Acts</h2>')
w('<p>The registry records the base weight of an act and the teaching each culture applies to it. '
  'The same killing may cost one person almost nothing and another their reason.</p>')
w('<table><tr><th>Act</th><th>Base</th><th>Description</th></tr>')
for r in q("SELECT * FROM acts ORDER BY base_weight DESC"):
    w(f'<tr><td><b>{e(r["name"])}</b></td><td class="num">{r["base_weight"]:+d}</td><td>{e(r["description"])}</td></tr>')
w('</table><h2>Cultural Teachings</h2><table><tr><th>Culture or history</th><th>Act</th><th>Weight</th><th>Teaching</th></tr>')
for r in q("SELECT * FROM conscience_weights ORDER BY source_type, source_id"):
    w(f'<tr><td>{e(r["source_id"])} <span style="color:#8a7558">({e(r["source_type"])})</span></td>'
      f'<td>{e(r["act"])}</td><td class="num">&times;{r["multiplier"]}</td><td>{e(r["note"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ XII VIOLENCE
chapter("XII","The Practice of Violence","Time, targeting, and consequence.")
w('<h2>The Cost of Actions in Seconds</h2>')
w('<p>Combat is not turn-based. Everything takes the time it takes, and an opponent is doing something else meanwhile.</p>')
w('<table><tr><th>Action</th><th>Seconds</th><th>Note</th></tr>')
for r in q("SELECT * FROM action_costs ORDER BY seconds"):
    w(f'<tr><td><b>{e(r["action"].replace("_"," "))}</b></td><td class="num">{r["seconds"]}</td><td>{e(r["note"])}</td></tr>')
w('</table><h2>Called Shots</h2><table><tr><th>Zone</th><th>Region</th><th>DC</th><th>Multiplier</th><th>Effect</th></tr>')
for r in q("SELECT * FROM hit_zones ORDER BY dc DESC"):
    w(f'<tr><td><b>{e(r["zone"])}</b></td><td>{e(r["region"])}</td><td class="num">{r["dc"]}</td>'
      f'<td class="num">&times;{r["dmg_mult"]}</td><td>{e(r["effect"])}</td></tr>')
w('</table><h2>Adversaries</h2><table><tr><th>Adversary</th><th>HP</th><th>Attack</th><th>Damage</th><th>Armour</th><th>Morale</th><th>Conduct</th></tr>')
for r in q("SELECT * FROM enemies"):
    w(f'<tr><td><b>{e(r["name"])}</b></td><td class="num">{r["hp"]}</td><td class="num">{e(r["attack"])}</td>'
      f'<td>{e(r["dmg"])}</td><td class="num">{r["armour"]}</td><td class="num">{r["morale"]}</td><td>{e(r["tactics"])}</td></tr>')
w('</table><h2>Conditions</h2><table><tr><th>Condition</th><th>Effect</th><th>Duration</th><th>Remedy</th></tr>')
for r in q("SELECT * FROM conditions"):
    w(f'<tr><td><b>{e(r["name"])}</b></td><td>{e(r["effect"])}</td><td>{e(r["duration"])}</td><td>{e(r["cure"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ XIII PERSONS
chapter("XIII","Persons of Record","Those whose names the registry keeps.")
w('<table><tr><th>Name</th><th>Status</th><th>Where</th><th>Note</th></tr>')
for r in q("SELECT * FROM npcs"):
    w(f'<tr><td><b>{e(r["name"])}</b></td><td>{e(r["status"])}</td>'
      f'<td>{e(r["loc"])}{" &mdash; " + e(r["loc_detail"]) if "loc_detail" in r.keys() and r["loc_detail"] else ""}</td>'
      f'<td>{e(r["note"])}</td></tr>')
w('</table>')
w('<h2>Rumours in Circulation</h2><table><tr><th>Heard from</th><th>Report</th><th>Standing</th></tr>')
for r in q("SELECT * FROM rumors"):
    w(f'<tr><td>{e(r["source"])}</td><td>{e(r["text"])}</td><td>{e(r["truth"])}</td></tr>')
w('</table>')

# ------------------------------------------------------------------ XIV GLOSSARY
chapter("XIV","Glossary")
cur = None
for r in q("SELECT * FROM terms ORDER BY category, term"):
    if r["category"] != cur:
        cur = r["category"]; w(f'<h2>{e(cur.title())}</h2>')
    w(f'<div class="entry"><span class="name">{e(r["term"])}.</span> {e(r["definition"])}</div>')

# ------------------------------------------------------------------ XV CHARACTER AND SKILLS
chapter("XV", "Character, Skills and Resolution",
        "What a person can do, what governs the attempt, and how practice becomes expertise.")
w('<h2>Attributes</h2><p>Attributes describe the body and mind that exist in this world. '
  'Every skill names exactly one governing attribute; identity, wounds, survival and scene '
  'conditions then modify the attempt without replacing that foundation.</p>')
w('<table><tr><th>Attribute</th><th>Current score</th><th>Modifier</th></tr>')
for r in q("SELECT * FROM attributes ORDER BY attr"):
    score = int(r["score"]); mod = (score - 10) // 2
    w(f'<tr><td><b>{e(r["attr"].replace("_", " ").title())}</b></td>'
      f'<td class="num">{score}</td><td class="num">{mod:+d}</td></tr>')
w('</table><h2>Skills and Practice</h2>')
w('<p>Skills are uncapped. A consequential committed use earns experience whether it succeeds '
  'or fails. A player-created skill can enter canon during the same committed turn; the engine '
  'assigns only a real character attribute and creates its rank and experience records atomically.</p>')
w('<table><tr><th>Skill</th><th>Attribute</th><th>Rank</th><th>Practice</th><th>Example difficulties</th></tr>')
for r in q("""SELECT s.*,COALESCE(sr.rank,0) rank,COALESCE(se.xp,0) xp
              FROM skills s LEFT JOIN skill_ranks sr ON sr.skill=s.id
              LEFT JOIN skill_experience se ON se.skill=s.id ORDER BY s.id"""):
    w(f'<tr><td><b>{e(r["id"].replace("_", " ").title())}</b><br>{e(r["description"])}</td>'
      f'<td>{e(r["attr"].replace("_", " "))}</td><td class="num">{r["rank"]}</td>'
      f'<td class="num">{r["xp"]} XP</td><td>{e(r["example_dcs"])}</td></tr>')
w('</table><h2>Freedom and Consequence</h2>')
w('<div class="box"><div class="h">Every action is allowable</div><p>A player may attempt '
  'anything, including acts that are reckless, cruel, self-destructive or physically impossible. '
  'Permission to attempt is not permission to dictate the result. Physics does not yield to a '
  'natural twenty; ignorance does not become expertise; severe bodily outcomes pass through the '
  'anatomy and wound engines before the narrator describes them.</p></div>')

# ------------------------------------------------------------------ XVI COMPLETE REGISTRY
chapter("XVI", "Complete Registry",
        "Every table and every canonical record, presented as a searchable technical appendix.")
table_names = [r[0] for r in q("""SELECT name FROM sqlite_master WHERE type='table'
                                AND name NOT LIKE 'sqlite_%' ORDER BY name""")]
w(f'<p>This edition indexes <b>{len(table_names)} tables</b>. Each section gives its fields and '
  'complete current contents; empty tables remain listed so absence is visible rather than silent.</p>')
index_entries = []
for table_name in table_names:
    safe_name = ''.join(ch if ch.isalnum() or ch == '_' else '_' for ch in table_name)
    columns = [dict(name=r[1], type=r[2] or "TEXT", pk=bool(r[5]))
               for r in q(f'PRAGMA table_info("{table_name}")')]
    records = q(f'SELECT * FROM "{table_name}"').fetchall()
    title = table_name.replace('_', ' ').title()
    w(f'<section class="registry-section" id="table-{safe_name}" data-search="{e(title.lower())}">')
    w(f'<h2>{e(title)} <span class="muted">({len(records)} records)</span></h2>')
    field_text = '; '.join(f'{c["name"]} ({c["type"]}{", primary key" if c["pk"] else ""})'
                          for c in columns)
    w(f'<p class="lead">Canonical {e(title.lower())} registry. Fields: {e(field_text)}.</p>')
    if records:
        w('<table class="registry-table"><thead><tr>' +
          ''.join(f'<th>{e(c["name"].replace("_", " "))}</th>' for c in columns) +
          '</tr></thead><tbody>')
        for number, record in enumerate(records, 1):
            row_id = f'table-{safe_name}-row-{number}'
            w(f'<tr id="{row_id}">' + ''.join(f'<td>{e(record[c["name"]])}</td>' for c in columns) + '</tr>')
            values = [str(record[c["name"]]).strip() for c in columns
                      if record[c["name"]] not in (None, "")]
            label = next((v for v in values if not v.lstrip('-').replace('.', '', 1).isdigit()),
                         f'{title} record {number}')
            index_entries.append((label, title, row_id))
        w('</tbody></table>')
    else:
        w('<p class="muted">No current records.</p>')
    w('</section>')

# ------------------------------------------------------------------ XVII INDEX
chapter("XVII", "Alphabetical Index",
        "Names, concepts and records point directly to their authoritative registry entry.")
letters = sorted({label[0].upper() if label and label[0].isalpha() else '#'
                  for label, _, _ in index_entries})
w('<nav class="alpha-nav" aria-label="Index letters">' +
  ''.join(f'<a href="#index-{e(letter)}">{e(letter)}</a>' for letter in letters) + '</nav>')
for letter in letters:
    w(f'<h2 id="index-{e(letter)}">{e(letter)}</h2><div class="index-list">')
    entries = sorted((item for item in index_entries
                      if (item[0][0].upper() if item[0] and item[0][0].isalpha() else '#') == letter),
                     key=lambda item: (item[0].casefold(), item[1]))
    for label, source, anchor in entries:
        w(f'<div><a href="#{e(anchor)}">{e(label)}</a> <span class="muted">— {e(source)}</span></div>')
    w('</div>')

w('<p class="imprint" style="margin-top:36px">Compiled from the Guild registry. '
  f'{sum(q(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0] for t in q("SELECT name FROM sqlite_master WHERE type=\'table\' AND name NOT LIKE \'sqlite_%\'"))} records.</p>')
w('</div>')

tools = ('<nav class="reader-tools" aria-label="Reader tools"><label for="registry-search">Find</label>'
         '<input id="registry-search" type="search" placeholder="Filter registry sections" '
         'aria-label="Filter registry sections"><a href="#chapter-i">Contents</a></nav>')
script = """<script>
const search=document.getElementById('registry-search');
if(search){search.addEventListener('input',()=>{const term=search.value.trim().toLowerCase();
document.querySelectorAll('.registry-section').forEach(section=>{
section.hidden=Boolean(term)&&!section.textContent.toLowerCase().includes(term);});});}
</script>"""
doc = ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
       "<meta name='viewport' content='width=device-width,initial-scale=1'>"
       "<title>The Wandering Age - Encyclopedia</title>"
       f"<style>{CSS}</style></head><body>{tools}{''.join(P)}{script}</body></html>")
from wandering_age.paths import BOOK_DIR
import os as _os
_html=_os.path.join(BOOK_DIR,"wandering_age_encyclopedia.html")
open(_html,"w",encoding="utf-8").write(doc)
print(f"wrote {_html} ({len(doc):,} chars)")

if "--html" not in sys.argv:
    try:
        from weasyprint import HTML
        _pdf=_os.path.join(BOOK_DIR,"wandering_age_encyclopedia.pdf")
        HTML(string=doc).write_pdf(_pdf)
        print(f"wrote {_pdf} ({_os.path.getsize(_pdf):,} bytes)")
    except Exception as ex:
        print("PDF step skipped:", ex)

    try:
        from ebooklib import epub
        import re as _re
        _epub = _os.path.join(BOOK_DIR, "wandering_age_encyclopedia.epub")
        body = doc[doc.index('<div class="book">'):doc.rindex('</body>')]
        css_txt = doc[doc.index('<style>') + 7:doc.index('</style>')]
        book = epub.EpubBook()
        book.set_identifier('wandering-age-2677'); book.set_title('The Wandering Age')
        book.set_language('en'); book.add_author('The Chartist Guild')
        style = epub.EpubItem(uid="style", file_name="style.css",
                              media_type="text/css", content=css_txt)
        book.add_item(style)
        parts = _re.split(r'(?=<h1[^>]*><span class="chapno")', body)
        chapters = []
        front = epub.EpubHtml(title='Front Matter', file_name='front.xhtml', lang='en')
        front.content = parts[0] + '</div>'; front.add_item(style)
        book.add_item(front); chapters.append(front)
        for i, p in enumerate(parts[1:], 1):
            m = _re.search(r'<br>([^<]+)</h1>', p)
            title = m.group(1).strip() if m else f'Chapter {i}'
            ch = epub.EpubHtml(title=title, file_name=f'ch{i:02d}.xhtml', lang='en')
            ch.content = p + '</div>'; ch.add_item(style)
            book.add_item(ch); chapters.append(ch)
        book.toc = tuple(chapters)
        book.add_item(epub.EpubNcx()); book.add_item(epub.EpubNav())
        book.spine = ['nav'] + chapters
        epub.write_epub(_epub, book)
        print(f"wrote {_epub} ({_os.path.getsize(_epub):,} bytes)")
    except Exception as ex:
        print("EPUB step skipped:", ex)

con.close()
