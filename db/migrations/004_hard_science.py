#!/usr/bin/env python3
"""Expansion 4.0 - hard-science pass.
Aether ceases to be a mysterious substance and becomes a metastable material with a
mechanism, a manufacturing chain, thermodynamic limits, and failure modes. Every
supernatural remnant in the database is rewritten or removed.
"""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB   # honours --db and WANDERING_AGE_DB
con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
CREATE TABLE IF NOT EXISTS materials(
  id TEXT PRIMARY KEY, name TEXT, composition TEXT, properties TEXT,
  production TEXT, limits TEXT, discovered TEXT, omega TEXT);
CREATE TABLE IF NOT EXISTS engineering(
  id TEXT PRIMARY KEY, system TEXT, principle TEXT, real_basis TEXT,
  specifications TEXT, failure_modes TEXT, maintenance TEXT);
CREATE TABLE IF NOT EXISTS manufacturing(
  id TEXT PRIMARY KEY, process TEXT, inputs TEXT, outputs TEXT,
  facility TEXT, throughput TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS physics(
  id TEXT PRIMARY KEY, topic TEXT, statement TEXT, consequence TEXT);
CREATE TABLE IF NOT EXISTS medicine(
  id TEXT PRIMARY KEY, topic TEXT, mechanism TEXT, treatment TEXT, prognosis TEXT);
""")

# ============================================================ MATERIALS
c.executemany("INSERT OR REPLACE INTO materials VALUES(?,?,?,?,?,?,?,?)", [
("aetherite","Aetherite (raw vein matter)",
 "A metastable lanthanide-hydride lattice, principally lutetium and hydrogen, laid down under sustained "
 "geological pressure with trace boron and carbon substitution.",
 "Stores energy in the lattice itself at roughly 40 MJ/kg - about ten times refined petroleum by mass. "
 "Releases it as heat and a modest electrical potential when the lattice is destabilised by a specific "
 "acoustic frequency. The blue glow is Cherenkov-adjacent emission in the surrounding water vapour, not the material itself.",
 "Cut from veins by drill-head and screw-conveyor. Raw matter is unstable above 60C and must be moved cold.",
 "Cannot be synthesised. Every gram in the world was made by the planet. Total known reserves are finite and shrinking.",
 "2247, Kesh Basin drilling accident","raw, 8/kg"),

("charged_cell","Aether cell",
 "Refined aetherite powder suspended in a boron-glass matrix inside a resonator housing.",
 "Delivers energy on demand when the resonator sounds its frequency. Roughly 400 MJ per standard cell, "
 "deliverable over minutes or hours depending on resonator setting.",
 "Cracking towers grind, wash and re-sinter raw matter; the boron matrix is what makes it safe to carry.",
 "Degrades about 2% per month regardless of use. A cracked matrix vents its whole charge at once.",
 "Refining process patented 2461","40-80"),

("vapour_steel","Vapour-steel",
 "Low-carbon steel gas-nitrided in an aetherite-heated retort, giving a hard case over a tough core.",
 "Roughly twice the fatigue life of plain steel at the same weight. The standard structural material of city frames.",
 "Requires sustained 900C, which is why only cities with cracking towers can make it.",
 "Brittle at Ashlands winter temperatures; city frames are checked for cold-cracking every season.",
 "c.2470","structural, 3/kg"),

("ashglass","Ashglass",
 "Borosilicate glass drawn from silica-rich ash with boron from dry lake beds.",
 "Chemically resistant to the ash atmosphere, which eats ordinary soda-lime glass in months.",
 "Drawn in sheet or blown; every port has a glassworks.",
 "Brittle; shatters rather than crazes. Rebreather lenses are the main use.",
 "c.2430","4/sheet"),

("char_weave","Char-weave",
 "Activated carbon cloth layered with a lime-and-magnesia scrubbing bed.",
 "Removes particulates and acid gases from Ashlands air. The rebreather filter medium.",
 "Baked from any organic feedstock; the commonest manufacture in the world.",
 "Saturates in roughly 48 hours of use. Cannot be regenerated in the field, only replaced.",
 "immediately post-Sundering","5"),

("kelp_fibre","Kelp-fibre composite",
 "Long-chain alginate fibre from farmed kelp, cross-linked with a shear-thickening gel.",
 "Flexible until struck, then momentarily rigid. Undersea pressure-suits and the best body armour in the world.",
 "Grown and spun in the drowned canopy; only the flotillas and deep-holds can make it.",
 "The gel degrades in ash chemistry in about a month topside. Cannot be repaired outside a hold.",
 "undersea, date unknown","1200"),

("brass_bronze","Guild brass and phosphor bronze",
 "Copper alloys with zinc, or with tin and phosphorus.",
 "Corrosion resistant, non-sparking, machinable. Bearings, fittings, coinage, and instrument work.",
 "Standard foundry practice; the Guilds control the copper trade.",
 "Soft. Load-bearing structures use vapour-steel instead.",
 "pre-Sundering","2/kg"),

("lifting_gas","Hydrogen lift gas",
 "Hydrogen, produced by steam reforming or electrolysis using aether cell power.",
 "1.2 kg of lift per cubic metre at sea level. What holds every airship and sky-hold up.",
 "Cracked from water at any port with a cell to spare.",
 "Flammable. This is the single greatest risk in the aviation world and the reason for every rule about naked flame aloft.",
 "pre-Sundering chemistry","1/m3"),

("ceramic_foam","Ceramic lift-foam",
 "Closed-cell alumina-silicate foam fired at high temperature, density about 0.28.",
 "Structural and buoyant. Sky-hold ring cores and airship keels are built of it.",
 "Requires a cracking tower's heat. Extremely capital-intensive.",
 "Crushes at depth; useless underwater. Absorbs moisture if the skin is breached.",
 "c.2520","60/m3"),

("pressure_pearl","Pressure-pearl",
 "Aragonite nacre grown in cultivated molluscs at depth, with growth banding keyed to date and hold.",
 "Unforgeable value token. The banding is a physical record of where and when it was grown.",
 "Grown over 3-5 years in deep-hold beds. Nobody surface-side has the beds or the depth.",
 "Not currency by decree, only by scarcity and the impossibility of faking the banding.",
 "undersea practice","50"),
])

# ============================================================ ENGINEERING
c.executemany("INSERT OR REPLACE INTO engineering VALUES(?,?,?,?,?,?,?)", [
("city_drive","City locomotion","Aetherite-fired boilers driving compound steam engines through reduction gearing to tread sprockets.",
 "Compound marine steam plant, scaled up; the same principle as a 1900s battleship or a bucket-wheel excavator.",
 "A Devourer runs 40-60 boilers at 3 MPa, several hundred megawatts total, moving 8-14 km/h. Tread ground "
 "pressure is kept near 80 kPa by sheer track area - the same trick that lets a swamp excavator work.",
 "Boiler explosion; tread-link fatigue; gear tooth shear under turn loads; bearing seizure.",
 "Continuous. Tread links are rotated out on a schedule; a link failure at speed can shear a whole bogie."),

("intake_system","The intake","Grapple-cranes and drag-chains haul a captured hull onto a cutting deck where shears and torches reduce it.",
 "Ship-breaking practice at Alang or Chittagong, mechanised and mounted on a moving platform.",
 "Cranes lift 200-400 tonnes. A rover-town hull is reduced to sorted stock in 30-60 hours.",
 "Chain failure whipping across the deck; uncontrolled hull roll; torch fires in fuel residue.",
 "Chains proof-tested monthly; the cutting deck is the most dangerous workplace in the world."),

("airship_lift","Airship buoyancy","Hydrogen in gas cells inside a rigid keel, trimmed by ballast and vectored propulsion.",
 "Rigid airship practice - Zeppelin and Akron era - with better materials and no helium supply.",
 "A freighter of 60,000 m3 lifts about 70 tonnes gross. Cruise 60-90 km/h. Cells are separate so one puncture is survivable.",
 "Fire; static discharge during fuelling; structural failure in shear-line turbulence; ballast miscalculation on cargo release.",
 "Gas cells inspected each leg; bonding straps checked before every hydrogen transfer."),

("skyhold_buoyancy","Sky-hold flotation","Enormous ceramic-foam and hydrogen ring-cells carrying a rigid deck, anchored by cables to peaks below.",
 "Aerostat engineering at extreme scale. Nothing here is unphysical, only expensive.",
 "A hold of 26,000 people displaces around 30 million m3 across many cells. Anchor cables are vapour-steel, "
 "tensioned to a few thousand tonnes and continuously monitored.",
 "Cable fatigue at the fairlead; cell rupture cascade; storm shear exceeding anchor rating.",
 "Cable strands are replaced on rotation; a hold that loses more than half its anchors drifts and is eventually lost."),

("hover_plate","Hover-city vent plate","High-mass-flow ducted fans driven by cell-heated turbines, riding a ground-effect cushion inside a skirt.",
 "Hovercraft and ground-effect vehicle practice. The reason hover-cities are rare is fuel, not physics.",
 "Cushion pressure a few kPa over a large plate area. Clearance 1-3 m. Fuel burn is roughly four times a "
 "tracked city of the same mass, which is exactly why only four exist.",
 "Skirt tear; fan blade shed; cushion loss over broken ground.",
 "Skirt sections are consumable and replaced constantly."),

("borer_drive","Borer-city tunnelling","Rotating cutter-head with disc cutters, screw conveyor spoil removal, and segmental lining behind.",
 "Tunnel boring machine practice, self-contained and self-lining.",
 "Advance rate 20-60 m/day in ash and soft rock. Spoil is vented at surfacing. Air is scrubbed and partly regenerated.",
 "Cutter-head jam; face collapse; carbon dioxide build-up; water ingress.",
 "Cutter discs changed from inside the head - the worst job in the world and well paid."),

("walker_legs","Walker locomotion","Hydraulic legs with accumulator energy recovery, load-sharing across three points of contact.",
 "Walking dragline excavators and legged forestry machines, scaled up.",
 "Slower and thirstier than treads but crosses ground no tread can. Ground pressure concentrated at the feet, "
 "which is why walkers can cross wreckage that would bog a Devourer.",
 "Actuator seal blowout; foot placement error on unstable ground; accumulator rupture.",
 "Seals are the constant expense; a walker carries a seal-fitter as crew."),

("aether_lance","Aether-lance","A cell resonator tuned to dump its charge in milliseconds through a coil, launching a plasma-sheathed slug.",
 "Effectively a coilgun with an unusually energy-dense power source. Nothing here violates known physics.",
 "Muzzle energy roughly 30 kJ. Twelve shots per cell. Recovery time about 3 seconds while the coil sheds heat.",
 "Coil overheat and warp; resonator crack venting the cell; misfire welding the slug in the barrel.",
 "Coil resistance checked after every engagement; a warped coil is scrap."),

("filter_plant","City air plant","Cyclone separators, then char-weave beds, then lime scrubbers, with heat recovery.",
 "Industrial flue-gas scrubbing, run in reverse to clean incoming air.",
 "A Devourer processes several million cubic metres an hour. Char beds are regenerated by baking, which is "
 "why the filter deck runs its own furnaces.",
 "Bed saturation; fan failure; scrubber liquor exhaustion.",
 "Whoever holds the filter deck holds the city, which is an engineering fact before it is a political one."),

("water_plant","Water recovery","Dew-fin condensers at night, plus vapour-compression distillation of ash-water.",
 "Atmospheric water generation and standard desalination practice.",
 "Yields are poor. Cities ration. This is the practical constraint on population, not food.",
 "Fin fouling; distillation scale; contamination breakthrough.",
 "Fins are scraped nightly by work gangs."),

("semaphore_net","Signal relay","Shuttered heliographs by day, oil-lamp semaphore by night, with a coded book cipher.",
 "Chappe semaphore and heliograph practice; the pre-electric telegraph.",
 "A message crosses the Meridian in about six hours in clear weather. Nothing beats it except being there.",
 "Weather blindness; relay station capture; cipher compromise.",
 "Stations are Guild property and fiercely defended."),

("rebreather","Personal rebreather","Char-weave cartridge, lime bed, ashglass lens, and a demand valve.",
 "Industrial respirator practice, essentially a modern SCBA without the cylinder.",
 "48 hours of cartridge life. Does not supply oxygen, only cleans what is there, so it is useless in a vented compartment.",
 "Cartridge saturation without warning; lens fracture; seal failure on a beard or a scar.",
 "Cartridges are the single most traded commodity in the world."),
])

# ============================================================ MANUFACTURING
c.executemany("INSERT OR REPLACE INTO manufacturing VALUES(?,?,?,?,?,?,?)", [
("cracking","Aetherite cracking","raw vein matter, water, heat","charged cells, cask fuel, waste lanthanide slag",
 "cracking tower, Devourer or engine-city only","~2 tonnes raw per day per tower",
 "The patents are Technocrat. This single fact explains most of the world's politics."),
("shipbreaking","Hull reduction","captured hull","plate, pipe, gearing, wiring, labour",
 "intake cutting deck","a rover-town in 30-60 hours",
 "Sorted stock feeds the foundry within the same city; nothing is shipped."),
("foundry","Foundry and boiler works","scrap plate, coke, alloying metals","boiler shells, tread links, gun iron, structural sections",
 "engine-city foundry","continuous, shift-based",
 "The drop-hammer rhythm sets the working day for the whole Gut."),
("nitriding","Vapour-steel nitriding","low-carbon steel, ammonia, aetherite heat","case-hardened structural steel",
 "retort attached to a cracking tower","limited by retort volume",
 "Only cities with towers can make it, which is why frames are traded rather than fabricated locally."),
("charweave","Filter cartridge manufacture","any organic feedstock, lime, magnesia","char-weave cartridges",
 "any settlement with a kiln","thousands per day at a rover-town",
 "The most widely made object in the world and the most reliable currency after the Omega."),
("gasworks","Hydrogen plant","water, cell power","lifting hydrogen, oxygen by-product",
 "sky-hold or port gasworks","enough to top a freighter in a day",
 "Static bonding discipline is absolute; the accidents are why."),
("kelpworks","Kelp-fibre spinning","farmed alginate, gel stock","pressure-weave cloth",
 "flotilla or deep-hold","small batch",
 "The flotillas grow it; the deep-holds finish it. Neither will teach the other's half."),
("glassworks","Ashglass drawing","silica ash, boron salts","sheet and blown ashglass, lenses",
 "any port","steady",
 "Lens grinding for rebreathers is a respected trade."),
])

# ============================================================ PHYSICS / CONSTRAINTS
c.executemany("INSERT OR REPLACE INTO physics VALUES(?,?,?,?)", [
("energy_density","Why aetherite changed everything",
 "At about 40 MJ/kg the material stores an order of magnitude more usable energy per kilogram than refined oil, "
 "and releases it without combustion air.",
 "A machine can carry weeks of fuel and burn it in a sealed atmosphere. Mobile cities become arithmetically possible; "
 "without it they are not."),
("finite_reserve","The reserve is finite",
 "Aetherite cannot be synthesised. Every gram was laid down geologically over millions of years, and reserves are being consumed.",
 "The Haul is a race for a shrinking resource. The Technocrats know this. It is the strongest argument the Rooted have "
 "and the reason it is heresy to make it."),
("vein_migration","Why veins appear to move",
 "The lattice is metastable and destabilises along pressure gradients, so seams decay at one margin and are re-deposited "
 "at another as the crust flexes with tidal and thermal loading.",
 "The seam does not travel; the useful part of it does, at a few kilometres a year. This is predictable, which is precisely "
 "why Chartist maps are worth more than weapons."),
("square_cube","The limit on city size",
 "Structural mass rises as the cube of scale while ground contact and power rise as the square.",
 "There is a hard ceiling on how large a mobile city can be, and the ten Devourers are all near it. Nothing bigger is coming."),
("thermal_signature","Why nothing hides",
 "A city radiates hundreds of megawatts as waste heat and throws a dust plume kilometres high.",
 "Cities can be seen from over the horizon by their plume. Ambush at city scale is impossible; only the small can hide."),
("hydrogen_risk","The airship bargain",
 "Hydrogen is the only lifting gas that can be made anywhere. Helium reserves were lost with the old industry.",
 "Every airship is a calculated risk. Bonding, static discipline and no naked flame are not customs but survival rules."),
("ash_chemistry","What the Ashlands actually are",
 "Sulphate and chloride aerosols with fine silicate particulate, from three centuries of vented industry and the "
 "Sundering's atmospheric burn.",
 "It scours lungs, etches glass, and eats untreated steel. It is also slowly settling out - measurably, over decades - "
 "which is the empirical core of the Rooted argument."),
("no_supernatural","On the absence of the supernatural",
 "Nothing in this world violates physics. Aetheric sensitivity is a documented neurological response to low-frequency "
 "resonator emission; ghosts are hallucinations produced by trauma, sleep deprivation and hypoxia.",
 "Characters may believe otherwise, and their cultures encourage them to. The world itself does not cooperate with that belief."),
])

# ============================================================ MEDICINE
c.executemany("INSERT OR REPLACE INTO medicine VALUES(?,?,?,?,?)", [
("ash_lung","Ash-lung","Chronic silicate and acid-aerosol exposure causing fibrosis. The commonest cause of death in the world.",
 "No cure. Filters delay it; clean air arrests progression.","Ten to thirty years from onset. Everyone in the Gut has it."),
("aetheric_sensitivity","Aetheric sensitivity","Prolonged proximity to unshielded resonators produces low-frequency "
 "vestibular and temporal-lobe stimulation. Sensitive individuals perceive vibration signatures as texture, sometimes as voice.",
 "Shielding and distance. Late cases do not recover.",
 "The perception of intent in machinery is a documented artefact, not a faculty. Technomancers are useful because "
 "the vibration data is genuinely diagnostic - not because anything is speaking."),
("shock","Haemorrhagic shock","Circulating volume loss; compensation masks it until it collapses suddenly.",
 "Stop the bleeding, then volume. Tourniquets save more lives than surgeons out here.",
 "Compensated patients look fine and then are not. This is why the shock ladder's first stage carries no penalty."),
("ash_sepsis","Ash-sepsis","Any penetrating wound in the Ashlands is contaminated with particulate and acid residue.",
 "Irrigate, debride, and keep it open. Antiseptic is worth its weight.",
 "Untreated abdominal wounds kill in two to four days. This is why gut shots are feared more than chest shots."),
("hypoxia_hallucination","Filter-failure hallucination","Hypoxia and hypercapnia produce vivid, often persecutory hallucinations "
 "before unconsciousness.",
 "Fresh cartridge, immediately.",
 "Many reported hauntings in the Stillfields are documented filter failures. Many are not investigated at all."),
("engine_deafness","Engine-deafness","Sustained noise exposure on the engine tier. Universal among stokers by forty.",
 "Wax and discipline. Neither is popular.","Permanent. Gut-deck families sign as much as they speak."),
])

con.commit()

# ============================================================ DE-MAGIC PASS
fixes = []
def upd(sql, params, label):
    n = c.execute(sql, params).rowcount
    if n: fixes.append(f"{label} ({n})")

# 1. Glossary: rewrite aether and related terms as material science
upd("UPDATE terms SET definition=? WHERE term='Aether'",
    ("Common name for aetherite, a metastable lanthanide-hydride lattice laid down geologically under pressure. "
     "Stores roughly 40 MJ/kg and releases it when destabilised by a tuned acoustic resonator. The blue glow is "
     "emission in surrounding water vapour, not the material. Traded charged by the cell or raw by the cask.",),
    "aether redefined as a material")
upd("UPDATE terms SET definition=? WHERE term='Technomancer'",
    ("Misleading trade name for an engineer with unusual sensitivity to resonator emission, able to diagnose a machine's "
     "condition by vibration signature through contact. A documented neurological effect with real diagnostic value, "
     "and a real medical cost. Nothing is being spoken to.",),
    "technomancer grounded")
upd("UPDATE terms SET definition=? WHERE term='Ghost'",
    ("A trauma hallucination: intrusive perceptual imagery produced by grief, sleep deprivation, hypoxia and guilt. "
     "Persistent, distressing, and entirely internal. It cannot act on the world. That is not the same as harmless.",),
    "ghosts grounded as hallucination")
upd("UPDATE terms SET definition=? WHERE term='Vein-shimmer'",
    ("Heat-haze and vapour emission above a destabilising aetherite seam, visible at distance in cool air. "
     "Chartists pay 50-200 Omega for a fixed position because the seam's useful margin migrates predictably.",),
    "vein-shimmer explained")

# 2. Enemies: the ash-wraith was supernatural. Rewrite as a real hazard.
upd("UPDATE enemies SET name=?, tactics=?, faction='none' WHERE id='ash_wraith'",
    ("Stillfields scavenger (ash-blind)",
     "Filter-failed survivor in advanced hypoxia: violent, incoherent, and dying. Attacks anything that moves. "
     "Cannot be reasoned with, and is not what the pilgrims think it is."), "ash-wraith rewritten as hypoxic survivor")

# 3. Regions: remove 'haunting' as a physical hazard
upd("UPDATE regions SET hazard=? WHERE id='stillfields'",
    ("structural collapse, no charts, filter-failure delirium, and the ash-blind",), "stillfields hazard grounded")

# 4. Lore: rewrite the aether-nature entry to reflect settled science plus surviving disputes
upd("UPDATE lore SET body=? WHERE id='aether_nature'",
    ("The material is well characterised: a metastable lanthanide-hydride lattice, geologically formed, energy-dense, "
     "and impossible to synthesise. What remains genuinely disputed is not what it is but what it means. The Technocrats "
     "hold that a finite reserve justifies the Haul, since only the largest refiners can crack it efficiently. The Rooted "
     "point at the same reserve figures and conclude the opposite: that a race for a shrinking resource is a death spiral, "
     "and that the ash is measurably settling. The Undersea colonies are reported to hold that the Sundering was a "
     "consequence of extraction rate rather than accident, which is a claim about industrial history, not metaphysics. "
     "Nobody serious argues the material is alive. Enough people say so in the Gut-decks that the phrase survives.",),
    "aether lore grounded")
upd("UPDATE lore SET body=? WHERE id='aetheric_sensitivity'",
    ("Roughly one in four thousand people show unusual sensitivity to the low-frequency emission of an unshielded "
     "resonator. They report machine faults as texture or ache, and they are measurably right often enough that the "
     "Guilds pay for it. The mechanism is vestibular and temporal-lobe stimulation, and the cost is cumulative: late-stage "
     "sensitives report voices and intent, which is a well-documented symptom and not evidence of anything speaking. "
     "The engine-shrines teach otherwise. The Guilds do not correct them, because a venerated technomancer works cheaper "
     "than a frightened one.",),
    "sensitivity lore grounded")

# 5. Cultures: 'sacred' language is fine as belief, but ensure no mechanical magic
upd("UPDATE bloodlines SET gift=?, notes=? WHERE id='thin_lung'",
    ("Higher-than-average resonator sensitivity, a heritable trait in altitude-adapted families",
     "Sky-born families whose lung capacity adapted to thin air and never adapted back down."),
    "bloodline gift grounded")
upd("UPDATE bloodlines SET gift=?, notes=? WHERE id='drowned_stock'",
    ("Elevated haemoglobin and spleen volume; genuinely exceptional breath-hold, a documented adaptation",
     "Surface-dwelling descendants of deep-hold exiles."), "drowned stock grounded")
upd("UPDATE bloodlines SET gift=? WHERE id='wyrm_get'",
    ("Trained directional memory rather than any innate sense; borer children are drilled on it from infancy",),
    "wyrm-get grounded")

# 6. Faction tech: ensure each has a stated physical principle (already added), cross-link to materials
upd("UPDATE faction_tech SET principle=? WHERE id='pressure_weave'",
    ("Shear-thickening alginate composite: flexible under slow load, momentarily rigid under impact",),
    "pressure-weave grounded")
upd("UPDATE faction_tech SET principle=? WHERE id='engine_stopper'",
    ("A metal-embrittling paste - liquid-metal attack on a loaded bearing surface, which fails it quietly",),
    "engine-stopper grounded")
upd("UPDATE faction_tech SET principle=? WHERE id='ash_reading'",
    ("Systematic trace analysis: grain size, drift patterning, tread-print decay rates, learned as oral tradition",),
    "ash-reading grounded")

# 7. Items: aether cell description
upd("UPDATE items SET notes=? WHERE id='aether_cell'",
    ("Refined aetherite in a boron-glass matrix with a resonator housing. ~400 MJ. Degrades 2% monthly. "
     "A cracked matrix vents the entire charge at once.",), "cell item grounded")
con.commit()

print("hard-science pass applied:")
for f in fixes: print("   -", f)
n = sum(c.execute(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0]
        for t in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
print("tables:", c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0], "rows:", n)
con.close()
