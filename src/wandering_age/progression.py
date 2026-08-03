"""Unbounded, per-action skill progression shared by gameplay entry points."""

from __future__ import annotations

import re
import sqlite3


def xp_threshold(rank: int) -> int:
    """Practice needed for the next rank; deliberately has no level cap."""
    return 10 * (rank + 1) ** 2


def normalized_action(action: str) -> str:
    return re.sub(r"\s+", " ", (action or "action").strip().lower())[:240]


def award_for(outcome: str, dc: int, modifier: int) -> int:
    """Reward stakes and learning, not only victory; bound awards to 1..4."""
    award = 1
    if dc >= 11 + modifier:
        award += 1
    if outcome in ("failure", "fumble"):
        award += 1
    if outcome in ("critical", "fumble"):
        award += 1
    return min(4, award)


def record_skill_use(
    con: sqlite3.Connection,
    *,
    skill: str,
    action: str,
    dc: int,
    die: int,
    total: int,
    outcome: str,
    modifier: int,
    day: int,
) -> dict:
    """Persist one meaningful attempt and apply as many uncapped rank gains as earned."""
    row = con.execute(
        "SELECT rank FROM skill_ranks WHERE skill=?", (skill,)
    ).fetchone()
    if row is None:
        raise ValueError(f"skill {skill!r} has no rank row")
    rank_before = int(row[0])
    con.execute("INSERT OR IGNORE INTO skill_experience(skill) VALUES(?)", (skill,))
    exp = con.execute("SELECT * FROM skill_experience WHERE skill=?", (skill,)).fetchone()
    columns = [d[0] for d in con.execute("SELECT * FROM skill_experience LIMIT 0").description]
    current = dict(zip(columns, exp))
    awarded = award_for(outcome, dc, modifier)
    xp = int(current["xp"]) + awarded
    rank_after = rank_before
    while xp >= xp_threshold(rank_after):
        xp -= xp_threshold(rank_after)
        rank_after += 1
    success = outcome in ("success", "critical")
    con.execute(
        """UPDATE skill_experience SET xp=?,attempts=attempts+1,
           successes=successes+?,failures=failures+?,criticals=criticals+?,fumbles=fumbles+?,
           last_action=?,last_day=? WHERE skill=?""",
        (xp, int(success), int(not success), int(outcome == "critical"),
         int(outcome == "fumble"), normalized_action(action), day, skill),
    )
    if rank_after != rank_before:
        con.execute("UPDATE skill_ranks SET rank=? WHERE skill=?", (rank_after, skill))
    con.execute(
        """INSERT INTO action_history
           (day,action,skill,dc,die,total,outcome,xp_awarded,rank_before,rank_after)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (day, normalized_action(action), skill, dc, die, total, outcome,
         awarded, rank_before, rank_after),
    )
    attempts = int(current["attempts"]) + 1
    return {
        "skill": skill, "xp_awarded": awarded, "xp_toward_next": xp,
        "next_rank_xp": xp_threshold(rank_after), "rank_before": rank_before,
        "rank_after": rank_after, "rank_gained": rank_after - rank_before,
        "attempts": attempts, "unbounded": True,
    }
