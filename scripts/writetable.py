#!/usr/bin/env python3
"""Every kind of thing a name can stand for, against every way to write to it.

A write goes where the program can see it, or it is refused
([T-LET-IMMUTABLE], [T-VAR-MUTABLE], [T-PARAM-LET], [T-INOUT-MUTABLE],
[T-MUTATE-PLACE], [T-CAPTURE-WRITE], docs/self-hosting.md §6.83). The two that
were found accepted and lost, a constant and a declared function, had each
fallen between the kinds of name a checker had thought of. So the kinds are
written down here (`KINDS`), and the writes (`WRITES`), and one small program
is made for each pair:

  * a `var`, an `inout` parameter, and an actor's field in a method that takes
    `inout self` may be written, and every other name must be refused;
  * `check` must print what the Rust command prints, every word and place;
  * the writes that are accepted must be seen, by `grasm run` and by the
    program built: each prints the name before and after, and for an `inout`
    parameter the caller's;
  * each kind's program without the write must be accepted, so that a cell is
    refused for its write.

    scripts/writetable.py [--table] [--keep DIR]

`GRASM=` names the command that runs and builds; `FRONT=` a built frontend, to
which alone the refusals are held (scripts/diagcontrols.sh); `--front` one
that is held to everything. `--table` prints
the table, a line a kind.
"""

import argparse
import collections
import concurrent.futures
import importlib.util as _ilu
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = _ilu.spec_from_file_location("fuzz_diag", os.path.join(ROOT, "scripts", "fuzz_diag.py"))
diag = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(diag)

# The types: a value, how one is shown, and what the value shows as.
TYPES = {
    "i64": ("1", "{x}", "1"),
    "[i64]": ("[1, 2]", "{x}", "[1, 2]"),
    "[[i64]]": ("[[1], [2]]", "{x}", "[[1], [2]]"),
    "Box": ("Box{ n: 1, xs: [1] }", "{x.n} {x.xs}", "1 [1]"),
    "fn(i64) -> i64": ("|v| v + 1", "{x(1)}", "2"),
    "Option[i64]": ("Some(1)", "{x ?? 0}", "1"),
    "Color": ("Green(1)", "{shade(x)}", "1"),
    "Map[str, i64]": ('{"a": 1}', "{x}", "{a: 1}"),
}
# What a callee writes, by type: the statement and what the value then shows.
CHANGE = {
    "i64": ("x += 4", "5"),
    "[i64]": ("x.push(5)", "[1, 2, 5]"),
    "[[i64]]": ("x.push([5])", "[[1], [2], [5]]"),
    "Box": ("x.n = 5", "5 [1]"),
    "fn(i64) -> i64": ("x = |v| v + 4", "5"),
    "Option[i64]": ("x = Some(5)", "5"),
    "Color": ("x = Green(5)", "5"),
    "Map[str, i64]": ('x.set("b", 5)', "{a: 1, b: 5}"),
}
SHORT = {t: s for t, s in zip(TYPES, ["num", "list", "lists", "box", "func", "opt", "color", "map"])}


def writes():
    """(name, type, statement, what the value then shows)."""
    out = []
    new = {"i64": ("5", "5"), "[i64]": ("[5]", "[5]"), "[[i64]]": ("[[5]]", "[[5]]"),
           "Box": ("Box{ n: 5, xs: [] }", "5 []"), "fn(i64) -> i64": ("|v| v + 4", "5"),
           "Option[i64]": ("None", "0"), "Color": ("Red", "0"), "Map[str, i64]": ('{"c": 5}', "{c: 5}")}
    for t in TYPES:
        out.append((f"x = v, {SHORT[t]}", t, f"x = {new[t][0]}", new[t][1]))
    out += [
        ("x += v", "i64", "x += 4", "5"),
        ("x[i] = v", "[i64]", "x[0] = 5", "[5, 2]"),
        ("x[i] += v", "[i64]", "x[0] += 4", "[5, 2]"),
        ("x[i][j] = v", "[[i64]]", "x[0][0] = 5", "[[5], [2]]"),
        ("x.f = v", "Box", "x.n = 5", "5 [1]"),
        ("x.f[i] = v", "Box", "x.xs[0] = 5", "1 [5]"),
        ("x.push(v)", "[i64]", "x.push(5)", "[1, 2, 5]"),
        ("x.pop()", "[i64]", "let _ = x.pop()", "[1]"),
        ("x.sort_by(f)", "[i64]", "x.sort_by(|v| 0 - v)", "[2, 1]"),
        ("x.set(k, v)", "Map[str, i64]", 'x.set("b", 5)', "{a: 1, b: 5}"),
        ("x[i].push(v)", "[[i64]]", "x[0].push(5)", "[[1, 5], [2]]"),
        ("x.f.push(v)", "Box", "x.xs.push(5)", "1 [1, 5]"),
    ]
    for t in TYPES:
        s = SHORT[t]
        out.append((f"f(x), {s}", t, f"to_{s}(x)", CHANGE[t][1]))
        out.append((f"x.f(), {s}", t, f"x.to_{s}()", CHANGE[t][1]))
        out.append((f"k.f(x), {s}", t, f"Keeper(1).put_{s}(x)", CHANGE[t][1]))
    out += [
        ("f(x[i])", "[i64]", "to_num(x[0])", "[5, 2]"),
        ("x[i].f()", "[[i64]]", "x[0].to_ones()", "[[1, 5], [2]]"),
        ("f(x.f)", "Box", "to_num(x.n)", "5 [1]"),
        ("x.f.f()", "Box", "x.xs.to_ones()", "1 [1, 5]"),
    ]
    return out


COMMON = """type Box = { n: i64, xs: [i64] }

type Color =
    | Red
    | Green(n: i64)

fn shade(c: Color) -> i64 {
    match c {
        Red -> 0
        Green(n) -> n
    }
}

fn apply(f: fn(i64) -> i64) -> i64 {
    f(1)
}

fn to_ones(inout x: [i64]) {
    x.push(5)
}

"""
for _t, (_w, _) in CHANGE.items():
    COMMON += f"fn to_{SHORT[_t]}(inout x: {_t}) {{\n    {_w}\n}}\n\n"
COMMON += "actor Keeper(k: i64) {\n    var n: i64 = k\n"
for _t, (_w, _) in CHANGE.items():
    COMMON += f"\n    fn put_{SHORT[_t]}(inout self, inout x: {_t}) {{\n        {_w}\n    }}\n"
COMMON += "}\n\n"

# A kind of name: whether it may be written, and its program; `may` is true, false, or asked
# of each write. @ is the cell's
# number, $T the type, $V the value, $W the write and $R the line that prints
# the name; `x` in the write and the line is replaced by the name's spelling.
# Every program is a declaration `fn cell@()` and what it needs.
KINDS = collections.OrderedDict()


# A write that lends the name, or a part of it, to a callee.
def lends(w):
    return "f(" in w[0]


# An actor's state is behind its handle, a `ref`: it is written there, and
# never lent ([T-INOUT-REF]).
def in_actor(w):
    return not lends(w)


# In a region no handle of an actor is used ([T-REGION-REF]), and no function
# handed to a call ([T-REGION-FOREIGN]).
def in_region(w):
    return not w[0].startswith("k.f(") and not (lends(w) and w[0].endswith("func"))


def kind(name, text, spelling="x", may=False, types=None, imports=False):
    KINDS[name] = (text, spelling, may, types, imports)


V = "fn cell@() {\n    %s\n}\n"
kind("var", V % "var x: $T = $V\n    $W\n    $R", may=True)
kind("var, in a block inside", V % "var x: $T = $V\n    if true {\n        $W\n    }\n    $R", may=True)
kind("inout parameter", "fn go@(inout x: $T) {\n    $W\n    $R\n}\n\n" + V % "var c: $T = $V\n    go@(c)\n    $C", may=True)
kind("actor field, inout self", "actor Act@(k: i64) {\n    var x: $T = $V\n\n    fn go(inout self) {\n        $W\n    }\n\n    fn see(self) {\n        $R\n    }\n}\n\n"
     + V % "let a = Act@(1)\n    a.go()\n    a.see()", "self.x", may=in_actor)
kind("actor field, self", "actor Act@(k: i64) {\n    var x: $T = $V\n\n    fn go(self) {\n        $W\n        $R\n    }\n}\n\n" + V % "Act@(1).go()", "self.x", may=in_actor)
kind("actor parameter", "actor Act@(x: $T) {\n    var n: i64 = {\n        $W\n        $R\n        1\n    }\n\n    fn go(self) -> i64 {\n        self.n\n    }\n}\n\n"
     + V % "print(Act@($V).go())")
kind("let", V % "let x: $T = $V\n    $W\n    $R")
kind("let, two names", V % "let given: ($T, i64) = ($V, 1)\n    let (x, y) = given\n    $W\n    $R\n    print(y)")
kind("parameter", "fn go@(x: $T) {\n    $W\n    $R\n}\n\n" + V % "go@($V)")
kind("own parameter", "fn go@(own x: $T) {\n    $W\n    $R\n}\n\n" + V % "go@($V)")
kind("self", "interface Go@ {\n    fn go(self) / {io}\n}\n\ntype Me@ = { x: $T }\n\nimpl Go@ for Me@ {\n    fn go(self) / {io} {\n        $W\n        $R\n    }\n}\n\n"
     + V % "let m = Me@{ x: $V }\n    m.go()", "self.x")
kind("for", V % "let all: [$T] = [$V]\n    for x in all {\n        $W\n        $R\n    }")
kind("for, two names", V % "let all: [($T, i64)] = [($V, 1)]\n    for (x, y) in all {\n        $W\n        $R\n        print(y)\n    }")
kind("for, a range", V % "for x in 1..2 {\n        $W\n        $R\n    }", types=["i64"])
kind("match, Some(x)", V % "let given: Option[$T] = Some($V)\n    match given {\n        Some(x) -> {\n            $W\n            $R\n        }\n        None -> ()\n    }")
kind("match, a variant's field", "type Has@ =\n    | Has@(x: $T)\n    | Not@\n\n"
     + V % "let given = Has@($V)\n    match given {\n        Has@(x) -> {\n            $W\n            $R\n        }\n        Not@ -> ()\n    }")
kind("match, a name for all", V % "let given: Option[$T] = Some($V)\n    match given ?? $V {\n        x -> {\n            $W\n            $R\n        }\n    }", types=["i64", "Option[i64]", "Color"])
kind("closure parameter", "fn with@(f: fn($T) -> i64 / {io}) -> i64 / {io} {\n    f($V)\n}\n\n" + V % "print(with@(|x| {\n        $W\n        $R\n        1\n    }))")
kind("captured var", V % "var x: $T = $V\n    let f = |k| {\n        $W\n        k + 1\n    }\n    print(f(1))\n    $R")
kind("captured let", V % "let x: $T = $V\n    let f = |k| {\n        $W\n        k + 1\n    }\n    print(f(1))\n    $R")
kind("captured inout parameter", "fn go@(inout x: $T) {\n    let f = |k| {\n        $W\n        k + 1\n    }\n    print(f(1))\n    $R\n}\n\n" + V % "var c: $T = $V\n    go@(c)")
kind("captured constant", "let K@: $T = $V\n\n" + V % "let f = |k| {\n        $W\n        k + 1\n    }\n    print(f(1))\n    $R", "K@")
ASK = "effect Ask@ {\n    fn ask@(v: $T) -> i64\n}\n\n"
kind("handler's parameter", ASK + V % "let h = Ask@Handler{ ask@: |x| {\n        $W\n        $R\n        1\n    } }\n    with Ask@ handled_by h {\n        print(Ask@.ask@($V))\n    }")
kind("handler's captured var", ASK + V % "var x: $T = $V\n    let h = Ask@Handler{ ask@: |v| {\n        $W\n        1\n    } }\n    with Ask@ handled_by h {\n        print(Ask@.ask@($V))\n    }\n    $R")
kind("var outside a with, written inside", ASK + V % "var x: $T = $V\n    with Ask@ handled_by Ask@Handler{ ask@: |v| 1 } {\n        $W\n        print(Ask@.ask@($V))\n    }\n    $R", may=True)
kind("var outside a region", V % "var x: $T = $V\n    let n = region {\n        $W\n        1\n    }\n    print(n)\n    $R")
kind("var of a region", V % "let n = region {\n        var x: $T = $V\n        $W\n        $R\n        1\n    }\n    print(n)", may=in_region)
kind("var outside a spawn", V % "var x: $T = $V\n    parallel {\n        spawn {\n            $W\n        }\n    }\n    $R", may=True)
kind("var outside a go", V % "var x: $T = $V\n    concurrent {\n        go {\n            $W\n        }\n    }\n    $R")
kind("var of a spawn", V % "parallel {\n        spawn {\n            var x: $T = $V\n            $W\n            $R\n        }\n    }", may=True)
kind("constant", "let K@: $T = $V\n\n" + V % "$W\n    $R", "K@")
kind("constant, in another's block", "let K@: $T = $V\n\nlet L@ = {\n    $W\n    1\n}\n\n" + V % "print(L@)", "K@")
kind("imported constant", V % "$W\n    $R", "parts.$S", imports=True)
kind("declared function", "fn named@(v: i64) -> i64 {\n    v + 1\n}\n\n" + V % "$W\n    print(named@(1))", "named@")
kind("imported function", V % "$W\n    print(parts.named(1))", "parts.named", imports=True)
kind("built-in function", V % "$W\n    print(1)", "print")
kind("built-in method", V % "$W\n    print([1].len())", "len")
kind("built-in constant", V % "$W\n    print(pi() > 3.0)", "pi")
kind("type", V % "$W\n    print(1)", "Box")
kind("built-in type", V % "$W\n    print(1)", "i64")
kind("variant with nothing", V % "$W\n    print(shade(Red))", "Red")
kind("variant with a value", V % "$W\n    print(shade(Green(1)))", "Green")
kind("variant by its type", V % "$W\n    print(shade(Color.Red))", "Color.Red")
kind("None", V % "$W\n    print(1)", "None")
kind("module", V % "$W\n    print(parts.named(1))", "parts", imports=True)
kind("effect", ASK + V % "with Ask@ handled_by Ask@Handler{ ask@: |v| 1 } {\n        $W\n        print(Ask@.ask@($V))\n    }", "Ask@")
kind("effect operation", ASK + V % "with Ask@ handled_by Ask@Handler{ ask@: |v| 1 } {\n        $W\n        print(Ask@.ask@($V))\n    }", "Ask@.ask@")
kind("handler type", ASK + V % "$W\n    print(1)", "Ask@Handler")
kind("actor type", V % "$W\n    print(1)", "Keeper")
kind("handler that with holds", ASK + V % "let h = Ask@Handler{ ask@: |v| 1 }\n    with Ask@ handled_by h {\n        $W\n        print(Ask@.ask@($V))\n    }", "h")
kind("interface", "interface Go@ {\n    fn go(self)\n}\n\n" + V % "$W\n    print(1)", "Go@")
kind("test's parameter", 'test "cell@" (x: $T) {\n    $W\n    $R\n}\n\n' + V % "print(1)", types=["i64", "[i64]", "[[i64]]"])
kind("nothing", V % "$W\n    print(1)", "nowhere")

PARTS = "fn hidden(v: i64) -> i64 {\n    v\n}\n\npub fn named(v: i64) -> i64 {\n    v + hidden(1)\n}\n\n"
for _t, (_v, _, _) in TYPES.items():
    PARTS += f"pub let KEPT_{SHORT[_t].upper()}: {_t} = {_v}\n"


def named(text, spelling):
    """`x`, where it is a word of its own, spelled `spelling`."""
    out, i = "", 0
    while i < len(text):
        c = text[i]
        if c == "x" and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] in "_.")) and not text[i + 1:i + 2].isalnum() and text[i + 1:i + 2] != "_":
            out += spelling
        else:
            out += c
        i += 1
    return out


def cell(k, w, n):
    """The declarations of one cell: `w` None for the kind's own program."""
    text, spelling, _, _, _ = KINDS[k]
    _, t, stmt, _ = w
    v, shown, _ = TYPES[t]
    spelling = spelling.replace("$S", "KEPT_" + SHORT[t].upper())
    if KINDS[k][4]:
        shown = shown.replace("x(1)", "apply(x)")
    line = 'print("' + shown + '")'
    out = text.replace("$W", named(stmt, spelling) if stmt else "let _ = 0")
    out = out.replace("$R", named(line, spelling)).replace("$C", named(line, "c")).replace("$V", v).replace("$T", t)
    return out.replace("@", str(n))


def program(k, cells):
    head = "import parts\n\n" if KINDS[k][4] else ""
    body = "".join(d + "\n" for d in cells)
    calls = "".join(f"    cell{n}()\n" for n in range(len(cells)))
    return head + COMMON + body + "fn main() {\n" + calls + "}\n"


def expected(k, shows):
    """What the accepted cells of `k` print, in order."""
    extra = {"inout parameter": lambda s: [s, s], "var outside a with, written inside": lambda s: ["1", s], "var of a region": lambda s: [s, "1"]}
    out = []
    for s in shows:
        out += extra.get(k, lambda s: [s])(s)
    return "".join(x + "\n" for x in out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--keep")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--rust", help="the Rust command to ask in place of RUST_FINAL's")
    ap.add_argument("--front", help="a built frontend, everything else asked as well")
    args = ap.parse_args()
    work = args.keep or tempfile.mkdtemp()
    os.makedirs(work, exist_ok=True)
    failed = []
    try:
        alone = os.environ.get("FRONT")
        front = alone or args.front or diag.build_front(work)
        with open(os.path.join(work, "parts.gr"), "w") as f:
            f.write(PARTS)
        cells = []
        for ki, (k, (_, _, may, types, _)) in enumerate(KINDS.items()):
            ws = [w for w in writes() if types is None or w[1] in types]
            for t in dict.fromkeys(w[1] for w in ws):
                cells.append((ki, k, (f"nothing, {SHORT[t]}", t, None, TYPES[t][2]), True))
            cells += [(ki, k, w, may(w) if callable(may) else may) for w in ws]

        ref = args.rust or (None if alone else diag.REF())

        def one(i):
            ki, k, w, _ = cells[i]
            path = os.path.join(work, f"c{i}.gr")
            with open(path, "w") as f:
                f.write(program(k, [cell(k, w, 0)]))
            got = diag.run([front, "check", path])
            want = got if alone else diag.run([ref, "check", path])
            return got, want

        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            answers = list(pool.map(one, range(len(cells))))
        counts = collections.Counter()
        row = collections.defaultdict(list)
        good = collections.defaultdict(list)
        for i, (ki, k, w, may) in enumerate(cells):
            got, want = answers[i]
            accepted = got[0] == 0
            why = None
            if got[0] not in (0, 1) or want[0] not in (0, 1):
                why = f"exit {got[0]} and {want[0]}"
            elif accepted != may:
                first = (got[1] + got[2]).decode().split("\n")[0]
                why = "accepted, and no name of this kind may be written" if accepted else f"refused: {first}"
                if (want[0] == 0) != accepted:
                    why += " (the Rust command does not)"
            elif got != want:
                why = "the Rust command accepts it" if want[0] == 0 else "the Rust command says it otherwise"
            counts["accepted" if accepted else "refused"] += 1
            if w[2] is not None:
                row[k].append(("w" if accepted else ".") if why is None else "!")
            if why:
                failed.append((k, w[0], f"c{i}.gr", why))
            if accepted and not why:
                good[k].append(w)
        if args.table:
            for k in KINDS:
                print(f"{k:36} {''.join(row[k])}")
        # What is accepted is seen, run and built.
        ran = built = 0
        if not alone:
            def play(k):
                ws = [w for w in good[k] if w[2] is not None] if KINDS[k][2] else []
                if not ws:
                    return k, 0, []
                path = os.path.join(work, f"k{list(KINDS).index(k)}.gr")
                with open(path, "w") as f:
                    f.write(program(k, [cell(k, w, n) for n, w in enumerate(ws)]))
                want = expected(k, [w[3] for w in ws]).encode()
                bad = []
                got = diag.run([diag.GRASM, "run", path])
                if got[0] != 0 or got[1] != want:
                    bad.append((k, "run", path, differs(got, want)))
                made = diag.run([diag.GRASM, "build", path, "--native", "-o", path[:-3]])
                got = diag.run([path[:-3]]) if made[0] == 0 else made
                if got[0] != 0 or got[1] != want:
                    bad.append((k, "built", path, differs(got, want)))
                return k, len(ws), bad

            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                for k, n, bad in pool.map(play, KINDS):
                    failed += bad
                    ran += n
                    built += n
        # A line a kind and reason, with the writes it came with.
        groups = collections.OrderedDict()
        for k, w, path, why in failed:
            groups.setdefault((k, why.split("error: ")[-1]), []).append((w, os.path.basename(path)))
        for (k, why), at in list(groups.items())[:40]:
            print(f"WRITETABLE FAILED: {k}: {why} -- {len(at)}: " + ", ".join(f"{w} ({p})" for w, p in at[:6]))
        kinds = len(KINDS)
        print(f"kinds: {kinds}   writes: {len(writes())}   programs: {len(cells)}   accepted: {counts['accepted']}   refused: {counts['refused']}   "
              f"writes seen: {ran} run, {built} built   failed: {len(failed)}")
        if kinds < 52 or counts["refused"] < 1500 or (not alone and ran < 280):
            print("WRITETABLE FAILED: too little made")
            return 1
        return 1 if failed else 0
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)


def differs(got, want):
    if got[1] == want:
        return f"exit {got[0]}: {got[2].decode()[:160]}"
    a, b = got[1].decode().split("\n"), want.decode().split("\n")
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"exit {got[0]}, line {i + 1}: `{x}`, not `{y}` {got[2].decode()[:160]}"
    return f"exit {got[0]}, {len(a)} lines, not {len(b)}: {got[2].decode()[:200]}"


if __name__ == "__main__":
    sys.exit(main())
