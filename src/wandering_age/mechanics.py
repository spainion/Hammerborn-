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
    """Return bounded conscience-axis changes for a resolved act."""
    changes = []
    for axis, scale in AXIS_SCALES.get(category, ()):
        amount = round(abs(resolved_weight) * scale)
        if category in ("mercy", "honour"):
            amount = abs(amount)
        elif axis == "cruelty":
            amount = abs(amount)
        else:
            amount = -abs(amount)
        before = current[axis]
        after = max(0, min(100, before + amount))
        changes.append({"axis": axis, "before": before, "after": after, "delta": amount})
    return changes
