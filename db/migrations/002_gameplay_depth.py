#!/usr/bin/env python3
"""Expansion 2.0 - broadens and deepens every system, then normalises references."""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB   # honours --db and WANDERING_AGE_DB
con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
-- ============ WORLD DEPTH ============
CREATE TABLE IF NOT EXISTS regions(
  id TEXT PRIMARY KEY, name TEXT, terrain TEXT, hazard TEXT, travel_note TEXT, lore TEXT);
CREATE TABLE IF NOT EXISTS routes(
  origin TEXT, dest TEXT, days INTEGER, min_speed INTEGER, hazard TEXT, note TEXT,
  PRIMARY KEY(origin,dest));
CREATE TABLE IF NOT EXISTS weather(
  d20_lo INTEGER, d20_hi INTEGER, season TEXT, name TEXT, effect TEXT);

-- ============ COMBAT DEPTH ============
CREATE TABLE IF NOT EXISTS hit_zones(
  zone TEXT PRIMARY KEY, region TEXT, dc INTEGER, dmg_mult REAL, effect TEXT, condition TEXT);
CREATE TABLE IF NOT EXISTS conditions(
  id TEXT PRIMARY KEY, name TEXT, severity TEXT, effect TEXT, duration TEXT, cure TEXT);
CREATE TABLE IF NOT EXISTS active_conditions(
  condition TEXT PRIMARY KEY REFERENCES conditions(id), day_applied INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS enemies(
  id TEXT PRIMARY KEY, name TEXT, hp INTEGER, attack TEXT, dmg TEXT, armour INTEGER,
  morale INTEGER, tactics TEXT, faction TEXT);

-- ============ CHARACTER DEPTH ============
CREATE TABLE IF NOT EXISTS skills(
  id TEXT PRIMARY KEY, attr TEXT, description TEXT, example_dcs TEXT);
CREATE TABLE IF NOT EXISTS skill_ranks(skill TEXT PRIMARY KEY REFERENCES skills(id), rank INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS progression(
  level INTEGER PRIMARY KEY, xp_needed INTEGER, benefit TEXT);
CREATE TABLE IF NOT EXISTS traits(
  id TEXT PRIMARY KEY, name TEXT, effect TEXT, drawback TEXT);
CREATE TABLE IF NOT EXISTS ghosts(
  id TEXT PRIMARY KEY, npc_id TEXT, intensity INTEGER, manifestation TEXT, quieted_by TEXT);

-- ============ ECONOMY DEPTH ============
CREATE TABLE IF NOT EXISTS markets(
  location TEXT, item TEXT, stock TEXT, price_mod REAL, note TEXT, PRIMARY KEY(location,item));
CREATE TABLE IF NOT EXISTS contracts(
  id TEXT PRIMARY KEY, giver TEXT, location TEXT, faction TEXT, pay_omega TEXT,
  risk TEXT, description TEXT, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS repairs(
  id TEXT PRIMARY KEY, target TEXT, needs TEXT, dc INTEGER, time TEXT, omega TEXT);
CREATE TABLE IF NOT EXISTS rep_tiers(
  lo INTEGER, hi INTEGER, name TEXT, effect TEXT);

-- ============ NARRATIVE DEPTH ============
CREATE TABLE IF NOT EXISTS rumors(
  id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, truth TEXT, text TEXT, leads_to TEXT);
CREATE TABLE IF NOT EXISTS arc_beats(
  act INTEGER, beat TEXT, trigger TEXT, status TEXT DEFAULT 'pending');
""")

# ---------------- REGIONS ----------------
c.executemany("INSERT OR REPLACE INTO regions VALUES(?,?,?,?,?,?)", [
("ashflats","The Ash Flats","open grey plain, dust dunes","storms, tread-lines, gleaner bands",
 "Speed I rigs cross in 6 days, speed V in 2. No cover anywhere.",
 "The main road of the Haul. Everything that walks crosses it eventually, which is why everything that hunts waits there."),
("the_throat","The Throat","canyon, 400ft walls, one road","Cragmaw grinds through at dusk; rockfall",
 "Impassable while a Devourer is in it. The only place a city slows enough to board.",
 "Gleaners have jumped the intake-cranes here for eighty years. Roughly one in four makes it aboard alive."),
("stillfields","The Stillfields","dead cities, wreck-forest, ash bogs","haunting, structural collapse, no charts",
 "Treads bog. Striders and walkers only. Add 50% travel time.",
 "Dozens of stopped cities, all corpses. Storms here have measurably weakened over sixty years, which is the Rooted's whole argument."),
("sorrow_dunes","The Sorrow Dunes","migrating sand mountains","burial, disorientation, vein-shimmer",
 "Only legged and segmented gaits cross reliably. Wheels sink.",
 "The dunes move faster than some cities. Charts of them expire in weeks."),
("cloudsea","The Cloud-Sea","permanent cloud layer","pirates, storm-cells, falling",
 "Airships only. Trade-lanes are policed near holds and lawless between them.",
 "Above the ash, below the sun. The only clean air most people will ever breathe belongs to somebody else."),
("drowned_coast","The Drowned Coast","flooded ruins, shallow sea","tides, rot, pressure",
 "Flotillas and barges. Ground rigs must go around.",
 "Where the old coastal cities went under. The deep-holds are beneath it and will not discuss what else is."),
("brass_meridian","The Brass Meridian","the great circular trade route","everything, concentrated",
 "The busiest ground in the world. Patrols, tolls, and predators.",
 "Not a place so much as a path: the annual circuit the megacities walk chasing the vein migration."),
])

c.executemany("INSERT OR REPLACE INTO routes VALUES(?,?,?,?,?,?)", [
("ashflats","the_throat",2,1,"Cragmaw's advance","Timed: the canyon is only passable between city-passes."),
("ashflats","gutterlight",3,1,"clan raiders","Well-travelled. Reaver toll of 10 Omega is customary."),
("ashflats","stillfields",4,3,"bogs, no charts","Wheeled rigs turn back. Chartists sell no maps of it."),
("gutterlight","brass_meridian",2,1,"patrols","Guild checkpoints; contraband risk."),
("the_throat","cragmaw",0,0,"the intake","Boarding only, at dusk, by crane. DC 17."),
("drowned_coast","saltmother",1,2,"tides","Barge or flotilla ferry, 15 Omega."),
("saltmother","vellglass_deep",2,2,"pressure","Lock-spire descent. Undersea permission required."),
("cloudsea","nimbushold",1,4,"pirates","Airship lane, tithe post at the approach."),
])

c.executemany("INSERT OR REPLACE INTO weather VALUES(?,?,?,?,?)", [
(1,6,"any","Clear ash-haze","No effect. Visibility good; you can be seen too."),
(7,10,"any","Grit wind","-2 Perception. Filters foul at double rate."),
(11,13,"any","Dust squall","-4 ranged attacks. Tracking impossible."),
(14,16,"storm","Ash-storm","Shelter or take 1d6/hour. Rigs need DC 12 handling checks."),
(17,18,"storm","Black-fall","Heavy toxic ash. Filters last 6h. Travel halved."),
(19,19,"any","Vein-shimmer","An aether seam surfaces nearby. Chart value 50-200 Omega; also attracts cities."),
(20,20,"storm","The Scour","Continent-scale storm front. Everything shelters or dies. Cities change course."),
])

# ---------------- COMBAT ----------------
c.executemany("INSERT OR REPLACE INTO hit_zones VALUES(?,?,?,?,?,?)", [
("throat","head",17,2.0,"Lethal: target dies in 1d3 rounds unless treated","bleeding_out"),
("eye","head",18,1.5,"Blinded on that side; -4 to all their rolls","blinded"),
("temple","head",15,1.75,"Concussion: they lose their next action","concussed"),
("jaw","head",13,1.25,"Dazed: -2 their next two rounds",None),
("heart","torso",16,2.0,"Lethal if it penetrates armour","bleeding_out"),
("ribs","torso",12,1.25,"Cracked ribs: -2 their physical actions","broken_ribs"),
("gut","torso",10,1.0,"Winded and staggered back one step",None),
("weapon_hand","limb",13,0.75,"Disarmed; weapon falls within reach of both",None),
("knee","limb",13,1.0,"Mobility kill: they cannot close or flee","crippled_leg"),
("shoulder","limb",12,0.75,"Aim spoiled: -3 their ranged for the fight",None),
("foot","limb",11,0.5,"Pinned in place one round",None),
("centre_mass","torso",9,1.0,"Standard hit, no rider effect",None),
])

c.executemany("INSERT OR REPLACE INTO conditions VALUES(?,?,?,?,?,?)", [
("bleeding","Bleeding","moderate","Lose 1 HP per scene until bound","until treated","DC 11 first aid or bandages"),
("bleeding_out","Bleeding out","critical","Lose 1d3 HP per round; unconscious at 0","1d3 rounds","DC 15 first aid within the window"),
("broken_ribs","Broken ribs","moderate","-2 to all physical actions","2 weeks","rest, or DC 13 surgery"),
("crippled_leg","Crippled leg","severe","Speed halved; cannot run or climb","4 weeks","splint plus rest, DC 14"),
("concussed","Concussed","moderate","-2 Perception and Intelligence; sanity checks at -2","3 days","rest"),
("blinded","Blinded (one eye)","severe","-4 ranged permanently unless treated","permanent","deep-hold surgery, 400 Omega"),
("infection","Infection","severe","-1 HP per day, spreading","until treated","antiseptic, DC 13; Ashlands wounds foul fast"),
("aether_burn","Aether burn","moderate","-2 Aetheric Affinity; hallucinations worsen","1 week","rest away from live cores"),
("filter_failure","Filter failure","critical","1d6 HP per hour in Ashlands air","immediate","fresh filter, 5 Omega"),
("exhaustion","Exhaustion","moderate","-2 everything; no sanity recovery","until 8h rest","sleep"),
("pain_immune","Pain immunity","special","Wounds tracked silently; you learn of them by blood alone","while drugged","wears off in 1d4 hours"),
("hunted","Hunted","narrative","A faction actively tracks you; encounter table skews hostile","until resolved","lose them, or settle it"),
])

c.executemany("INSERT OR REPLACE INTO enemies VALUES(?,?,?,?,?,?,?,?,?)", [
("gleaner","Gleaner scavenger",10,"+2","1d6 scrap-hook",0,8,"Fights for salvage, not honour. Flees at half strength.","cinderkin"),
("clan_reaver","Clan reaver",16,"+4","2d6 slug-rifle",1,14,"Rides in pairs on road-reavers. Will pursue.","cinderkin"),
("cinderkin_elder","Cinderkin elder",22,"+5","2d6+2",2,18,"Reads ash. Coordinates the band. Does not flee.","cinderkin"),
("guild_warden","Guild dock-warden",18,"+4","2d6 pistol",2,12,"Calls for help by whistle within two rounds.","guilds"),
("technocrat_enforcer","Technocrat enforcer",26,"+6","3d6 aether-lance",3,16,"Armoured, licensed, unafraid of witnesses.","technocrats"),
("sky_corsair","Sky corsair",20,"+5","2d6 boarding axe",1,15,"Boards in threes. Takes prisoners for ransom.","sky_pirates"),
("yard_dog","Yard dog",8,"+3","1d6 bite",0,10,"Pack of 1d4+2. Gut-deck strays, half-starved.","none"),
("ash_wraith","Ash-wraith",14,"+4","1d8 and sanity -2",1,20,"Stillfields thing. May not be real. Damage is.","none"),
("press_gang","Press gang",14,"+3","1d6 club (subdual)",1,10,"Wants you alive and conscripted, not dead.","technocrats"),
])

# ---------------- CHARACTER ----------------
c.executemany("INSERT OR REPLACE INTO skills VALUES(?,?,?,?)", [
("engineering","mechanical_prowess","Repair, sabotage, and read machinery","patch a boiler 11; rebuild a core 17; sabotage undetectably 15"),
("aetherics","aetheric_affinity","Handle, sense, and coax aether","sense a fault 10; reroute a core 14; overcharge safely 18"),
("steamcraft","steam_mastery","Pressure systems, boilers, tread-gear","raise steam fast 11; tread repair 13; overpressure a rig 16"),
("scavenge","perception","Find worth in wreckage","spot salvage 10; find the hidden cache 14; identify a relic 16"),
("survival","endurance","Ash, filters, water, shelter","find shelter 11; ration filters 12; cross a storm 16"),
("stealth","agility","Move unseen, unheard","cross open ash 13; board a moving rig 15; slip a dock watch 14"),
("negotiate","intelligence","Trade, persuade, contract","haggle 11; talk past a warden 14; broker a faction deal 17"),
("intimidate","strength","Force compliance by threat","cow a scavenger 10; break a witness 14; face down a reaver 16"),
("gunplay","perception","Firearms and harpoons","standard shot 9; called zone see hit_zones; snap shot 14"),
("brawl","strength","Blades, fists, boarding","standard 10; disarm 13; grapple 12"),
("piloting","agility","Ground rigs, skiffs, airships","normal handling 9; storm handling 14; ram accurately 12"),
("medicine","intelligence","Wounds, infection, filters","bind bleeding 11; set a bone 14; treat infection 13"),
("lore_reading","intelligence","Charts, relics, pre-Sundering script","read a chart 10; date a relic 14; decipher old script 17"),
])
c.executemany("INSERT OR IGNORE INTO skill_ranks(skill,rank) VALUES(?,?)", [
("engineering",2),("aetherics",2),("steamcraft",1),("scavenge",1),("survival",1),
("stealth",0),("negotiate",0),("intimidate",1),("gunplay",1),("brawl",0),
("piloting",1),("medicine",0),("lore_reading",0)])

c.executemany("INSERT OR REPLACE INTO progression VALUES(?,?,?)", [
(1,0,"Starting character."),
(2,10,"+1 skill rank; +2 max HP."),
(3,25,"+1 attribute point; +1 skill rank."),
(4,45,"New trait; +2 max HP."),
(5,70,"+1 attribute point; +1 skill rank; sanity floor rises by 5."),
(6,100,"Mastery: one skill may be rolled twice, keep the better."),
])

c.executemany("INSERT OR REPLACE INTO traits VALUES(?,?,?,?)", [
("technomancer","Technomancer","Touch a live core to learn its condition and often its history","Aether exposure costs 1 sanity per use"),
("iron_will","Iron Will","+3 to resist madness and intimidation","None"),
("enhanced_reflexes","Enhanced Reflexes","+2 initiative and dodge","Jumpy: -1 on patient work"),
("stealth_master","Stealth Master","+3 stealth; ignore the first spot check","Poor at open confrontation, -1 intimidate"),
("aetheric_insight","Aetheric Insight","See vein-shimmer at distance; +2 aetherics","Migraines in storms, -1 perception then"),
("sky_raider","Sky Raider","+3 boarding and rigging","Landbound work bores you, -1 patience-based rolls"),
("mechanical_savant","Mechanical Savant","Repair at +3 and half time","Fixates: DC 12 will to abandon a broken machine"),
("pyro_engineer","Pyro Engineer","+3 with fire, fuel, and demolition","Fire spreads more than you intend, GM discretion"),
("frail_lungs","Frail lungs","(drawback trait) None","Ashlands air and long fights cost double endurance"),
])

c.executemany("INSERT OR REPLACE INTO ghosts VALUES(?,?,?,?,?)", [
("ghost_wick","wick",3,"A boy-sized smudge of grey at the edge of vision; sometimes his voice in other people's mouths",
 "Acts of mercy toward children; confession; returning what was taken"),
("ghost_gleaners","cinderkin_clan",2,"Three masked figures pacing your vehicle, never closer, never gone",
 "Settling the blood-debt, or dying"),
])

# ---------------- ECONOMY ----------------
c.executemany("INSERT OR REPLACE INTO rep_tiers VALUES(?,?,?,?)", [
(50,100,"Sworn","Sanctuary, contracts, and aid on request"),
(20,49,"Trusted","Better prices, quiet favours"),
(-19,19,"Neutral","Ordinary dealing"),
(-49,-20,"Marked","Watched, overcharged, refused sensitive work"),
(-99,-50,"Enemy","Attacked on sight in their territory"),
(-100,-100,"Blood-feud","Actively hunted; they will spend lives on it"),
])

c.executemany("INSERT OR REPLACE INTO markets VALUES(?,?,?,?,?)", [
("gutterlight","rebreather_filter","plentiful",1.0,"Everyone sells these"),
("gutterlight","slug_round","plentiful",0.9,"Cheap; nobody asks"),
("gutterlight","ashlands_chart","scarce",1.4,"Unlicensed. Illegal. Available."),
("gutterlight","aether_cell","common",1.2,"Grey-market, sometimes half-charged"),
("gutterlight","dust_crawler","occasional",0.9,"Stolen rigs, repainted"),
("nimbushold","rebreather_filter","plentiful",1.3,"Dock-law pricing"),
("nimbushold","aether_skiff","occasional",1.0,"Legitimate sale, papers required"),
("nimbushold","freighter_passage_leg","plentiful",1.0,"Scheduled lanes"),
("ironhaven","revolver","common",1.1,"Guild-proofed and stamped"),
("ironhaven","rifle","common",1.1,"Licence required"),
("saltmother","pressure_pearl","common",1.0,"The only reliable source"),
("saltmother","skute","rare",1.2,"Smugglers' boats, sold quietly"),
])

c.executemany("INSERT OR REPLACE INTO contracts VALUES(?,?,?,?,?,?,?,?)", [
("filter_run","Factor Harrow","gutterlight","guilds","120","low",
 "Carry a sealed crate of filters to Ashet. Do not open it. It is not filters.","open"),
("throat_guide","Cinderkin defector","the_throat","none","300","lethal",
 "Guide a party to the intake-cranes and get them aboard Cragmaw at dusk.","open"),
("vein_survey","Deepdelve factor","ashflats","guilds","200 + finder's share","moderate",
 "Fix the position of a migrating seam and bring back a signed chart.","open"),
("engine_berth","Kestrel's Gape","kestrels_gape","none","12/shift + berth","low",
 "Steady engine work. No papers checked. A place to disappear into.","open"),
("pilgrim_escort","Rooted preacher","stillfields","rooted","150 + their gratitude","high",
 "Escort pilgrims into the Stillfields hunting Rootstead. Bring them back.","open"),
("relic_lift","Anonymous","sunken_ophir","undersea","800","lethal",
 "Enter the breached dome. Retrieve a sealed case. Ask nothing about the contents.","open"),
])

c.executemany("INSERT OR REPLACE INTO repairs VALUES(?,?,?,?,?,?)", [
("patch_hull","vehicle","scrap plate, torch",11,"2 hours","20"),
("rebuild_tread","vehicle","tread links, tools",13,"6 hours","60"),
("core_tune","vehicle","aether cell",14,"1 hour","40"),
("weapon_service","weapon","oil, spares",10,"1 hour","10"),
("filter_rebuild","gear","char, cloth",12,"1 hour","2"),
("field_surgery","self","antiseptic, blade",14,"1 hour","30"),
])

# ---------------- NARRATIVE ----------------
c.executemany("INSERT INTO rumors(source,truth,text,leads_to) VALUES(?,?,?,?)", [
("Gutterlight tavern","true","Cragmaw's course has bent south. Something is drawing it.","cinderlark_saboteur"),
("Gutterlight tavern","false","The Cinderkin have already found the sky-man who burned their wreck-field.","cinderkin_feud"),
("Dock rigger, Nimbushold","true","Captain Vell is putting out word about a deserter engineer.","cinderlark_saboteur"),
("Rooted preacher","unproven","A pilgrim came back from the Stillfields with soil that grows things.","rootstead_myth"),
("Deepdelve miner","true","The Auger is buying deep-ash charts at four times Chartist rate.","wyrm_charter"),
("Flotilla trader","unproven","Pearlgate has stopped answering at the appointed hours.","the_deep_silence"),
("Drunk stoker","false","There is a vein under the Stillfields big enough to end the Haul.","rootstead_myth"),
])

c.executemany("INSERT INTO arc_beats VALUES(?,?,?,?)", [
(1,"The Cinderlark's core is sabotaged mid-crossing","opening","complete"),
(1,"Abandon ship or save it","player choice","complete"),
(2,"First blood in the ash; the Cinderkin debt is incurred","killing gleaners","complete"),
(2,"Wick's mercy and the player's answer to it","player choice","complete"),
(2,"Tallow Run is devoured; the airship escapes","arrival at the port","complete"),
(3,"Survive Cragmaw's passage","current","active"),
(3,"Reach shelter: Gutterlight, the Throat, or a berth","travel","pending"),
(3,"The Cinderkin clock expires and the feud finds you","day 7","pending"),
(3,"The saboteur's face resurfaces on the Meridian","investigation","pending"),
(4,"Earn, steal, or crew a hull to the sky","endgame","pending"),
(4,"Settle the ghosts or be ruled by them","sanity band at climax","pending"),
])
con.commit()

# ---------------- NORMALISE / REPAIR REFERENCES ----------------
fixes = 0
# align city faction names to faction ids where possible
m = {"Technocrat":"technocrats","Guild":"guilds","Anarchist":"rooted","Rooted":"rooted",
     "Sky Pirate":"sky_pirates","Undersea":"undersea","Merchant":"guilds",
     "Technocrat debt":"technocrats","Undersea-friendly":"undersea","contested":"none","free":"none"}
for old,new in m.items():
    n = c.execute("UPDATE cities SET faction=? WHERE faction=?", (new, old)).rowcount
    fixes += n
# make faction relations symmetric
for r in c.execute("SELECT a,b,rel FROM faction_rel").fetchall():
    if not c.execute("SELECT 1 FROM faction_rel WHERE a=? AND b=?", (r[1], r[0])).fetchone():
        if c.execute("SELECT 1 FROM factions WHERE id=?", (r[1],)).fetchone():
            c.execute("INSERT INTO faction_rel VALUES(?,?,?)", (r[1], r[0], r[2])); fixes += 1
# drop relations pointing at non-existent factions
c.execute("DELETE FROM faction_rel WHERE b NOT IN (SELECT id FROM factions)")
# set player_rep from the live cinderkin feud, keep tiers consistent
con.commit()
print("expansion applied; reference fixes:", fixes)
n = sum(c.execute(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0]
        for t in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
print("tables:", c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0], "rows:", n)
con.close()
