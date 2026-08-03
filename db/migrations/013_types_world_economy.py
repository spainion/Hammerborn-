#!/usr/bin/env python3
"""Expansion 13.0 - types, world and the loops between them.

Three things at once. A real taxonomy layer, so every category in the game is declared
rather than implied by a string somewhere. The living hazards of the Ashlands, which are
adapted rather than magical. And the trade, salvage and work that fill the days between
crises, because a world that only has crises is not a world.
"""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB

con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
-- ============ TYPES ============
CREATE TABLE IF NOT EXISTS taxonomy(
  domain TEXT, type_id TEXT, name TEXT, definition TEXT, examples TEXT, notes TEXT,
  PRIMARY KEY(domain, type_id));

-- ============ LIVING HAZARDS ============
CREATE TABLE IF NOT EXISTS fauna(
  id TEXT PRIMARY KEY, name TEXT, kind TEXT, habitat TEXT, size TEXT,
  adaptation TEXT, behaviour TEXT, danger TEXT, hp INTEGER, attack TEXT,
  damage TEXT, worth TEXT);

-- ============ TRADE ============
CREATE TABLE IF NOT EXISTS trade_goods(
  id TEXT PRIMARY KEY, name TEXT, category TEXT, unit TEXT, base_omega TEXT,
  bulk TEXT, perishable TEXT, legality TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS trade_routes(
  origin TEXT, dest TEXT, good TEXT, margin TEXT, risk TEXT,
  PRIMARY KEY(origin, dest, good));

-- ============ SALVAGE AND WORK ============
CREATE TABLE IF NOT EXISTS salvage_tables(
  source TEXT, lo INTEGER, hi INTEGER, result TEXT, value TEXT,
  PRIMARY KEY(source, lo));
CREATE TABLE IF NOT EXISTS work(
  id TEXT PRIMARY KEY, name TEXT, where_found TEXT, skill TEXT, dc INTEGER,
  pay TEXT, duration TEXT, risk TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS crafting(
  id TEXT PRIMARY KEY, makes TEXT, needs TEXT, skill TEXT, dc INTEGER,
  time TEXT, note TEXT);
""")

# ================================================================ TAXONOMY
TAX = []


def t(domain, tid, name, definition, examples, notes=""):
    TAX.append((domain, tid, name, definition, examples, notes))


# --- settlement types
t("settlement", "devourer", "Devourer",
  "A megacity of fifty thousand or more carrying a working intake. Ten exist.",
  "Cragmaw, Bellowmarch, The Ninth Cog",
  "The apex of the world. Nothing preys on them except each other.")
t("settlement", "engine_city", "Engine-city",
  "A mobile city of ten to forty thousand. Industry, not predation, though most could.",
  "Ironhaven, Slagmother", "The working majority of the moving world.")
t("settlement", "rover_town", "Rover-town",
  "One to five thousand, mobile, and prey to anything larger.",
  "Gutterlight, Ashet", "Fast, poor, and where the interesting business happens.")
t("settlement", "drift_village", "Drift-village",
  "Under a thousand. A cluster of hulls or wagons with one boss.",
  "Cartwheel, Kelpwater", "One bad season from ceasing to exist.")
t("settlement", "sky_hold", "Sky-hold",
  "A buoyed city moored by cables. Does not travel; the world travels under it.",
  "Nimbushold, Cloudmoor", "Sells order, because it can grow nothing.")
t("settlement", "deep_hold", "Deep-hold",
  "A sealed undersea colony, mostly closed since the 2560s.",
  "Pearlgate, Vellglass Deep", "Older than the Haul and richer than admitted.")
t("settlement", "parasite", "Parasite town",
  "A settlement clamped to a larger city's flank, sipping its steam.",
  "Limpet Row", "Tolerated because expelling one costs more than hosting it.")
t("settlement", "static", "Static wreck",
  "A dead city colonised by whoever arrived. It will never move again.",
  "The Carrion Court", "Salvage-rich, storm-doomed, and legally nobody's.")

# --- locomotion types
for tid, name, defin, ex in [
    ("tread", "Tread", "Continuous tracks spreading load across enormous area.", "Cragmaw"),
    ("wheel", "Wheel", "Great rims or treadwheels. Fast on flat ash, catastrophic in a turn.", "The Great Orrery"),
    ("leg", "Leg", "Hydraulic legs. Crosses wreckage nothing else can.", "Highhaunch"),
    ("segment", "Segment", "Articulated wards, each its own political unit.", "Wending Vale"),
    ("bore", "Bore", "A cutter head and a screw conveyor. Travels beneath.", "The Auger"),
    ("hover", "Hover", "Ducted fans on a ground-effect cushion. Thirsty.", "Skimmerfell"),
    ("fly", "Fly", "Wings and screws, refuelled aloft, never landing.", "Perpetua"),
    ("buoy", "Buoy", "Lift cells and anchor cables. Floats rather than moves.", "Nimbushold"),
    ("water", "Water", "Lashed hulls under sail and tow.", "Saltmother"),
    ("deep", "Deep", "Sealed and static under pressure.", "Pearlgate"),
]:
    t("locomotion", tid, name, defin, ex)

# --- item types
for tid, name, defin, ex in [
    ("weapon", "Weapon", "Anything made or adapted to injure.", "slug-revolver, salvage-blade"),
    ("armour", "Armour", "Worn protection with coverage and a mobility cost.", "yard leathers"),
    ("gear", "Gear", "Equipment that enables an action rather than performing it.", "rebreather, climbing line"),
    ("medical", "Medical", "Consumables and kits for treating trauma.", "tourniquet, antiseptic"),
    ("supply", "Supply", "Consumed by time rather than by use.", "rations, water, filters"),
    ("trade", "Trade good", "Carried to be sold elsewhere at a margin.", "pressure-pearls, aether casks"),
    ("component", "Component", "Feedstock for repair or manufacture.", "tread links, boron glass"),
    ("document", "Document", "Charts, chits, licences, manifests. Often worth more than cargo.", "Ashlands chart"),
    ("relic", "Relic", "Pre-Sundering material of uncertain function.", "sealed cases from Sunken Ophir"),
    ("contraband", "Contraband", "Illegal to hold, and priced accordingly.", "viable seed, unlicensed charts"),
    ("people", "People", "Traded as labour under Technocrat law, and nowhere else.", "indentured labour"),
]:
    t("item", tid, name, defin, ex)

# --- damage types (declare what already exists)
for tid, name, defin in [
    ("ballistic", "Ballistic", "A projectile driven by expanding gas."),
    ("energy", "Energy", "Aether discharge. Cauterises as it penetrates."),
    ("cutting", "Cutting", "An edge opening vessels."),
    ("cleaving", "Cleaving", "Mass behind an edge; breaks what it cuts."),
    ("impaling", "Impaling", "A narrow deep channel; pins."),
    ("hooking", "Hooking", "Tears on withdrawal; drags."),
    ("blunt", "Blunt", "Force transferred without breaking skin."),
    ("crush", "Crush", "Industrial mass. Treads, presses, closing hatches."),
    ("thermal", "Thermal", "Steam, fire, molten stock."),
    ("chemical", "Chemical", "Ash concentrate, scrubber liquor, cracked aether residue."),
    ("hypoxic", "Hypoxic", "The absence of breathable air, which is the commonest killer of all."),
]:
    t("damage", tid, name, defin, "")

# --- hazard types
for tid, name, defin, ex in [
    ("environmental", "Environmental", "The world itself: storms, heat, cold, bad air.", "black-fall, the Scour"),
    ("structural", "Structural", "Things built by people, failing.", "boiler rupture, cable parting"),
    ("mechanical", "Mechanical", "Machinery doing what it was designed to do, to a person.", "intake cranes, treads"),
    ("faunal", "Faunal", "Adapted living things.", "scour-hounds, ash-mites"),
    ("chemical", "Chemical", "Contamination, contact and inhaled.", "scrubber liquor, vein residue"),
    ("human", "Human", "The most common hazard, by a wide margin.", "reavers, press gangs, wardens"),
]:
    t("hazard", tid, name, defin, ex)

# --- faction types
for tid, name, defin, ex in [
    ("state", "State", "Holds territory, levies, and a monopoly on licensed violence.", "Technocrats"),
    ("combine", "Combine", "Bound by charter rather than territory; enforces by exclusion.", "the Guilds"),
    ("confederation", "Confederation", "Loose, feuding, occasionally unified by threat.", "Sky Pirates"),
    ("sealed_polity", "Sealed polity", "Governs itself and trades through a lock.", "Undersea colonies"),
    ("movement", "Movement", "A doctrine with cells rather than a government.", "the Rooted"),
    ("clan", "Clan", "Kinship, oral law, inherited debt.", "the Cinderkin"),
]:
    t("faction", tid, name, defin, ex)

# --- work and role types
for tid, name, defin, ex in [
    ("labour", "Labour", "Paid by the shift, no papers checked.", "torch crew, bellows"),
    ("trade", "Trade", "Paid by skill; a ticket or a master's word required.", "rigger, engineer"),
    ("contract", "Contract", "Paid by the job, with terms and a penalty clause.", "escort, survey"),
    ("commission", "Commission", "Paid by outcome, deniable, usually illegal.", "chart theft, sabotage"),
]:
    t("work", tid, name, defin, ex)

c.executemany("INSERT OR REPLACE INTO taxonomy VALUES(?,?,?,?,?,?)", TAX)

# ================================================================ FAUNA
fauna = [
 ("scour_hound", "Scour-hound", "mammal", "ashflats, wreck-fields", "waist-high",
  "Nictitating membranes and a nasal filter of matted hair; can work the ash for hours where a person "
  "cannot. Descended from working dogs left behind by settled cities.",
  "Packs of four to nine. They follow the treads for what the treads leave, and a person alone reads as "
  "the same thing.",
  "high in numbers, low alone", 10, "+3", "1d6 bite", "hide 4 Omega; the pack is the danger, not the animal"),

 ("ash_mite", "Ash-mite", "arthropod", "everywhere in the Ashlands", "invisible",
  "Feeds on the organic film that collects in char-weave. Thrives in exactly the conditions a filter creates.",
  "Colonises a cartridge and halves its life without any outward sign.",
  "insidious", 1, "-", "-", "The reason experienced travellers date their cartridges and distrust bargains"),

 ("gulper", "Gulper", "reptile", "drowned coast, flooded holds", "two metres",
  "Slow metabolism and an enormous distensible gullet; can go a season between meals.",
  "Waits in flooded compartments where the light stops. Does not chase.",
  "lethal in the water", 22, "+5", "2d6 and grapple", "meat 15 Omega; the hide is better, 60"),

 ("thermal_crow", "Thermal crow", "bird", "cloud-sea, city plumes", "wingspan two metres",
  "Rides waste-heat plumes for days without flapping. Nests on hot exhaust housings.",
  "Follows cities. Intelligent, thieving, and known to take small metal objects from open decks.",
  "trivial, but they mark your position for everything else", 4, "+2", "1d3", "-"),

 ("vein_worm", "Vein-worm", "annelid", "near aetherite seams", "arm-length",
  "Tolerates the thermal and chemical conditions at a destabilising seam. Concentrates trace lanthanides "
  "in its gut, which is why prospectors cut them open.",
  "Sluggish and harmless. Their presence is a reliable sign of a live seam within a hundred metres.",
  "harmless and extremely valuable as a sign", 3, "-", "-",
  "A gut-full assays at 20-40 Omega; the position it indicates is worth far more"),

 ("stilt_runner", "Stilt-runner", "bird", "sorrow dunes, open flats", "man-high",
  "Flightless, long-legged, and fast over loose ground where legs sink. Eyes set for horizon movement.",
  "Skittish. Herds of a dozen. They are the only reliable meat on the flats and they know it.",
  "none, unless cornered", 8, "+2", "1d6 kick", "meat and hide, 25 Omega a bird"),

 ("rust_moth", "Rust-moth", "insect", "engine tiers, foundries", "hand-sized",
  "Larvae feed on the oxide layer on warm iron and secrete an acid that accelerates it.",
  "Harmless to people and ruinous to machinery. An infestation in a boiler house is a serious matter.",
  "structural, not personal", 1, "-", "-", "Bounty paid by the nest at Ironhaven: 5 Omega"),

 ("hollow_crab", "Hollow-crab", "arthropod", "static wrecks, the Stillfields", "shield-sized",
  "Occupies pipe sections and ducting the way a hermit crab occupies a shell.",
  "Ambushes from inside machinery. The first sign is usually a hand going into a duct.",
  "moderate, and always a surprise", 12, "+4", "1d8 claw", "shell plate used for light armour, 20 Omega"),

 ("carrion_drift", "Carrion-drift", "colonial", "cloud-sea, low band", "variable, metres across",
  "A buoyant colonial organism holding gas produced by its own decay. Drifts on thermals.",
  "Entirely passive. Fouls propellers and gas-cell vents, which has killed more airships than pirates have.",
  "high to aircraft, none to people", 6, "-", "-",
  "The gas bladder is worth 30 Omega to a chandler, if you can cut one free without fouling your own screws"),
]
c.executemany("INSERT OR REPLACE INTO fauna VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", fauna)

# ================================================================ TRADE
goods = [
 ("aether_cask", "Vein-cask", "fuel", "cask", "400-900", "heavy", "no", "licensed",
  "Raw aetherite, moved cold. Will level a district if mishandled, which the price reflects."),
 ("charged_cells", "Charged cells", "fuel", "crate of 10", "500", "moderate", "degrades 2%/month", "legal",
  "The universal currency of anything that moves."),
 ("filters", "Filter cartridges", "supply", "case of 20", "80", "moderate", "no", "legal",
  "The most-traded object in the world. Everyone needs them and everyone can make them badly."),
 ("water", "Potable water", "supply", "barrel", "40", "very heavy", "algae in a month", "legal",
  "Heavy, cheap, and the thing settlements actually fight over."),
 ("vapour_steel", "Vapour-steel stock", "material", "tonne", "3000", "very heavy", "no", "legal",
  "Only cities with cracking towers make it, so everyone else buys it."),
 ("ashglass", "Ashglass sheet", "material", "crate", "120", "fragile", "no", "legal",
  "Lenses and ports. Breaks if you look at it wrong on bad ground."),
 ("pressure_pearls", "Pressure-pearls", "luxury", "string of 10", "500", "light", "no", "legal",
  "Unforgeable, and the only thing the deep-holds sell freely."),
 ("charts", "Chartist charts", "document", "roll", "50-200", "light", "stale in a season", "monopoly",
  "Selling an unlicensed one is a hanging offence, which is why the margin is what it is."),
 ("relics", "Pre-Sundering relics", "relic", "case", "200-2000", "light", "no", "restricted",
  "Value depends entirely on whether anyone can work out what it does."),
 ("seed_stock", "Viable seed", "contraband", "sealed tin", "800", "light", "yes", "heresy",
  "Possession is a capital offence in Technocrat law. The Rooted pay anything."),
 ("scrap_plate", "Scrap plate", "material", "tonne", "180", "very heavy", "no", "legal",
  "The bottom of the market and the foundation of it."),
 ("kelp_fibre", "Kelp-fibre bolt", "material", "bolt", "300", "moderate", "rots topside in a month", "legal",
  "Perishability is the whole problem; it is worth triple at a deep-hold lock."),
 ("gut_labour", "Indentured labour", "people", "per head", "60", "-", "-", "legal in Technocrat law",
  "Traded openly on Devourers and nowhere else. The Rooted have killed over it."),
]
c.executemany("INSERT OR REPLACE INTO trade_goods VALUES(?,?,?,?,?,?,?,?,?)", goods)

c.executemany("INSERT OR REPLACE INTO trade_routes VALUES(?,?,?,?,?)", [
 ("Saltmother", "Ironhaven", "pressure_pearls", "+60%", "moderate: pirates on the coast lane"),
 ("Ironhaven", "Gutterlight", "vapour_steel", "+35%", "high: Cragmaw's line crosses it"),
 ("Gutterlight", "Nimbushold", "charts", "+150%", "extreme: unlicensed, and they hang for it"),
 ("Deepdelve", "Ironhaven", "aether_cask", "+40%", "high: it is a bomb on a cart"),
 ("Kelpwater", "Pearlgate", "kelp_fibre", "+200%", "moderate: perishable, so speed is everything"),
 ("Cragmaw", "Ashet", "scrap_plate", "+20%", "low: the wake trade, safe and dull"),
 ("Stillfields", "Gutterlight", "relics", "+300%", "extreme: the Stillfields kill most who try"),
 ("Nimbushold", "Cloudmoor", "filters", "+15%", "low: the milk run of the cloud-sea"),
])

# ================================================================ SALVAGE
sal = []


def s_row(source, rows_):
    lo = 1
    for result, value, width in rows_:
        sal.append((source, lo, lo + width - 1, result, value))
        lo += width


s_row("wreck_ground", [
 ("Nothing but stripped frame. Someone was here first.", "0", 20),
 ("Tread links, usable", "30 Omega", 14),
 ("Filter cartridges, part-used", "10 Omega", 12),
 ("A working tool kit", "45 Omega", 10),
 ("Half a cell, charge uncertain", "25 Omega", 10),
 ("Personal effects and a name", "5 Omega, and a debt if the kin find you", 8),
 ("Sealed rations and water", "20 Omega", 8),
 ("A weapon, serviceable", "60-150 Omega", 7),
 ("An unlicensed chart, stale", "50 Omega", 5),
 ("A full vein-cask, cold", "400+ Omega and a serious problem", 3),
 ("Bodies, recent, and whoever made them still nearby", "-", 3),
])
s_row("wreck_air", [
 ("Envelope fabric, torn", "15 Omega", 22),
 ("Gas-cell valves, brass", "60 Omega", 16),
 ("Instruments: altimeter, compass", "90 Omega", 14),
 ("Cargo manifest naming a buyer", "information", 12),
 ("Charged cells from the auxiliaries", "80 Omega", 12),
 ("A crew, some alive", "-", 10),
 ("Rigging line, 200 metres", "35 Omega", 8),
 ("The ship's papers and licence", "worth more than the wreck", 6),
]),
s_row("stillfields", [
 ("Structural steel, corroded past use", "0", 24),
 ("Pre-Sundering fittings, unidentifiable", "40 Omega", 20),
 ("A sealed compartment, unopened in centuries", "unknown", 14),
 ("Soil in a container, and it is not dead", "the Rooted would pay anything", 6),
 ("Records: a manifest, a census, a name-list", "80 Omega to a Chartist", 12),
 ("A filter-failed body, recent, in a place nobody should be", "-", 12),
 ("Machinery that still turns when you touch it", "200 Omega, or worse", 12),
])
c.executemany("INSERT OR REPLACE INTO salvage_tables VALUES(?,?,?,?,?)", sal)

# ================================================================ WORK
c.executemany("INSERT OR REPLACE INTO work VALUES(?,?,?,?,?,?,?,?,?)", [
 ("bellows", "Bellows shift", "any engine tier", "steamcraft", 8, "2 Omega/shift", "10 hours", "low",
  "Deafening, hot, and no papers checked. The first job anyone takes."),
 ("torch_crew", "Torch crew", "Devourer yards", "engineering", 10, "3 Omega/shift", "10 hours", "moderate",
  "Cutting a taken hull apart. The most dangerous ordinary job in the world."),
 ("rigger", "Rigger", "sky-holds, airships", "piloting", 12, "6 Omega/shift", "8 hours", "high",
  "Out on a line at altitude. Pays well because of what it costs."),
 ("engine_hand", "Engine hand", "any mobile city", "engineering", 12, "12 Omega/shift", "10 hours", "moderate",
  "Skilled work. A ticket helps and a technomancer never needs one."),
 ("courier", "Courier run", "any port", "survival", 11, "10 Omega/run", "1-3 days", "moderate",
  "Carry a sealed thing somewhere. Do not open it."),
 ("escort", "Escort", "rover-towns, pilgrim roads", "gunplay", 12, "40-150 Omega", "days", "high",
  "Guarding people who cannot guard themselves, from people who do this professionally."),
 ("survey", "Vein survey", "the flats", "navigation", 14, "200 Omega + finder's share", "a week", "high",
  "Fix a seam's position and bring back a signed chart. Chartists buy; everyone else steals."),
 ("wreck_crew", "Wreck crew", "wreck-fields", "scavenge", 10, "share of salvage", "days", "high",
  "Gleaners do it better and resent the competition."),
 ("boneset", "Bonesetter's hand", "rover-towns", "medicine", 12, "8 Omega/day", "days", "low",
  "There is always more work than there are hands."),
 ("chart_running", "Chart running", "Gutterlight", "stealth", 15, "150 Omega", "days", "extreme",
  "Unlicensed charts, past Guild eyes. They hang people for this."),
])

# ================================================================ CRAFTING
c.executemany("INSERT OR REPLACE INTO crafting VALUES(?,?,?,?,?,?,?)", [
 ("rebuild_filter", "One filter cartridge", "char, lime, cloth", "engineering", 12, "1 hour",
  "Half the life of a factory cartridge. Better than nothing at hour forty-seven."),
 ("reload_rounds", "12 slug rounds", "brass, powder, lead", "engineering", 11, "2 hours",
  "Hand-loaded rounds misfire on a 1 in 20. Everyone accepts this."),
 ("field_still", "Two days of water", "ash-water, heat, condenser fin", "survival", 11, "6 hours",
  "Tastes of the ash regardless. Nobody has ever solved that."),
 ("patch_weave", "Repair pressure-weave", "alginate gel, needle", "engineering", 15, "3 hours",
  "Only a deep-hold does it properly. A field patch holds for a week."),
 ("scrap_armour", "Scrap cuirass", "tread plate, straps, torch", "engineering", 12, "8 hours",
  "Heavy, loud, and free if you can lift the plate."),
 ("splint", "Splint kit", "batten, cloth, wire", "medicine", 9, "20 minutes", "Anyone can make one. Most do not, in time."),
 ("cell_bodge", "Recharge a spent cell to half", "working resonator, a live core", "aetherics", 16, "4 hours",
  "Officially impossible. Practically, a technomancer with nerve can do it once per cell before it cracks."),
 ("chart_copy", "Copy a chart", "the original, ink, a steady hand", "lore_reading", 13, "6 hours",
  "The copy is legally identical to the crime."),
])

# ================================================================ LORE
c.executemany("INSERT OR REPLACE INTO lore VALUES(?,?,?,?)", [
 ("adapted_life", "biology", "What survived",
  "Very little, and all of it in the same three ways: it filters, it waits, or it follows. Scour-hounds "
  "filter through matted nasal hair and hunt the treads' wake. Gulpers wait a season between meals in "
  "flooded compartments. Thermal crows follow cities and live off waste heat. Nothing in the Ashlands is "
  "large, because there is not enough biomass to support anything large, and nothing is fast for long, "
  "because the air punishes exertion. The exception is the vein-worm, which does none of these things and "
  "instead concentrates lanthanides in its gut for reasons nobody has established. Prospectors do not care "
  "about the reason; a worm means a live seam within a hundred metres, and that is worth more than the worm."),
 ("filter_economy", "economy", "The cartridge standard",
  "Omega is the coin, but filter cartridges are the currency people actually reason in. A cartridge is "
  "forty-eight hours of being alive outdoors, costs five Omega, and can be made badly by anyone with a "
  "kiln. Distances are quoted in cartridges. Debts are settled in them. A rover-town's real wealth is its "
  "kiln output, not its vault, and the fastest way to break a small settlement is not to attack it but to "
  "undersell its cartridges until the kiln goes cold."),
 ("the_wake_trade", "economy", "Living behind a Devourer",
  "A predator city drops things: crushed stock, spilled cargo, bodies, and the contents of whatever it "
  "just ate that the yards did not want. An entire economy follows in that wake - gleaner clans on foot, "
  "rover-towns like Ashet running a respectable distance behind, and buyers who never ask where the plate "
  "came from. The trade is safe, dull, and quietly enormous. It is also why nobody in the wake wants "
  "Cragmaw stopped, which the Rooted find harder to forgive than the Technocrats do."),
 ("work_and_papers", "society", "The ticket",
  "Skilled work requires a ticket: a Guild-stamped record that you are what you claim. Tickets are the "
  "closest thing to citizenship the moving world has, and losing one is worse than losing money. There is "
  "a permanent grey market in dead men's tickets, which is a specific crime with a specific punishment, "
  "and a technomancer is the one worker nobody asks, because the ability is either there when they touch "
  "the core or it is not."),
 ("the_stillfields_pull", "mystery", "Why anyone goes",
  "Three reasons, in ascending order of honesty. Salvage, which is real: pre-Sundering fittings, records, "
  "and occasionally machinery that still turns. Charts, because the Chartists pay well for anything about "
  "a region they cannot survey. And Rootstead, which most people will not admit to. What everyone agrees "
  "on is that the Stillfields kill roughly one party in three, usually through filter failure, and that "
  "the survivors come back quieter than they went in."),
])

# link fauna into the ashlands encounter table without breaking its d20 coverage
c.execute("UPDATE encounters SET result=? WHERE tbl='ashlands' AND lo=4",
          ("Gleaner band (2d4), disposition set by reputation - or a scour-hound pack on the same scent",))
c.execute("UPDATE encounters SET result=? WHERE tbl='ashlands' AND lo=17",
          ("Aether-vein shimmer: markable, chart value 50-200 Omega. Vein-worms in the ash confirm it.",))

con.commit()
for t_ in ("taxonomy", "fauna", "trade_goods", "trade_routes", "salvage_tables", "work", "crafting"):
    print(f"  {t_:16}", c.execute(f"SELECT COUNT(*) FROM {t_}").fetchone()[0])
print("  lore            ", c.execute("SELECT COUNT(*) FROM lore").fetchone()[0])
con.close()
