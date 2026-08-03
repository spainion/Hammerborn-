# System Reference

## Open actions and emergent skills

There is no restricted action list. The character may attempt any declared act; physics,
knowledge, capability, risk, and the world's response determine the result. Use `turn`
limits for hard boundaries and resolve serious bodily consequences through the anatomical
commands rather than narration.

Skills are likewise open-ended. An unknown skill returns a non-mutating definition preview.
`turn --learn --commit` explicitly adopts it, chooses or validates one of the live character
attributes, creates rank and experience state, records Forge provenance, and resolves the
originating action. Player-generated expertise therefore enters the full engine immediately
without silently accepting typos.

## Living society and ownership

Property is a persisted claim, not an inventory label. Every registered property states its
place, use, owner type and identity, occupants, value, condition, claim basis, income, and
social complication. Transfers are previewable and require a stated basis—sale, inheritance,
gift, seizure, or judgement—before commitment.

`society --place` assembles households, children and dependants, shops and workers, political
bodies, factions, subgroups, developing named people, and recent autonomous events. Committed
elapsed days change household pressure and political legitimacy and let named people act on
their aspirations and revise their recorded insights. The resulting `world_pulses` are canon
even when the player was absent.

## Resolution

All checks are `d20 + attribute modifier (+ skill rank) vs a difficulty class`.
The modifier is `(score - 10) // 2`.

| Difficulty | DC |
|---|---|
| Trivial | 5 |
| Easy | 8 |
| Standard | 11 |
| Hard | 14 |
| Very hard | 17 |
| Heroic | 20 |

A natural 20 is a critical success within what physics, knowledge and ability permit; it
never overrides a declared hard limit. A natural 1 is a fumble with a complication.
Opposed actions have both sides roll, ties going to the defender. Attempting
more than one action in a beat costs -2 per extra action.

Chases resolve on the difference in vehicle speed class, not raw agility. On foot against
a vehicle is an automatic loss unless the terrain intervenes.

---

## Conscience

There is no global morality score. An act's cost is computed at the moment it happens:

```
resolved = base_weight
         × culture multiplier
         × bloodline multiplier
         × upbringing multiplier
         × formative-history multiplier
         × habituation factor
         × 1.6 if this is the first act of violence
```

Sanity moves by roughly 55% of the resolved weight. Five axes — cruelty, honour, mercy,
loyalty, restraint — move according to the act's category.

Worked example. Killing a stranger has a base weight of 8.

| Character | Resolved | Sanity cost |
|---|---|---|
| Grindsargent convict, conscripted, killed young | +3 | −2 |
| Technocrat heir, Crown-schooled | +5 | −3 |
| Cinderkin gleaner, clan-raised | +8 | −4 |
| Corsair, ship-crewed | +13 | −7 |
| Deep-hold exile | +32 | −18 |
| Rooted preacher, sheltered upbringing | +64 | −35 |

The same act. A convict shrugs; the preacher is destroyed by it.

Some acts invert this. Killing someone who has surrendered costs a corsair three times
what it costs anyone else, because their articles are the whole of their identity.
Killing kin costs a gleaner four times the base. And killing a child stays catastrophic
for everyone — the system has a floor.

**Habituation.** Each repetition reduces the weight, bottoming out around ×0.35. This is
mechanically favourable and narratively ruinous, and the engine states as much when it
applies the reduction.

---

## Sanity bands

| Range | Band | Effect |
|---|---|---|
| 80–100 | Steady | No penalty |
| 60–79 | Disturbed | Hallucinations at scene edges; −1 social |
| 50–59 | Unravelling | Persistent hallucinations; DC 11 will check under stress |
| 30–49 | Insane | Max damage, damage resistance, pain immunity, −4 ranged; DC 14 control check each combat turn |
| 1–29 | Psychotic | GM may seize actions; friend/foe confusion; self-harm risk |
| 0 | Lost | Character retired to the world. Permadeath-equivalent |

The Insane band is deliberately a bargain rather than a penalty: you hit harder, feel
nothing, and cannot aim or reliably choose your own actions. Pain immunity means wounds
are tracked silently — you learn of them by visible blood.

---

## Trauma

Thirteen anatomical locations, each listing the structures at risk. Twenty-one wounds
with mechanism, bleed rate per round, immediate effect, ongoing effect, treatment
difficulty and untreated prognosis.

- A femoral bleed runs 6 HP per round and kills in two to five minutes. A tourniquet at
  DC 12 is the one catastrophic wound a layman can genuinely save.
- A gut shot kills over two to four days by sepsis, and the Ashlands make it worse. This
  is why gut wounds are feared more than chest wounds.
- A spinal hit does not bleed much. It kills by immobility, which in the ash is usually
  fatal within days.

Blood loss accumulates separately from hit points and drives the shock ladder:

Use `python3 wa api treat --commit` to attempt the wound's listed treatment with the
medicine skill. A successful committed attempt marks that active wound as treated and
stops its further bleeding; a failed attempt leaves the wound open.

| Blood loss | State | Effect |
|---|---|---|
| 0–14 | Compensated | No penalty. You feel fine and are not. |
| 15–29 | Early shock | −1 all actions |
| 30–44 | Established | −3 all; DC 12 to stay standing |
| 45–59 | Decompensating | −5 all; consciousness checks each round |
| 60+ | Terminal | Unconscious; death without intervention |

---

## Real time

Combat is measured in seconds, not turns. Representative costs:

| Action | Seconds |
|---|---|
| Shout an order | 0.5 |
| Snap shot (−4) | 1.0 |
| Draw a weapon | 1.0 |
| Melee swing | 1.5 |
| Aimed called shot | 2.5 |
| Reload a revolver by hand | 6.0 |
| Reload a harpoon | 8.0 |
| Apply a tourniquet | 12.0 |
| Bind a wound properly | 25.0 |

Drawing, aiming, reloading and aiming again costs twelve seconds. In that window a man at
conversational distance closes seventeen metres.

---

## Technology

Every faction technology carries a physical principle and a weakness that follows from it.

| Faction | Technology | Principle | Weakness |
|---|---|---|---|
| Technocrats | Aether-lance | Coilgun driven by a cell resonator, ~30 kJ muzzle energy | Twelve shots per cell; 3s thermal recovery; a warped coil is scrap |
| Guilds | Guild-proofed arms | Standardised interchangeable parts | Every stamp is on a register — traceable |
| Sky Pirates | Muffled envelope | Baffled exhaust, blackened lacquer | Costs a third of your speed; fouls in two weeks |
| Undersea | Pressure-weave | Shear-thickening alginate composite | Ruined by ash chemistry in about a month topside |
| Cinderkin | Ash-reading | Systematic trace analysis, oral tradition | Useless on rock, in rain, or aboard a city |
| Rooted | Engine-stopper | Liquid-metal embrittlement of a loaded bearing | Ninety seconds of hands-on access and a steady nerve |

---

## Growth

Every committed, consequential `api turn` trains the skill actually used. Experience is
stored per skill and every attempt counts; difficult checks and failures teach more.
Ranks are uncapped: the next threshold is `10 × (rank + 1)²`, with excess experience
carried forward. Unknown skills are not guessed into canon. The API returns a ready Forge
workflow so an LLM can describe, similarity-check, define, and immediately train a new
skill as play discovers it.

Each turn also returns a provider-neutral `narrative` packet: the resolved first-person
action, immutable mechanical outcome, bodily perception, progression, and house-style
instruction. It can be consumed by any LLM directly and needs no external configuration.

The schema is not fixed. When a player does something nobody anticipated:

```bash
python3 wa grow act "vent_a_deck|Vent a deck to the ash|violence|20|Open a sealed deck with people inside."
python3 wa grow weigh culture skyborn vent_a_deck 2.2 "The hull and its air are sacred."
python3 wa grow weigh culture technocrat_born vent_a_deck 0.6 "A pressure-management decision."
python3 wa grow action "seal_bulkhead|4.0|Crank the wheel and dog it down"
python3 wa grow ruling "Player vented a deck" "Treated as vent_a_deck; kin inherit a blood claim."
```

The conscience engine resolves the new act immediately, with no rebuild. Every addition is
logged to `growth_log` with its rationale, and rulings are recorded as precedents so the
same situation resolves the same way later.
