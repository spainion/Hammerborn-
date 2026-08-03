#!/usr/bin/env python3
"""Expansion 14.0 - succession, population, and consequence.

Three holes found by looking at what the engine could not do rather than what it could.

Permadeath is a core rule and there was no way to make the next character, which meant the
campaign ended at the first death instead of continuing into a world the previous character
had made worse. Named NPCs existed only where I had hand-written them, so a port had no
population. And a death propagated only if the game master remembered to make it.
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
-- ============ SUCCESSION ============
CREATE TABLE IF NOT EXISTS characters(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, culture TEXT, bloodline TEXT,
  upbringing TEXT, formative TEXT, trait TEXT, started_day INTEGER, ended_day INTEGER,
  fate TEXT, epitaph TEXT, status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS inheritance(
  id TEXT PRIMARY KEY, what TEXT, rule TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS origins(
  id TEXT PRIMARY KEY, name TEXT, culture TEXT, bloodline TEXT, upbringing TEXT,
  starting_skills TEXT, starting_kit TEXT, starting_omega INTEGER, hook TEXT);

-- ============ POPULATION ============
CREATE TABLE IF NOT EXISTS name_pools(
  culture TEXT, kind TEXT, name TEXT, PRIMARY KEY(culture, kind, name));
CREATE TABLE IF NOT EXISTS npc_seeds(
  category TEXT, seed TEXT, PRIMARY KEY(category, seed));
CREATE TABLE IF NOT EXISTS relationships(
  a TEXT, b TEXT, kind TEXT, strength INTEGER, note TEXT, PRIMARY KEY(a, b, kind));

-- ============ CONSEQUENCE ============
CREATE TABLE IF NOT EXISTS propagation_rules(
  id TEXT PRIMARY KEY, trigger TEXT, effect TEXT, delay TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS pending_consequences(
  id INTEGER PRIMARY KEY AUTOINCREMENT, due_day INTEGER, source TEXT, kind TEXT,
  detail TEXT, resolved INTEGER DEFAULT 0);
""")


# ---------------------------------------------------------------- KIT ITEMS
# Starting kits were prose. Every entry now names a defined item, or a character can be
# created carrying something that does not exist.
c.executemany("INSERT OR REPLACE INTO items VALUES(?,?,?,?,?)", [
 ("tool_roll", "gear", "-", "A working engineer's hand tools. Proper tools, +2 to repair work.", "40"),
 ("oilskin", "armour", "-", "Coat against ash and weather. No protection from anything else.", "12"),
 ("work_chit", "document", "-", "Proof of a shift worked and a right to be on the deck.", "1"),
 ("kin_tokens", "gear", "-", "Clan tokens. A disguise among gleaners and a death sentence if seen through.", "-"),
 ("ash_charts", "document", "-", "Clan route knowledge, drawn on hide. Unlicensed and worth hanging for.", "60"),
 ("sealed_ledger", "document", "-", "Tamper-evident double entry. A Guild factor's whole authority.", "10"),
 ("guild_pistol", "weapon", "2d6", "Stamped, clip-fed, traceable on the Guild register.", "150"),
 ("letters_of_credit", "document", "-", "Drawable at any Guild dock, against a master who will want it back.", "100"),
 ("boarding_axe_item", "weapon", "2d6", "Corsair standard. Goes through a hatch as readily as a shoulder.", "70"),
 ("line_and_grapple", "gear", "-", "Forty metres and a hook. How corsairs arrive.", "22"),
 ("share_tally", "document", "-", "Public articles dividing a prize. Cheating it means the crew, not the captain.", "-"),
 ("cudgel_item", "weapon", "1d6", "Fast, deniable, non-lethal by default.", "8"),
 ("prison_papers", "document", "-", "Release documents from Grindsargent. Everyone who reads them knows.", "-"),
 ("spanner_set", "gear", "-", "Rail-crew tools. Heavy, precise, and usable as a weapon at need.", "35"),
 ("timepiece", "gear", "-", "A rail-born's timepiece. Accurate, and checked in company as a courtesy.", "45"),
 ("rail_charter", "document", "-", "Right of passage on chartered line, and an obligation to it.", "20"),
 ("pressure_weave_worn", "armour", "-", "Deep-hold weave, already rotting in ash chemistry. Weeks, not months.", "300"),
 ("surgical_kit_item", "medical", "-", "Field surgery at DC 15. Without it, surgery is DC 19.", "120"),
 ("pearls", "trade", "-", "A string of pressure-pearls. Unforgeable, and the only wealth a deep exile carries.", "500"),
 ("hearth_charter", "document", "-", "Articles for a settlement that has not happened yet. Recruits fiercely.", "-"),
 ("seed_tin", "contraband", "-", "Viable seed, sealed. Possession is a capital offence in Technocrat law.", "800"),
 ("yard_leathers_item", "armour", "-", "Dismantling-crew kit. Turns a glancing cut, not a slug.", "45"),
 ("scrap_hook", "weapon", "1d8", "Gleaner salvage tool. Will pull a rider off a moving rig.", "15"),
 ("bedroll", "supply", "-", "Sleep counts as rest. Without one, recovery is halved.", "10"),
])

# ================================================================ ORIGINS
c.executemany("INSERT OR REPLACE INTO origins VALUES(?,?,?,?,?,?,?,?,?)", [
 ("sky_engineer", "Sky-born engineer", "skyborn", "thin_lung", "crewed",
  "engineering 2, aetherics 2, piloting 1",
  "tool_roll, rebreather, slug_revolver, oilskin", 60,
  "You came down from a hull and the hull did not come down with you."),
 ("gut_hand", "Gut-deck hand", "gut_born", "engine_blood", "orphaned_yards",
  "steamcraft 2, scavenge 2, brawl 1",
  "salvage_blade, rebreather, yard_leathers_item, work_chit", 25,
  "Twelve generations on the same deck and you are the one who left."),
 ("clan_walker", "Gleaner clan-walker", "cinderkin", "ash_walker", "clan_raised",
  "survival 3, scavenge 2, navigation 1",
  "scrap_hook, rebreather, ash_charts, kin_tokens", 30,
  "Cast out, or the last of a band the treads took. Either way you are alone in the wake."),
 ("guild_factor", "Guild factor's apprentice", "guild_raised", "unmarked", "crown_schooled",
  "negotiate 2, lore_reading 2, medicine 1",
  "sealed_ledger, guild_pistol, letters_of_credit", 120,
  "A ticket, a debt, and a master who expects the debt back."),
 ("corsair_hand", "Corsair deckhand", "corsair", "unmarked", "crewed",
  "piloting 2, brawl 2, stealth 1",
  "boarding_axe_item, line_and_grapple, share_tally", 45,
  "Your ship is gone and your share with it. The articles say what you are owed. Nobody is paying."),
 ("penal_release", "Grindsargent release", "penal", "unmarked", "conscripted",
  "brawl 3, intimidate 2, survival 1",
  "cudgel_item, prison_papers", 8,
  "Weighed off, served, and released onto a moving world with no ticket."),
 ("rail_ganger", "Rail-born ganger", "rail_born", "unmarked", "apprenticed",
  "engineering 2, navigation 2, steamcraft 1",
  "spanner_set, timepiece, rail_charter", 55,
  "The line you kept was torn up behind you and you are still walking it."),
 ("deep_exile", "Deep-hold exile", "deep_born", "drowned_stock", "sheltered",
  "medicine 2, lore_reading 2, aetherics 1",
  "pressure_weave_worn, surgical_kit_item, pearls", 90,
  "Surfaced without leave. You cannot go back, and the record says so."),
 ("rooted_preacher", "Rooted preacher", "rooted", "unmarked", "shrine_raised",
  "negotiate 3, command 2, survival 1",
  "hearth_charter, seed_tin, bedroll", 20,
  "You have seen the soil that grows things, or you say you have."),
])

# ================================================================ INHERITANCE
c.executemany("INSERT OR REPLACE INTO inheritance VALUES(?,?,?,?)", [
 ("faction_rep", "Faction standing",
  "Halved toward neutral, rounded toward zero. Reputation attaches to a face, not a bloodline.",
  "Unless the new character is kin to the old, in which case it carries whole."),
 ("blood_feud", "Blood debts",
  "Carried in full if the successor is kin. Otherwise the clan is still out there and still hunting, "
  "but not hunting you specifically.",
  "The Cinderkin inherit debts by their own law. Nobody else does."),
 ("discoveries", "Places known",
  "Carried whole. A chart survives its owner and the world does not un-map itself.",
  "The new character may not have been there, but the campaign has."),
 ("canon_facts", "Established facts",
  "Carried whole. The world does not reset.", "This is the point of succession."),
 ("threads", "Open threads",
  "Carried, but with the weight reduced by one. The saboteur is still out there; it is simply "
  "less personal now.",
  "A successor may pick a thread up or let it go cold."),
 ("possessions", "Gear and coin",
  "Lost with the body unless someone recovers it. The successor starts from their origin.",
  "A generous table lets the new character find the old one's rig. A cold one does not."),
 ("ghosts", "Hallucinations",
  "Not inherited. They belonged to a specific mind.",
  "The dead the old character made are still dead, and their kin still remember."),
 ("named_dead", "The previous character",
  "Enters the NPC registry as dead, with their fate and epitaph, and their kills stay on the record.",
  "Later characters can find their body, their debts, or their reputation."),
])

# ================================================================ NAME POOLS
NAMES = {
 "skyborn": ["Vell", "Corrin", "Ashby", "Nell", "Thane", "Wren", "Halloway", "Sabre",
             "Idris", "Marrow", "Kestrel", "Quill"],
 "gut_born": ["Boiler", "Sixty-Four", "Grale", "Mott", "Sledge", "Hask", "Tallow", "Brand",
              "Cinder", "Flue", "Rivet", "Damp"],
 "cinderkin": ["Wick", "Ash", "Fen", "Thistle", "Corrow", "Sparrow", "Marn", "Reed",
               "Grit", "Bramble", "Tamsin", "Vane"],
 "guild_raised": ["Harrow", "Pell", "Wexford", "Almsbury", "Crane", "Fetter", "Loom",
                  "Standish", "Cardew", "Fairweather"],
 "technocrat_born": ["Aurelian", "Vasker", "Meridian", "Calder", "Orrin", "Thessaly",
                     "Pharos", "Lucent", "Adamant"],
 "rooted": ["Hearth", "Tam", "Sower", "Bell", "Elowen", "Rest", "Furrow", "Amity", "Stand"],
 "corsair": ["Kite", "Blackfell", "Gale", "Sparrowhawk", "Ratchet", "Silvertongue",
             "Halyard", "Bosun", "Crow"],
 "deep_born": ["Nautilus-Ten", "Sable of Pearlgate", "Quiet-Water", "Thessa-of-the-Third-Lock",
               "Undertow", "Deepmark", "Coral-Nine"],
 "penal": ["Ninety", "Cutler", "Shiv", "Longtime", "Block", "Weighed", "Fourteen", "Mute"],
 "rail_born": ["Points", "Sleeper", "Ganger Ilse", "Clearroad", "Timetable Hask",
               "Switch", "Ballast", "Signal"],
}
rows_ = [(cul, "given", n) for cul, ns in NAMES.items() for n in ns]
c.executemany("INSERT OR REPLACE INTO name_pools VALUES(?,?,?)", rows_)

# ================================================================ NPC SEEDS
SEEDS = {
 "wants": [
  "a ticket that says they are what they claim",
  "passage off this city before it is eaten",
  "their sister's name entered in a clan naming",
  "the debt called in before the creditor dies",
  "one full cartridge, and not to have to ask",
  "to be told what happened to a ship that never docked",
  "a berth for a child who will not survive the Gut",
  "the tools their father pawned, back",
  "somebody to witness what they saw in the Stillfields",
  "out from under a contract they signed at fourteen",
  "revenge, badly planned and long overdue",
  "to stop moving, just once, and see what happens",
 ],
 "withholds": [
  "that the papers they are selling are a dead man's",
  "that they informed, years ago, and it cost eleven people",
  "that they know exactly where the seam is",
  "that they are Cinderkin, and have been passing for years",
  "that the cargo is not what the manifest says",
  "that they have already sold this information twice",
  "that the person you are looking for is their brother",
  "that they cannot read the chart they are charging for",
  "that they have three days of filter-time left",
  "that the Guild has already asked about you",
  "that they were on the crew that sabotaged the Cinderlark",
  "that they are dying, and this is the last thing they mean to do",
 ],
 "tells": [
  "counts something under their breath while listening",
  "will not stand with their back to an open hatch",
  "checks a timepiece that stopped years ago",
  "touches a tally-chit in their pocket when they lie",
  "speaks to the machinery more naturally than to people",
  "keeps one hand on a filter cartridge at all times",
  "laughs a half-beat after everyone else",
  "has the sign-language of the deck-deaf and uses it absently",
  "eats as though it might be taken away",
  "never says a name aloud, uses trades instead",
  "watches your hands rather than your face",
  "flinches at the change in an engine note before anyone else hears it",
 ],
 "trouble": [
  "owes a reaver clan and the clock is nearly out",
  "is being blackmailed with something true",
  "has a rig they cannot fuel and will not sell",
  "is one report away from losing their ticket",
  "took a job from two employers who do not know about each other",
  "is hiding someone the wardens want",
  "has ash-lung and about a year",
  "has been passing bad charts and it is starting to kill people",
  "is the only one who knows the boss is dead",
  "buried something and cannot get back to it",
 ],
}
c.executemany("INSERT OR REPLACE INTO npc_seeds VALUES(?,?)",
              [(k, v) for k, vs in SEEDS.items() for v in vs])

# ================================================================ RELATIONSHIPS
c.executemany("INSERT OR REPLACE INTO relationships VALUES(?,?,?,?,?)", [
 ("vell", "cinderlark_saboteur", "signed aboard", 3,
  "She hired them at Ironhaven and has not told the Guild."),
 ("wick", "cinderkin_clan", "kin", 5, "A boy of the clan. They will come for the answer."),
 ("harrow", "guilds", "fence", 2, "Useful to them, and deniable."),
 ("harrow", "skiff_captain", "creditor", 3, "She owes him a berth's worth and he is patient."),
 ("skiff_captain", "sky_pirates", "former crew", 2, "Left on terms nobody discusses."),
 ("cinderkin_clan", "technocrats", "blood enemy", 5, "The Haul ate their forebears' town."),
])

# ================================================================ PROPAGATION
c.executemany("INSERT OR REPLACE INTO propagation_rules VALUES(?,?,?,?,?)", [
 ("kin_learn", "A named character dies",
  "Their kin learn of it. Any clan or faction related to them shifts standing by -20 and gains "
  "a pursuit entry.",
  "1d6+2 days", "Distance and weather set the delay, not drama."),
 ("witness_talks", "A killing with a surviving witness",
  "A rumour enters circulation within the week, true, naming a description if not a name.",
  "3-7 days", "Witnesses are how the world finds out; kill them or accept it."),
 ("bounty_posted", "A killing inside a lawful port",
  "A bounty is posted at that port and adjacent docks. Lawful ports become hostile.",
  "1-2 days", "Dock-law is fast because it is simple."),
 ("crew_scatter", "A ship's officer dies",
  "The crew disperses; anyone who owed them is released, and anyone they protected is not.",
  "immediate", "This is how NPC networks come apart."),
 ("debt_inherits", "A creditor dies",
  "The debt passes to their kin or their combine, usually on worse terms.",
  "days", "Nobody is ever released by a death."),
 ("vacancy", "A faction figure dies",
  "Someone replaces them, and the replacement is either weaker and eager or harder and settled.",
  "1-3 weeks", "A vacancy is a hook, not a tidying-up."),
 ("city_eaten", "A settlement is devoured",
  "Everyone who traded there loses a market; refugees enter the nearest ports; prices move.",
  "1-4 weeks", "The economy notices before the politics do."),
 ("player_dies", "The player character dies",
  "The world continues. The character enters the registry as dead, their kills stay on the record, "
  "and a successor arrives into the world they made.",
  "immediate", "See the inheritance table for what carries and what does not."),
])

# The campaign's current character predates this table. Register them, or the first death
# has nothing to succeed and the roster starts empty.
_have = c.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
if not _have:
    _ident = dict(c.execute("SELECT key,value FROM identity").fetchall())
    _name = _ident.get("name") or c.execute(
        "SELECT value FROM save WHERE key='character'").fetchone()
    _name = _name if isinstance(_name, str) else (_name[0] if _name else "the first")
    c.execute("""INSERT INTO characters(name,culture,bloodline,upbringing,formative,trait,
                 started_day,status) VALUES(?,?,?,?,?,?,1,'active')""",
              (_name, _ident.get("culture"), _ident.get("bloodline"),
               _ident.get("upbringing"), _ident.get("formative"), "technomancer"))

con.commit()
for t_ in ("origins", "inheritance", "name_pools", "npc_seeds", "relationships",
           "propagation_rules"):
    print(f"  {t_:20}", c.execute(f"SELECT COUNT(*) FROM {t_}").fetchone()[0])
con.close()
