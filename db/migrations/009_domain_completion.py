#!/usr/bin/env python3
"""Expansion 9.0 - domain completion.

The coverage analysis found fourteen places where the world was described but could not be
played: no fatigue, no thirst, no healing over time, no conditions that worsen, no rules
for being outnumbered, no altitude, no vehicle damage, no owned-rig state, no companions,
and cities that were registry entries rather than things in motion. This closes them.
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
-- ============ HEALTH AND SURVIVAL ============
CREATE TABLE IF NOT EXISTS fatigue_levels(
  lo INTEGER, hi INTEGER, name TEXT, effect TEXT, recovery TEXT, PRIMARY KEY(lo,hi));
CREATE TABLE IF NOT EXISTS need_levels(
  need TEXT, lo INTEGER, hi INTEGER, name TEXT, effect TEXT, PRIMARY KEY(need,lo));
CREATE TABLE IF NOT EXISTS healing(
  severity TEXT PRIMARY KEY, untended_days TEXT, treated_days TEXT, rest_bonus TEXT,
  complication_chance TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS condition_rules(
  id TEXT PRIMARY KEY, rule TEXT, example TEXT);
CREATE TABLE IF NOT EXISTS condition_progression(
  condition TEXT, day_offset INTEGER, becomes TEXT, note TEXT,
  PRIMARY KEY(condition, day_offset));

-- ============ COMBAT ============
CREATE TABLE IF NOT EXISTS armour(
  id TEXT PRIMARY KEY, name TEXT, value INTEGER, covers TEXT, mobility INTEGER,
  weight TEXT, notes TEXT, omega TEXT);
CREATE TABLE IF NOT EXISTS group_rules(
  id TEXT PRIMARY KEY, situation TEXT, effect TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS morale(
  lo INTEGER, hi INTEGER, name TEXT, behaviour TEXT, PRIMARY KEY(lo,hi));

-- ============ FLIGHT ============
CREATE TABLE IF NOT EXISTS altitude_bands(
  band TEXT PRIMARY KEY, metres TEXT, air TEXT, effect TEXT, who);
CREATE TABLE IF NOT EXISTS air_maneuvers(
  id TEXT PRIMARY KEY, name TEXT, dc INTEGER, seconds REAL, min_speed INTEGER,
  effect TEXT, failure TEXT);
CREATE TABLE IF NOT EXISTS vehicle_damage(
  id TEXT PRIMARY KEY, realm TEXT, system TEXT, hp_share TEXT, effect TEXT, repair TEXT);
CREATE TABLE IF NOT EXISTS fall_damage(
  lo_m INTEGER, hi_m INTEGER, damage TEXT, effect TEXT, PRIMARY KEY(lo_m));

-- ============ VEHICLES ============
CREATE TABLE IF NOT EXISTS vehicle_state(
  id TEXT PRIMARY KEY, template TEXT, name TEXT, hp INTEGER, hp_max INTEGER,
  fuel REAL, water REAL, cargo_used INTEGER, crew TEXT, damage TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS fuel_burn(
  realm TEXT, speed_class INTEGER, per_hour TEXT, terrain_mod TEXT, PRIMARY KEY(realm,speed_class));
CREATE TABLE IF NOT EXISTS vehicle_upgrades(
  id TEXT PRIMARY KEY, name TEXT, applies_to TEXT, effect TEXT, cost_omega TEXT, dc INTEGER);

-- ============ GROUPS ============
CREATE TABLE IF NOT EXISTS party(
  id TEXT PRIMARY KEY, name TEXT, role TEXT, hp INTEGER, hp_max INTEGER, morale INTEGER,
  loyalty INTEGER, skills TEXT, wants TEXT, status TEXT DEFAULT 'with you');
CREATE TABLE IF NOT EXISTS clan_state(
  clan TEXT PRIMARY KEY, strength INTEGER, morale INTEGER, pursuit_distance TEXT,
  knows_face INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, note TEXT);
CREATE TABLE IF NOT EXISTS reputation_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, faction TEXT, delta INTEGER, cause TEXT);

-- ============ CITIES ============
CREATE TABLE IF NOT EXISTS city_state(
  city TEXT PRIMARY KEY, region TEXT, course TEXT, speed_kph REAL, hunger INTEGER,
  hunting TEXT, days_to_contact TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS districts(
  id TEXT PRIMARY KEY, city TEXT, tier TEXT, name TEXT, what_happens_here TEXT,
  danger TEXT, access TEXT);
CREATE TABLE IF NOT EXISTS city_services(
  city_class TEXT, service TEXT, availability TEXT, price_mod REAL, note TEXT,
  PRIMARY KEY(city_class, service));
""")

# ---------------------------------------------------------------- FATIGUE
c.executemany("INSERT OR REPLACE INTO fatigue_levels VALUES(?,?,?,?,?)", [
 (0, 16, "Rested", "No penalty.", "-"),
 (17, 24, "Tired", "-1 to all actions. Sanity does not recover.", "4 hours sleep clears it"),
 (25, 36, "Weary", "-2 all; DC 11 to stay alert on watch.", "6 hours sleep"),
 (37, 48, "Exhausted", "-4 all; hallucination checks at DC 12 regardless of sanity band.",
  "8 hours sleep, and a day of reduced effort"),
 (49, 72, "Breaking", "-6 all; microsleeps. Any failed roll may mean unconsciousness.",
  "12 hours; recovery is not immediate"),
 (73, 999, "Collapse", "Unconscious where you stand. This is how people die in the ash.",
  "Days. Assume lasting harm."),
])

# ---------------------------------------------------------------- HUNGER / THIRST
c.executemany("INSERT OR REPLACE INTO need_levels VALUES(?,?,?,?,?)", [
 ("thirst", 0, 12, "Watered", "No penalty."),
 ("thirst", 13, 24, "Dry", "-1 all. Ration discipline becomes a topic."),
 ("thirst", 25, 48, "Thirsting", "-3 all; endurance checks at disadvantage."),
 ("thirst", 49, 72, "Failing", "-5 all; 1 HP per 6 hours."),
 ("thirst", 73, 999, "Terminal", "Unconscious, then dead. Three days is the outer limit."),
 ("hunger", 0, 24, "Fed", "No penalty."),
 ("hunger", 25, 72, "Hungry", "-1 all after the second day."),
 ("hunger", 73, 168, "Starving", "-3 all; healing stops entirely."),
 ("hunger", 169, 999, "Wasting", "-5 all; permanent endurance loss on recovery."),
])

# ---------------------------------------------------------------- HEALING
c.executemany("INSERT OR REPLACE INTO healing VALUES(?,?,?,?,?,?)", [
 ("moderate", "10-14 days", "5-7 days", "+1 HP per full day of rest", "1 in 6 untreated",
  "Most fights leave this. It is why people stop fighting."),
 ("severe", "6-10 weeks, badly", "3-5 weeks", "+1 HP per day of rest, half otherwise", "1 in 3 untreated",
  "A severe wound ends the season for most people."),
 ("critical", "does not heal untreated", "4-8 weeks after surgery", "rest only", "1 in 2",
  "Survivable only where there is a surgeon, which is almost nowhere."),
 ("catastrophic", "death", "days, if treated within minutes", "-", "near certain",
  "The window is measured in minutes, not days."),
 ("crippling", "permanent", "permanent without a deep-hold surgeon", "-", "-",
  "The body stops being an argument and becomes a fact."),
 ("fatal", "death", "death", "-", "-", "No."),
])

# ---------------------------------------------------------------- CONDITION PROGRESSION
c.executemany("INSERT OR REPLACE INTO condition_progression VALUES(?,?,?,?)", [
 ("bleeding", 0, "bleeding", "Untended, this does not stop on its own."),
 ("bleeding", 1, "infection", "An open wound in ash chemistry is contaminated by definition."),
 ("infection", 2, "sepsis", "Fever, then confusion, then the rest of it."),
 ("infection", 1, "infection", "-1 HP per day and worsening."),
 ("broken_ribs", 14, "healed", "If rested. If not, it becomes a punctured lung on a 1 in 6."),
 ("crippled_leg", 28, "permanent_limp", "Without a splint and rest, it sets wrong."),
 ("concussed", 3, "healed", "Rest. Repeated concussion does not fully clear."),
 ("aether_burn", 7, "healed", "Away from live cores. Otherwise it compounds."),
 ("exhaustion", 1, "healed", "Eight hours of sleep."),
 ("filter_failure", 0, "hypoxia", "Minutes, not hours."),
])
# the states progression can reach must exist as conditions
c.executemany("INSERT OR REPLACE INTO conditions VALUES(?,?,?,?,?,?)", [
 ("sepsis", "Sepsis", "critical", "-2 cumulative per day; fever and confusion; hallucination checks",
  "3-5 days to death", "Surgery and clean water, DC 16. Rarely available."),
 ("hypoxia", "Hypoxia", "critical", "-4 all, vivid hallucinations, unconsciousness in minutes",
  "minutes", "A fresh filter, immediately."),
 ("permanent_limp", "Permanent limp", "severe", "Speed one class lower, permanently", "permanent",
  "Deep-hold surgery, 400 Omega"),
 ("suppressed", "Suppressed", "moderate", "-3 to act; must take cover or move before attacking",
  "while incoming fire continues", "Break line of sight, or return fire"),
 ("pinned", "Pinned", "severe", "Cannot move from cover without a DC 13 nerve check",
  "while under aimed fire", "Suppress them back, or someone moves for you"),
 ("deafened", "Deafened", "moderate", "-4 hearing perception; cannot hear orders or approach",
  "1d6 hours after a blast", "Time"),
 ("flash_blind", "Flash-blinded", "moderate", "-6 sight for 1d4 rounds, -2 after",
  "1d4 rounds then fading", "Time; close the eyes before the flash if you can"),
 ("hypothermia", "Hypothermia", "severe", "-3 all; dexterity gone first; judgement second",
  "hours", "Shelter, dry clothing, heat"),
 ("poisoned_ash", "Ash poisoning", "severe", "-2 all, worsening 1 per day of exposure",
  "until out of the ash", "Clean air and water; the lungs never fully clear"),
 ("drowning", "Drowning", "critical", "Unconscious in 1d3 rounds, dead in 3 more", "immediate",
  "Air, immediately"),
])

c.executemany("INSERT OR REPLACE INTO condition_rules VALUES(?,?,?)", [
 ("worst_applies", "Penalties of the same kind do not stack; the worst applies.",
  "Weary (-2) and Thirsting (-3) together give -3, not -5."),
 ("different_kinds_stack", "Penalties of different kinds do stack, to a floor of -8.",
  "Thirsting (-3, survival), concussed (-2, injury) and suppressed (-3, tactical) gives -8."),
 ("floor", "No accumulation can exceed -8. Past that the character is not rolling; they are failing.",
  "A character at -8 who takes another penalty is simply unable to act meaningfully."),
 ("critical_overrides", "A critical condition overrides all lesser ones and sets the scene.",
  "Bleeding out or drowning is the only thing happening; nothing else is rolled."),
 ("treatment_order", "Treat critical first, then bleeding, then everything else.",
  "Splinting a leg while an artery is open is a way of watching someone die tidily."),
 ("progression_on_time", "Conditions progress when time passes, not when the story remembers them.",
  "Untreated bleeding becomes infection after a day; infection becomes sepsis two days later."),
])

# ---------------------------------------------------------------- ARMOUR
c.executemany("INSERT OR REPLACE INTO armour VALUES(?,?,?,?,?,?,?,?)", [
 ("oilskin", "Oilskin coat", 0, "torso, arms", 0, "light",
  "No protection from anything but ash and weather. Everyone has one.", "12"),
 ("yard_leathers", "Yard leathers", 1, "torso, arms, thighs", 0, "moderate",
  "Dismantling-crew kit. Turns a glancing cut, not a slug.", "45"),
 ("guild_plate", "Guild dock-plate", 2, "torso", -1, "heavy",
  "Stamped chest and back plate. Warden standard.", "160"),
 ("technocrat_harness", "Technocrat harness", 3, "torso, shoulders, skull", -2, "very heavy",
  "Licensed. Wearing one unlicensed is itself an offence.", "600"),
 ("pressure_weave", "Pressure-weave", 3, "everything but the head", 0, "moderate",
  "Undersea shear-thickening composite. The best armour in the world, and it rots topside in a month.", "1200"),
 ("scrap_cuirass", "Scrap cuirass", 2, "torso", -2, "heavy",
  "Cut from tread-plate. Heavy, loud, and free if you can lift it.", "30"),
 ("rebreather_hood", "Reinforced hood", 1, "skull, face", 0, "light",
  "Ashglass lens in a padded hood. Protects the one thing you cannot replace.", "70"),
])

# ---------------------------------------------------------------- GROUP RULES
c.executemany("INSERT OR REPLACE INTO group_rules VALUES(?,?,?,?)", [
 ("outnumbered_2", "Two against one", "-2 to defend; each additional attacker after the second adds -1",
  "Numbers tell fast in a real fight."),
 ("outnumbered_3", "Three or more against one", "-4 to defend; flanking is automatic for them",
  "This is how people die who could fight."),
 ("allies_present", "Fighting alongside allies", "+1 per ally engaged, to a maximum of +3",
  "Someone else to shoot at is worth more than any weapon."),
 ("focus_fire", "Several attackers, one target", "Second and later attackers on the same target gain +2",
  "Attention is finite."),
 ("group_initiative", "Who acts first in a group fight",
  "One roll per side; ties resolve to whoever is not surprised",
  "Individual initiative in a nine-body fight is unplayable."),
 ("morale_check", "When a side loses a third of its strength, or its leader",
  "Morale check against the group's morale value; failure means withdrawal, not rout",
  "Most fights end before everyone is dead."),
 ("leader_down", "The leader falls", "-4 to the group's next morale check", "Clans notice."),
 ("nowhere_to_run", "Cornered", "+4 morale; they fight to the end", "Cutting off the retreat is usually a mistake."),
])
c.executemany("INSERT OR REPLACE INTO morale VALUES(?,?,?,?)", [
 (0, 5, "Broken", "Flees at first blood; will surrender or scatter."),
 (6, 10, "Wavering", "Fights while winning. Withdraws the moment it turns."),
 (11, 15, "Steady", "Fights to a third losses, then reassesses."),
 (16, 19, "Hard", "Fights past sense. Withdraws only on order."),
 (20, 25, "Fanatical", "Does not withdraw. Clan blood-debt, or doctrine."),
])

# ---------------------------------------------------------------- FLIGHT
c.executemany("INSERT OR REPLACE INTO altitude_bands VALUES(?,?,?,?,?)", [
 ("ground", "0-200 m", "breathable with a filter", "No flight effects. Everything can reach you.", "all"),
 ("low", "200-800 m", "thin but survivable", "Ground fire reaches you. Turbulence over hot ground: -1 handling.", "airships, skimmers"),
 ("lane", "800-2500 m", "thin; masks at the upper end", "The trade lanes. Standard operating band.", "airships"),
 ("cloud_sea", "2500-4000 m", "masks required", "Sky-holds float here. Cover from below; blind above.", "airships, sky-holds"),
 ("high", "4000-6000 m", "masks and heat", "Above most guns. Lift falls off: -2 to climb further. Cold injury risk.", "corsairs running silent"),
 ("ceiling", "6000 m+", "not survivable long", "Hydrogen expands and must be valved. Engines starve. Every minute costs.", "nothing, for long"),
])
c.executemany("INSERT OR REPLACE INTO air_maneuvers VALUES(?,?,?,?,?,?,?)", [
 ("hard_turn", "Hard turn", 12, 8.0, 2, "Break a firing solution; lose a third of your speed.",
  "Stall on the inside; -2 handling for a round."),
 ("dive", "Dive for speed", 13, 6.0, 2, "Gain one speed class for one exchange; lose an altitude band.",
  "Overspeed: hull check at DC 14 or take structural damage."),
 ("climb_out", "Climb out of reach", 14, 20.0, 3, "Gain an altitude band; most ground fire cannot follow.",
  "Sluggish and predictable while climbing: attackers gain +3."),
 ("valve_and_drop", "Valve gas and drop", 15, 10.0, 1, "Fall a band fast to break contact or evade a shot.",
  "Gas cannot be recovered without a gasworks. You are now heavy."),
 ("come_alongside", "Come alongside", 13, 25.0, 2, "Match course for boarding or transfer.",
  "Collision: both hulls take 2d6 and the boarders fall."),
 ("board", "Boarding action", 14, 15.0, 1, "Harpoon lines across and take the deck.",
  "Lines part. Anyone crossing falls; see the fall table."),
 ("ram", "Ram", 16, 12.0, 3, "3d6 to both hulls, plus speed class. Devastating and stupid.",
  "You are now entangled and probably burning."),
 ("run_silent", "Run silent", 12, 30.0, 1, "Baffle exhaust and darken; +4 to avoid detection at night.",
  "Speed drops a class and the baffles foul."),
 ("shelter_in_cloud", "Shelter in cloud", 11, 15.0, 1, "Break line of sight entirely.",
  "You are blind too, and so is everyone: collision risk on a 1 in 6."),
])
c.executemany("INSERT OR REPLACE INTO vehicle_damage VALUES(?,?,?,?,?,?)", [
 ("gas_cell", "air", "Lifting cell", "20%", "Lose lift; descend one band per 10 minutes until patched.",
  "Patch DC 12 in flight; gas must be replaced at a gasworks."),
 ("envelope", "air", "Envelope structure", "25%", "Handling -2 and worsening; catastrophic above half damage.",
  "Frame work, DC 15, at a dockyard."),
 ("engine_air", "air", "Engine and screw", "15%", "Lose a speed class per engine lost.",
  "Field repair DC 14 with spares; otherwise a dockyard."),
 ("rudder", "air", "Rudder and elevators", "10%", "Cannot manoeuvre; only straight flight and drift.",
  "DC 13, an hour, and someone outside on a line."),
 ("gondola", "air", "Gondola and crew spaces", "20%", "Crew casualties; cargo loss.",
  "Structural, DC 13."),
 ("hydrogen_fire", "air", "Hydrogen fire", "-", "The end of the ship in minutes. Everything else is now irrelevant.",
  "There is no repair. Get off, or get to the ground."),
 ("tread", "ground", "Tread or wheel", "25%", "Speed halved; a shed tread means stopped.",
  "Tread links, DC 13, six hours."),
 ("boiler", "ground", "Boiler", "20%", "Power loss, then no power. Rupture risk if pushed.",
  "DC 14 and hours; a cracked shell needs a foundry."),
 ("steering_ground", "ground", "Steering linkage", "10%", "Straight-line only.", "DC 11, quick."),
 ("cargo_bed", "ground", "Cargo bed", "15%", "Cargo exposed or lost.", "DC 10, scrap plate."),
 ("crew_compartment", "ground", "Cab", "20%", "The people inside take the hit.", "Structural."),
])
c.executemany("INSERT OR REPLACE INTO fall_damage VALUES(?,?,?,?)", [
 (0, 2, "none", "You keep your feet, mostly."),
 (3, 5, "1d6", "Landing badly. Ankle check at DC 11."),
 (6, 10, "3d6", "Fracture likely; roll on the limb locations."),
 (11, 20, "6d6", "Survivable on soft ground and a good landing. Neither is common."),
 (21, 40, "10d6", "Almost always fatal. Spine or skull first."),
 (41, 9999, "death", "The long drop. There is no roll."),
])

# ---------------------------------------------------------------- VEHICLES
c.executemany("INSERT OR REPLACE INTO fuel_burn VALUES(?,?,?,?)", [
 ("ground", 1, "0.5 cell/hour", "x2 in deep ash, x1.5 uphill"),
 ("ground", 2, "0.8 cell/hour", "x2 in deep ash"),
 ("ground", 3, "1.2 cell/hour", "x1.5 on broken ground"),
 ("ground", 4, "1.8 cell/hour", "x1.5 on broken ground"),
 ("ground", 5, "2.5 cell/hour", "flat ground only, or it is worse"),
 ("air", 2, "1.0 cell/hour", "x1.5 into a headwind, x0.6 with a tailwind"),
 ("air", 4, "2.0 cell/hour", "x2 climbing, x0.5 in a glide"),
 ("air", 5, "3.0 cell/hour", "x2 climbing"),
 ("under", 1, "1.5 cell/hour", "x2 in rock"),
])
c.executemany("INSERT OR REPLACE INTO vehicle_upgrades VALUES(?,?,?,?,?,?)", [
 ("ram_prow", "Ram prow", "ground", "Ram damage +2d6; speed class -1", "240", 13),
 ("armour_plate", "Salvage plating", "any", "+8 hull HP; speed class -1", "180", 12),
 ("extra_mount", "Additional weapon mount", "any", "+1 mount", "150", 13),
 ("long_range_tank", "Auxiliary tanks", "any", "Double fuel capacity; cargo -1", "200", 11),
 ("muffled_exhaust", "Baffled exhaust", "any", "+4 to avoid detection; speed class -1", "300", 14),
 ("reinforced_tread", "Reinforced treads", "ground", "Tread damage halved; ignores broken ground", "260", 13),
 ("gas_reserve", "Reserve gas cells", "air", "Survive one cell loss without descending", "400", 14),
 ("cargo_frame", "External cargo frame", "any", "+2 cargo; handling -1", "90", 10),
])

# ---------------------------------------------------------------- GROUPS
c.executemany("INSERT OR REPLACE INTO clan_state VALUES(?,?,?,?,?,?,?)", [
 ("cinderkin", 37, 18, "two days behind", 0, 3,
  "Three dead on the rise and one on the flats. They are hard, and they are down four."),
])
c.executemany("INSERT OR REPLACE INTO city_state VALUES(?,?,?,?,?,?,?,?)", [
 ("Cragmaw", "ashflats", "south-southwest, bending", 11.0, 4, "Tallow Run (consumed)", "0 - present",
  "Course has bent south. Something is drawing it, and the Chartists have not said what."),
 ("Gutterlight", "ashflats", "east along the Meridian", 14.0, 1, None, "3 days",
  "Running ahead of Cragmaw's line, as it always does."),
 ("Ironhaven", "brass_meridian", "the circuit", 9.0, 2, None, "11 days", "On schedule, as the Guild insists."),
 ("The Auger", "ashflats", "submerged, heading north", 2.0, 1, None, "unknown",
  "Under the ash. Surfaces twice a year."),
])
c.executemany("INSERT OR REPLACE INTO districts VALUES(?,?,?,?,?,?,?)", [
 ("cragmaw_jaw", "Cragmaw", "jaw", "The Intake",
  "Grapple cranes, drag chains, the cutting deck. Where a town becomes stock.",
  "lethal", "Work chit, or the Throat cranes at dusk"),
 ("cragmaw_yards", "Cragmaw", "gut", "Dismantling Yards",
  "Torch crews, ore chutes, salvage rights. Work for anyone with hands and no papers.",
  "high", "Open to anyone who looks like labour"),
 ("cragmaw_tenements", "Cragmaw", "gut", "Gut Tenements",
  "Stacked housing, engine-shrines, a black market in filters.",
  "moderate", "Open"),
 ("cragmaw_engine", "Cragmaw", "engine", "Engine Tier",
  "Boiler halls and the great flywheel. Engineers are wanted and watched.",
  "high", "Guild or Technocrat papers"),
 ("cragmaw_trade", "Cragmaw", "trade", "Trade Decks",
  "Market vault, counting house, chandlers. The only tier where station can change.",
  "low", "Coin, and not looking like the Gut"),
 ("cragmaw_crown", "Cragmaw", "crown", "The Crown",
  "Patent courts, manors, the glass garden. Clean air under guard.",
  "moderate but final", "Invitation. There is no other way."),
 ("gutterlight_market", "Gutterlight", "deck", "The Fence Market",
  "Unlicensed charts, grey cells, stolen rigs, and no questions.",
  "moderate", "Open"),
 ("gutterlight_garage", "Gutterlight", "deck", "Reaver Garage",
  "Repairs, fuel, and paint that changes what a rig used to be.",
  "low", "Coin"),
])
c.executemany("INSERT OR REPLACE INTO city_services VALUES(?,?,?,?,?)", [
 ("Devourer", "repair", "full, including foundry work", 1.0, "Anything can be fixed here, at Crown prices."),
 ("Devourer", "medical", "surgery available", 1.4, "The only surgeons outside a deep-hold."),
 ("Devourer", "berth", "abundant", 1.2, "A bunk in the Gut is cheap and unpleasant."),
 ("Devourer", "water", "rationed", 1.0, "Municipal, which is to say political."),
 ("Devourer", "law", "Technocrat, absolute", 1.0, "Conscription is the usual sentence."),
 ("Engine-city", "repair", "full", 1.0, "-"),
 ("Engine-city", "medical", "field surgery", 1.2, "-"),
 ("Engine-city", "berth", "available", 1.0, "-"),
 ("Engine-city", "law", "Guild charter", 1.0, "Contract law, enforced by branding and blacklist."),
 ("Rover-town", "repair", "field repair only", 0.9, "No foundry. Plate and pipe, nothing cast."),
 ("Rover-town", "medical", "a bonesetter, if you are lucky", 1.0, "-"),
 ("Rover-town", "berth", "rough", 0.8, "-"),
 ("Rover-town", "law", "whoever the boss is", 1.0, "Enforced personally."),
 ("Sky-hold", "repair", "dockyard, airships only", 1.3, "The best rigging crews in the world."),
 ("Sky-hold", "medical", "competent", 1.3, "-"),
 ("Sky-hold", "berth", "expensive", 1.5, "-"),
 ("Sky-hold", "law", "dock-law, immediate", 1.0, "The harbourmaster's ruling is final."),
 ("Drift-village", "repair", "improvised", 0.8, "Someone's cousin has a torch."),
 ("Drift-village", "water", "scarce", 1.6, "They are selling what they cannot spare."),
])

# ---------------------------------------------------------------- ITEMS AND SKILLS
c.executemany("INSERT OR REPLACE INTO items VALUES(?,?,?,?,?)", [
 ("bandages", "medical", "-", "Bind a bleeding wound, DC 11. Three uses.", "8"),
 ("antiseptic", "medical", "-", "Prevents infection if used within a day. Two uses.", "25"),
 ("tourniquet", "medical", "-", "The one catastrophic bleed a layman can stop. DC 12.", "15"),
 ("splint_kit", "medical", "-", "Set a fracture, DC 14. Reusable.", "20"),
 ("surgical_kit", "medical", "-", "Field surgery, DC 15. Without it, surgery is DC 19.", "120"),
 ("rations_day", "supply", "-", "One day of food.", "2"),
 ("water_skin", "supply", "-", "Two days of water, full.", "6"),
 ("still_tablet", "supply", "-", "Makes ash-water drinkable. Tastes of the ash anyway.", "3"),
 ("bedroll", "supply", "-", "Sleep counts as rest. Without one, recovery is halved.", "10"),
 ("flare", "supply", "-", "Signal, or ignite what should not be ignited.", "5"),
 ("climbing_line", "supply", "-", "30 metres and a grapple. The difference between a fall and a descent.", "18"),
])
c.executemany("INSERT OR REPLACE INTO skills VALUES(?,?,?,?)", [
 ("navigation", "perception", "Read charts, fix a position, hold a course",
  "follow a known route 9; fix a position by dead reckoning 13; cross the Stillfields uncharted 17"),
 ("command", "intelligence", "Hold a group together and make it act",
  "steady one frightened person 10; rally a wavering group 14; hold a broken group 18"),
])
c.execute("INSERT OR IGNORE INTO skill_ranks(skill,rank) SELECT id,0 FROM skills "
          "WHERE id NOT IN (SELECT skill FROM skill_ranks)")

# ---------------------------------------------------------------- MODIFIERS
c.executemany("INSERT OR REPLACE INTO modifiers VALUES(?,?,?,?,?,?)", [
 ("outnumbered", "position", -3, "any", "Two or more against you. Add -1 per attacker past the second.", "yes"),
 ("has_allies", "position", 2, "any", "Someone else in the fight is on your side.", "yes"),
 ("headwind", "environment", -2, "any", "Flying into it. Fuel burn rises with the penalty.", "yes"),
 ("tailwind", "environment", 1, "any", "Making good time and hard to stop.", "yes"),
 ("wind_shear", "environment", -4, "any", "The killing wind at a storm's edge.", "yes"),
 ("thin_air", "environment", -2, "any", "Above the lane band without a mask.", "yes"),
 ("night_running", "environment", -3, "skill", "Driving or flying without lights.", "yes"),
 ("overloaded", "equipment", -2, "skill", "Cargo above the rig's rating.", "yes"),
 ("damaged_rig", "equipment", -2, "skill", "Handling with a damaged system.", "yes"),
 ("tired", "condition", -1, "any", "Seventeen hours or more awake.", "yes"),
 ("thirsting", "condition", -3, "any", "A day and a half without water.", "yes"),
 ("suppressed_mod", "condition", -3, "any", "Under fire, whether or not it is hitting.", "yes"),
 ("cornered", "position", 1, "any", "Nowhere to go. It focuses people.", "yes"),
])
cue_rows = [
 ("outnumbered", "three of them"), ("outnumbered", "surrounded"), ("outnumbered", "outnumbered"),
 ("has_allies", "with the crew"), ("has_allies", "alongside"),
 ("headwind", "into the wind"), ("headwind", "headwind"),
 ("tailwind", "wind behind"), ("wind_shear", "shear"), ("wind_shear", "storm edge"),
 ("thin_air", "thin air"), ("thin_air", "at altitude"),
 ("night_running", "no lights"), ("night_running", "running dark"),
 ("overloaded", "overloaded"), ("overloaded", "loaded past"),
 ("damaged_rig", "damaged rig"), ("damaged_rig", "the tread is gone"),
 ("tired", "no sleep"), ("thirsting", "no water"),
 ("cornered", "nowhere to run"), ("cornered", "cornered"),
]
for m, p in cue_rows:
    c.execute("INSERT OR REPLACE INTO modifier_cues(modifier,phrase,weight) VALUES(?,?,1.0)", (m, p))

# ---------------------------------------------------------------- SAVE KEYS
for k, v in [("hours_awake", "9"), ("thirst_hours", "6"), ("hunger_hours", "14")]:
    c.execute("INSERT OR IGNORE INTO save VALUES(?,?)", (k, v))

con.commit()
tables = ("fatigue_levels", "need_levels", "healing", "condition_progression", "armour",
          "group_rules", "morale", "altitude_bands", "air_maneuvers", "vehicle_damage",
          "fall_damage", "fuel_burn", "vehicle_upgrades", "clan_state", "city_state",
          "districts", "city_services")
for t in tables:
    print(f"  {t:22}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
con.close()
