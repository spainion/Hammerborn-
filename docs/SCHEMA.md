# Schema Reference

62 tables. The SQL dump in `db/wandering_age.sql` is the source of truth.

## World and lore
| Table | Purpose |
|---|---|
| `timeline` | 14 dated events from the Long Plenty to the present season |
| `terms` | 38-entry glossary, categorised |
| `lore` | 10 long-form entries on the questions the world turns on |
| `regions` | 7 regions with terrain, hazards, travel rules |
| `routes` | Origin, destination, days, minimum speed class |
| `weather` | d20 table from grit wind to the Scour |
| `physics` | 8 constraints including the finite reserve and the square-cube ceiling |

## Materials and engineering
| Table | Purpose |
|---|---|
| `materials` | 10 materials with composition, properties, production, limits |
| `engineering` | 12 systems with principle, real-world basis, specs, failure modes |
| `manufacturing` | 8 processes with inputs, outputs, facility, throughput |

## Settlements and powers
| Table | Purpose |
|---|---|
| `cities` | 54 registered cities across 11 locomotion families |
| `city_classes` | Class definitions from drift-hamlet to Devourer |
| `factions` | 6 powers with creed, holdings, structure, player standing |
| `faction_rel` | Symmetric ally/enemy graph |
| `faction_tech` | 18 technologies, each with a principle and a weakness |

## Character
| Table | Purpose |
|---|---|
| `identity` | Who this character is: culture, bloodline, upbringing, formative event |
| `cultures` | 9 cultures with killing norms, sacred things, prohibitions |
| `bloodlines` | 7 heritable traits, each with a gift and a burden |
| `upbringings` | 8 upbringings, including how they met their first death |
| `formative_events` | 8 events that reshape how acts land |
| `attributes`, `skills`, `skill_ranks`, `traits`, `progression` | Character capability |
| `properties`, `households`, `businesses` | Ownership, families, dependants, shops, labour and material claims |
| `political_bodies`, `social_groups` | Civic power, factions, subgroups, legitimacy and opposition |
| `npc_development`, `world_pulses` | Independent choices, intellectual change and persisted world motion |

## Conscience
| Table | Purpose |
|---|---|
| `acts` | 20 weighted acts from taking from the dead to killing a child |
| `conscience_weights` | 56 teachings mapping source identity to act multiplier |
| `conscience_axes` | Cruelty, honour, mercy, loyalty, restraint |
| `habituation` | How many times each act has been committed, and the current numbing factor |
| `conscience_log` | Every resolved act with its reasoning |
| `ghosts` | Trauma hallucinations, their intensity and what quiets them |

## Violence and trauma
| Table | Purpose |
|---|---|
| `anatomy` | 13 locations with structures at risk and incapacitation profiles |
| `wounds` | 21 wounds with bleed rate, treatment and untreated prognosis |
| `active_wounds` | Open wounds on the current character |
| `shock_states` | 5-stage blood-loss ladder |
| `hit_zones` | 12 called-shot targets with DC, multiplier and rider effect |
| `conditions`, `active_conditions` | 12 lasting conditions |
| `enemies` | 9 adversary templates with morale and conduct |
| `action_costs` | 17 actions priced in seconds |
| `combat_clock` | Elapsed scene time |

## Economy
| Table | Purpose |
|---|---|
| `prices`, `items`, `vehicles` | Costs in Omega |
| `markets` | Location-specific stock and price modifiers |
| `contracts` | 6 jobs from low risk to lethal |
| `repairs` | What it takes to fix things |
| `rep_tiers` | Sworn through blood-feud |

## Narrative and state
| Table | Purpose |
|---|---|
| `save`, `inventory`, `threats` | Live campaign state |
| `hooks` | Open threads with running clocks |
| `arc_beats` | 11-beat story arc across 4 acts |
| `rumors` | 7 reports flagged true, false or unproven |
| `npcs` | Persons of record |
| `encounters` | Regional d20 tables |
| `log`, `growth_log`, `precedents` | History, runtime canon additions, GM rulings |
| `rules`, `bands`, `triggers`, `dice`, `panel_templates` | System definitions |
