#!/usr/bin/env python3
"""CI's whole-suite run, held to the suite (docs/self-hosting.md §6.36, the
owner's decision of 2026-12-19).

    scripts/ci/coverage.py plan
        The plan alone, before a runner is spent: every gate
        `scripts/allgates.sh --list` prints is in exactly one shard of
        scripts/ci/shards.txt, or in scripts/ci/notrun.txt with its reason,
        never both; clidiff's slices partition its sections, and
        clicontrols' parts are k/n for every k once; every name is a
        gate's, every profile one there is; and every gate that needs a
        profile (NEEDS) is in a shard that has it. Prints `matrix: ` and the
        shard matrix as JSON, each shard with the runner, the Xcode and the
        kit and stage-2 artifacts its profiles give it (RUNNERS), and
        `toolchains: ` and the kits and stage-2 commands to build, as JSON.

    scripts/ci/coverage.py leaves <shard>
        The leaf oracle gates of one shard, one a line: in a shard with the
        `oracles` profile, every gate but the fuzzers and NOT_ORACLE.

    scripts/ci/coverage.py samefail <log> <log> [<path>...]
        Exit 0 when two logs of one gate say the same, temporary paths and
        the <path>s given (the two commands) taken out; else exit 1, with
        the first line that differs. scripts/ci/shard.sh's drift reruns.

    scripts/ci/coverage.py collect <dir> [--elf <result>] [--accept-drift]
        <dir> holds each shard's results.txt (and logs/clidiff.log for a
        clidiff slice) in a directory of its own, and collect/results.txt,
        the collect job's sitefacts and site. Fails unless every gate appears
        exactly once with PASS -- litter once in every shard, clidiff once in
        every slice and clicontrols once in every part, each one's log naming
        the sections or the part the plan gave it --
        or is allgates' EXPECTED_FAIL and failed, or is in notrun.txt: a
        `none` gate saying NOT RUN, an `elf.yml` gate covered by that
        workflow's summary, whose result --elf gives. A leaf oracle gate
        that failed, and failed the same with GRASM= the Rust reference's
        grasm on the same runner (its shard's `drift:` line), is oracle
        drift (the owner's rule of 2026-12-10): listed by name, apart, never
        counted as passed -- and the run still fails on it unless
        --accept-drift says otherwise. A shard whose profile pins the linker
        must say in its header that it ran with that ld and SDK.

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
DRIFT = re.compile(r"^(not drift|drift): (\S+)\s*(.*)$")
HEADER = re.compile(r"^(shard|clidiff sections|clicontrols part|ld|sdk): (.*)$")

# The profiles of scripts/ci/shards.txt; scripts/ci/oracles.sh installs
# what the first four name, and a misspelt one would install nothing.
PROFILES = {"base", "llvm", "sysroot", "oracles", "ld1115"}

# Where a shard runs. Every shard runs on macos-latest with its image's
# Xcode, but for a profile here (docs/self-hosting.md §6.36):
#
#   ld1115  macos-15 with Xcode 16.2 selected: ld-1115.7.3 and SDK 15.2,
#           the linker whose layout compiler/link follows byte for byte, and
#           this repository's Mac's. macos-latest's Xcode 26.6 has ld-1267 and
#           SDK 26.5, against which none of linkdiff_x64's 328 links were the
#           same bytes in the second whole run (run 50531784015); no image of
#           macOS 26 carries an Xcode 16 (runner-images' macos-26-arm64
#           readme: 26.0.1 to 26.6), and macos-15's carries 16.0 to 16.4.
#           Its kit and stage 2 are built there too: the kit's two
#           executables are recorded per linker and SDK
#           (scripts/lib/rust-final.sha256), so the macos-latest kit is not
#           the reference under ld-1115.7.3, and a stage 2 linked against SDK
#           26.5 asks for macOS 26.5 and does not start on macOS 15.
DEFAULT_RUNNER = {"runs_on": "macos-latest", "xcode": "", "ld": "", "sdk": "",
                  "kit": "rust-final", "stage2": "stage2-cmd"}
RUNNERS = {
    "ld1115": {"runs_on": "macos-15", "xcode": "/Applications/Xcode_16.2.app", "ld": "1115.7.3", "sdk": "15.2",
               "kit": "rust-final-ld1115", "stage2": "stage2-cmd-ld1115"},
}

# The gates that need a profile, and the profiles that satisfy the need:
# llvm@21's llvm-mc (encodetest_wasm, and wasmcontrols, which plants faults
# in what encodetest_wasm reads -- the second whole run's wasm shard had no
# llvm and wasmcontrols stopped on it); and the pinned linker, for the gates
# that compare compiler/link's output with ld's byte for byte (linkdiff,
# linkdiff_x64) and the controls that run them (linkcontrols, x64controls).
NEEDS = {
    "encodetest_wasm": ("llvm", "oracles"),
    "wasmcontrols": ("llvm", "oracles"),
    "linkdiff": ("ld1115",),
    "linkdiff_x64": ("ld1115",),
    "linkcontrols": ("ld1115",),
    "x64controls": ("ld1115",),
}

# The gates of the `oracles` shards that are not leaf oracle gates: they
# hold the toolchain to itself or to a figure, not a Grasm program to an
# outside program, so a failure of theirs is never oracle drift. The
# fuzzers (fuzz_*) are not either.
NOT_ORACLE = {"brokertest", "mixertest", "grasmwire", "tlscontrols", "kvcrash", "northstar", "depth", "bigio",
              "panics", "gold"}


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


# The gates run in slices, a slice a shard: `<gate>:<slice>` in shards.txt,
# what shard.sh writes the slice as in results.txt, and what the gate's own
# log calls it.
SLICED = {"clidiff": ("clidiff sections", "sections: "), "clicontrols": ("clicontrols part", "part: ")}


def sliced(g):
    """The gate a `<gate>:<slice>` of shards.txt is a slice of, or None."""
    base = g.split(":", 1)[0]
    return base if ":" in g and base in SLICED else None


def shards():
    out = []
    for line in open(os.path.join(ROOT, "scripts/ci/shards.txt")):
        line = line.split("#", 1)[0].split()
        if line:
            out.append((line[0], line[1].split(","), line[2:]))
    return out


def runner(profiles):
    """The runner, Xcode and artifacts a shard's profiles give it."""
    pinned = [p for p in profiles if p in RUNNERS]
    if len(pinned) > 1:
        sys.exit(f"error: profiles {pinned} each name a runner")
    return dict(RUNNERS[pinned[0]], name=pinned[0]) if pinned else dict(DEFAULT_RUNNER, name="default")


def leaves(shard_profiles, gs):
    if "oracles" not in shard_profiles:
        return []
    return [g for g in gs if not g.startswith("fuzz_") and not sliced(g) and g not in NOT_ORACLE]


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
EXECUTED = ["scripts/ci/oracles.sh", "scripts/ci/shard.sh", "scripts/ci/coverage.py", "scripts/ci/xcode.sh",
            "scripts/allgates.sh", "scripts/rustfinal.sh", "scripts/stage2_build.sh", "scripts/elfci.sh"]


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
    parts = []
    for shard, profiles, gs in shards():
        if not gs:
            errors.append(f"shard {shard} runs no gate")
        for p in profiles:
            if p not in PROFILES:
                errors.append(f"shard {shard}: no profile {p} (the profiles: {', '.join(sorted(PROFILES))})")
        for g in gs:
            if g in NEEDS and not any(p in profiles for p in NEEDS[g]):
                errors.append(f"shard {shard}: {g} needs the profile {' or '.join(NEEDS[g])}")
            if sliced(g):
                g, what = g.split(":", 1)
                if g == "clidiff":
                    slices.append((shard, what.split(",")))
                else:
                    parts.append(what)
                if len([x for x in gs if sliced(x) == g]) != 1:
                    errors.append(f"shard {shard} has two {g} slices")
                seen.setdefault(g, shard)
                continue
            if g not in known:
                errors.append(f"shard {shard}: {g} is not a gate allgates runs")
            elif g in PER_SHARD or g in IN_COLLECT:
                errors.append(f"shard {shard}: {g} is run by every shard or by the collect job, not named")
            elif g == "clidiff":
                errors.append(f"shard {shard}: clidiff is run in slices, clidiff:<sections>")
            elif g == "clicontrols":
                errors.append(f"shard {shard}: clicontrols is run in parts, clicontrols:<k>/<n>")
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
    if sorted(parts) != sorted(f"{k}/{len(parts)}" for k in range(1, len(parts) + 1)):
        errors.append(f"clicontrols' parts are {' '.join(parts) or 'none'}, not each k/{len(parts)} once")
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
    for g in NEEDS:
        if g not in known:
            errors.append(f"NEEDS names {g}, which is not a gate allgates runs")
    for g in NOT_ORACLE:
        if g not in known:
            errors.append(f"NOT_ORACLE names {g}, which is not a gate allgates runs")
    if errors:
        print("\n".join("error: " + e for e in errors))
        sys.exit(1)
    matrix = []
    toolchains = {"default": dict(DEFAULT_RUNNER, name="default")}  # elf.yml reads the default's
    for s, p, gs in shards():
        r = runner(p)
        toolchains[r["name"]] = r
        matrix.append({"shard": s, "profiles": ",".join(p), "runs_on": r["runs_on"], "xcode": r["xcode"],
                       "ld": r["ld"], "sdk": r["sdk"], "kit": r["kit"], "stage2": r["stage2"]})
    covered = len([g for g in names if g in seen]) + len(PER_SHARD) + len(IN_COLLECT)
    print(f"plan: {len(names)} gates; {len([g for g in seen if g not in SLICED])} in one shard each,"
          f" clidiff in {len(slices)} slices, clicontrols in {len(parts)} parts,"
          f" {len(PER_SHARD)} in every shard, {len(IN_COLLECT)} in the collect job,"
          f" {len([g for g, (w, _) in nr.items() if w == 'elf.yml'])} by elf.yml; {len(matrix)} shards")
    for r in toolchains.values():
        where = f"{r['runs_on']}, " + (f"{r['xcode']} (ld-{r['ld']}, SDK {r['sdk']})" if r["xcode"] else "its image's Xcode")
        print(f"toolchain {r['name']}: {where}; shards: "
              + " ".join(m["shard"] for m in matrix if m["kit"] == r["kit"]))
    assert covered + len([g for g, (w, _) in nr.items() if w == "elf.yml"]) == len(names), "the plan's count"
    print("toolchains: " + json.dumps(list(toolchains.values())))
    print("matrix: " + json.dumps(matrix))


def read_results(path):
    out = []
    header = {}
    drift = {}
    for line in open(path, errors="replace"):
        line = line.rstrip("\n")
        m = HEADER.match(line)
        if m and m.group(1) not in header:
            header[m.group(1)] = m.group(2).strip()
        m = DRIFT.match(line)
        if m:
            drift[m.group(2)] = (m.group(1) == "drift", m.group(3))
            continue
        m = RESULT.match(line)
        if m:
            out.append((m.group(1), m.group(2), m.group(3).strip()))
    return header, out, drift


# What a temporary path, a run's own, looks like in a gate's log.
TEMP = re.compile(r"(/private)?/var/folders/[^\s'\"):,]+|(/private)?/tmp/[^\s'\"):,]+|/Users/runner/work/_temp/[^\s'\"):,]+")
# And an address a run's own process printed -- FFmpeg names its contexts
# by pointer ("[adts @ 0x842c14280]"), so b39's two runs of the same refusal
# differed there alone on CI's run on 27464e5c.
ADDR = re.compile(r"\b0x[0-9a-f]{6,}\b")


def samefail(a, b, paths):
    def norm(f):
        text = open(f, errors="replace").read()
        for p in sorted(paths, key=len, reverse=True):
            if p:
                text = text.replace(p, "<grasm>")
        return [ADDR.sub("<addr>", TEMP.sub("<tmp>", line)) for line in text.splitlines()]
    la, lb = norm(a), norm(b)
    if not la:
        print(f"{a} is empty")
        return 1
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            print(f"line {i + 1} differs: {x[:160]!r} and {y[:160]!r}")
            return 1
    if len(la) != len(lb):
        print(f"{len(la)} lines and {len(lb)}")
        return 1
    print(f"the same {len(la)} lines")
    return 0


def collect(base, elf_result, accept_drift):
    names = gates()
    nr = notrun()
    xfail = expected_fail()
    plan_shards = {s: gs for s, _, gs in shards()}
    plan_profiles = {s: p for s, p, _ in shards()}
    errors = []
    results = {}        # gate -> [(shard, status, note)]
    drifts = {}         # gate -> (the same both ways, why)
    shard_seen = set()
    for path in sorted(glob.glob(os.path.join(base, "*", "results.txt"))):
        header, rows, drift = read_results(path)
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
        lv = leaves(plan_profiles[shard], planned)
        for g, d in drift.items():
            if g not in lv:
                errors.append(f"shard {shard}: a drift line for {g}, which is not one of its leaf oracle gates")
            else:
                drifts[g] = d
        # The pinned linker: the shard's own header, read from the runner.
        r = runner(plan_profiles[shard])
        if r["ld"]:
            ld = re.sub(r"^ld-", "", header.get("ld", "").split()[0] if header.get("ld") else "")
            sdk = header.get("sdk", "").split()[0] if header.get("sdk") else ""
            if ld != r["ld"] or sdk != r["sdk"]:
                errors.append(f"shard {shard}: ran with ld {ld or 'unknown'} and SDK {sdk or 'unknown'},"
                              f" and its profile {r['name']} pins ld-{r['ld']} and SDK {r['sdk']}")
        for sl in [g for g in planned if sliced(g)]:
            gate, want = sl.split(":", 1)
            field, says = SLICED[gate]
            if header.get(field) != want:
                errors.append(f"shard {shard}: its results name the {gate} slice {header.get(field)}, the plan {want}")
            log = os.path.join(os.path.dirname(path), "logs", f"{gate}.log")
            said = None
            if os.path.exists(log):
                for line in open(log, errors="replace"):
                    if line.startswith(says):
                        said = line.strip()[len(says):]
                        break
            if said != want:
                errors.append(f"shard {shard}: {gate}'s log says it ran {says}{said}, the plan {want}")
        ran = {g for g, _, _ in rows}
        for g in planned:
            g = sliced(g) or g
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
    drifted = []
    nslices = {b: len([1 for gs in plan_shards.values() for g in gs if sliced(g) == b]) for b in SLICED}
    for g in names:
        rows = results.get(g, [])
        where = nr.get(g, (None, None))[0]
        if g in PER_SHARD:
            want = len(plan_shards)
        elif g in SLICED:
            want = nslices[g]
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
        elif bad and len(rows) == 1 and rows[0][1] == "FAIL" and drifts.get(g, (False,))[0]:
            drifted.append((g, rows[0][0], drifts[g][1]))
        elif bad:
            why = f" -- not oracle drift: {drifts[g][1][:160]}" if g in drifts and not drifts[g][0] else ""
            errors.append(f"{g}: {', '.join(f'{r[1]} in {r[0]} {r[2][:120]}' for r in bad)}{why}")
        else:
            passed.append(g)
    for g in results:
        if g not in names:
            errors.append(f"{g}: a result line for no gate allgates runs")
    print(f"coverage: {len(names)} gates   passed: {len(passed)}   expected to fail: {len(xfailed)}"
          f"   oracle drift: {len(drifted)}"
          f"   not run on CI: {len(notran)}   run by elf.yml: {len(elsewhere)}   shards: {len(shard_seen & set(plan_shards))} of {len(plan_shards)}")
    for g in xfailed:
        print(f"  expected to fail, and failed: {g}")
    for g in notran:
        print(f"  not run on CI: {g} -- {nr[g][1]}")
    for g in elsewhere:
        print(f"  run by elf.yml: {g}")
    if drifted:
        print(f"DRIFT: {len(drifted)} leaf oracle gate(s) failed, and failed the same with GRASM= the Rust"
              f" reference's grasm on the same runner -- the oracle, not the command (the owner's rule of"
              f" 2026-12-10); not passed:")
        for g, shard, why in drifted:
            print(f"  oracle drift: {g} (shard {shard}) {why}")
    if errors:
        print(f"{len(errors)} error(s):")
        print("\n".join("  " + e for e in errors))
        sys.exit(1)
    if len(passed) + len(xfailed) + len(notran) + len(elsewhere) + len(drifted) != len(names):
        sys.exit("error: the counts do not add up to the suite")
    if drifted and not accept_drift:
        print(f"every gate of the suite is accounted for, and {len(drifted)} of them are oracle drift, which fails"
              f" the run unless it is accepted (--accept-drift; allgates.yml's input accept_drift)")
        sys.exit(1)
    if drifted:
        print(f"every gate of the suite is accounted for; {len(drifted)} oracle drift, accepted by --accept-drift")
        return
    print("every gate of the suite is accounted for")


if __name__ == "__main__":
    if sys.argv[1:2] == ["plan"]:
        plan()
    elif sys.argv[1:2] == ["leaves"] and len(sys.argv) == 3:
        for s, p, gs in shards():
            if s == sys.argv[2]:
                for g in leaves(p, gs):
                    print(g)
                break
        else:
            sys.exit(f"error: no shard {sys.argv[2]} in scripts/ci/shards.txt")
    elif sys.argv[1:2] == ["samefail"] and len(sys.argv) >= 4:
        sys.exit(samefail(sys.argv[2], sys.argv[3], sys.argv[4:]))
    elif sys.argv[1:2] == ["collect"] and len(sys.argv) >= 3:
        elf = None
        if "--elf" in sys.argv:
            elf = sys.argv[sys.argv.index("--elf") + 1]
        collect(sys.argv[2], elf, "--accept-drift" in sys.argv)
    else:
        sys.exit(__doc__)
