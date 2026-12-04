#!/usr/bin/env python3
"""The bar the cutover is held to (docs/self-hosting.md §6.31, decision (4b),
the owner's; its shape §6.36, (Q8)), asserted on two sessions taken apart:

  * the geometric mean, over bench.sh's eight programs (serial proxies for
    `parmap` and `parwords`), of the stage-2 command's native build's median
    time over the Cranelift build's: at most 1.25;
  * no program over 2x;
  * the frontend at least 250,000 lines/s (`grasm check` of northstar.sh's
    generated program, best of five, less the floor of `grasm version`);
  * the language server's p50 under 50 ms (`scripts/lsp_latency.py`).

    python3 scripts/selfperf.py SUBJECT REFERENCE

SUBJECT is the Grasm command under test (`grasm` with `rt.o` beside it),
REFERENCE the Rust reference's `grasm` (`scripts/selfperf.sh` names both and
holds them apart). Every binary must print what the reference's `grasm run`
prints before anything is timed. A session waits for the one-minute load to
fall under bench.sh's limit (0.35 x the cores), for up to 30 minutes, and
fails rather than time a loaded machine. Then every binary runs once untimed
(the first-run charge on a new executable), and ROUNDS rounds each run every
binary once, in an order rotated each round; the figure is the median.

Its controls, each of which must come out as it says or the gate fails:
  self   the reference against itself passes every row, its geomean within 1.05
  slow   the subject's `fib` replaced by its interpreter bundle is named over 2x
  wrong  a binary that prints another answer is refused before any timing
Expected to fail until part five (allgates.sh's EXPECTED_FAIL).
"""

import math
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAMS = ["fib", "sieve", "matmul", "wordfreq", "tree", "sort", "parmap", "parwords"]
PARALLEL = {"parmap", "parwords"}
ROUNDS = int(os.environ.get("SELFPERF_ROUNDS", "21"))
GEOMEAN_BAR, PROGRAM_BAR, LINES_BAR, P50_BAR = 1.25, 2.0, 250_000, 50.0
LOAD_WAIT = int(os.environ.get("SELFPERF_LOAD_WAIT", "1800"))


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def wait_for_load():
    cpus = os.cpu_count() or 1
    t0 = time.time()
    while True:
        one = os.getloadavg()[0]
        if one <= cpus * 0.35:
            return one
        if time.time() - t0 > LOAD_WAIT:
            sys.exit(f"the machine never fell under the load limit ({one:.2f} on {cpus} cores, "
                     f"limit {cpus * 0.35:.2f}) in {LOAD_WAIT} s: no numbers taken")
        time.sleep(30)


def sources(work):
    out = {}
    for p in PROGRAMS:
        src = open(os.path.join(ROOT, "benchmarks", "grasm", p + ".gr")).read()
        if p in PARALLEL:
            if src.count(".par_map(") != 1:
                sys.exit(f"benchmarks/grasm/{p}.gr: `.par_map(` must appear once to make its serial proxy")
            src = src.replace(".par_map(", ".map(")
        path = os.path.join(work, p + ".gr")
        open(path, "w").write(src)
        out[p] = path
    return out


def build(grasm, src, out, native=True):
    r = sh([grasm, "build", src] + (["--native"] if native else []) + ["-o", out], cwd=os.path.dirname(src))
    if r.returncode != 0 or not os.path.exists(out):
        sys.exit(f"{grasm} does not build {src}: {(r.stdout + r.stderr).decode()[-400:]}")
    return out


def answers(binaries, want):
    for name, b in binaries.items():
        r = sh([b])
        if r.returncode != 0 or r.stdout != want[name]:
            return f"{b} printed {r.stdout[:80]!r} (exit {r.returncode}), the reference's `grasm run` {want[name][:80]!r}"
    return None


def timed(b):
    t = time.perf_counter()
    subprocess.run([b], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return (time.perf_counter() - t) * 1000


def session(pairs, rounds):
    """pairs: {program: (reference binary, subject binary)} -> {program: (ref ms, subj ms)}"""
    runs = [(p, side, b) for p, (r, s) in pairs.items() for side, b in (("ref", r), ("subj", s))]
    for _, _, b in runs:
        timed(b)
    t = {(p, side): [] for p, side, _ in runs}
    for i in range(rounds):
        k = i % len(runs)
        for p, side, b in runs[k:] + runs[:k]:
            t[(p, side)].append(timed(b))
    return {p: (statistics.median(t[(p, "ref")]), statistics.median(t[(p, "subj")])) for p in pairs}


def judge(med):
    ratios = {p: s / r for p, (r, s) in med.items()}
    geo = math.exp(sum(math.log(x) for x in ratios.values()) / len(ratios))
    over = [p for p, x in ratios.items() if x > PROGRAM_BAR]
    return ratios, geo, over


def frontend(grasm, work):
    parts = ["type Shape = | Circle(r: f64) | Rect(w: f64, h: f64)\n", "type P = { x: i64, y: i64, tag: str }\n"]
    for i in range(1, 4001):
        parts.append(f"\nfn f{i}(a: i64, b: i64) -> i64 {{\n    let c = a + b * {i % 7 + 1}\n    if c > 100 {{\n"
                     f"        return c - 100\n    }}\n    c\n}}\n\nfn g{i}(s: Shape) -> f64 {{\n    match s {{\n"
                     f"        Circle(r) -> r * r * 3.14\n        Rect(w, h) -> w * h\n    }}\n}}\n\n"
                     f"fn h{i}(p: P) -> str {{\n    \"{{p.tag}}:{{p.x + p.y}}\"\n}}\n")
    parts.append('\nfn main() {\n    print("{f1(1, 2)}")\n}\n')
    path = os.path.join(work, "big.gr")
    open(path, "w").write("".join(parts))
    lines = sum(1 for _ in open(path))

    def once(args):
        t = time.perf_counter()
        rc = subprocess.run([grasm] + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        return (time.perf_counter() - t) * 1000, rc
    floor = min(once(["version"])[0] for _ in range(3))
    runs = [once(["check", path]) for _ in range(5)]
    if max(rc for _, rc in runs):
        sys.exit("the generated program does not check: the frontend figure would mean nothing")
    ms = max(min(t for t, _ in runs) - floor, 1)
    return int(lines * 1000 / ms), lines, ms


def lsp_p50(grasm):
    r = sh([sys.executable, os.path.join(ROOT, "scripts", "lsp_latency.py"), grasm], timeout=1800)
    m = re.search(r"worst file: p50 ([0-9.]+) ms", r.stdout.decode())
    if r.returncode != 0 or not m:
        sys.exit(f"scripts/lsp_latency.py did not measure: {(r.stdout + r.stderr).decode()[-400:]}")
    return float(m.group(1))


def table(title, med, ratios, geo, over):
    print(f"\n{title}")
    print(f"{'program':10} {'reference ms':>13} {'subject ms':>11} {'ratio':>7}")
    for p in PROGRAMS:
        r, s = med[p]
        name = p + (" (serial)" if p in PARALLEL else "")
        print(f"{name:10} {r:13.2f} {s:11.2f} {ratios[p]:7.2f}")
    print(f"geomean: {geo:.3f} (bar {GEOMEAN_BAR})   over {PROGRAM_BAR}x: {len(over)} {' '.join(over)}")


def main():
    subj, ref = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    work = tempfile.mkdtemp(prefix="selfperf.")
    try:
        src = sources(work)
        want = {}
        for p, s in src.items():
            r = sh([ref, "run", s])
            if r.returncode != 0:
                sys.exit(f"the reference's `grasm run` of {p} exited {r.returncode}")
            want[p] = r.stdout
        rb = {p: build(ref, s, os.path.join(work, p + ".ref")) for p, s in src.items()}
        sb = {p: build(subj, s, os.path.join(work, p + ".subj")) for p, s in src.items()}
        why = answers(rb, want) or answers(sb, want)
        if why:
            sys.exit(f"a wrong answer is not a fast answer: {why}")
        # control: wrong -- a binary with another answer is refused
        wrong_src = os.path.join(work, "wrong.gr")
        open(wrong_src, "w").write('fn main() {\n    print("not the checksum")\n}\n')
        wrong = build(subj, wrong_src, os.path.join(work, "wrong.bin"))
        controls = []
        controls.append(("wrong", answers({"fib": wrong}, want) is not None))
        results = []
        for n in (1, 2):
            load0 = wait_for_load()
            if n == 2:
                why = answers(rb, want) or answers(sb, want)
                if why:
                    sys.exit(f"session 2: {why}")
            med = session({p: (rb[p], sb[p]) for p in PROGRAMS}, ROUNDS)
            ratios, geo, over = judge(med)
            lps, lines, ms = frontend(subj, work)
            p50 = lsp_p50(subj)
            load1 = os.getloadavg()[0]
            table(f"session {n} (load {load0:.2f} at its start, {load1:.2f} at its end)", med, ratios, geo, over)
            print(f"frontend: {lps:,} lines/s ({lines} lines in {ms:.0f} ms; bar {LINES_BAR:,})   lsp p50: {p50:.1f} ms (bar {P50_BAR})")
            ok = geo <= GEOMEAN_BAR and not over and lps >= LINES_BAR and p50 < P50_BAR
            print(f"session {n}: {'meets the bar' if ok else 'misses the bar'}")
            results.append(ok)
        # control: self -- the reference against itself can pass
        med = session({p: (rb[p], rb[p]) for p in PROGRAMS}, max(7, ROUNDS // 3))
        _, geo_self, over_self = judge(med)
        controls.append(("self", geo_self <= 1.05 and not over_self))
        print(f"control self: the reference against itself, geomean {geo_self:.3f}")
        # control: slow -- an interpreter bundle as the subject's fib is named over 2x
        slow = build(subj, src["fib"], os.path.join(work, "fib.bundle"), native=False)
        if answers({"fib": slow}, want):
            controls.append(("slow", False))
        else:
            med = session({"fib": (rb["fib"], slow)}, 5)
            controls.append(("slow", med["fib"][1] / med["fib"][0] > PROGRAM_BAR))
            print(f"control slow: fib as a bundle, {med['fib'][1] / med['fib'][0]:.2f}x")
        caught = sum(1 for _, ok in controls if ok)
        print(f"sessions: 2   meeting the bar: {sum(results)}   controls: {len(controls)}   as expected: {caught}")
        if caught != len(controls):
            print("a control did not come out as it must: " + " ".join(n for n, ok in controls if not ok))
            sys.exit(1)
        sys.exit(0 if all(results) else 1)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
