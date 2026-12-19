#!/usr/bin/env python3
"""CI's whole-suite run, held to the suite (docs/self-hosting.md §6.36, the
owner's decision of 2026-12-19).

    scripts/ci/coverage.py plan
        The plan alone, before a runner is spent: every gate
        `scripts/allgates.sh --list` prints is in exactly one shard of
        scripts/ci/shards.txt, or in scripts/ci/notrun.txt with its reason,
        never both; clidiff's slices partition its sections; every name is a
        gate's. Prints the shard matrix as JSON on its last line.

    scripts/ci/coverage.py collect <dir> [--elf <result>]
        <dir> holds each shard's results.txt (and logs/clidiff.log for a
        clidiff slice) in a directory of its own, and collect/results.txt,
        the collect job's sitefacts and site. Fails unless every gate appears
        exactly once with PASS -- litter once in every shard, clidiff once in
        every slice, each slice's log naming the sections the plan gave it --
        or is allgates' EXPECTED_FAIL and failed, or is in notrun.txt: a
        `none` gate saying NOT RUN, an `elf.yml` gate covered by that
        workflow's summary, whose result --elf gives.

Counted from the results, never from the plan: a shard that left no results
is a failure, and a run that checked nothing cannot pass.
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RESULT = re.compile(r"^(\S+)\s+(PASS|FAIL|NOT RUN|EXPECTED FAIL|UNEXPECTED PASS)\b(.*)$")
PER_SHARD = {"litter"}          # every shard runs it
IN_COLLECT = {"sitefacts", "site"}  # the collect job runs them


def gates():
    out = subprocess.run([os.path.join(ROOT, "scripts/allgates.sh"), "--list"], capture_output=True, text=True, cwd=ROOT)
    names = out.stdout.split()
    if out.returncode != 0 or len(names) < 200:
        sys.exit(f"error: scripts/allgates.sh --list gave {len(names)} names (exit {out.returncode})")
    if len(set(names)) != len(names):
        sys.exit("error: scripts/allgates.sh --list names a gate twice")
    return names


def expected_fail():
    text = open(os.path.join(ROOT, "scripts/allgates.sh")).read()
    m = re.search(r"^EXPECTED_FAIL=\(([^)]*)\)", text, re.M)
    return set(m.group(1).split()) if m else set()


def clidiff_sections():
    m = re.search(r"^ALL=([a-z,]+)$", open(os.path.join(ROOT, "scripts/clidiff.sh")).read(), re.M)
    return m.group(1).split(",")


def shards():
    out = []
    for line in open(os.path.join(ROOT, "scripts/ci/shards.txt")):
        line = line.split("#", 1)[0].split()
        if line:
            out.append((line[0], line[1].split(","), line[2:]))
    return out


def notrun():
    out = {}
    for line in open(os.path.join(ROOT, "scripts/ci/notrun.txt")):
        if line.startswith("#") or not line.strip():
            continue
        name, where, why = line.rstrip("\n").split(" ", 2)
        if where not in ("none", "elf.yml"):
            sys.exit(f"error: scripts/ci/notrun.txt: {name}: where is {where!r}, not none or elf.yml")
        if name in out:
            sys.exit(f"error: scripts/ci/notrun.txt names {name} twice")
        out[name] = (where, why)
    return out


# The scripts the workflows start by path: one committed without its
# executable bit stopped all 27 shards of the first run at their first step.
EXECUTED = ["scripts/ci/oracles.sh", "scripts/ci/shard.sh", "scripts/ci/coverage.py", "scripts/allgates.sh",
            "scripts/rustfinal.sh", "scripts/stage2_build.sh", "scripts/elfci.sh"]


def plan():
    names = gates()
    known = set(names)
    nr = notrun()
    errors = []
    for f in EXECUTED:
        if not os.access(os.path.join(ROOT, f), os.X_OK):
            errors.append(f"{f} is not executable, and a workflow runs it by path")
    seen = {}
    slices = []
    for shard, profiles, gs in shards():
        if not gs:
            errors.append(f"shard {shard} runs no gate")
        for g in gs:
            if g.startswith("clidiff:"):
                slices.append((shard, g[len("clidiff:"):].split(",")))
                g = "clidiff"
                if g in seen and seen[g] == shard:
                    errors.append(f"shard {shard} has two clidiff slices")
                seen.setdefault(g, shard)
                continue
            if g not in known:
                errors.append(f"shard {shard}: {g} is not a gate allgates runs")
            elif g in PER_SHARD or g in IN_COLLECT:
                errors.append(f"shard {shard}: {g} is run by every shard or by the collect job, not named")
            elif g == "clidiff":
                errors.append(f"shard {shard}: clidiff is run in slices, clidiff:<sections>")
            elif g in seen:
                errors.append(f"{g} is in shards {seen[g]} and {shard}")
            else:
                seen[g] = shard
    want = clidiff_sections()
    got = [s for _, secs in slices for s in secs]
    for s in want:
        if got.count(s) != 1:
            errors.append(f"clidiff's section {s} is in {got.count(s)} slices, not one")
    for s in set(got) - set(want):
        errors.append(f"clidiff has no section {s}")
    for g, (where, _) in nr.items():
        if g not in known:
            errors.append(f"scripts/ci/notrun.txt: {g} is not a gate allgates runs")
        elif where == "elf.yml" and g in seen:
            errors.append(f"{g} is run by elf.yml and by shard {seen[g]}")
        elif where == "none" and g not in seen:
            errors.append(f"{g} is not run anywhere: a `none` gate is still run in a shard, to say NOT RUN")
    for g in names:
        if g in PER_SHARD or g in IN_COLLECT or g in seen:
            continue
        if nr.get(g, ("", ""))[0] != "elf.yml":
            errors.append(f"{g} is in no shard and not in scripts/ci/notrun.txt")
    if errors:
        print("\n".join("error: " + e for e in errors))
        sys.exit(1)
    matrix = [{"shard": s, "profiles": ",".join(p)} for s, p, _ in shards()]
    covered = len([g for g in names if g in seen]) + len(PER_SHARD) + len(IN_COLLECT)
    print(f"plan: {len(names)} gates; {len(seen) - 1} in one shard each, clidiff in {len(slices)} slices,"
          f" {len(PER_SHARD)} in every shard, {len(IN_COLLECT)} in the collect job,"
          f" {len([g for g, (w, _) in nr.items() if w == 'elf.yml'])} by elf.yml; {len(matrix)} shards")
    assert covered + len([g for g, (w, _) in nr.items() if w == "elf.yml"]) == len(names), "the plan's count"
    print(json.dumps(matrix))


def read_results(path):
    out = []
    header = {}
    for line in open(path, errors="replace"):
        line = line.rstrip("\n")
        if line.startswith("shard: "):
            header["shard"] = line[len("shard: "):]
        elif line.startswith("clidiff sections: "):
            header["sections"] = line[len("clidiff sections: "):]
        m = RESULT.match(line)
        if m:
            out.append((m.group(1), m.group(2), m.group(3).strip()))
    return header, out


def collect(base, elf_result):
    names = gates()
    nr = notrun()
    xfail = expected_fail()
    plan_shards = {s: gs for s, _, gs in shards()}
    errors = []
    results = {}        # gate -> [(shard, status, note)]
    shard_seen = set()
    for path in sorted(glob.glob(os.path.join(base, "*", "results.txt"))):
        header, rows = read_results(path)
        shard = header.get("shard")
        if shard == "collect":
            pass
        elif shard not in plan_shards:
            errors.append(f"{path}: no shard of the plan ({shard})")
            continue
        elif shard in shard_seen:
            errors.append(f"shard {shard} left results twice")
            continue
        shard_seen.add(shard)
        for g, status, note in rows:
            results.setdefault(g, []).append((shard, status, note))
        if shard == "collect":
            continue
        planned = plan_shards[shard]
        sl = [g for g in planned if g.startswith("clidiff:")]
        if sl:
            want = sl[0][len("clidiff:"):]
            if header.get("sections") != want:
                errors.append(f"shard {shard}: its results name the clidiff slice {header.get('sections')}, the plan {want}")
            log = os.path.join(os.path.dirname(path), "logs", "clidiff.log")
            said = None
            if os.path.exists(log):
                for line in open(log, errors="replace"):
                    if line.startswith("sections: "):
                        said = line.strip()[len("sections: "):]
                        break
            if said != want:
                errors.append(f"shard {shard}: clidiff's log says it ran the sections {said}, the plan {want}")
        ran = {g for g, _, _ in rows}
        for g in planned:
            g = "clidiff" if g.startswith("clidiff:") else g
            if g not in ran:
                errors.append(f"shard {shard}: {g} has no result line")
        if "litter" not in ran:
            errors.append(f"shard {shard}: litter has no result line")
    for s in plan_shards:
        if s not in shard_seen:
            errors.append(f"shard {s} left no results")
    if "collect" not in shard_seen:
        errors.append("the collect job's sitefacts and site left no results")
    passed = []
    xfailed = []
    notran = []
    elsewhere = []
    nslices = len([1 for gs in plan_shards.values() for g in gs if g.startswith("clidiff:")])
    for g in names:
        rows = results.get(g, [])
        where = nr.get(g, (None, None))[0]
        if g in PER_SHARD:
            want = len(plan_shards)
        elif g == "clidiff":
            want = nslices
        elif where == "elf.yml":
            want = 0
        else:
            want = 1
        if len(rows) != want:
            errors.append(f"{g}: {len(rows)} result lines, not {want}")
        if where == "elf.yml":
            if elf_result != "success":
                errors.append(f"{g}: run by elf.yml, whose summary is {elf_result or 'unknown'}")
            else:
                elsewhere.append(g)
            continue
        bad = [r for r in rows if r[1] != "PASS"]
        if not rows:
            continue
        if where == "none":
            if all(r[1] == "NOT RUN" for r in rows):
                notran.append(g)
            elif any(r[1] == "PASS" for r in rows):
                errors.append(f"{g}: passed, and scripts/ci/notrun.txt says CI cannot run it -- take it off the list")
            else:
                errors.append(f"{g}: {', '.join(f'{r[1]} in {r[0]}' for r in bad)}")
        elif g in xfail and all(r[1] == "EXPECTED FAIL" for r in rows):
            xfailed.append(g)
        elif bad:
            errors.append(f"{g}: {', '.join(f'{r[1]} in {r[0]} {r[2][:120]}' for r in bad)}")
        else:
            passed.append(g)
    for g in results:
        if g not in names:
            errors.append(f"{g}: a result line for no gate allgates runs")
    print(f"coverage: {len(names)} gates   passed: {len(passed)}   expected to fail: {len(xfailed)}"
          f"   not run on CI: {len(notran)}   run by elf.yml: {len(elsewhere)}   shards: {len(shard_seen & set(plan_shards))} of {len(plan_shards)}")
    for g in xfailed:
        print(f"  expected to fail, and failed: {g}")
    for g in notran:
        print(f"  not run on CI: {g} -- {nr[g][1]}")
    for g in elsewhere:
        print(f"  run by elf.yml: {g}")
    if errors:
        print(f"{len(errors)} error(s):")
        print("\n".join("  " + e for e in errors))
        sys.exit(1)
    if len(passed) + len(xfailed) + len(notran) + len(elsewhere) != len(names):
        sys.exit("error: the counts do not add up to the suite")
    print("every gate of the suite is accounted for")


if __name__ == "__main__":
    if sys.argv[1:2] == ["plan"]:
        plan()
    elif sys.argv[1:2] == ["collect"] and len(sys.argv) >= 3:
        elf = None
        if "--elf" in sys.argv:
            elf = sys.argv[sys.argv.index("--elf") + 1]
        collect(sys.argv[2], elf)
    else:
        sys.exit(__doc__)
