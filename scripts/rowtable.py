#!/usr/bin/env python3
"""Every way a function can come to perform an effect, against every use of it.

A function's type says what calling it performs ([T-FN-TYPE-ROW]), and that is
what keeps a function that prints off `par_map`'s threads and out of a place
that says it performs nothing. The first answer about each function is made
without types, so what a call through a field, a parameter or a method performs
is found later, and has to get into the type all the same
(docs/self-hosting.md §6.95). So the ways are written down here (`WAYS`), and
the uses (`USES`), and one small program is made for each pair and each way to
hand the function over: by name, from another module, as a closure that calls
it, and as a closure with the call in it.

  * where a use says the function performs nothing, the program is refused, for
    its effect and in the words of the two commands alike;
  * where it says nothing of the kind, the program is accepted, and prints the
    same run and built, ten times out of ten: the elements and tasks do work
    before they print, most of it first, so that several at once are seen;
  * the same way with a function that performs nothing is accepted everywhere,
    so that a program is refused for its effect and for nothing else.

    scripts/rowtable.py [--table] [--keep DIR]

`GRASM=` names the command that runs and builds; `FRONT=` a built frontend, to
which alone the table is held (scripts/diagcontrols.sh); `--front` one that is
held to everything; `--rust` the command it is compared with, in place of
RUST_FINAL's. `--table` prints the table, a line a way.
"""

import argparse
import collections
import concurrent.futures
import importlib.util as _ilu
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = _ilu.spec_from_file_location("fuzz_diag", os.path.join(ROOT, "scripts", "fuzz_diag.py"))
diag = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(diag)

TIMES = 10
COUNT = 24

# `/ {io}` is written as $R, and is nothing in a quiet program; `say` prints
# there and not here.
COMMON = """type Say = fn(i64) -> i64$R

type Box = { f: fn(i64) -> i64$R, k: i64 }

type Held =
    | Held(f: Say, k: i64)
    | Bare

interface Told {
    fn told(self) -> i64$R
}

type Coin = { k: i64 }

impl Told for Coin {
    fn told(self) -> i64$R {
        say(self.k)
    }
}

actor Teller(k: i64) {
    var held: i64 = k

    fn told(self) -> i64 {
        say(self.held)
    }

    fn again(self) -> i64 {
        self.told()
    }
}

effect Give {
    fn give() -> fn(i64) -> i64$R
}

effect Ask {
    fn ask(k: i64) -> i64
}

fn work(k: i64) -> i64 {
    var s = k
    for i in 0..(%d - k) * 900 {
        s = (s * 31 + i) %% 1000003
    }
    s
}

fn say(k: i64) -> i64 {
    let s = work(k)
    $P
    k + s * 0
}

fn gen[T: Told](t: T) -> i64 {
    t.told()
}

""" % COUNT

# A way: the type of an element, the `k`th one, and what is done with it, `e`;
# `more` is what the way declares besides.
WAYS = collections.OrderedDict()


def way(name, elem, made, body, more=""):
    WAYS[name] = (elem, made, body, more)


BOX = ("Box", "Box{ f: say, k: k }")
way("a direct call", "i64", "k", "say(e)")
way("a field", *BOX, "e.f(e.k)")
way("a field, read first", *BOX, "{\n        let g = e.f\n        g(e.k)\n    }")
way("a field of a field", "Deep", "Deep{ b: Box{ f: say, k: k } }", "e.b.f(e.b.k)", "type Deep = { b: Box }\n\n")
way("a parameter", "Say", "(|v| say(v + k))", "e(0)")
way("a named type's parameter", "fn(i64) -> i64$R", "(|v| say(v + k))", "e(0)")
way("an actor's method", "i64", "k", "Teller(e).told()")
way("an actor's method that calls its own", "i64", "k", "Teller(e).again()")
way("an actor handed over", "Teller", "Teller(k)", "e.told()")
way("an actor in a list made there", "i64", "k", "[Teller(e)][0].told()")
way("an impl's method", "Coin", "Coin{ k: k }", "e.told()")
way("a bounded method", "Coin", "Coin{ k: k }", "gen(e)")
way("a list's element", "([Say], i64)", "([say], k)", "{\n        let (fs, n) = e\n        fs[0](n)\n    }")
way("a list's elements, one by one", "([Say], i64)", "([say], k)",
    "{\n        let (fs, n) = e\n        var t = 0\n        for f in fs {\n            t += f(n)\n        }\n        t\n    }")
way("a map's value", "(Map[str, Say], i64)", '({"a": say}, k)',
    '{\n        let (m, n) = e\n        match m.get("a") {\n            Some(f) -> f(n)\n            None -> 0\n        }\n    }')
way("a tuple's part", "(Say, i64)", "(say, k)", "e.0(e.1)")
way("a tuple's part, by name", "(Say, i64)", "(say, k)", "{\n        let (f, n) = e\n        f(n)\n    }")
way("an Option's content", "(Option[Say], i64)", "(Some(say), k)",
    "match e.0 {\n        Some(f) -> f(e.1)\n        None -> 0\n    }")
way("a variant's part", "Held", "Held(say, k)", "match e {\n        Held(f, n) -> f(n)\n        Bare -> 0\n    }")
way("a handler's operation", "AskHandler", "AskHandler{ ask: |v| say(v + k) }",
    "{\n        var t = 0\n        with Ask handled_by e {\n            t = Ask.ask(0)\n        }\n        t\n    }")
way("a function an operation gives", "GiveHandler", "GiveHandler{ give: || |v| say(v + k) }",
    "{\n        var t = 0\n        with Give handled_by e {\n            let f = Give.give()\n            t = f(0)\n        }\n        t\n    }")
way("a function a function gives", "fn(i64) -> Say$R", "(|n| |v| say(v + n + k))", "{\n        let f = e(0)\n        f(0)\n    }")
way("a closure inside", *BOX, "{\n        let g = |v| e.f(v)\n        g(e.k)\n    }")
way("a closure inside, handed on", *BOX, "[e.k].map(|v| e.f(v))[0]")
way("two functions away", *BOX, "near(e)", "fn near(b: Box) -> i64 {\n    far(b)\n}\n\nfn far(b: Box) -> i64 {\n    b.f(b.k)\n}\n\n")
way("a function that calls itself", *BOX, "down(e, 1)",
    "fn down(b: Box, n: i64) -> i64 {\n    if n > 0 {\n        down(b, n - 1)\n    } else {\n        b.f(b.k)\n    }\n}\n\n")

way("an actor's method, a field, an impl's method", "i64", "k", "Keeper(Kept{ f: by_impl, c: Coin{ k: e } }).told()",
    "type Kept = { f: fn(Coin) -> i64$R, c: Coin }\n\nfn by_impl(c: Coin) -> i64 {\n    c.told()\n}\n\n"
    "actor Keeper(k: Kept) {\n    var held: Kept = k\n\n    fn told(self) -> i64 {\n        let k = self.held\n        k.f(k.c)\n    }\n}\n\n")
# Three rounds of the check: `near`'s type first, and then what `h` performs.
way("a closure given the function", *BOX, "{\n        let q = near\n        let h = |g, x| g(x)\n        h(q, e)\n    }",
    "fn near(b: Box) -> i64 {\n    b.f(b.k)\n}\n\n")

# How the function is handed over: $F is `made`, the function that takes an
# element; $B is what it does.
BY = collections.OrderedDict([
    ("name", "made"), ("module", "made"), ("closure", "|e| made(e)"), ("in the closure", "|e| $B"),
])

# A use: what is written with $F, whether what it says is that the function
# performs nothing, and what it declares. @ is the use's number.
USES = collections.OrderedDict()


def use(name, text, pure, more=""):
    USES[name] = (text, pure, more)


use("par_map", "print(items().par_map($F))", True)
use("par_filter", "print(items().par_filter(|e| {\n        let f: fn($T) -> i64$R = $F\n        f(e) > 3\n    }).len())", True)
use("a parameter that performs nothing", "print(pure@($F, items()))", True,
    "fn pure@(f: fn($T) -> i64, xs: [$T]) -> [i64] {\n    xs.par_map(f)\n}\n\n")
use("a parameter / {}", "print(pure@($F, items()))", True,
    "fn pure@(f: fn($T) -> i64 / {}, xs: [$T]) -> [i64] {\n    xs.map(f)\n}\n\n")
use("a field that performs nothing", "let p = Pure@{ f: $F }\n    print(items().map(|e| p.f(e)))", True,
    "type Pure@ = { f: fn($T) -> i64 }\n\n")
use("a list that performs nothing", "let fs: [fn($T) -> i64] = [$F]\n    print(items().map(|e| fs[0](e)))", True)
use("a name that performs nothing", "let g: fn($T) -> i64 = $F\n    print(items().map(g))", True)
use("an answer that performs nothing", "print(items().map(give@()))", True, "fn give@() -> fn($T) -> i64 {\n    $F\n}\n\n")
use("an answer, named first", "let g = give@()\n    print(items().map(g))", True, "fn give@() -> fn($T) -> i64 {\n    $F\n}\n\n")
use("a function / {}", "print(all@(items()))", True, "fn all@(xs: [$T]) -> [i64] / {} {\n    xs.map($F)\n}\n\n")
use("a constant", "print(FIRST@)", True, "let FIRST@: i64 = {\n    let f: fn($T) -> i64$R = $F\n    f(item(3))\n}\n\n")
use("net_workers", "print(net_workers(4, |n| {\n        let f: fn($T) -> i64$R = $F\n        f(item(n))\n    }))", True)
use("map", "print(items().map($F))", False)
use("par_map of a quiet part", "print(items().map($F).par_map(|v| v * 2))", False)
use("spawn", "let f: fn($T) -> i64$R = $F\n    var a = 0\n    var b = 0\n    var c = 0\n    parallel {\n        spawn {\n            a = f(item(1))\n        }\n"
    "        spawn {\n            b = f(item(9))\n        }\n        spawn {\n            c = f(item(20))\n        }\n    }\n    print(\"{a} {b} {c}\")", False)
use("spawn, by its call", "var a = 0\n    var b = 0\n    var c = 0\n    parallel {\n        spawn {\n            a = calls@(1)\n        }\n"
    "        spawn {\n            b = calls@(9)\n        }\n        spawn {\n            c = calls@(20)\n        }\n    }\n    print(\"{a} {b} {c}\")", False,
    "fn calls@(n: i64) -> i64 {\n    let f: fn($T) -> i64$R = $F\n    f(item(n))\n}\n\n")
use("go", "concurrent {\n        go {\n            print(calls@(1))\n        }\n        go {\n            print(calls@(20))\n        }\n    }", False,
    "fn calls@(n: i64) -> i64 {\n    let f: fn($T) -> i64$R = $F\n    f(item(n))\n}\n\n")

# What the Rust command's native build refuses, in these words, though `grasm
# run` runs it (docs/known-issues.md, S3): it is held to them, and the Grasm
# command to building it.
NOT_BUILT = {"an answer that performs nothing": "does not yet support map/filter with a non-literal closure"}

# What the language refuses of a pair for a reason that is not the effect, with
# the words it is refused in; the quiet program is refused so as well.
OTHER = {
    ("an actor handed over", "par_map"): "reaches a `ref`",
    ("an actor handed over", "par_filter"): "reaches a `ref`",
    ("an actor handed over", "a parameter that performs nothing"): "reaches a `ref`",
}


def finish(text, elem, loud):
    text = text.replace("$T", elem).replace("$R", " / {io}" if loud else "")
    return text.replace("$P", 'print("said {k}")' if loud else "let _ = k")


def program(w, us, by, loud):
    """The program of way `w` and the uses `us`, and the module it imports, or None."""
    elem, item, body, more = WAYS[w]
    head = COMMON + more + "fn made(e: $T) -> i64 {\n    $B\n}\n\nfn item(k: i64) -> $T {\n    " + item + "\n}\n\n"
    head += f"fn items() -> [$T] {{\n    var out: [$T] = []\n    for k in 0..{COUNT} {{\n        out.push(item(k))\n    }}\n    out\n}}\n"
    tail, calls = "", ""
    for u in us:
        text, _, decls = USES[u]
        n = str(list(USES).index(u))
        tail += (decls + "fn use_@() {\n    " + text + "\n}\n\n").replace("@", n)
        calls += f"    use_{n}()\n"
    tail = tail.replace("$F", BY[by]) + "fn main() {\n" + calls + "}\n"
    head, tail = (finish(x.replace("$B", body), elem, loud) for x in (head, tail))
    if by != "module":
        return head + "\n" + tail, None
    for n in ("made", "item", "items"):
        tail = re.sub(rf"\b{n}\b", "parts." + n, tail)
        head = head.replace(f"fn {n}(", f"pub fn {n}(")
    return "import parts\n\n" + tail, head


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
        ref = args.rust or (None if alone else diag.REF())

        def put(name, w, us, by, loud):
            at = os.path.join(work, name)
            os.makedirs(at, exist_ok=True)
            for f, t in zip(("main.gr", "parts.gr"), program(w, us, by, loud)):
                if t is not None:
                    with open(os.path.join(at, f), "w") as h:
                        h.write(t)
            return os.path.join(at, "main.gr")

        cells = [(w, u, by, loud) for w in WAYS for u in USES for by in BY for loud in (True, False)]

        def one(i):
            w, u, by, loud = cells[i]
            path = put(f"c{i}", w, [u], by, loud)
            got = diag.run([front, "check", path])
            return got, got if alone else diag.run([ref, "check", path])

        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            answers = list(pool.map(one, range(len(cells))))
        counts = collections.Counter()
        good = collections.defaultdict(list)
        mark = {}
        for i, (w, u, by, loud) in enumerate(cells):
            got, want = answers[i]
            said = (got[1] + got[2]).decode()
            accepted = got[0] == 0
            other = OTHER.get((w, u))
            may = not (loud and USES[u][1]) and not other
            why = None
            if got[0] not in (0, 1) or want[0] not in (0, 1):
                why = f"exit {got[0]} and {want[0]}"
            elif accepted and not may:
                why = "accepted, and it performs `io` there" if not other else "accepted"
            elif not accepted and may:
                why = "refused: " + said.split("\n")[0]
            elif not accepted and other and other not in said:
                why = "refused for something else: " + said.split("\n")[0]
            elif not accepted and not other and not re.search(r"perform.*`io`", said):
                why = "refused, and not for `io`: " + said.split("\n")[0]
            elif got != want:
                why = "the Rust command accepts it" if want[0] == 0 else "the Rust command says it otherwise"
            counts["accepted" if accepted else "refused"] += 1
            mark[w, u, by, loud] = "!" if why else "a" if accepted else "o" if other else "."
            if why:
                failed.append((w, u, f"{by}, {'loud' if loud else 'quiet'}", f"c{i}", why))
            elif accepted:
                good[w, by, loud].append(u)
        if args.table:
            print(f"{'':38} " + " ".join(f"{n:<4}" for n in range(len(USES))))
            for w in WAYS:
                print(f"{w:38} " + " ".join("".join(mark[w, u, by, True] for by in BY) for u in USES))
        # What is accepted prints the same run and built, every time.
        plays = 0
        if not alone:
            def play(key):
                w, by, loud = key
                at = f"p{list(WAYS).index(w)}-{list(BY).index(by)}-{int(loud)}"
                n, bad, rust = play_one(key, at, [u for u in good[key] if u not in NOT_BUILT])
                for u in good[key]:
                    if u in NOT_BUILT and not bad:
                        more, bad, _ = play_one(key, at + "x", [u], NOT_BUILT[u] if rust else None)
                        n += more
                return n, bad

            def play_one(key, at, us, refusal=None):
                w, by, loud = key
                path = put(at, w, us, by, loud)
                exe = os.path.join(os.path.dirname(path), "out")
                want = diag.run([diag.GRASM, "run", path])
                if want[0] != 0 or (loud and b"said" not in want[1]):
                    return len(us), [(w, "run", by, path, f"exit {want[0]}: {want[2].decode()[:200]}")], False
                made = diag.run([diag.GRASM, "build", path, "--native", "-o", exe])
                if refusal is not None:
                    held = made[0] == 1 and refusal in made[2].decode()
                    return len(us), [] if held else [(w, "build", by, path, f"exit {made[0]}, and not refused as known-issues has it: "
                                                      f"{made[2].decode()[:200]}")], True
                if made[0] != 0:
                    return len(us), [(w, "build", by, path, f"exit {made[0]}: {made[2].decode()[:200]}")], False
                # Which command it is comes from what its build says of itself.
                rust, grasm = (n in made[1] + made[2] for n in (b", Cranelift)", b", Grasm)"))
                if rust == grasm:
                    return len(us), [(w, "build", by, path, "the build does not say which backend it is")], False
                other = [r for r in (diag.run([exe]) for _ in range(TIMES)) if r != want]
                os.remove(exe)
                return len(us), [(w, "built", by, path, f"{len(other)} runs of {TIMES} print something else")] if other else [], rust

            keys = [k for k in good if k[2] or k[1] == "closure"]
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                for n, bad in pool.map(play, keys):
                    plays += n
                    failed += bad
        for w, u, by, at, why in failed[:40]:
            print(f"ROWTABLE FAILED: {w}, {u} ({by}, {at}): {why}")
        print(f"ways: {len(WAYS)}   uses: {len(USES)}   programs: {len(cells)}   accepted: {counts['accepted']}   refused: {counts['refused']}   "
              f"played: {plays}, built and run {TIMES} times   failed: {len(failed)}")
        if len(WAYS) < 28 or len(USES) < 17 or counts["refused"] < 1000 or (not alone and plays < 500):
            print("ROWTABLE FAILED: too little made")
            return 1
        return 1 if failed else 0
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
