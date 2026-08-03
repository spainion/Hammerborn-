#!/usr/bin/env python3
"""Expansion 11.0 - every culture gets a position on every act.

A playtest found that killing a prisoner cost a Rooted preacher exactly what it cost a
Grindsargent convict, because neither people had a teaching about it and the engine
defaulted both to one. The relative-conscience system only worked for the five acts that
happened to be well covered. This fills the other sixteen.

The test of a good entry is that it explains why, in that culture's own terms, rather than
grading the act on a universal scale.
"""
import os
import sys
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))
from wandering_age.paths import DB_PATH as DB

con = sqlite3.connect(DB)
c = con.cursor()

# The rail-born were invented at the table when the player met a rail-crew. Teachings below
# reference them, and a voice profile exists, so a migration must create the culture itself.
c.execute("""INSERT OR IGNORE INTO cultures VALUES(
 'rail_born','Rail-born','brass_meridian',
 'The track was laid before us and will outlast us.',
 'Killing off the rail is a private matter. Killing a track-crew is sacrilege, because the line feeds everyone.',
 'The permanent way, the switch-keys, the timetable',
 'Tearing up rail; delaying a scheduled crossing',
 'Descendants of the rail-cradle cities. Fatalistic, punctual, and contemptuous of tread-cities.')""")

# Two acts were invented at the table and are now canon. A migration must create them,
# or the teachings below point at nothing in a freshly built world.
c.executemany("INSERT OR IGNORE INTO acts VALUES(?,?,?,?,?)", [
 ("vent_a_deck", "Vent a deck to the ash", "violence", 20,
  "Open a sealed deck to Ashlands air with people still inside."),
 ("tear_rail", "Tear up rail behind you", "betrayal", 12,
  "Destroy permanent way to stop pursuit, cutting the line for everyone after."),
])
c.execute("INSERT OR IGNORE INTO habituation(act,count,current_mult) "
          "SELECT id,0,1.0 FROM acts WHERE id NOT IN (SELECT act FROM habituation)")

# Teachings recorded at the table for those acts, so a rebuild carries them too.
for _cul, _act, _m, _n in [
    ("rail_born", "tear_rail", 4.0, "The line feeds everyone who comes after. Nothing excuses this."),
    ("corsair", "tear_rail", 0.4, "A ground-bound problem. Cut it and climb."),
    ("guild_raised", "tear_rail", 2.2, "Rail is chartered infrastructure; breach of the deepest contract."),
    ("penal", "tear_rail", 0.6, "You have torn up worse for less."),
    ("rooted", "tear_rail", 1.6, "Any severing of what connects people is the Haul speaking."),
    ("skyborn", "vent_a_deck", 2.2, "The hull and its air are sacred."),
    ("technocrat_born", "vent_a_deck", 0.6, "A pressure-management decision with an unfortunate outcome."),
]:
    c.execute("INSERT OR REPLACE INTO conscience_weights VALUES('culture',?,?,?,?)",
              (_cul, _act, _m, _n))

W = []


def w(culture, act, mult, note):
    W.append(("culture", culture, act, mult, note))


# ---------------------------------------------------------------- kill_surrendered
w("rooted", "kill_surrendered", 3.0, "They had already stopped. There is no argument left to make.")
w("corsair", "kill_surrendered", 2.8, "The articles make no distinction between a prisoner and the surrendered.")
w("guild_raised", "kill_surrendered", 2.0, "A surrender is an offer accepted. Killing after it is breach.")
w("cinderkin", "kill_surrendered", 1.8, "A person who has put down the hook is owed a clean end, not this.")
w("skyborn", "kill_surrendered", 1.6, "You should have been above needing to.")
w("deep_born", "kill_surrendered", 2.4, "Subtraction from a finite whole, performed on someone who could not object.")
w("gut_born", "kill_surrendered", 1.1, "Ugly. Not unheard of.")
w("technocrat_born", "kill_surrendered", 0.8, "An untidy end to a resolved situation.")
w("penal", "kill_surrendered", 0.6, "Surrender inside meant nothing. It means little more out here.")
w("rail_born", "kill_surrendered", 1.4, "Off the timetable and off the point.")

# ---------------------------------------------------------------- kill_child
w("rooted", "kill_child", 2.0, "The one act the doctrine has no language for.")
w("cinderkin", "kill_child", 2.5, "A clan is its children. This is the end of a line, not a death.")
w("gut_born", "kill_child", 1.8, "The yards take everyone eventually. Not this early.")
w("guild_raised", "kill_child", 1.6, "No contract covers it. No ledger absorbs it.")
w("corsair", "kill_child", 2.2, "Even the long drop is not for children. The crew would not sail with you.")
w("skyborn", "kill_child", 1.8, "There is no altitude above this.")
w("deep_born", "kill_child", 3.0, "In a sealed population, a child is the whole future, counted.")
w("penal", "kill_child", 1.4, "Blunted as they are, this still lands.")
w("rail_born", "kill_child", 1.7, "There is no schedule that requires it.")

# ---------------------------------------------------------------- torture
w("rooted", "torture", 3.0, "Deliberate suffering is the Haul made personal.")
w("technocrat_born", "torture", 0.9, "Inefficient. Information obtained this way is unreliable, which is the objection.")
w("guild_raised", "torture", 1.5, "Off-ledger, unenforceable, and a scandal if witnessed.")
w("cinderkin", "torture", 2.0, "A debt is answered clean or not at all. This is neither.")
w("corsair", "torture", 1.8, "A crew that does this to prisoners stops being a crew.")
w("gut_born", "torture", 1.2, "You have seen the yards do worse by accident. Doing it on purpose is different.")
w("skyborn", "torture", 1.6, "Ground business. It is why you stay above it.")
w("deep_born", "torture", 2.6, "A body is a resource held in trust. This is vandalism of the commons.")
w("penal", "torture", 0.7, "It was the block's currency. Familiarity is not approval, but it is quieter.")
w("rail_born", "torture", 1.5, "Nothing about it moves anything forward.")

# ---------------------------------------------------------------- free_captive
w("rooted", "free_captive", 2.0, "Every chain struck off is the doctrine proven once.")
w("cinderkin", "free_captive", 1.5, "Absorption is the death we refuse. Undoing one counts.")
w("technocrat_born", "free_captive", 0.4, "Interfering with a lawful assignment of labour.")
w("guild_raised", "free_captive", 0.8, "Depends entirely on whose property they were.")
w("corsair", "free_captive", 1.3, "Ransom forgone is a share forgone, and the crew notices. It still counts.")
w("deep_born", "free_captive", 1.6, "A life returned to the count.")
w("gut_born", "free_captive", 1.2, "Everyone on the Gut has imagined someone doing this for them.")
w("penal", "free_captive", 1.8, "You know exactly what you have given them.")

# ---------------------------------------------------------------- protect_weak
w("rooted", "protect_weak", 2.0, "The whole argument, performed.")
w("cinderkin", "protect_weak", 1.6, "Kin first. But a stranger sheltered becomes owed to you, which is not nothing.")
w("gut_born", "protect_weak", 1.5, "Deck looks after deck. That is the only politics down there.")
w("corsair", "protect_weak", 1.2, "The articles were written by people nobody protected.")
w("skyborn", "protect_weak", 1.3, "Crew is crew. Extending it costs something, which is the point.")
w("technocrat_born", "protect_weak", 0.6, "Sentiment interfering with an outcome.")
w("guild_raised", "protect_weak", 0.9, "Admirable. Unbilled.")
w("deep_born", "protect_weak", 1.8, "Preserving the count is the first duty.")

# ---------------------------------------------------------------- keep_oath_costly
w("guild_raised", "keep_oath_costly", 2.5, "This is the entire moral content of the culture.")
w("cinderkin", "keep_oath_costly", 2.2, "A word given is a debt entered. Paying it when it hurts is what makes it real.")
w("rail_born", "keep_oath_costly", 2.0, "The timetable is a promise kept at cost, every day.")
w("corsair", "keep_oath_costly", 1.8, "The articles bind the captain hardest.")
w("technocrat_born", "keep_oath_costly", 1.4, "A licence honoured against interest is the system working.")
w("rooted", "keep_oath_costly", 1.5, "Standing still when it would be easier to run.")
w("penal", "keep_oath_costly", 1.6, "Inside, a kept word was the only property anyone had.")
w("deep_born", "keep_oath_costly", 1.7, "Entered in the record, which is permanent.")

# ---------------------------------------------------------------- honest_dealing
w("guild_raised", "honest_dealing", 2.0, "The ledger is a moral document.")
w("rail_born", "honest_dealing", 1.6, "Weights and clearances are not negotiable.")
w("deep_born", "honest_dealing", 1.5, "The record does not permit two versions.")
w("cinderkin", "honest_dealing", 1.4, "The clan trades on being exactly as good as its word.")
w("corsair", "honest_dealing", 0.9, "With the crew, absolutely. With a prize, do not be absurd.")
w("penal", "honest_dealing", 0.8, "A useful habit. Not a virtue.")
w("technocrat_born", "honest_dealing", 1.1, "Correct declaration is a form of maintenance.")

# ---------------------------------------------------------------- kill_merciful
w("cinderkin", "kill_merciful", 3.0, "A debt unpaid is the worst thing a person can be.")
w("rooted", "kill_merciful", 2.6, "They chose not to, and you chose this.")
w("corsair", "kill_merciful", 2.4, "Nobody will sail with someone who did that.")
w("guild_raised", "kill_merciful", 2.0, "A mercy is an offer. This is breach of the deepest kind.")
w("skyborn", "kill_merciful", 2.2, "There is no roster that survives it.")
w("gut_born", "kill_merciful", 1.8, "Deck-mates have killed for less and been thought right.")
w("technocrat_born", "kill_merciful", 1.0, "Efficient. And the word for it is still what it is.")
w("penal", "kill_merciful", 1.2, "Inside, this made you a thing to be put down.")
w("deep_born", "kill_merciful", 2.5, "It is not the death. It is that they had already chosen otherwise.")

# ---------------------------------------------------------------- show_mercy
w("rooted", "show_mercy", 1.8, "Mercy is the whole doctrine.")
w("cinderkin", "show_mercy", 1.3, "It creates an obligation, which is how the clan understands kindness.")
w("corsair", "show_mercy", 1.2, "The articles were written by the spared.")
w("gut_born", "show_mercy", 1.3, "Rare enough down there to be remembered for years.")
w("skyborn", "show_mercy", 1.1, "Quietly. Never discussed afterwards.")
w("technocrat_born", "show_mercy", 0.7, "A deviation from the outcome, indulged.")
w("penal", "show_mercy", 1.5, "You know precisely what you have spared them.")
w("deep_born", "show_mercy", 1.6, "The count preserved.")

# ---------------------------------------------------------------- theft_dead
w("cinderkin", "theft_dead", 3.0, "The dead's possessions belong to their kin. Taking them unnamed is the clan's cardinal sin.")
w("rooted", "theft_dead", 1.4, "The dead are owed a naming before they are owed nothing.")
w("gut_born", "theft_dead", 0.4, "The yards strip everything. Sentiment about it starves you.")
w("penal", "theft_dead", 0.2, "Nobody counted that anywhere, least of all inside.")
w("corsair", "theft_dead", 0.5, "Prize is prize.")
w("guild_raised", "theft_dead", 0.8, "Salvage rights are a real question, and usually answerable.")
w("deep_born", "theft_dead", 1.8, "Everything a person carried is entered in the record. It goes back.")
w("skyborn", "theft_dead", 0.9, "You take the tools. You do not take the name.")

# ---------------------------------------------------------------- theft_violent
w("guild_raised", "theft_violent", 1.8, "Off-ledger acquisition. The violence is almost secondary to the irregularity.")
w("corsair", "theft_violent", 0.3, "That is simply the profession.")
w("cinderkin", "theft_violent", 1.2, "Taking by force outside the clan is work; inside it is unthinkable.")
w("rooted", "theft_violent", 1.6, "Another way the Haul speaks through people.")
w("technocrat_born", "theft_violent", 1.3, "Disorder, which is the only real crime.")
w("penal", "theft_violent", 0.5, "Currency.")
w("gut_born", "theft_violent", 0.9, "Depends on whether it was a crown-folk or a deck-mate.")

# ---------------------------------------------------------------- abandon_crew
w("skyborn", "abandon_crew", 3.0, "The roster is sacred. Nothing survives leaving it.")
w("corsair", "abandon_crew", 2.5, "The share binds the crew. Breaking it is the one thing the articles cannot forgive.")
w("gut_born", "abandon_crew", 2.2, "Deck looks after deck. There is no life after being known for this.")
w("cinderkin", "abandon_crew", 2.6, "Kin abandoned is kin killed, and the debt passes to your children.")
w("rail_born", "abandon_crew", 2.0, "A crew left is a train left. Both are unforgivable.")
w("technocrat_born", "abandon_crew", 0.8, "Reallocation of a resource under pressure.")
w("guild_raised", "abandon_crew", 1.6, "Depends whether they were under contract to you.")
w("penal", "abandon_crew", 1.8, "The block's one loyalty, and you broke it.")

# ---------------------------------------------------------------- betray_contract
w("guild_raised", "betray_contract", 3.0, "The single unforgivable act.")
w("technocrat_born", "betray_contract", 1.8, "Patents and licences are the fabric of order.")
w("rail_born", "betray_contract", 2.2, "A charter broken is a line unsafe.")
w("cinderkin", "betray_contract", 1.6, "A word is a debt. Written or not.")
w("corsair", "betray_contract", 1.4, "Outside articles, contracts are a mainland superstition. Mostly.")
w("rooted", "betray_contract", 1.2, "Contracts are how the Haul keeps people moving. Still, a word is a word.")
w("penal", "betray_contract", 0.7, "Paper. The block ran on other things.")
w("deep_born", "betray_contract", 2.0, "The record is the contract, and the record is permanent.")

# ---------------------------------------------------------------- bury_dead
w("cinderkin", "bury_dead", 2.5, "The naming. A body left unnamed follows the finder.")
w("rooted", "bury_dead", 2.0, "The settled dead are the argument for settling.")
w("deep_born", "bury_dead", 1.8, "Entered in the record and returned to the hold.")
w("gut_born", "bury_dead", 1.4, "The shrine takes the name if nobody else will.")
w("skyborn", "bury_dead", 1.3, "The long drop, and the roster closed. It is done properly or not at all.")
w("corsair", "bury_dead", 1.2, "Share out, then over the side, and the name said once.")
w("technocrat_born", "bury_dead", 0.6, "Administrative closure.")
w("penal", "bury_dead", 1.1, "Somebody should. Usually nobody does.")

# ---------------------------------------------------------------- enslave
w("rooted", "enslave", 2.5, "The Haul in miniature: a person converted into fuel.")
w("technocrat_born", "enslave", 0.3, "Absorption is policy, not cruelty.")
w("gut_born", "enslave", 0.6, "Conscription is normal. You were born to it.")
w("cinderkin", "enslave", 2.2, "Absorption is precisely what the clan exists to refuse.")
w("corsair", "enslave", 1.6, "Ransom, yes. Ownership, no. There is a difference and the articles hold it.")
w("guild_raised", "enslave", 1.2, "Indenture is a contract. Chains are not.")
w("deep_born", "enslave", 2.0, "A life removed from its own count.")
w("penal", "enslave", 1.9, "You have made someone into what you were.")
w("skyborn", "enslave", 1.5, "You cannot crew a ship with the unwilling and expect to land.")

# ---------------------------------------------------------------- vent_a_deck / tear_rail (runtime acts)
w("gut_born", "vent_a_deck", 2.6, "The deck is the world. Opening it is the end of everything you know.")
w("deep_born", "vent_a_deck", 3.0, "Breaching a seal against a compartment of people. There is no worse act.")
w("cinderkin", "vent_a_deck", 1.8, "A death without a naming, for however many were inside.")
w("rooted", "vent_a_deck", 2.4, "Mass killing dressed as an engineering decision.")
w("corsair", "vent_a_deck", 1.7, "Boarding is trade. This is not boarding.")
w("cinderkin", "tear_rail", 1.4, "Cutting a road that other people's lives run on.")
w("technocrat_born", "tear_rail", 1.6, "Destruction of chartered infrastructure.")
w("deep_born", "tear_rail", 1.5, "Severing a connection is always a subtraction.")

# ---------------------------------------------------------------- kill_armed_enemy / kill_kin fill-in
w("skyborn", "kill_armed_enemy", 1.2, "A failure of altitude; you should have been above needing to.")
w("guild_raised", "kill_armed_enemy", 0.8, "On contract, this is an expense line.")
w("rail_born", "kill_armed_enemy", 1.0, "Off the timetable. Regrettable, occasionally necessary.")
w("gut_born", "kill_kin", 2.5, "Your deck-mates are the only murder that exists.")
w("skyborn", "kill_kin", 2.8, "The roster is the family. There is no coming back aboard.")
w("guild_raised", "kill_kin", 2.0, "House and firm are the same word in the old charters.")
w("rail_born", "kill_kin", 2.4, "Crew is crew.")
w("deep_born", "kill_kin", 3.0, "In a sealed hold everyone is kin, counted and known.")

c.executemany("INSERT OR REPLACE INTO conscience_weights VALUES(?,?,?,?,?)", W)
con.commit()

n = c.execute("""SELECT COUNT(*) FROM (SELECT a.id FROM acts a
                 LEFT JOIN conscience_weights w ON w.act=a.id AND w.source_type='culture'
                 GROUP BY a.id HAVING COUNT(w.act) < 3)""").fetchone()[0]
total = c.execute("SELECT COUNT(*) FROM conscience_weights").fetchone()[0]
print(f"  {len(W)} teachings added; {total} total; {n} acts still thinly weighted")
con.close()
