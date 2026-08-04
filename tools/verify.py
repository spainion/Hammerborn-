#!/usr/bin/env python3
"""
verify.py - run every step of .github/workflows/ci.yml locally, in order.

  python3 wa verify            run the whole workflow
  python3 wa verify --list     show the steps without running them
  python3 wa verify --keep-going
                               run every step even after one fails

The steps are read out of the workflow file rather than duplicated here, so the
local run and the hosted one cannot drift apart. Steps that are `uses:` actions
(checkout, setup-python) have no local equivalent and are reported as skipped.

Exit code 0 means every step passed. This is the same guarantee the `verify`
workflow is meant to give, available without a hosted runner.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "ci.yml")


class Unparsed(Exception):
    """The workflow said something this reader does not understand."""


def parse_steps(path):
    """Pull (name, run, uses) out of the workflow's steps, in order.

    Deliberately strict: anything unrecognised raises rather than being skipped,
    because a verifier that quietly drops steps reports success it did not earn.
    """
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    steps, i, in_steps, step_indent = [], 0, False, None
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not in_steps:
            if stripped == "steps:":
                in_steps = True
            i += 1
            continue
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        indent = len(line) - len(line.lstrip())
        if step_indent is None and stripped.startswith("- "):
            step_indent = indent
        # a new job or a dedent out of the steps list ends this block
        if step_indent is not None and indent < step_indent:
            in_steps = False
            step_indent = None
            continue
        if not stripped.startswith("- "):
            raise Unparsed(f"line {i + 1}: expected a step, got {line!r}")

        step = {"name": None, "run": None, "uses": None}
        key_indent = indent + 2
        first = stripped[2:]
        body = [(key_indent, first)]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if not nxt.strip():
                i += 1
                continue
            nxt_indent = len(nxt) - len(nxt.lstrip())
            if nxt_indent < key_indent or (nxt_indent == indent and nxt.strip().startswith("- ")):
                break
            body.append((nxt_indent, nxt[key_indent:] if nxt_indent >= key_indent else nxt.strip()))
            i += 1

        j = 0
        while j < len(body):
            _, text = body[j]
            if text.startswith("name:"):
                step["name"] = text[len("name:"):].strip().strip("'\"")
            elif text.startswith("uses:"):
                step["uses"] = text[len("uses:"):].strip()
            elif text.startswith("run:"):
                rest = text[len("run:"):].strip()
                if rest == "|" or rest == ">":
                    block, j = [], j + 1
                    while j < len(body):
                        raw = body[j][1]
                        if raw and not raw.startswith("  ") and not raw.startswith("\t"):
                            break
                        block.append(raw[2:] if raw.startswith("  ") else raw)
                        j += 1
                    step["run"] = "\n".join(block).rstrip()
                    continue
                step["run"] = rest
            j += 1

        if not step["run"] and not step["uses"]:
            raise Unparsed(f"step {step['name']!r} has neither run: nor uses:")
        steps.append(step)
    if not steps:
        raise Unparsed("no steps found in the workflow")
    return steps


def main(argv):
    workflow = WORKFLOW
    if "--workflow" in argv:
        workflow = argv[argv.index("--workflow") + 1]
    try:
        steps = parse_steps(workflow)
    except (OSError, Unparsed) as ex:
        print(f"cannot read {workflow}: {ex}", file=sys.stderr)
        return 2

    runnable = [s for s in steps if s["run"]]
    skipped = [s for s in steps if not s["run"]]

    if "--list" in argv:
        print(f"{len(steps)} step(s) in {os.path.relpath(workflow, ROOT)}\n")
        for s in steps:
            label = s["name"] or s["uses"]
            print(f"  {'run ' if s['run'] else 'skip'}  {label}")
        return 0

    keep_going = "--keep-going" in argv
    runner_temp = tempfile.mkdtemp(prefix="wa_verify_")
    env = dict(os.environ, RUNNER_TEMP=runner_temp, CI="true",
               PYTHONPATH=os.path.join(ROOT, "src") + os.pathsep + os.environ.get("PYTHONPATH", ""))
    # a local run must not inherit a scratch database from the shell that started it
    env.pop("WANDERING_AGE_DB", None)

    print(f"VERIFY - {len(runnable)} step(s) from {os.path.relpath(workflow, ROOT)}")
    if skipped:
        print(f"         {len(skipped)} action step(s) skipped: "
              + ", ".join(s["uses"] for s in skipped))
    print("=" * 70)

    failures, results = [], []
    for number, step in enumerate(runnable, 1):
        label = step["name"] or step["run"].splitlines()[0][:50]
        print(f"\n[{number}/{len(runnable)}] {label}")
        started = time.monotonic()
        proc = subprocess.run(["bash", "-euo", "pipefail", "-c", step["run"]],
                              cwd=ROOT, env=env, capture_output=True, text=True)
        took = time.monotonic() - started
        if proc.returncode == 0:
            print(f"         ok   ({took:.1f}s)")
            results.append((label, True, took))
            continue
        results.append((label, False, took))
        failures.append(label)
        print(f"         FAILED (exit {proc.returncode}, {took:.1f}s)")
        tail = (proc.stdout or "").strip().splitlines()[-15:]
        err = (proc.stderr or "").strip().splitlines()[-15:]
        for out_line in tail:
            print(f"           | {out_line}")
        for err_line in err:
            print(f"           ! {err_line}")
        if not keep_going:
            break

    print("\n" + "=" * 70)
    ran = len(results)
    passed = sum(1 for _, good, _ in results if good)
    total_time = sum(t for _, _, t in results)
    print(f"{passed}/{ran} step(s) passed in {total_time:.1f}s")
    if failures:
        print("\nFAILED:")
        for label in failures:
            print(f"  - {label}")
        if not keep_going and ran < len(runnable):
            print(f"\n{len(runnable) - ran} step(s) not reached; "
                  f"pass --keep-going to run them anyway.")
        return 1
    if ran < len(runnable):
        print(f"\n{len(runnable) - ran} step(s) not reached.")
        return 1
    print("\nEvery workflow step passed locally.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
