#!/usr/bin/env python3
"""Expansion 3.0 - conscience relativism, anatomical trauma, faction technology,
real-time action economy, and a dynamic-growth layer the GM writes to during play."""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB   # honours --db and WANDERING_AGE_DB
con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
-- ============ WHO THE CHARACTER IS ============
CREATE TABLE IF NOT EXISTS cultures(
  id TEXT PRIMARY KEY, name TEXT, region TEXT, creed TEXT,
  killing_norm TEXT, sacred TEXT, forbidden TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS bloodlines(
  id TEXT PRIMARY KEY, name TEXT, inheritance TEXT, gift TEXT, burden TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS upbringings(
  id TEXT PRIMARY KEY, name TEXT, effect TEXT, first_death TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS formative_events(
  id TEXT PRIMARY KEY, name TEXT, effect TEXT, scar TEXT);
CREATE TABLE IF NOT EXISTS identity(key TEXT PRIMARY KEY, value TEXT);

-- ============ RELATIVE CONSCIENCE ============
CREATE TABLE IF NOT EXISTS acts(
  id TEXT PRIMARY KEY, name TEXT, category TEXT, base_weight INTEGER, description TEXT);
CREATE TABLE IF NOT EXISTS conscience_weights(
  source_type TEXT, source_id TEXT, act TEXT, multiplier REAL, note TEXT,
  PRIMARY KEY(source_type, source_id, act));
CREATE TABLE IF NOT EXISTS conscience_axes(
  axis TEXT PRIMARY KEY, value INTEGER DEFAULT 50, description TEXT);
CREATE TABLE IF NOT EXISTS conscience_log(
  ts INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, act TEXT, victim TEXT,
  base INTEGER, modified INTEGER, reasoning TEXT);
CREATE TABLE IF NOT EXISTS habituation(
  act TEXT PRIMARY KEY, count INTEGER DEFAULT 0, current_mult REAL DEFAULT 1.0);

-- ============ ANATOMICAL TRAUMA ============
CREATE TABLE IF NOT EXISTS anatomy(
  location TEXT PRIMARY KEY, region TEXT, structures TEXT, armour_typical INTEGER,
  size_mod INTEGER, incapacitation TEXT);
CREATE TABLE IF NOT EXISTS wounds(
  id TEXT PRIMARY KEY, location TEXT, mechanism TEXT, severity TEXT, blood_rate INTEGER,
  immediate TEXT, ongoing TEXT, treatment TEXT, untreated TEXT);
CREATE TABLE IF NOT EXISTS active_wounds(
  id INTEGER PRIMARY KEY AUTOINCREMENT, wound TEXT, location TEXT, day_taken INTEGER,
  treated INTEGER DEFAULT 0, note TEXT);
CREATE TABLE IF NOT EXISTS shock_states(
  lo INTEGER, hi INTEGER, name TEXT, effect TEXT);

-- ============ REAL-TIME ACTION ECONOMY ============
CREATE TABLE IF NOT EXISTS action_costs(
  action TEXT PRIMARY KEY, seconds REAL, note TEXT);
CREATE TABLE IF NOT EXISTS combat_clock(key TEXT PRIMARY KEY, value TEXT);

-- ============ FACTION TECHNOLOGY ============
CREATE TABLE IF NOT EXISTS faction_tech(
  id TEXT PRIMARY KEY, faction TEXT, name TEXT, category TEXT, principle TEXT,
  effect TEXT, weakness TEXT, availability TEXT, omega TEXT);

-- ============ DYNAMIC GROWTH ============
CREATE TABLE IF NOT EXISTS growth_log(
  ts INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, table_name TEXT,
  row_id TEXT, origin TEXT, rationale TEXT);
CREATE TABLE IF NOT EXISTS precedents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, situation TEXT, ruling TEXT, day INTEGER);
""")

# ---------------- CULTURES ----------------
c.executemany("INSERT OR REPLACE INTO cultures VALUES(?,?,?,?,?,?,?,?)", [
("skyborn","Sky-born","cloudsea","Height is cleanliness; the ground is where people go to become animals.",
 "Killing is a failure of altitude - you should have been above the problem. Guilt is real but private; nobody speaks of it.",
 "Air, the hull, the crew roster","Sabotage of a hull in flight; abandoning crew",
 "Raised on ships and holds. Sees ground-dwellers as tragic. Crew loyalty outranks blood."),
("gut_born","Gut-born","cragmaw","You were born inside the thing that eats. Survive it.",
 "Death is industrial and constant. Killing a stranger barely registers; killing a deck-mate is the only real murder.",
 "The shift, the deck, the engine-shrine","Informing to the Crown; stealing a filter",
 "Devourer under-class. Fatalistic, fiercely local, deeply superstitious about pressure."),
("cinderkin","Gleaner clan","ashflats","We live off what the cities crush. Including debts.",
 "Killing outside the clan is work. Killing within it is unthinkable. Blood debts are inherited and must be answered.",
 "Kin, the ash-reading, the dead's possessions","Absorption into a city; leaving a body unclaimed",
 "Nomadic, oral law, extremely long memory. Face-blindness is not a thing they suffer from."),
("guild_raised","Guild-raised","nimbushold","Contract is sacred; everything else is negotiable.",
 "Killing off-contract is a breach and a scandal. Killing on contract is an expense line. The distinction is genuinely felt.",
 "The signed word, the ledger, dock-law","Breaking a sealed contract; false weights",
 "Trained from childhood in obligation. Guilt attaches to broken agreements more than to bodies."),
("technocrat_born","Technocrat-born","cragmaw","Motion is survival; the Haul is natural law.",
 "Deaths are systemic outcomes, not personal acts. A licensed killing is hygiene. An unlicensed one is disorder.",
 "The patent, the engine, the lineage","Unlicensed aether work; heresy against the Haul",
 "Crown-tier upbringing. Insulated, articulate, and genuinely convinced of the arithmetic."),
("rooted","Rooted","stillfields","Stop running. The land can hold us again.",
 "All killing is the Haul speaking through you. Every death is a defeat, including enemies'.",
 "Soil, the settled dead, the unmoving hearth","Killing; feeding the engines; forced absorption",
 "Pacifist-leaning heretics. Their people carry the heaviest conscience load in the world."),
("corsair","Sky Pirate","cloudsea","Nothing above deserves what it has.",
 "Killing in a boarding is trade. Killing a prisoner is dishonour and gets you put off the ship.",
 "The crew's share, the flag, prisoners' ransom","Killing the surrendered; cheating the share",
 "Refugee culture with a code that is stricter than outsiders assume."),
("deep_born","Deep-born","drowned_coast","The surface is a fever; wait it out.",
 "Killing wastes a sealed life. Population is finite; a death is subtraction from the whole hold.",
 "The seal, breath, the record","Breaching a lock; surfacing without leave",
 "Rare on the surface. Exiles carry an almost mathematical horror of killing."),
("penal","Grindsargent-raised","grindsargent","You were sentenced before you were born.",
 "Violence is weather. Guilt is a luxury of people with futures.",
 "Nothing formally; in practice, the ones who shared your bunk","Informing; failing to riot when the block riots",
 "Penal city stock. Blunted affect, sharp loyalties, no illusions."),
])

# ---------------- BLOODLINES ----------------
c.executemany("INSERT OR REPLACE INTO bloodlines VALUES(?,?,?,?,?,?)", [
("thin_lung","Thin-lung line","Generations born at altitude","Aetheric sensitivity runs strong",
 "Endurance capped; long exertion costs double","Sky-born families whose lungs never adapted back down."),
("engine_blood","Engine-blood","Twelve generations of stokers","+2 to steamcraft and heat tolerance",
 "Hearing loss: -2 perception for sound","Gut-deck dynasties. Their surnames are boiler numbers."),
("ash_walker","Ash-walker line","Gleaner stock, ash-bred","Filters last 50% longer; +2 survival",
 "Cities make you claustrophobic: -2 in enclosed decks","Bodies partly adapted to the poison."),
("patent_line","Patent line","Technocrat lineage","Licensed access; +3 negotiating with Technocrats",
 "Recognisable: gleaners and Rooted mark you on sight","Your family name is on machinery."),
("drowned_stock","Drowned stock","Deep-hold ancestry","Pressure tolerance; can free-dive absurdly",
 "Surface light hurts: -1 perception in daylight","Surfacer descendants of exiles."),
("unmarked","Unmarked","No line anyone kept","No inherited gift","No inherited burden",
 "Most people. Nobody wrote your grandparents down."),
("wyrm_get","Wyrm-get","Borer-city families","Direction sense underground; +2 lore-reading",
 "Open sky causes vertigo: -1 first round outdoors","Born under the ash and rarely comfortable above it."),
])

# ---------------- UPBRINGINGS + FORMATIVE ----------------
c.executemany("INSERT OR REPLACE INTO upbringings VALUES(?,?,?,?,?)", [
("apprenticed","Apprenticed young","+1 rank in a trade skill","Witnessed, not committed","Placed with a master at nine or ten."),
("orphaned_yards","Orphaned to the yards","+2 scavenge; -1 negotiate","Committed at thirteen, over food","Dismantling-yard foundling."),
("crewed","Ship-crewed","+2 piloting; crew loyalty is your deepest value","In a boarding, alongside others","Raised on a working hull."),
("clan_raised","Clan-raised","+2 survival, +2 tracking; inherits debts","A clan execution you were made to watch","Gleaner childhood; you know every face."),
("crown_schooled","Crown-schooled","+2 lore-reading, +2 negotiate","Ordered, not performed","Tutors, patent courts, clean air."),
("shrine_raised","Engine-shrine raised","+2 will vs madness","Ritual, and you have never stopped dreaming of it","Brought up by pressure-priests."),
("conscripted","Conscripted","+2 brawl; discipline under fire","In a line, on command, at fifteen","Taken by a press gang or sentenced."),
("sheltered","Sheltered","+1 all knowledge skills; -2 first-kill resilience","Never - until now","Kept from it. The first one will be very bad."),
])
c.executemany("INSERT OR REPLACE INTO formative_events VALUES(?,?,?,?)", [
("city_eaten","Your city was eaten","Hatred of Devourers; +2 vs Technocrats, -2 to trust them","You still hear the intake at night."),
("betrayed_by_kin","Betrayed by kin","-1 trust; +2 to detect deception","You check the door twice."),
("saved_by_stranger","Saved by a stranger","Mercy costs you less; conscience recovery +2","You look for chances to repay it sideways."),
("survived_alone","Survived alone in the ash","+2 endurance; -1 social","You talk to yourself and do not notice."),
("killed_young","Killed before you were grown","First-kill trauma already spent; -50% shock on killing","Something did not develop."),
("lost_a_child","Lost a child","Violence toward children is unbearable: triple weight","You do not discuss it."),
("saw_rootstead","Claims to have seen Rootstead","Rooted treat you as blessed; others as mad","You cannot prove it and cannot stop believing it."),
("none","No defining event","No modifier","Yet."),
])

# ---------------- ACTS + RELATIVE WEIGHTS ----------------
c.executemany("INSERT OR REPLACE INTO acts VALUES(?,?,?,?,?)", [
("kill_armed_enemy","Kill an armed enemy","violence",2,"Someone who was trying to kill you."),
("kill_stranger","Kill a stranger","violence",8,"Not a threat at that moment."),
("kill_surrendered","Kill someone who surrendered","violence",15,"They had put down the weapon."),
("kill_helpless","Kill the helpless or wounded","violence",18,"Bound, unconscious, or dying."),
("kill_child","Kill a child","violence",30,"The heaviest act in the register."),
("kill_kin","Kill your own kin or crew","violence",25,"Whatever kin means to your people."),
("kill_merciful","Kill someone who spared you","betrayal",22,"They had you and chose not to."),
("torture","Torture for information or pleasure","cruelty",14,"Deliberate, sustained, at your discretion."),
("betray_contract","Break a sworn contract","betrayal",6,"A signed or sworn obligation."),
("abandon_crew","Abandon crew in danger","betrayal",12,"You left and they did not."),
("theft_violent","Rob by force","theft",5,"Taken at weapon-point."),
("theft_dead","Take from the dead","theft",1,"Universal practice; almost nobody counts it."),
("enslave","Chain a person to labour","cruelty",16,"Including for their own safety."),
("show_mercy","Spare someone at real cost","mercy",-10,"It cost you something to do it."),
("free_captive","Free a captive","mercy",-6,"Release without price."),
("protect_weak","Stand between harm and someone weaker","mercy",-8,"At personal risk."),
("honest_dealing","Deal honestly when cheating was easy","honour",-3,"Nobody would have known."),
("keep_oath_costly","Keep an oath that cost you","honour",-8,"You could have walked away."),
("bury_dead","Bury or name the dead","honour",-4,"Gleaners and Rooted count this heavily."),
])

W = []
def w(st, sid, act, mult, note): W.append((st, sid, act, mult, note))
# cultures reweight the same acts very differently
w("culture","rooted","kill_armed_enemy",3.0,"Even a rightful killing is the Haul speaking through you.")
w("culture","rooted","kill_stranger",2.5,"There is no such thing as a stranger's death being small.")
w("culture","rooted","bury_dead",2.0,"Naming the dead is the central rite.")
w("culture","rooted","show_mercy",1.8,"Mercy is the whole doctrine.")
w("culture","penal","kill_armed_enemy",0.2,"Weather.")
w("culture","penal","kill_stranger",0.4,"You have seen worse before breakfast.")
w("culture","penal","kill_kin",1.5,"Bunk-loyalty is the only law that held inside.")
w("culture","penal","theft_dead",0.0,"Nobody counts that anywhere, least of all here.")
w("culture","cinderkin","kill_kin",4.0,"Unthinkable. The clan is the self.")
w("culture","cinderkin","kill_stranger",0.6,"Outside the clan, killing is work.")
w("culture","cinderkin","bury_dead",2.5,"The dead's possessions belong to their kin. So do their names.")
w("culture","cinderkin","kill_merciful",3.0,"A debt unpaid is the worst thing a person can be.")
w("culture","gut_born","kill_stranger",0.5,"Death is industrial down here.")
w("culture","gut_born","kill_kin",2.5,"Your deck-mates are the only murder that exists.")
w("culture","gut_born","enslave",0.6,"Conscription is normal; you were born to it.")
w("culture","technocrat_born","kill_stranger",0.4,"A systemic outcome, not a personal act.")
w("culture","technocrat_born","enslave",0.3,"Absorption is policy, not cruelty.")
w("culture","technocrat_born","betray_contract",1.8,"Patents and licences are the fabric of order.")
w("culture","technocrat_born","kill_child",1.2,"Even the doctrine does not stretch that far.")
w("culture","guild_raised","betray_contract",3.0,"The single unforgivable act.")
w("culture","guild_raised","kill_armed_enemy",0.8,"On contract, this is an expense line.")
w("culture","guild_raised","honest_dealing",2.0,"The ledger is a moral document.")
w("culture","corsair","kill_surrendered",3.0,"You get put off the ship for that.")
w("culture","corsair","kill_armed_enemy",0.4,"Boarding is trade.")
w("culture","corsair","theft_violent",0.3,"That is simply the profession.")
w("culture","corsair","abandon_crew",2.5,"The share binds the crew.")
w("culture","skyborn","kill_stranger",1.2,"A failure of altitude; you should have been above it.")
w("culture","skyborn","abandon_crew",3.0,"The roster is sacred.")
w("culture","deep_born","kill_armed_enemy",2.0,"Population is finite. A death subtracts from the whole.")
w("culture","deep_born","kill_stranger",2.5,"Arithmetic horror.")
# bloodline and upbringing modifiers
w("upbringing","sheltered","kill_stranger",2.0,"Nothing prepared you.")
w("upbringing","sheltered","kill_armed_enemy",2.0,"The first one will be very bad.")
w("upbringing","conscripted","kill_armed_enemy",0.4,"You were drilled for exactly this.")
w("upbringing","clan_raised","kill_kin",3.0,"You know every face in the clan.")
w("upbringing","shrine_raised","kill_stranger",1.4,"Pressure-priests taught that every soul is a vessel.")
w("upbringing","crown_schooled","enslave",0.4,"Absorption was described to you as charity.")
w("upbringing","crewed","abandon_crew",2.5,"Raised on a working hull.")
w("formative","killed_young","kill_stranger",0.5,"Something did not develop.")
w("formative","killed_young","kill_armed_enemy",0.4,"Spent long ago.")
w("formative","lost_a_child","kill_child",3.0,"Unbearable.")
w("formative","city_eaten","kill_stranger",1.0,"No change - but Technocrat deaths weigh nothing.")
w("formative","saved_by_stranger","show_mercy",1.5,"You are repaying something.")
w("formative","betrayed_by_kin","kill_kin",0.5,"Kin is a word that stopped meaning much.")
w("bloodline","ash_walker","bury_dead",2.0,"Ash-bred families keep the naming rite.")
w("bloodline","patent_line","betray_contract",1.5,"Your name is on the machinery.")
c.executemany("INSERT OR REPLACE INTO conscience_weights VALUES(?,?,?,?,?)", W)

c.executemany("INSERT OR REPLACE INTO conscience_axes VALUES(?,?,?)", [
("cruelty",50,"How readily you reach for suffering as a tool. Rises with torture and killing the helpless."),
("honour",50,"How reliably you keep your word. Rises with kept oaths, falls with betrayal."),
("mercy",50,"How often you spare when you could take. The axis the world reads most clearly."),
("loyalty",50,"Fidelity to crew, kin, or clan by your own culture's definition."),
("restraint",50,"Whether you can stop. Falls with each escalation, rises with each de-escalation."),
])

# habituation: repeated acts numb you, which is realistic and dangerous
c.executemany("INSERT OR IGNORE INTO habituation VALUES(?,?,?)",
              [(a[0], 0, 1.0) for a in c.execute("SELECT id FROM acts").fetchall()])

# ---------------- ANATOMY + WOUNDS ----------------
c.executemany("INSERT OR REPLACE INTO anatomy VALUES(?,?,?,?,?,?)", [
("skull","head","cranium, brain",1,-4,"Instant if penetrated; concussion if not"),
("face","head","orbit, jaw, airway",0,-3,"Disfigurement, airway risk, blinding"),
("throat","head","carotid, trachea, spine",0,-4,"Exsanguination in 1-3 minutes; suffocation"),
("chest","torso","heart, lungs, sternum, ribs",2,0,"Tension pneumothorax; cardiac arrest"),
("abdomen","torso","liver, gut, spleen",1,-1,"Slow bleed, near-certain sepsis in the Ashlands"),
("pelvis","torso","iliac artery, hip",1,-2,"Massive bleed; cannot stand"),
("spine","torso","cord, vertebrae",1,-4,"Paralysis below the level of injury"),
("upper_arm","limb","humerus, brachial artery",0,-2,"Arm useless; brachial bleed is fatal untreated"),
("hand","limb","carpals, tendons",0,-3,"Grip lost; fine work ended"),
("thigh","limb","femur, femoral artery",0,-1,"Femoral bleed kills in 2-5 minutes"),
("knee","limb","joint, patella",0,-3,"Mobility ended, permanently without surgery"),
("shin","limb","tibia",0,-2,"Cannot run; can hobble"),
("foot","limb","tarsals",0,-3,"Cannot run; every step costs"),
])

c.executemany("INSERT OR REPLACE INTO wounds VALUES(?,?,?,?,?,?,?,?,?)", [
("throat_cut","throat","blade","catastrophic",8,"Speech gone; drowning in it",
 "8 HP/round","DC 18 within 2 rounds, and it is still probably fatal","Death in 1d3 rounds"),
("throat_shot","throat","gunshot","catastrophic",7,"Airway and carotid",
 "7 HP/round","DC 17 immediate pressure","Death in 1d3+1 rounds"),
("skull_pen","skull","gunshot","fatal",2,"Immediate collapse",
 "unconscious","None available anywhere in the world","Death, minutes"),
("skull_blunt","skull","blunt","severe",0,"Concussion, possible bleed",
 "-4 all actions","Rest; DC 14 medicine to detect a bleed","1 in 3 chance of dying in sleep"),
("eye_loss","face","any","severe",1,"Blinded that side, shock",
 "-4 ranged permanently","Cauterise; DC 13","Infection likely"),
("chest_pen","chest","gunshot","critical",4,"Lung collapse, cannot draw breath",
 "4 HP/round, suffocating","DC 16 seal the wound, needle the chest","Death in 2d6 rounds"),
("heart_pen","chest","any","fatal",10,"Immediate",
 "unconscious in 1 round","None","Death"),
("rib_break","chest","blunt","moderate",0,"Grating agony on breath",
 "-2 physical; -4 if you run","Bind; 6 weeks","Punctured lung on a 1 in 6"),
("gut_shot","abdomen","gunshot","critical",2,"Doubled over, cold",
 "2 HP/round then infection","DC 15 surgery within a day","Sepsis, death in 2-4 days. Ashlands makes it worse"),
("liver_tear","abdomen","blade","critical",5,"Deep shock fast",
 "5 HP/round","DC 17 surgery","Death in 3d6 rounds"),
("femoral","thigh","any","catastrophic",6,"Blood in a spreading sheet",
 "6 HP/round","Tourniquet, DC 12 - the one wound a layman can actually save","Death in 2-5 minutes"),
("brachial","upper_arm","any","critical",4,"Arm useless, pumping",
 "4 HP/round","Tourniquet DC 11","Death in 4-8 minutes"),
("femur_break","thigh","blunt","severe",1,"Cannot stand, screaming",
 "immobile","Traction splint DC 15; 12 weeks","Fat embolism risk; permanent limp"),
("knee_destroyed","knee","any","severe",1,"Leg folds",
 "cannot walk","Surgery unavailable outside a deep-hold","Permanent cripple"),
("hand_mangled","hand","any","moderate",1,"Grip gone",
 "-4 two-handed work","Amputate fingers DC 12","Infection; engineers dread this above all"),
("spine_hit","spine","any","catastrophic",2,"Legs simply stop",
 "paralysed below injury","None outside a deep-hold","Permanent; often fatal in the ash"),
("gut_slash","abdomen","blade","severe",3,"Holding yourself together",
 "3 HP/round","DC 14 pack and suture","Sepsis in 2 days"),
("burn_deep","chest","fire/aether","severe",1,"Shock, fluid loss",
 "-2 all; fluid loss","Clean water and dressing DC 13","Infection near-certain in ash"),
])

c.executemany("INSERT OR REPLACE INTO shock_states VALUES(?,?,?,?)", [
(0,14,"Compensated","Pale, fast pulse. No mechanical penalty yet; you feel fine and are not."),
(15,29,"Early shock","-1 all actions. Hands unsteady."),
(30,44,"Established shock","-3 all actions; DC 12 to stay standing."),
(45,59,"Decompensating","-5 all; consciousness checks each round at DC 13."),
(60,100,"Terminal","Unconscious. Death without immediate intervention."),
])

# ---------------- REAL-TIME ACTIONS ----------------
c.executemany("INSERT OR REPLACE INTO action_costs VALUES(?,?,?)", [
("aimed_shot",2.5,"Called zone, full sight picture"),
("snap_shot",1.0,"Fast, -4 accuracy"),
("draw_weapon",1.0,"From holster or sling"),
("reload_revolver",6.0,"Six rounds by hand; 2.0 with a speed-loader"),
("reload_harpoon",8.0,"Crank, seat, pressurise"),
("melee_swing",1.5,"Blade or club"),
("grapple",2.0,"Close and control"),
("move_5m",1.5,"Walking pace over ash"),
("sprint_10m",2.0,"All-out; costs endurance"),
("take_cover",1.5,"Get behind something solid"),
("apply_tourniquet",12.0,"The difference between living and not"),
("bind_wound",25.0,"Pack and wrap; cannot be rushed"),
("start_engine",8.0,"Cold boiler is far longer"),
("climb_rig",4.0,"Up onto a crawler or gantry"),
("shout_order",0.5,"One clear sentence"),
("assess",1.0,"Look properly before acting"),
])
c.executemany("INSERT OR REPLACE INTO combat_clock VALUES(?,?)", [("elapsed","0"),("scene","none")])

# ---------------- FACTION TECHNOLOGY ----------------
c.executemany("INSERT OR REPLACE INTO faction_tech VALUES(?,?,?,?,?,?,?,?,?)", [
("aether_lance","technocrats","Aether-lance","weapon",
 "Focused vein-discharge through a patented resonator",
 "3d6, ignores 3 armour, no ammunition while the cell holds",
 "Cell lasts 12 shots; the resonator cracks if fired faster than one per 3 seconds","licensed only","900"),
("patent_seal","technocrats","Patent seal","control",
 "Cryptographic brass lock keyed to a licence lineage",
 "Machinery refuses unlicensed hands; sabotage is DC 17",
 "A Technomancer can talk the machine round it at 1 sanity","standard on Crown gear","200"),
("crown_monitor","technocrats","Monitor gun-platform","vehicle",
 "Armoured aerial weapons platform slaved to a city's power",
 "Devastating within 2km of its city","Cannot operate far from the mother-city's grid","state only","-"),
("dock_ledger","guilds","Sealed ledger","control",
 "Tamper-evident double-entry with wax and witness marks",
 "Contracts are enforceable anywhere dock-law reaches",
 "Only as good as the harbourmaster you can reach","universal","10"),
("guild_proof_arms","guilds","Guild-proofed arms","weapon",
 "Standardised, stamped, interchangeable parts",
 "+1 reliability; spares available at any dock",
 "Traceable - every stamp is on a register","common","110"),
("lamplighter_rig","guilds","Lamplighter relay","comms",
 "Heliograph and semaphore chain with coded shutters",
 "Messages outrun any vehicle across the Meridian",
 "Weather-blind; useless in ash-storm or black-fall","guild stations","-"),
("harpoon_line","sky_pirates","Boarding harpoon and line-gun","weapon",
 "Compressed steam launching a barbed line and grapple",
 "Attaches two hulls; 3d6 on a person; the line takes a crew",
 "One shot, 8 seconds to recrank, and it tells everyone where you are","corsair standard","180"),
("silent_running","sky_pirates","Muffled envelope","vehicle",
 "Baffled exhaust and blackened gasbag lacquer",
 "Approach unheard at night; +4 to surprise a ship",
 "Costs a third of your speed and fouls in two weeks","pirate roosts","300"),
("share_tally","sky_pirates","The share tally","social",
 "Public articles dividing every prize by fixed shares",
 "Crew morale and cohesion; disputes settle themselves",
 "Cheating the tally means the crew kills you, not the captain","every corsair","-"),
("pressure_weave","undersea","Pressure-weave suit","gear",
 "Layered kelp-fibre and gel that stiffens under load",
 "Survives depth and blunt trauma; armour 3, no mobility loss",
 "Ruined by ash-chemistry in about a month on the surface","almost never sold","1200"),
("sealed_lock","undersea","Pressure lock","control",
 "Double-hatch airlock with independent flooding logic",
 "Nothing enters a hold that the hold does not admit",
 "Requires a working hold on the other side; useless as a portable","deep-holds","-"),
("pearl_ledger","undersea","Pearl reckoning","economy",
 "Grown pearls whose layering encodes date and hold of origin",
 "Unforgeable value token accepted anywhere on the coast",
 "Nobody surface-side can make more of them","undersea trade","50"),
("ash_reading","cinderkin","Ash-reading","skill-tech",
 "Oral tradition of grain, drift, and tread-pattern analysis",
 "Track a rig three days cold; predict a city's turn a day early",
 "Useless on rock, rain, or aboard a city","clan-taught only","-"),
("reaver_ram","cinderkin","Reaver ram-prow","vehicle",
 "Salvaged tread-plate cold-formed into a wedge",
 "Ram damage +2d6; survives what it hits",
 "Adds weight: speed class drops by one","clan-built","240"),
("scrap_hook","cinderkin","Scrap-hook","weapon",
 "Salvage tool that never stopped being a tool",
 "1d8, and it pulls a rider off a moving rig",
 "Slow; a firearm beats it every time it is loaded","every gleaner","15"),
("engine_stopper","rooted","Engine-stopper","sabotage",
 "Aether-inert paste that seizes a bearing without a bang",
 "Disables a rig or a deck-engine silently, DC 15 to detect",
 "Takes 90 seconds of hands-on access and a steady nerve","cells only","60"),
("seed_vault","rooted","Seed vault","gear",
 "Sealed pre-Sundering germplasm, kept for a world that stops",
 "Proof of concept for settlement; worth a fortune to the right buyer",
 "Possession is capital heresy in Technocrat law","hidden","2000"),
("hearth_charter","rooted","Hearth charter","social",
 "Written articles for a settlement that has not happened yet",
 "Recruits fiercely; gives refugees somewhere to point",
 "It is a promise, not a place. So far.","preachers","-"),
])

con.commit()

# ---------------- SET THE LIVE CHARACTER'S IDENTITY ----------------
c.executemany("INSERT OR REPLACE INTO identity VALUES(?,?)", [
("culture","skyborn"),("bloodline","thin_lung"),("upbringing","crewed"),
("formative","none"),("name","Sky-born Engineer"),
])
con.commit()

# migrate the old flat morality onto the axes without losing the played history
mor = int(c.execute("SELECT value FROM save WHERE key='morality'").fetchone()[0])
c.execute("UPDATE conscience_axes SET value=? WHERE axis='mercy'", (max(0, min(100, mor + 10)),))
c.execute("UPDATE conscience_axes SET value=? WHERE axis='cruelty'", (max(0, min(100, 100 - mor - 20)),))
c.execute("UPDATE conscience_axes SET value=? WHERE axis='restraint'", (max(0, min(100, mor)),))
c.execute("UPDATE conscience_axes SET value=45 WHERE axis='honour'")
c.execute("UPDATE conscience_axes SET value=40 WHERE axis='loyalty'")
# record the acts already committed in play so habituation reflects the real history
for act, n in [("kill_stranger",4),("kill_merciful",1),("kill_helpless",1),("show_mercy",1),("free_captive",1)]:
    c.execute("UPDATE habituation SET count=? WHERE act=?", (n, act))
con.commit()

n = sum(c.execute(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0]
        for t in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
print("expansion 3 applied. tables:",
      c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0], "rows:", n)
con.close()
