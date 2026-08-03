#!/usr/bin/env python3
"""Expansion 12.0 - the texture of violence, in first person.

Brutality that works is accurate, not lurid. What makes a killing land on the page is the
specific and unglamorous behaviour of bodies: the delay before pain, the sound a person
makes when their diaphragm is hit, the way fine motor control leaves the hands first, the
fact that the loudest thing in a shooting is usually the shooter's own breathing.

This table gives the model that material so it can write close, physical, first-person
prose without reaching for spectacle. Nothing here is gore for its own sake; every entry
is something the body genuinely does, which is why it is disturbing.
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
CREATE TABLE IF NOT EXISTS violence_texture(
  id TEXT PRIMARY KEY, damage_type TEXT, region TEXT,
  the_moment TEXT, the_sound TEXT, their_body TEXT, your_body TEXT, seconds_after TEXT);
CREATE TABLE IF NOT EXISTS stress_responses(
  id TEXT PRIMARY KEY, phase TEXT, trigger TEXT, first_person TEXT, mechanical TEXT);
CREATE TABLE IF NOT EXISTS aftermath(
  id TEXT PRIMARY KEY, window TEXT, subject TEXT, detail TEXT, sanity_note TEXT);
CREATE TABLE IF NOT EXISTS pov_craft(
  id TEXT PRIMARY KEY, principle TEXT, do_this TEXT, not_this TEXT, example TEXT);
CREATE TABLE IF NOT EXISTS killing_beats(
  beat INTEGER PRIMARY KEY, name TEXT, what_happens TEXT, length TEXT, note TEXT);
""")

# ------------------------------------------------------------------ VIOLENCE TEXTURE
tex = [
 ("ballistic_head", "ballistic", "head",
  "There is no drama to it. He is a man and then he is furniture, and the change takes no time at all.",
  "Flat and enormous, and then a silence with a ringing edge on it that is my own ears failing.",
  "The legs fold first, before anything else knows. He goes down in a heap rather than a fall, because "
  "nothing is holding him in a shape any more.",
  "The revolver has kicked my wrist up and I am still looking down the barrel at where his head was.",
  "The blood does not fountain the way people say. It spreads, patient and wide, and finds the low point in the deck."),

 ("ballistic_chest", "ballistic", "torso",
  "He sits down. That is the whole of it. He sits down in the ash like a man who has decided to rest.",
  "The shot, and then a sound out of him I will hear again later - not a scream, a kind of surprised grunt "
  "with wet in it.",
  "Both hands go to the hole. They always do. He looks at his palms, then at me, and there is a question "
  "on his face that I have no answer for. His breathing turns into work.",
  "My hands are steady while I need them and start shaking the moment I do not.",
  "It takes longer than it should. He is still trying to breathe two minutes later, and I have to decide "
  "what kind of person I am about that."),

 ("ballistic_leg", "ballistic", "leg",
  "The leg goes out from under him sideways, in a direction legs do not go.",
  "A crack, then his voice climbing to a register I did not know men had.",
  "He is down and gripping his thigh with both hands and the blood is coming through his fingers in pulses, "
  "in time with his heart. He can see it too. That is the worst part for him.",
  "I am already moving, because a man on the ground with a femoral bleed is not a threat and I have three "
  "others to think about.",
  "Four minutes, maybe five. If nobody puts a tourniquet on him he will go quiet on his own."),

 ("cutting_throat", "cutting", "head",
  "The blade goes in easier than anything that important should.",
  "A wet whistling where his voice ought to be. He is trying to speak and his throat has stopped being a "
  "thing that speaks.",
  "His hands come up to hold it closed. They never manage. The colour goes out of him from the top down, "
  "like something draining.",
  "Warm across my knuckles, and the smell of it, which is copper and something underneath copper.",
  "Under three minutes and he knows it for most of them. That is the part that stays with me."),

 ("cutting_arm", "cutting", "arm",
  "The edge finds the inside of the arm and opens it to the bone.",
  "A gasp, then nothing - he has gone somewhere inside himself.",
  "The arm stops working immediately, before the pain arrives. He looks at it hanging and cannot understand it.",
  "The blade is stuck for a moment in something and I have to pull.",
  "Tendons cut do not reattach out here. If he lives he will never grip anything again."),

 ("cleaving_torso", "cleaving", "torso",
  "The axe does not cut so much as arrive. Everything it meets stops being organised.",
  "A sound like a mattock into wet ground, and the ribs going, which is a noise all of its own.",
  "He is driven sideways by it. There is no stagger; the weight simply relocates him.",
  "The shock of it comes back up the haft into my shoulders. My grip slips on the handle.",
  "There is nothing to be done for this and both of us know it inside a second."),

 ("blunt_head", "blunt", "head",
  "The wrench connects above the ear and the lights go out of him.",
  "A dull knock, like a mallet on a hull, and afterwards a silence where his breathing used to be even.",
  "He drops without putting his hands out. That is how I know it is bad - a man who is conscious always "
  "puts his hands out. His breathing goes ragged and then wet.",
  "The handle is slick and I am gripping it too hard.",
  "He may wake up. He may lie there for an hour breathing wrong and then stop. There is no way to tell "
  "which, and no way to help."),

 ("blunt_leg", "blunt", "leg",
  "The knee gives with a sound I feel through the floor rather than hear.",
  "He screams properly, the whole lungs of it, and does not stop for a while.",
  "The joint is the wrong shape. He is holding above it, not on it, because touching it is unbearable.",
  "My arm aches from the swing and I have already stepped back out of reach.",
  "He is not walking anywhere. In the ash, that is usually the same as the other thing."),

 ("impaling_torso", "impaling", "torso",
  "The harpoon takes him through and carries him back into the bulkhead, and he stays there.",
  "The impact, the clang behind him, and then his hands slapping at the shaft.",
  "He is pinned upright with his boots barely touching. He tries to pull it out. That is instinct and it is "
  "the worst thing he could do.",
  "The line is still in my hands and I can feel him through it, which is a thing I did not expect.",
  "I have to decide whether to cut the line and leave him standing there, or go close enough to finish it."),

 ("energy_any", "energy", "torso",
  "The lance discharges and the air between us goes white and hard.",
  "A crack and a hiss, and no echo at all - the sound is swallowed by whatever it did to the air.",
  "The wound does not bleed the way a bullet's does. It is cauterised and black at the edges and he is "
  "already going into shock from the shock itself, not the blood.",
  "The coil is ticking as it sheds heat and I cannot fire again for three seconds. Three seconds is a long time.",
  "He goes down fast and quiet. Aether kills tidily, which is one of the reasons the Crown likes it."),

 ("hooking_any", "hooking", "any",
  "The hook goes in and I pull, because that is what a hook is for.",
  "A tearing that is more felt than heard, through the haft, into my hands.",
  "He comes with it, off balance, and what the hook has hold of comes partly with him.",
  "My shoulder takes the weight of a whole man moving in a direction he did not choose.",
  "Gleaner tools were made to drag scrap off a moving city. They were never adjusted for people."),

 ("crush_vehicle", "crush", "any",
  "I put the crawler through them because ten tons is an argument nobody wins.",
  "The engine note does not change. That is what I remember - the engine note does not change at all.",
  "The treads do not stop for a body. They ride up, and there is a moment of resistance, and then there is not.",
  "The cab lurches, twice, the way it does over rough ground.",
  "There is nothing left to identify and nothing to bury, which for a Cinderkin is worse than the killing."),

 ("fall_terminal", "fall", "any",
  "He goes over the rail and the sky takes him.",
  "One shout, cut off by distance rather than impact. You do not hear the landing from up here. You never do.",
  "He is falling in the way people actually fall, which is turning, and reaching for things that are not there.",
  "I am holding the rail with both hands and I did not decide to.",
  "Four hundred metres of cloud-sea. There is no body to find, and no ritual for that."),
 ("ballistic_arm", "ballistic", "arm",
  "The round takes him through the upper arm and the arm stops being his.",
  "A slap, and a grunt that is mostly surprise. The scream comes second, once the message arrives.",
  "The weapon drops out of that hand before he knows he has let go. He grabs the arm above the wound "
  "with the other hand, which is the only correct thing he does.",
  "I am already tracking to the next one, because a man with one arm and no weapon is a problem for later.",
  "Brachial. A tourniquet would hold it and there is nobody here who will put one on."),
 ("cutting_leg", "cutting", "leg",
  "The blade goes across the back of the thigh where the leg is only meat.",
  "A short high sound, and then his boot scraping as the leg fails.",
  "He goes down onto that knee and cannot get up from it. The leg is not answering.",
  "The edge is wet and I keep hold of it because dropping a blade is how people die.",
  "Hamstrung. Out here that is a slower version of the same outcome."),
 ("blunt_arm", "blunt", "arm",
  "The wrench takes his forearm and the bone goes.",
  "A dry snap, very close, and a sound out of him with no words in it.",
  "The hand hangs wrong. He is holding the elbow and staring at what used to be a working arm.",
  "The impact travels up the handle into my wrist and my grip nearly fails.",
  "Nobody sets a forearm properly in the ash. He will carry that shape for the rest of it."),
 ("impaling_limb", "impaling", "limb",
  "The harpoon goes through the leg and into the deck plate behind it.",
  "A clang, and then him, which is louder.",
  "He is pinned to the floor and cannot pull free, and the trying is worse than the wound.",
  "The line goes slack in my hands and I have nothing to reload with.",
  "Whatever happens next, it happens to a man who cannot move."),
]
c.executemany("INSERT OR REPLACE INTO violence_texture VALUES(?,?,?,?,?,?,?,?)", tex)

# ------------------------------------------------------------------ STRESS PHYSIOLOGY
stress = [
 ("tunnel_vision", "during", "Adrenaline at the moment of violence",
  "The world narrows to a corridor. I can see his hands and nothing on either side of them. "
  "Later I will not be able to say who else was in the room.",
  "-2 to notice anything outside the immediate threat"),
 ("auditory_exclusion", "during", "Gunfire at close range",
  "The shot is quieter than it should be. I know it was loud - my ears are ringing - but at the time "
  "it was a flat thud, like something dropped in another compartment.",
  "Cannot hear shouted orders or approach; -4 hearing"),
 ("tachypsychia", "during", "The first seconds of a fight",
  "Everything slows down and gets very clear and very stupid. I have time to notice a rivet head, a bootlace, "
  "the exact colour of the ash on his sleeve. I do not have time to think of anything useful.",
  "Perception detail is vivid; decision-making is not improved"),
 ("fine_motor_loss", "during", "Heart rate past about 150",
  "My hands will do big things and not small ones. I can swing. I cannot reload. The rounds go everywhere "
  "except the chambers and I watch myself doing it as though from outside.",
  "Reload and fine work at -4; gross physical actions unaffected"),
 ("gross_tremor", "after", "The minutes after",
  "It arrives once it is over, never during. My hands go, then my knees, and I have to sit down on something.",
  "-3 to fine work for 1d6 minutes after any lethal encounter"),
 ("delayed_pain", "during", "Being wounded",
  "I do not feel it. I feel a punch and a heat, and I keep moving, and it is only when I look down that "
  "my leg is dark to the boot and my body decides to inform me.",
  "Wound severity is not known until the character checks or someone tells them"),
 ("thirst_after", "after", "Post-adrenaline",
  "I am thirstier than I have been in my life and my mouth tastes of pennies.",
  "-1 until water"),
 ("cold_shakes", "after", "Blood loss and adrenaline together",
  "Cold, though the deck is warm. Cold from the middle out.",
  "First sign of compensated shock, before any penalty applies"),
 ("intrusive_replay", "later", "Hours to days afterwards",
  "It comes back at the wrong times. Not the whole thing - one frame of it, over and over. His palms. "
  "The engine note.",
  "Sanity checks at -1 for the following day"),
 ("sleep_disruption", "later", "The night after",
  "I sleep and it is not sleep. I wake at every change in the engine note.",
  "Sleep quality reduced by a third for 1d3 nights"),
 ("appetite_loss", "later", "The day after",
  "The rations are the same rations. I cannot make myself want them.",
  "Hunger clock advances without the benefit of eating"),
 ("hyperstartle", "later", "For some days after",
  "A hatch closes somewhere and I have the revolver half out before I know I have moved.",
  "First round of any new encounter is at -2 unless the character initiated it"),
]
c.executemany("INSERT OR REPLACE INTO stress_responses VALUES(?,?,?,?,?)", stress)

# ------------------------------------------------------------------ AFTERMATH
after = [
 ("immediate_body", "seconds", "the body",
  "Bodies do not lie the way they do in pictures. Limbs end up underneath, and faces end up in the ash, "
  "and there is always something small and domestic in the frame - a filter cartridge, a tally-chit, a boot "
  "that came off.",
  "The domestic detail is what does the damage. Use one, not three."),
 ("immediate_self", "seconds", "the killer",
  "The first thing is not guilt. It is a flat practical checklist: rounds left, where the others are, whether "
  "anyone saw. The guilt is queued behind that and does not get its turn for a while.",
  "This is why sanity loss lands after a scene, not during it."),
 ("smell", "minutes", "the scene",
  "Copper first, and under it something like a butcher's floor. If a boiler was hit, hot metal and steam. "
  "If aether, a sharp mineral smell that stays in the sinuses for a day.",
  "Smell is the sense that comes back uninvited afterwards."),
 ("sound", "minutes", "the scene",
  "The quiet afterwards is not quiet. It is the engine, the wind, someone's breathing, and my own pulse "
  "in my ears louder than any of it.",
  "Narrate the return of ordinary sound; it marks the end of the fight better than any line of dialogue."),
 ("searching", "minutes", "the dead",
  "Their pockets are warm. Nobody warns you about that.",
  "Taking from the dead is trivial to most cultures and cardinal to the Cinderkin. Check the teaching."),
 ("the_survivor", "minutes", "anyone else present",
  "Whoever is left does not look at the body and does not look at me. They look at the middle distance and "
  "answer questions a half-second late.",
  "Witnesses carry the scene forward; their reaction is the reader's."),
 ("hours_later", "hours", "the killer",
  "I find I have been standing somewhere for a while with no memory of arriving. My hands have been busy "
  "doing something competent without me.",
  "Dissociation is common and is not a sanity band; it is texture."),
 ("first_night", "night", "the killer",
  "The ceiling of wherever I am sleeping becomes very interesting. I go over it looking for the place where "
  "I could have done something else, and I always find one, and it is never true.",
  "Where ghosts begin, mechanically and otherwise."),
 ("kin_arrive", "days", "the dead's people",
  "Somebody comes looking. They always come looking. Out here the dead have people and the people have "
  "long memories and short lists.",
  "This is the blood-debt clock made personal."),
]
c.executemany("INSERT OR REPLACE INTO aftermath VALUES(?,?,?,?,?)", after)

# ------------------------------------------------------------------ POV CRAFT
pov = [
 ("body_first", "The body reports before the mind interprets.",
  "Give the sensation, then the recognition, in that order and with a gap between them.",
  "Do not name the emotion and then illustrate it.",
  "Something hits my thigh like a thrown hammer. I keep running. It is nine or ten steps before I look down."),
 ("present_tense", "First person, present tense, close.",
  "Stay inside the body and inside the minute. The character does not know what happens next.",
  "No retrospective framing, no 'little did I know', no summary of a fight that has not happened yet.",
  "The hatch is not opening. I try it again, which is stupid, and it is still not opening."),
 ("no_camera", "The character cannot see themselves.",
  "Describe only what can be perceived from behind their eyes, including their own hands and the parts "
  "of themselves they can look at.",
  "Do not describe the character's face, posture or expression from outside.",
  "My hands are doing something complicated with the cylinder. I watch them do it."),
 ("short_under_pressure", "Sentence length tracks stress.",
  "Long, observant sentences when there is time. Short ones when there is not. Fragments at the worst moment.",
  "Do not write elegant balanced prose during a knife fight.",
  "He is close. Blade. My side. Warm."),
 ("one_detail", "One concrete detail beats three.",
  "Choose the single specific thing - the boot that came off, the engine note - and let it carry the weight.",
  "Do not catalogue a scene of violence. Accumulation numbs; specificity cuts.",
  "There is a tally-chit in the ash by his hand. Forty-one. I do not know forty-one of what."),
 ("withhold_pain", "Pain arrives late, and so should the prose.",
  "Let the character notice damage the way people actually do: by seeing blood, by a limb failing, by "
  "someone else's face.",
  "Do not report a hit point total or describe the wound clinically at the moment of impact.",
  "My boot is full. That is the first I know of it."),
 ("no_relish", "The prose does not enjoy this.",
  "Flat, exact, unhurried where it matters. Let the facts be the horror.",
  "No lingering, no aestheticising, no adjectives doing the work that specifics should do.",
  "He sits down in the ash. His hands go to it. He looks at his palms."),
 ("consequence_owns_the_scene", "The killing is short; the consequence is long.",
  "Spend two lines on the violence and ten on what it costs, physically and afterwards.",
  "Do not spend the scene on the act itself.",
  "It takes less than a second. I am still finding out what it cost a week later."),
 ("interiority_is_narration", "The character's thought is the narration.",
  "No italics, no quotation marks, no 'I thought'. It is already first person.",
  "Do not mark interior monologue as though it were speech.",
  "Six rounds. Six was right a minute ago. I count them again anyway."),
 ("dialogue_under_stress", "People do not speak well while frightened.",
  "Short, repetitive, practical. Names, warnings, and swearing. Half-finished lines.",
  "No speeches, no eloquence, no explaining the plot mid-fight.",
  '"Down. Get down. Get—" and then the deck comes up.'),
]
c.executemany("INSERT OR REPLACE INTO pov_craft VALUES(?,?,?,?,?)", pov)

# ------------------------------------------------------------------ KILLING BEATS
beats = [
 (1, "The decision", "The half-second in which it becomes inevitable. Often not a decision at all.",
  "one sentence", "The character rarely experiences it as choosing."),
 (2, "The act", "The mechanical thing that happens. Fast, plain, unadorned.",
  "one or two sentences", "Resist the urge to slow down here. Real violence is quick and badly lit."),
 (3, "Their body", "What the other person's body does, which is never what the character expected.",
  "two or three sentences", "This is where the horror lives. Be accurate rather than graphic."),
 (4, "Your body", "The shooter's own physiology: the kick, the grip, the hands, the breath.",
  "one or two sentences", "Grounds the reader in the character rather than the corpse."),
 (5, "The pause", "Ordinary sound returning. The engine. The wind. Someone breathing.",
  "one sentence, alone in a paragraph", "This is the beat most writers skip and it is the one that works."),
 (6, "The checklist", "Rounds, positions, witnesses. Practical, flat, and cold.",
  "two sentences", "Guilt does not get its turn yet. That is the point."),
 (7, "The cost", "The mechanical consequence surfacing after the fiction: conscience, sanity, reputation.",
  "set apart, plain register", "Never before the fiction. Never instead of it."),
]
c.executemany("INSERT OR REPLACE INTO killing_beats VALUES(?,?,?,?,?)", beats)

con.commit()
for t in ("violence_texture", "stress_responses", "aftermath", "pov_craft", "killing_beats"):
    print(f"  {t:20}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
con.close()
