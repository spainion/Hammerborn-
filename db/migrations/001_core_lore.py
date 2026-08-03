#!/usr/bin/env python3
"""Builds wandering_age.db - the operational lore + gameplay database."""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB   # honours --db and WANDERING_AGE_DB

if os.path.exists(DB): os.remove(DB)
con = sqlite3.connect(DB)
c = con.cursor()

c.executescript("""
PRAGMA foreign_keys=ON;
CREATE TABLE timeline(year TEXT, era TEXT, event TEXT, detail TEXT);
CREATE TABLE terms(term TEXT PRIMARY KEY, category TEXT, definition TEXT);
CREATE TABLE lore(id TEXT PRIMARY KEY, category TEXT, title TEXT, body TEXT);
CREATE TABLE cities(id INTEGER PRIMARY KEY, name TEXT UNIQUE, family TEXT, class TEXT,
    souls TEXT, speed TEXT, faction TEXT, standing TEXT, note TEXT);
CREATE TABLE factions(id TEXT PRIMARY KEY, name TEXT, creed TEXT, holds TEXT,
    structure TEXT, player_rep INTEGER DEFAULT 0);
CREATE TABLE faction_rel(a TEXT, b TEXT, rel TEXT, PRIMARY KEY(a,b));
CREATE TABLE npcs(id TEXT PRIMARY KEY, name TEXT, status TEXT, loc TEXT,
    disposition TEXT, ghost INTEGER DEFAULT 0, note TEXT);
CREATE TABLE rules(id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, rule TEXT);
CREATE TABLE bands(kind TEXT, lo INTEGER, hi INTEGER, name TEXT, effects TEXT);
CREATE TABLE triggers(kind TEXT, trigger TEXT, delta TEXT);
CREATE TABLE items(id TEXT PRIMARY KEY, kind TEXT, dmg TEXT, notes TEXT, omega TEXT);
CREATE TABLE vehicles(id TEXT PRIMARY KEY, realm TEXT, gait TEXT, speed INTEGER,
    hp INTEGER, cargo INTEGER, mounts INTEGER, omega TEXT, note TEXT);
CREATE TABLE prices(key TEXT PRIMARY KEY, omega TEXT);
CREATE TABLE encounters(tbl TEXT, lo INTEGER, hi INTEGER, result TEXT);
CREATE TABLE hooks(id TEXT PRIMARY KEY, hook TEXT, clock_days INTEGER,
    elapsed INTEGER DEFAULT 0, resolved INTEGER DEFAULT 0);
CREATE TABLE save(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE attributes(attr TEXT PRIMARY KEY, score INTEGER);
CREATE TABLE inventory(item TEXT PRIMARY KEY, qty TEXT, note TEXT);
CREATE TABLE threats(threat TEXT PRIMARY KEY, urgency TEXT);
CREATE TABLE log(ts INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, entry TEXT);
""")

# ---------------- TIMELINE ----------------
tl = [
("c.2100","Before","The Long Plenty","Cities were rooted. Power came from oil and split atoms. Nobody had heard of aether."),
("2247","Before","First Vein Struck","A drilling rig in the Kesh Basin breached a seam of luminous blue matter that powered a whole province off one cask. Aether entered the world."),
("2258-2390","Before","The Aether Century","Every nation raced to tap the veins. Cities grew fat and vertical. The veins were assumed infinite."),
("2391","Sundering","The Drawing Down","The veins began to migrate - moving through the crust like weather. Nations built pipelines to chase them. The pipelines failed."),
("2394","Sundering","The Sundering","Catastrophic release across nine continents at once. Whether it was war, industrial accident, or the aether itself defending its migration is the oldest argument in the world. The atmosphere caught fire in bands. Coasts drowned. The ground became the Ashlands."),
("2395-2412","Sundering","The Choking Years","An estimated nine in ten died. The survivors were those underground, those at sea, and those with sealed air."),
("2413","Wandering","The First Haul","Ironhaven's ancestor-city raised itself on salvaged rail-cradles and moved for the first time, chasing a vein. It survived the season. Everyone copied it."),
("2440-2500","Wandering","The Scramble","Every settlement that could move, moved. Every settlement that could not, died or was eaten. The classes of gait were fixed in this period."),
("2477","Wandering","The Devouring of Kesh","The first city-eating on record. Bellowmarch's predecessor took a rover-town whole for its fuel. The Technocrats afterwards argued it was thermodynamically inevitable. This is now doctrine."),
("2501","Wandering","The Charter of Docks","The Guilds formalised trade law and minted the Omega. Commerce became the only thing all factions honoured."),
("2544","Wandering","The Ascension of Perpetua","The first city to take permanently to the air and never land."),
("2560s","Wandering","The Deep Silence","The undersea colonies sealed their locks and largely stopped answering. Nobody agrees why."),
("2601","Wandering","The Rooted Schism","Anarchist preachers began claiming the storms had peaked and land could be settled again. The Technocrats declared the doctrine a capital heresy."),
("2677","Present","The current season","Cragmaw walks the Brass Meridian and is hungry. Tallow Run has been eaten. The player is somewhere in the ash."),
]
c.executemany("INSERT INTO timeline VALUES(?,?,?,?)", tl)

# ---------------- GLOSSARY ----------------
terms = [
("Aether","substance","Luminous blue matter drawn from migrating subterranean veins. Powers engines, buoyancy rings, and weapons. Charged by the cell, traded by the cask. Prolonged exposure causes the aetheric sensitivity some engineers call hearing the machine."),
("Ashlands","geography","The poisoned surface of the world. Storm-lashed, chemically foul, unbreathable without a rebreather for more than a few hours. Where the cities walk."),
("The Haul","doctrine","The governing law of the age: cities move to chase veins and flee storms, and the strong consume the weak for fuel and parts. Technocrat doctrine holds this is natural law; the Rooted call it a suicide pact."),
("Intake","architecture","The grinding jaw at the front of a predator city, where captured settlements are dragged in. Also called the Jaw."),
("Gut-decks","architecture","The lowest inhabited tier of a Devourer, behind the intake, where dismantling crews live and work. Class in a moving city is measured in altitude."),
("Crown","architecture","The topmost tier, where the ruling class breathes filtered air and keeps glass gardens."),
("Omega","economy","The world's coin, symbol used in Guild ledgers. Brass, struck with an omega on both faces - the last letter, for the world after the end. One Sovereign is a hundred Omega."),
("Sovereign","economy","Guild scrip worth a hundred Omega, honoured on any dock in the world. The only paper anyone trusts."),
("Pressure-pearl","economy","Undersea barter currency, roughly fifty Omega. Grown, not mined; nobody surface-side knows how."),
("Vein-cask","economy","A sealed cask of raw aether. Worth hundreds of Omega and capable of levelling a district if mishandled."),
("Brass Meridian","geography","The great circular route the megacities walk, following the annual vein migration. Most of the world's trade and nearly all its piracy happens on or above it."),
("Cloud-sea","geography","The permanent cloud layer above the Ashlands. Sky-holds float in it; airship trade-lanes cross it."),
("Stillfields","geography","A region of cities that stopped moving and died. Storm-locked, salvage-rich, and reputedly haunted. Strider country."),
("Drowned Lands","geography","The flooded former coasts, home to the flotillas above and the deep-holds below."),
("Gleaner","people","Clans who follow the predator cities on foot or in light rigs, living off what the treads crush. The Cinderkin are one such clan."),
("Chartist","people","Guild cartographers who hold a legal monopoly on maps of city routes, vein migrations, and storm tracks. Selling an unlicensed chart is a hanging offence."),
("Rooted","people","Anarchist movement preaching that the cities should stop and settle. Saboteurs to the Technocrats, saints to the survivors of eaten towns."),
("Technomancer","people","An engineer with aetheric sensitivity strong enough to read a machine's condition by touch. Rare, valuable, and generally distrusted."),
("Limpet","settlement","A parasite town clamped to a larger city's flank, sipping its steam and gleaning its scrap-chutes."),
("Longtown","settlement","A segmented city on jointed legs, each ward its own political unit. Also called a centipede-city."),
("Devourer","settlement","A megacity of fifty thousand or more with a working intake. Ten exist. They are the apex of the world."),
("Roller","settlement","A city built around great wheels. Fastest thing on flat ash and infamous for catastrophic turns."),
("Wyrm","settlement","A boring city that travels underground, surfacing to trade and vent. Beyond the reach of any intake."),
("Migrant","settlement","A flying city that never lands, refuelled in the air. Perpetua is the oldest."),
("Sky-hold","settlement","A city floated on aether buoyancy rings and moored by cables to peaks below the cloud-sea."),
("Deep-hold","settlement","A sealed undersea colony. Older than the Haul, richer than admitted, and almost entirely closed."),
("Rebreather","equipment","Mask and filter assembly required to breathe Ashlands air. Filters last roughly forty-eight hours and cost five Omega."),
("Dust-crawler","equipment","The common tracked utility rig of the ash. Cargo mule, mobile cover, and battering ram."),
("Road-reaver","equipment","An armed raider chassis, the standard war-rig of gleaner clans and city outriders."),
("Slug-revolver","equipment","Brass-framed six-shot handgun. A kept revolver is worth more than a life out here."),
("Engine-shrine","culture","Gut-deck chapels where crews pray to pressure. Doctrinally tolerated by the Technocrats because it keeps the stokers steady."),
("The Sundering","history","The catastrophe of 2394 that ended the rooted world. Cause still disputed after three centuries."),
("Sanity band","rules","The named range your mind currently occupies: Steady, Disturbed, Unravelling, Insane, Psychotic, Lost. Each carries mechanical effects."),
("Morality band","rules","Honored, Grey, Feared, or Dreaded. Dreaded characters pay a quarter more for everything and may be barred from lawful ports."),
("Speed class","rules","Vehicle and city movement rating from I (city-slow) to V (chase-winner). Chases are resolved on the difference."),
("Permadeath","rules","Death is final. A retired character joins the world as a corpse, a ghost story, or an NPC."),
("Ghost","rules","A hallucination of someone the character killed. Mercy thins them; cruelty adds them. They are not real and cannot harm you directly, which is not the same as being harmless."),
]
c.executemany("INSERT INTO terms VALUES(?,?,?)", terms)

# ---------------- DEEP LORE ----------------
lore = [
("aether_nature","cosmology","What the aether actually is",
 "Nobody knows. Three positions are held seriously. The Technocrats teach it is a mineral phenomenon - a resource with unusual properties, migrating on geological currents, to be patented and refined. The Undersea colonies are said to teach that it is a remnant of something living, and that the Sundering was a response rather than an accident. The Rooted split the difference: they say the aether moves because it is fleeing us, and that a city which stops chasing it may be permitted to stay. What is not in dispute: aether migrates, aether burns, and prolonged contact changes people. Technomancers who work cores unshielded report hearing intent in machinery. Most of them are wrong. Some of them are not."),
("the_haul_argument","doctrine","Why cities eat cities",
 "The Technocrat case is arithmetic. A Devourer burns more fuel in a week than a rover-town gathers in a year. Refining raw vein-aether requires cracking towers that only a megacity can carry. Therefore the small must feed the large or everyone starves - and being eaten is not death, since a taken town's people are absorbed into the Gut-decks as labour. The counter-case, made by the Rooted and quietly by many Guild factors, is that the Haul is a machine for converting people into fuel and that it accelerates: every eaten town makes the eater larger and hungrier. Cragmaw was an engine-city of twelve thousand ninety years ago. It is a hundred and twenty thousand now. Nothing about that curve resolves happily."),
("class_altitude","society","Class is altitude",
 "In a Devourer your station is legible from the deck you sleep on. The Gut works the dismantling yards behind the jaw, breathing metal dust, and its families have worked it for generations. Above them the engine-tier stokers, better fed, deafened by forty. Above them the trade-decks: Guild factors, chandlers, counting houses, the only tier where a person might change their station. At the top the Crown - patent courts, manors, and glass gardens holding the only real greenery most citizens will ever see, guarded by men who will kill for the air itself. Movement upward happens through the Guilds or not at all, which is precisely why the Guilds are tolerated by everyone and loved by no one."),
("the_eaten","society","What happens to a taken town",
 "Within an hour of the intake closing, the town's hull is cut apart on the yards. Within a day its people have been sorted: skilled trades to the engine-tier, the strong to the Gut, children to the works-schools, the old and the wounded to nothing anyone writes down. Names are not kept. A generation later their descendants are simply Cragmaw folk, and the town exists only as a surname or a song. This is why gleaner clans refuse absorption and follow the cities on foot instead, and why the Rooted can always find recruits."),
("gleaner_law","society","The gleaner code",
 "Clans like the Cinderkin live in the wake of the cities, taking what the treads crush. Their law is short and absolute. What the city drops belongs to whoever reaches it. What is on a body belongs to the body's kin. Debts are inherited. Blood is answered. They do not take absorption into a city under any circumstances, considering it a slower death than starving. They read the ash the way Chartists read maps, and they do not forget a face."),
("chartist_monopoly","economy","Why maps are worth more than guns",
 "A city's survival depends on knowing where the veins are going and where the storms will be. That knowledge is compiled hourly in Chartist halls from semaphore and heliograph relays and sold under Guild licence at ruinous prices. The monopoly is enforced by hanging, and enforced enthusiastically, because the alternative is a world where anyone can predict a Devourer's course - which would end the Haul, and with it the Guild's position as the only body every faction must deal with. There is a persistent rumour that the Chartists sell deliberately flawed charts to cities the Guild wants eaten."),
("rootstead","myth","The city that stopped",
 "Somewhere in the Stillfields, the Rooted say, a city set down its engines and did not die. They call it Rootstead. Pilgrims cross the dead lands looking for it and mostly do not return; the few who do bring back soil that is said to grow things. The Technocrats treat the story as sedition and the Guilds treat it as bad for business. What is verifiable: the Stillfields contain dozens of stopped cities, all of them corpses, and the storms in that region have measurably weakened over sixty years. Which means the Rooted's central claim - that the world is healing and the running is now habit rather than necessity - is not obviously false."),
("the_deep_silence","mystery","Why the colonies sealed",
 "For a century the undersea holds traded openly: relics, pressure-pearls, and pre-Sundering knowledge nobody above had kept. Then across the 2560s, one by one, they closed their locks. Pearlgate still trades at set hours through a sealed port and will not discuss it. Vellglass Deep answers nothing. The Quiet Vault has been silent for three hundred years with its lights still burning. The surface theories are: plague, schism, something found in the deep trenches, or a decision that the surface was not worth the contact. The Guilds, who ally with the colonies commercially, are conspicuously incurious."),
("sky_law","law","Dock-law and the tithe",
 "Sky-holds own no territory and grow no food, so they sell order. Any ship mooring at a hold submits to dock-law: weapons bonded, cargo manifested, disputes settled by the harbourmaster whose ruling is final and immediate. In exchange the hold guarantees safe berth, and that guarantee is why the trade-lanes function. Sky Pirates exist in the gap between holds, where dock-law does not reach, and every corsair captain knows exactly how far that gap extends."),
("aetheric_sensitivity","people","Technomancers",
 "Perhaps one in four thousand can feel a machine's condition through contact with a live aether core - a fault as an ache, a fracture as a wrongness, sometimes an image. The Guilds pay them extremely well and watch them closely. The Technocrats license them. The engine-shrines venerate them. The sensitivity worsens with exposure: late-stage technomancers report machinery speaking with intent, and the medical position is that this is aetheric poisoning producing psychosis. The theological position, held quietly in the Gut-decks, is that the machines are simply louder to those who can hear."),
]
c.executemany("INSERT INTO lore VALUES(?,?,?,?)", lore)

# ---------------- CITIES (the register) ----------------
cities = [
(1,"Cragmaw","tread","Devourer","120000","II","Technocrat","apex","Ate Tallow Run this season. Its Throat canyon is the one boarding point."),
(2,"Bellowmarch","tread","Devourer","82000","II","Technocrat","apex","War-city. Carries siege-rams instead of cargo; hunts other Devourers."),
(3,"The Ninth Cog","tread","Devourer","64000","I","Technocrat","apex","Oldest engine-city running; parts predate the Sundering."),
(4,"Ironhaven","tread","Engine-city","31000","II","Guild","trade","Fairest of the predators. The Cinderlark's saboteur boarded here."),
(5,"Slagmother","tread","Engine-city","22000","I","Guild","trade","A foundry that grew a city around it. Sells iron to the things that hunt her."),
(6,"Grindsargent","tread","Engine-city","12400","II","Technocrat","hostile","Penal city. You are sentenced to it, not born on it."),
(7,"Tallow Run","tread","Rover-town","0","III","none","devoured","No-questions scav-port. Devoured mid-2677 with the player on its deck."),
(8,"Ashet","tread","Rover-town","1800","III","Merchant","prey","Follows Cragmaw's wake and eats what it drops. Cowardly, wealthy."),
(9,"The Great Orrery","wheel","Wheel-city","6200","IV","Guild","trade","Twin rims two hundred feet tall; wards built into the turning rims."),
(10,"Gutterlight","wheel","Rover-town","3400","III","Anarchist","neutral","The black market on treadwheels. No law but the boss's."),
(11,"Sunderwheel","wheel","Roller","2000","V","free","prey","Holds the flat-run record. Has never turned at speed and survived."),
(12,"Cartwheel","wheel","Drift-village","410","IV","free","prey","Four linked wagon-hulls. Half the population is one family."),
(13,"Pennyfarthing","wheel","Drift-hamlet","90","V","free","prey","One wheel, one mast, ninety souls. Should not work. Does."),
(14,"Highhaunch","leg","Walker-hold","5600","III","Guild","trade","Salvage-baron capital. Steps over the Stillfields on eight legs."),
(15,"Stiltmoor","leg","Walker-hold","4900","III","free","neutral","Four legs, a fortified howdah, a garrison that rents itself out."),
(16,"Kethlan's Stride","leg","Strider-hold","1500","III","free","prey","Named for the engineer who died levelling it. Lists nine degrees, always."),
(17,"Spiderfast","leg","Raider-walker","920","IV","Anarchist","hostile","Six-legged raider city. Comes down cliff faces."),
(18,"The Almsgiver","leg","Walker","830","II","Rooted","prey","Takes refugees off eaten cities. Poor, slow, beloved."),
(19,"Longshanks","leg","Strider","600","IV","free","prey","Two legs only. One bad step from being a monument."),
(20,"The Thousand Feet","segment","Segmented megacity","41000","II","Guild","trade","Two miles of city, forty wards, a parliament that meets by semaphore."),
(21,"Wending Vale","segment","Longtown","7200","II","free","neutral","Nine wards. Crossed the Sorrow Dunes twice."),
(22,"Coilhaven","segment","Longtown","3300","II","free","prey","Coils into a defensive spiral when threatened. Slow to uncoil."),
(23,"Snakebite","segment","Raider-longtown","1200","III","Anarchist","hostile","Sheds tail segments as bait and comes back for them."),
(24,"The Auger","bore","Borer-city","15400","I","Technocrat","trade","Largest borer confirmed. Surfaces twice a year to sell what it found."),
(25,"Wyrmhold","bore","Borer-city","9100","I","free","neutral","Buys deep-ash charts illegally. Knows where the old vaults are."),
(26,"Deepdelve","bore","Borer","4200","I","Guild","trade","Aether-vein miners. Wealthiest per soul in the register."),
(27,"Mole's Rest","bore","Borer-hamlet","300","I","free","safe","Family borer. Sleeps out storm-season underground."),
(28,"Gravewalk","bore","Borer","2600","I","free","strange","Bores through buried pre-Sundering cities. Its people don't discuss the work."),
(29,"Skimmerfell","hover","Hover-city","5100","IV","Technocrat debt","neutral","Largest hover-city. Its fuel debt is generational."),
(30,"Aetherglide","hover","Hover-city","2500","IV","free","neutral","Rides over vein-fields drinking as it goes. Hated by miners."),
(31,"Featherweight","hover","Hover-town","1050","V","free","prey","Stripped to nothing to save fuel. No walls, no guns, no weight."),
(32,"Cushion","hover","Drift-hamlet","120","IV","free","prey","Twelve families on one vent-plate, chasing cheap aether."),
(33,"Perpetua","fly","Migrant city","21000","III","Guild","untouchable","Aloft 240 years. No landing gear at all."),
(34,"Windward Crown","fly","Migrant city","12800","III","Technocrat","armed","Technocrat flagship of the air. Monitors and a patent-court."),
(35,"The Albatross","fly","Migrant","6400","IV","free","trade","Circles the world on the high winds. Trades only at altitude."),
(36,"Stormrider","fly","Corsair city","3000","V","Sky Pirate","hostile","Rides the storm-front edge where no navy follows."),
(37,"Zephyr's Daughter","fly","Migrant town","840","IV","free","prey","Built from three wrecked freighters. Handles like all three."),
(38,"The Last Ascension","fly","Migrant","4100","II","Rooted","failing","Two engines dead of six. Losing a fathom a week. Everyone knows."),
(39,"Nimbushold","buoy","Sky-hold","26000","-","Guild","trade","The great one. Brass cables the width of houses; dock-law absolute."),
(40,"Cloudmoor","buoy","Sky-hold","8300","-","Guild","trade","Second port of the cloud-sea. Cheaper, dirtier, friendlier."),
(41,"Tetherfall","buoy","Sky-hold","2200","-","contested","failing","Pirates cut three of four chains. Hangs at an angle and drifts."),
(42,"Saltmother","water","Raft-city","18700","II","Guild","trade","Largest flotilla. Brokers everything the deep-holds send up."),
(43,"The Thousand Hulls","water","Raft-city","9400","II","free","neutral","Shape changes hourly. No two charts agree."),
(44,"Driftmarket","water","Flotilla","4000","II","Undersea-friendly","trade","Meets the pressure-barges at the locks. Half its trade illegal."),
(45,"The Barnacle Fleet","water","Corsair flotilla","2100","III","Sky Pirate","hostile","Attaches to bigger flotillas, feeds, detaches."),
(46,"Kelpwater","water","Flotilla village","700","I","free","prey","Farms the drowned canopy. Feeds three cities and owes all of them."),
(47,"Pearlgate","deep","Deep-hold","12000","-","Undersea","trade","The only deep-hold that answers hails. Trades at set hours."),
(48,"Vellglass Deep","deep","Deep-hold","unknown","-","Undersea","sealed","Nearest to the Ashlands coast. Relics surface; nothing else does."),
(49,"The Quiet Vault","deep","Deep-hold","unknown","-","none","silent","Sealed 300 years. Lights still burn. Nobody has answered."),
(50,"Sunken Ophir","deep","Deep-hold","0","-","none","dead","Dome breached. Salvage crews go in and mostly come out."),
(51,"Limpet Row","exotic","Parasite town","640","host","Anarchist","tolerated","Clamped to Cragmaw's port flank. Half its black market."),
(52,"The Carrion Court","exotic","Static wreck","1500","0","free","neutral","A dead engine-city colonized by scavengers. Will never move again."),
(53,"Rootstead","exotic","Settled (myth)","?","0","Rooted","myth","The city that chose to stop and lived. Article of faith. Unconfirmed."),
]
c.executemany("INSERT INTO cities VALUES(?,?,?,?,?,?,?,?,?)", cities)

# ---------------- FACTIONS ----------------
facs = [
("technocrats","The Technocrats","Motion is survival; the Haul is natural law.","The ten Devourers",
 "Engineer-lords ruling by aether-patent. Power descends through patent courts and engine-priesthoods; a Technocrat's rank is the machinery he licenses.",0),
("guilds","The Guilds","Contract is sacred; everything else is negotiable.","Sky-holds, docks, the Omega mint",
 "Four great combines - Dockwrights, Provisioners, Lamplighters, Chartists - bound by charter. The only body every faction must deal with.",-15),
("sky_pirates","The Sky Pirates","Nothing above deserves what it has.","Hidden roosts, the gaps between holds",
 "Corsair fleets, many crewed by refugees of eaten cities. Loose confederation, chronic feuding, occasional terrifying unity.",-10),
("undersea","The Undersea Colonies","The surface is a fever; wait it out.","The drowned coasts",
 "Sealed deep-holds trading through locks. Governance unknown surface-side. Allied to the Guilds commercially and to nobody otherwise.",0),
("rooted","The Rooted (Anarchists)","Stop running.","Cells, pilgrim roads, the Stillfields",
 "A movement, not a state: preachers, engine-saboteurs, and refugee shelters. Infiltrated by everyone, extinguished by no one.",0),
("cinderkin","The Cinderkin","We live off what the cities crush. Including debts.","Cragmaw's wake",
 "A gleaner clan of roughly forty, riding road-reavers. Inherits debts, answers blood, never forgets a face.",-100),
]
c.executemany("INSERT INTO factions VALUES(?,?,?,?,?,?)", facs)
rels = [("technocrats","merchants","ally"),("technocrats","sky_pirates","enemy"),("technocrats","undersea","enemy"),
("technocrats","rooted","enemy"),("guilds","undersea","ally"),("guilds","technocrats","enemy"),
("guilds","sky_pirates","enemy"),("sky_pirates","rooted","ally"),("sky_pirates","guilds","enemy"),
("undersea","guilds","ally"),("undersea","sky_pirates","enemy"),("rooted","sky_pirates","ally"),
("cinderkin","technocrats","enemy")]
c.executemany("INSERT INTO faction_rel VALUES(?,?,?)", rels)

# ---------------- NPCS ----------------
c.executemany("INSERT INTO npcs VALUES(?,?,?,?,?,?,?)", [
("vell","Captain Vell","alive","the Cinderlark, cloud-sea","hostile-suspicious",0,"Saw the deserter jump. Survived the sabotage."),
("wick","Wick","dead","the rise above Tallow Run","-",1,"Cinderkin boy. Spared the player; was not spared. Haunts."),
("cinderkin_clan","The Cinderkin","hunting","Cragmaw's wake","blood-feud",0,"~40 strong. Do not yet know the player's face."),
("skiff_captain","The scattergun captain","alive","airborne, fled Tallow Run","wary-hostile",0,"Beat the player's attempted takeover. Has their measure."),
])

# ---------------- RULES / BANDS / TRIGGERS ----------------
rules = [
("dice","Core resolution: d20 + attribute modifier vs DC. Modifier = (score - 10) // 2."),
("dice","DC ladder: trivial 5, easy 8, standard 11, hard 14, very hard 17, heroic 20."),
("dice","Natural 20 is a critical success with a bonus detail; natural 1 is a fumble with a complication."),
("dice","Opposed actions: both roll d20 + mods, ties go to the defender."),
("dice","Multi-action penalty: -2 per extra action attempted in one beat."),
("chase","Chases resolve on speed class difference, not raw Agility. On foot versus a vehicle is an automatic loss unless terrain intervenes."),
("combat","Ammunition is tracked verbatim every combat panel: loaded and spares."),
("combat","Enemy counts are stated numerically at first contact and in every panel after."),
("combat","If the player owns or can reach a vehicle, escape and combat options must include it explicitly."),
("combat","Wounds taken while pain-immune are tracked silently; the player learns of them only by visible blood or by checking."),
("narrative","Named NPC deaths are permanent and propagate: kin, bounties, rumour."),
("narrative","A chained order (do 1, then 3, then 2) resolves in sequence and pauses at the first failed step for a new decision."),
("narrative","Dice results are never retconned. GM framing errors may be corrected."),
("world","Clocks advance in days; hooks with a clock tick whether or not the player engages them."),
("world","Prices shift with market events; a Dreaded reputation adds a quarter to every price the player pays."),
]
c.executemany("INSERT INTO rules(category,rule) VALUES(?,?)", rules)

c.executemany("INSERT INTO bands VALUES(?,?,?,?,?)", [
("sanity",80,100,"Steady","No penalty."),
("sanity",60,79,"Disturbed","Hallucinations at scene edges; -1 social."),
("sanity",50,59,"Unravelling","Persistent hallucinations; DC 11 will check to act calmly under stress."),
("sanity",30,49,"Insane","Rage state: max damage, damage resistance, pain immunity, -4 ranged; DC 14 control check each combat turn or the GM chooses the action."),
("sanity",1,29,"Psychotic","GM may seize actions; friend/foe confusion; self-harm risk."),
("sanity",0,0,"Lost","Character retired to the world as a horror. Permadeath-equivalent."),
("morality",80,100,"Honored","Prices -10%; faction quests open."),
("morality",40,79,"Grey","No modifier."),
("morality",11,39,"Feared","Intimidate +2; lawful NPCs wary."),
("morality",0,10,"Dreaded","Prices +25%; lawful ports may bar entry; dark options unlock; bounty risk."),
])

c.executemany("INSERT INTO triggers VALUES(?,?,?)", [
("sanity_loss","kill_innocent","-8"),("sanity_loss","kill_helpless_or_child","-15"),
("sanity_loss","betray_mercy_shown_to_you","-10"),("sanity_loss","witness_atrocity","-5"),
("sanity_loss","drug_cocktail","-5"),("sanity_loss","haunting_scene","-2"),
("sanity_gain","genuine_mercy","+3..+5"),("sanity_gain","rest_safe","+2"),
("sanity_gain","confession_or_amends","+5"),("sanity_gain","iron_will_dc14","+3 and ghosts mute one scene"),
("morality","murder_of_innocent","-20"),("morality","kill_child","-25"),("morality","betrayal","-10"),
("morality","torture","-10"),("morality","violent_theft","-5"),("morality","mercy_at_cost","+10..+20"),
("morality","free_a_captive","+5"),("morality","honest_dealing","+2"),("morality","protect_weak","+10"),
])

# ---------------- ITEMS / VEHICLES / PRICES ----------------
c.executemany("INSERT INTO items VALUES(?,?,?,?,?)", [
("slug_revolver","weapon","2d6","Six-wheel, fast, no slow reload","60-120"),
("steam_harpoon_gun","weapon","3d6","One shot, reload takes a turn, doubles as a terrain tool","180"),
("scattergun","weapon","3d6 close / 1d6 far","Devastating within arm's reach","150"),
("salvage_blade","weapon","1d6+STR","Silent; every scavenger carries one","25"),
("rebreather","gear","-","Required in the Ashlands; one filter per 48h","80"),
("rebreather_filter","gear","-","Consumable","5"),
("aether_cell","gear","-","Fuel and charge unit","40-80"),
("cinderkin_tokens","gear","-","Clan disguise. Lethal if seen through","-"),
("ashlands_chart","gear","-","Contraband unless Guild-licensed","50-200"),
])
c.executemany("INSERT INTO vehicles VALUES(?,?,?,?,?,?,?,?,?)", [
("ash_skiff","ground","wheels",5,8,1,0,"150","Dust-surfer. Fast, fragile, storm-bait."),
("dust_crawler","ground","tracks",2,30,4,1,"300-800","Ram deals 2d6+speed."),
("millipede_crawler","ground","segmented legs",2,40,6,2,"900-1600","Sheds damaged segments and keeps rolling."),
("strider","ground","legs",3,20,2,1,"1200","Ignores wreck terrain; a knee shot is a mobility kill."),
("road_reaver","ground","wheels",4,26,3,2,"2000+","Standard clan war-rig."),
("mole_rig","under","drill",1,34,3,0,"2500","Immune to storms and pursuit while under."),
("hover_sled","ground/air","aether cushion",4,12,1,0,"1800","Any terrain; drinks cells."),
("aether_skiff","air","buoyancy",4,18,2,1,"3000-5000","One to three crew. The dream."),
("freighter","air","buoyancy",2,60,10,2,"15000+","Cinderlark-class Meridian workhorse."),
("corsair","air","buoyancy",5,30,3,3,"not sold","Boarding harpoons."),
("pressure_barge","sea","screw",2,40,8,1,"4000","Surface trader for deep-hold locks."),
("skute","deep","screw",3,14,1,0,"3500","Two souls. Smugglers' darling."),
])
c.executemany("INSERT INTO prices VALUES(?,?)", [
("meal","1-2"),("rebreather_filter","5"),("berth_night","3-10"),("slug_round","2"),
("revolver","60-120"),("rifle","200"),("freighter_passage_leg","20-50"),
("wage_bellows_shift","2"),("wage_torch_crew","3"),("wage_still_hand","4"),
("wage_hammer_hand","4"),("wage_rigger","6"),("wage_courier_run","10"),("wage_engineer","12+"),
])

# ---------------- ENCOUNTERS ----------------
enc = [("ashlands",1,3,"Ash-storm: shelter or vehicle checks; one filter consumed"),
("ashlands",4,6,"Gleaner band (2d4), disposition set by reputation"),
("ashlands",7,9,"Wreck with salvage; 30% chance of a guardian"),
("ashlands",10,12,"Predator city on the horizon: reroute or risk its road"),
("ashlands",13,14,"Rooted pilgrims or a refugee column"),
("ashlands",15,16,"Clan road-reavers (Cinderkin if the feud is live)"),
("ashlands",17,18,"Aether-vein shimmer: markable, chart value 50-200 Omega"),
("ashlands",19,19,"Sky wreck, freshly fallen"),
("ashlands",20,20,"Something out of the deep ash: a borer wake, or worse"),
("cloudsea",1,4,"Pirate corsair shadowing"),("cloudsea",5,8,"Storm-cell: mast and engine checks"),
("cloudsea",9,12,"Guild convoy: passage, work, or suspicion"),("cloudsea",13,15,"Sky-hold tithe post"),
("cloudsea",16,18,"Derelict adrift; salvage rights contested"),
("cloudsea",19,20,"A migrant city passing overhead, tankers rising to meet it")]
c.executemany("INSERT INTO encounters VALUES(?,?,?,?)", enc)

# ---------------- HOOKS ----------------
c.executemany("INSERT INTO hooks(id,hook,clock_days) VALUES(?,?,?)", [
("cinderlark_saboteur","The face the dying core showed you crews somewhere on the Meridian. Vell survived and remembers you.",None),
("cinderkin_feud","Forty kin will read the wreck-field and the boy. The tokens you carry can disguise you or damn you.",7),
("rootstead_myth","Rooted pilgrims pay for escort into the Stillfields, hunting the city that chose to stop.",None),
("wyrm_charter","A borer-city surfaces near Gutterlight buying deep-ash charts. The Chartists say no; Omega says maybe.",None),
])

# ---------------- SAVE ----------------
c.executemany("INSERT INTO save VALUES(?,?)", [
("character","Sky-born Engineer (Technomancer, Balanced)"),("hp","10"),("hp_max","26"),
("sanity","48"),("morality","0"),("omega","60"),("day","1"),
("location","Tallow Run, being devoured by Cragmaw; on foot, crawler and haul lost beyond the tread-line"),
])
c.executemany("INSERT INTO attributes VALUES(?,?)", [
("strength",13),("agility",11),("endurance",6),("intelligence",12),("perception",14),
("mechanical_prowess",14),("steam_mastery",11),("aetheric_affinity",13)])
c.executemany("INSERT INTO inventory VALUES(?,?,?)", [
("slug_revolver","1","6 loaded, 6 spare"),("salvage_blade","1",""),
("cinderkin_tokens","1 set","disguise; lethal if seen through"),("rebreather","1","~40h of filter left")])
c.executemany("INSERT INTO threats VALUES(?,?)", [
("Cragmaw's advance","immediate"),("Cinderkin blood-feud","clock"),("The skiff captain","background")])
c.execute("INSERT INTO log(day,entry) VALUES(1,'Database built. Tallow Run falling; player on foot at the tread-line.')")

con.commit()
n = sum(c.execute(f"SELECT COUNT(*) FROM {t[0]}").fetchone()[0]
        for t in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
print("tables:", c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0], "rows:", n)
con.close()
