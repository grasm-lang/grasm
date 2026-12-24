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

And a right side need not finish. `return`, `fail`, `try`, `break` and
`continue` leave it part-way, and then nothing of it is on the string: the
Rust command's native build left the pieces before the exit there, and where
the string had another holder released that holder's box. A loop that only
appends -- text to a string, elements to a list -- holds the buffer open and
its length in a register until it ends, and must not be left from anywhere
with that length unwritten: it was, from a loop inside it, an interpolation,
an index, a guard and an `unsafe` block. The exit grid is every exit by every
form, holder and place it can be written.

The Grasm backend computes every piece first and then appends them one at a
time (`pieces_of` and `append_all`, compiler/mir/src/lower.gr; docs/self-hosting.md
§6.41, and §6.43 for a chain of `+`). The piece grid is what that adds: every type a piece can have, each
between two calls that print, so the order they run in is seen; a piece
whose name a later piece writes; a target that is a field, an element or a
reference's value, not left and left; a piece that panics; and digits
written at every length up to and past the end of the inline buffer. The
chain and bound grids are §6.43's: every operand a chain can have, and chains
and interpolations about the length where they stop being held whole.

`m.set(k, (m.get(k) ?? d) + n)` is one lookup (`lower_map_set`; §6.44), and a
key built for it alone is never a string (§6.45). The count grids cross keys,
amounts, defaults and places: a key, an amount or a default that prints,
leaves, panics, or writes the map, the key's string or the default's
variable; a map something else holds; and what a builder not given back
would keep.

An optimisation is a promise that two paths give the same answer, and the
interpreter has neither of these, so it is the oracle by construction. What
this adds over the existing gates is breadth: empty and single-element ranges,
negative bounds, every scalar map value type, present and absent keys, a
default with a side effect, a closure that diverges part-way through,
every way of reading an appended string from inside its own interpolation,
and every way of leaving a statement or a loop that appends.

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


# The exit grid. `C` is the condition an exit is taken on, `E` the exit, an
# `i64` where it is not taken.
FN_EXITS = {
    "return": "if C { return 9 } else { 2 }",
    "fail": 'if C { fail("no") } else { 2 }',
    "try": "try may(if C { 1 } else { 0 })",
    # A closure's failure leaves the function around the method it is handed
    # to ([E-PAR-FAIL]).
    "closure": "nums.map(|v| try may(if C { 1 } else { 0 }))[0]",
}
LOOP_EXITS = {
    "break": "if C { break } else { 2 }",
    "continue": "if C { continue } else { 2 }",
}

# Every expression an exit can be nested in, short of a closure, whose own
# `return` leaves the closure alone. Two are left out, a method's argument and the
# index of a temporary: there the Rust command's native build leaks the
# receiver (docs/known-issues.md), which is not what these programs ask.
EXIT_WRAPS = {
    "block": "{ E }",
    "nested-if": "{ if n >= 0 { E } else { 0 } }",
    "else-if": "if n > 99 { 1 } else if n > 98 { 2 } else { E }",
    "condition": "if (E) > 1 { 1 } else { 0 }",
    "scrutinee": "match E { k -> k + 1 }",
    "arm": "match n { _ -> E }",
    "argument": "id(E)",
    "list": "[E][0]",
    "tuple": "[(E, 1)].len()",
    "struct": 'Pt{ a: E, b: "z" }.a',
    "map": "{ \"k\": E }.len()",
    "index": "nums[E]",
    "range": "(0..E).len()",
    "operand": "1 + (E)",
    "negated": "0 - (E)",
    "interpolation": '"<{E}>".len()',
    "unsafe": "unsafe { E }",
}

# And two that take more than one line, which an interpolation cannot hold.
EXIT_LONG_WRAPS = {
    "let": "{ let v = E\n v }",
    "guard": "match n { v if (E) > 1 -> v\n _ -> 0 }",
}

# The statement: an interpolation alone, after `+=`, after another piece, and
# in chains whose exit is in a later part, interpolated or not.
EXIT_FORMS = [
    'S = S + "a{X}b"',
    'S += "a{X}b"',
    'S = S + "{n}{u}{X}b"',
    'S = S + "p" + "a{X}b"',
    'S = S + "a{n}" + u + "b{X}c"',
    "S = S + word(n) + word(X)",
    "S += word(X)",
    'S += word(n) + "a{X}b"',
]

EXIT_CONTEXTS = {
    "once": ("    STMT\n", "n > 0", FN_EXITS),
    "for": ("    for i in 0..4 {\n        STMT\n    }\n", "i == n + 1", {**FN_EXITS, **LOOP_EXITS}),
    "while": (
        "    var i = 0 - 1\n    while i < 3 {\n        i += 1\n        STMT\n    }\n",
        "i == n + 1",
        {**FN_EXITS, **LOOP_EXITS},
    ),
}

# Who else holds the string the exit leaves: nobody, or a name given
# something else afterwards, so a box released twice is reused and seen.
EXIT_HOLDERS = [
    ("literal", '"abc"', False),
    ("short", "grown(3)", False),
    ("long", "grown(45)", False),
    ("shared-short", "grown(3)", True),
    ("shared-long", "grown(45)", True),
]

# Where in the body of a loop that only appends an exit can be: in a
# statement of its own, or in a loop inside it.
EXIT_SITES = {
    "let": "let q = X",
    "let-tuple": "let (q, z) = (X, 1)",
    "assign": "tot = X",
    "place-index": "arr[id(X)] = 1",
    "if": "if (X) > 5 { tot = 1 }",
    "for-inside": "for j in 0..2 { tot += X }",
    "while-inside": "var j = 0\n        while j < 2 { j += 1\n tot += X }",
    "for-header": "for j in 0..(X) { tot += j }",
    "unsafe": "unsafe { tot = X }",
    "own-argument": "APPEND",
}

EXIT_PRELUDE = """type Pt = {
    a: i64,
    b: str,
}

fn may(n: i64) -> i64 ! str {
    if n > 0 {
        fail("no")
    }
    2
}

fn id(n: i64) -> i64 {
    n
}

fn word(n: i64) -> str {
    "w{n}"
}

fn code(r: i64 ! str) -> i64 {
    match r {
        Ok(v) -> v
        Err(_) -> 0 - 1
    }
}

"""


def exit_append_program(context, origin, shared):
    """Every form left by every exit, and every place an exit nests.

    Each case is a function of its own, taking the string `inout`, called
    with an `n` that does not leave it where the context has one and with one
    that does.
    """
    head, cond, exits = EXIT_CONTEXTS[context]
    exprs = [(form, e) for form in EXIT_FORMS for e in exits.values()]
    exprs += [
        (form, wrap.replace("E", e))
        for form in EXIT_FORMS[:2]
        for wrap in EXIT_WRAPS.values()
        for e in list(exits.values())[::4]
    ]
    fns, calls = [], []
    for k, (form, e) in enumerate(exprs):
        stmt = form.replace("X", e.replace("C", cond)).replace("S", "s")
        fns.append(
            f"fn f{k}(inout s: str, u: str, n: i64) -> i64 ! str {{\n    let nums = [5, 6, 7]\n"
            + head.replace("STMT", stmt)
            + "    1\n}\n\n"
        )
        calls.append(
            f"        var s{k} = {origin}\n"
            + (f"        var h{k} = s{k}\n" if shared else "")
            + f"        let r{k}: i64 ! str = f{k}(s{k}, u, n)\n"
            + (f'        h{k} = "gone"\n        let t{k} = grown(44) + "Z"\n' if shared else "")
            + f'        print("{k} {{s{k}}} {{code(r{k})}}'
            + (f" {{h{k}}} {{t{k}}}" if shared else "")
            + '")\n'
        )
    return (
        SELF_PRELUDE
        + EXIT_PRELUDE
        + "".join(fns)
        + "fn main() {\n    let u = grown(2)\n    for n in 0..2 {\n"
        + "".join(calls)
        + "    }\n}\n"
    )


def exit_open_program(context, what):
    """A loop that only appends to a string, or only pushes to a list, left
    from every place in its body."""
    head, cond, exits = EXIT_CONTEXTS[context]
    ty, append, start = {
        "str": ("str", 's += "{i},"', "grown(1)"),
        "list": ("[i64]", "s.push(i)", "[7]"),
    }[what]
    own = {"str": 's += "{i}{X};"', "list": "s.push(X)"}[what]
    wraps = [("plain", "E")] + list({**EXIT_WRAPS, **EXIT_LONG_WRAPS}.items())
    fns, calls = [], []
    for site, stmt in EXIT_SITES.items():
        for wrap_name, wrap in wraps if site in ("let", "for-inside") else wraps[:1]:
            for exit_name, e in exits.items():
                # The checker refuses a failing closure in a range's bound.
                if exit_name == "closure" and (wrap_name == "range" or site == "for-header"):
                    continue
                k = len(calls)
                x = wrap.replace("E", e.replace("C", cond))
                body = append + "\n        " + stmt.replace("APPEND", own).replace("X", x)
                fns.append(
                    f"// {site}, {wrap_name}\nfn f{k}(inout s: {ty}, n: i64) -> i64 ! str {{\n"
                    + "    let nums = [5, 6, 7]\n    var tot = 0\n    var arr = [0, 0, 0, 0]\n"
                    + head.replace("STMT", body)
                    + "    tot + arr[2]\n}\n\n"
                )
                # A caller each: together their `inout` slots are more than
                # the Grasm backend takes in one frame.
                fns.append(
                    f"fn c{k}(n: i64) {{\n    var s = {start}\n    let r: i64 ! str = f{k}(s, n)\n"
                    f'    print("{k} {{s}} {{s.len()}} {{code(r)}}")\n}}\n\n'
                )
                calls.append(f"        c{k}(n)\n")
    return (
        SELF_PRELUDE
        + EXIT_PRELUDE
        + "".join(fns)
        + "fn main() {\n    for n in [0, 1, 9] {\n"
        + "".join(calls)
        + "    }\n}\n"
    )


# The piece grid. A piece of every type, and pieces that read or write names
# other pieces use: `o` is a string, `h` another holder of the target.
PIECES = [
    "{0 - 9223372036854775807 - 1}",
    "{by}",
    "{big}",
    "{1.5}",
    "{0.1 + 0.2}",
    "{n > 0}",
    "{()}",
    "{o}",
    '{"é"}',
    "{Pt{ a: n, b: o }}",
    "{[n, 2]}",
    "{(n, o)}",
    "{maybe(n)}",
    "{o}{put(o)}{o}",
    "{h}{put(h)}{h}",
    "{o.len()}{put(o)}{o.len()}",
    "{T}",
    "{T.len()}",
    "{T}{T}",
]

# What is appended to: its declaration from the string `O`, its name, and
# what is released at the end.
PIECE_TARGETS = {
    "name": ("var t = O", "t", ""),
    "field": ("var p = Pt{ a: 1, b: O }", "p.b", ""),
    "element": ("var p = [O, O]", "p[1]", ""),
    "deep": ('var p = [Bx{ p: Pt{ a: 1, b: O }, k: 2 }]', "p[0].p.b", ""),
    "reference": ("let p = ref(O)", "p.value", "release(p)"),
}

PIECE_PRELUDE = """type Bx = {
    p: Pt,
    k: i64,
}

fn say(n: i64) -> i64 {
    print("say {n}")
    n
}

fn put(inout t: str) -> str {
    t = "<" + t + ">"
    "put"
}

fn put_at(r: ref str) -> str {
    r.value = "<" + r.value + ">"
    "put"
}

fn maybe(n: i64) -> Option[i64] {
    if n > 0 { Some(n) } else { None }
}

"""


def piece_program(target, origin):
    """Every piece type and every name a piece uses, on one kind of target,
    each case a function of its own."""
    decl, name, end = PIECE_TARGETS[target]
    seqs = ["{say(1)}" + p + "{say(2)}-" for p in PIECES]
    seqs += ["{say(1)}" + "{say(2)}".join(PIECES[:13]), "", "plain", '{""}']
    fns, calls = [], []
    for x in seqs:
        for form in ('T = T + "X"', 'T += "X"'):
            k = len(calls)
            stmt = form.replace("X", x).replace("T", name)
            fns.append(
                f"fn f{k}(n: i64) {{\n    let by: u8 = 200\n    let big: u64 = 7\n"
                + "    var o = grown(2)\n"
                + f"    {decl.replace('O', origin)}\n    var h = {name}\n"
                + f"    for i in 0..2 {{\n        {stmt}\n        print(\"{k} {{{name}}} {{{name}.len()}} {{h}} {{o}}\")\n    }}\n"
                + f"    h = \"gone\"\n    let z = grown(44) + \"Z\"\n    print(\"{{{name}}} {{h}} {{z}} {{by}} {{big}} {{n}}\")\n"
                + (f"    {end}\n" if end else "")
                + "}\n\n"
            )
            calls.append(f"    f{k}(1)\n")
    return SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE + "".join(fns) + "fn main() {\n" + "".join(calls) + "}\n"


# Chains: what follows the target `T`. Pieces before, after and between other
# strings; numbers added inside a piece; brackets, whose sum is one operand;
# and the target named in a later part, which is read before the parts are
# or written by one.
CHAINS = [
    '+ "a" + "{say(1)}"',
    '+ "{say(1)}" + word(say(2)) + "{say(3)}" + o',
    '+ o + put(o) + "{o}" + put(o) + o',
    '+ "{o}{put(o)}" + o',
    '+ (o + "{say(1)}") + (put(o) + o) + "."',
    '+ "{say(1) + say(2)}" + "{1.5 + 2.0}" + "{(1 + n) * 2}"',
    '+ "" + "{n}" + ""',
    '+ word(n + 1) + word(1 + n)',
    '+ "{n}" + T',
    '+ T + "{n}"',
    '+ "x{n}" + put(T) + "{n}"',
    '+ (T + "{n}") + "y"',
    '+ "{n}" + "{T.len()}"',
    '+ "{n}" + { let q = T\n put(T) + q }',
]


def chain_program(target, origin):
    """Every chain on one kind of target, assigned back, appended, and as a
    value of its own whose leftmost string something else holds."""
    decl, name, end = PIECE_TARGETS[target]
    # What a reference names is written through a copy of the reference.
    put = "put_at(p)" if target == "reference" else "put(T)"
    fns, calls = [], []
    for c in [c.replace("put(T)", put) for c in CHAINS]:
        for form in ("T = T C", "T += D", "h = T C", "h = o C", "h = grown(2) C"):
            k = len(calls)
            stmt = form.replace("C", c).replace("D", c[2:]).replace("T", name)
            fns.append(
                f"fn f{k}(n: i64) {{\n    var o = grown(2)\n"
                + f"    {decl.replace('O', origin)}\n    var h = {name}\n"
                + f"    for i in 0..3 {{\n        {stmt}\n        print(\"{k} {{{name}}} {{{name}.len()}} {{h}} {{o}}\")\n    }}\n"
                + f"    h = \"gone\"\n    let z = grown(44) + \"Z\"\n    print(\"{{{name}}} {{h}} {{z}}\")\n"
                + (f"    {end}\n" if end else "")
                + "}\n\n"
            )
            calls.append(f"    f{k}(1)\n")
    return SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE + "".join(fns) + "fn main() {\n" + "".join(calls) + "}\n"


# How many operands a chain, and pieces an interpolation, may have before the
# mid-end stops holding them all at once (`PARTS_MAX`, compiler/mir/src/lower.gr):
# one fewer, that many, one more, and well past it. 700 is near the most `+`
# the parser takes; 5,000 pieces held at once would pass the backend's 4,095
# slots.
BOUND_CHAINS = [31, 32, 33, 34, 63, 64, 65, 66, 100, 700]
BOUND_PIECES = [31, 32, 33, 64, 100, 5000]


def bound_program(origin):
    """Chains and interpolations of lengths about the bound: grown, as values,
    and as a count's key; with calls that print first, last and either side of
    where the bound falls; the target named first or last; and left part-way."""
    fns, calls = [], []

    def add(body):
        k = len(calls)
        fns.append(f"fn f{k}(n: i64) {{\n    var o = grown(2)\n    var s = {origin}\n    var h = s\n"
                   "    var m: Map[str, i64] = map()\n"
                   + "".join(f"    {x}\n" for x in body)
                   + f'    print("{k} {{s}} {{h}} {{o}} {{m}}")\n}}\n\n')
        calls.append(f"    f{k}(1)\n")

    def chain(c, special):
        """`c` operands in turn a literal, a string, an interpolation; `special`
        at the first, the last, and the two either side of the bound's fall."""
        ops = [["\"a\"", "o", '"{n}{o}"'][i % 3] for i in range(c)]
        for at, x in special.items():
            if -c <= at < c:
                ops[at] = x
        return " + ".join(ops)

    for c in BOUND_CHAINS:
        # Counted from the right, the 32nd and the 33rd are where it falls.
        said = {0: '"{say(1)}"', -1: '"{say(4)}"', -32: "word(say(3))", -33: "put(o)"}
        out = {-1: '"{if i == 1 { break } else { i }}"', 0: '"{say(1)}"'}
        for special in (said, {**said, -1: "s"}, {**said, 0: "s"}, {**said, -33: "put(s)"}):
            add(["for i in 0..2 {", f"    s = s + {chain(c, special)}", "    if i == 0 { h = s }", "}"])
        add(["for i in 0..2 {", f"    s += {chain(c, said)}", "}"])
        add(["for i in 0..3 {", f"    s = s + {chain(c, out)}", "}"])
        add([f"let v = s + {chain(c, said)}", f"h = o + {chain(c, {**said, -1: 'put(o)'})}", 'print("{v} {v.len()}")'])
        add(["for i in 0..2 {", f"    let key = o + {chain(c, said)}", "    m.set(key, (m.get(key) ?? 0) + 1)", "}"])
    for c in BOUND_PIECES:
        text = "{say(1)}" + "".join(["{n}", "{o}", ",{n > 0}"][i % 3] for i in range(c - 2)) + "{say(2)}"
        add([f's = s + "{text}"', f's += "{text}"', f'let v = o + "{text}"', 'print("{v.len()} {s.len()}")'])
        add(["for i in 0..2 {", f'    let key = "{text}"', "    m.set(key, (m.get(key) ?? 0) + 1)", "}"])
    return SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE + "".join(fns) + "fn main() {\n" + "".join(calls) + "}\n"


def bound_frame_program():
    """What the bound is for. Every piece here is a value of its own, held in a
    slot of the frame until the last is computed, and the backend refuses a
    frame of more than 4,095 (docs/self-hosting.md §6.43): unbounded, the one
    interpolation needs 4,992 of them and the chain of short ones 5,992. The
    pieces of `bound_program` are a few variables again and again, which need
    next to none, so it does not see the bound taken away."""
    products = lambda i, n: '"' + "".join(f"{{n * {k}}}" for k in range(i + 3, i + 3 + n)) + '"'
    forms = [products(0, 5000), " + ".join(products(30 * i, 30) for i in range(200))]
    return "".join(f"fn f{k}(n: i64) {{\n    var s = \"s\"\n    for i in 0..2 {{\n        s = s + {x}\n    }}\n"
                   '    print("{s.len()} {s}")\n}\n\n' for k, x in enumerate(forms)) + "fn main() {\n    f0(3)\n    f1(3)\n}\n"


# Counting: `M.set(K, (M.get(K) ?? D) + N)`. The maps: a variable's, one in a
# field at two depths, and two this must leave alone, an element's and one
# behind a reference, which another name writes here.
COUNT_PLACES = {
    "name": ("var m = O", "m", ""),
    "field": ("var p = Cnt{ m: O, k: 2 }", "p.m", ""),
    "deep": ("var p = Deep{ c: Cnt{ m: O, k: 2 }, s: \"s\" }", "p.c.m", ""),
    "element": ("var p = [O, O]", "p[1]", ""),
    "reference": ("let p = ref(Cnt{ m: O, k: 2 })\n    let also = p", "p.m", "release(p)"),
}

# The key, evaluated as written, twice, or bound first by `let key = ...`
# (`L`), where it may do anything: write the string it is made of, or the map.
COUNT_KEYS = [
    ("", "o"),
    ("", '"new"'),
    ("", '"@a"'),
    ("", '"k{i % 2}"'),
    ("", 'ws[i % 2] + "{i % 2}{1.5}{i == 1}"'),
    ("", '"{o}" + o'),
    ("", '"k{say(i % 2)}"'),
    ("", "o + put(o)"),
    ("", '"k{M.len()}"'),
    ("", '"a key too long to be held in a box: {i % 2} {ws}"'),
    ("L", "o"),
    ("L", '"k{say(i % 2)}"'),
    ("L", 'o + "{i}" + put(o) + o'),
    ("L", '"n{M.len()}"'),
    ("L", '"g{grow(M)}"'),
    ("L", 'word(i % 2) + "."'),
]

# The amount: what it prints comes between the key and the map; it may write
# the map, by a call or in a block, the key's string, or the default's
# variable; and every sum wraps.
COUNT_STEPS = [
    "1",
    "n",
    "0 - 40000",
    "9223372036854775807",
    "say(i)",
    "say(i) * 2 + n",
    "grow(M)",
    "{ M.set(K, 70)\n M.delete(\"@a\")\n 1 }",
    "{ M = map()\n 1 }",
    "{ o = \"other\"\n 1 }",
    "M.len()",
    "put(o).len()",
    "more(d)",
    "(M.get(K) ?? 5)",
]

COUNT_DEFAULTS = ["0", "100", "0 - 7", "d", "d * 2 - n", "say(9)", "9223372036854775807"]

COUNT_PRELUDE = """type Cnt = {
    m: Map[str, i64],
    k: i64,
}

type Deep = {
    c: Cnt,
    s: str,
}

fn grow(inout m: Map[str, i64]) -> i64 {
    m.set("abc", 60)
    m.set("k1", (m.get("k1") ?? 0) + 60)
    m.set("n{m.len()}", 60)
    m.len()
}

fn grow_at(r: ref Cnt) -> i64 {
    var m = r.m
    let n = grow(m)
    r.m = m
    n
}

fn more(inout d: i64) -> i64 {
    d += 1000
    d
}

"""


def count_program(place, origin):
    """Every key and amount on one kind of place, the map shared with a copy
    taken before the first count and one taken after it."""
    decl, name, end = COUNT_PLACES[place]
    fns, calls = [], []
    for a, (bound, key) in enumerate(COUNT_KEYS):
        for b, step in enumerate(COUNT_STEPS):
            k = len(calls)
            use = "key" if bound else key
            op = "+-"[(a + b) % 2]
            d = COUNT_DEFAULTS[(a * 3 + b) % len(COUNT_DEFAULTS)]
            stmt = f"M.set({use}, (M.get({use}) ?? {d}) {op} {step.replace('K', use)})"
            if bound:
                stmt = f"let key = {key}\n        {stmt}"
            if place == "reference":
                stmt = stmt.replace("grow(M)", "grow_at(also)")
            stmt = stmt.replace("M", name)
            fns.append(
                f"fn f{k}(n: i64) {{\n    var o = grown(2)\n    var d = 3\n    let ws = [\"a\", \"b\"]\n"
                + f"    {decl.replace('O', origin)}\n    let h = {name}\n    var h2 = h\n"
                + f"    for i in 0..4 {{\n        {stmt}\n        if i == 1 {{\n            h2 = {name}\n        }}\n"
                + f"        print(\"{k} {{{name}}} {{o}} {{d}}\")\n    }}\n"
                + "    print(\"{h} {h2}\")\n"
                + (f"    {end}\n" if end else "")
                + "}\n\n"
            )
            calls.append(f"    f{k}(1)\n")
    return (
        SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE + COUNT_PRELUDE + "".join(fns)
        + "fn main() {\n" + "".join(calls) + "}\n"
    )


def count_kinds_program():
    """Counts under keys of every kind, narrower than an `i64`, in a float
    and a string, by a key in the other sum's place, and with the get's key
    or map another than the set's: each its own answer."""
    keys = [
        ("i64", "i % 3"), ("i64", "i % 2 + 5"), ("bool", "i % 2 == 0"), ("(i64, str)", '(i % 2, "k{i % 2}")'), ("u8", "by"),
        ("str", "names[i % 2].b"), ("str", '"{1.5}{()}"'),
    ]
    out = []
    for j, (ty, key) in enumerate(keys):
        out.append(f"    var a{j}: Map[{ty}, i64] = map()\n    for i in 0..5 {{\n"
                   f"        a{j}.set({key}, (a{j}.get({key}) ?? 1) + i)\n    }}\n    print(\"{{a{j}}}\")\n")
    for j, (ty, start) in enumerate([("i8", "127"), ("u8", "250"), ("i32", "2147483647"), ("u64", "7"), ("f64", "0.1"), ("str", '"z"')]):
        one = {"f64": "0.2", "str": '"y"'}.get(ty, "9")
        out.append(f"    var b{j}: Map[str, {ty}] = map()\n    for i in 0..3 {{\n"
                   f"        b{j}.set(\"k\", (b{j}.get(\"k\") ?? {start}) + {one})\n    }}\n    print(\"{{b{j}}}\")\n")
    out.append("""    var c: Map[str, i64] = map()
    var d: Map[str, i64] = map()
    d.set("q", 7)
    for i in 0..3 {
        c.set("@a", (c.get("@b") ?? 1) + 10)
        c.set("@b", (c.get("@a") ?? 1) + 10)
        c.set("q", (d.get("q") ?? 0) + 1)
        c.set("r", 1 + (c.get("r") ?? 0))
        c.set("s", (c.get("s") ?? 0) + 1 + 2)
        c.set("t", (c.get("t") ?? 1) * 3)
        let key = "u{i % 2}"
        c.set(key, (c.get(key) ?? 0) + key.len())
        let twice = "v{i % 2}"
        c.set(twice, (c.get(twice) ?? 0) + 1)
        print("{twice} {c}")
    }
    var xs = [1]
    var held = xs
    for i in 0..3 {
        xs = xs + [i] + [i, i]
        if i == 0 { held = xs }
        print("{xs} {held} {xs + held + [9]}")
    }
""")
    return (
        SELF_PRELUDE + EXIT_PRELUDE + "fn main() {\n    let by: u8 = 200\n"
        + '    let names = [Pt{ a: 1, b: "x" }, Pt{ a: 2, b: "y" }]\n' + "".join(out) + "}\n"
    )


def count_exit_program(origin, shared):
    """A count left by every exit, in its amount or its key, with the key a
    name, an interpolation, or bound first and never a string."""
    fns, calls = [], []
    exits = {**FN_EXITS, **LOOP_EXITS}
    for shape in (
        "M.set(u, (M.get(u) ?? 0) + (X))",
        'M.set("k{u}", (M.get("k{u}") ?? 0) - (X))',
        'let key = u + "{i % 2}" + u\n        M.set(key, (M.get(key) ?? 0) + (X))',
        'let key = u + "{X}" + u\n        M.set(key, (M.get(key) ?? 0) + 1)',
    ):
        for ty, name, start in (("Map[str, i64]", "m", "O"), ("Deep", "m.c.m", 'Deep{ c: Cnt{ m: O, k: 1 }, s: "s" }')):
            for e in exits.values():
                k = len(calls)
                stmt = shape.replace("X", e.replace("C", "i == n + 1")).replace("M", name)
                fns.append(
                    f"fn f{k}(inout m: {ty}, u: str, n: i64) -> i64 ! str {{\n    let nums = [5, 6, 7]\n"
                    + f"    for i in 0..4 {{\n        {stmt}\n    }}\n    1\n}}\n\n"
                    + f"fn c{k}(u: str, n: i64) {{\n    var m = {start.replace('O', origin)}\n"
                    + ("    let h = m\n" if shared else "")
                    + f"    let r: i64 ! str = f{k}(m, u, n)\n    print(\"{k} {{m}} {{code(r)}}\")\n"
                    + ('    print("{h}")\n' if shared else "")
                    + "}\n\n"
                )
                calls.append(f"        c{k}(u, n)\n")
    return (
        SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE + COUNT_PRELUDE + "".join(fns)
        + "fn main() {\n    let u = grown(2)\n    for n in 0..4 {\n" + "".join(calls) + "    }\n}\n"
    )


def count_panic_program(where, panic):
    """A count whose key or amount panics: what was printed before it."""
    key = '"k{' + panic + '}{say(2)}"' if where == "key" else '"k{say(2)}"'
    step = "say(3) + (" + panic + ")" if where == "amount" else "say(3)"
    return (
        SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE
        + "fn main() {\n    let nums = [5, 6, 7]\n    let n = nums.len()\n    var m: Map[str, i64] = map()\n"
        + f"    let key = {key}\n    m.set(key, (m.get(key) ?? 0) + {step})\n"
        + '    print("unreachable {m}")\n}\n'
    )


def piece_exit_program(origin, shared):
    """A place appended to, its statement left by every exit."""
    fns, calls = [], []
    for ty, place, start in (
        ("Pt", "p.b", "Pt{ a: 1, b: O }"),
        ("[str]", "p[1]", "[O, O]"),
        ("[Bx]", "p[0].p.b", "[Bx{ p: Pt{ a: 1, b: O }, k: 2 }]"),
    ):
        for form in ('T = T + "a{n}{u}{X}b"', 'T += "a{n}{u}{X}b"', 'T += "{T}{X}"', 'T = T + "a{n}" + u + "{X}" + "b"'):
            for exit_name, e in {**FN_EXITS, **LOOP_EXITS}.items():
                k = len(calls)
                stmt = form.replace("X", e.replace("C", "i == n + 1")).replace("T", place)
                fns.append(
                    f"fn f{k}(inout p: {ty}, u: str, n: i64) -> i64 ! str {{\n    let nums = [5, 6, 7]\n"
                    + f"    for i in 0..4 {{\n        {stmt}\n    }}\n    1\n}}\n\n"
                )
                fns.append(
                    f"fn c{k}(u: str, n: i64) {{\n    var p = {start.replace('O', origin)}\n"
                    + (f"    var h = {place}\n" if shared else "")
                    + f"    let r: i64 ! str = f{k}(p, u, n)\n"
                    + ('    h = "gone"\n    let z = grown(44) + "Z"\n    print("{h} {z}")\n' if shared else "")
                    + f'    print("{k} {{{place}}} {{code(r)}}")\n}}\n\n'
                )
                calls.append(f"        c{k}(u, n)\n")
    return (
        SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE + "".join(fns)
        + "fn main() {\n    let u = grown(2)\n    for n in 0..4 {\n" + "".join(calls) + "    }\n}\n"
    )


def piece_panic_program(form, panic):
    """A piece that panics: what the pieces before it printed, and no more."""
    stmt = form.replace("X", "{say(1)}{u}{" + panic + "}{say(2)}")
    return (
        SELF_PRELUDE + EXIT_PRELUDE + PIECE_PRELUDE
        + "fn main() {\n    let nums = [5, 6, 7]\n    let n = nums.len()\n    let u = grown(2)\n"
        + f"    var s = grown(40)\n    let h = s\n    {stmt}\n"
        + '    print("unreachable {s} {h}")\n}\n'
    )


def piece_length_program():
    """Integers of every width appended to strings of every length up to and
    past the inline buffer's 38 bytes, alone and held twice, indexed first or
    not; compared and used as a map's key, which reads an inline string's
    bytes past its text."""
    return (
        SELF_PRELUDE
        + """fn same(a: str, b: str) -> bool {
    var m: Map[str, i64] = map()
    m.set(a, 1)
    a == b and (m.get(b) ?? 0) == 1
}

fn main() {
    let nums = [0, 7, 0 - 7, 10, 99, 100, 0 - 100, 65535, 1000000007, 0 - 1234567890123, 9223372036854775807, 0 - 9223372036854775807 - 1]
    for n in 0..44 {
        for v in nums {
            var a = grown(n)
            a += "{v}"
            var b = grown(n)
            let h = b
            b = b + "{v}{v}"
            var c = "é" + grown(n)
            let at = c.substr(n, 1)
            c += "{v}"
            c += ",{n}"
            let want = "x".repeat(n) + v.to_str()
            print("{a} {a.len()} {same(a, want)} {b} {b.len()} {same(b, want + v.to_str())} {h} {at} {c} {c.len()} {c.substr(n, 3)}")
        }
    }
}
"""
    )


def count_memory_program():
    """Two million counts under a key built each time and none of its strings
    kept: a builder not given back is a few dozen bytes a turn, which no count
    of live values sees."""
    return """fn main() {
    let ws = ["alpha", "beta"]
    var m: Map[str, i64] = map()
    for i in 0..2000000 {
        let key = ws[i % 2] + "{i % 7}"
        m.set(key, (m.get(key) ?? 0) + 1)
    }
    print("{m}")
}
"""


# The most `count_memory_program` may hold at once. It needs 1.4
# megabytes; with the builder kept it holds 93, 48 bytes a turn. 32 is more
# than twenty times the first, room for another system's libc and page size,
# and a third of the second (docs/self-hosting.md §6.45).
COUNT_MEMORY_MB = 32


def peak_mb(exe):
    """The most memory a run of `exe` held, in megabytes."""
    p = subprocess.Popen([exe], stdout=subprocess.DEVNULL)
    _, _, used = os.wait4(p.pid, 0)
    p.returncode = 0
    return used.ru_maxrss / (1 << 20 if sys.platform == "darwin" else 1 << 10)


def run(cmd, timeout=240):
    # A string read from a freed box need not be UTF-8, and is to be reported.
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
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
    for context in EXIT_CONTEXTS:
        for holder, expr, shared in EXIT_HOLDERS:
            cases.append((f"exit-append/{context}/{holder}", exit_append_program(context, expr, shared)))
    for context in ("for", "while"):
        for what in ("str", "list"):
            cases.append((f"exit-open/{context}/{what}", exit_open_program(context, what)))

    for target in PIECE_TARGETS:
        for origin, expr in SELF_ORIGINS[:3]:
            cases.append((f"pieces/{target}/{origin}", piece_program(target, expr)))
    for holder, expr, shared in EXIT_HOLDERS:
        cases.append((f"pieces-exit/{holder}", piece_exit_program(expr, shared)))
    for form in ('s = s + "X"', 's += "X"', 's = s + u + "X" + u'):
        for panic in ("nums[n]", "1 / (n - 3)", 'if n > 2 { panic("stop") } else { 1 }'):
            cases.append((f"pieces-panic/{form}/{panic}", piece_panic_program(form, panic)))
    cases.append(("pieces-length", piece_length_program()))
    for target in PIECE_TARGETS:
        for origin, expr in SELF_ORIGINS[:3]:
            cases.append((f"chain/{target}/{origin}", chain_program(target, expr)))
    for origin, expr in SELF_ORIGINS[:3]:
        cases.append((f"bound/{origin}", bound_program(expr)))
    cases.append(("bound/frame", bound_frame_program()))
    for place in COUNT_PLACES:
        for origin, expr in (("empty", "map()"), ("held", '{ "abc": 1, "k0": 2, "@a": 3 }')):
            cases.append((f"count/{place}/{origin}", count_program(place, expr)))
    cases.append(("count-kinds", count_kinds_program()))
    for origin, expr in (("empty", "map()"), ("held", '{ "xx": 1, "kxx": 40000 }')):
        for shared in (False, True):
            cases.append((f"count-exit/{origin}/{'shared' if shared else 'alone'}", count_exit_program(expr, shared)))
    for where in ("key", "amount"):
        for panic in ("nums[n]", "1 / (n - 3)", 'if n > 2 { panic("stop") } else { 1 }'):
            cases.append((f"count-panic/{where}/{panic}", count_panic_program(where, panic)))

    cases.append(("count-memory", count_memory_program()))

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
            if name == "count-memory":
                # GRASM's own build, and the backend under test's (`S3=`).
                built = [("native", exe)]
                if not s3.not_here and s3.target != "x86_64" and os.path.exists(s3.exe):
                    built.append(("the Grasm backend", s3.exe))
                for who, path_ in built:
                    mb = peak_mb(path_)
                    print(f"{name}: {who} held {mb:.1f} MB at most, of {COUNT_MEMORY_MB}")
                    if mb > COUNT_MEMORY_MB:
                        bad.append(name)
                        print(f"KEEPS MEMORY {name}: {who}")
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
