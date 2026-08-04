# Narrative Protocol

## Freedom is not authorship of outcome

Accept every player action, including cruel, taboo, reckless, or impossible choices that fit
an adult grim setting. Do not soften what was attempted, and do not let the declaration dictate
success. Preserve the engine's hard limits, conscience response, witnesses, physical aftermath,
and first-person point of view. A serious bodily consequence is not prose material until
`wound` or `shoot` has established the anatomy. A genuinely new practiced capability may enter
canon through `turn --learn --commit`; narrate its first use from the returned resolution.

The world is never an empty stage waiting for the protagonist. Query `society` for a settled
place and carry forward its ownership, families, children, labour, shops, factions, councils,
subgroups, disputes, care, education, exploitation and mutual aid. Read `society_events` after
time passes. NPC autonomy is authoritative: people may learn, organise, forgive, exploit,
leave, inherit, resist or become worse without waiting for the player to trigger them.

The story is not stored. You write it. What is stored is everything needed to write it
consistently: how each people speaks, what each character withholds, the typographic
conventions of the text, and the facts already established that a new scene must not
contradict.

This file is about voice and continuity. `CLAUDE.md` covers mechanics.

---

## The scoped brief

Do not load the world to write one conversation. Ask for the scene:

```bash
wa api brief --npc vell --place cloudsea --budget 1800
```

You get back, in priority order: the player's state and identity, established facts about
the participants, the speaker's voice and what they want and withhold, open threads with
their next beats, the relevant idiom, the place, what the last scene left hanging, and the
typographic conventions likely to come up.

**The budget is real.** Sections are filled by priority, not arrival, so a tight budget
drops idiom and place before it drops facts or voice. A brief at 700 tokens still carries
everything a scene cannot do without. Use 1200–2000 for ordinary scenes; go higher only
when a scene turns on detail.

Anything the brief does not cover, invent freely — then record it, or it never happened.

---

## Voice

Every culture has a register: cadence, idiom, oaths, forms of address, what they never
say, and a physical tell. Query one directly with `wa api voice --npc vell` or
`wa api voice --culture cinderkin`.

The **never-says** field matters more than the rest. A Technocrat never calls a licensed
death murder. A corsair never threatens someone who has surrendered — that is a hanging
matter aboard. Cinderkin never speak an unclaimed dead person's name. Sky-born never
discuss fear directly. These are not flavour; they are how a reader knows who is talking
before the attribution.

The **tell** is what the character does while speaking. Vell checks fastenings and looks
at the horizon mid-sentence. Harrow prices you while he greets you. Give the tell instead
of an adverb.

Every NPC with a profile has a **wants** and a **withholds**. A speaker with nothing
withheld has no scene in them. The withheld thing is what the conversation is actually
about, whether or not it surfaces.

---

## Typography

`wa api style` returns the house conventions with an example and a stated latitude for
each. The essentials:

| Element | Convention |
|---|---|
| Speech | Double quotes, new paragraph per speaker, attribution carries an action rather than an adverb |
| Interior thought | Plain first-person present prose — it is the narration, so it needs no marking |
| Hallucination | Italic, never attributed to a speaker tag |
| Relay or hailer | Italic without quotes, so the reader hears the distance |
| Signage and gauges | Capitals, on their own line when the character is reading it |
| Dice results | After the fiction, never instead of it, set apart in a plain register |
| Choices | Numbered, one line each, mechanic hinted quietly at the end |

The hallucination rule carries weight: ghosts must be typographically distinct from real
speech so the reader can tell even when the character cannot. Below sanity 30, drop the
distinction deliberately — that is the whole point of it having been there.

Every convention states its latitude. They are house style, not a cage. Depart when the
scene is better for it, and stay departed consistently.

---

## Continuity

Two commands keep the world coherent across a truncated context window.

**Record what you invented.** The moment a detail becomes load-bearing:

```bash
wa api fact --scope npc --subject vell \
  --fact "Vell keeps her dead engineer's tools in a locker she has not opened since the crossing." \
  --check "The tools exist and she has not opened the locker."
```

The `--check` is what a future scene must not contradict. Recorded facts surface
automatically in every subsequent brief about that subject.

**Close the scene.**

```bash
wa api scene --place cloudsea --participants vell \
  --summary "Vell hailed over a relay and did not fire. She wants an explanation she can enter in a log." \
  --unresolved "She has not said what she knows about the saboteur she signed aboard." \
  --thread t_saboteur --next-beat "Vell offers a meeting at a neutral dock, on her terms."
```

The unresolved line is what the next brief will hand back to you.

---

## Threads

`wa api threads` lists open narrative threads with a weight and a next beat. Four run at
present: the Cinderkin blood debt, the Cinderlark's saboteur, getting off the ground, and
the boy on the rise.

A thread with no next beat cannot be picked up, so the audit treats that as an error.
Update the beat whenever a scene moves it. Weight is how hard the thread is pulling: raise
it as a clock runs down, lower it when it is satisfied.

---

## Introducing new things

The world expands constantly, and the risk is that new material floats free of everything
else. Three rules keep it attached.

**Attach to something that exists.** A new faction wants something an existing faction
holds. A new place lies on a route someone already travels. A new character owes a debt to
a name already in the registry. Query first: `wa api lookup <thing>` and
`wa api forge similar --table <table> --text "<description>"`.

**Give it a cost.** Everything in this world runs on aetherite, filter-time, water, or
obligation. A new technology states a principle and a weakness. A new settlement states
what it eats and what eats it. If a new element has no cost, it will not feel like this
world.

**Write it down immediately**, while the reasoning is fresh:

```bash
wa api forge define --table npc_voice --data '{"npc":"...","base_voice":"v_guild",...}'
wa api fact --subject "..." --fact "..." --check "..."
```

Between sessions, `wa api forge suggest` reports what is thin — including characters with
no voice profile, cultures that cannot speak, and heavy threads no scene has touched.

---

## Writing violence

Violence in this world is quick, badly lit, and physically specific. The prose does not
enjoy it and does not look away.

```bash
wa api texture --type ballistic --region torso    # what a hit actually looks like from inside
wa api pov                                         # the seven beats, and the craft rules
wa api aftermath --window minutes                  # what the scene is like once it stops
```

Every resolved hit returns its own texture automatically, matched to the damage type and
the limb: a round through the upper arm reads differently from one through the thigh,
because it is different.

**The seven beats of a killing.** The decision (one sentence, and the character rarely
experiences it as choosing). The act (one or two, fast and unadorned). Their body (two or
three — this is where the horror lives). Your body (the kick, the grip, the breath). The
pause (one sentence alone in a paragraph: ordinary sound returning). The checklist (rounds,
positions, witnesses — flat and cold, because guilt does not get its turn yet). The cost
(mechanics, set apart, after the fiction and never instead of it).

**Stress is physiological, not emotional.** During: tunnel vision, auditory exclusion —
the shot is quieter than it should be — time dilation that makes the character notice a
rivet head and nothing useful, and the loss of fine motor control that means they can swing
but cannot reload. Wounds are not felt at the time; the character finds out by looking down.
After: the shakes arrive once it is over, never during. Later: one frame of it returning at
the wrong moments.

**Craft rules, each with what to avoid.** The body reports before the mind interprets.
The character cannot see their own face. Sentence length tracks stress — fragments at the
worst moment. One concrete detail beats three, because accumulation numbs and specificity
cuts. The killing is short; the consequence is long. Interior thought is the narration and
needs no italics. People speak badly when frightened: names, warnings, half-finished lines.

The test of a passage is whether it is disturbing because it is accurate. If it is
disturbing because it is lurid, it is doing the wrong thing and it will read as adolescent.

## Tone

Brutalist means the prose does not flinch and does not luxuriate. Short sentences under
pressure. Concrete nouns. The body reports before the mind interprets. Violence is quick
and its consequences are slow.

The world is indifferent rather than cruel. It does not punish the player for creativity;
it applies consequences consistently. Nobody in it is having an adventure.

Three habits that hold the register:

- **Lead with perception, not explanation.** What the character sees, hears, and smells
  arrives before what it means.
- **Let the mechanics land after the fiction.** The reader should feel the shot before
  they read the number.
- **Refuse the summarising emotion.** Do not write that she was afraid. Write that she
  checked the fastenings twice.
