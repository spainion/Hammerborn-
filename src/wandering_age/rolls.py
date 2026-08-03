"""Bounded, explainable composition of skills that bear on one action roll."""

from __future__ import annotations

import math
import re
import sqlite3


STOP = {"and", "the", "with", "from", "into", "that", "this", "while", "under",
        "through", "using", "attempt", "try", "skill"}


def _stem(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ing") and len(word) > 5:
        return word[:-3]
    if word.endswith("s") and len(word) > 3:
        return word[:-1]
    return word


def _terms(text: str) -> set[str]:
    return {_stem(word) for word in re.findall(r"[a-z]{3,}", (text or "").lower())
            if word not in STOP}


def related_skill_modifiers(con: sqlite3.Connection, *, primary: str, action: str,
                            requested: str = "", cap: int = 4) -> dict:
    """Return weighted support from trained skills demonstrably relevant to an action.

    Explicit support is still bounded and cannot add the primary skill twice. Automatic
    support requires vocabulary shared by the action and the canonical skill definition.
    Total support is capped so broad prose cannot become a modifier exploit.
    """
    explicit = {item.strip() for item in (requested or "").split(",") if item.strip()}
    known = {row["id"] for row in con.execute("SELECT id FROM skills")}
    unknown = sorted(explicit - known)
    action_terms = _terms(action)
    candidates, rejected = [], []
    for row in con.execute(
        "SELECT s.id,s.description,COALESCE(r.rank,0) rank FROM skills s "
        "LEFT JOIN skill_ranks r ON r.skill=s.id ORDER BY s.id"
    ):
        skill = row["id"]
        if skill == primary:
            if skill in explicit:
                rejected.append({"skill": skill, "reason": "primary skill is already counted at full rank"})
            continue
        if int(row["rank"]) <= 0:
            if skill in explicit:
                rejected.append({"skill": skill, "reason": "rank zero provides no trained support"})
            continue
        shared = sorted(action_terms & _terms(f"{skill} {row['description']}"))
        is_explicit = skill in explicit
        if not is_explicit and not shared:
            continue
        relevance = 1.0 if is_explicit else min(1.0, len(shared) / 2)
        weighted = min(2, max(1, math.ceil(int(row["rank"]) * relevance * 0.5)))
        candidates.append({"source": f"supporting skill: {skill}", "skill": skill,
                           "rank": int(row["rank"]), "weight": relevance,
                           "value": weighted, "shared_terms": shared,
                           "selected_by": "explicit" if is_explicit else "action language"})
    candidates.sort(key=lambda item: (-item["value"], item["skill"]))
    applied, used = [], 0
    for item in candidates:
        remaining = cap - used
        if remaining <= 0:
            break
        item = dict(item)
        item["value"] = min(item["value"], remaining)
        used += item["value"]
        applied.append(item)
    return {"applied": applied, "total": used, "cap": cap, "unknown": unknown,
            "excluded": rejected + [dict(item, reason="total support cap reached")
                                      for item in candidates if item["skill"] not in
                                      {chosen["skill"] for chosen in applied}],
            "rule": ("related skills contribute half-rank weighted by action evidence, "
                     "maximum +2 each and +4 total")}
