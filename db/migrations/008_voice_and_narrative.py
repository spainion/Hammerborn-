#!/usr/bin/env python3
"""Expansion 8.0 - narrative voice, typography, and scoped continuity.

The story is written by the model, not stored. What is stored is everything the model
needs to write it consistently: how each culture speaks, what each faction never says,
the typographic conventions of the text itself, and the facts already established that a
new scene must not contradict.

The point of the scene brief is scope. Loading the whole world into context to write one
conversation is waste; loading too little produces contradictions. The brief assembles
only what bears on this scene, inside a token budget.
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
CREATE TABLE IF NOT EXISTS voices(
  id TEXT PRIMARY KEY, scope TEXT, scope_id TEXT, register TEXT, cadence TEXT,
  idiom TEXT, oaths TEXT, address TEXT, never_says TEXT, tell TEXT);
CREATE TABLE IF NOT EXISTS lexicon(
  term TEXT, scope TEXT, scope_id TEXT, meaning TEXT, usage TEXT,
  PRIMARY KEY(term, scope_id));
CREATE TABLE IF NOT EXISTS typography(
  id TEXT PRIMARY KEY, element TEXT, convention TEXT, example TEXT, latitude TEXT);
CREATE TABLE IF NOT EXISTS narrative_threads(
  id TEXT PRIMARY KEY, title TEXT, status TEXT DEFAULT 'open', introduced_day INTEGER,
  last_touched_day INTEGER, summary TEXT, next_beat TEXT, weight INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS canon_facts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, scope TEXT, subject TEXT,
  fact TEXT, source TEXT, contradicts_check TEXT);
CREATE TABLE IF NOT EXISTS scene_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, place TEXT, participants TEXT,
  summary TEXT, unresolved TEXT);
CREATE TABLE IF NOT EXISTS npc_voice(
  npc TEXT PRIMARY KEY, base_voice TEXT, quirk TEXT, wants TEXT, withholds TEXT,
  opening_note TEXT);
""")

# ------------------------------------------------------------------ VOICES
voices = [
 ("v_skyborn", "culture", "skyborn",
  "Clipped, professional, allergic to sentiment. Crew idiom used with outsiders without explanation.",
  "Short declaratives. Rarely finishes an emotional thought; changes subject to the work.",
  "Speaks of altitude as moral position - above it, beneath us, come down to that. Distances measured in fathoms.",
  "By the roster. Cold sky. Hull and hold.",
  "Rank or trade, never given names, until trust: engineer, warden, sir.",
  "Never discusses fear directly. Never says a crewmate's name after they die aloud in company.",
  "Checks fastenings while talking. Eyes go to the horizon mid-sentence."),

 ("v_gut_born", "culture", "gut_born",
  "Loud over machinery, blunt, physical. Warmth expressed as insult.",
  "Repeats for emphasis. Talks in shift-time: before the whistle, second bell.",
  "Everything measured against pressure and heat. A person is sound or unsound like a boiler.",
  "Pressure keep you. By the shrine. Steam and iron.",
  "Deck-mate, brother, sister, used for anyone on your tier. Crown-folk get no address at all.",
  "Never complains upward. Never admits to fear of the jaw where a Crown ear might hear.",
  "Signs half the words with the hands out of habit; deck-deafness runs in the family."),

 ("v_cinderkin", "culture", "cinderkin",
  "Formal, slow, weighted. Every word costs something.",
  "Long pauses. Answers questions with the relevant law or debt first, the answer second.",
  "Speaks in ledgers of obligation: owed, answered, unpaid. Names carry enormous weight.",
  "By the naming. Ash take it. What's owed is owed.",
  "Never a name until it is earned; strangers are sky-man, tread-born, or nothing.",
  "Never says an unclaimed dead person's name aloud. Never makes a promise casually.",
  "Reads the ground while you speak. Looks at your boots and knows where you have been."),

 ("v_guild", "culture", "guild_raised",
  "Precise, courteous, contractual. Threat delivered as a clause.",
  "Measured. Qualifies everything. Ends offers with the terms restated.",
  "Speaks in ledger terms: on account, sealed, in arrears, entered against you.",
  "By the sealed word. On the ledger. Contract holds.",
  "Full title on first meeting, then surname. Never familiar without invitation.",
  "Never gives a number without a condition. Never says never - says not at that price.",
  "Writes while listening. Repeats your words back with a small correction."),

 ("v_technocrat", "culture", "technocrat_born",
  "Educated, patient, faintly clinical. Certain of the arithmetic.",
  "Complete sentences even under fire. Explains rather than argues.",
  "Frames everything as system and outcome: an efficiency, a load, a systemic result.",
  "By the patent. Motion is survival.",
  "Formal, distant. Uses your function, not your name: the engineer, the subject.",
  "Never uses the word murder for a licensed death. Never concedes the Haul is a choice.",
  "Small courtesies that make the content worse. Apologises for the noise, not the outcome."),

 ("v_rooted", "culture", "rooted",
  "Warm, plain, evangelical without volume. Speaks to you, not at you.",
  "Uses your name often. Asks questions that are not really questions.",
  "Speaks of stopping, settling, soil, roots, standing still. Motion as sickness.",
  "Ground keep you. Stand still and see.",
  "First names immediately, held eye contact. Calls strangers friend and means it.",
  "Never celebrates a death, including an enemy's. Never uses the word necessary about killing.",
  "Touches things that do not move - a wall, a stone - while talking."),

 ("v_corsair", "culture", "corsair",
  "Fast, wry, performative. Cruelty and courtesy in the same breath.",
  "Interrupts. Jokes under pressure. Formal only when the articles are invoked.",
  "Sky idiom: below decks, the long drop, share and share. Wealth counted in shares.",
  "By the share. Long drop take you. Articles hold.",
  "Nicknames instantly, whether you like it or not.",
  "Never threatens a prisoner who has surrendered - that is a hanging matter aboard.",
  "Always positioned near an exit or a line. Never quite still."),

 ("v_deep_born", "culture", "deep_born",
  "Quiet, exact, unhurried. Long silences that are not hostile.",
  "Speaks in complete thoughts, then stops. Does not fill gaps.",
  "Counts things: population, breath, days. Speaks of the surface as weather or illness.",
  "By the seal. Breath and record.",
  "Uses full names, always, every time. Considers shortening a name a small violence.",
  "Never raises the voice. Never discusses what closed the locks.",
  "Breathes deliberately, as though rationing. Uncomfortable in open air."),

 ("v_penal", "culture", "penal",
  "Flat, economical, watchful. Affect blunted, humour very dark.",
  "Minimal. Answers exactly what was asked. Volunteers nothing.",
  "Prison idiom used everywhere: block, the wire, weighed off, keeping time.",
  "Same as it ever was. Keeping time.",
  "Surnames or nothing. Names are leverage.",
  "Never asks what someone did. Never informs, and expects the same.",
  "Sits with the back to a wall. Watches hands, not faces."),

 ("v_rail_born", "culture", "rail_born",
  "Punctual, dry, deeply certain. Contempt for anything that wanders.",
  "Speaks in schedules and clearances. Precise about time to the minute.",
  "Rail idiom: on the timetable, clear road, points set against you.",
  "By the permanent way. Clear road.",
  "Crew titles - keeper, ganger, driver - used with strangers as a courtesy.",
  "Never speaks well of tread-cities. Never jokes about a delay.",
  "Checks a timepiece mid-conversation and expects you to notice."),
]
c.executemany("INSERT OR REPLACE INTO voices VALUES(?,?,?,?,?,?,?,?,?,?)", voices)

# ------------------------------------------------------------------ LEXICON
lex = [
 ("the jaw", "world", "any", "A predator city's intake", "Universal. Said with a flick of the eyes downward."),
 ("the Haul", "world", "any", "The whole moving order of the world", "Neutral for Technocrats, obscene for the Rooted."),
 ("sky-man", "culture", "cinderkin", "Anyone who fell from a ship", "Not friendly. Not quite an insult."),
 ("tread-born", "culture", "cinderkin", "City dweller", "Mild contempt; the implication is dependence."),
 ("weighed off", "culture", "penal", "Sentenced", "Also used for any irreversible judgement."),
 ("on the ledger", "culture", "guild_raised", "Formally recorded and enforceable", "A threat and a reassurance at once."),
 ("the long drop", "culture", "corsair", "Death by falling; execution", "Said lightly. Meant entirely."),
 ("clear road", "culture", "rail_born", "Permission and good fortune", "Farewell and blessing."),
 ("the naming", "culture", "cinderkin", "The rite owed to a body found in the ash", "Sacred. Never joked about."),
 ("second bell", "culture", "gut_born", "Mid-shift", "Gut-decks tell time by bells, not hours."),
 ("crown-folk", "culture", "gut_born", "Anyone from the upper tiers", "Always faintly hostile."),
 ("a systemic outcome", "culture", "technocrat_born", "A death the doctrine permits", "Chilling precisely because it is sincere."),
 ("stand still", "culture", "rooted", "Settle; stop running", "Both a greeting and the whole creed."),
 ("filter-time", "world", "any", "Hours remaining on a rebreather cartridge", "The commonest measure of urgency in the Ashlands."),
 ("gone under", "world", "any", "Eaten by a city, or killed", "Deliberately ambiguous."),
]
c.executemany("INSERT OR REPLACE INTO lexicon VALUES(?,?,?,?,?)", lex)

# ------------------------------------------------------------------ TYPOGRAPHY
typo = [
 ("speech", "Spoken dialogue",
  "Double quotation marks. A new paragraph for each speaker. Attribution carries an action "
  "rather than an adverb, and is often omitted entirely once the voices are distinct.",
  '"Filter-time," she said, and did not look up from the gauge.',
  "Attribution may be dropped for pace in a fast exchange; keep it when the speaker matters more than the line."),

 ("interruption", "A line cut off",
  "Em dash at the point of severance, inside the quotation.",
  '"If you would just listen to what the charter actually—"',
  "A trailing ellipsis instead if the speaker runs out rather than being cut off."),

 ("radio_speech", "Voice over a speaking-tube, relay or hailer",
  "Italic, without quotation marks, so the reader hears the distance and distortion.",
  "*Cragmaw approach. State your intake tonnage.*",
  "Use plain quotation if the device is close and clear and the distinction does not matter."),

 ("interior", "The character's own thought",
  "Plain prose in first person present. No italics, no quotation marks. It is the narration, "
  "so it does not need marking.",
  "I count the rounds again. Six. It was six a minute ago.",
  "Italicise a single intrusive thought that arrives against the character's will."),

 ("hallucination", "A ghost or a voice that is not there",
  "Italic, and never attributed to a speaker tag. It must be typographically distinct from "
  "real speech so the reader can tell, even when the character cannot.",
  "*You were kind. So I won't tell them your face.*",
  "Drop the italics deliberately when sanity is low enough that the distinction has stopped mattering."),

 ("mechanical", "Gauges, signs, stencilling, printed forms",
  "Small capitals or plain capitals, set on their own line when the character is reading it.",
  "INTAKE DECK — NO ADMISSION WITHOUT A SEALED CHIT",
  "Reproduce the layout if the layout is part of the meaning: a form, a manifest, a tally."),

 ("dice", "A mechanical result surfacing in the text",
  "After the fiction, never instead of it, and set apart on its own line in a plain register.",
  "Perception, DC 14. d20 = 16, +2. Success.",
  "Fold small results into the prose when they are trivial; separate them when the number is the drama."),

 ("scene_break", "A cut in time or place",
  "A blank line and a centred rule, or a single line of white space for a short jump.",
  "The hatch closes.\n\n———\n\nThree hours later, the Throat.",
  "Use a hard break sparingly; a paragraph that opens with a new time or place usually does it."),

 ("emphasis", "Stress within speech or narration",
  "Italic on a single word, at most one per paragraph.",
  "That was the *arrangement*.",
  "Bold is reserved for interface, never for prose."),

 ("silence", "A pause that is doing work",
  "Its own paragraph, describing what happens instead of speech.",
  "The warden looks at the chit. Somewhere below, the treads change note.",
  "Do not write 'there was a long pause'; show what fills it."),

 ("numbers", "Quantities in dialogue and prose",
  "Spelled out in speech, numerals in gauges, manifests and mechanical lines.",
  '"Forty souls," he says. The manifest says 38.',
  "The mismatch between what people say and what is written down is often the point."),

 ("choices", "Options offered to the player",
  "Numbered, one line each, mechanic hinted in a quieter register at the end of the line. "
  "Always followed by an invitation to act freely instead.",
  "3. Cut the line and let the tower fall. *Mechanical, DC 14 — loud, and irreversible.*",
  "Three to five is the working range. Never present a choice the world cannot resolve."),
]
c.executemany("INSERT OR REPLACE INTO typography VALUES(?,?,?,?,?)", typo)

# ------------------------------------------------------------------ NPCS INTRODUCED IN PLAY
# Harrow was created at the table through the forge. A voice profile references him, so a
# world built from migrations must contain him too.
c.execute("""INSERT OR IGNORE INTO npcs(id,name,status,loc,disposition,ghost,note)
             VALUES('harrow','Factor Harrow','alive','gutterlight','mercenary',0,
             'Guild fence who asks no questions and remembers every debt.')""")
cols = [r[1] for r in c.execute("PRAGMA table_info(npcs)")]
if "loc_detail" in cols:
    c.execute("UPDATE npcs SET loc_detail='keeps a vault behind the market' WHERE id='harrow'")

# ------------------------------------------------------------------ NPC VOICE
c.executemany("INSERT OR REPLACE INTO npc_voice VALUES(?,?,?,?,?,?)", [
 ("vell", "v_skyborn",
  "Uses the ship's name as a person: 'she was holding fine until you.'",
  "Her hull back, her crew whole, and an explanation she can enter in a log.",
  "That she signed the saboteur aboard herself and has not told the Guild.",
  "Opens cold and procedural. Warmth only if you speak of the crew before yourself."),
 ("wick", "v_cinderkin",
  "Trails off mid-sentence and starts again lower. Fourteen years old and trying to sound older.",
  "To go home. To have his sister named properly.",
  "How much of the clan's route he actually knows.",
  "He is dead. He appears only as hallucination, italic, unattributed."),
 ("cinderkin_clan", "v_cinderkin",
  "Speaks as a body: 'we are owed', never 'I want'.",
  "The debt answered. A name for the dead. The tokens returned.",
  "How many of them are left, and how badly the feud is costing them.",
  "Formal even in violence. They will state the debt before they act on it."),
 ("skiff_captain", "v_corsair",
  "Names her weapon and talks to it while reloading.",
  "Altitude, cargo, and no passengers she has not weighed up.",
  "Where she is actually running to, and who is paying for the berth.",
  "Wry until threatened, then very fast and entirely practical."),
 ("harrow", "v_guild",
  "Quotes prices for information mid-sentence, as though reading.",
  "Leverage. Debts owed to him rather than coin in hand.",
  "Who else has asked about you this week.",
  "Courteous, delighted to see you, and pricing you the whole time."),
])

# ------------------------------------------------------------------ THREADS
c.executemany("INSERT OR REPLACE INTO narrative_threads VALUES(?,?,?,?,?,?,?,?)", [
 ("t_cinderkin", "The blood debt", "open", 1, 4,
  "Three gleaners dead by tower and fire; a fourth, Wick, spared and then shot on the rise. "
  "The clan does not yet know the face, but the shot was heard and the wreck-field will be read.",
  "The kin arrive, or a Cinderkin recognises the tokens the player is carrying.", 3),
 ("t_saboteur", "Who choked the Cinderlark", "open", 1, 1,
  "The dying core showed a face: a crewhand who joined at Ironhaven and fitted a timed choke-valve. "
  "Vell survived and is putting word out about a deserter engineer.",
  "The face surfaces on the Meridian, or Vell's account reaches a Guild dock before the player does.", 2),
 ("t_sky", "Getting off the ground", "open", 1, 4,
  "The whole point. An aether-skiff is three thousand Omega; the player has sixty and no rig.",
  "A berth, a theft, or a contract that ends with a hull.", 3),
 ("t_wick", "The boy on the rise", "open", 4, 4,
  "He gave his name, gave a head start, and was shot for it. He is now the second hallucination.",
  "Mercy toward a child thins him; cruelty adds to him. He is never an agent, only a perception.", 2),
])

# ------------------------------------------------------------------ CANON FACTS
c.executemany("INSERT INTO canon_facts(day,scope,subject,fact,source,contradicts_check) VALUES(?,?,?,?,?,?)", [
 (1, "npc", "vell", "Captain Vell survived the sabotage and saw the player jump.", "play", "Vell cannot be dead or ignorant of the desertion."),
 (1, "world", "cinderlark", "The Cinderlark's core was sabotaged with a timed choke-valve fitted at Ironhaven.", "play", "The sabotage was deliberate, not wear."),
 (4, "npc", "wick", "Wick was Cinderkin, about fourteen, and his sister died under the tower the player dropped.", "play", "Wick is dead and cannot appear except as hallucination."),
 (4, "npc", "wick", "Wick promised not to describe the player's face, and was shot anyway.", "play", "The clan does not have a description of the player from him."),
 (4, "place", "tallow_run", "Tallow Run was devoured by Cragmaw with the player present on its deck.", "play", "Tallow Run no longer exists as a port."),
 (4, "item", "cinderkin_tokens", "The player carries clan tokens taken from the dead.", "play", "Wearing them among Cinderkin is lethal if recognised."),
 (4, "world", "cragmaw", "Cragmaw's course has bent south; something is drawing it.", "rumour", "Unconfirmed; may be false."),
])

con.commit()
for t in ("voices", "lexicon", "typography", "npc_voice", "narrative_threads", "canon_facts"):
    print(f"  {t:20}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
con.close()
