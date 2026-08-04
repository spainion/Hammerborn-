"""Pure shared rule calculations used by every Wandering Age interface."""

from __future__ import annotations

AXIS_SCALES = {
    "violence": (("cruelty", 0.5), ("restraint", -0.6)),
    "cruelty": (("cruelty", 1.0), ("mercy", -0.5)),
    "betrayal": (("honour", -1.0), ("loyalty", -0.8)),
    "theft": (("honour", -0.4),),
    "mercy": (("mercy", 1.0), ("restraint", 0.5), ("cruelty", -0.4)),
    "honour": (("honour", 1.0), ("loyalty", 0.4)),
}


def axis_movements(category: str, resolved_weight: int, current: dict[str, int]) -> list[dict]:
    """Return bounded conscience-axis changes for a resolved act.

    The direction lives in the scale, and only there. An earlier sign override forced
    every axis of a `mercy` or `honour` act upward, which agreed with the scale on
    eleven of the twelve entries and contradicted it on the twelfth: mercy declares
    ("cruelty", -0.4), so sparing someone was making the character crueller.
    """
    changes = []
    for axis, scale in AXIS_SCALES.get(category, ()):
        amount = round(abs(resolved_weight) * scale)
        before = current[axis]
        after = max(0, min(100, before + amount))
        changes.append({"axis": axis, "before": before, "after": after, "delta": amount})
    return changes
