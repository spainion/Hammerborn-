# The Wandering Age

A database-driven grimdark RPG engine set in 2677, three centuries after the Sundering
left the ground poisoned and the survivors mounted their cities on treads, legs, wheels,
drills and wings.

There is no magic here. Every technology in this world has a stated physical principle,
a manufacturing chain, and a failure mode. The one novel material — aetherite — is a
metastable lanthanide-hydride lattice storing roughly 40 MJ/kg, released when a tuned
acoustic resonator destabilises it. It cannot be synthesised, which is why the world
fights over it.

Morality is not a scale. What an act costs depends on who the character is: their
culture, bloodline, upbringing, formative history, and how many times they have done it
before. The same killing that costs a Grindsargent convict almost nothing can break a
Rooted preacher's mind in a single stroke.

---

## Quick start

```bash
git clone <this-repo> && cd wandering-age
python3 db/build.py --from-dump      # restore the campaign database
python3 wa status                     # who you are, where you are, what is coming
```

Requires Python 3.11+ and the standard library. Optional: `weasyprint` for PDF and
`ebooklib` for EPUB generation (`pip install -r requirements.txt`).

---

## Layout

```
CLAUDE.md                   operating protocol for a model running the game
AGENTS.md                   tool-calling and agent framework integration
wa                          unified command line
db/
  build.py                  build from migrations, or restore from the dump
  wandering_age.sql         canonical dump - the source of truth in version control
  migrations/               ordered schema and content migrations
src/wandering_age/
  paths.py                  repo-root resolution, --db/env override, connections
  api.py                    JSON interface for models and tools
  context.py                compact briefing pack generator
  console.py                play console: status, rolls, travel, markets, state
  conscience.py             relative-morality engine, anatomy, real-time clock
  grow.py                   write new canon mid-session
  encyclopedia.py           generate the book from the database
tools/
  audit.py                  relational and domain integrity checks
  crossover.py              supernatural-language and contradiction scanner
  smoke.py                  exercises every command path with hostile input
  gaps.py                   domain coverage: is each area playable?
  playtest.py               full gameplay scenarios, checked for causal coherence
  invariants.py             property-based bug hunting with reproducible seeds
  stress.py                 writes, concurrency, reproducibility, migration idempotency
tests/
  test_world.py             tests covering schema, integrity, engine and API
book/                       generated encyclopedia source/output (HTML tracked; PDF/EPUB local)
docs/
  NARRATIVE.md              voice, typography and continuity protocol
  SYSTEM.md                 rules reference
  SCHEMA.md                 all tables
  CAMPAIGN.md               current campaign state
```

---

## For language models

`CLAUDE.md` is the operating protocol: what to query, when, and what never to invent.
`AGENTS.md` covers tool-calling and agent framework integration.

```bash
python3 wa api state          # full state as JSON
python3 wa api turn --action "I brace and fire" --skill gunplay --dc 14 --commit
python3 wa api turn --action "I read hull-sign" --skill hull_sign --learn --commit
python3 wa api progression    # uncapped per-skill experience and action history
python3 wa api society --place "The Many Mile"  # ownership, families, shops and politics
python3 wa api foe --add clan_reaver --count 3 --leader   # the opposition, with hit points
python3 wa api shoot --weapon slug_rifle --at clan_reaver_1 --commit  # spends its own damage
python3 wa api work --take bellows --commit    # a shift: its check, its hours, its pay
python3 wa api property --id prop_mile_rig17    # inspect a specific legal/material claim
python3 wa api act --act kill_stranger --commit
python3 wa context            # ~4k-token briefing pack for a context window
```

Every `wa api` command returns one JSON object. Exit 0 with `"ok": true`, or exit 1 with
`"ok": false`, an `error`, and a `hint` listing valid values. No tracebacks reach the
caller.

An unknown skill is previewed with a canonical governing attribute inferred from the
action. Add `--learn --commit` to adopt it explicitly during that same turn: the Forge
records provenance and creates rank, experience, and action-history integration
atomically. Typos are never learned unless the caller asks.

The world continues between player scenes, and its motion has a cause. A city's hunger
rises while it pursues, falls when it reaches what it hunts, and otherwise returns to the
appetite its own nature gives it; households converge on the pressure their mouths-per-
earner and their city's hunger actually justify; civic bodies gain or lose consent with the
material conditions they govern. Nothing is reported that did not happen, so a world that
has settled goes quiet and starts again when a hunt does. Cities expose property claims,
families and children, businesses, civic bodies, factions and subgroups through `society`;
ownership transfers are previewable and require an explicit legal or coercive basis.

Combat has two sides. `foe` holds the people the player is fighting — their hit points off
the `enemies` table, their armour, their morale, and whether the band has broken — so
`shoot --at <foe>` spends the damage it already rolled instead of handing a game master a
number to track in prose. The ordinary economy is playable too: `work --take` resolves a
job's own skill at its own DC, passes its stated hours, trains the skill, and pays what the
row says, or explains what settles a job paid in a share of salvage rather than a wage.

## The command line

```bash
python3 wa status                        # character sheet, clocks, threats, standing
python3 wa look aetherite                # search lore, cities, terms, NPCs, history
python3 wa roll perception 14            # d20 + modifier vs difficulty
python3 wa skill aetherics 14            # skill check with rank and condition penalties
python3 wa attack throat                 # called shot; sanity band penalties apply
python3 wa act kill_stranger "a gleaner" # resolve against this character's conscience
python3 wa wound thigh gunshot           # anatomical trauma with bleed rate and prognosis
python3 wa api treat --commit             # medicine roll; successful treatment stops bleeding
python3 wa clock draw_weapon aimed_shot  # real-time cost in seconds
python3 wa market gutterlight            # prices adjusted for local stock and reputation
python3 wa day 3                         # advance time; all clocks tick
python3 wa grow act "id|Name|violence|20|description"   # new canon, live
python3 wa audit                         # integrity checks
python3 wa scan                          # magic and contradiction scan
python3 wa book                          # regenerate the encyclopedia
python3 wa save                          # write the canonical dump
python3 wa api <cmd>                     # machine interface, JSON in and out
python3 wa context [--budget N]          # briefing pack for an LLM context window
python3 wa --db other.db status          # run a different campaign
```

Anything not routed explicitly falls through to the play console, so `city`, `term`,
`lore`, `timeline`, `faction`, `npc`, `rules`, `price`, `contracts`, `travel`, `region`,
`weather`, `rumor`, `ghosts`, `arc`, `xp`, `rest`, `hurt`, `heal`, `sanity`, `morality`,
`omega`, `item`, `threat`, `rep` and the `add-*` family all remain available.

---

## Working with the database

The SQL dump is the source of truth. The binary `.db` is build output and is gitignored.

```bash
python3 db/build.py --from-dump    # restore a campaign
python3 db/build.py                # rebuild the world from migrations (destructive)
python3 db/build.py --verify       # build, then audit and scan
python3 wa save                    # commit your session: writes db/wandering_age.sql
```

A normal session ends with `python3 wa save` followed by a commit, so the campaign state
is versioned alongside the rules.

---

## Design commitments

**Grounded.** Nothing violates physics. City drives are compound marine steam plant at
battleship scale. Airships are Zeppelin-era rigid practice using hydrogen, because helium
reserves died with the old industry. Hover-cities burn four times the fuel of a tracked
city, which is why only four exist. The square-cube law caps city size, so the ten
Devourers are all near the ceiling and nothing larger is coming. Ghosts are trauma
hallucinations; technomancy is a documented neurological response to resonator emission.

**Relative.** Nine cultures, seven bloodlines, eight upbringings and eight formative
events feed 56 specific teachings about 20 weighted acts. Habituation is modelled, so the
fifth killing lands lighter than the first — and the engine says out loud that the
numbing is itself the danger.

**Continuous.** Permadeath ends a character, not a campaign. Nine origins with their own
skills, kit and hook; a successor inherits established facts, discovered places and halved
reputation, while gear, hallucinations and habituation die with the body. The dead
character enters the world as an NPC with an epitaph. Strangers are generated with a want,
a secret, a tell and a problem — a scene in four lines. Deaths propagate on their own
clock: kin learn in 1d6+2 days, witnesses start rumours, bounties post at lawful ports.

**Typed.** A taxonomy layer declares all 54 categories the game uses — settlement,
locomotion, item, damage, hazard, faction and work types — each with a definition and
examples, and the audit rejects any weapon, item or city using a type nobody declared.

**Lived-in.** Nine adapted fauna, each with a stated adaptation and a cost rather than a
monster statline: scour-hounds that filter ash through matted nasal hair and follow the
treads, ash-mites that colonise a filter cartridge and halve its life invisibly,
vein-worms that concentrate lanthanides and so mark a live seam. Thirteen trade goods with
legality and perishability, eight routes with margins and risk, three salvage tables,
ten kinds of work and eight crafting recipes — the things that fill the days between
crises.

**Physically specific.** Seventeen violence textures keyed to damage type and body region,
giving the moment, the sound, what their body does, what yours does, and the seconds after
— so a round through an arm reads differently from one through a thigh. Twelve stress
responses grounded in real physiology: auditory exclusion, time dilation, loss of fine
motor control, and the fact that wounds are not felt at the time. Seven killing beats and
ten first-person craft rules, each stating what to avoid. Every resolved hit returns its
own narration material automatically.

**Narratively scoped.** Ten cultural voice registers with cadence, idiom, oaths, forms of
address, a physical tell, and — most usefully — what each people never says. Twelve
typographic conventions covering speech, interior thought, hallucination, relay voices,
signage, dice results and choices, each with an example and a stated latitude. A
token-budgeted scene brief assembles only what one conversation needs and trims by
priority, so facts and voice survive a tight budget while idiom and scenery are dropped.
Invented details are recorded as canon facts with a contradiction check and surface
automatically in later briefs.

**Adaptive.** Describe a scene in plain language and the engine infers the modifiers:
"firing from the crawler at dusk at a man running behind waist-high crates" yields five,
each reporting the phrase that triggered it. The matcher handles negation, keeps
mutually exclusive categories to one entry, lets environment effects stack, and
distinguishes a running target from a running shooter. Traits, bloodline and upbringing
carry machine-readable effects that reach rolls automatically, including effects that stay
dormant until their context is true — frail lungs cost nothing until the third round of
exertion. Repeated ad hoc rulings are counted and surfaced for promotion into the library.

**Adjudicated, not improvised.** A library of 53 situational modifiers — aim time, posture,
cover, light, footing, exhaustion, tools — each with guidance on when it applies, so the
game master selects rather than invents. Ad hoc values are allowed and can be promoted to
permanent modifiers mid-session. Sanity-band, condition and bleeding penalties apply
themselves. Weapons carry cycle time, reload time, range bands, handling and armour pierce;
a shot resolves range, hit, then a d100 hit-distribution roll to a specific anatomical
structure — the left lung field, the carotid, the inner thigh — and returns that
structure's wound with its bleed rate and prognosis.

**Complete across domains.** Fatigue by hours awake, thirst and hunger clocks, healing
timelines per severity, and conditions that progress on their own — untreated bleeding
becomes infection, infection becomes sepsis. Outnumbering, allies, focus fire and morale
for group fights. Altitude bands, nine air manoeuvres with stated failures, eleven
damageable vehicle systems, and a fall table where forty metres is simply death. Owned
vehicles with fuel burn, damage and upgrades. Companions with their own morale and loyalty,
clans with strength and memory. Cities with a course, a speed, a hunger, districts you can
stand in and services by class. A coverage tool (`wa gaps`) checks whether each domain can
actually be played, not merely whether its data is consistent.

**Consequential.** Wounds are anatomical, with bleed rates, treatment difficulties and
untreated prognoses. Blood loss drives a five-stage shock ladder whose first stage
carries no penalty, because compensated shock looks fine right up until it does not.
Combat runs on seconds, not turns. Death is permanent.

**Self-extending.** The forge lets a model grow the database during play without knowing
any schema: `describe` introspects tables and field requirements, `similar` catches
near-duplicates before a concept is reinvented, `define` validates and writes to any
canon table, `extend` creates whole new tables when the world needs a concept none covers,
and `suggest` reports prioritised gaps — acts no culture has weighed, factions with no
technology, anatomy with no wound. Every write is snapshotted, provenance-logged and
audited, with `revert` for when it goes wrong. Derived rows are maintained automatically,
so a newly invented act is immediately weighed against every culture's teaching.

---

## Verification

```bash
python3 wa verify               # every step of .github/workflows/ci.yml, run locally
python3 wa invariants           # property-based: ~1700 randomized calls against 14 invariants
python3 wa accuracy             # does every number the engine reports add up? ~860 checks
python3 wa playtest             # 10 full scenarios played end to end
python3 wa gaps                 # can each domain actually be played?
python3 wa smoke                # ~300 command paths, valid and hostile
python3 wa stress               # writes, concurrency, rebuilds, migration idempotency
python3 tools/stress.py --ports 16 --cycles 20  # deep isolated-writer multi-port sweep
python3 tests/test_world.py     # complete world and engine regression suite
python3 wa audit                # relational and domain integrity checks
python3 wa scan                 # supernatural language and cross-table contradictions
```

### If the hosted workflow never runs

Jobs that complete in seconds with no runner assigned (`runner_id: 0`, no steps, no logs)
never reached a machine. Nothing in this repository causes that — a job containing only
`echo` fails the same way. Two things to check, both outside the repository:

1. **Settings → Actions → General** — Actions may be disabled or restricted.
2. **Billing** — an unpaid balance or spending-limit block disables Actions for an
   account, including on public repositories where the minutes themselves are free.

If neither can be changed, `runs-on` reads the repository variable `RUNNER_LABEL` and
falls back to `ubuntu-latest`. Set it to `self-hosted`, register a runner with
`Settings → Actions → Runners → New self-hosted runner`, and the workflow runs there with
no edit to the workflow file.

> **Before doing that on a public repository:** a self-hosted runner will execute code
> from fork pull requests on the machine you register. Only do this on a machine you are
> willing to have run untrusted code, or restrict the workflow's triggers first.

Either way, `wa verify` gives the same guarantee locally and needs no runner at all.

`wa verify` reads the steps out of `.github/workflows/ci.yml` rather than repeating them,
so the local run and the hosted one cannot drift apart. It reports each step, stops at the
first failure unless given `--keep-going`, and exits non-zero if any step fails or is not
reached. `--list` shows what it would run. Use it when the hosted workflow is unavailable,
or before pushing, to get the same guarantee without waiting on a runner.

The audit checks orphan references in every direction, band and table coverage for gaps
and overlaps, logical consistency, and narrative sanity. The scanner sweeps every text
field for fifteen patterns of supernatural language and flags contradictions such as a
catastrophic wound that barely bleeds or a violent act no culture has a position on.

`wa accuracy` asks a different question from either: does the engine's arithmetic agree
with the engine's own claims? A world where a club inflicts gunshot wounds still audits
clean, because every row points at a row that exists. Accuracy compares each response
against what it said one line earlier, never against a number written into the checker —
that a roll's breakdown sums to the modifier it reports, that the wound belongs to the
structure struck and to the weapon that struck it, that damage lies inside the dice, that
a resolved act is the product of the factors printed beside it, that `elapse` charges what
it says it charged, that the survival penalty is the worst track and not their sum, and
that cover fails on the hit its own degrade rule predicts, that a combatant's hit points
fall by exactly the damage a shot got through their armour, that a shift's stated hours
actually pass and its stated pay actually arrives, and that no household is ever told its
pressure moved when it did not. A failure there means a game master reading the response
would be told something untrue.

---

## The book

`python3 wa book` regenerates the complete encyclopedia in HTML, PDF and EPUB from one
database-backed document: history, materials, engineering, physical constraints, the
register of cities, powers, faction technology, geography, economy, medicine, peoples,
conscience, violence, persons, glossary, character rules, every registry table and record,
and an alphabetical deep-link index. The HTML edition adds responsive tables and live
registry filtering; print styling and structured EPUB chapters preserve readability in
the other formats.

Edit the database, regenerate, and the book is current.

PDF and EPUB exports are intentionally ignored rather than stored in Git. Generate them
locally with `python3 wa book`; the tracked HTML and generator remain reviewable without
placing binary artifacts in pull requests. Repository archive ZIPs are ignored for the
same reason.
