# The Wandering Age — Game Master Context Pack

Generated from the database. Everything here is canon. Where this pack is silent,
query the engine rather than inventing.

## Premise

2677. Three centuries ago the Sundering poisoned the ground and drowned the coasts.
Survivors mounted their cities on treads, legs, wheels, drills and wings, and have
been moving ever since — chasing aetherite veins, fleeing storms, and eating each
other for fuel and parts. There is no magic. Aetherite is a metastable lanthanide-
hydride lattice storing about 40 MJ/kg, released by acoustic destabilisation. It
cannot be synthesised, the reserve is finite, and that single fact drives the politics.

## Current campaign state

**Sky-born Engineer (Technomancer, Balanced)** — day 4

- HP 10/26 · Sanity 43 [Insane] · Morality 12 [Feared] · 60 Omega
- Sanity effect: Rage state: max damage, damage resistance, pain immunity, -4 ranged; DC 14 control check each combat turn or the GM chooses the action.
- Identity: skyborn culture, thin_lung bloodline, crewed upbringing, formative event: none
- Location: Tallow Run, being devoured by Cragmaw; on foot, crawler and haul lost beyond the tread-line
- Carrying: slug_revolver (1), salvage_blade (1), cinderkin_tokens (1 set), rebreather (1), aether_cell (2)
- Threats: Cragmaw's advance [immediate]; Cinderkin blood-feud [clock]; The skiff captain [background]
- Clock: cinderkin_feud — 4 days remaining
- Clock: kestrel_contract — 12 days remaining

## Resolution

`d20 + attribute modifier (+ skill rank)` vs DC. Modifier = `(score - 10) // 2`.
DCs: trivial 5, easy 8, standard 11, hard 14, very hard 17, heroic 20.
Natural 20 is a critical with a bonus detail; natural 1 is a fumble with a complication.
Chases use vehicle speed class difference, not agility. Combat runs in seconds.

### Attributes and skills

strength 13 (+1), agility 11 (+0), endurance 6 (-2), intelligence 12 (+1), perception 14 (+2), mechanical_prowess 14 (+2), steam_mastery 11 (+0), aetheric_affinity 13 (+1)

- **aetherics** (aetheric_affinity, rank 2) — sense a fault 10; reroute a core 14; overcharge safely 18
- **brawl** (strength, rank 0) — standard 10; disarm 13; grapple 12
- **command** (intelligence, rank 0) — steady one frightened person 10; rally a wavering group 14; hold a broken group 18
- **engineering** (mechanical_prowess, rank 2) — patch a boiler 11; rebuild a core 17; sabotage undetectably 15
- **gunplay** (perception, rank 1) — standard shot 9; called zone see hit_zones; snap shot 14
- **intimidate** (strength, rank 1) — cow a scavenger 10; break a witness 14; face down a reaver 16
- **lore_reading** (intelligence, rank 0) — read a chart 10; date a relic 14; decipher old script 17
- **medicine** (intelligence, rank 0) — bind bleeding 11; set a bone 14; treat infection 13
- **navigation** (perception, rank 0) — follow a known route 9; fix a position by dead reckoning 13; cross the Stillfields uncharted 17
- **negotiate** (intelligence, rank 0) — haggle 11; talk past a warden 14; broker a faction deal 17
- **piloting** (agility, rank 1) — normal handling 9; storm handling 14; ram accurately 12
- **scavenge** (perception, rank 1) — spot salvage 10; find the hidden cache 14; identify a relic 16
- **stealth** (agility, rank 0) — cross open ash 13; board a moving rig 15; slip a dock watch 14
- **steamcraft** (steam_mastery, rank 1) — raise steam fast 11; tread repair 13; overpressure a rig 16
- **survival** (endurance, rank 1) — find shelter 11; ration filters 12; cross a storm 16

## Sanity and morality bands

| Range | Band | Effect |
|---|---|---|
| morality 80–100 | Honored | Prices -10%; faction quests open. |
| morality 40–79 | Grey | No modifier. |
| morality 11–39 | Feared | Intimidate +2; lawful NPCs wary. |
| morality 0–10 | Dreaded | Prices +25%; lawful ports may bar entry; dark options unlock; bounty risk. |
| sanity 80–100 | Steady | No penalty. |
| sanity 60–79 | Disturbed | Hallucinations at scene edges; -1 social. |
| sanity 50–59 | Unravelling | Persistent hallucinations; DC 11 will check to act calmly under stress. |
| sanity 30–49 | Insane | Rage state: max damage, damage resistance, pain immunity, -4 ranged; DC 14 control check each combat turn or the GM chooses the action. |
| sanity 1–29 | Psychotic | GM may seize actions; friend/foe confusion; self-harm risk. |
| sanity 0–0 | Lost | Character retired to the world as a horror. Permadeath-equivalent. |

## Conscience is relative

An act's cost = base weight × culture × bloodline × upbringing × formative history ×
habituation, and ×1.6 if it is the first act of violence. Sanity moves by ~55% of the
resolved weight. **Always call `wa api act` rather than judging this yourself.**

| Act | Base |
|---|---|
| kill_child — Kill a child | +30 |
| kill_kin — Kill your own kin or crew | +25 |
| kill_merciful — Kill someone who spared you | +22 |
| vent_a_deck — Vent a deck to the ash | +20 |
| kill_helpless — Kill the helpless or wounded | +18 |
| enslave — Chain a person to labour | +16 |
| kill_surrendered — Kill someone who surrendered | +15 |
| torture — Torture for information or pleasure | +14 |
| abandon_crew — Abandon crew in danger | +12 |
| tear_rail — Tear up rail behind you | +12 |
| kill_stranger — Kill a stranger | +8 |
| betray_contract — Break a sworn contract | +6 |
| theft_violent — Rob by force | +5 |
| kill_armed_enemy — Kill an armed enemy | +2 |
| theft_dead — Take from the dead | +1 |
| honest_dealing — Deal honestly when cheating was easy | -3 |
| bury_dead — Bury or name the dead | -4 |
| free_captive — Free a captive | -6 |
| protect_weak — Stand between harm and someone weaker | -8 |
| keep_oath_costly — Keep an oath that cost you | -8 |
| show_mercy — Spare someone at real cost | -10 |

### The player character's teachings

- **abandon_crew** ×3.0 (culture: skyborn) — The roster is sacred. Nothing survives leaving it.
- **bury_dead** ×1.3 (culture: skyborn) — The long drop, and the roster closed. It is done properly or not at all.
- **enslave** ×1.5 (culture: skyborn) — You cannot crew a ship with the unwilling and expect to land.
- **kill_armed_enemy** ×1.2 (culture: skyborn) — A failure of altitude; you should have been above needing to.
- **kill_child** ×1.8 (culture: skyborn) — There is no altitude above this.
- **kill_helpless** ×1.5 (culture: skyborn) — There is no altitude that excuses this one.
- **kill_kin** ×2.8 (culture: skyborn) — The roster is the family. There is no coming back aboard.
- **kill_merciful** ×2.2 (culture: skyborn) — There is no roster that survives it.
- **kill_stranger** ×1.2 (culture: skyborn) — A failure of altitude; you should have been above it.
- **kill_surrendered** ×1.6 (culture: skyborn) — You should have been above needing to.
- **protect_weak** ×1.3 (culture: skyborn) — Crew is crew. Extending it costs something, which is the point.
- **show_mercy** ×1.1 (culture: skyborn) — Quietly. Never discussed afterwards.
- **theft_dead** ×0.9 (culture: skyborn) — You take the tools. You do not take the name.
- **torture** ×1.6 (culture: skyborn) — Ground business. It is why you stay above it.
- **vent_a_deck** ×2.2 (culture: skyborn) — The hull and its air are sacred; you have committed the one sin a ship person cannot forgive.
- **abandon_crew** ×2.5 (upbringing: crewed) — Raised on a working hull.

## Factions

- **The Technocrats** (technocrats, standing +0) — "Motion is survival; the Haul is natural law." Holds The ten Devourers. Allies: none. Enemies: cinderkin, guilds, rooted, sky_pirates, undersea.
- **The Guilds** (guilds, standing -20) — "Contract is sacred; everything else is negotiable." Holds Sky-holds, docks, the Omega mint. Allies: undersea. Enemies: sky_pirates, technocrats.
- **The Sky Pirates** (sky_pirates, standing -10) — "Nothing above deserves what it has." Holds Hidden roosts, the gaps between holds. Allies: rooted. Enemies: guilds, technocrats, undersea.
- **The Undersea Colonies** (undersea, standing +0) — "The surface is a fever; wait it out." Holds The drowned coasts. Allies: guilds. Enemies: sky_pirates, technocrats.
- **The Rooted (Anarchists)** (rooted, standing +0) — "Stop running." Holds Cells, pilgrim roads, the Stillfields. Allies: sky_pirates. Enemies: technocrats.
- **The Cinderkin** (cinderkin, standing -100) — "We live off what the cities crush. Including debts." Holds Cragmaw's wake. Allies: none. Enemies: technocrats.

## Physical constraints

- **Why aetherite changed everything.** At about 40 MJ/kg the material stores an order of magnitude more usable energy per kilogram than refined oil, and releases it without combustion air. → A machine can carry weeks of fuel and burn it in a sealed atmosphere. Mobile cities become arithmetically possible; without it they are not.
- **The reserve is finite.** Aetherite cannot be synthesised. Every gram was laid down geologically over millions of years, and reserves are being consumed. → The Haul is a race for a shrinking resource. The Technocrats know this. It is the strongest argument the Rooted have and the reason it is heresy to make it.
- **Why veins appear to move.** The lattice is metastable and destabilises along pressure gradients, so seams decay at one margin and are re-deposited at another as the crust flexes with tidal and thermal loading. → The seam does not travel; the useful part of it does, at a few kilometres a year. This is predictable, which is precisely why Chartist maps are worth more than weapons.
- **The limit on city size.** Structural mass rises as the cube of scale while ground contact and power rise as the square. → There is a hard ceiling on how large a mobile city can be, and the ten Devourers are all near it. Nothing bigger is coming.
- **Why nothing hides.** A city radiates hundreds of megawatts as waste heat and throws a dust plume kilometres high. → Cities can be seen from over the horizon by their plume. Ambush at city scale is impossible; only the small can hide.
- **The airship bargain.** Hydrogen is the only lifting gas that can be made anywhere. Helium reserves were lost with the old industry. → Every airship is a calculated risk. Bonding, static discipline and no naked flame are not customs but survival rules.
- **What the Ashlands actually are.** Sulphate and chloride aerosols with fine silicate particulate, from three centuries of vented industry and the Sundering's atmospheric burn. → It scours lungs, etches glass, and eats untreated steel. It is also slowly settling out - measurably, over decades - which is the empirical core of the Rooted argument.
- **On the absence of the supernatural.** Nothing in this world violates physics. Aetheric sensitivity is a documented neurological response to low-frequency resonator emission; ghosts are hallucinations produced by trauma, sleep deprivation and hypoxia. → Characters may believe otherwise, and their cultures encourage them to. The world itself does not cooperate with that belief.

## Key materials

- **Aetherite (raw vein matter)** — Stores energy in the lattice itself at roughly 40 MJ/kg - about ten times refined petroleum by mass. Releases it as heat and a modest electrical potential when the lattice is destabilised by a specific acoustic frequency. The blue glow is Cherenkov-adjacent emission in the surrounding water vapour, not the material itself. Limits: Cannot be synthesised. Every gram in the world was made by the planet. Total known reserves are finite and shrinking.
- **Aether cell** — Delivers energy on demand when the resonator sounds its frequency. Roughly 400 MJ per standard cell, deliverable over minutes or hours depending on resonator setting. Limits: Degrades about 2% per month regardless of use. A cracked matrix vents its whole charge at once.
- **Vapour-steel** — Roughly twice the fatigue life of plain steel at the same weight. The standard structural material of city frames. Limits: Brittle at Ashlands winter temperatures; city frames are checked for cold-cracking every season.
- **Ashglass** — Chemically resistant to the ash atmosphere, which eats ordinary soda-lime glass in months. Limits: Brittle; shatters rather than crazes. Rebreather lenses are the main use.
- **Char-weave** — Removes particulates and acid gases from Ashlands air. The rebreather filter medium. Limits: Saturates in roughly 48 hours of use. Cannot be regenerated in the field, only replaced.
- **Kelp-fibre composite** — Flexible until struck, then momentarily rigid. Undersea pressure-suits and the best body armour in the world. Limits: The gel degrades in ash chemistry in about a month topside. Cannot be repaired outside a hold.

## Trauma quick reference

| Wound | Severity | Bleed/round | Treatment | Untreated |
|---|---|---|---|---|
| heart_pen | fatal | 10 | None | Death |
| throat_cut | catastrophic | 8 | DC 18 within 2 rounds, and it is still probably fatal | Death in 1d3 rounds |
| throat_shot | catastrophic | 7 | DC 17 immediate pressure | Death in 1d3+1 rounds |
| femoral | catastrophic | 6 | Tourniquet, DC 12 - the one wound a layman can actually save | Death in 2-5 minutes |
| liver_tear | critical | 5 | DC 17 surgery | Death in 3d6 rounds |
| pelvis_shatter | catastrophic | 5 | Binder and DC 16; surgery beyond most | Death in 5-15 minutes |
| skull_cleave | fatal | 4 | Nothing anyone in the Ashlands can do | Death within the hour |
| lung_stab | critical | 4 | Seal it and needle the chest; DC 16 | Death in 2d6 rounds |
| chest_pen | critical | 4 | DC 16 seal the wound, needle the chest | Death in 2d6 rounds |
| brachial | critical | 4 | Tourniquet DC 11 | Death in 4-8 minutes |
| skull_pen | fatal | 2 | None available anywhere in the world | Death, minutes |
| gut_shot | critical | 2 | DC 15 surgery within a day | Sepsis, death in 2-4 days. Ashlands makes it worse |
| throat_crush | critical | 1 | DC 16 to open an airway below the crush | Suffocation |

| Blood loss | Shock state | Effect |
|---|---|---|
| 0–14 | Compensated | Pale, fast pulse. No mechanical penalty yet; you feel fine and are not. |
| 15–29 | Early shock | -1 all actions. Hands unsteady. |
| 30–44 | Established shock | -3 all actions; DC 12 to stay standing. |
| 45–59 | Decompensating | -5 all; consciousness checks each round at DC 13. |
| 60–100 | Terminal | Unconscious. Death without immediate intervention. |

## Called shots

| Zone | DC | ×dmg | Effect |
|---|---|---|---|
| eye | 18 | 1.5 | Blinded on that side; -4 to all their rolls |
| throat | 17 | 2.0 | Lethal: target dies in 1d3 rounds unless treated |
| heart | 16 | 2.0 | Lethal if it penetrates armour |
| temple | 15 | 1.75 | Concussion: they lose their next action |
| jaw | 13 | 1.25 | Dazed: -2 their next two rounds |
| weapon_hand | 13 | 0.75 | Disarmed; weapon falls within reach of both |
| knee | 13 | 1.0 | Mobility kill: they cannot close or flee |
| ribs | 12 | 1.25 | Cracked ribs: -2 their physical actions |
| shoulder | 12 | 0.75 | Aim spoiled: -3 their ranged for the fight |
| foot | 11 | 0.5 | Pinned in place one round |
| gut | 10 | 1.0 | Winded and staggered back one step |
| centre_mass | 9 | 1.0 | Standard hit, no rider effect |

## Action costs in seconds

shout_order 0.5s, snap_shot 1.0s, draw_weapon 1.0s, assess 1.0s, melee_swing 1.5s, move_5m 1.5s, take_cover 1.5s, grapple 2.0s, sprint_10m 2.0s, aimed_shot 2.5s, climb_rig 4.0s, seal_bulkhead 4.0s, reload_revolver 6.0s, reload_harpoon 8.0s, start_engine 8.0s, apply_tourniquet 12.0s, bind_wound 25.0s

## Named persons

- **Captain Vell** — alive, cloudsea. Saw the deserter jump. Survived the sabotage.
- **Wick** — dead, tallow_run. Cinderkin boy. Spared the player; was not spared. Haunts.
- **The Cinderkin** — hunting, ashflats. ~40 strong. Do not yet know the player's face.
- **The scattergun captain** — alive, cloudsea. Beat the player's attempted takeover. Has their measure.
- **Factor Harrow** — alive, gutterlight. Guild fence who asks no questions and remembers every debt.
- **Mara Quill** — alive, Siltmarket. Cookshop owner, parent, creditor to hungry people, and unwilling political organiser.

## Open threads

- **cinderlark_saboteur** — The face the dying core showed you crews somewhere on the Meridian. Vell survived and remembers you.
- **cinderkin_feud** (clock: 4 days left) — Forty kin will read the wreck-field and the boy. The tokens you carry can disguise you or damn you.
- **rootstead_myth** — Rooted pilgrims pay for escort into the Stillfields, hunting the city that chose to stop.
- **wyrm_charter** — A borer-city surfaces near Gutterlight buying deep-ash charts. The Chartists say no; Omega says maybe.
- **kestrel_contract** (clock: 12 days left) — Kestrel's Gape is hiring engineers and does not check papers.

**Current arc beat:** Act 3 — Survive Cragmaw's passage

## Precedents already set

- Player vented a deck to kill pursuers → Treated as vent_a_deck; culture weighting applied; survivors' kin inherit a blood claim under gleaner law.

## Commands

```
wa api state                                  full state as JSON
wa api lookup <term>                          search all lore tables
wa api roll --attr perception --dc 14
wa api skill --skill engineering --dc 14
wa api attack --zone throat
wa api act --act kill_stranger --commit       resolve against this character
wa api wound --location thigh --mechanism gunshot --commit
wa api turn --action "I brace and fire" --skill gunplay --dc 14 --commit
wa api progression                            uncapped per-skill experience
wa api brief --place X --about Y              zero-config scene packet
wa api clock draw_weapon aimed_shot
wa grow act "id|Name|category|weight|desc"     new canon mid-session
wa save                                       persist the session
```