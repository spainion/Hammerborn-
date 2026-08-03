#!/usr/bin/env python3
"""Run long, isolated campaigns concurrently through the real JSON API.

Every worker owns its SQLite campaign file, so parallel writers never share a
connection or database. No gameplay mechanics are reimplemented here: every state
transition is made by ``wa api`` and every completed campaign is audited.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WA = os.path.join(ROOT, "wa")
BASE_DB = os.path.join(ROOT, "db", "wandering_age.db")

ORIGINS = ("sky_engineer", "gut_hand", "corsair_hand", "rooted_preacher",
           "deep_exile", "rail_ganger", "guild_factor", "clan_walker")
ACTIONS = (
    ("I repair the crawler boiler with proper tools", "engineering", "steamcraft"),
    ("I read the gauges and coax pressure through the rig", "steamcraft", "engineering"),
    ("I pick a line through the ash by the broken landmarks", "navigation", "survival"),
    ("I search the wreckage without losing sight of the horizon", "scavenge", "survival"),
    ("I keep the crawler moving across loose ground", "piloting", "navigation"),
    ("I bind the split skin and inspect it for ash", "medicine", "survival"),
    ("I move unheard through the dim machinery deck", "stealth", "engineering"),
    ("I hold the frightened crew together during the storm", "command", "survival"),
)


class CampaignFailure(RuntimeError):
    pass


def api(db: str, *args: str, expect_success: bool = True) -> dict:
    """Execute one real machine command and enforce its JSON/exit-code contract."""
    env = dict(os.environ, WANDERING_AGE_DB=db)
    proc = subprocess.run([sys.executable, WA, "api", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    if proc.stderr:
        raise CampaignFailure(f"stderr from {' '.join(args)}: {proc.stderr[:300]}")
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise CampaignFailure(f"non-JSON output from {' '.join(args)}: {proc.stdout[:300]}") from exc
    correct_exit = proc.returncode == (0 if payload.get("ok") else 1)
    if not correct_exit or (expect_success and not payload.get("ok")):
        raise CampaignFailure(f"API contract failure for {' '.join(args)}: {payload}")
    return payload


def run_campaign(index: int, cycles: int, workspace: str) -> dict:
    """Play one campaign through work, travel, injury, recovery, and succession."""
    db = os.path.join(workspace, f"campaign_{index}.db")
    shutil.copy2(BASE_DB, db)
    origin = ORIGINS[index % len(ORIGINS)]
    api(db, "create", "--origin", origin, "--name", f"Soak {index}", "--commit")
    api(db, "rig", "--acquire", "dust_crawler", "--name", f"Rig {index}",
        "--fuel", str(max(80, cycles * 16)), "--commit")

    calls, successors, wounds, travel_days = 2, 0, 0, 0
    outcomes: dict[str, int] = {}
    for cycle in range(cycles):
        action, skill, support = ACTIONS[(cycle + index) % len(ACTIONS)]
        turn = api(db, "turn", "--action", action, "--skill", skill, "--support", support,
                   "--dc", str(10 + cycle % 7), "--bleed", "--commit")
        calls += 1
        outcome = turn["resolution"]["outcome"]
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        if turn["resolution"]["modifier"] != sum(
                item["value"] for item in turn["resolution"]["modifier_breakdown"]):
            raise CampaignFailure("turn modifier arithmetic drifted")

        if cycle % 5 == 1:
            api(db, "travel", "--region", "ashflats", "--chart", "--commit")
            calls += 1
            travel_days += 1
        if cycle % 7 == 3:
            api(db, "wound", "--location", "shin", "--mechanism", "blunt", "--commit")
            calls += 1
            wounds += 1
            # Treatment may legitimately fail its medicine roll; the API call itself succeeds.
            api(db, "treat", "--note", "clean, align, splint", "--commit")
            calls += 1
        if cycle % 4 == 2:
            api(db, "sleep", "--hours", "8", "--rough", "--commit")
            calls += 1
        if cycle % 9 == 4:
            api(db, "act", "--act", "protect_weak", "--victim", "a stranded traveller",
                "--commit")
            calls += 1

        state = api(db, "state")
        calls += 1
        if int(state["vitals"]["hp"]) <= 0:
            successors += 1
            next_origin = ORIGINS[(index + successors) % len(ORIGINS)]
            api(db, "create", "--origin", next_origin, "--name", f"Soak {index}.{successors}",
                "--successor", "--fate", "died during the soak campaign", "--commit")
            calls += 1

    env = dict(os.environ, WANDERING_AGE_DB=db)
    audit = subprocess.run([sys.executable, WA, "audit"], cwd=ROOT, env=env,
                           capture_output=True, text=True)
    if audit.returncode:
        raise CampaignFailure(f"audit failed for campaign {index}: {audit.stdout[-800:]}")
    con = sqlite3.connect(db)
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    history = con.execute("SELECT COUNT(*) FROM action_history").fetchone()[0]
    roster = con.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
    final_day = int(con.execute("SELECT value FROM save WHERE key='day'").fetchone()[0])
    con.close()
    history_ok = history == cycles if successors == 0 else 0 <= history <= cycles
    if integrity != "ok" or not history_ok:
        raise CampaignFailure(f"campaign {index}: integrity={integrity}, history={history}/{cycles}")
    return {"campaign": index, "origin": origin, "cycles": cycles, "api_calls": calls,
            "travel_days": travel_days, "wounds": wounds, "successors": successors,
            "roster": roster, "final_day": final_day, "outcomes": outcomes,
            "sqlite_integrity": integrity, "audit": "passed"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaigns", type=int, default=4)
    parser.add_argument("--cycles", type=int, default=12)
    parser.add_argument("--keep", help="keep campaign databases in this directory")
    args = parser.parse_args()
    if args.campaigns < 1 or args.cycles < 1:
        parser.error("--campaigns and --cycles must be positive")
    if not os.path.exists(BASE_DB):
        raise SystemExit("build db/wandering_age.db first: python3 db/build.py --from-dump")

    owned = args.keep is None
    workspace = args.keep or tempfile.mkdtemp(prefix="wa_campaign_soak_")
    os.makedirs(workspace, exist_ok=True)
    results, failures = [], []
    try:
        with ThreadPoolExecutor(max_workers=min(args.campaigns, os.cpu_count() or 2)) as pool:
            futures = {pool.submit(run_campaign, i, args.cycles, workspace): i
                       for i in range(args.campaigns)}
            for future in as_completed(futures):
                try:
                    results.append(future.result())
                except Exception as exc:  # report every campaign rather than hiding peers
                    failures.append({"campaign": futures[future], "error": str(exc)})
        report = {"ok": not failures, "parallel_campaigns": args.campaigns,
                  "cycles_each": args.cycles,
                  "total_cycles": sum(item["cycles"] for item in results),
                  "total_api_calls": sum(item["api_calls"] for item in results),
                  "campaigns": sorted(results, key=lambda item: item["campaign"]),
                  "failures": failures}
        print(json.dumps(report, indent=2))
        return int(bool(failures))
    finally:
        if owned:
            shutil.rmtree(workspace, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
