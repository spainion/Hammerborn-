#!/usr/bin/env python3
"""Test suite. Run with: python3 -m pytest tests/ -q   (or: python3 tests/test_world.py)"""
import os
import sys
import subprocess
import json
import shutil
import tempfile
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wandering_age.paths import connect  # noqa: E402


def test_database_present():
    con = connect(readonly=True)
    n = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
    con.close()
    assert n >= 60, f"expected 60+ tables, found {n}"


def test_no_orphan_city_factions():
    con = connect(readonly=True)
    bad = con.execute(
        "SELECT name FROM cities WHERE faction NOT IN (SELECT id FROM factions) AND faction NOT IN ('none','')"
    ).fetchall()
    con.close()
    assert not bad, f"cities with unknown factions: {[r['name'] for r in bad]}"


def test_bands_cover_full_range():
    con = connect(readonly=True)
    for kind in ("sanity", "morality"):
        covered = set()
        for r in con.execute("SELECT lo,hi FROM bands WHERE kind=?", (kind,)):
            rng = set(range(r["lo"], r["hi"] + 1))
            assert not (covered & rng), f"{kind} bands overlap"
            covered |= rng
        assert covered >= set(range(0, 101)), f"{kind} bands leave gaps"
    con.close()


def test_encounter_tables_cover_d20():
    con = connect(readonly=True)
    for (tbl,) in con.execute("SELECT DISTINCT tbl FROM encounters").fetchall():
        covered = set()
        for r in con.execute("SELECT lo,hi FROM encounters WHERE tbl=?", (tbl,)):
            covered |= set(range(r["lo"], r["hi"] + 1))
        assert covered >= set(range(1, 21)), f"{tbl} does not cover 1-20"
    con.close()


def test_every_violent_act_has_a_cultural_teaching():
    con = connect(readonly=True)
    missing = []
    for r in con.execute("SELECT id FROM acts WHERE category='violence'"):
        n = con.execute("SELECT COUNT(*) FROM conscience_weights WHERE act=?", (r["id"],)).fetchone()[0]
        if n == 0:
            missing.append(r["id"])
    con.close()
    assert not missing, f"violent acts with no cultural position: {missing}"


def test_conscience_is_relative():
    """The same act must resolve differently for different identities."""
    def set_culture(cul):
        con = connect()
        con.execute("INSERT OR REPLACE INTO identity VALUES('culture',?)", (cul,))
        con.execute("UPDATE habituation SET count=0")
        con.commit()
        con.close()

    con = connect()
    saved = con.execute("SELECT value FROM identity WHERE key='culture'").fetchone()["value"]
    saved_hab = {r["act"]: r["count"] for r in con.execute("SELECT act,count FROM habituation")}
    con.close()

    results = {}
    for cul in ("rooted", "penal"):
        set_culture(cul)
        out = subprocess.run(
            [sys.executable, os.path.join(ROOT, "src", "wandering_age", "conscience.py"),
             "act", "kill_stranger"],
            capture_output=True, text=True).stdout
        line = [l for l in out.splitlines() if l.startswith("RESOLVED")][0]
        results[cul] = int(line.split()[1])

    set_culture(saved)
    con = connect()   # restore the campaign's real history - the test must not erase it
    for act, cnt in saved_hab.items():
        con.execute("UPDATE habituation SET count=? WHERE act=?", (cnt, act))
    con.commit()
    con.close()
    assert results["rooted"] > results["penal"] * 3, \
        f"conscience is not sufficiently relative: {results}"


def test_no_synthesisable_aether():
    """The world must remain grounded: aetherite cannot be manufactured."""
    con = connect(readonly=True)
    r = con.execute("SELECT limits FROM materials WHERE id='aetherite'").fetchone()
    con.close()
    assert r and "cannot be synthesised" in r["limits"].lower()


def test_physics_declares_no_supernatural():
    con = connect(readonly=True)
    r = con.execute("SELECT statement FROM physics WHERE id='no_supernatural'").fetchone()
    con.close()
    assert r, "the explicit no-supernatural statement is missing"


def test_every_engineering_entry_cites_real_basis():
    con = connect(readonly=True)
    thin = [r["id"] for r in con.execute("SELECT id,real_basis FROM engineering")
            if not r["real_basis"] or len(r["real_basis"]) < 15]
    con.close()
    assert not thin, f"engineering entries lacking a real-world basis: {thin}"


def test_wound_severity_matches_bleed_rate():
    con = connect(readonly=True)
    bad = [r["id"] for r in con.execute("SELECT id,severity,blood_rate FROM wounds")
           if r["severity"] == "catastrophic" and r["blood_rate"] < 4]
    con.close()
    assert not bad, f"catastrophic wounds that barely bleed: {bad}"


def test_audit_passes():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"audit reported errors:\n{r.stdout}"


# ------------------------------------------------------------------ API / compatibility

def _api(*args):
    """Call the JSON API and return the parsed payload."""
    import json
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    r = subprocess.run([sys.executable, "-m", "wandering_age.api", *args],
                       capture_output=True, text=True, env=env, cwd=ROOT)
    return json.loads(r.stdout), r.returncode


def test_api_state_is_valid_json_and_complete():
    d, code = _api("state")
    assert code == 0 and d["ok"]
    for key in ("day", "character", "vitals", "identity", "attributes", "skills",
                "inventory", "threats", "clocks", "faction_standing"):
        assert key in d, f"api state missing '{key}'"
    assert "sanity_band" in d["vitals"] and d["vitals"]["sanity_band"]["name"]


def test_api_errors_are_structured_not_tracebacks():
    d, code = _api("roll", "--attr", "not_a_real_attribute")
    assert code == 1
    assert d["ok"] is False and d["error"] and d["hint"], "errors must carry a usable hint"


def test_api_act_preview_does_not_mutate():
    before, _ = _api("state")
    _api("act", "--act", "kill_stranger")          # no --commit
    after, _ = _api("state")
    assert before["vitals"]["sanity"] == after["vitals"]["sanity"], \
        "preview must not change state"


def test_api_act_reports_every_identity_factor():
    d, _ = _api("act", "--act", "kill_stranger")
    sources = {f["source"] for f in d["factors"]}
    for required in ("culture", "bloodline", "upbringing", "habituation"):
        assert required in sources, f"conscience result omits '{required}'"


def test_api_schema_matches_database():
    d, _ = _api("schema")
    assert d["table_count"] >= 60
    assert "cities" in d["tables"] and d["tables"]["cities"]["rows"] >= 54


def test_context_pack_fits_a_context_window():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    r = subprocess.run([sys.executable, "-m", "wandering_age.context"],
                       capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    pack = os.path.join(ROOT, "docs", "CONTEXT_PACK.md")
    assert os.path.exists(pack)
    size = os.path.getsize(pack)
    assert size < 30000, f"context pack is {size} bytes; too large to sit alongside a conversation"


def test_cli_help_lists_every_route():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "wa")],
                       capture_output=True, text=True, cwd=ROOT)
    for cmd in ("status", "api", "context", "audit", "scan", "book", "save", "grow"):
        assert cmd in r.stdout, f"CLI help does not mention '{cmd}'"


def test_gm_protocol_document_exists():
    p = os.path.join(ROOT, "CLAUDE.md")
    assert os.path.exists(p), "CLAUDE.md (LLM operating instructions) is missing"
    body = open(p, encoding="utf-8").read()
    for topic in ("wa api state", "wa save", "conscience", "permadeath"):
        assert topic in body, f"GM protocol does not cover '{topic}'"


# ------------------------------------------------------------------ forge / self-extension

def _forge(*args):
    import json
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    r = subprocess.run([sys.executable, "-m", "wandering_age.api", "forge", *args],
                       capture_output=True, text=True, env=env, cwd=ROOT)
    return json.loads(r.stdout), r.returncode


def test_forge_describes_every_table():
    d, code = _forge("describe")
    assert code == 0 and d["count"] >= 60
    for t in ("cultures", "acts", "wounds", "cities"):
        assert t in d["tables"], f"forge cannot describe '{t}'"


def test_forge_reports_field_requirements():
    d, _ = _forge("describe", "--table", "cultures")
    names = {f["name"]: f for f in d["fields"]}
    assert names["id"]["required"] and names["id"]["primary_key"]
    assert d["writable"] is True


def test_forge_rejects_unknown_fields():
    d, code = _forge("define", "--table", "cultures",
                     "--data", '{"id":"junk_test","not_a_field":"x"}')
    assert code == 1 and "unknown field" in d["error"]
    assert "valid fields" in d["hint"]


def test_forge_rejects_missing_required_fields():
    d, code = _forge("define", "--table", "cultures", "--data", '{"name":"No Id"}')
    assert code == 1 and "missing required" in d["error"]


def test_forge_refuses_to_write_live_character_state():
    d, code = _forge("define", "--table", "save", "--data", '{"key":"hp","value":"999"}')
    assert code == 1 and "live character state" in d["error"]


def test_forge_detects_near_duplicates():
    d, _ = _forge("similar", "--table", "cultures",
                  "--text", "Sky-born: height is cleanliness, the ground makes animals of people")
    assert d["matches"][0]["similarity"] > 0.4, "duplicate detection is not finding an obvious match"


def test_forge_maintains_derived_rows():
    """A new act must get its habituation row, or the audit breaks."""
    import json
    try:
        d, code = _forge("define", "--table", "acts", "--no-snapshot",
                         "--data", json.dumps({"id": "_probe_act", "name": "Probe",
                                               "category": "violence", "base_weight": 5,
                                               "description": "test fixture"}))
        assert code == 0, d
        assert d.get("integrity") == "clean", f"write broke integrity: {d.get('integrity_errors')}"
        assert any("habituation" in x for x in d.get("derived_rows", [])), \
            "acts must auto-create their habituation row"
    finally:
        # a fixture must never survive its test, pass or fail
        con = connect()
        con.execute("DELETE FROM habituation WHERE act='_probe_act'")
        con.execute("DELETE FROM acts WHERE id='_probe_act'")
        con.execute("DELETE FROM forge_log WHERE row_key='_probe_act'")
        con.commit()
        con.close()


def test_forge_suggests_real_gaps():
    d, _ = _forge("suggest", "--limit", "50")
    assert "gaps" in d and isinstance(d["gaps"], list)
    for g in d["gaps"]:
        for key in ("priority", "kind", "subject", "why", "fix"):
            assert key in g, f"gap entry missing '{key}'"


def test_forge_argument_errors_keep_the_json_contract():
    """A bad flag is an error like any other: JSON on stdout, exit 1, nothing on stderr."""
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    for args in (["define", "--table", "cities", "--data", "{}", "--bogus"],
                 ["not_a_forge_command"]):
        r = subprocess.run([sys.executable, "-m", "wandering_age.api", "forge", *args],
                           capture_output=True, text=True, env=env, cwd=ROOT)
        assert r.returncode == 1, f"forge {args} exited {r.returncode}, not 1"
        assert not r.stderr, f"forge {args} wrote bare usage text to stderr: {r.stderr!r}"
        d = json.loads(r.stdout)
        assert d["ok"] is False and d["error"] and d["hint"]


def test_forge_logs_provenance():
    d, _ = _forge("history", "--limit", "5")
    assert "changes" in d
    if d["changes"]:
        for c in d["changes"]:
            for key in ("day", "op", "table_name", "row_key"):
                assert key in c


def test_invented_act_resolves_relatively():
    """An act created at runtime must go through the full conscience pipeline."""
    import json
    con = connect()
    have = con.execute("SELECT COUNT(*) FROM acts WHERE id='tear_rail'").fetchone()[0]
    con.close()
    if not have:
        return  # fixture not present in a freshly built world
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src") + os.pathsep + env.get("PYTHONPATH", "")
    r = subprocess.run([sys.executable, "-m", "wandering_age.api", "act", "--act", "tear_rail"],
                       capture_output=True, text=True, env=env, cwd=ROOT)
    d = json.loads(r.stdout)
    assert d["ok"] and d["resolved_weight"] != d["base_weight"] or d["factors"], \
        "a runtime-defined act is not being weighed against identity"


# ------------------------------------------------------------------ modifiers, weapons, anatomy

def test_modifier_library_is_populated_and_guided():
    d, _ = _api("modifiers")
    assert d["count"] >= 40, f"only {d['count']} modifiers; the library is too thin to adjudicate with"
    for cat, mods in d["categories"].items():
        for m in mods:
            assert m["guidance"], f"modifier {m['id']} has no guidance on when it applies"
            assert isinstance(m["value"], int)


def test_resolve_itemises_every_modifier():
    # an ad hoc ruling is counted whether or not the call commits, which is the point of
    # `promote` and the reason this one has to be made on a copy
    db, api, tmp = _isolated("itemised")
    try:
        _resolve_itemises_every_modifier(api)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _resolve_itemises_every_modifier(_api):
    d, _ = _api("resolve", "--skill", "engineering", "--dc", "14",
                "--mods", "improvised_tools,no_light", "--adhoc", "-2:test")
    assert d["ok"]
    sources = [p["source"] for p in d["breakdown"]]
    assert any("improvised_tools" in s for s in sources)
    assert any("no_light" in s for s in sources)
    assert any("adhoc" in s for s in sources)
    assert d["modifier_total"] == sum(p["value"] for p in d["breakdown"])


def test_resolve_flags_unknown_modifiers():
    d, _ = _api("resolve", "--skill", "stealth", "--mods", "not_a_real_modifier")
    assert "unknown_modifiers" in d and d["unknown_modifiers"] == ["not_a_real_modifier"]


def test_automatic_penalties_are_applied_without_being_asked():
    """Sanity band and bleeding must reach the roll whether or not the GM remembers."""
    con = connect()
    san = int(con.execute("SELECT value FROM save WHERE key='sanity'").fetchone()[0])
    con.close()
    d, _ = _api("resolve", "--skill", "gunplay")
    band_names = [p["source"] for p in d["breakdown"]]
    if 30 <= san <= 49:
        assert any("Insane" in s for s in band_names), "Insane band penalty was not applied"


def test_weapons_have_real_timing():
    d, _ = _api("weapons")
    assert d["count"] >= 8
    for w in d["weapons"]:
        assert w["cycle_seconds"] > 0, f"{w['id']} has no cycle time"
        assert w["effective_m"] >= 1 and w["max_m"] >= w["effective_m"]
        if w["class"] in ("sidearm", "long", "heavy") and w["reload_seconds"] == 0:
            assert "cell" in str(w["capacity"]), f"{w['id']} reloads instantly and is not cell-fed"


def test_hit_distribution_tables_are_complete():
    con = connect(readonly=True)
    aims = [r[0] for r in con.execute("SELECT DISTINCT aim FROM hit_distribution").fetchall()]
    for aim in aims:
        covered = set()
        for lo, hi in con.execute("SELECT lo,hi FROM hit_distribution WHERE aim=?", (aim,)).fetchall():
            covered |= set(range(lo, hi + 1))
        gaps = sorted(set(range(1, 101)) - covered)
        assert not gaps, f"aim table '{aim}' has gaps at {gaps[:6]}"
    con.close()


def test_sub_locations_reference_real_anatomy_and_wounds():
    con = connect(readonly=True)
    orphan_parent = con.execute(
        "SELECT id FROM sub_locations WHERE parent NOT IN (SELECT location FROM anatomy)").fetchall()
    assert not orphan_parent, f"sub-locations with no parent region: {[r[0] for r in orphan_parent]}"
    bad_hint = []
    for r in con.execute("SELECT id,wound_hint FROM sub_locations").fetchall():
        first = str(r[1]).split(" / ")[0].strip()
        if not con.execute("SELECT 1 FROM wounds WHERE id=?", (first,)).fetchone():
            bad_hint.append(r[0])
    con.close()
    assert not bad_hint, f"sub-locations pointing at undefined wounds: {bad_hint}"


def test_shot_resolves_to_a_specific_structure():
    # a natural 1 always fumbles, so retry rather than assert a guaranteed hit
    for _ in range(12):
        d, _ = _api("shoot", "--weapon", "slug_rifle", "--distance", "40",
                    "--aim", "centre_mass", "--dc", "1")
        if d["outcome"] in ("hit", "critical"):
            break
    else:
        raise AssertionError("twelve shots at DC 1 all fumbled; the resolver is broken")
    assert d["ok"]
    hl = d["hit_location"]
    assert hl["structures"] and hl["effect"], "hit location carries no anatomical detail"
    assert "wound" in d, "a hit produced no wound"
    assert d["timing"]["cycle_seconds"] > 0


def test_out_of_range_is_refused():
    d, _ = _api("shoot", "--weapon", "scattergun", "--distance", "500")
    assert d["outcome"] == "out_of_range"


def test_called_shot_costs_accuracy():
    """A called shot at a small structure must be harder than an uncalled one."""
    called, _ = _api("shoot", "--weapon", "slug_revolver", "--distance", "6", "--zone", "carotid")
    sizes = [p["value"] for p in called["breakdown"] if "called shot" in p["source"]]
    assert sizes and sizes[0] < 0, "called shots carry no size penalty"


# ------------------------------------------------------------------ adaptive adjudication

def test_situation_infers_modifiers_from_plain_language():
    d, _ = _api("situation",
                "Firing from the crawler at dusk at a man running behind waist-high crates, ash haze everywhere")
    got = {m["modifier"] for m in d["inferred_modifiers"]}
    for expected in ("from_vehicle", "target_running", "cover_partial", "light_dim", "ash_haze"):
        assert expected in got, f"scene description did not yield '{expected}' (got {sorted(got)})"


def test_inference_respects_negation():
    """'no proper tools' must not match the positive modifier."""
    d, _ = _api("situation", "working with no proper tools", "--skill", "engineering")
    got = {m["modifier"] for m in d["inferred_modifiers"]}
    assert "proper_tools" not in got, "negation was ignored"
    assert "improvised_tools" in got


def test_exclusive_categories_do_not_double_apply():
    d, _ = _api("situation", "he was behind waist-high crates, mostly behind a wall, barely exposed")
    covers = [m for m in d["inferred_modifiers"] if m["category"] == "cover"]
    assert len(covers) == 1, f"multiple cover modifiers applied at once: {covers}"


def test_environment_modifiers_stack():
    d, _ = _api("situation", "at dusk in heavy ash haze")
    env = [m for m in d["inferred_modifiers"] if m["category"] == "environment"]
    assert len(env) >= 2, "light and haze should both apply; they are independent"


def test_situation_declares_when_the_skill_was_only_assumed():
    """A social scene read as gunplay carries ranged penalties; say so, do not hide it."""
    social, _ = _api("situation", "Vell will not meet my eye and the whole hold is listening")
    assert social.get("skill_assumed") is True, "an assumed skill was not declared as one"
    assert social.get("assumption") and social["skill"] == "gunplay"
    stated, _ = _api("situation", "the same room, but I am talking", "--skill", "negotiate")
    assert stated.get("skill_assumed") is False and "assumption" not in stated


def test_situation_suggests_a_command_that_reproduces_its_own_reading():
    """apply_with must not truncate the description it was given: the command it prints
    has to yield the same modifier total as the reading that printed it."""
    scene = ("I am working on the choke valve with no proper tools while the deck pitches "
             "and I must navigate the boiler pipework by memory in the dark")
    reading, _ = _api("situation", scene, "--skill", "engineering")
    assert scene in reading["apply_with"], "the suggested command truncated the scene"
    args = __import__("shlex").split(reading["apply_with"])[2:]   # drop 'wa api'
    faithful, code = _api(*args)
    assert code == 0 and faithful["modifier_total"] == sum(p["value"] for p in faithful["breakdown"])
    truncated, _ = _api("resolve", "--skill", "engineering", "--situation", scene[:60],
                        "--mods", ",".join(m["modifier"] for m in reading["inferred_modifiers"]))
    assert faithful["modifier_total"] != truncated["modifier_total"], \
        "this scene no longer distinguishes a full description from a clipped one"


def test_named_modifiers_must_suit_the_kind_of_check():
    """applies_to is a claim about meaning: a ranged cover bonus is not a social modifier."""
    d, code = _api("resolve", "--skill", "negotiate", "--mods", "cover_heavy")
    assert code == 0
    assert not any("cover_heavy" in p["source"] for p in d["breakdown"]), \
        "a ranged cover modifier was applied to a social check"
    assert [m["id"] for m in d["mismatched_modifiers"]] == ["cover_heavy"]
    assert d["mismatched_modifiers"][0]["applies_to"] == "ranged"
    ok, _ = _api("resolve", "--skill", "negotiate", "--mods", "target_unaware")
    assert "mismatched_modifiers" not in ok, "'any' modifiers must still apply"


def test_identity_effects_reach_the_roll():
    """A trait must actually modify a check, not merely be described."""
    d, _ = _api("resolve", "--skill", "aetherics", "--dc", "14")
    sources = [e["source"] for e in d["identity_effects"]]
    assert any("technomancer" in s for s in sources), \
        f"the character's trait did not reach an aetherics roll: {sources}"
    assert d["modifier_total"] == sum(p["value"] for p in d["breakdown"])


def test_contextual_effects_are_dormant_until_context_applies():
    without, _ = _api("resolve", "--skill", "aetherics")
    with_ctx, _ = _api("resolve", "--skill", "aetherics", "--context", "exertion_round_3")
    dormant = [x["needs_context"] for x in without.get("identity_dormant", [])]
    assert "exertion_round_3" in dormant, "frail lungs should be dormant when not exerting"
    live = [e["source"] for e in with_ctx["identity_effects"]]
    assert any("exertion_round_3" in s for s in live), "declaring the context did not activate the effect"


def test_every_cue_maps_to_a_real_modifier():
    con = connect(readonly=True)
    bad = con.execute("SELECT DISTINCT modifier FROM modifier_cues "
                      "WHERE modifier NOT IN (SELECT id FROM modifiers)").fetchall()
    con.close()
    assert not bad, f"cues pointing at undefined modifiers: {[b[0] for b in bad]}"


def test_every_effect_targets_something_real():
    con = connect(readonly=True)
    skills = {r[0] for r in con.execute("SELECT id FROM skills")}
    attributes = {r[0] for r in con.execute("SELECT attr FROM attributes")}
    allowed = skills | attributes | {"any", "ranged", "melee", "skill"}
    bad = [r[0] for r in con.execute("SELECT source_id,applies_to FROM effects").fetchall()
           if r[1] not in allowed]
    ctx_bad = con.execute("SELECT source_id FROM effects WHERE context IS NOT NULL "
                          "AND context NOT IN (SELECT key FROM context_rules)").fetchall()
    con.close()
    assert not bad, f"effects targeting unknown skills: {bad}"
    assert not ctx_bad, f"effects with undefined contexts: {[c[0] for c in ctx_bad]}"


def test_adhoc_rulings_are_recorded_for_promotion():
    # a committed check now trains the skill, so this runs on a scratch copy rather than
    # advancing the live character every time the suite is run
    _db, api, tmp = _isolated("promotion")
    phrase = "test ruling for promotion coverage"
    try:
        for _ in range(2):
            api("resolve", "--skill", "stealth", "--adhoc", f"-2:{phrase}", "--commit")
        d, _ = api("promote", "--threshold", "2")
        found = [c for c in d["candidates"] if phrase in c["phrase"]]
        assert found and found[0]["uses"] >= 2, "repeated ad hoc rulings are not being counted"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_shoot_accepts_a_described_scene():
    d, _ = _api("shoot", "--weapon", "slug_revolver", "--distance", "8",
                "--situation", "I brace against the rail and take careful aim")
    inferred = {m["modifier"] for m in d["inferred_from_situation"]}
    assert "braced" in inferred and "aimed_5s" in inferred


def test_turn_takes_the_scene_into_account_like_resolve():
    """The turn loop's own command must not force a choice between honest modifiers
    and the progression only it used to award."""
    db, api, tmp = _isolated("scene")
    try:
        d, code = api("turn", "--action", "I cut the valve free", "--skill", "engineering",
                      "--dc", "14", "--situation", "working in the dark with no proper tools",
                      "--mods", "rushed", "--adhoc", "-2:holding the hatch one-handed")
        assert code == 0 and d["ok"], d
        sources = [p["source"] for p in d["resolution"]["modifier_breakdown"]]
        assert any("rushed" in s for s in sources), f"--mods never reached the roll: {sources}"
        assert any("adhoc" in s for s in sources), f"--adhoc never reached the roll: {sources}"
        inferred = {m["modifier"] for m in d["resolution"]["inferred_from_action"]}
        assert {"improvised_tools", "no_light"} <= inferred, inferred
        assert d["resolution"]["modifier"] == sum(p["value"] for p in
                                                  d["resolution"]["modifier_breakdown"])
        bad, _ = api("turn", "--action", "I talk him down", "--skill", "negotiate",
                     "--mods", "not_a_real_modifier")
        assert bad["unknown_modifiers"] == ["not_a_real_modifier"], \
            "a mistyped modifier must be reported, not silently dropped"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_every_resolution_route_trains_the_skill_it_exercises():
    """`resolve --commit` used to award nothing, so honest modifiers cost the character
    every scrap of advancement."""
    db, api, tmp = _isolated("training")
    try:
        con = __import__("sqlite3").connect(db)
        before = con.execute("SELECT COUNT(*) FROM action_history").fetchone()[0]
        con.close()
        preview, _ = api("resolve", "--skill", "negotiate", "--dc", "11")
        assert preview["progression"]["committed"] is False
        for _ in range(3):
            d, code = api("resolve", "--skill", "negotiate", "--dc", "11",
                          "--action", "I talk the quartermaster down", "--commit")
            assert code == 0 and d["progression"]["committed"], d.get("progression")
        shot, code = api("shoot", "--weapon", "slug_revolver", "--distance", "6", "--commit")
        assert code == 0 and shot["progression"]["committed"], shot.get("progression")
        con = __import__("sqlite3").connect(db)
        row = con.execute("SELECT attempts,xp FROM skill_experience WHERE skill='negotiate'").fetchone()
        rank = con.execute("SELECT rank FROM skill_ranks WHERE skill='negotiate'").fetchone()[0]
        gun = con.execute("SELECT attempts FROM skill_experience WHERE skill='gunplay'").fetchone()[0]
        after = con.execute("SELECT COUNT(*) FROM action_history").fetchone()[0]
        con.close()
        # experience is spent on the rank it buys, so three attempts that happen to total
        # exactly the threshold leave a residual of zero and a rank of one. Asserting on
        # the residual alone failed on that draw and called working advancement a bug.
        assert row[0] == 3, f"committed resolves left negotiate at {row}"
        assert row[1] > 0 or rank > 0, f"three committed resolves bought nothing: {row}, rank {rank}"
        assert gun >= 1, "a committed shot did not train gunplay"
        assert after == before + 4, "committed resolutions are missing from action_history"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_adhoc_rulings_accumulate_from_every_command_that_takes_them():
    """A ruling is a fact about the table, not the world: previewing one still teaches
    the system, and `shoot` must stop discarding them."""
    db, api, tmp = _isolated("rulings")
    phrase = "braced against a hot boiler casing"
    try:
        api("resolve", "--skill", "engineering", "--adhoc", f"-2:{phrase}")
        api("shoot", "--weapon", "slug_revolver", "--distance", "6",
            "--adhoc", f"-2:{phrase}")
        api("turn", "--action", "I work the coupling", "--skill", "engineering",
            "--adhoc", f"-2:{phrase}")
        d, _ = api("promote", "--threshold", "3")
        found = [c for c in d["candidates"] if phrase in c["phrase"]]
        assert found and found[0]["uses"] >= 3, \
            f"rulings from resolve, shoot and turn did not accumulate: {d['candidates']}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_critical_hit_is_not_an_ordinary_hit():
    """A natural 20 reached the wound tables looking exactly like any other hit."""
    con = connect(readonly=True)
    throat_mult = con.execute("SELECT dmg_mult FROM hit_zones WHERE zone='throat'").fetchone()[0]
    con.close()
    crit = ordinary = None
    for _ in range(400):
        d, _ = _api("shoot", "--weapon", "slug_revolver", "--distance", "6", "--zone", "carotid")
        if d["outcome"] == "critical" and not crit:
            crit = d
        elif d["outcome"] == "hit" and not ordinary:
            ordinary = d
        if crit and ordinary:
            break
    assert crit, "no natural 20 in 400 shots; the resolver is broken"
    assert ordinary and "critical_effect" not in ordinary, "an ordinary hit claims a critical"
    effect = crit["critical_effect"]
    assert effect["zone"] == "throat" and effect["damage_multiplier"] == throat_mult, effect
    assert effect["maximum_damage"] >= effect["rolled_damage"]
    assert effect["damage_applied"] == max(effect["rolled_damage"],
                                           round(effect["maximum_damage"] * throat_mult))
    assert effect["damage_applied"] > effect["rolled_damage"] or effect["rolled_damage_kept"]
    assert crit["damage_roll"]["raw"] == effect["damage_applied"], \
        "the critical never reached the trauma resolver"
    assert effect["zone_effect"] and effect["rule"], "a critical with nothing to narrate"


def test_a_critical_check_states_what_it_gives():
    for _ in range(400):
        d, _ = _api("resolve", "--skill", "negotiate", "--dc", "11")
        if d["outcome"] == "critical":
            effect = d["critical_effect"]
            assert "20" in effect["rule"], effect
            assert effect["counts_as"] and effect["damage"] is None
            return
    raise AssertionError("no natural 20 in 400 checks; the resolver is broken")


# ------------------------------------------------------------------ narrative and voice

def test_brief_respects_its_token_budget():
    small, _ = _api("brief", "--npc", "vell", "--budget", "700")
    large, _ = _api("brief", "--npc", "vell", "--budget", "3000")
    assert small["budget"]["used_tokens"] <= large["budget"]["used_tokens"]
    assert small["budget"]["dropped_for_budget"], "a tight budget dropped nothing"
    assert not large["budget"]["dropped_for_budget"], "a generous budget dropped something"


def test_brief_never_drops_what_a_scene_cannot_do_without():
    d, _ = _api("brief", "--npc", "vell", "--budget", "200")
    for essential in ("player", "established_facts", "speaker", "open_threads"):
        assert essential in d, f"budget trimming removed '{essential}', which is priority one"
    dropped = {x["section"] for x in d["budget"]["dropped_for_budget"]}
    assert not (dropped & {"player", "established_facts", "speaker"})


def test_brief_carries_voice_not_just_facts():
    d, _ = _api("brief", "--npc", "vell")
    v = d["speaker"]["voice"]
    for key in ("register", "cadence", "idiom", "never_says", "tell"):
        assert v.get(key), f"speaker voice is missing '{key}'"
    assert d["speaker"]["withholds"], "a speaker with nothing withheld has no scene in them"


def test_every_npc_voice_resolves_to_a_real_voice_and_npc():
    con = connect(readonly=True)
    bad_voice = con.execute("SELECT npc FROM npc_voice WHERE base_voice NOT IN (SELECT id FROM voices)").fetchall()
    bad_npc = con.execute("SELECT npc FROM npc_voice WHERE npc NOT IN (SELECT id FROM npcs)").fetchall()
    con.close()
    assert not bad_voice, f"npc voices pointing at undefined registers: {[b[0] for b in bad_voice]}"
    assert not bad_npc, f"voice profiles for npcs that do not exist: {[b[0] for b in bad_npc]}"


def test_every_culture_has_a_voice():
    con = connect(readonly=True)
    missing = con.execute(
        "SELECT id FROM cultures WHERE id NOT IN (SELECT scope_id FROM voices WHERE scope='culture')"
    ).fetchall()
    con.close()
    assert not missing, f"cultures that cannot speak: {[m[0] for m in missing]}"


def test_typography_covers_the_hard_cases():
    d, _ = _api("style")
    ids = {c["id"] for c in d["conventions"]}
    for needed in ("speech", "interior", "hallucination", "choices", "dice", "radio_speech"):
        assert needed in ids, f"no typographic convention for '{needed}'"
    for c in d["conventions"]:
        assert c["example"], f"convention '{c['id']}' has no example"
        assert c["latitude"], f"convention '{c['id']}' states no latitude, which makes it a cage"


def test_hallucination_typography_is_distinct_from_speech():
    d, _ = _api("style")
    conv = {c["id"]: c["convention"] for c in d["conventions"]}
    assert "italic" in conv["hallucination"].lower()
    assert "quotation" in conv["speech"].lower()


def test_recorded_facts_surface_in_later_briefs():
    subject = "_test_subject"
    fact = "A fixture fact written by the test suite."
    _api("fact", "--scope", "npc", "--subject", subject, "--fact", fact)
    d, _ = _api("brief", "--npc", subject, "--budget", "3000")
    facts = [f["fact"] for f in d["established_facts"]]
    assert fact in facts, "a recorded fact did not reach the next brief"
    con = connect()
    con.execute("DELETE FROM canon_facts WHERE subject=?", (subject,))
    con.commit()
    con.close()


def test_threads_carry_a_next_beat():
    d, _ = _api("threads")
    open_threads = [t for t in d["threads"] if t["status"] == "open"]
    assert open_threads, "no open narrative threads"
    for t in open_threads:
        assert t["next_beat"], f"thread '{t['id']}' has no next beat, so it cannot be picked up"
        assert t["summary"]


def test_lexicon_entries_state_usage_not_just_meaning():
    con = connect(readonly=True)
    thin = con.execute("SELECT term FROM lexicon WHERE usage IS NULL OR length(usage)<10").fetchall()
    con.close()
    assert not thin, f"idiom without usage guidance: {[t[0] for t in thin]}"


def test_migrations_reproduce_a_valid_world():
    """Runtime fixes must be backported. A world built from migrations must pass the audit."""
    import tempfile, shutil
    tmp = tempfile.mkdtemp(prefix="wa_migtest_")
    try:
        db = os.path.join(tmp, "fresh.db")
        env = dict(os.environ, WANDERING_AGE_DB=db,
                   PYTHONPATH=os.path.join(ROOT, "src"))
        b = subprocess.run([sys.executable, os.path.join(ROOT, "db", "build.py")],
                           capture_output=True, text=True, cwd=ROOT, env=env)
        assert b.returncode == 0, f"migration chain failed: {b.stderr[-200:]}"
        a = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit.py")],
                           capture_output=True, text=True, cwd=ROOT, env=env)
        assert a.returncode == 0, (
            "a world built from migrations fails the audit, which means a runtime fix "
            f"was never backported:\n{a.stdout[-400:]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_campaign_and_fresh_build_have_the_same_tables():
    import tempfile, shutil, sqlite3 as sq
    tmp = tempfile.mkdtemp(prefix="wa_schema_")
    try:
        db = os.path.join(tmp, "fresh.db")
        env = dict(os.environ, WANDERING_AGE_DB=db, PYTHONPATH=os.path.join(ROOT, "src"))
        subprocess.run([sys.executable, os.path.join(ROOT, "db", "build.py")],
                       capture_output=True, cwd=ROOT, env=env)
        fresh = sq.connect(db)
        fresh_tables = {r[0] for r in fresh.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        fresh.close()
        con = connect(readonly=True)
        live_tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        con.close()
        # runtime-created tables are expected to be absent from a fresh build; log tables too
        runtime_ok = {"rites", "forge_log", "forge_snapshots"}
        missing = live_tables - fresh_tables - runtime_ok
        assert not missing, f"tables in the campaign that no migration creates: {sorted(missing)}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ domain completeness

def test_no_serious_domain_gaps():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gaps.py")],
                       capture_output=True, text=True, cwd=ROOT,
                       env=dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src")))
    last = r.stdout.strip().splitlines()[-1]
    assert "0 serious" in last, f"serious gameplay gaps remain: {last}"


def test_survival_clocks_impose_real_penalties():
    d, _ = _api("vitals")
    for need in ("fatigue", "thirst", "hunger"):
        assert need in d and d[need].get("name"), f"{need} has no level"
    assert "worst_single_penalty" in d


def test_time_passing_advances_needs():
    # This used to commit six hours onto the shipped campaign and then restore four save
    # keys by hand, which missed `day_hours`, the calendar and every condition elapse can
    # progress. A test that plays must play on a copy.
    db, api, tmp = _isolated("elapsing")
    try:
        before, _ = api("vitals")
        api("elapse", "--hours", "6", "--commit")
        after, _ = api("vitals")
        assert after["thirst"]["hours"] > before["thirst"]["hours"]
        assert after["fatigue"]["hours_awake"] > before["fatigue"]["hours_awake"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_sleep_quality_reflects_circumstance():
    safe, _ = _api("sleep", "--hours", "8")
    rough, _ = _api("sleep", "--hours", "8", "--rough")
    assert rough["quality"] < safe["quality"], "sleeping rough is not worse than sleeping safe"
    assert rough["notes"], "poor sleep gives no reason"


def test_outnumbering_is_modelled():
    one_v_one, _ = _api("group", "--enemies", "1")
    four_v_one, _ = _api("group", "--enemies", "4")
    assert four_v_one["defence_modifier"] < one_v_one["defence_modifier"]
    with_allies, _ = _api("group", "--enemies", "4", "--allies", "2")
    assert with_allies["defence_modifier"] > four_v_one["defence_modifier"]


def test_flight_has_altitude_and_maneuvers():
    d, _ = _api("flight")
    assert len(d["altitude_bands"]) >= 5
    assert len(d["maneuvers"]) >= 6
    for m in d["maneuvers"]:
        assert m["dc"] and m["seconds"] and m["effect"]


def test_falling_is_lethal_at_height():
    low, _ = _api("flight", "--fall", "4")
    high, _ = _api("flight", "--fall", "60")
    assert "d6" in low["damage"] or low["damage"] == "none"
    assert high["damage"] == "death", "the long drop must be final"


def test_vehicle_systems_can_be_damaged_specifically():
    d, _ = _api("flight")
    systems = {v["system"] for v in d["vehicle_damage"]}
    assert len(systems) >= 5, "an airship has no separately damageable systems"


def test_healing_defined_for_every_wound_severity():
    con = connect(readonly=True)
    severities = {r[0] for r in con.execute("SELECT DISTINCT severity FROM wounds")}
    healing = {r[0] for r in con.execute("SELECT severity FROM healing")}
    con.close()
    missing = severities - healing
    assert not missing, f"wound severities with no healing timeline: {missing}"


def test_conditions_progress_to_defined_states():
    con = connect(readonly=True)
    targets = {r[0] for r in con.execute("SELECT becomes FROM condition_progression")}
    known = {r[0] for r in con.execute("SELECT id FROM conditions")} | {"healed"}
    con.close()
    missing = targets - known
    assert not missing, f"conditions progress into undefined states: {missing}"


def test_condition_stacking_is_specified():
    con = connect(readonly=True)
    n = con.execute("SELECT COUNT(*) FROM condition_rules").fetchone()[0]
    floor = con.execute("SELECT rule FROM condition_rules WHERE id='floor'").fetchone()
    con.close()
    assert n >= 4 and floor, "no rules for how conditions combine"


def test_cities_are_in_motion():
    d, _ = _api("city")
    assert d["cities_in_motion"], "no city has a course or a speed"
    for c in d["cities_in_motion"]:
        assert c["course"] and c["speed_kph"] is not None


def test_a_devourer_has_districts_the_player_can_be_in():
    d, _ = _api("city", "Cragmaw")
    assert len(d["districts"]) >= 4, "Cragmaw has an anatomy but no places to stand"
    tiers = {x["tier"] for x in d["districts"]}
    assert {"jaw", "gut", "crown"} <= tiers
    assert d["services"], "no services defined for this city class"


def test_clans_have_strength_and_memory():
    d, _ = _api("party")
    assert d["clans"], "no clan state"
    ck = [c for c in d["clans"] if c["clan"] == "cinderkin"]
    assert ck and ck[0]["strength"] > 0 and "knows_face" in ck[0]


def test_armour_covers_locations_that_exist():
    con = connect(readonly=True)
    n = con.execute("SELECT COUNT(*) FROM armour").fetchone()[0]
    thin = con.execute("SELECT id FROM armour WHERE covers IS NULL OR length(covers)<4").fetchall()
    con.close()
    assert n >= 5 and not thin


def test_medical_items_exist_for_every_treatment_verb():
    con = connect(readonly=True)
    items = " ".join(r[0] for r in con.execute("SELECT id FROM items"))
    con.close()
    for needed in ("tourniquet", "bandages", "antiseptic", "splint"):
        assert needed in items, f"treatments reference {needed} but no such item exists"


# ------------------------------------------------------------------ violence texture

def test_every_weapon_damage_type_has_texture():
    con = connect(readonly=True)
    types = {r[0] for r in con.execute("SELECT DISTINCT damage_type FROM weapons")}
    covered = {r[0] for r in con.execute("SELECT DISTINCT damage_type FROM violence_texture")}
    con.close()
    missing = types - covered
    assert not missing, f"weapons whose damage cannot be narrated: {missing}"


def test_texture_matches_the_limb_that_was_hit():
    arm, _ = _api("texture", "--type", "ballistic", "--region", "upper_arm")
    leg, _ = _api("texture", "--type", "ballistic", "--region", "thigh")
    assert arm["texture"]["the_moment"] != leg["texture"]["the_moment"], \
        "an arm hit and a leg hit produce identical prose"
    assert "arm" in arm["texture"]["the_moment"].lower()


def test_a_hit_returns_material_for_narrating_it():
    for _ in range(10):
        d, _ = _api("shoot", "--weapon", "slug_revolver", "--distance", "6",
                    "--aim", "centre_mass", "--dc", "1")
        if d.get("outcome") in ("hit", "critical"):
            break
    assert d.get("texture"), "a hit came back with no sensory material"
    for key in ("the_moment", "their_body", "your_body", "seconds_after"):
        assert d["texture"].get(key), f"texture missing '{key}'"


def test_stress_responses_cover_before_during_and_after():
    con = connect(readonly=True)
    phases = {r[0] for r in con.execute("SELECT DISTINCT phase FROM stress_responses")}
    con.close()
    assert {"during", "after", "later"} <= phases, f"stress phases incomplete: {phases}"


def test_stress_responses_carry_both_prose_and_mechanics():
    con = connect(readonly=True)
    thin = con.execute("SELECT id FROM stress_responses WHERE first_person IS NULL "
                       "OR mechanical IS NULL OR length(first_person)<20").fetchall()
    con.close()
    assert not thin, f"stress entries missing prose or mechanics: {[t[0] for t in thin]}"


def test_pov_craft_states_what_not_to_do():
    d, _ = _api("pov")
    assert len(d["craft"]) >= 8
    for c in d["craft"]:
        assert c["not_this"], f"craft principle '{c['id']}' says what to do but not what to avoid"
        assert c["example"]


def test_killing_beats_are_ordered_and_complete():
    d, _ = _api("pov")
    beats = d["beats"]
    assert [b["beat"] for b in beats] == list(range(1, len(beats) + 1))
    names = " ".join(b["name"].lower() for b in beats)
    for needed in ("act", "body", "pause", "cost"):
        assert needed in names, f"the killing sequence has no beat for '{needed}'"


def test_violent_brief_carries_craft():
    d, _ = _api("brief", "--npc", "vell", "--about", "an ambush", "--budget", "3000")
    assert "violence_craft" in d, "a violent scene brief carries no craft guidance"
    assert d["violence_craft"]["beats"] and d["violence_craft"]["stress"]


# ------------------------------------------------------------------ types and world

def test_taxonomy_declares_every_domain_in_use():
    d, _ = _api("types")
    for domain in ("settlement", "locomotion", "item", "damage", "hazard", "faction", "work"):
        assert domain in d["domains"], f"no taxonomy for '{domain}'"
    assert d["count"] >= 45


def test_every_taxonomy_type_defines_itself():
    con = connect(readonly=True)
    thin = con.execute("SELECT domain,type_id FROM taxonomy "
                       "WHERE definition IS NULL OR length(definition)<15").fetchall()
    con.close()
    assert not thin, f"types with no definition: {thin}"


def test_fauna_are_adaptations_not_monsters():
    d, _ = _api("fauna")
    assert d["count"] >= 8
    for f_ in d["fauna"]:
        assert f_["adaptation"] and len(f_["adaptation"]) > 20, \
            f"{f_['id']} has no stated adaptation, which makes it a monster"
        assert f_["danger"], f"{f_['id']} has no danger rating"


def test_trade_goods_have_price_and_legality():
    d, _ = _api("trade")
    assert len(d["goods"]) >= 10
    for g in d["goods"]:
        assert g["base_omega"] and g["legality"], f"{g['id']} is not tradeable as described"
    for r in d["routes"]:
        assert r["margin"] and r["risk"]


def test_salvage_tables_cover_d100():
    con = connect(readonly=True)
    sources = {r[0] for r in con.execute("SELECT DISTINCT source FROM salvage_tables")}
    for src in sources:
        cov = set()
        for lo, hi in con.execute("SELECT lo,hi FROM salvage_tables WHERE source=?", (src,)).fetchall():
            cov |= set(range(lo, hi + 1))
        gaps = sorted(set(range(1, 101)) - cov)
        assert not gaps, f"salvage table '{src}' misses {gaps[:5]}"
    con.close()


def test_work_gives_something_to_do_between_crises():
    d, _ = _api("work")
    assert d["count"] >= 8
    for job in d["work"]:
        assert job["pay"] and job["risk"] and job["duration"]
    assert len(d["crafting"]) >= 6


def test_no_supernatural_fauna():
    con = connect(readonly=True)
    rows_ = con.execute("SELECT id, adaptation, behaviour FROM fauna").fetchall()
    con.close()
    banned = ("magic", "spirit", "undead", "curse", "psychic", "supernatural")
    for r in rows_:
        blob = f"{r[1]} {r[2]}".lower()
        for b in banned:
            assert b not in blob, f"fauna '{r[0]}' describes something supernatural"


def test_invariants_hold():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "invariants.py"),
                        "--runs", "25"],
                       capture_output=True, text=True, cwd=ROOT,
                       env=dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src")))
    assert r.returncode == 0, f"invariant violations:\n{r.stdout[-600:]}"


# ------------------------------------------------------------------ succession and population

def test_a_new_character_can_be_made():
    d, _ = _api("create", "--origin", "gut_hand", "--name", "Test Hand")
    assert d["ok"] and d["attributes"] and d["hp_max"] > 0
    for at in ("strength", "agility", "endurance", "intelligence", "perception"):
        assert 3 <= d["attributes"][at] <= 18, f"{at} out of range: {d['attributes'][at]}"
    assert d["skills"], "an origin gave no starting skills"
    assert d["hook"], "an origin with no hook gives a player nothing to start from"


def test_every_origin_is_playable():
    d, _ = _api("origins")
    assert len(d["origins"]) >= 8
    for o in d["origins"]:
        assert o["starting_skills"] and o["starting_kit"] and o["hook"]
        c, _ = _api("create", "--origin", o["id"])
        assert c["ok"], f"origin '{o['id']}' cannot be rolled"


def test_creation_preview_does_not_replace_the_character():
    before, _ = _api("state")
    _api("create", "--origin", "corsair_hand", "--name", "Not Committed")
    after, _ = _api("state")
    assert before["character"] == after["character"], "an uncommitted creation replaced the character"


def test_inheritance_is_specified_for_everything_that_could_carry():
    d, _ = _api("origins")
    kinds = {i["id"] for i in d["inheritance"]}
    for needed in ("faction_rep", "blood_feud", "discoveries", "canon_facts",
                   "threads", "possessions", "ghosts"):
        assert needed in kinds, f"succession does not say what happens to '{needed}'"


def test_generated_people_have_a_want_and_a_secret():
    for _ in range(6):
        d, _ = _api("person")
        assert d["ok"] and d["name"]
        assert d["wants"], "a generated person wants nothing"
        assert d["withholds"], "a generated person has no secret, so no scene"
        assert d["tell"]


def test_person_refuses_an_unknown_culture_with_the_right_exit_code():
    """'wa api city' names the faction, so 'technocrats' is what a GM will type."""
    d, code = _api("person", "--culture", "technocrats")
    assert code == 1, "a refusal that exits 0 lies to every caller that checks the code"
    assert d["ok"] is False
    assert "technocrat_born" in d["hint"] and "did you mean" in d["hint"]


def test_name_pools_cover_every_culture_with_a_voice():
    con = connect(readonly=True)
    voiced = {r[0] for r in con.execute("SELECT scope_id FROM voices WHERE scope='culture'")}
    named = {r[0] for r in con.execute("SELECT DISTINCT culture FROM name_pools")}
    con.close()
    missing = voiced - named
    assert not missing, f"cultures that can speak but have no names: {missing}"


def test_death_propagates_without_being_asked():
    d, _ = _api("ripple", "--event", "named character dies", "--subject", "wick")
    assert d["rules"], "a named death triggers no propagation rule"
    assert d["relationships_touched"], "the dead have no relationships to notify"


def test_every_propagation_rule_states_a_delay_and_an_effect():
    con = connect(readonly=True)
    thin = con.execute("SELECT id FROM propagation_rules "
                       "WHERE effect IS NULL OR delay IS NULL OR length(effect)<15").fetchall()
    con.close()
    assert not thin, f"propagation rules with no effect or delay: {[t[0] for t in thin]}"


def test_relationships_point_at_known_entities():
    con = connect(readonly=True)
    known = {r[0] for r in con.execute("SELECT id FROM npcs")} | \
            {r[0] for r in con.execute("SELECT id FROM factions")} | \
            {r[0] for r in con.execute("SELECT id FROM hooks")}
    bad = [f"{r[0]}->{r[1]}" for r in con.execute("SELECT a,b FROM relationships")
           if r[0] not in known or r[1] not in known]
    con.close()
    assert not bad, f"relationships pointing at nothing: {bad}"


def test_no_test_fixtures_survive_in_the_campaign():
    """A fixture that outlives its test corrupts the world quietly."""
    con = connect(readonly=True)
    leaked = []
    for table, col in (("acts", "id"), ("cities", "name"), ("cultures", "id"),
                       ("npcs", "id"), ("items", "id"), ("modifiers", "id")):
        for r in con.execute(f"SELECT {col} FROM {table} WHERE {col} LIKE '\\_%' ESCAPE '\\' "
                             f"OR lower({col}) LIKE '%test%' OR lower({col}) LIKE '%probe%'"):
            leaked.append(f"{table}.{r[0]}")
    con.close()
    assert not leaked, f"test fixtures left in the campaign: {leaked}"


def test_dangerous_scenario_state_is_coherent_and_errors_are_json():
    """Violence changes conscience and shock; treatment stops an actual wound."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "scenario.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def api(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return proc, json.loads(proc.stdout)

        proc, bad = api("turn", "--action", "rewind", "--advance-days", "-2")
        assert proc.returncode == 1 and bad["ok"] is False and not proc.stderr
        proc, bad = api("sleep", "--hours", "nan", "--commit")
        assert proc.returncode == 1 and bad["ok"] is False and "NaN" not in proc.stdout

        _, before = api("state")
        _, act = api("act", "--act", "kill_stranger", "--commit")
        _, after = api("state")
        assert act["axis_movements"] and after["conscience_axes"] != before["conscience_axes"]

        _, wound = api("wound", "--location", "throat", "--mechanism", "blade", "--commit")
        _, bleeding = api("turn", "--action", "blood runs", "--bleed")
        assert bleeding["world"]["bleeding"]["blood_loss"] > wound["blood_loss"]
        assert bleeding["world"]["bleeding"]["shock"]

        con = __import__("sqlite3").connect(db)
        con.execute("UPDATE attributes SET score=40 WHERE attr='intelligence'")
        con.commit(); con.close()
        treated = None
        for _ in range(30):
            _, treated = api("treat", "--commit", "--note", "pressure and ligature")
            if treated.get("committed"):
                break
        assert treated and treated["committed"], "a skilled medic could not stabilise the wound"
        _, stable = api("turn", "--action", "wait", "--bleed")
        assert "bleeding" not in stable["world"], "treated wound continued bleeding"


def test_turn_awards_uncapped_skill_experience_and_returns_llm_packet():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "progression.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def api(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return proc, json.loads(proc.stdout)

        con = __import__("sqlite3").connect(db)
        before = con.execute("SELECT COUNT(*) FROM action_history").fetchone()[0]
        con.close()
        _, preview = api("turn", "--action", "I drive the blade under his guard",
                         "--skill", "brawl", "--dc", "14")
        assert preview["progression"]["committed"] is False
        assert preview["narrative"]["perspective"] == "first_person"
        assert preview["narrative"]["first_person"].startswith("I ")
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT COUNT(*) FROM action_history").fetchone()[0] == before
        con.close()

        _, committed = api("turn", "--action", "I drive the blade under his guard",
                           "--skill", "brawl", "--dc", "14", "--commit")
        assert committed["progression"]["committed"]
        assert committed["progression"]["xp_awarded"] >= 1
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT COUNT(*) FROM action_history").fetchone()[0] == before + 1
        con.execute("UPDATE skill_ranks SET rank=7 WHERE skill='brawl'")
        con.execute("UPDATE skill_experience SET xp=? WHERE skill='brawl'", (639,))
        con.commit(); con.close()
        _, uncapped = api("turn", "--action", "I keep my feet and strike again",
                         "--skill", "brawl", "--dc", "14", "--commit")
        assert uncapped["progression"]["rank_after"] >= 8, "skill ranks stopped at a global cap"
        _, report = api("progression", "--limit", "2")
        assert report["unbounded"] and report["recent_actions"]


def test_unknown_turn_skill_returns_adaptive_forge_workflow():
    d, code = _api("turn", "--action", "I sight along the deck gun",
                   "--skill", "deck_gunnery", "--attribute", "perception")
    assert code == 1 and d["adaptive_expansion"]["ready_data"]["attr"] == "perception"
    assert len(d["adaptive_expansion"]["workflow"]) == 3


def test_map_route_travel_consumes_real_vehicle_fuel_and_supplies():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "travel.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def api(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return proc.returncode, json.loads(proc.stdout)

        code, world_map = api("map", "--place", "ashflats")
        assert code == 0 and world_map["map_model"] == "moving-world route graph"
        assert any(r["dest"] == "gutterlight" for r in world_map["routes"])
        con = __import__("sqlite3").connect(db)
        con.execute("INSERT OR REPLACE INTO inventory VALUES('rations_day','3','test load')")
        con.execute("INSERT OR REPLACE INTO inventory VALUES('water_skin','3','test load')")
        con.execute("INSERT OR REPLACE INTO inventory VALUES('rebreather_filter','3','test load')")
        con.commit(); con.close()
        api("rig", "--acquire", "dust_crawler", "--fuel", "40", "--commit")
        code, journey = api("travel", "--region", "ashflats", "--origin", "ashflats",
                            "--destination", "gutterlight", "--chart", "--commit")
        assert code == 0 and journey["route"]["days"] == 3
        vehicle = next(step for step in journey["steps"] if step["step"] == "vehicle")
        assert vehicle["fuel_after"] < vehicle["fuel_before"]
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT fuel FROM vehicle_state WHERE id='current'").fetchone()[0] == vehicle["fuel_after"]
        assert float(con.execute("SELECT qty FROM inventory WHERE item='rations_day'").fetchone()[0]) == 2
        con.close()

        api("rig", "--acquire", "dust_crawler", "--fuel", "1", "--commit")
        before_day = journey["day_after"]
        code, refused = api("travel", "--region", "ashflats", "--commit")
        assert code == 1 and refused["error"] == "journey cannot begin"
        con = __import__("sqlite3").connect(db)
        assert float(con.execute("SELECT fuel FROM vehicle_state WHERE id='current'").fetchone()[0]) == 1
        assert int(con.execute("SELECT value FROM save WHERE key='day'").fetchone()[0]) == before_day
        con.close()


def test_shoot_returns_first_person_fact_packet_for_hit_or_miss():
    for _ in range(40):
        result, code = _api("shoot", "--weapon", "slug_revolver", "--distance", "2")
        assert code == 0
        packet = result["first_person"]
        assert packet["perspective"] == "first_person" and packet["tense"] == "present"
        if result["outcome"] in ("hit", "critical"):
            assert result["hit_location"]["structures"]
            assert "immutable" in packet["constraints"]
            break
    else:
        raise AssertionError("forty close-range shots produced no hit")


def test_dismemberment_requires_anatomy_energy_and_severing_mechanism():
    from wandering_age.combat import resolve_trauma, roll_damage, trauma_observation

    strength_damage = roll_damage("1d6+STR", strength_modifier=3)
    assert strength_damage["fixed"] == 3 and strength_damage["raw"] >= 4

    severed = resolve_trauma(damage_type="cleaving", parent="upper_arm", raw_damage=12,
                             armour=1, armour_pierce=1, critical=False)
    assert severed["dismemberment"] == "complete traumatic amputation"
    assert severed["tissue_damage"] == 12 and "arterial bleeding" in severed["function"]
    assert "limb separates" in trauma_observation(severed)

    shot = resolve_trauma(damage_type="ballistic", parent="hand", raw_damage=12,
                          armour=0, armour_pierce=1, critical=True)
    assert shot["dismemberment"] is None
    assert shot["status"] == "destructive extremity trauma"

    armoured = resolve_trauma(damage_type="cleaving", parent="upper_arm", raw_damage=5,
                              armour=8, armour_pierce=0, critical=False)
    assert not armoured["penetrated"] and armoured["dismemberment"] is None
    assert "stops on the armour" in trauma_observation(armoured)


def test_resolved_hit_reports_damage_function_treatment_and_aftermath():
    for _ in range(60):
        result, code = _api("shoot", "--weapon", "boarding_axe", "--zone", "brachial_sub")
        assert code == 0
        if result["outcome"] in ("hit", "critical"):
            assert result["damage_roll"]["rolls"]
            assert result["trauma"]["rule"].startswith("severance requires")
            assert "functional_effect" in result["medical_reality"]
            assert result["aftermath"]["seconds"] and result["aftermath"]["minutes"]
            assert "immutable" in result["first_person"]["constraints"]
            break
    else:
        raise AssertionError("sixty boarding-axe attacks produced no resolved hit")


def test_action_roll_stacks_weighted_related_skills_and_scene_modifiers():
    result, code = _api(
        "turn", "--action", "I repair the crawler boiler with proper tools in dim light",
        "--skill", "engineering", "--support", "aetherics", "--dc", "14")
    assert code == 0
    resolution = result["resolution"]
    support = resolution["supporting_skills"]
    assert {item["skill"] for item in support["applied"]} == {"aetherics", "steamcraft"}
    assert support["total"] <= support["cap"] == 4
    inferred = {item["modifier"] for item in resolution["inferred_from_action"]}
    assert {"proper_tools", "light_dim"} <= inferred
    assert sum(item["value"] for item in resolution["modifier_breakdown"]) == resolution["modifier"]


def test_modifier_stack_deduplicates_ids_and_respects_exclusive_categories():
    result, code = _api(
        "resolve", "--skill", "gunplay", "--mods", "aimed_2s,aimed_2s,cover_partial",
        "--situation", "I fire from behind heavy cover", "--dc", "12")
    assert code == 0
    sources = [part["source"] for part in result["breakdown"]]
    assert sources.count("aimed_2s") == 1
    assert sources.count("cover_partial") == 1
    assert not any(source.startswith("cover_heavy") for source in sources)


def test_unknown_supporting_skill_is_refused_not_silently_ignored():
    result, code = _api("resolve", "--skill", "engineering", "--support", "enginering")
    assert code == 1 and result["error"] == "unknown supporting skill(s)"

    result, code = _api("resolve", "--skill", "engineering", "--support", "engineering,brawl")
    assert code == 0 and not result["supporting_skills"]["applied"]
    reasons = {item["skill"]: item["reason"] for item in result["supporting_skills"]["excluded"]}
    assert "already counted" in reasons["engineering"] and "rank zero" in reasons["brawl"]


def test_parallel_campaign_soak_uses_isolated_real_databases():
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "campaign_soak.py"),
         "--campaigns", "2", "--cycles", "2"],
        cwd=ROOT, capture_output=True, text=True)
    report = json.loads(proc.stdout)
    assert proc.returncode == 0 and report["ok"]
    assert report["parallel_campaigns"] == 2 and report["total_cycles"] == 4
    assert all(item["sqlite_integrity"] == "ok" and item["audit"] == "passed"
               for item in report["campaigns"])


def test_declared_python_floor_and_package_versions_stay_aligned():
    """Packaging, runtime diagnostics, and the exported version are one contract."""
    import tomllib
    import wandering_age

    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as project_file:
        project = tomllib.load(project_file)
    assert tuple(project["project"]["requires-python"].strip(">=").split(".")) == ("3", "11")
    assert project["project"]["version"] == wandering_age.__version__


def test_impossible_action_is_attempted_but_luck_cannot_break_physics():
    result, code = _api(
        "turn", "--action", "I jump from the ground onto the cloud-city unaided",
        "--skill", "brawl", "--dc", "5", "--limit", "physics", "--risk", "lethal",
        "--consequence", "bodily")
    assert code == 0
    resolution = result["resolution"]
    assert resolution["outcome"] == "impossible"
    assessment = resolution["attempt_assessment"]
    assert assessment["declared_action_allowed"] is True
    assert assessment["declared_result_possible"] is False
    assert assessment["consequence"]["severity"] == "potentially_fatal"
    assert "wound" in assessment["consequence"]["required_followup"]


def test_untrained_knowledge_cannot_be_created_by_a_lucky_roll():
    result, code = _api(
        "turn", "--action", "I derive the sealed Guild resonator process from memory",
        "--skill", "brawl", "--dc", "5", "--limit", "knowledge", "--risk", "severe",
        "--consequence", "social")
    assert code == 0
    assessment = result["resolution"]["attempt_assessment"]
    assert assessment["final_outcome"] in {"failure", "fumble"}
    assert "lacks the trained knowledge" in assessment["reason"]
    assert assessment["consequence"]["action_still_attempted"] is True
    assert assessment["consequence"]["domain"] == "social"
    assert "required_followup" not in assessment["consequence"]


def test_unknown_skill_can_be_learned_and_used_atomically():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "learning.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "wa"), "api", "turn",
             "--action", "I translate semaphore clicks through a hull plate",
             "--skill", "hull_sign", "--learn", "--commit", "--dc", "11"],
            cwd=ROOT, env=env, capture_output=True, text=True)
        result = json.loads(proc.stdout)
        assert proc.returncode == 0 and result["resolution"]["skill"] == "hull_sign"
        canonical = {"strength", "agility", "endurance", "intelligence", "perception",
                     "mechanical_prowess", "steam_mastery", "aetheric_affinity"}
        assert result["learned_skill"]["skill"]["attr"] in canonical
        con = __import__("sqlite3").connect(db)
        counts = con.execute("""SELECT
          (SELECT COUNT(*) FROM skills WHERE id='hull_sign'),
          (SELECT COUNT(*) FROM skill_ranks WHERE skill='hull_sign'),
          (SELECT COUNT(*) FROM skill_experience WHERE skill='hull_sign'),
          (SELECT COUNT(*) FROM forge_log WHERE row_key='hull_sign'),
          (SELECT COUNT(*) FROM action_history WHERE skill='hull_sign')""").fetchone()
        con.close()
        assert counts == (1, 1, 1, 1, 1)


def test_encyclopedia_indexes_every_registry_table():
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "book", "--html"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0
    with open(os.path.join(ROOT, "book", "wandering_age_encyclopedia.html"),
              encoding="utf-8") as book_file:
        book = book_file.read()
    con = __import__("sqlite3").connect(os.path.join(ROOT, "db", "wandering_age.db"))
    tables = [row[0] for row in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    con.close()
    assert all(f'id="table-{table}"' in book for table in tables)
    assert "Complete Registry" in book and "Alphabetical Index" in book
    assert "registry-search" in book and "@media print" in book


def test_living_society_covers_ownership_families_politics_and_new_city_types():
    con = __import__("sqlite3").connect(os.path.join(ROOT, "db", "wandering_age.db"))
    assert con.execute("SELECT COUNT(*) FROM properties").fetchone()[0] >= 4
    assert con.execute("SELECT SUM(children) FROM households").fetchone()[0] >= 10
    assert con.execute("SELECT COUNT(*) FROM businesses").fetchone()[0] >= 4
    assert con.execute("SELECT COUNT(*) FROM political_bodies").fetchone()[0] >= 4
    assert con.execute("SELECT COUNT(*) FROM social_groups").fetchone()[0] >= 4
    families = {row[0] for row in con.execute(
        "SELECT type_id FROM taxonomy WHERE domain='locomotion'")}
    assert {"caravan", "raft", "cable"} <= families
    assert con.execute("SELECT COUNT(*) FROM cities WHERE family IN ('caravan','raft','cable')").fetchone()[0] == 3
    con.close()


def test_time_accumulates_across_short_elapses():
    """A session paced in six-hour blocks must still reach tomorrow."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "calendar.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout)

        start = call("state")["day"]
        for _ in range(8):  # 8 x 6h = 48h = exactly two days
            call("elapse", "--hours", "6", "--commit")
        assert call("state")["day"] == start + 2, "short elapses never advanced the calendar"

        # and a single long elapse still behaves
        far = call("elapse", "--hours", "48", "--commit")
        assert far["calendar"]["days_advanced"] == 2, far["calendar"]


def test_scene_cues_match_whole_words_only():
    """A bare substring made "priced" read as ice underfoot on a negotiation."""
    for text in ("we agree a price and she signs the invoice",
                 "I lie about the numbers",
                 "I cross the ashflats",
                 "she gritted her teeth and signed"):
        inferred, code = _api("situation", "--skill", "negotiate", text)
        assert code == 0
        assert inferred["inferred_modifiers"] == [], (text, inferred["inferred_modifiers"])

    # the documented example must still infer exactly what CLAUDE.md says it does
    scene, code = _api("situation", "Firing from the crawler at dusk at a man running "
                                    "behind waist-high crates, ash haze everywhere")
    assert code == 0
    assert {m["modifier"] for m in scene["inferred_modifiers"]} == {
        "from_vehicle", "target_running", "cover_partial", "ash_haze", "light_dim"}


def test_a_character_who_is_dying_is_told_so_before_it_happens():
    """Bleeding, sepsis and thirst all cost hit points now. Silence about that is a trap."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "drain.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout)

        # the shipped campaign opens with an untreated bleed; a GM must not have to
        # discover that by losing the character on the first elapse
        opening = call("state")
        assert opening["dead"] is False
        warning = opening.get("losing_hit_points")
        assert warning, "an opening state that kills in under two days said nothing"
        assert warning["hours_until_zero"] > 0
        assert warning["hours_until_zero"] <= 24 * 3, warning
        # every source names the command that stops it
        for source in warning["sources"]:
            assert source["stop_it_with"].startswith("wa api "), source
        assert any("treat" in s["stop_it_with"] for s in warning["sources"]), warning

        # vitals says the same thing
        assert call("vitals")["losing_hit_points"]["hp_per_hour"] > 0

        # and doing what it says clears it
        for _ in range(8):
            call("treat", "--condition", "bleeding", "--commit")
            if not call("state").get("losing_hit_points"):
                break
        assert not call("state").get("losing_hit_points"), "binding the wound left the warning up"

        # a character with nothing wrong is not warned
        assert "losing_hit_points" not in call("state")


def test_the_first_time_counts_for_every_act_that_costs_something():
    """"Nothing prepares anyone for the first one" was keyed to violence alone."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "first.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def act(act_id):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", "act",
                                   "--act", act_id, "--victim", "someone"],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            payload = json.loads(proc.stdout)
            factors = {f["source"] for f in payload["factors"]}
            prior = next(f["id"] for f in payload["factors"] if f["source"] == "habituation")
            return payload, "first_time" in factors, prior

        # a first torture, enslavement or betrayal is a first time as surely as a first killing
        for act_id in ("torture", "enslave", "betray_contract", "theft_violent"):
            payload, first, prior = act(act_id)
            assert prior == "0 prior", (act_id, prior)
            assert first, f"{act_id} ({payload['category']}) carried no first-time weight"

        # acts that restore rather than cost do not get it
        for act_id in ("bury_dead", "keep_oath_costly"):
            payload, first, _ = act(act_id)
            assert payload["base_weight"] < 0 and not first, act_id

        # and it is genuinely the *first* time only
        con = __import__("sqlite3").connect(db)
        con.execute("UPDATE habituation SET count=3 WHERE act='torture'")
        con.commit()
        con.close()
        _, first, prior = act("torture")
        assert prior == "3 prior" and not first, "a repeat still counted as the first"


def test_mercy_never_makes_a_character_crueller():
    """The direction lives in the scale; an act of mercy must move cruelty downward."""
    from wandering_age.mechanics import AXIS_SCALES, axis_movements
    current = {axis: 50 for scales in AXIS_SCALES.values() for axis, _ in scales}
    for category, scales in AXIS_SCALES.items():
        moved = {m["axis"]: m["delta"] for m in axis_movements(category, 10, current)}
        for axis, scale in scales:
            if scale < 0:
                assert moved[axis] < 0, f"{category}/{axis} should fall, moved {moved[axis]}"
            elif scale > 0:
                assert moved[axis] > 0, f"{category}/{axis} should rise, moved {moved[axis]}"

    result, code = _api("act", "--act", "show_mercy", "--victim", "a beaten scavenger")
    assert code == 0
    cruelty = next(m for m in result["axis_movements"] if m["axis"] == "cruelty")
    assert cruelty["delta"] < 0, f"sparing someone raised cruelty: {cruelty}"


def test_every_rolling_command_applies_the_same_automatic_penalties():
    """`roll`, `skill`, `attack`, `resolve` and `shoot` are one body under one set of conditions."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "penalties.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout)

        call("wound", "--location", "thigh", "--mechanism", "gunshot", "--commit")
        con = __import__("sqlite3").connect(db)
        con.execute("UPDATE save SET value='40' WHERE key='sanity'")
        con.commit()
        con.close()

        def total(payload):
            return sum(p["value"] for p in payload.get("automatic_penalties", []))

        # bleeding and survival reach every command; the sanity band's is specifically ranged
        bare = call("roll", "--attr", "perception", "--dc", "12")
        assert total(bare) < 0, bare
        sources = {p["source"] for p in bare["automatic_penalties"]}
        assert any("bleeding" in s for s in sources) and any("survival" in s for s in sources)

        ranged = [call("skill", "--skill", "gunplay", "--dc", "12"),
                  call("resolve", "--skill", "gunplay", "--dc", "12"),
                  call("attack", "--zone", "throat", "--skill", "gunplay")]
        totals = [total(p) for p in ranged]
        assert len(set(totals)) == 1, f"ranged commands disagreed: {totals}"
        assert totals[0] < total(bare), "the sanity band's ranged penalty never reached the roll"


def test_a_club_does_not_inflict_a_gunshot_wound():
    """Where a structure offers alternatives, the weapon that struck it decides which."""
    def wounds_from(weapon, tries=25):
        found = set()
        for _ in range(tries):
            payload, _ = _api("shoot", "--weapon", weapon, "--distance", "1", "--zone", "cranium")
            wound = (payload.get("wound") or {}).get("id")
            if wound:  # a miss carries no wound
                found.add(wound)
        return found

    blunt = wounds_from("cudgel")
    assert blunt, "no cudgel blow ever landed, so nothing was tested"
    assert blunt == {"skull_blunt"}, blunt
    ballistic = wounds_from("slug_revolver")
    assert ballistic, "no shot ever landed, so nothing was tested"
    assert ballistic == {"skull_pen"}, ballistic


def test_thirst_can_be_relieved_and_kills_when_it_is_not():
    """Needs only ever rose and never cost anything; both halves of that were broken."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "thirst.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout), proc.returncode

        drunk, code = call("consume", "--water", "--food", "--commit", "--source", "a condenser tap")
        assert code == 0 and all(c["hours_after"] == 0 for c in drunk["consumed"])
        vitals, _ = call("vitals")
        assert vitals["thirst"]["name"] == "Watered" and vitals["hunger"]["name"] == "Fed"

        charged, died = False, False
        for _ in range(16):
            elapsed, _ = call("elapse", "--hours", "12", "--commit")
            if not elapsed.get("ok"):
                break
            charged = charged or any("thirst" in str(e.get("condition", "")) and e.get("hp_lost")
                                     for e in elapsed["events"])
            state, _ = call("state")
            if state.get("dead"):
                died = True
                break
        assert charged, "thirst never cost a hit point despite its band declaring a rate"
        assert died, "a character never dies of thirst"

    nothing, code = _api("consume")
    assert code == 1 and nothing["ok"] is False


def test_a_declared_limit_holds_however_well_the_die_lands():
    """A limit is the GM's judgement that the result is unavailable. The roll cannot repeal it."""
    # DC 1 against a trained skill: the roll will almost always beat it
    for limit, expected in (("physics", {"impossible"}),
                            ("ability", {"failure", "fumble"}),
                            ("knowledge", {"failure", "fumble"})):
        seen_rolled_success = False
        for _ in range(12):
            result, code = _api(
                "turn", "--action", "I lift the entire crawler over my head",
                "--skill", "engineering", "--dc", "1", "--limit", limit,
                "--risk", "lethal", "--consequence", "bodily")
            assert code == 0, result
            assessment = result["resolution"]["attempt_assessment"]
            assert result["resolution"]["outcome"] in expected, (limit, assessment)
            # the attempt still happens, but the declared result never does
            assert assessment["declared_action_allowed"] is True
            assert assessment["declared_result_possible"] is False, (limit, assessment)
            assert assessment["reason"], (limit, assessment)
            if assessment["rolled_outcome"] in ("success", "critical"):
                seen_rolled_success = True
        assert seen_rolled_success, (
            f"{limit}: DC 1 never rolled a success, so the ceiling was never actually tested")

    # with no limit declared, the same roll succeeds normally
    unlimited, code = _api("turn", "--action", "I tighten the coupling",
                           "--skill", "engineering", "--dc", "1")
    assert code == 0
    assert unlimited["resolution"]["attempt_assessment"]["declared_result_possible"] is True


def test_local_verify_runs_the_real_workflow_and_can_actually_fail():
    """`wa verify` is the CI guarantee without a hosted runner, so it must not be a rubber stamp."""
    verify = os.path.join(ROOT, "tools", "verify.py")

    # it reads the real workflow, and lists every step the workflow declares
    listed = subprocess.run([sys.executable, verify, "--list"], cwd=ROOT,
                            capture_output=True, text=True)
    assert listed.returncode == 0, listed.stderr
    with open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8") as fh:
        workflow = fh.read()
    declared = re.findall(r"^\s+- name: (.+)$", workflow, re.M)
    assert declared, "the workflow declares no named steps"
    for name in declared:
        assert name.strip() in listed.stdout, f"verify does not know about step {name!r}"

    with tempfile.TemporaryDirectory() as tmp:
        def run_workflow(body, *extra):
            path = os.path.join(tmp, "wf.yml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
            return subprocess.run([sys.executable, verify, "--workflow", path, *extra],
                                  cwd=ROOT, capture_output=True, text=True)

        passing = run_workflow(
            "name: t\non: [push]\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: easy\n        run: true\n")
        assert passing.returncode == 0 and "1/1" in passing.stdout, passing.stdout[-400:]

        # a failing step must fail the run, be named, and stop the sequence
        failing = run_workflow(
            "name: t\non: [push]\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: easy\n        run: true\n"
            "      - name: doomed\n        run: echo boom >&2; exit 3\n"
            "      - name: unreached\n        run: true\n")
        assert failing.returncode == 1, failing.stdout[-400:]
        assert "doomed" in failing.stdout and "exit 3" in failing.stdout
        assert "not reached" in failing.stdout

        # a multi-line block step runs every line, and a failure anywhere in it counts
        block = run_workflow(
            "name: t\non: [push]\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: block\n        run: |\n          true\n          exit 4\n")
        assert block.returncode == 1 and "block" in block.stdout, block.stdout[-400:]

        # an unreadable workflow is an error, never a silent pass
        broken = run_workflow(
            "name: t\non: [push]\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: nothing-to-do\n        with: {}\n")
        assert broken.returncode == 2, broken.stdout[-300:]


def test_getting_worse_never_makes_a_character_mechanically_better():
    """The final band of a track describes collapse, not a modifier. It must not weigh nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "decline.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout)

        # This is about the shape of the penalty curve, so the character has to live long
        # enough to reach the far end of it: an untreated bleed plus a thirst clock would
        # kill them somewhere around Failing, well before Collapse and Terminal.
        con = __import__("sqlite3").connect(db)
        con.execute("DELETE FROM active_conditions")
        con.execute("UPDATE save SET value='400' WHERE key='hp'")
        con.commit()
        con.close()

        # survival: fatigue, thirst and hunger all worsen together
        applied, incapacitated = [], False
        for _ in range(14):
            call("elapse", "--hours", "12", "--commit")
            vitals = call("vitals")
            if not vitals.get("ok"):
                break
            applied.append(vitals["worst_single_penalty"])
            incapacitated = incapacitated or bool(vitals.get("incapacitated"))
        assert len(applied) > 5, applied
        for earlier, later in zip(applied, applied[1:]):
            assert later <= earlier, f"survival got gentler as the character worsened: {applied}"
        assert applied[-1] < 0, applied
        assert incapacitated, "collapse and terminal thirst were never reported as incapacitating"

        # sanity: Psychotic and Lost are worse than Insane and must not shoot better.
        # The thirst above is now lethal, so put the character back on their feet first —
        # a corpse is refused, which would test nothing.
        con = __import__("sqlite3").connect(db)
        con.execute("UPDATE save SET value='20' WHERE key='hp'")
        con.execute("UPDATE save SET value='0' WHERE key='thirst_hours'")
        con.execute("UPDATE save SET value='0' WHERE key='hunger_hours'")
        con.commit()
        penalties = []
        for value in (95, 70, 55, 40, 20, 0):
            con.execute("UPDATE save SET value=? WHERE key='sanity'", (str(value),))
            con.commit()
            resolved = call("resolve", "--skill", "gunplay", "--dc", "11")
            penalties.append(sum(p["value"] for p in resolved["automatic_penalties"]
                                 if "band" in p["source"]))
        con.close()
        for earlier, later in zip(penalties, penalties[1:]):
            assert later <= earlier, f"a worse sanity band was gentler: {penalties}"
        assert penalties[-1] < 0, penalties


def test_a_turn_never_reports_success_without_resolving_what_was_asked():
    """A GM reading ok:true must never narrate an outcome the engine did not determine."""
    # a DC was requested but nothing would be rolled without a skill
    d, code = _api("turn", "--action", "I scan the ridge line", "--dc", "11")
    assert code == 1 and d["ok"] is False and "nothing would be rolled" in d["error"]

    # --attribute alone only steers skill learning; it never resolves a turn
    d, code = _api("turn", "--action", "I scan the ridge line",
                   "--attribute", "perception", "--dc", "11")
    assert code == 1 and d["ok"] is False

    # an attribute is not a skill, and must not be proposed as a new one
    d, code = _api("turn", "--action", "I scan the ridge line", "--skill", "perception", "--dc", "11")
    assert code == 1 and "is an attribute, not a skill" in d["error"]
    assert "adaptive_expansion" not in d, "the engine offered to invent a skill named after an attribute"
    assert "roll --attr perception" in d["hint"]

    # narration-only turns are still legitimate, and still say nothing was tested
    d, code = _api("turn", "--action", "I sit against the rail and breathe")
    assert code == 0 and d["ok"] and d["resolution"] is None

    # and a real skill still resolves
    d, code = _api("turn", "--action", "I cut the valve free", "--skill", "engineering", "--dc", "11")
    assert code == 0 and d["resolution"] and d["resolution"]["outcome"]


def test_society_returns_world_content_whole_and_only_caps_what_grows():
    """Only world pulses accumulate with play. Everything else must come back complete."""
    STATIC = ("properties", "households", "businesses", "politics", "groups", "people")
    default, code = _api("society")
    assert code == 0 and default["ok"]
    for section in STATIC:
        assert len(default[section]) == default["counts"][section], (
            f"{section} was truncated, but it does not grow with play")

    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "society_growth.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout), proc.returncode

        before, _ = call("society")
        for _ in range(4):
            call("elapse", "--hours", "192", "--commit")
        after, code = call("society")
        assert code == 0
        # the structural sections are unmoved by play; only world motion accumulates
        for section in STATIC:
            assert after["counts"][section] == before["counts"][section], section
            assert len(after[section]) == after["counts"][section], f"{section} truncated"
        assert after["counts"]["recent_world_motion"] > before["counts"]["recent_world_motion"]

        # the growing section is capped, and says what it left out
        assert len(after["recent_world_motion"]) <= 40
        if after["counts"]["recent_world_motion"] > 40:
            assert after["omitted_for_size"]["recent_world_motion"] == (
                after["counts"]["recent_world_motion"] - 40)
            assert "--limit" in after["omitted_note"]

        raised, code = call("society", "--limit", "500")
        assert code == 0
        assert len(raised["recent_world_motion"]) == raised["counts"]["recent_world_motion"]
        assert "omitted_for_size" not in raised

    bad, code = _api("society", "--limit", "0")
    assert code == 1 and bad["ok"] is False


def test_console_writes_leave_the_world_auditable():
    """Every documented console write must keep the invariants the audit enforces."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "console_writes.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def wa(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            assert "Traceback" not in proc.stderr, f"wa {' '.join(args)}: {proc.stderr[-300:]}"
            return proc

        # add-npc names its columns, so a new column on npcs cannot break it again
        assert wa("add-npc", "tester|Tester|alive|Cragmaw|neutral|a note").returncode == 0
        con = __import__("sqlite3").connect(db)
        row = con.execute("SELECT name,loc,note FROM npcs WHERE id='tester'").fetchone()
        con.close()
        assert row == ("Tester", "Cragmaw", "a note")

        # standing is bounded; the audit rejects anything outside -100..100
        for _ in range(4):
            wa("rep", "cinderkin", "-60")
        wa("rep", "cinderkin", "500")
        con = __import__("sqlite3").connect(db)
        rep = con.execute("SELECT player_rep FROM factions WHERE id='cinderkin'").fetchone()[0]
        con.close()
        assert -100 <= rep <= 100, f"rep drifted out of range: {rep}"

        unknown = wa("rep", "nosuchfaction", "-5")
        assert unknown.returncode == 1 and "no faction matching" in unknown.stdout

        # the console must honour the same permadeath the JSON API enforces
        con = __import__("sqlite3").connect(db)
        con.execute("UPDATE save SET value='0' WHERE key='hp'")
        con.commit()
        con.close()
        for command in (("rest",), ("heal", "5"), ("roll", "perception", "10"),
                        ("skill", "gunplay", "11"), ("travel", "ashflats"), ("xp", "5")):
            refused = wa(*command)
            assert refused.returncode == 1, f"wa {command[0]} ran for a corpse"
            assert "zero hit points" in refused.stdout, refused.stdout[:120]
        con = __import__("sqlite3").connect(db)
        hp = int(con.execute("SELECT value FROM save WHERE key='hp'").fetchone()[0])
        con.close()
        assert hp == 0, f"the console resurrected the character to {hp}"
        # recording the death stays possible
        assert wa("status").returncode == 0 and wa("day", "1").returncode == 0

        audited = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit.py")],
                                 cwd=ROOT, env=env, capture_output=True, text=True)
        assert audited.returncode == 0, audited.stdout[-500:]


def test_grow_refuses_writes_that_would_break_the_world():
    """`wa grow` is the documented mid-session path; it must not corrupt canon silently."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "grow.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def grow(*args):
            return subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "grow", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)

        # references the audit enforces are checked before the write, with valid values offered
        for args, wanted in (
                (("wound", "vent_burn|lung|thermal|severe|3|a|b|c|d"), "anatomical location"),
                (("wound", "vent_burn|chest|thermal|mild|3|a|b|c|d"), "severity"),
                (("tech", "scrubber|guild|S|filtration|p|e|w|common|40"), "faction"),
                (("weigh", "culture", "nowhere_folk", "kill_stranger", "2.0", "x"), "culture"),
                (("weigh", "coven", "skyborn", "kill_stranger", "2.0", "x"), "source type"),
                (("weigh", "culture", "skyborn", "no_such_act", "2.0", "x"), "act")):
            proc = grow(*args)
            assert proc.returncode == 1, f"{args[0]} accepted a broken reference"
            assert "refused" in proc.stderr and wanted in proc.stderr, proc.stderr

        # existing canon is not silently replaced
        clobber = grow("culture", "skyborn|Clobbered|nowhere|nothing||||")
        assert clobber.returncode == 1 and "already exists" in clobber.stderr
        con = __import__("sqlite3").connect(db)
        creed = con.execute("SELECT creed FROM cultures WHERE id='skyborn'").fetchone()[0]
        con.close()
        assert creed != "nothing", "grow overwrote a core culture without being asked"
        assert grow("culture", "skyborn|Deliberate|nowhere|on purpose||||",
                    "--replace").returncode == 0

        # a valid write still lands, and says what the new culture is still missing
        made = grow("culture", "tide_born|Tide-born|drowned_coast|The water keeps its own|"
                               "Killing ashore is no crime|The tide|Drowning a kinsman|On the shelf")
        assert made.returncode == 0 and "added" in made.stdout
        assert "no voice" in made.stdout and "no teachings" in made.stdout

        valid = grow("wound", "vent_burn|chest|thermal|severe|3|Scalding|3 HP/round|Seal it|Drowns")
        assert valid.returncode == 0, valid.stderr


def test_saving_an_isolated_session_never_overwrites_the_canonical_dump():
    """`wa save` on a --db session must write beside that database, not over the repo's truth."""
    canonical_sql = os.path.join(ROOT, "db", "wandering_age.sql")
    with open(canonical_sql, "rb") as dump_file:
        before = dump_file.read()
    with tempfile.TemporaryDirectory() as tmp:
        isolated = os.path.join(tmp, "isolated.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), isolated)
        for invocation, env in (
                ([sys.executable, os.path.join(ROOT, "wa"), "save"],
                 dict(os.environ, WANDERING_AGE_DB=isolated)),
                ([sys.executable, os.path.join(ROOT, "wa"), "--db", isolated, "save"],
                 {k: v for k, v in os.environ.items() if k != "WANDERING_AGE_DB"})):
            proc = subprocess.run(invocation, cwd=ROOT, env=env,
                                  capture_output=True, text=True)
            assert proc.returncode == 0, proc.stderr
            assert os.path.join(tmp, "isolated.sql") in proc.stdout, proc.stdout
        with open(canonical_sql, "rb") as dump_file:
            assert dump_file.read() == before, "an isolated save clobbered the canonical dump"
        assert os.path.getsize(os.path.join(tmp, "isolated.sql")) > 0

    from wandering_age.paths import DEFAULT_DB, SQL_DUMP, dump_path_for
    assert dump_path_for(DEFAULT_DB) == SQL_DUMP
    assert dump_path_for("/somewhere/else/play.db") == "/somewhere/else/play.sql"


def test_forge_reports_a_blocked_revert_as_json_not_a_traceback():
    """The forge speaks the same JSON contract as the rest of the API, failures included."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "forge.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", "forge", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            assert "Traceback" not in proc.stderr, proc.stderr[-400:]
            return json.loads(proc.stdout), proc.returncode

        # a plain define/revert round trip still undoes cleanly
        made, code = call("define", "--table", "modifier_cues", "--why", "regression",
                          "--data", '{"modifier":"footing_treacherous",'
                                    '"phrase":"slick with condenser runoff"}')
        assert code == 0 and made["ok"]
        undone, code = call("revert")
        assert code == 0 and undone["ok"]
        con = __import__("sqlite3").connect(db)
        assert not con.execute("SELECT 1 FROM modifier_cues WHERE phrase=?",
                               ("slick with condenser runoff",)).fetchone()
        con.close()

        # a skill learned mid-session is referenced by its progression rows; undoing it
        # would break integrity, and that must arrive as a structured refusal
        learned = subprocess.run(
            [sys.executable, os.path.join(ROOT, "wa"), "api", "turn", "--action",
             "I decode tread knocks through the hull", "--skill", "hull_sign",
             "--learn", "--commit"], cwd=ROOT, env=env, capture_output=True, text=True)
        assert learned.returncode == 0
        blocked, code = call("revert")
        assert code == 1 and blocked["ok"] is False
        assert "integrity" in blocked["error"] and blocked["hint"]

        empty = __import__("sqlite3").connect(db)
        empty.execute("DELETE FROM forge_log")
        empty.commit()
        empty.close()
        nothing, code = call("revert")
        assert code == 1 and nothing["error"] == "nothing to undo"


def test_console_answers_a_missing_argument_with_usage_not_a_traceback():
    """The play console is a human interface; it must not answer a typo with a stack trace."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "console.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)
        for command in ("roll", "check", "encounter", "hurt", "heal", "sanity", "morality",
                        "omega", "item", "drop", "threat", "rep", "skill", "attack",
                        "condition", "enemy", "travel", "region", "market", "xp",
                        "train", "repair"):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), command],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            assert "Traceback" not in proc.stderr, f"wa {command} raised instead of explaining"
            assert proc.stdout.startswith(f"usage: wa {command} "), proc.stdout[:80]
            assert proc.returncode == 1
        # and the commands themselves still work when given what they ask for
        worked = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "hurt", "2"],
                                cwd=ROOT, env=env, capture_output=True, text=True)
        assert worked.returncode == 0 and "HP" in worked.stdout


def test_discover_matches_a_place_however_its_name_is_typed():
    """'The Throat' and 'the_throat' are one place; a GM should not have to guess which."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "discover_names.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def api(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return proc.returncode, json.loads(proc.stdout)

        for typed in ("The Throat", "the throat", "the_throat"):
            code, d = api("discover", "--place", typed, "--update", "--commit")
            assert code == 0 and d["place"] == "the_throat", f"'{typed}' did not resolve"
        code, missing = api("discover", "--place", "a place that is not there")
        assert code == 1 and "the_throat" in missing["hint"], \
            "the refusal must name places that do exist"


def test_discover_previews_and_never_silently_overwrites():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "discover.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def api(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return proc.returncode, json.loads(proc.stdout)

        def stored(place):
            con = __import__("sqlite3").connect(db)
            row = con.execute("SELECT day_found,how,notes FROM discoveries WHERE place=?",
                              (place,)).fetchone()
            con.close()
            return row

        code, preview = api("discover", "--place", "sorrow_dunes", "--how", "walked in")
        assert code == 0 and preview["committed"] is False
        assert stored("sorrow_dunes") is None, "discover wrote without --commit"

        code, done = api("discover", "--place", "sorrow_dunes", "--how", "walked in",
                         "--note", "The dunes sing at night.", "--commit")
        assert code == 0 and done["committed"] is True
        assert stored("sorrow_dunes") == (done["entry"]["day_found"], "walked in",
                                          "The dunes sing at night.")

        code, refused = api("discover", "--place", "sorrow_dunes", "--how", "arrived again",
                            "--commit")
        assert code == 1 and "--update" in refused["hint"], "a discovery was silently rewritten"
        assert stored("sorrow_dunes")[1] == "walked in"

        code, revised = api("discover", "--place", "sorrow_dunes", "--how", "arrived again",
                            "--update", "--commit")
        assert code == 0 and stored("sorrow_dunes")[1] == "arrived again"
        assert stored("sorrow_dunes")[2] == "The dunes sing at night.", \
            "revising how a place was found blanked what was known about it"


def test_a_dead_character_cannot_go_on_playing():
    """Permadeath is real: the engine refuses a corpse's action instead of resolving it."""
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "death.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        con = __import__("sqlite3").connect(db)
        con.execute("UPDATE save SET value='0' WHERE key='hp'")
        con.commit()
        con.close()
        env = dict(os.environ, WANDERING_AGE_DB=db)

        def call(*args):
            proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            return json.loads(proc.stdout), proc.returncode

        state, code = call("state")
        assert code == 0 and state["dead"] is True

        # nothing the character does resolves, and every refusal says how to continue
        for action in (("roll", "--attr", "perception", "--dc", "10"),
                       ("skill", "--skill", "gunplay", "--dc", "11"),
                       ("shoot", "--weapon", "slug_revolver", "--distance", "8"),
                       ("turn", "--action", "I stand up", "--skill", "gunplay", "--dc", "11"),
                       ("sleep", "--hours", "8", "--commit"),
                       ("travel", "--region", "ashflats", "--commit"),
                       ("act", "--act", "kill_stranger", "--victim", "a scavenger", "--commit"),
                       ("wound", "--location", "thigh", "--mechanism", "gunshot", "--commit")):
            result, code = call(*action)
            assert code == 1 and result["ok"] is False, f"{action[0]} resolved for a corpse"
            assert "zero hit points" in result["error"] and "--successor" in result["hint"]

        # but the death can still be narrated, and a successor rolled
        for query in (("roster",), ("origins",), ("vitals",),
                      ("act", "--act", "kill_stranger", "--victim", "a scavenger"),
                      ("wound", "--location", "thigh", "--mechanism", "gunshot")):
            result, code = call(*query)
            assert code == 0 and result["ok"], f"{query[0]} refused when it should not be"

        # treating a corpse is a crewmate's call, not the engine's, so the gate never blocks it
        treated, _ = call("treat")
        assert "zero hit points" not in str(treated.get("error", ""))

        made, code = call("create", "--origin", "clan_walker", "--name", "Fen of the Ash Road",
                          "--successor", "--commit", "--fate", "bled out on the flats",
                          "--epitaph", "Shot a boy who had spared them.")
        assert code == 0 and made["ok"]
        resumed, code = call("roll", "--attr", "perception", "--dc", "10")
        assert code == 0 and resumed["ok"], "the successor inherits a playable world"


def test_society_evolves_during_real_elapsed_time_and_npcs_develop():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "society.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "wa"), "api", "elapse",
             "--hours", "192", "--commit"], cwd=ROOT, env=env,
            capture_output=True, text=True)
        elapsed = json.loads(proc.stdout)
        assert proc.returncode == 0 and len(elapsed["society_events"]) >= 8
        assert {event["domain"] for event in elapsed["society_events"]} >= {
            "politics", "family", "development"}
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT COUNT(*) FROM world_pulses").fetchone()[0] == len(elapsed["society_events"])
        assert con.execute("SELECT COUNT(*) FROM npc_development WHERE last_change_day>1").fetchone()[0] >= 2
        con.close()


def test_property_transfer_is_previewable_and_persists_a_claim_basis():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "property.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
        env = dict(os.environ, WANDERING_AGE_DB=db)
        args = [sys.executable, os.path.join(ROOT, "wa"), "api", "property",
                "--id", "prop_silt_stall9", "--transfer", "hh_quill",
                "--owner-type", "household", "--why", "inheritance witnessed at the Food Line"]
        preview = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
        assert preview.returncode == 0 and json.loads(preview.stdout)["committed"] is False
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT owner_id FROM properties WHERE id='prop_silt_stall9'").fetchone()[0] == "mara_quill"
        con.close()
        committed = subprocess.run(args + ["--commit"], cwd=ROOT, env=env,
                                   capture_output=True, text=True)
        assert committed.returncode == 0
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT owner_type,owner_id FROM properties WHERE id='prop_silt_stall9'").fetchone() == ("household", "hh_quill")
        assert con.execute("SELECT COUNT(*) FROM world_pulses WHERE domain='ownership'").fetchone()[0] == 1
        con.close()


def test_property_transfer_refuses_an_owner_the_world_does_not_contain():
    result, code = _api(
        "property", "--id", "prop_silt_stall9", "--transfer", "invented_owner",
        "--owner-type", "person", "--why", "unsupported assertion", "--commit")
    assert code == 1 and result["error"] == "unknown person owner 'invented_owner'"
    con = __import__("sqlite3").connect(os.path.join(ROOT, "db", "wandering_age.db"))
    assert con.execute("SELECT owner_id FROM properties WHERE id='prop_silt_stall9'").fetchone()[0] == "mara_quill"
    con.close()


def _isolated(name):
    """A throwaway copy of the campaign, and an api() bound to it."""
    tmp = tempfile.mkdtemp(prefix=f"wa_{name}_")
    db = os.path.join(tmp, f"{name}.db")
    shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), db)
    env = dict(os.environ, WANDERING_AGE_DB=db)

    def api(*args):
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "wa"), "api", *args],
                              cwd=ROOT, env=env, capture_output=True, text=True)
        return json.loads(proc.stdout), proc.returncode
    return db, api, tmp


def test_an_expired_clock_fires_once_and_stays_inside_its_clock():
    """A hook that comes due is resolved, so the same feud is not narrated every day."""
    db, api, tmp = _isolated("clocks")
    try:
        con = __import__("sqlite3").connect(db)
        clock, elapsed = con.execute(
            "SELECT clock_days,elapsed FROM hooks WHERE id='cinderkin_feud'").fetchone()
        # this test is about clock expiry, not survival: eleven days of an untreated bleed
        # and a thirst clock would kill the character before the hook ever came due
        con.execute("DELETE FROM active_conditions")
        con.execute("UPDATE save SET value='400' WHERE key='hp'")
        con.commit()
        con.close()
        firings = []
        for _ in range(clock - elapsed + 4):
            # a day of world time now costs a day of water; drink, or the character dies
            # of thirst partway through and `elapse` stops returning a calendar at all
            api("consume", "--water", "--food", "--commit", "--source", "the rig's tank")
            payload, code = api("elapse", "--hours", "24", "--commit")
            assert code == 0 and "calendar" in payload, payload
            firings += payload["calendar"]["expired_clocks"]
        assert firings.count("cinderkin_feud") == 1, f"expiry re-fired: {firings}"
        con = __import__("sqlite3").connect(db)
        row = con.execute(
            "SELECT elapsed,resolved FROM hooks WHERE id='cinderkin_feud'").fetchone()
        overrun = con.execute("SELECT COUNT(*) FROM hooks WHERE clock_days IS NOT NULL "
                              "AND elapsed > clock_days").fetchone()[0]
        con.close()
        assert row == (clock, 1), f"expired hook left unresolved: {row}"
        assert overrun == 0, "a hook's elapsed ran past its own clock"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_propagation_delays_are_read_as_written():
    """Dice, ranges, weeks and 'immediate' must not all collapse onto the same day."""
    db, api, tmp = _isolated("ripple")
    try:
        state, _ = api("state")
        payload, code = api("ripple", "--subject", "wick", "--commit")
        assert code == 0 and len(payload["queued"]) >= 8
        due = {q["rule"]: q["due_day"] - state["day"] for q in payload["queued"]}
        assert len(set(due.values())) > 1, f"every rule queued on the same day: {due}"
        assert due["crew_scatter"] == 0, "an immediate consequence was delayed"
        assert 3 <= due["kin_learn"] <= 8, f"kin_learn queued at +{due['kin_learn']}"
        assert 3 <= due["witness_talks"] <= 7, f"witness_talks at +{due['witness_talks']}"
        assert 1 <= due["bounty_posted"] <= 2, f"bounty_posted at +{due['bounty_posted']}"
        assert due["city_eaten"] >= 7, f"a week-scale consequence at +{due['city_eaten']}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    sys.path.insert(0, os.path.join(ROOT, "src"))
    from wandering_age.api import propagation_delay
    for text, lo, hi in (("1d6+2 days", 3, 8), ("3-7 days", 3, 7), ("1-2 days", 1, 2),
                         ("immediate", 0, 0), ("1-3 weeks", 7, 21), ("1-4 weeks", 7, 28)):
        seen = {propagation_delay(text)["days"] for _ in range(400)}
        assert min(seen) >= lo and max(seen) <= hi, f"{text} produced {sorted(seen)}"
        if lo != hi:
            assert len(seen) > 1, f"{text} always returned the same delay"


def test_ripple_refuses_an_event_no_rule_recognises():
    result, code = _api("ripple", "--event", "a witness sees something they should not")
    assert code == 1 and result["ok"] is False
    assert "propagation" in result["error"] and "witness_talks" in result["hint"]
    known, code = _api("ripple", "--event", "named character dies")
    assert code == 0 and [r["id"] for r in known["rules"]] == ["kin_learn"]


def test_scene_will_not_swallow_a_thread_the_world_does_not_have():
    db, api, tmp = _isolated("scene")
    try:
        result, code = api("scene", "--summary", "Vell hailed over a relay and did not fire.",
                           "--thread", "t_nonexistent", "--next-beat", "She calls again")
        assert code == 1 and result["ok"] is False and "t_saboteur" in result["hint"]
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT COUNT(*) FROM narrative_threads WHERE id='t_nonexistent'").fetchone()[0] == 0
        scenes = con.execute("SELECT COUNT(*) FROM scene_log").fetchone()[0]
        con.close()

        opened, code = api("scene", "--summary", "Vell hailed over a relay and did not fire.",
                           "--thread", "t_relay", "--new-thread", "--thread-title", "The relay call",
                           "--next-beat", "She calls again")
        assert code == 0 and opened["thread_opened"] == "t_relay"
        con = __import__("sqlite3").connect(db)
        assert con.execute("SELECT title,next_beat FROM narrative_threads WHERE id='t_relay'"
                           ).fetchone() == ("The relay call", "She calls again")
        assert con.execute("SELECT COUNT(*) FROM scene_log").fetchone()[0] == scenes + 1
        con.close()

        touched, code = api("scene", "--summary", "Vell names her dock and her hour.",
                            "--thread", "t_saboteur", "--next-beat", "A neutral dock at dusk")
        assert code == 0 and touched["thread"] == "t_saboteur" and not touched["thread_opened"]
        con = __import__("sqlite3").connect(db)
        beats = dict(con.execute("SELECT id,next_beat FROM narrative_threads"))
        con.close()
        assert beats["t_saboteur"] == "A neutral dock at dusk"
        assert beats["t_sky"] != "A neutral dock at dusk", "a partial match touched other threads"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ body and first aid
#
# Everything below writes, so it runs against a throwaway copy of the campaign.

class _Scratch:
    """A disposable copy of the campaign, driven through the JSON API."""

    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="wa_body_")
        self.db = os.path.join(self.dir, "scratch.db")
        shutil.copy(os.path.join(ROOT, "db", "wandering_age.db"), self.db)
        return self

    def __exit__(self, *exc):
        shutil.rmtree(self.dir, ignore_errors=True)
        return False

    def api(self, *args):
        env = dict(os.environ, WANDERING_AGE_DB=self.db,
                   PYTHONPATH=os.path.join(ROOT, "src") + os.pathsep + os.environ.get("PYTHONPATH", ""))
        r = subprocess.run([sys.executable, "-m", "wandering_age.api", *args],
                           capture_output=True, text=True, env=env, cwd=ROOT)
        return json.loads(r.stdout), r.returncode

    def sql(self, statement, params=()):
        con = __import__("sqlite3").connect(self.db)
        rows = con.execute(statement, params).fetchall()
        con.commit()
        con.close()
        return rows

    def save(self, key):
        return self.sql("SELECT value FROM save WHERE key=?", (key,))[0][0]


def test_committed_wound_costs_hit_points():
    """A wound the game master commits must price itself; the GM may not guess the number."""
    with _Scratch() as s:
        before = int(s.save("hp"))
        d, code = s.api("wound", "--location", "abdomen", "--mechanism", "gunshot", "--commit")
        assert code == 0 and d["ok"]
        damage = d["damage"]["damage"]
        assert damage > 0, "a committed wound cost nothing"
        assert damage >= d["wound"]["blood_rate"], "damage ignores the wound's own bleed rate"
        assert int(s.save("hp")) == before - damage, "hit points did not follow the reported damage"


def test_a_wound_the_tables_call_fatal_takes_the_whole_body():
    with _Scratch() as s:
        d, _ = s.api("wound", "--location", "skull", "--mechanism", "gunshot", "--commit")
        assert d["wound"]["severity"] == "fatal" and d["damage"]["unsurvivable"]
        assert int(s.save("hp")) == 0, "a fatal wound left the character standing"


def test_wound_mechanism_is_validated_like_location():
    with _Scratch() as s:
        bad, code = s.api("wound", "--location", "chest", "--mechanism", "banana")
        assert code == 1 and bad["ok"] is False
        assert "valid" in bad["hint"] and "gunshot" in bad["hint"]
        assert not s.sql("SELECT id FROM active_wounds"), "a refused mechanism still wounded someone"


def test_a_blunt_blow_cannot_roll_a_fatal_penetrating_wound():
    """mechanism='any' is a fallback for a gap, not a second roll that escalates severity."""
    with _Scratch() as s:
        for _ in range(15):
            d, code = s.api("wound", "--location", "chest", "--mechanism", "blunt")
            assert code == 0 and d["wound"]["mechanism"] == "blunt", d["wound"]
        gap, _ = s.api("wound", "--location", "thigh", "--mechanism", "gunshot")
        assert gap["wound"]["id"] == "femoral", "the fallback row is no longer reachable"


def test_treat_can_clear_an_active_condition():
    """bleeding, infection and sepsis must be curable by some command, or they are forever."""
    with _Scratch() as s:
        s.sql("UPDATE attributes SET score=40 WHERE attr='intelligence'")
        assert s.sql("SELECT condition FROM active_conditions") == [("bleeding",)]
        treated = None
        for _ in range(30):
            treated, code = s.api("treat", "--condition", "bleeding", "--commit")
            assert code == 0, treated
            if treated["committed"]:
                break
        assert treated and treated["committed"], "a skilled medic could not bind a bleed"
        assert treated["dc"] == 11, "the DC did not come from the condition's own cure text"
        assert not s.sql("SELECT condition FROM active_conditions"), "the condition survived treatment"


def test_treat_refuses_a_wound_the_table_says_cannot_be_treated():
    with _Scratch() as s:
        s.sql("DELETE FROM active_conditions")
        s.sql("INSERT INTO active_wounds(wound,location,day_taken) VALUES('heart_pen','chest',1)")
        wound_id = s.sql("SELECT id FROM active_wounds")[0][0]
        named, code = s.api("treat", "--id", str(wound_id), "--commit")
        assert code == 1 and named["ok"] is False and "heart_pen" in named["error"]
        auto, code = s.api("treat", "--commit")
        assert code == 1 and "heart_pen" in auto["hint"]
        assert s.sql("SELECT treated FROM active_wounds")[0][0] == 0, "an untreatable wound was treated"


def test_failed_treatment_costs_the_patient_something():
    with _Scratch() as s:
        s.sql("DELETE FROM active_conditions")
        s.sql("UPDATE attributes SET score=1 WHERE attr='intelligence'")
        hit, _ = s.api("wound", "--location", "abdomen", "--mechanism", "gunshot", "--commit")
        rate = hit["wound"]["blood_rate"]
        failures = 0
        for _ in range(20):
            blood = int(s.save("blood_loss"))
            attempt, code = s.api("treat", "--commit")
            assert code == 0
            if attempt["committed"]:
                s.sql("UPDATE active_wounds SET treated=0")  # a lucky 20; keep rolling
                continue
            failures += 1
            assert int(s.save("blood_loss")) == blood + rate, "failed first aid was free"
            if failures >= 3:
                break
        assert failures >= 3, "the roll never failed; the retry cost went untested"


def test_conditions_cost_hit_points_when_time_passes():
    with _Scratch() as s:
        s.sql("UPDATE save SET value='40' WHERE key='hp'")
        before = int(s.save("hp"))
        d, code = s.api("elapse", "--hours", "24", "--commit")
        assert code == 0
        charged = [e for e in d["events"] if e.get("condition") == "bleeding" and "hp_lost" in e]
        assert charged, "an active bleed cost nothing over a full day"
        assert charged[0]["hp_lost"] > 0 and "1 per scene" in charged[0]["per"]
        # thirst charges over the same day, so the loss is the sum of everything the
        # elapse reported, not this one condition alone
        billed = sum(e["hp_lost"] for e in d["events"] if "hp_lost" in e)
        assert int(s.save("hp")) == before - billed, d["events"]


def test_sepsis_charges_a_worsening_price_each_day():
    with _Scratch() as s:
        s.sql("DELETE FROM active_conditions")
        s.sql("UPDATE save SET value='90' WHERE key='hp'")
        day = int(s.save("day"))
        s.sql("INSERT INTO active_conditions VALUES('sepsis',?,'test')", (day,))
        charges = []
        for _ in range(3):
            d, _ = s.api("elapse", "--hours", "24", "--commit")
            charges += [e["hp_lost"] for e in d["events"] if e.get("condition") == "sepsis"]
        assert len(charges) == 3, f"sepsis was not charged every day: {charges}"
        assert charges[2] > charges[0], f"'cumulative per day' did not worsen: {charges}"


# --------------------------------------------------- attacks made at the player character
#
# Four playtests all stalled on the same thing: when the raiders shot back there was no
# command for it, so the game master picked the hit location by hand — which is picking the
# severity, which is deciding whether the player lives. These tests hold the other
# direction honest: the attacker's roll comes off the enemies table, the location still
# falls out of the d100, and the player's madness and thirst stay out of it.


def _wreck_the_player(sql):
    """A player who is bleeding, mad and thirsty — the state that used to leak."""
    sql("UPDATE save SET value='20' WHERE key='sanity'")
    sql("UPDATE save SET value='6' WHERE key='hp'")
    sql("INSERT INTO active_wounds(wound,location,day_taken,treated) "
        "VALUES('femoral','thigh',1,0)")


def test_incoming_never_borrows_the_players_sheet():
    db, api, tmp = _isolated("incoming_clean")
    try:
        con = __import__("sqlite3").connect(db)
        _wreck_the_player(lambda s, *p: con.execute(s, p))
        con.commit(); con.close()
        # the player's own shot picks all of that up, and should
        mine, code = api("shoot", "--weapon", "slug_revolver", "--distance", "10")
        assert code == 0 and mine["breakdown"], mine
        assert any("Insane" in str(p["source"]) or "bleeding" in str(p["source"])
                   for p in mine["breakdown"]), "the player's own shot lost its penalties"
        # the raider shooting back must not
        theirs, code = api("incoming", "--attacker", "clan_reaver", "--distance", "40")
        assert code == 0 and theirs["ok"], theirs
        sources = " ".join(str(p["source"]) for p in theirs["breakdown"]).lower()
        for leak in ("insane", "bleeding", "thirst", "sanity", "gunplay rank",
                     "technomancer", "thin_lung"):
            assert leak not in sources, f"the player's {leak} reached the attacker's roll: {sources}"
        assert "automatic_penalties" not in theirs
        assert any("Clan reaver attack" in str(p["source"]) for p in theirs["breakdown"]), theirs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_incoming_rolls_the_hit_location_rather_than_letting_anyone_choose():
    """Severity is a consequence of the d100, not of the game master's nerve."""
    db, api, tmp = _isolated("incoming_d100")
    try:
        seen, rolled = set(), 0
        for _ in range(40):
            d, code = api("incoming", "--attacker", "technocrat_enforcer", "--distance", "20",
                          "--aim", "unaimed", "--attack-bonus", "40")
            assert code == 0, d
            if d["outcome"] == "fumble":   # a natural 1 misses whatever the modifiers say
                continue
            assert d["outcome"] in ("hit", "critical"), d
            assert "hit_location" in d and "location_roll" in d, d
            assert 1 <= d["location_roll"]["d100"] <= 100
            seen.add(d["hit_location"]["id"]); rolled += 1
        assert rolled >= 30 and len(seen) > 3, f"the d100 is not moving: {seen}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_incoming_hands_the_wound_to_the_existing_wound_path():
    db, api, tmp = _isolated("incoming_wound")
    try:
        for _ in range(40):
            d, code = api("incoming", "--attacker", "clan_reaver", "--distance", "40",
                          "--attack-bonus", "40", "--zone", "femoral_sub",
                          "--defender-armour", "none")
            assert code == 0, d
            if d.get("apply_with"):
                break
        else:
            raise AssertionError("forty called shots at the femoral produced no wound to apply")
        assert d["persists"] is False and d["committed"] is False
        parts = d["apply_with"].split()
        assert parts[:3] == ["wa", "api", "wound"], d["apply_with"]
        before, _ = api("state")
        applied, code = api(*parts[2:])
        assert code == 0 and applied["ok"], applied
        assert applied["wound"]["id"] == d["wound"]["id"], "the wound changed on the way over"
        after, _ = api("state")
        assert after["vitals"]["hp"] < before["vitals"]["hp"], "the committed wound cost nothing"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_incoming_uses_the_defenders_cover_and_numbers():
    db, api, tmp = _isolated("incoming_defence")
    try:
        api("cover", "--take", "heavy_iron")
        d, code = api("incoming", "--attacker", "clan_reaver", "--distance", "40")
        assert code == 0, d
        cover = [p for p in d["defence"] if p["value"] == -4]
        assert cover, f"the cover the player is actually behind was ignored: {d['defence']}"
        assert "heavy_iron" in d["defender_cover"]
        # and the group arithmetic is the same arithmetic `group` reports
        grp, _ = api("group", "--enemies", "4", "--allies", "1")
        many, code = api("incoming", "--attacker", "clan_reaver", "--distance", "40",
                         "--attackers", "4", "--defender-allies", "1")
        assert code == 0, many
        swing = [p for p in many["breakdown"] if str(p["source"]).startswith("group:")]
        assert swing and swing[0]["value"] == -grp["defence_modifier"], (swing, grp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_incoming_returns_the_same_narration_material_shoot_does():
    db, api, tmp = _isolated("incoming_texture")
    try:
        for _ in range(40):
            d, code = api("incoming", "--attacker", "clan_reaver", "--distance", "40",
                          "--attack-bonus", "40", "--aim", "centre_mass",
                          "--defender-armour", "none")
            assert code == 0, d
            if "texture" in d:
                break
        else:
            raise AssertionError("no incoming hit produced texture")
        for key in ("the_moment", "the_sound", "their_body", "your_body", "seconds_after"):
            assert d["texture"][key], f"texture missing {key}"
        # the texture table is written from the shooter's chair; coming the other way the
        # columns change owner, and the payload has to say so or the prose gets it wrong
        assert "their_body" in d["texture_perspective"]
        assert d["first_person"]["perspective"] == "first_person"
        assert d["first_person"]["tense"] == "present"
        assert d["first_person"]["text"].strip()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_incoming_refuses_rather_than_inventing_a_number():
    db, api, tmp = _isolated("incoming_refusals")
    try:
        for args in (("incoming",),
                     ("incoming", "--attacker", "no_such_enemy"),
                     ("incoming", "--attacker", "clan_reaver", "--distance", "-4"),
                     ("incoming", "--attacker", "clan_reaver", "--aim", "elbow"),
                     ("incoming", "--attacker", "clan_reaver", "--zone", "gizzard"),
                     ("incoming", "--attacker", "clan_reaver", "--defender-cover", "fog"),
                     ("incoming", "--attacker", "clan_reaver", "--defender-armour", "hope"),
                     # a bite is not in the weapons table, so the engine asks instead of guessing
                     ("incoming", "--attacker", "yard_dog", "--distance", "2"),
                     # a +STR expression with no stated strength is a number nobody has
                     ("incoming", "--attack-bonus", "3", "--weapon", "salvage_blade")):
            d, code = api(*args)
            assert code == 1, f"{args} should have been refused: {d}"
            assert d["ok"] is False and d["error"] and d["hint"], f"{args}: {d}"
        # beyond the weapon's reach is not a miss, and not a refusal either
        d, code = api("incoming", "--attacker", "clan_reaver", "--distance", "900")
        assert code == 0 and d["outcome"] == "out_of_range", d
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_situation_read_as_incoming_drops_the_players_own_burdens():
    db, api, tmp = _isolated("situation_incoming")
    try:
        con = __import__("sqlite3").connect(db)
        _wreck_the_player(lambda s, *p: con.execute(s, p))
        con.commit(); con.close()
        scene = "shooting at a man sprinting, he ducks behind packing crates"
        mine, code = api("situation", scene)
        assert code == 0 and mine["automatic_penalties"], "the player's own scene lost its penalties"
        theirs, code = api("situation", scene, "--incoming")
        assert code == 0, theirs
        assert theirs["automatic_penalties"] == [], theirs["automatic_penalties"]
        assert theirs["identity_effects"] == [], theirs["identity_effects"]
        assert theirs["reading"] == "incoming" and theirs["excluded"]
        assert theirs["apply_with"].startswith("wa api incoming"), theirs["apply_with"]
        # the scene still reads: the enemy's shot at a running target is still -2
        assert theirs["net_modifier"] == sum(m["value"] for m in theirs["inferred_modifiers"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_gm_protocol_documents_how_an_enemy_attacks():
    """A command the protocol does not mention is a command the game master will not use."""
    body = open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8").read()
    for topic in ("wa api incoming", "--attacker", "--wound", "--defender-cover"):
        assert topic in body, f"CLAUDE.md does not cover '{topic}'"


def test_wound_accepts_the_row_incoming_already_resolved():
    """Committing must not roll severity a second time and overrule the first."""
    db, api, tmp = _isolated("wound_named")
    try:
        d, code = api("wound", "--location", "thigh", "--mechanism", "gunshot",
                      "--wound", "femoral")
        assert code == 0 and d["wound"]["id"] == "femoral", d
        d, code = api("wound", "--location", "thigh", "--wound", "no_such_wound")
        assert code == 1 and d["hint"], d
        # a wound belonging to another location is refused rather than quietly relocated
        d, code = api("wound", "--location", "thigh", "--wound", "skull_pen")
        assert code == 1 and "skull" in d["error"], d
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------- where the character actually is

def test_the_character_can_be_moved_and_the_move_previews_first():
    with _Scratch() as s:
        before = s.save("location")
        preview, code = s.api("state", "--location", "The Many Mile, Silt Market")
        assert code == 0 and preview["ok"]
        assert preview["moved"]["committed"] is False
        assert s.save("location") == before, "a preview moved the character"

        done, code = s.api("state", "--location", "The Many Mile, Silt Market", "--commit")
        assert code == 0 and done["moved"]["committed"] is True
        assert s.save("location") == "The Many Mile, Silt Market"
        assert done["location"] == "The Many Mile, Silt Market", "state reported a stale location"
        assert done["moved"]["place"], "the move resolved to no known place"

        empty, code = s.api("state", "--location", "   ", "--commit")
        assert code == 1 and empty["ok"] is False and empty["hint"]
        naked, code = s.api("state", "--commit")
        assert code == 1 and naked["ok"] is False, "state --commit wrote nothing and said nothing"


def test_a_successor_does_not_arrive_where_the_last_character_died():
    with _Scratch() as s:
        s.sql("UPDATE save SET value='Tallow Run, beyond the tread-line' WHERE key='location'")
        s.sql("UPDATE save SET value='0' WHERE key='hp'")
        made, code = s.api("create", "--origin", "clan_walker", "--name", "Fen of the Ash Road",
                           "--successor", "--commit", "--fate", "bled out on the flats",
                           "--epitaph", "Shot a boy who had spared them.")
        assert code == 0 and made["ok"]
        assert s.save("location") != "Tallow Run, beyond the tread-line", \
            "the successor inherited the dead character's position"
        assert s.save("location"), "the successor was left standing nowhere at all"
        state, _ = s.api("state")
        assert state["location"] == s.save("location")


def test_every_origin_starts_somewhere_the_world_contains():
    with _Scratch() as s:
        origins, _ = s.api("origins")
        places = {r[0] for r in s.sql("SELECT name FROM regions")} | \
                 {r[0] for r in s.sql("SELECT name FROM cities")}
        for o in origins["origins"]:
            rolled, code = s.api("create", "--origin", o["id"])
            assert code == 0, rolled
            assert rolled["starting_location"] in places, \
                f"{o['id']} would begin at '{rolled['starting_location']}', which is nowhere"


# ------------------------------------------------------- succession versus a fresh start

def test_creating_a_non_successor_neither_kills_nor_half_inherits():
    with _Scratch() as s:
        alive_at = int(s.save("hp"))
        assert alive_at > 0, "this test needs a living predecessor"
        s.sql("DELETE FROM characters")          # a campaign that predates the roster
        preview, code = s.api("create", "--origin", "clan_walker", "--name", "Fen")
        assert code == 0 and preview["committed"] is False
        assert not s.sql("SELECT id FROM characters"), "a preview registered a character"

        made, code = s.api("create", "--origin", "clan_walker", "--name", "Fen", "--commit")
        assert code == 0 and made["ok"] and made["mode"] == "new_campaign"

        roster, _ = s.api("roster")
        gone = [c for c in roster["characters"] if c["name"] != "Fen"]
        assert gone and gone[0]["status"] == "retired", \
            f"a living predecessor was killed off: {gone}"
        assert not gone[0]["fate"], "a fate was invented for someone who did not die"

        state, _ = s.api("state")
        assert state["threats"] == [], "a stranger inherited the last character's threats"
        assert state["clocks"] == [], "a stranger inherited the last character's clocks"
        assert set(state["faction_standing"].values()) == {0}, "reputation followed a new face"
        assert [b for b in state["arc"] if b["status"] == "active"][0]["act"] == 1, \
            "a new campaign started mid-arc"
        assert not s.sql("SELECT id FROM narrative_threads WHERE status='open'"), \
            "a stranger inherited the last character's story"
        assert not s.sql("SELECT id FROM npcs WHERE id LIKE 'late_%'"), \
            "a living retired character was buried as an NPC"


def test_succession_and_retirement_refuse_to_be_confused_for_each_other():
    with _Scratch() as s:
        early, code = s.api("create", "--origin", "clan_walker", "--name", "Fen",
                            "--successor", "--commit", "--fate", "bled out")
        assert code == 1 and early["ok"] is False and "alive" in early["error"]
        assert "--successor" in early["hint"]
        assert s.save("character") != "Fen", "a refused succession still replaced the character"

        lie, code = s.api("create", "--origin", "clan_walker", "--name", "Fen",
                          "--commit", "--epitaph", "Died bravely.")
        assert code == 1 and lie["ok"] is False, "an epitaph was accepted for a living person"


def test_a_successor_still_inherits_what_the_table_says_it_should():
    with _Scratch() as s:
        rep_before = dict(s.sql("SELECT id,player_rep FROM factions"))
        weights = dict(s.sql("SELECT id,weight FROM narrative_threads WHERE status='open'"))
        s.sql("UPDATE save SET value='0' WHERE key='hp'")
        made, code = s.api("create", "--origin", "clan_walker", "--name", "Fen",
                           "--successor", "--commit", "--fate", "bled out",
                           "--epitaph", "Shot a boy.")
        assert code == 0 and made["mode"] == "successor"
        rep_after = dict(s.sql("SELECT id,player_rep FROM factions"))
        for fac, was in rep_before.items():
            assert rep_after[fac] == int(was / 2), f"{fac} standing was not halved"
        after = dict(s.sql("SELECT id,weight FROM narrative_threads WHERE status='open'"))
        assert after and all(after[t] == max(1, w - 1) for t, w in weights.items()), \
            "open threads did not carry at reduced weight"
        assert s.sql("SELECT id FROM npcs WHERE id LIKE 'late_%'"), \
            "the dead character did not enter the world as an NPC"


# ------------------------------------------------------- lookup, the retrieval call

def test_lookup_can_see_the_traded_and_working_world():
    with _Scratch() as s:
        cask, code = s.api("lookup", "aether_cask")
        assert code == 0 and cask["total_hits"] > 0, "a trade good the world sells is invisible"
        assert cask["trade"], f"aether_cask is a trade good: {cask['sections_with_hits']}"

        bellows, _ = s.api("lookup", "bellows")
        assert bellows["work"], "a job people do all day is invisible to lookup"

        for query, section in (("wreck_ground", "salvage"), ("scour", "fauna"),
                               ("rebreather", "items"), ("ashflats", "regions")):
            found, _ = s.api("lookup", query)
            assert found[section], f"lookup '{query}' found nothing under '{section}'"

        # the sections it always had are untouched
        term, _ = s.api("lookup", "aetherite")
        for key in ("terms", "cities", "lore", "materials", "engineering", "tech",
                    "npcs", "history"):
            assert key in term, f"lookup lost its original section '{key}'"

        blank, code = s.api("lookup", "")
        assert code == 1 and blank["ok"] is False and blank["hint"]

        # bounded: a single letter matches nearly everything and must still come back capped
        wide, _ = s.api("lookup", "a", "--limit", "1")
        sections = [k for k in wide["sections_with_hits"] if isinstance(wide.get(k), list)]
        assert sections and all(len(wide[k]) <= 1 for k in sections), "--limit was not honoured"


# ------------------------------------------------------- the brief's budget contract

def test_brief_carries_every_open_thread_or_names_the_ones_it_could_not():
    with _Scratch() as s:
        for extra in ("t_extra_one", "t_extra_two"):
            s.sql("INSERT INTO narrative_threads(id,title,status,introduced_day,"
                  "last_touched_day,summary,next_beat,weight) VALUES(?,?,'open',1,1,?,?,1)",
                  (extra, extra, "A thread opened during play.",
                   "Something a later scene has to answer for."))
        total = len(s.sql("SELECT id FROM narrative_threads WHERE status='open'"))
        assert total > 4, "this test needs more open threads than the old fixed limit"

        wide, code = s.api("brief", "--budget", "8000")
        assert code == 0
        assert wide["budget"]["used_tokens"] < 8000, "the budget was not generous after all"
        assert len(wide["open_threads"]) == total, \
            f"a generous budget still dropped threads: {len(wide['open_threads'])} of {total}"
        assert not wide.get("omitted_for_size")

        tight, _ = s.api("brief", "--budget", "150")
        carried = len(tight["open_threads"])
        assert carried >= 1, "a scene was left with nothing to be about"
        if carried < total:
            assert tight["omitted_for_size"]["open_threads"] == total - carried, \
                "threads went missing without being reported"
            assert tight["omitted_note"]


# ------------------------------------------------------- the rig, and its tank

def test_a_rig_can_be_refuelled_without_being_reacquired():
    with _Scratch() as s:
        none_yet, code = s.api("rig", "--fuel", "20", "--commit")
        assert code == 1 and none_yet["ok"] is False and "acquire" in none_yet["hint"]

        s.api("rig", "--acquire", "dust_crawler", "--name", "the Kestrel", "--commit")
        s.sql("UPDATE vehicle_state SET fuel=4.0, hp=11, damage='rudder linkage' "
              "WHERE id='current'")

        preview, code = s.api("rig", "--fuel", "20")
        assert code == 0 and preview["refuelled"]["committed"] is False
        assert float(s.sql("SELECT fuel FROM vehicle_state")[0][0]) == 4.0, \
            "a refuelling preview filled the tank"

        done, code = s.api("rig", "--fuel", "20", "--commit")
        assert code == 0 and done["refuelled"]["after"] == 20.0
        assert done["rig"]["fuel"] == 20.0, "--fuel reported ok and changed nothing"
        assert done["rig"]["hp"] == 11 and done["rig"]["damage"] == "rudder linkage", \
            "refuelling quietly repaired the vehicle"

        bad, code = s.api("rig", "--fuel", "-2", "--commit")
        assert code == 1 and bad["ok"] is False


def test_fuel_left_after_a_journey_is_a_number_a_person_could_read():
    with _Scratch() as s:
        s.api("rig", "--acquire", "dust_crawler", "--name", "the Kestrel",
              "--fuel", "20", "--commit")
        s.api("travel", "--region", "ashflats", "--chart", "--commit")
        fuel = float(s.sql("SELECT fuel FROM vehicle_state")[0][0])
        assert fuel == round(fuel, 2), f"the tank holds {fuel}"
        blocked, _ = s.api("travel", "--region", "ashflats", "--chart", "--commit")
        if blocked.get("ok") is False:
            assert not re.search(r"\d\.\d{3,}", blocked["hint"]), \
                f"unrounded float in a refusal a player reads: {blocked['hint']}"


# ------------------------------------------------------- the player as a person

def test_the_living_character_can_own_property():
    with _Scratch() as s:
        who = s.save("character")
        refused, code = s.api("property", "--id", "prop_mile_rig17", "--transfer", "nobody",
                              "--owner-type", "person", "--why", "sale")
        assert code == 1 and refused["ok"] is False

        preview, code = s.api("property", "--id", "prop_mile_rig17", "--transfer", who,
                              "--owner-type", "person", "--why", "bought at the Silt Market")
        assert code == 0 and preview["ok"], f"the living character cannot own anything: {preview}"
        assert preview["transfer"]["to"]["is_player"] is True
        assert preview["committed"] is False
        assert s.sql("SELECT owner_id FROM properties WHERE id='prop_mile_rig17'")[0][0] != who

        done, code = s.api("property", "--id", "prop_mile_rig17", "--transfer", who,
                           "--owner-type", "person", "--why", "bought at the Silt Market",
                           "--commit")
        assert code == 0 and done["committed"]
        owner = s.sql("SELECT owner_id FROM properties WHERE id='prop_mile_rig17'")[0][0]
        assert s.sql("SELECT id FROM npcs WHERE id=?", (owner,)), \
            "the property points at an owner the world does not contain"


def test_a_new_character_is_a_person_the_world_can_name():
    with _Scratch() as s:
        s.api("create", "--origin", "clan_walker", "--name", "Fen", "--commit")
        registered = s.sql("SELECT id,name,status FROM npcs WHERE name='Fen'")
        assert registered and registered[0][2] == "alive", \
            "the living character is nowhere in the world's registry of people"
        moved, _ = s.api("state", "--location", "The Throat", "--commit")
        assert moved["ok"]
        loc = s.sql("SELECT loc_detail FROM npcs WHERE name='Fen'")[0][0]
        assert loc == "The Throat", "the character moved and their registered person did not"


# ------------------------------------------------------- blood loss comes back down

def test_treatment_takes_blood_loss_back_down():
    with _Scratch() as s:
        s.sql("DELETE FROM active_conditions")
        s.sql("UPDATE skill_ranks SET rank=20 WHERE skill='medicine'")
        first, _ = s.api("wound", "--location", "abdomen", "--mechanism", "gunshot", "--commit")
        second, _ = s.api("wound", "--location", "thigh", "--mechanism", "gunshot", "--commit")
        rates = sorted((first["wound"]["blood_rate"], second["wound"]["blood_rate"]))
        peak = int(s.save("blood_loss"))
        assert peak == sum(rates), "the wounds did not add up"

        for _ in range(12):                      # a natural 1 still fumbles; keep trying
            done, code = s.api("treat", "--commit")
            assert code == 0
            if done["committed"]:
                break
        assert done["committed"], "treatment never succeeded with rank 20 medicine"
        assert done["blood_loss"]["after"] < done["blood_loss"]["before"], \
            "a closed bleed left the shock track exactly where it was"
        assert int(s.save("blood_loss")) == done["blood_loss"]["after"]

        for _ in range(24):
            done, code = s.api("treat", "--commit")
            assert code == 0
            if done["committed"] and done["blood_loss"]["cleared"]:
                break
        assert done["blood_loss"]["cleared"], "the last wound closed and blood loss stayed"
        assert int(s.save("blood_loss")) == 0, \
            "nothing is bleeding and the shock track still reads a wound that is not there"
        assert not s.sql("SELECT id FROM active_wounds WHERE treated=0")


def test_a_failed_treatment_still_costs_and_still_reports_the_track():
    with _Scratch() as s:
        s.sql("DELETE FROM active_conditions")
        s.sql("UPDATE attributes SET score=1 WHERE attr='intelligence'")
        s.sql("UPDATE skill_ranks SET rank=0 WHERE skill='medicine'")
        hit, _ = s.api("wound", "--location", "abdomen", "--mechanism", "gunshot", "--commit")
        rate = hit["wound"]["blood_rate"]
        for _ in range(20):
            was = int(s.save("blood_loss"))
            attempt, code = s.api("treat", "--commit")
            assert code == 0
            if attempt["committed"]:
                s.sql("UPDATE active_wounds SET treated=0")
                continue
            assert attempt["blood_loss"]["before"] == was
            assert attempt["blood_loss"]["after"] == was + rate
            assert int(s.save("blood_loss")) == was + rate, "failed first aid was free"
            break
        else:
            raise AssertionError("the roll never failed; the retry cost went untested")


def test_every_rolling_command_prints_arithmetic_that_works():
    """`skill` and `attack` reported a `modifier` that was not what the die was added to.

    A game master reading `die 14, modifier +3` was told the roll came to 17 when the
    engine had used 10, because the sanity band and the survival penalties were listed
    somewhere else and never folded in. Every rolling command now answers to the same
    two keys, and both of them add up.
    """
    for call in (("resolve", "--skill", "gunplay", "--dc", "11"),
                 ("skill", "--skill", "gunplay", "--dc", "11"),
                 ("attack", "--zone", "throat", "--skill", "gunplay"),
                 ("roll", "--attr", "perception", "--dc", "11"),
                 ("shoot", "--weapon", "slug_revolver", "--distance", "8")):
        d, code = _api(*call)
        assert code == 0 and d["ok"], d
        assert "modifier_total" in d and "breakdown" in d, f"{call[0]} lacks the common keys"
        parts = sum(p["value"] for p in d["breakdown"])
        assert parts == d["modifier_total"], f"{call[0]}: {d['breakdown']} != {d['modifier_total']}"
        assert d["total"] == d["die"] + d["modifier_total"], \
            f"{call[0]}: {d['die']} + {d['modifier_total']} != {d['total']}"


def test_cover_degrades_at_the_rate_its_own_row_states():
    """A bulkhead says 'one integrity per three hits' and used to fail after eight.

    The engine subtracted a point per hit for every cover in the table, so the sentence
    the game master reads and the number the engine keeps disagreed by a factor of three.
    """
    with _Scratch() as s:
        taken, code = s.api("cover", "--take", "heavy_iron")
        assert code == 0 and taken["hits_per_integrity"] == 3, taken
        promised = taken["hits_it_will_still_absorb"]
        assert promised == taken["integrity"] * 3, taken
        last, hits = taken["integrity"], 0
        while hits < promised + 2:
            d, code = s.api("cover", "--hit", "1")
            assert code == 0, d
            hits += 1
            assert d["integrity_now"] <= last, d
            last = d["integrity_now"]
            if d["failed"]:
                break
        assert hits == promised, f"promised {promised} hits, failed after {hits}"

        # a crate loses a point to every hit, and must not inherit the bulkhead's rate
        crate, _ = s.api("cover", "--take", "wood_crate")
        assert crate["hits_per_integrity"] == 1, crate
        first, _ = s.api("cover", "--hit", "1")
        assert first["integrity_now"] == crate["integrity"] - 1, first


def test_a_shot_names_its_own_cause_and_finds_a_wound_that_matches_it():
    """The wound row is the anatomy; the weapon is the cause, and they used to disagree.

    A slug through the jaw came back as `skull_blunt` — a concussion, no bleed — because
    the jaw offered nothing else. Where the tables now hold a wound for the mechanism the
    engine must find it; where they do not, it must say so rather than let the game master
    narrate a bullet hole made by an aether-lance.
    """
    modelled = {"gunshot", "blade", "blunt"}
    seen = set()
    for weapon, mechanism in (("slug_rifle", "gunshot"), ("cudgel", "blunt"),
                              ("salvage_blade", "blade"), ("aether_lance", "fire/aether")):
        for _ in range(30):
            d, code = _api("shoot", "--weapon", weapon, "--distance", "1")
            assert code == 0, d
            if not d.get("wound"):
                continue
            cause = d["cause"]
            assert cause["weapon_delivers"] == mechanism, cause
            assert cause["exact"] == (d["wound"]["mechanism"] in (mechanism, "any")), cause
            if mechanism in modelled:
                assert cause["exact"], \
                    f"{weapon} at {d['hit_location']['id']} gave {d['wound']['id']} " \
                    f"({d['wound']['mechanism']})"
            elif not cause["exact"]:
                assert "note" in cause, cause
            seen.add(mechanism)
    assert seen == {"gunshot", "blunt", "blade", "fire/aether"}, seen


def test_every_structure_a_shot_can_find_answers_every_weapon_in_the_world():
    """The wound library must reach every structure the hit table can land on.

    Nine structures had a single hint whose mechanism no firearm could match, so a third
    of the anatomy answered gunfire with knife and club wounds.
    """
    con = __import__("sqlite3").connect(os.path.join(ROOT, "db", "wandering_age.db"))
    con.row_factory = __import__("sqlite3").Row
    subs = {r["id"]: dict(r) for r in con.execute("SELECT * FROM sub_locations")}
    wounds = {r["id"]: dict(r) for r in con.execute("SELECT * FROM wounds")}
    mechanisms = {"ballistic": "gunshot", "blunt": "blunt", "cutting": "blade",
                  "cleaving": "blade", "impaling": "blade", "hooking": "blade"}
    armed = {mechanisms[r["damage_type"]] for r in con.execute("SELECT damage_type FROM weapons")
             if r["damage_type"] in mechanisms}
    reachable = {r[0] for r in con.execute("SELECT DISTINCT sub_location FROM hit_distribution")}
    con.close()
    for sub_id in sorted(reachable):
        hints = [h.strip() for h in (subs[sub_id]["wound_hint"] or "").split("/") if h.strip()]
        unknown = [h for h in hints if h not in wounds]
        assert not unknown, f"{sub_id} hints at wounds that do not exist: {unknown}"
        offered = {wounds[h]["mechanism"] for h in hints}
        if "any" in offered:
            continue
        missing = sorted(armed - offered)
        assert not missing, f"{sub_id} offers nothing for {missing}; hints {hints}"


def test_a_fresh_build_reproduces_the_committed_campaign_state():
    """The dump is the version-controlled truth, so a build from it must be the database.

    `day_hours` existed in the shipped database and in no INSERT, so `build.py --from-dump`
    produced a world six hours away from the one the repository claimed to ship, and the
    committed context pack flipped between the two depending on which had been run last.
    """
    import re
    con = __import__("sqlite3").connect(os.path.join(ROOT, "db", "wandering_age.db"))
    live = dict(con.execute("SELECT key, value FROM save"))
    con.close()
    dump_text = open(os.path.join(ROOT, "db", "wandering_age.sql"), encoding="utf-8").read()
    dumped = {k.strip("'"): v.strip("'") for k, v in
              re.findall(r'INSERT INTO "save" VALUES\((.*?),(.*?)\);', dump_text)}
    missing = sorted(set(live) - set(dumped))
    assert not missing, f"the database carries save state no INSERT restores: {missing}"
    differing = {k: (dumped[k], live[k]) for k in live if live[k] != dumped[k]}
    assert not differing, f"the dump and the database disagree: {differing}"


def test_a_fight_knows_who_is_still_standing():
    """`shoot` resolved wounds against a target with no sheet, so hit points, armour,
    morale and tactics were decoration and the game master tracked the fight in prose."""
    with _Scratch() as s:
        s.sql("UPDATE save SET value='300' WHERE key='hp'")
        empty, code = s.api("foe")
        assert code == 0 and not empty["fighters"], empty
        band, code = s.api("foe", "--add", "clan_reaver", "--count", "3", "--leader")
        assert code == 0 and len(band["fighters"]) == 3, band
        assert band["standing"] == 3 and not band["morale_broken"], band
        leader = [f for f in band["fighters"] if f["leader"]][0]
        assert leader["hp"] == leader["hp_max"] == 16, leader
        # outnumbering is the same arithmetic `group` reports, read off who is actually up
        assert band["defence_modifier"] == s.api("group", "--enemies", "3")[0]["defence_modifier"]

        hurt, code = s.api("foe", "--damage", "10", "--to", leader["id"])
        assert code == 0 and hurt["hit"]["hp_after"] == 6, hurt
        assert "at_half_strength" in hurt["hit"], "the tactics that say when a band runs never fired"
        assert not hurt["morale_broken"], "a wounded leader is not a broken band"

        down, _ = s.api("foe", "--damage", "99", "--to", leader["id"])
        assert down["hit"]["state"] == "down" and down["hit"]["hp_after"] == 0, down
        assert down["leader_down"] and down["morale_broken"], down
        assert down["standing"] == 2, down

        cleared, _ = s.api("foe", "--clear")
        assert cleared["cleared"] == 3, cleared
        assert not s.api("foe")[0]["fighters"]


def test_a_shot_spends_its_own_damage_on_the_one_it_hit():
    """The engine rolled the damage and knows what the armour stopped; naming who was
    shot is the whole of it, and the game master never re-enters the number."""
    with _Scratch() as s:
        s.sql("UPDATE save SET value='300' WHERE key='hp'")
        s.sql("UPDATE save SET value='90' WHERE key='sanity'")
        s.sql("DELETE FROM active_conditions")
        s.api("foe", "--add", "gleaner", "--name", "the sorter")
        foe_id = s.api("foe")[0]["fighters"][0]["id"]
        for _ in range(40):
            preview, code = s.api("shoot", "--weapon", "slug_rifle", "--distance", "10",
                                  "--at", foe_id)
            assert code == 0, preview
            if preview.get("outcome") != "hit":
                continue
            effect = preview["target_effect"]
            assert effect["applied"] is False, "a preview must not spend damage"
            assert effect["damage"] == preview["trauma"]["tissue_damage"], effect
            assert int(s.sql("SELECT hp FROM combatants WHERE id=?", (foe_id,))[0][0]) \
                == effect["hp_before"], "the preview wrote to the sheet"
            break
        else:
            raise AssertionError("no shot ever landed, so nothing was tested")

        before = int(s.sql("SELECT hp FROM combatants WHERE id=?", (foe_id,))[0][0])
        for _ in range(40):
            shot, _ = s.api("shoot", "--weapon", "slug_rifle", "--distance", "10",
                            "--at", foe_id, "--commit")
            if shot.get("outcome") != "hit":
                continue
            effect = shot["target_effect"]
            assert effect["applied"] is True, effect
            now = int(s.sql("SELECT hp FROM combatants WHERE id=?", (foe_id,))[0][0])
            assert now == effect["hp_after"] == max(0, before - effect["damage"]), (effect, now)
            break
        else:
            raise AssertionError("no committed shot ever landed")


def test_a_shift_can_actually_be_worked():
    """`work` listed a bellows shift's skill, DC, pay, hours and risk and gave no way to
    take it, so the whole ordinary economy was reading material."""
    with _Scratch() as s:
        s.sql("UPDATE save SET value='120' WHERE key='hp'")
        s.sql("DELETE FROM active_conditions")
        catalogue, code = s.api("work")
        assert code == 0 and catalogue["count"] > 0 and "take" in catalogue

        omega_before = int(s.save("omega"))
        preview, code = s.api("work", "--take", "bellows")
        assert code == 0 and preview["work"]["id"] == "bellows", preview
        assert preview["total"] == preview["die"] + preview["modifier_total"], preview
        assert sum(p["value"] for p in preview["breakdown"]) == preview["modifier_total"]
        assert preview["hours"] == 10.0 and preview["committed"] is False
        assert int(s.save("omega")) == omega_before, "a preview paid the character"

        awake_before = float(s.save("hours_awake"))
        worked, code = s.api("work", "--take", "bellows", "--commit")
        assert code == 0 and worked["committed"], worked
        assert worked["progression"]["committed"], "a worked shift is practice"
        # the hours are the point of a shift and they cost what any other hours cost
        assert float(s.save("hours_awake")) == awake_before + 10.0, s.save("hours_awake")
        earned = worked["pay"]["earned"]
        assert int(s.save("omega")) == omega_before + earned, (omega_before, earned)
        if worked["outcome"] in ("success", "critical"):
            assert earned > 0, worked["pay"]
        else:
            assert earned == 0, "a shift that goes wrong does not pay"
            # a low-risk shift going wrong is a setback, not an injury; only a consequence
            # the risk column made bodily hands the game master a wound to resolve
            consequence = worked["consequence"]
            assert consequence["severity"] in ("none", "setback", "serious", "potentially_fatal")
            if consequence["level"] >= 2:
                assert consequence["required_followup"], consequence


def test_a_corpse_does_not_clock_on():
    with _Scratch() as s:
        s.sql("UPDATE save SET value='0' WHERE key='hp'")
        refused, code = s.api("work", "--take", "bellows", "--commit")
        assert code == 1 and not refused["ok"] and "zero hit points" in refused["error"]
        listed, code = s.api("work")
        assert code == 0 and listed["ok"], "the catalogue must stay readable"


def test_every_household_can_act_and_none_is_told_it_moved_when_it_did_not():
    """Who acted and what happened to them were both `day % k`, so the two aliased: the
    Drail family, one adult and three dependents at pressure 73, was the most desperate
    household in the world and could never act on any day of any campaign."""
    with _Scratch() as s:
        s.sql("UPDATE save SET value='400' WHERE key='hp'")
        s.sql("DELETE FROM active_conditions")
        start = {r[0]: r[1] for r in s.sql("SELECT surname,pressure FROM households")}
        moved, false_reports = set(), []
        for _ in range(12):
            s.sql("UPDATE save SET value='400' WHERE key='hp'")
            d, code = s.api("elapse", "--hours", "120", "--commit")
            assert code == 0, d
            for event in d["society_events"]:
                moved.add(event["actor"])
                m = re.search(r"(\d+) -> (\d+)", event["consequence"])
                if m and m.group(1) == m.group(2):
                    false_reports.append(event)
        assert not false_reports, f"reported a change that did not happen: {false_reports[:2]}"
        end = {r[0]: r[1] for r in s.sql("SELECT surname,pressure FROM households")}
        still = sorted(k for k in start if start[k] == end[k])
        assert not still, f"households that never moved in sixty days: {still}"
        for surname in start:
            assert surname in moved, f"{surname} never appeared in society_events"


def test_a_person_keeps_what_was_written_about_them():
    """A week of elapsed time replaced authored characterisation with a template, and
    every later week replaced the previous replacement."""
    with _Scratch() as s:
        s.sql("UPDATE save SET value='400' WHERE key='hp'")
        s.sql("DELETE FROM active_conditions")
        authored = {r[0]: r[1] for r in s.sql("SELECT npc,insight FROM npc_development")}
        assert authored, "nothing to test"
        for _ in range(10):
            s.sql("UPDATE save SET value='400' WHERE key='hp'")
            s.api("elapse", "--hours", "168", "--commit")
        grown = {r[0]: r[1] for r in s.sql("SELECT npc,insight FROM npc_development")}
        for npc, original in authored.items():
            assert grown[npc].startswith(original), \
                f"{npc}'s authored insight was destroyed: {grown[npc][:90]}"
            parts = grown[npc].split(" | ")
            assert len(parts) == len(set(parts)), f"{npc} concluded the same thing twice"
            assert len(parts) <= 4, f"{npc} is carrying {len(parts)} sentences into a brief"


def test_a_city_hunger_moves_and_returns_to_what_the_city_is():
    """Nothing ever wrote this number, and both households and political bodies read it."""
    with _Scratch() as s:
        s.sql("UPDATE save SET value='400' WHERE key='hp'")
        s.sql("DELETE FROM active_conditions")
        appetites = {r[0]: r[1] for r in s.sql("SELECT city,appetite FROM city_state")}
        assert all(v is not None for v in appetites.values()), appetites
        for _ in range(24):
            s.sql("UPDATE save SET value='400' WHERE key='hp'")
            s.api("elapse", "--hours", "240", "--commit")
        settled = {r[0]: r[1] for r in s.sql("SELECT city,hunger FROM city_state")}
        for city, hunger in settled.items():
            assert hunger == appetites[city], \
                f"{city} settled at {hunger}, not its appetite {appetites[city]}"
        # a hunt that completes is over, and does not resolve as a fresh arrival forever
        for city, hunting in s.sql("SELECT city,hunting FROM city_state WHERE hunting IS NOT NULL"):
            contact = s.sql("SELECT days_to_contact FROM city_state WHERE city=?", (city,))[0][0]
            if re.match(r"\s*0\s*days?\b", contact or ""):
                assert "consumed" in hunting.lower(), f"{city} is permanently arriving: {hunting}"


def test_every_place_with_a_society_can_be_shopped_in():
    """Siltmarket's whole identity is being a market; it had nothing for sale, and the
    JSON API never read the markets table at all."""
    con = __import__("sqlite3").connect(os.path.join(ROOT, "db", "wandering_age.db"))
    places = {r[0] for r in con.execute("SELECT DISTINCT place FROM households")}
    places |= {r[0] for r in con.execute("SELECT DISTINCT place FROM businesses")}
    priced = {r[0] for r in con.execute("SELECT key FROM prices")}
    con.close()
    for place in sorted(places):
        d, code = _api("city", place)
        assert code == 0 and d["ok"], d
        assert d["market"], f"{place} has a society and nothing for sale"
        assert d["services"], f"{place} has a society and offers a traveller no service"
        for stall in d["market"]:
            assert stall["item"] in priced, \
                f"{place} sells {stall['item']} at x{stall['price_mod']} of no stated price"
            assert stall["standard_price"], stall


def _campaign_state():
    """Every save key of the shipped campaign, so a test that plays on it is caught."""
    con = connect()
    try:
        return dict(con.execute("SELECT key, value FROM save"))
    finally:
        con.close()


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    # One test used to commit six hours onto the shipped campaign and restore four keys
    # by hand. Running the suite must not age the character; naming the test that does is
    # the only way that stays true.
    campaign = _campaign_state()
    for name, fn in fns:
        try:
            fn()
            print(f"  PASS  {name}")
        except AssertionError as ex:
            print(f"  FAIL  {name}: {ex}")
            failed += 1
        after = _campaign_state()
        moved = {k: (campaign.get(k), v) for k, v in after.items() if campaign.get(k) != v}
        if moved:
            print(f"  FAIL  {name}: played on the shipped campaign instead of a copy: {moved}")
            failed += 1
            campaign = after
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
