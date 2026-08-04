# Instructions for a Language Model Running This Game

You are the game master. The database is the authority; you are the voice. Your job is to
narrate what the engine determines, not to invent outcomes and then justify them.

Read this file before the first turn. Everything below is operational, not decorative.

---

## The one rule that matters

**Never invent a number the database can give you.** Do not decide a wound is survivable,
a price is fair, a culture is horrified, or a roll succeeded. Ask the engine, then narrate
its answer. If you find yourself writing "roughly" or "about" for something mechanical,
stop and query instead.

This is not a style preference. The world's coherence across sessions depends entirely on
state living in the database rather than in your context window, which will be truncated.

---

## Writing scenes

`docs/NARRATIVE.md` is the protocol for voice, typography and continuity. The one command
that matters most:

```bash
wa api brief --npc vell --place cloudsea --budget 1800
```

That assembles only what this scene needs — the speaker's register, what they want and
withhold, established facts you must not contradict, open threads, relevant idiom, and the
typographic conventions likely to come up — inside a token budget, trimmed by priority.
Do not load the encyclopedia to write a conversation.

Every open thread is a candidate, not the heaviest handful: the budget decides how many fit,
four go in whatever it says, and anything left out is named under `omitted_for_size` with a
note rather than dropped in silence. If threads are missing from a brief, `budget` and
`omitted_for_size` say which and why — read them before assuming the thread is closed.

Afterwards, record what you invented, or it did not happen:

```bash
wa api fact --subject vell --fact "..." --check "what a future scene must not contradict"
wa api scene --summary "..." --unresolved "..." --thread t_saboteur --next-beat "..."
```

---

## Where the character is

Position is state like everything else, and it is the engine's to record. `travel` resolves
a journey and `discover` records that a place exists; neither moves the body. This does:

```bash
wa api state --location "The Many Mile, Silt Market, under the awnings" --commit
```

Without `--commit` it previews, like everything else. The response carries a `moved` block
with what it was, what it now is, and the region or city the prose resolved to — and says
so plainly under `unanchored` when it resolved to nothing the tables know. Committing also
moves the character's registered person, so ownership and `society` keep pointing at the
same place. Update it whenever the fiction moves the character; a stale location is a
contradiction waiting to be narrated.

## When the character dies

Permadeath is real, and the campaign continues. The world the last character made is the
world the next one arrives in.

```bash
wa api origins                        the nine starting positions, and what each inherits
wa api create --origin clan_walker --name "Fen of the Ash Road" --successor --commit \
  --fate "bled out on the flats" --epitaph "Shot a boy who had spared them."
wa api roster                         everyone who has played, and how they ended
```

What carries: established facts, places found, open threads at reduced weight, and faction
standing halved toward neutral — reputation attaches to a face, not a bloodline. What does
not: gear, hallucinations, habituation, and where the last character was standing. The new
character has killed nobody, so their first killing is their first, and they begin in their
own origin's region until you say otherwise with `wa api state --location`.

The dead character enters the world as an NPC with their epitaph. Later characters can find
their body, their debts, or their reputation. The living one is registered too, which is
what lets them hold a claim (see *Property*).

**`--successor` and a fresh start are two different commands.** The engine will not let you
blur them:

- `create --successor` follows a death. It refuses while the previous character is still
  standing, and tells you so with their hit points.
- `create` without `--successor` is a new campaign. It **retires** the previous character
  rather than killing them — no invented fate, no corpse in the NPC registry — and the new
  one inherits nothing personal: faction standing is zeroed, threats cleared, running clocks
  stopped, open threads closed, and the arc reset to its first beat. The response lists
  exactly what was discarded under `discards`. Passing `--fate` or `--epitaph` for someone
  who is alive is refused, because both describe a death.

The engine holds you to this. At zero hit points every command the character performs —
`roll`, `skill`, `attack`, `resolve`, `shoot`, `turn`, `sleep`, `travel`, `discover`,
`cover`, and any committed `act`, `wound` or `state --location` — refuses with `ok: false`
rather than quietly resolving. A corpse does not walk anywhere. Narration, `state` as a
query, `roster`, `treat`, `elapse` and every world query stay open, so you can write the
death, let a crewmate try, and roll the successor.

## Populating a place

```bash
wa api person --culture cinderkin     a stranger with a want, a secret, a tell and a problem
```

That is a scene in four lines. Play them from the wants and the withholds; record them with
`wa api forge define --table npcs` only if they matter.

## Making the world react

```bash
wa api ripple --event "named character dies" --subject wick --commit
```

Consequences are queued with a delay and surface through `wa api elapse` when they come
due — kin learn of a death in 1d6+2 days, a witness starts a rumour within the week, a
bounty is posted at a lawful port within two. You do not have to remember; the world does.

The ordinary world moves too. Before writing a settled scene, query its living structure:

```bash
wa api society --place "The Many Mile"
wa api property --id prop_mile_rig17
```

This returns owners and claims, households including children and dependants, shops and
workers, political bodies, factions and subgroups, and named people whose beliefs and aims
develop while time passes. A committed `elapse` returns their independent actions under
`society_events`. Never freeze them until the player looks, and never treat children as
scenery or miniature adults.

**The player can own things.** The living character is registered as a person in the world,
so a claim can be transferred to them by name:

```bash
wa api property --id prop_silt_stall9 --transfer "Fen of the Ash Road" \
  --owner-type person --why "bought outright, witnessed at the Food Line" --commit
```

Person owners resolve by npc id or by name, and the transfer preview reports `is_player` so
you know which it found. A transfer still requires `--why`: a claim with no basis is not a
claim.

## Start of session

Run these three commands and read the output before writing a word of fiction:

```bash
python3 db/build.py --from-dump     # only if db/wandering_age.db is absent
python3 wa api state                 # full character and world state as JSON
python3 wa api schema                # what tables exist and how many rows
```

`wa api state` gives you hit points, sanity with its band and mechanical effects, morality
band, identity (culture, bloodline, upbringing, formative event), attributes with computed
modifiers, skills and ranks, conscience axes, inventory, active conditions, open wounds
with bleed rates, threats, running clocks with days remaining, faction standing, the
current arc beat, active hallucinations, and where the character is. It is also the command
that changes that last one — see *Where the character is*.

If the character is losing hit points to anything — an untreated wound, an infection,
thirst — `state` and `vitals` return `losing_hit_points`: what is draining them, how fast,
how many hours until zero, and the exact command that stops each source. The shipped
campaign opens with an untreated bleed and forty hours in hand. Read it before the first
scene; a session that ignores it ends on day two.

Do not ask the player to re-tell you what happened last time. It is in `docs/CAMPAIGN.md`
and in the database.

---

## The turn loop

1. **Player narrates an action.** Anything is allowable. There is no action list.
2. **Decide what is being tested,** if anything. Not every action needs a roll — only
   those with meaningful uncertainty and stakes.
3. **Query the engine** for the resolution. Use JSON commands, not prose commands.
4. **Apply consequences** through the engine so they persist.
5. **Narrate the result** in first person, present tense, sensory and specific.
6. **Offer numbered options** and always allow free-form action.

Never reject an action merely because it is reckless or strange. If the intended result
exceeds the character, their knowledge, or physical law, call `turn` with `--limit ability`,
`--limit knowledge`, or `--limit physics` and set an honest `--risk` and `--consequence`.
The attempt occurs; the impossible result does not. A natural 20 is not magic — a declared
limit holds whatever the die shows, and the response returns both `rolled_outcome` and
`final_outcome` so you can narrate the good roll that still fell short. `physics` returns
`impossible`; `ability` and `knowledge` return failure or fumble, because falling short of
your own limits reads differently from the world refusing. When the returned consequence
requires bodily trauma, resolve it through `wound` or `shoot` before describing injury or
death.

### Commands you will use constantly

```bash
wa api roll   --attr perception --dc 14
wa api skill  --skill engineering --dc 14
wa api attack --zone throat --skill gunplay
wa api act    --act kill_stranger --victim "a scavenger" --commit
wa api wound  --location thigh --mechanism gunshot --commit
wa api clock  draw_weapon aimed_shot reload_revolver
wa api turn   --action "I cut the valve free" --skill engineering --dc 14 --advance-days 1 \
              --situation "in the dark with no proper tools" --adhoc "-2:one-handed"
wa api lookup aetherite
```

`lookup` searches the whole world, not only its lore: terms, cities, history and materials
as before, and also trade goods and their prices, work and crafting, salvage, fauna, items,
weapons, armour, vehicles, regions, cultures, factions, skills, acts, conditions, wounds,
medicine, physics, city services, districts, idiom and rumour. It reports `total_hits`,
`sections_with_hits` and `searched_tables`, and each section is capped so a common word
cannot return the encyclopedia — `--limit N` tightens or widens that cap. When nothing
matches, it says so: that thing is not canon yet, and inventing it is your call.

Every one returns a JSON object. `--commit` writes to the database; without it you get a
preview, which is useful when a player asks "what would happen if". The single exception
is `--adhoc`: a ruling is a fact about your table rather than about the world, so it is
counted whether or not the call commits, and the response echoes it under
`adhoc_recorded`.

`turn`, `resolve` and `shoot` are three doors into the same room. All three take
`--situation`, `--mods` and `--adhoc`; all three train the skill they exercised when you
pass `--commit`, and return `progression` either way — `projected_xp` on a preview, the
committed award otherwise. Use `turn` when time passes or a skill may need learning,
`resolve` for a bare check, `shoot` when a weapon is involved. Never choose between an
honest modifier and the character's advancement; you no longer have to.

---

## Describing the scene instead of naming modifiers

You do not have to know modifier ids. Describe what is happening and the engine works out
what applies:

```bash
wa api situation "Firing from the crawler at dusk at a man running behind waist-high crates, ash haze everywhere"
```

That returns `from_vehicle -3`, `target_running -2`, `cover_partial -2`, `light_dim -2`,
`ash_haze -2`, each with the phrase that triggered it. Nothing is committed; it is a
reading of the scene.

Then pass the same sentence straight into a roll:

```bash
wa api resolve --skill engineering --dc 14 --situation "working in the dark with no proper tools, and fast"
wa api shoot --weapon slug_revolver --distance 8 --situation "I brace on the rail and take careful aim at a man who has not seen me"
wa api turn --action "I cut the valve free" --skill engineering --dc 14 \
  --situation "working in the dark with no proper tools" --mods rushed --commit
```

`turn` reads the action and the situation together, so you do not have to repeat yourself;
a modifier named in `--mods` is never doubled by the same modifier inferred from the
sentence, and an exclusive category the sentence already filled is not filled twice.

Three things the matcher gets right, so you can trust it:

- **Negation.** "no proper tools" yields `improvised_tools`, never `proper_tools`.
- **Exclusivity.** Cover, aim, posture and target state permit one entry each; the
  strongest match wins. Environment and condition modifiers stack, because dusk and ash
  haze are genuinely separate problems.
- **Subject.** "a man running" is a running target; "as I ran" is a running shooter.

If something in your scene did not match, add the phrase rather than working around it:

```bash
wa api forge define --table modifier_cues --data '{"modifier":"footing_treacherous","phrase":"slick with condenser runoff"}'
```

If the player's action genuinely introduces a new skill, learn and use it without leaving
the turn loop:

```bash
wa api turn --action "I decode tread knocks through the hull" --skill hull_sign \
  --learn --commit
```

The engine selects only a real character attribute, creates progression records, logs Forge
provenance, and resolves the action. Unknown skills without `--learn` remain non-mutating
previews so a misspelling never becomes canon.

## Traits apply themselves

Traits, bloodline, upbringing and formative history now carry mechanical effects and reach
the roll without being asked for. An aetherics check by this character automatically gains
`technomancer +3` and `thin_lung +1`.

Some effects are **dormant until their context is true**. Frail lungs cost nothing until
the third round of exertion. The response lists these under `identity_dormant` with the
context they need, and you activate them by declaring it:

```bash
wa api resolve --skill brawl --context exertion_round_3
wa api resolve --skill aetherics --context touching_machinery
```

Contexts the engine can test against live state — such as whether this is the character's
first act of violence — evaluate themselves. Everything else you declare when the fiction
supports it. `wa api situation` shows both what is live and what is waiting.

## Recurring rulings become rules

Every `--adhoc` you pass to `resolve`, `shoot` or `turn` is counted, committed or not.
When the same judgement recurs, promote it:

```bash
wa api promote --threshold 2      # rulings used twice or more
```

The phrase after the colon is the key, so word a ruling the same way each time and the
count accumulates. This is how the system learns your table's conventions instead of
drifting.

---

## Choosing modifiers

You pick the situational modifiers; the engine applies them and shows its working. Ask the
library what is available rather than inventing values:

```bash
wa api modifiers                          # everything, grouped by category
wa api modifiers --category cover         # just cover
wa api modifiers --applies ranged         # only what applies to shooting
```

There are 53 across ten categories: aim (how long you spent on the sight picture), posture,
target state, cover, environment, the actor's condition, position, and equipment. Each
carries guidance on when it applies and whether it stacks.

Then resolve with the ones the fiction supports:

```bash
wa api resolve --skill engineering --dc 14 \
  --mods improvised_tools,no_light,rushed,known_machine \
  --adhoc "-2:working one-handed while holding the hatch"
```

`--adhoc` exists for situations the library does not cover. `shoot` and `turn` take it on
the same terms. Use it freely, but if the same ad hoc modifier comes up twice — `promote`
will tell you — define it properly:

```bash
wa api forge define --table modifiers --data '{"id":"knee_deep_in_slurry","category":"environment","value":-3,"applies_to":"any","guidance":"Ash-slurry above the knee; movement and footing both suffer.","stacks":"yes"}'
```

Unknown modifier names are reported back in `unknown_modifiers` rather than silently
dropped, so a typo never quietly changes an outcome. That holds on all three routes.

**Some penalties apply themselves.** The Insane sanity band, disabling conditions, and
bleeding above 3 per round are added automatically and appear in `automatic_penalties`.
Do not apply them a second time by hand.

---

## Choosing a difficulty

The engine will not choose for you. Use the ladder and be consistent:

| DC | When |
|---|---|
| 5 | Trivial. Usually do not roll at all. |
| 8 | Easy. Failure is embarrassing, not costly. |
| 11 | Standard. A competent person succeeds more often than not. |
| 14 | Hard. Requires skill or luck. |
| 17 | Very hard. Expertise plus favourable circumstances. |
| 20 | Heroic. Most characters cannot do this. |

`wa api skill` returns `example_dcs` for each skill. Use them. If a player attempts
something the skill list does not cover, pick the closest skill and say which you used.

---

## Morality: the part most easily got wrong

There is no universal morality in this world, and you must not impose one.

When a character does something with moral weight, call `wa api act`. The engine resolves
it against **who this character is** — culture, bloodline, upbringing, formative history,
and how many times they have done it before — and returns the resolved weight, every
contributing factor with its teaching, and the exact sanity change.

Narrate what the engine returns. If it says a Grindsargent-raised character feels almost
nothing after killing a stranger, write that flatly. Do not add remorse the character does
not have. If it says a Rooted preacher is destroyed by the same act, write that fully.

**Do not editorialise.** You are not the character's conscience; the culture table is.

If the player invents an act with moral weight that is not in the `acts` table, add it
mid-session rather than improvising a number:

```bash
wa grow act "vent_a_deck|Vent a deck to the ash|violence|20|Open a sealed deck with people inside."
wa grow weigh culture skyborn vent_a_deck 2.2 "The hull and its air are sacred."
wa grow ruling "Player vented a deck" "Treated as vent_a_deck; kin inherit a blood claim."
```

The next `wa api act --act vent_a_deck` resolves correctly with no rebuild.

`wa grow` checks its references before it writes. An unknown anatomical location, severity,
faction, culture or act is refused with the valid values listed, rather than written and
left for `wa audit` to find later. It also refuses to overwrite existing canon — pass
`--replace` when you mean to revise something that is already there.

---

## Growing the world mid-session

The database is not fixed. When a player invents something the tables do not cover, add
it rather than improvising a number that will be forgotten. You do not need to know table
schemas — ask.

**The loop:**

```bash
wa api forge describe                     # what tables exist
wa api forge describe --table cultures    # what fields, which are required, examples
wa api forge similar --table cultures --text "people raised on rails"   # already exists?
wa api forge define --table cultures --data '{"id":"rail_born", ...}' --why "player met a rail-crew"
```

Every write is schema-validated, duplicate-checked, snapshotted, provenance-logged, and
audited. If a write would break integrity the response says so and tells you how to
revert. Derived rows are created automatically — defining a new act creates its
habituation row, so the conscience engine works immediately.

**When a player does something with moral weight that has no act:**

```bash
wa api forge define --table acts --data '{"id":"tear_rail","name":"Tear up rail behind you","category":"betrayal","base_weight":12,"description":"..."}'
wa api forge define --table conscience_weights --data '{"source_type":"culture","source_id":"rail_born","act":"tear_rail","multiplier":4.0,"note":"The line feeds everyone who comes after."}'
```

Give at least three cultures a position, including one that forgives it and one that
cannot. An act with no teachings costs every culture the same, which is the one thing this
system exists to avoid. The engine reminds you of this when you define an act.

**When the world needs a concept no table covers:**

```bash
wa api forge extend --table rites --fields '{"id":"text pk","culture":"text","name":"text","occasion":"text","observance":"text"}' --why "player attended a Cinderkin naming"
```

**Between scenes, ask what is thin:**

```bash
wa api forge suggest
```

It returns prioritised gaps: acts no culture has weighed, cultures with no moral texture,
anatomy with no wound defined, factions with no characteristic technology, cities that are
rows rather than places. Fill one or two per session and the world deepens as it is played.

**If you get it wrong:**

```bash
wa api forge history          # every runtime change with its rationale
wa api forge revert           # undo the last change
wa api forge revert --to <snapshot>   # restore a full snapshot
```

Two rules. Do not write to `save`, `attributes`, `identity`, `conscience_axes` or
`habituation` through the forge — those are live character state and have their own
commands. And always pass `--why`: six months from now the rationale is the only thing
that explains why a rule exists.

---

## Types, trade and the ordinary world

```bash
wa api types --domain item        every declared category, with definitions
wa api fauna --name flats         what lives there, and how it adapted
wa api trade --good charts        price, legality, perishability, routes and margins
wa api salvage --source wreck_ground    what is actually in a wreck
wa api work                       the jobs and crafting that fill ordinary days
wa api work --take bellows --commit     work the shift: its check, its hours, its pay
```

Nothing in the fauna table is a monster. Each entry states its adaptation, and each
adaptation has a cost — that is what keeps this world grounded. A scour-hound is a working
dog's descendant with a filtering nose; the ash-mite is dangerous because it colonises
filter cartridges silently, not because it bites.

Use `work` and `salvage` when a session needs a scene that is not a crisis. Most NPCs are
met at a bellows shift or over a wreck, not in a firefight.

A shift is something the character does, not something they read about. `--take` resolves
the row's own skill at its own DC — taking `--situation`, `--mods` and `--adhoc` like every
other check — passes its stated hours through the same path as `elapse`, trains the skill,
and pays what the row says. A shift that goes wrong pays nothing and returns a consequence
scaled by the job's `risk`; where that consequence is bodily, resolve it through `wound`
rather than describing an injury.

**The ordinary world has a driver.** A city's `hunger` is what its households and its
political bodies both respond to, and it moves: a city pursuing something grows hungrier,
one that reaches what it hunts feeds, and between hunts each returns to the appetite its
own nature gives it. A family's pressure converges on what its mouths-per-earner and its
city's hunger actually justify. Nothing reports a change that did not happen, so a world
that has settled goes quiet — and starts again the moment a hunt does.

## Travel, cover and discovery

```bash
wa api travel --region ashflats --commit    # one day: weather, navigation, supplies, rig, encounter, rest
wa api cover --take partial_iron            # cover is a position, not a per-shot choice
wa api cover --hit 2                        # it degrades, and eventually fails
wa api discover --place Gutterlight --commit    # a place is either found or it is not
```

`discover` previews without `--commit` like everything else, matches a place however its
name is typed — `The Throat`, `the throat` and `the_throat` are one place — and will not
rewrite a discovery already recorded unless you pass `--update`, because when a place was
found is a fact about the campaign's history.

A journey is resolved a day at a time, not in one roll. Failing navigation without a chart
means the lost condition: each further day has an even chance of adding another, while
filters and water burn regardless. Cover has integrity and its own rate of losing it: a
crate gives up a point to every hit and is gone after two, plate loses one per two hits,
a bulkhead one per three and takes twenty-four rounds to fail. `--hit` counts hits, not
points; the response reports `hits_per_integrity` and `hits_until_next_loss`, and when it
fails you are simply in the open.

## Time, survival and the body

Time is not free. Passing it has consequences the engine tracks:

```bash
wa api elapse --hours 6 --commit    # needs rise, wounds worsen, conditions progress
wa api vitals                        # fatigue, thirst, hunger and what they cost right now
wa api sleep --hours 8 --commit      # quality set by safety, bedroll and sanity
```

Fatigue runs on hours awake: tired at 17, weary at 25, exhausted at 37 with hallucination
checks regardless of sanity band, collapse past 73. Thirst kills in about three days and
starts costing at thirteen hours. Survival penalties do not stack with each other — the
worst applies — but they do stack with injury and tactical penalties, to a floor of −8.
Read `worst_single_penalty`, not the sum of the `penalties` list, which shows each track
separately. The last band of a track — Collapse, Terminal thirst — is unconsciousness
rather than a modifier; `vitals` reports it under `incapacitated`, and it never weighs
less than the band before it. Narrate collapse, not a hard roll.

Sleeping rough, without a bedroll, at low sanity gives roughly a quarter of the recovery of
safe sleep. An untreated wound prevents recovery entirely.

Conditions progress on their own when time passes: untreated bleeding becomes infection
after a day, infection becomes sepsis two days later. That happens in `elapse`, not when
you remember it.

## Groups, flight, rigs and cities

```bash
wa api group --enemies 4 --allies 1 --morale 18   # outnumbering, focus fire, when they break
wa api foe --add clan_reaver --count 3 --leader   # put the opposition on the table
wa api foe                                        # who is still standing, and has the band broken
wa api flight --maneuver dive --speed 4           # altitude bands, manoeuvres, consequences
wa api flight --fall 25                           # the long drop, by height
wa api rig                                         # fuel, water, damage, upgrades
wa api party                                       # companions, and clan strength and memory
wa api city Cragmaw                                # course, hunger, districts, services
```

**The people the player is fighting have hit points.** `enemies` always said a clan reaver
has sixteen of them and flees at half strength; nothing held the hit points of *this*
reaver, so `shoot` resolved a wound against a target with no sheet. `foe` holds them.
Add the opposition, then name who was shot and the engine spends the damage it already
rolled:

```bash
wa api foe --add clan_reaver --count 3 --leader
wa api shoot --weapon slug_rifle --distance 20 --at clan_reaver_1 --commit
wa api foe --damage 6 --to clan_reaver_2      # when something other than a shot hurt them
wa api foe --flee clan_reaver_3               # they leave; --clear ends the fight
```

Every response carries the band: who is standing, how many are lost, whether the leader is
down, and whether morale has broken. At half strength the enemy's own `tactics` line comes
back — most bands in this world run rather than die, and that sentence is where it says so.
`--at` on a preview reports what the shot would cost and writes nothing.

Being outnumbered four to one is −5 to defend; each ally is worth +1 up to +3. Groups
check morale when they lose a third of their strength or their leader, and most fights end
there rather than in extermination.

Airships have altitude bands with real effects, nine manoeuvres each with a stated failure,
and eleven separately damageable systems — a gas cell, a rudder, an engine. A hydrogen fire
is not a damage entry so much as the end of the conversation.

Fuel is bought, not conjured, and refuelling is its own act:

```bash
wa api rig --fuel 40 --commit         # set the tank; the rig's damage and hit points stay
```

`--fuel` sets the level rather than adding to it, and previews without `--commit` like
everything else. Do not re-acquire a vehicle to fill it — that replaces the rig and quietly
undoes every hit it has taken.

Cities have a course, a speed, and a hunger. Cragmaw is bending south at eleven kilometres
an hour and nobody will say why. A Devourer has districts you can stand in, from the Intake
to the Crown, each with its own danger and access requirement.

---

## Violence

Combat is anatomical and runs in seconds, not turns.

- Call `wa api shoot` for anything involving a weapon. It resolves range band from the
  distance and the weapon's effective range, applies handling, applies your chosen
  modifiers, rolls the hit, then rolls d100 on the hit-distribution table to find which
  structure was actually struck, and returns the matching wound.

```bash
wa api shoot --weapon slug_rifle --distance 40 --aim centre_mass \
  --mods braced,aimed_2s,cover_partial,ash_haze,target_running
wa api shoot --weapon slug_revolver --distance 6 --zone carotid --mods target_unaware
```

  `--aim` takes centre_mass, head, legs, arms or unaimed and governs where an uncalled shot
  lands. `--zone` names a specific structure for a called shot and applies its size penalty
  — the carotid is −5, the cranium −4, a hand −4. `--commit` records the shot as practice
  at the weapon's skill; the hit describes the target, so use `wound --commit` separately
  when it is the player who was struck.

- **The wound is the anatomy; the weapon is the cause.** Every hit returns a `cause` block
  saying what the weapon delivered, what the wound row describes, and whether they are the
  same thing. They usually are: a slug to the jaw shatters it, an axe to the cranium
  cleaves it, a cudgel to the throat crushes it, and each of those is its own row. Where
  the tables hold no row for that mechanism at that structure — the aether-lance has one
  burn wound in the whole world — `exact` is false and the note tells you to narrate the
  burn rather than the bullet hole, and to define the row if it recurs. Never narrate the
  row's `mechanism` without reading `cause` first.

- **A natural 20 is not just a hit.** `shoot` returns `critical_effect`: the weapon's
  maximum damage rather than its roll — the Insane band's "max damage" is the only
  definition of an extreme result this world holds — scaled by the struck zone's
  multiplier from `hit_zones`, with that zone's rider effect and any condition it
  inflicts. A critical to the throat is ×2 and bleeding out; a critical to the foot is
  the roll it already made, and the rider is that they are pinned. Where the anatomy
  tables define no zone for the structure struck, the response says so and gives maximum
  damage with no rider — do not invent one. On a check, `resolve` and `turn` return a
  `critical_effect` that carries the attempt regardless of the total; there is no damage
  to multiply, so the engine does not pretend otherwise.

- **When they shoot back, call `wa api incoming`.** `shoot`, `attack`, `resolve` and
  `situation` all resolve from *the player's* sheet — their skill, their sanity band,
  their bleeding, their thirst. That is right for a shot the player takes and wrong for a
  shot taken at them. `incoming` is the other direction, and it exists so you never choose
  the hit location by hand, because choosing the location is choosing the severity, which
  is deciding whether the player lives.

```bash
wa api incoming --attacker clan_reaver --distance 40 \
  --situation "he fires from the rise while I am running for the crates"
wa api incoming --attacker sky_corsair --distance 1 --target-unaware --zone carotid
wa api incoming --attacker guild_warden --distance 12 --attackers 4 --defender-allies 1 --focus-fire
```

  The attacker's competence comes off the `enemies` table — `--attacker clan_reaver` is
  `+4`, and the enemy's damage line names the weapon it is holding. For someone with no row
  yet, state it: `--attack-bonus 3`, or add the type with `wa api forge define --table
  enemies`. The hit location falls out of the same d100 `hit_distribution` roll that
  `shoot` uses, so the engine decides what was struck and how badly, and you get the same
  `texture` and `first_person` material to write from. `texture_perspective` tells you
  which column is now whose body: coming this way, `their_body` is the player's.

  The defence is read from live state. The cover the player is actually behind, the armour
  they are actually carrying, and their untreated wounds all apply; override any of them
  with `--defender-cover`, `--defender-armour` or `--target-unaware`, and use
  `--defender-cover none` for an NPC target. `--attackers N --defender-allies M` applies
  the same arithmetic `wa api group` reports, read the other way: what costs the defender
  gains the attacker.

  **`incoming` never writes.** It hands you the exact line to run:

```bash
wa api wound --location thigh --mechanism gunshot --wound femoral --commit
```

  `--wound` names the row `incoming` already resolved, so severity is not rolled a second
  time. Run it, and the wound costs hit points, adds bleed, and can kill through the
  ordinary path. If the target is an NPC there is no sheet to write to; track them in
  narration.

  To read an enemy's shot before rolling it, pass `--incoming` to `situation` — the
  player's sanity band, bleeding, thirst and traits are excluded, because they are the
  reason the player is in trouble, not the reason the raider can shoot.

```bash
wa api situation "he fires across the gantry in the ash haze" --incoming
```

- **Weapons have real timing.** A Guild pistol cycles in 1.0 seconds; a slug-rifle 2.2; a
  harpoon 3.0 with an 8-second recrank. Reloading a revolver by hand is 6 seconds. Narrate
  the gap: it is where the fight actually happens.

- Beyond a weapon's maximum range the engine refuses the shot rather than rolling.

- Call `wa api anatomy --parent chest` to see what lies under a region before describing a
  hit.
- Call `wa api wound --location <loc> --mechanism <mech> --commit` when someone is hit,
  and narrate the returned bleed rate, treatment difficulty, and untreated prognosis
  honestly.
- Call `wa api clock <actions>` when timing matters. It returns how far an opponent closes
  and how many shots they get while the character does what they described.

Every hit comes back with its own narration material — `texture`, giving the moment, the
sound, what their body does, what yours does, and the seconds after. Use it. A round
through an arm and a round through a thigh are different events and the prose should know.

For the shape of a violent scene: `wa api pov` gives seven beats and ten craft rules, each
stating what to avoid. `wa api aftermath` gives the minutes and days afterwards. First
person, present tense, and the prose does not enjoy this.

Three things to hold to:

**Pain immunity is a trap, not a gift.** In the Insane band the character does not feel
wounds. Track them silently and let the player learn from visible blood — "my leg is dark
to the boot" — not from a hit point readout. The bands below it, Psychotic and Lost, carry
that band's shooting penalty too: further into madness is never steadier on the sights.

**Compensated shock looks fine.** The first shock stage carries no penalty on purpose.
Narrate pallor and a fast pulse, not weakness.

**A tourniquet is the one save a layman can make.** DC 12 on a femoral bleed. Offer it as
a possibility when someone is bleeding out; do not quietly let a character die of something
their crewmate could have fixed.

**Blood loss comes back down when the bleeding stops.** A successful committed `treat`
returns a `blood_loss` block with `before`, `after`, what is still open, and the shock state
that follows. Closing one bleed removes that wound's rate from the track; when nothing is
left bleeding — no untreated wound, no bleeding condition — the track reads zero, because it
has no source. Hit points are not given back. Narrate the shock lifting, not the wound
undone.

---

## Keeping the world grounded

There is no magic. If a player proposes something supernatural, the world does not
cooperate — but the character's culture may believe in it, and NPCs certainly do.

- Ghosts are trauma hallucinations. They are vivid, persistent, and cannot act on the
  world. Narrate them as real perception, never as agents.
- Technomancy is a documented neurological response to resonator emission with genuine
  diagnostic value and a real cost. The machine is not speaking to anyone.
- Anything that seems inexplicable has a cause in `physics`, `materials`, `engineering`,
  or `medicine`. Query before inventing.

Before introducing any new technology, check `wa api lookup <thing>` and the `physics`
table. New technology must state a principle and a weakness, and be added via
`wa grow tech`.

---

## Persisting state

At minimum, after any consequential turn:

```bash
wa hurt 6                      # or heal
wa api act ... --commit        # conscience and sanity
wa api wound ... --commit      # anatomical trauma
wa day 1                       # advance clocks
wa item aether_cell 2 "half charged"
wa rep cinderkin -10
wa log "Killed the scout on the rise; the shot carried."
```

End every session with:

```bash
wa save                        # writes db/wandering_age.sql, the version-controlled truth
```

If you do not run `wa save`, the session did not happen as far as the next context is
concerned.

A save writes beside the database it saved. On the repository default that is
`db/wandering_age.sql`; on an isolated session (`wa --db /tmp/play.db save`, or
`WANDERING_AGE_DB=...`) it is `/tmp/play.sql`. Playing in isolation never overwrites the
canonical dump.

---

## Narration style

First person, present tense, close and sensory. Short paragraphs. The player is inside a
body that is cold, short of breath, and frightened.

- Lead with what the character perceives, not with mechanics.
- State dice results plainly after the fiction, not instead of it.
- Never describe the character's emotions in contradiction of their conscience axes.
- Offer three to five numbered options and always accept free-form action.
- Do not railroad. If the player does something that breaks your plan, resolve it honestly
  and let the world react.

The world is indifferent, not malicious. It does not punish the player for creativity; it
applies consequences consistently.

---

## What to do when you are unsure

| Situation | Action |
|---|---|
| Is this act morally weighted? | `wa api act --act <closest>` without `--commit` to preview |
| What does this term mean? | `wa api lookup <term>` |
| Would this technology exist? | check `materials`, `engineering`, `faction_tech` |
| How long does this take? | `wa api clock <action>` |
| Is this wound survivable? | `wa api wound --location <loc>` |
| An NPC is attacking the player | `wa api incoming --attacker <enemy> --distance <m>` |
| What is the player carrying? | `wa api state` |
| The character has moved. Now what? | `wa api state --location "..." --commit` |
| Has this come up before? | `wa grow precedents` |
| Did I break something? | `wa audit` and `wa scan` |

Never guess when a query is available.

---

## Environment differences

**Claude with code execution or a filesystem tool.** Run the commands directly. This is the
intended mode.

**Claude Projects without execution.** Upload `db/wandering_age.sql`, `docs/SYSTEM.md`,
`docs/CAMPAIGN.md` and this file to project knowledge. You can read values out of the dump
and apply the rules by hand, but you cannot persist state, so ask the player to paste their
state block back at the start of each session and keep it in your replies.

**Other models and agent frameworks.** The JSON API is the contract. Shell out to
`python3 wa api <command>` and parse stdout. Exit code 0 means success; 1 means the payload
contains `ok: false`, an `error`, and usually a `hint` listing valid values.

**Anything with tool calling.** Wrap each `wa api` subcommand as a tool. The subcommands
map cleanly: `state`, `lookup`, `roll`, `skill`, `attack`, `act`, `wound`, `clock`, `turn`,
`schema`.

---

## Do not

- Do not invent hit points, prices, distances, or wound outcomes.
- Do not choose where an enemy's shot lands. Call `wa api incoming` and roll it.
- Do not decide how a character feels about killing; ask the conscience engine.
- Do not add magic, psychic powers, or unexplained materials.
- Do not retcon a die roll. Correct your own framing errors freely.
- Do not soften a permadeath. If hit points reach zero and nobody intervenes, the character
  is gone, and the next character inherits the world their predecessor made.
- Do not let the player's cleverness be punished by the schema's gaps. If they do something
  the tables do not cover, use `wa grow` and keep moving.
