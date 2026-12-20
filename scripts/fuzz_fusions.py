#!/usr/bin/env python3
"""The native backend's fusions, against the interpreter that has none.

Two shapes are compiled into a loop rather than through the general path:

  * `(a..b).map(f)`, `.filter(f)` and their chains — `fused_range_build`
    inlines the closure body into a `for`, so no list of the range is built
    and no closure is called;
  * `m.get(k) ?? d` — the map lookup and the default are fused, and the
    default must stay **lazy**: an eager one broke `??`'s laziness and was
    caught only by a conformance program whose default diverged.

And one writes into its destination as it goes: `s = s + "..."` and
`s += "..."` append an interpolation's pieces onto `s` one at a time, in
place when nothing else holds it (`try_self_append`, the chain path beside
it, and the buffer a loop holds open). A piece that reads `s` must see `s`
as it was before the statement: every published native build, 1.0.0's
macOS ones to 1.1.1, gave `xxx-4` for `w = w + "-{w.len()}"` where `grasm
run` gives `xxx-3`, and read a freed box when an earlier piece had read `s`
too (docs/self-hosting.md §6.38). And `s = s + f(s)`, `f` taking `s`
`inout`, reads `s` before the call ([E-ORDER-LTR]), where both commands'
native builds appended to what `f` wrote. Literal strings are immortal and
always copied, so the grid below grows each destination at run time, short
and past the inline buffer.

An optimisation is a promise that two paths give the same answer, and the
interpreter has neither of these, so it is the oracle by construction. What
this adds over the existing gates is breadth: empty and single-element ranges,
negative bounds, every scalar map value type, present and absent keys, a
default with a side effect, a closure that diverges part-way through, and
every way of reading an appended string from inside its own interpolation.

    scripts/fuzz_fusions.py [--keep]
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRASM = os.environ.get("GRASM") or os.path.join(ROOT, "target", "release", "grasm")

import importlib.util as _ilu


def _lib(name):
    spec = _ilu.spec_from_file_location(
        name,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib", f"{name}.py"),
    )
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


leaked = _lib("leaks").leaked
# One binary, rebuilt in place, instead of one file per program (see the module).
build_native = _lib("inplace").build
# The Grasm backend (compiler/s3), held to the Cranelift build on each case.
S3Engine = _lib("s3engine").Engine

_spec = _ilu.spec_from_file_location(
    "grasm_fresh",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib", "fresh.py"),
)
_fresh = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_fresh)
_fresh.fresh_or_stop(GRASM)


RANGES = ["0..0", "0..1", "3..3", "0..5", "2..7", "0..20", "0 - 3..3", "0 - 5..0 - 2"]

RANGE_OPS = [
    "R.map(|v| v * 2)",
    "R.map(|v| v + k)",
    "R.map(|v| v * v)",
    "R.filter(|v| v % 2 == 0)",
    "R.filter(|v| v > k)",
    "R.map(|v| v * 3).filter(|v| v > 4)",
    "R.filter(|v| v % 2 == 0).map(|v| v + 1)",
    "R.map(|v| twice(v))",
    "R.to_list()",
    "R.len()",
    "R.sum()",
    "R.map(|v| v * 2).sum()",
    "R.filter(|v| v != k).len()",
    "R.map(|v| v.to_str()).join(\"-\")",
    "R.map(|v| v > k)",
]

# (declared type, a literal of it, a present key, a default expression)
MAP_KINDS = [
    ("i64", "7", '"a"', "0 - 1"),
    ("f64", "1.5", '"a"', "0.0 - 1.0"),
    ("bool", "true", '"a"', "false"),
    ("str", '"x"', '"a"', '"none"'),
]

PRELUDE = """fn twice(n: i64) -> i64 {
    n * 2
}

fn note(n: i64, log: ref [i64]) -> i64 {
    log.value = log.value + [n]
    n
}

"""


def range_program():
    lines = []
    for r in RANGES:
        for op in RANGE_OPS:
            expr = op.replace("R", f"({r})")
            lines.append(f'    print("{{{expr}}}")')
    return (
        PRELUDE
        + "fn main() / {io} {\n    let k = 2\n"
        + "\n".join(lines)
        + "\n}\n"
    )


def map_program(ty, lit, key, default):
    return (
        PRELUDE
        + "fn main() / {io} {\n"
        + f"    var m: Map[str, {ty}] = map()\n"
        + f"    m.set({key}, {lit})\n"
        + f'    m.set("b", {lit})\n'
        + f'    print("{{m.get({key}) ?? {default}}}")\n'
        + f'    print("{{m.get("zz") ?? {default}}}")\n'
        + f'    print("{{m.get("b") ?? {default}}}")\n'
        # An empty map: the fused path must find nothing and take the default.
        + f"    var e: Map[str, {ty}] = map()\n"
        + f'    print("{{e.get({key}) ?? {default}}}")\n'
        + "}\n"
    )


def lazy_program():
    """The default must not run when the key is present."""
    return (
        PRELUDE
        + "fn main() / {io} {\n"
        + "    var m: Map[str, i64] = map()\n"
        + '    m.set("a", 1)\n'
        + "    let log = ref([0])\n"
        + '    let hit = m.get("a") ?? note(99, log)\n'
        + '    print("present {hit} ran {log.value}")\n'
        + '    let miss = m.get("z") ?? note(98, log)\n'
        + '    print("absent {miss} ran {log.value}")\n'
        + "    release(log)\n}\n"
    )


def counter_program():
    """`m.set(k, (m.get(k) ?? d) + n)` fused into one lookup.

    The guards are the interesting part: the fusion must *not* fire when the
    two maps differ, when the two keys differ, when the value type is not an
    integer, or when a copy of the map is watching.
    """
    return (
        PRELUDE
        + "fn main() / {io} {\n"
        + '    let keys = ["k0", "k1"]\n'
        + "    var a = map()\n"
        + '    for w in ["x", "y", "x", "x", "z"] {\n'
        + "        a.set(w, (a.get(w) ?? 0) + 1)\n    }\n"
        + '    print("counts {a}")\n'
        + "    var b = map()\n"
        + '    for w in ["p", "p"] {\n'
        + "        b.set(w, (b.get(w) ?? 100) + 5)\n    }\n"
        + '    print("default {b}")\n'
        + "    var c = map()\n"
        + "    for i in 0..4 {\n"
        + "        c.set(keys[i % 2], (c.get(keys[i % 2]) ?? 0) + 1)\n    }\n"
        + '    print("indexed {c}")\n'
        # Guards.
        + "    var d = map()\n    var e = map()\n"
        + '    d.set("q", 7)\n    e.set("q", (d.get("q") ?? 0) + 1)\n'
        + '    print("cross {d} {e}")\n'
        + '    var f = map()\n    f.set("a", 3)\n'
        + '    f.set("b", (f.get("a") ?? 0) + 1)\n'
        + '    print("diffkey {f}")\n'
        + '    var g = map()\n    g.set("n", 1)\n    let snap = g\n'
        + '    g.set("n", (g.get("n") ?? 0) + 1)\n'
        + '    print("alias {g} {snap}")\n'
        + "    var h: Map[str, str] = map()\n"
        + '    h.set("s", (h.get("s") ?? "") + "!")\n'
        + '    print("strings {h}")\n'
        + "    var j = map()\n    for i in 0..6 {\n"
        + '        j.set("t", (j.get("t") ?? 0) + 1)\n'
        + '        if i == 2 { j.delete("t") }\n    }\n'
        + '    print("deleted {j}")\n}\n'
    )


def diverging_program():
    """A fused loop that panics part-way: same output before it, same status."""
    return (
        PRELUDE
        + "fn main() / {io} {\n"
        + '    print("before")\n'
        + "    print(\"{(0..4).map(|x| 10 / (x - 2))}\")\n"
        + '    print("unreachable")\n}\n'
    )


# The self-append grid. `S` is the destination's name in each template.
#
# Where the destination comes from: a literal (immortal, so always copied --
# the control), a string grown at run time short enough for the inline
# buffer, one grown past it onto the heap, and one `repeat` made.
SELF_ORIGINS = [
    ("literal", '"abc"'),
    ("short", "grown(3)"),
    ("long", "grown(40)"),
    ("repeat", '"q".repeat(5)'),
]

# Every way a piece can read the destination: its text, its length, a
# slice, through a function, nested in another interpolation, compared,
# searched, in a branch, in a closure called on the spot, in a list -- and
# one that writes it, a call taking it `inout`, which `s = s + ...` runs
# after reading `s` ([E-ORDER-LTR]) and `s += ...` before.
SELF_READS = [
    "{S}",
    "{S.len()}",
    "{S.substr(1, 2)}",
    "{size(S)}",
    "{both(S)}",
    '{"<{S}>"}',
    '{S == "abc"}',
    '{S.contains("-")}',
    '{if S.len() > 4 { "long" } else { "short" }}',
    "{(|| S.len())()}",
    "{[S, S][1]}",
    "{tick(S)}",
]

# Where the reading piece sits: alone, after a piece that is appended first,
# before one, and twice with another piece between.
SELF_SEQS = [
    lambda r: r,
    lambda r: "-" + r,
    lambda r: r + "-",
    lambda r: r + "{k}" + r,
]

# The statement: the plain append, the compound one, and the chains whose
# interpolation comes last, first, or after another name.
SELF_FORMS = [
    'S = S + "X"',
    'S += "X"',
    'S = S + "a" + "X"',
    'S = S + "X" + "b"',
    'S = S + u + "X"',
]

# And with no interpolation: the right side a call that writes the
# destination through `inout`, alone, as a method, after a literal, and on
# the left of the sum.
SELF_CALLS = [
    "S = S + tick_s(S)",
    "S = S + S.tick_s()",
    "S += tick_s(S)",
    'S = S + "a" + tick_s(S)',
    "S = tick_s(S) + S",
]

# Straight-line, in a `for` and a `while` (where the loop cannot hold the
# buffer open, since the body reads the name), and just after a loop that did
# hold it open.
SELF_CONTEXTS = {
    "once": "    var S = O\n    STMT\n    print(S)\n",
    "for": "    var S = O\n    for i in 0..2 {\n        STMT\n    }\n    print(S)\n",
    "while": "    var S = O\n    var nS = 0\n    while nS < 2 {\n        STMT\n        nS += 1\n    }\n    print(S)\n",
    "pinned": "    var S = O\n    for i in 0..4 {\n        S += \"{i}\"\n    }\n    STMT\n    print(S)\n",
}

SELF_PRELUDE = """fn grown(n: i64) -> str {
    var t = ""
    for i in 0..n {
        t = t + "x"
    }
    t
}

fn size(t: str) -> i64 {
    t.len()
}

fn both(t: str) -> str {
    t + t
}

fn tick(inout t: str) -> i64 {
    t = t + "!"
    t.len()
}

fn tick_s(inout t: str) -> str {
    t = t + "!"
    "<{t.len()}>"
}

"""


def self_append_program(context, origin):
    """One context and one origin, every form and read in it.

    Each case has a destination of its own, so one case's answer cannot hide
    in another's. The pieces that read nothing are there too, so the fast
    path is checked alongside the guarded one.
    """
    interps = [seq(r) for r in SELF_READS for seq in SELF_SEQS] + ["-{k}", "{u}{k}"]
    stmts = [form.replace("X", x) for form in SELF_FORMS for x in interps] + SELF_CALLS
    body = []
    for n, stmt in enumerate(stmts):
        name = f"s{n}"
        case = SELF_CONTEXTS[context].replace("STMT", stmt.replace("S", name)).replace("O", origin)
        body.append(case.replace("S", name))
    return (
        SELF_PRELUDE
        + "fn main() / {io} {\n    let k = 7\n    let u = grown(2)\n"
        + "".join(body)
        + "}\n"
    )


def run(cmd, timeout=240):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    work = tempfile.mkdtemp(prefix="grasm_fuzz_fusions_")
    path = os.path.join(work, "p.gr")
    exe = os.path.join(work, "p.bin")

    cases = [("range-grid", range_program()), ("lazy-default", lazy_program()),
             ("diverging-fused-map", diverging_program()),
             ("counter-bump", counter_program())]
    for ty, lit, key, default in MAP_KINDS:
        cases.append((f"map-get-or/{ty}", map_program(ty, lit, key, default)))
    for context in SELF_CONTEXTS:
        for origin, expr in SELF_ORIGINS:
            cases.append((f"self-append/{context}/{origin}", self_append_program(context, expr)))

    checked, bad = 0, []
    s3 = S3Engine(GRASM, work)
    try:
        for name, src in cases:
            with open(path, "w") as f:
                f.write(src)
            checked += 1
            rc, out, err = run([GRASM, "run", path])
            bp = build_native(GRASM, path, exe, "--native")
            rc2, _, err2 = bp.returncode, bp.stdout, bp.stderr
            if rc2 != 0:
                bad.append(name)
                print(f"WILL NOT BUILD {name}: {err2.strip().splitlines()[0]}")
                continue
            rc3, got, err3 = run([exe])
            s3.check(path, exe, name, interp=(rc, out), timeout=240)
            # A fused loop builds no intermediate list, so what it does not
            # build it must not release either (F57).
            held = leaked(exe) if rc3 == 0 else None
            if held:
                bad.append(name)
                print(f"LEAKS {name}: {held}")
            # The exit code matters as much as the output: a fused loop that
            # panics must panic.
            if got != out or rc3 != rc:
                bad.append(name)
                print(f"DISAGREES {name}: exit {rc} vs {rc3}")
                w, g = out.splitlines(), got.splitlines()
                for i in range(max(len(w), len(g))):
                    a = w[i] if i < len(w) else "<nothing>"
                    b = g[i] if i < len(g) else "<nothing>"
                    if a != b:
                        print(f"  line {i + 1}: run={a!r} native={b!r}")
        if not s3.report():
            bad.append("the Grasm backend")
        print(f"programs: {checked}   disagreed: {len(bad)}")
    finally:
        if args.keep:
            print(f"kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
