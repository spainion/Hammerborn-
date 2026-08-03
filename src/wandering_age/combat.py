"""Physical impact and limb-trauma mechanics shared by combat entry points."""

from __future__ import annotations

import random
import re


LIMB_REGIONS = {"upper_arm": "arm", "hand": "hand", "thigh": "leg", "knee": "leg",
                "shin": "leg", "foot": "foot"}
SEVERING_TYPES = {"cutting", "cleaving"}


def roll_damage(expression: str, *, strength_modifier: int = 0) -> dict:
    """Roll the first conventional dice term in a weapon's damage expression."""
    match = re.search(r"(\d+)d(\d+)(?:\s*([+-])\s*(\d+))?", expression or "")
    if not match:
        return {"expression": expression, "rolls": [], "raw": 0, "maximum": 0}
    count, sides = int(match.group(1)), int(match.group(2))
    fixed = int(match.group(4) or 0) * (-1 if match.group(3) == "-" else 1)
    if re.search(r"\+\s*STR\b", expression or "", re.IGNORECASE):
        fixed += strength_modifier
    rolls = [random.randint(1, sides) for _ in range(count)]
    return {"expression": expression, "rolls": rolls, "fixed": fixed,
            "raw": max(0, sum(rolls) + fixed), "maximum": count * sides + fixed}


def resolve_trauma(*, damage_type: str, parent: str, raw_damage: int,
                   armour: int, armour_pierce: int, critical: bool) -> dict:
    """Resolve penetration, functional loss, and physically plausible severance.

    Dismemberment is deliberately restricted to limbs struck by high-energy cutting or
    cleaving attacks. Bullets may destroy a hand or foot, but do not produce a neat
    cinematic amputation.
    """
    net_armour = max(0, armour - armour_pierce)
    tissue_damage = max(0, raw_damage - net_armour)
    penetrated = tissue_damage > 0
    limb = LIMB_REGIONS.get(parent)
    status = "surface impact"
    function = "no demonstrated structural loss"
    dismemberment = None
    if not penetrated:
        status = "stopped by armour"
        function = "blunt transfer may bruise or stagger; no penetrating wound"
    elif limb:
        if damage_type in SEVERING_TYPES and (tissue_damage >= 8 or (critical and tissue_damage >= 7)):
            dismemberment = "complete traumatic amputation" if tissue_damage >= 10 else "near-amputation"
            status = dismemberment
            function = f"{limb} immediately unusable; arterial bleeding and shock are the first threats"
        elif damage_type in SEVERING_TYPES and tissue_damage >= 5:
            status = "deep division of muscle and tendon"
            function = f"{limb} loses effective function; severance is incomplete"
        elif damage_type == "ballistic" and tissue_damage >= 8 and parent in {"hand", "foot"}:
            status = "destructive extremity trauma"
            function = f"{limb} is mechanically unusable; later surgical amputation may be required"
        elif damage_type in {"blunt", "ballistic"} and tissue_damage >= 6:
            status = "probable fracture and soft-tissue disruption"
            function = f"weight-bearing or grip with the {limb} is lost"
        else:
            status = "penetrating limb wound"
            function = f"the {limb} is impaired; exact structural loss follows the hit-location record"
    elif penetrated:
        status = "penetrating central trauma"
        function = "function follows the named organs, vessels, airway, or spine struck"
    return {"penetrated": penetrated, "raw_damage": raw_damage, "net_armour": net_armour,
            "tissue_damage": tissue_damage, "status": status, "function": function,
            "dismemberment": dismemberment,
            "rule": "severance requires a limb, a severing damage type, and sufficient post-armour energy"}


def trauma_observation(trauma: dict) -> str:
    """Express only externally observable trauma, without diagnosing from a camera view."""
    if not trauma["penetrated"]:
        return "The edge stops on the armour. I feel the impact return through the grip."
    if trauma["dismemberment"] == "complete traumatic amputation":
        return ("The limb separates at the strike. Blood pulses from the open end; "
                "the body folds before there is time for a cry.")
    if trauma["dismemberment"] == "near-amputation":
        return ("The limb stays attached by a narrow bridge of tissue and does not move with the body. "
                "Blood comes in pulses.")
    if trauma["status"] == "destructive extremity trauma":
        return "The hand or foot loses its shape and will not bear weight or answer movement."
    return ""
