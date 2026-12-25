#!/usr/bin/env python3
"""Writes, and what else holds what is written (docs/self-hosting.md section 6.42).

Four generators, taken from the second review of 1.1.2, for what no other here
wrote:

  order    a call that prints in every position, and places changed while they
           are used: by an assignment inside a value, a method, an `inout`
  structs  structs with texts and lists in them, copied over one another
  actors   methods of one name in several types, and what a method of an actor
           is lent, in loops, closures, handlers and tasks
  text     texts, buffers, builders and lists built in place, in loops left early

A program holds five functions, and each is a program of its own where the five
are not right. `grasm run` says what is right; the built program has to print
the same and leave with the same code, with freed memory written over, and one
that returns has to hold nothing at its end. The native build may refuse only
what KNOWN names. A program over 1 GB, or out of time, is stopped, and is no
result.

    GRASM=... scripts/fuzz_writes.py [--count N] [--seed S] [--only G] [--keep]
"""

import argparse
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
import gen_actors  # noqa: E402
import gen_order  # noqa: E402
import gen_structs  # noqa: E402
import gen_text  # noqa: E402
import inplace  # noqa: E402

GRASM = os.environ.get("GRASM") or os.path.join(os.path.dirname(HERE), "target", "release", "grasm")
GENERATORS = {"order": gen_order, "structs": gen_structs, "actors": gen_actors, "text": gen_text}
FUNCTIONS = 5
# What the Rust command's native build refuses and docs/known-issues.md lists as
# open. The Grasm toolchain has no such list.
RUST_BUILT = "Cranelift"
KNOWN = {
    r"undefined symbol _?g_\w+\.\.\w+": "a generic function used at a type only inside a closure",
    r".*a compound assignment to a boxed field of a value": "`+=` on a text in a struct",
}
CAP_MB = 1024
SCRIBBLE = {**os.environ, "MallocScribble": "1", "MallocPreScribble": "1", "MALLOC_PERTURB_": "165"}
LEAKS = {**os.environ, "GRASM_LEAK_CHECK": "1"}


def size_mb(pid):
    p = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True)
    return int(p.stdout.strip() or 0) // 1024


def run(cmd, env=None, limit=20):
    """(code, stdout, stderr), or (why, "", "") if it was stopped here.

    Its size is asked for ten times a second: `ulimit -v` does nothing on macOS,
    and a text doubled in a loop takes the machine's disk for swap.
    """
    for again in (False, True):
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = subprocess.Popen(cmd, stdout=out, stderr=err, stdin=subprocess.DEVNULL, env=env)
            start, why = time.time(), None
            while why is None:
                try:
                    p.wait(0.1)
                    break
                except subprocess.TimeoutExpired:
                    if size_mb(p.pid) > CAP_MB:
                        why = f"over {CAP_MB} MB"
                    elif time.time() - start > limit:
                        why = f"over {limit} s"
            if why:
                p.kill()
                p.wait()
                return why, "", ""
            if p.returncode == -9 and not again:
                # macOS kept the old program's signature for the file
                # (scripts/lib/inplace.py): once more, as another file.
                shutil.copy(cmd[0], cmd[0] + ".fresh")
                os.replace(cmd[0] + ".fresh", cmd[0])
                continue
            out.seek(0)
            err.seek(0)
            return p.returncode, out.read().decode("utf8", "replace"), err.read().decode("utf8", "replace")


def said(r):
    """What a user sees: the code, what was printed, and the panic's own line."""
    code, out, err = r
    return code, out, err.split("\n", 1)[0] if code else ""


def differ(a, b):
    x, y = a[1].splitlines(), b[1].splitlines()
    k = next((i for i, l in enumerate(x) if i >= len(y) or y[i] != l), len(x))
    at = [v[k][:160] if k < len(v) else "(nothing)" for v in (x, y)]
    return f"run {a[0]} {a[2][:120]!r} | native {b[0]} {b[2][:120]!r} | line {k + 1}: {at[0]!r} | {at[1]!r}"


_rust = []


def rust_built(tmp):
    """Whether GRASM is the Rust command, by the words of a build it does."""
    if not _rust:
        src = os.path.join(tmp, "one.gr")
        with open(src, "w") as f:
            f.write("fn main() {\n    print(1)\n}\n")
        b = inplace.build(GRASM, src, os.path.join(tmp, "one.bin"), "--native", "--no-incremental")
        _rust.append(RUST_BUILT in b.stdout + b.stderr)
    return _rust[0]


def compare(text, tmp):
    """(what became of the program, the words for it)."""
    src, exe = os.path.join(tmp, "p.gr"), os.path.join(tmp, "p.bin")
    with open(src, "w") as f:
        f.write(text)
    want = run([GRASM, "run", src])
    if isinstance(want[0], str):
        return "no result", f"run: {want[0]}"
    if want[0] == 1 and "error:" in want[2] and not want[1]:
        return "not a program", re.sub(r"\S*p\.gr:\d+:\d+: ", "", want[2].split("\n", 1)[0])
    try:
        b = inplace.build(GRASM, src, exe, "--native", "--no-incremental")
    except subprocess.TimeoutExpired:
        return "no result", "build: over 120 s"
    if b.returncode or not os.path.exists(exe):
        text = b.stderr + b.stdout
        line = next((l for l in text.splitlines() if l.strip()), f"exit {b.returncode}")
        missing = re.search(r"Undefined symbols.*\n\s*\"(\S+)\"|undefined (?:symbol|reference)[^\w]*(\S+)", text)
        if missing:
            line = f"undefined symbol {(missing[1] or missing[2]).strip("`'")}"
        for shape, name in KNOWN.items():
            if re.match(shape, line) and rust_built(tmp):
                return "refused, known", name
        return "refused", re.sub(r"\S*p\.gr:\d+:\d+: ", "", line)[:200]
    got = run([exe], SCRIBBLE)
    if isinstance(got[0], str):
        return "no result" if got[0].endswith(" s") else "wrong", f"native: {got[0]}"
    if said(got) != said(want):
        return "wrong", differ(said(want), said(got))
    if want[0] == 0:
        held = run([exe], LEAKS)
        if held[0] != 0 or "leak check: nothing live at exit" not in held[2]:
            return "leaks", f"{held[0]} {held[2].strip().splitlines()[:1]}"
        return "right", ""
    return "right, panicking", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=40, help="programs of each generator")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only", choices=GENERATORS)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="grasm_fuzz_writes_")
    bad = 0
    few = []

    def show(name, what, why, text):
        kept = os.path.join(tmp, f"{name}.gr")
        with open(kept, "w") as f:
            f.write(text)
        print(f"{what.upper()}, {name}: {why}\n   kept: {kept}", flush=True)

    for name, gen in GENERATORS.items():
        if a.only and a.only != name:
            continue
        tally, words = collections.Counter(), collections.Counter()
        for seed in range(a.seed, a.seed + a.count):
            five = gen.program(seed, range(FUNCTIONS))
            whole = compare(five, tmp)
            if whole[0] == "right":
                tally["right"] += FUNCTIONS
                continue
            # One function's panic ends the program, and one that is no program
            # takes the others with it: each by itself.
            found = 0
            for j in range(FUNCTIONS):
                text = gen.program(seed, [j])
                what, why = compare(text, tmp)
                tally[what if what == "refused, known" else what.split(",")[0]] += 1
                if what in ("wrong", "leaks", "refused"):
                    found += 1
                    show(f"{name}_{seed}_{j}", what, why, text)
                elif not what.startswith("right"):
                    words[f"{what}: {why}"] += 1
            if whole[0] in ("wrong", "leaks", "refused") and not found:
                found = 1
                show(f"{name}_{seed}", whole[0], whole[1], five)
            bad += found
        for w, n in words.most_common(12):
            print(f"  {n:4}  {name}, {w}")
        # A gate that compared little has said little.
        if tally["right"] < a.count * FUNCTIONS // 2:
            few.append(f"{name}: {tally['right']} of {a.count * FUNCTIONS}")
        print(f"{name}: functions right: {tally['right']}   " + "   ".join(f"{k}: {tally[k]}" for k in ("wrong", "leaks", "refused", "refused, known", "not a program", "no result")), flush=True)
    for f in few:
        print(f"TOO FEW COMPARED, {f}")
    print(f"found: {bad}   generators with too few compared: {len(few)}")
    if not bad and not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return 1 if bad or few else 0


if __name__ == "__main__":
    sys.exit(main())
