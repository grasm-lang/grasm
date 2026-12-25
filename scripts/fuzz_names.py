#!/usr/bin/env python3
"""One name for every variable: the worst case for a compiler that looks up by name.

A native build of the Rust command finds a variable by its name, and found an
inner variable, another function's or a spliced body's for the one meant in
eight places (docs/known-issues.md, 2026-12-24 and 2026-12-25). It renames the
program first now (crates/grasm_native/src/names.rs), so that no two variables
share a name.

This writes random programs whose variables have one name, or two, or three,
between them: parameters, `let`, `var`, tuple `let`, `for`, patterns, closure
parameters, of every type, in plain functions, in generic ones (whose bodies
the checker leaves without types), and in small ones that are put in their
caller's place. Constants, functions and fields have the same names. Each
program is written twice, the second time with a name of its own for every
variable, and

  - `grasm run` must say the same of both (or this script is wrong),
  - the native build of each must say what `grasm run` says,
  - and a program may be refused only when its twin is refused for the same
    reason: how variables are called is no reason.

Ahead of them come the calls a native build puts in place although caller and
callee use the same names, every one of KINDS by CALLEES by CALLED by AROUND;
second bindings of a name in its own block (FIRST, HELD, AGAIN, WITHIN), whose
first value a native build gives back early; and programs of several modules
whose modules, functions, types, fields and generic parameters have names that
run together (`Meet`). What is not written, and why, is in NOT_WRITTEN.

The table at the end says how often each way of binding a name was written
while another variable of the name was in scope; a row without any fails.

    GRASM=... scripts/fuzz_names.py [--count N] [--seed S] [--keep] [--stop]
"""

import argparse
import collections
import importlib.util
import itertools
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GRASM = os.environ.get("GRASM") or os.path.join(ROOT, "target", "release", "grasm")

_spec = importlib.util.spec_from_file_location("inplace", os.path.join(HERE, "lib", "inplace.py"))
_inplace = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_inplace)

# As in fuzz_held.py: freed memory is overwritten, new memory is not zero.
NOT_WRITTEN = {
    # Both checkers read a map literal's keys before its values, so a value
    # given away in one pair can still be read by the key of a later one.
    # Open: docs/known-issues.md, "A map literal's keys are checked before its
    # values". No function of these programs takes an `own` argument at all.
    "a map literal with an `own` argument in a key or a value": re.compile(r"\bown \w+:"),
}
SCRIBBLE = {"MallocNanoZone": "0", "MallocScribble": "1", "MallocPreScribble": "1"}

INT, STR, LIST, STRS, BOX, PAIR, SUM, OPT, FN, SFN, MAP, HANDLER, ANY = (
    "i64", "str", "[i64]", "[str]", "Box", "Pair", "Sum", "Option[i64]", "fn(i64) -> i64", "fn(str) -> str",
    "Map[str, i64]", "CfgHandler", "T",
)
VALUES = [INT, INT, INT, STR, STR, LIST, LIST, STRS, BOX, PAIR, SUM, OPT]

PRELUDE = """type Box = { x: i64, y: [i64], z: str }
type Pair = { x: i64, y: i64 }
type Sum = | Has(x: i64) | Two(x: i64, y: str) | Not
effect Cfg {
    fn value() -> i64
}
fn ask(x: CfgHandler) -> i64 {
    var y = 0
    with Cfg handled_by x { y = Cfg.value() }
    y
}
fn grow(inout x: [i64], y: i64) -> i64 {
    x.push(y)
    x.len()
}
fn swap(inout x: [i64], y: i64) -> i64 {
    x = [y, y + 1]
    1
}
fn bump(inout x: i64) -> i64 {
    x = (x + 7) % 1000
    x
}
fn mark(inout x: str) -> i64 {
    x = "<{x.len()}>"
    x.len()
}
"""

Var = collections.namedtuple("Var", "id name type kind")  # kind: let, var, counter


class Gen:
    def __init__(self, rng, pool):
        self.rng, self.pool = rng, pool
        self.names = {}  # id -> the shared name
        self.met = collections.Counter()
        self.small = []  # (name, parameter types, result)
        self.scopes, self.floor, self.generic, self.tiny_ = [], 0, False, False

    # -- names -------------------------------------------------------------

    def new(self, type_, how, kind="let", name=None):
        """A binding; it is seen from `bind` on."""
        name = name or self.rng.choice(self.pool)
        id_ = len(self.names)
        self.names[id_] = name
        if any(name in s for s in self.scopes):
            self.met[how] += 1
        return Var(id_, name, type_, kind)

    def bind(self, *vs):
        for v in vs:
            self.scopes[-1][v.name] = v

    def seen(self):
        out = {}
        for i, s in enumerate(self.scopes):
            for v in s.values():
                out[v.name] = (v, i < self.floor)
        return out.values()

    def of(self, type_, writable=False):
        """A variable of the type, or None. Inside a closure only its own are written."""
        found = [v for v, out in self.seen() if v.type == type_ and (not writable or (v.kind == "var" and not out))]
        return self.rng.choice(found) if found else None

    def scoped(self, f, *vs):
        self.scopes.append({})
        self.bind(*vs)
        out = f()
        self.scopes.pop()
        return out

    # -- expressions -------------------------------------------------------

    def block(self, type_, d):
        def f():
            lines = [self.stmt(d - 1) for _ in range(self.rng.randint(1, 2))]
            return "{\n" + "\n".join(lines) + "\n" + self.expr(type_, d - 1) + "\n}"

        return self.scoped(f)

    def closure(self, from_, to, d):
        v = self.new(from_, "closure parameter")
        floor, self.floor = self.floor, len(self.scopes)
        body = self.scoped(lambda: self.expr(to, d - 1), v)
        self.floor = floor
        return f"|{T(v)}| {body}"

    def expr(self, type_, d):
        r = self.rng
        v = self.of(type_)
        if v and r.random() < (0.45 if d > 0 else 0.8):
            return T(v)
        if d <= 0:
            return self.plain(type_)
        if r.random() < 0.3:
            return self.shaped(type_, d)
        return getattr(self, "e_" + {INT: "int", STR: "str", LIST: "list", STRS: "strs", BOX: "box", PAIR: "pair", SUM: "sum", OPT: "opt", FN: "fn", SFN: "sfn", HANDLER: "handler", MAP: "map", ANY: "any"}[type_])(d - 1)

    def plain(self, type_):
        n = self.rng.randint(0, 9)
        return {
            INT: str(n), STR: f'"s{n}"', LIST: f"[{n}, {n + 1}]", STRS: f'["t{n}"]', BOX: f'(Box{{ x: {n}, y: [{n}], z: "b" }})',
            PAIR: f"(Pair{{ x: {n}, y: 1 }})", SUM: f"Has({n})", OPT: f"Some({n})", FN: "|q| q + 1", SFN: "|q| q",
            HANDLER: f"(CfgHandler{{ value: || {n} }})", MAP: f'{{"k0": {n}, "k1": 1}}', ANY: "zz",
        }[type_]

    def shaped(self, type_, d):
        """A form of any type: a block, an `if`, a `match`."""
        r, e = self.rng, lambda t: self.expr(t, d - 1)
        k = r.randint(0, 5)
        if type_ in (FN, SFN, HANDLER, MAP):
            return self.plain(type_)
        if k == 0:
            return self.block(type_, d)
        if k == 1:
            return f"if {e(INT)} > {r.randint(0, 9)} {{ {e(type_)} }} else {{ {e(type_)} }}"
        if k == 2:
            v, s = self.new(INT, "pattern"), e(OPT)
            return f"match {s} {{\nSome({T(v)}) -> {self.scoped(lambda: e(type_), v)}\nNone -> {e(type_)}\n}}"
        if k == 3:
            s, v = e(SUM), self.new(INT, "pattern")
            a = self.scoped(lambda: e(type_), v)
            b, c = self.new(INT, "pattern"), self.new(STR, "pattern")
            return f"match {s} {{\nHas({T(v)}) -> {a}\nTwo({T(b)}, {T(c)}) -> {self.scoped(lambda: e(type_), b, c)}\nNot -> {e(type_)}\n}}"
        if k == 4:
            s, v = e(INT), self.new(INT, "guarded pattern")
            return f"match {s} {{\n{T(v)} if {self.scoped(lambda: e(INT), v)} > 3 -> {self.scoped(lambda: e(type_), v)}\n_ -> {e(type_)}\n}}"
        a, b = self.new(INT, "tuple pattern"), self.new(type_, "tuple pattern")
        return f"match ({e(INT)}, {e(type_)}) {{\n({T(a)}, {T(b)}) -> {self.scoped(lambda: e(type_), a, b)}\n}}"

    def e_int(self, d):
        r, e = self.rng, lambda t: self.expr(t, d)
        k = r.randint(0, 15)
        if k <= 1:
            return f"(({e(INT)} + {e(INT)}) % 1000)"
        if k == 2:
            return f"({e(LIST)}).len()"
        if k == 3:
            return f"({e(LIST)}).sum() % 1000"
        if k == 4:
            v = self.of(LIST)
            return f"{T(v)}[({e(INT)}) % {T(v)}.len()]" if v else f"({e(STR)}).len()"
        if k == 5:
            return f"({e(BOX)}).x"
        if k == 6:
            return f"({e(PAIR)}).{r.choice('xy')}"
        if k == 7:
            return f"({e(OPT)} ?? {e(INT)})"
        if k in (8, 9):
            v = self.of(FN)
            return f"{T(v)}({e(INT)})" if v else f"({e(STRS)}).len()"
        if k == 10:
            how = r.choice(["map", "map", "par_map"])
            return f"({e(LIST)}).{how}({self.closure(INT, INT, d)}).sum() % 1000"
        if k == 11:
            v = self.of(HANDLER)
            return f"ask({T(v)})" if v else "3"
        if k == 12:
            v, w = self.of(MAP), self.of(STR)
            return f"({T(v)}.get({T(w) if w else e(STR)}) ?? {e(INT)})" if v else str(r.randint(0, 99))
        fs = [f for f in self.small if f[2] == INT and not any(f[0] == x.name for x, _ in self.seen())]
        if not fs:
            return f"({e(INT)}).max({e(INT)})"
        name, params, _ = r.choice(fs)
        return f"{name}({', '.join(e(p) for p in params)})"

    def e_str(self, d):
        r, e = self.rng, lambda t: self.expr(t, d)
        k = r.randint(0, 7)
        if k == 0:
            return f"({e(STR)} + {e(STR)})"
        if k == 1:
            return f"({e(BOX)}).z"
        if k == 2:
            v = self.of(SFN)
            return f"{T(v)}({e(STR)})" if v else f"({e(STR)}).to_upper()"
        if k == 3:
            v = self.of(STRS)
            return f"{T(v)}[({e(INT)}) % {T(v)}.len()]" if v else f'"k{{{self.oneline(INT)}}}"'
        fs = [f for f in self.small if f[2] == STR and not any(f[0] == x.name for x, _ in self.seen())]
        if k == 4 and fs:
            name, params, _ = r.choice(fs)
            return f"{name}({', '.join(e(p) for p in params)})"
        ts = [r.choice([INT, STR, LIST, STRS, *([ANY] if self.generic else [])]) for _ in range(r.randint(1, 2))]
        return '"' + "-".join(f"{{{self.oneline(t)}}}" for t in ts) + '"'

    def oneline(self, type_):
        v = self.of(type_)
        return T(v) if v else {INT: "7", STR: "7", LIST: "[1]", STRS: "[2]", ANY: "zz"}[type_]

    def e_list(self, d):
        e = lambda t: self.expr(t, d)
        k = self.rng.randint(0, 4)
        if k == 0:
            return f"({e(BOX)}).y"
        if k == 1:
            return f"({e(LIST)}).map({self.closure(INT, INT, d)})"
        return f"[{e(INT)}, {e(INT)}]"

    def e_strs(self, d):
        if self.rng.random() < 0.4:
            return f"({self.expr(LIST, d)}).map({self.closure(INT, STR, d)})"
        return f"[{self.expr(STR, d)}, {self.expr(STR, d)}]"

    def e_box(self, d):
        v = self.of(BOX)
        if v and self.rng.random() < 0.3:
            return f"(Box{{ ..{T(v)}, x: {self.expr(INT, d)} }})"
        return f"(Box{{ x: {self.expr(INT, d)}, y: {self.expr(LIST, d)}, z: {self.expr(STR, d)} }})"

    def e_pair(self, d):
        return f"(Pair{{ x: {self.expr(INT, d)}, y: {self.expr(INT, d)} }})"

    def e_sum(self, d):
        return self.rng.choice([lambda: f"Has({self.expr(INT, d)})", lambda: f"Two({self.expr(INT, d)}, {self.expr(STR, d)})", lambda: "Not"])()

    def e_opt(self, d):
        return f"Some({self.expr(INT, d)})"

    def e_fn(self, d):
        return self.closure(INT, INT, d + 1)

    def e_sfn(self, d):
        return self.closure(STR, STR, d + 1)

    def e_handler(self, d):
        floor, self.floor = self.floor, len(self.scopes)
        body = self.expr(INT, d)
        self.floor = floor
        return f"(CfgHandler{{ value: || {body} }})"

    def e_map(self, d):
        return f'{{"k1": {self.expr(INT, d)}, "k2": {self.expr(INT, d)}, {self.expr(STR, d)}: 5}}'

    def e_any(self, d):
        return "zz"

    # -- statements --------------------------------------------------------

    def body(self, d, *vs):
        return self.scoped(lambda: "\n".join(self.stmt(d) for _ in range(self.rng.randint(1, 3))), *vs)

    def stmt(self, d):
        r = self.rng
        k = r.randint(0, 21)
        if k <= 5 or d <= 0:
            return self.let(d)
        if k == 6:
            a, b = r.choice(VALUES), r.choice(VALUES)
            init = f"({self.expr(a, d)}, {self.expr(b, d)})"
            x, y = self.new(a, "tuple let"), self.new(b, "tuple let")
            self.bind(x, y)
            return f"let ({T(x)}, {T(y)}) = {init}"
        if k <= 8:
            over, el = r.choice([(LIST, INT), (STRS, STR), ("range", INT)])
            it = f"0..{r.randint(1, 4)}" if over == "range" else self.expr(over, d)
            v = self.new(el, "for")
            return f"for {T(v)} in {it} {{\n{self.body(d - 1, v)}\n}}"
        if k == 9:
            v = self.new(INT, "var", "counter")
            self.bind(v)
            inner = self.body(d - 1)
            return f"var {T(v)} = 0\nwhile {T(v)} < {r.randint(1, 4)} {{\n{T(v)} += 1\n{inner}\n}}"
        if k == 10:
            return f"if {self.expr(INT, d)} > 4 {{\n{self.body(d - 1)}\n}}"
        if k in (11, 12, 13):
            return self.fill(d)
        if k in (14, 15):
            return self.late(d)
        t = r.choice([INT, STR, LIST, BOX, STRS])
        v = self.of(t, writable=True)
        if v is None:
            return self.let(d)
        x = T(v)
        if t == INT:
            return r.choice([f"{x} = {self.expr(INT, d)}", f"{x} += {r.randint(1, 5)}", self.add(f"bump({x})")])
        if t == STR:
            return r.choice([f"{x} = {x} + {self.expr(STR, d)}", f"{x} += {self.expr(STR, 0)}", self.add(f"mark({x})")])
        if t == LIST:
            return r.choice([
                f"{x}.push({self.expr(INT, d)})", f"{x}[0] = {self.expr(INT, 0)}", f"{x} = {self.expr(LIST, d)}",
                self.add(f"grow({x}, {r.randint(0, 9)})"), self.add(f"swap({x}, {r.randint(0, 9)})"),
            ])
        if t == STRS:
            return f"{x}.push({self.expr(STR, d)})"
        return r.choice([f"{x}.x = {self.expr(INT, d)}", f"{x}.y.push({self.expr(INT, 0)})", f"{x}.z = {self.expr(STR, d)}"])

    def late(self, d):
        """A closure whose parameter is known only from its call, which hands it a variable bound after it."""
        r = self.rng
        if len(self.pool) == 1:
            return self.let(d)
        t = r.choice([INT, STR, LIST, STRS, *([ANY] * 4 if self.generic else [])])
        p = self.new(t, "closure parameter")
        f = self.new("shown", "let")
        lines = [f"let {T(f)} = |{T(p)}| \"<{{{T(p)}}}>\""]
        self.bind(f)
        init = self.expr(t, 1)
        other = r.choice([n for n in self.pool if n != f.name])
        k = r.randint(0, 2)
        v = self.new(t, "for" if k == 0 else "let", name=other)
        use = lambda: self.add(f"{T(f)}({T(v)}).len()")
        if k == 0:
            lines.append(f"for {T(v)} in [{init}] {{\n{use()}\n}}")
        elif k == 1:
            lines.append(f"if 1 > 0 {{\nlet {T(v)} = {init}\n{use()}\n}}")
        else:
            self.bind(v)
            lines += [f"let {T(v)} = {init}", use()]
        return "\n".join(lines)

    def let(self, d):
        r = self.rng
        t = r.choice([*VALUES, FN, FN, SFN, SFN, MAP, HANDLER, *([ANY, ANY] if self.generic else [])])
        init = self.expr(t, max(d, 1))
        kind = "var" if r.random() < 0.5 and t in (INT, STR, LIST, STRS, BOX, PAIR) else "let"
        v = self.new(t, kind, kind)
        self.bind(v)
        # A closure's parameters have to come from somewhere: half the time
        # from its call.
        typed = f": {t}" if t in (FN, SFN, MAP) and (r.random() < 0.5 or t == MAP) else ""
        out = f"{kind} {T(v)}{typed} = {init}"
        if t == FN and not typed:
            out += "\n" + self.add(f"{T(v)}({self.expr(INT, 0)})")
        if t == SFN and not typed:
            out += "\n" + self.add(f"{T(v)}({self.expr(STR, 0)}).len()")
        return out

    def add(self, e):
        """What a value is good for: a closure, and a small function, have no `acc` to change."""
        return f"discard({e})" if self.floor or self.tiny_ else f"acc = (acc * 3 + {e}) % 100003"

    def fill(self, d):
        """A loop that fills or reads a list or a text the backend then holds open."""
        r = self.rng
        lines = []
        t = r.choice([LIST, STR, STRS])
        v = self.of(t, writable=True)
        if v is None:
            init = self.expr(t, 1)
            v = self.new(t, "var", "var")
            self.bind(v)
            lines.append(f"var {T(v)} = {init}")
        i = self.new(INT, "for")
        self.scopes.append({})
        self.bind(i)
        if self.of(t, writable=True) is v:
            x, e, piece = T(v), self.expr(INT, min(d, 2) - 1), "{" + self.oneline(INT) + "}"
            use = r.choice({
                LIST: [f"{x}.push({e})", f"{x}[0] = {x}[0] % 100 + {e}", f"if {T(i)} < {x}.len() {{ {x}[{T(i)}] = {T(i)} }}"],
                STR: [f'{x} = {x} + "{piece}"', f'{x} += "{piece}"'],
                STRS: [f'{x}.push("{piece}")'],
            }[t])
        else:
            use = self.add(T(i))
        parts = [use, self.stmt(d - 1)]
        if r.random() < 0.3:
            parts.append(self.stmt(d - 1))
        self.scopes.pop()
        # What stands after the held use must not change what it means.
        return "\n".join([*lines, f"for {T(i)} in 0..{r.randint(1, 4)} {{", *parts, "}"])

    # -- functions ---------------------------------------------------------

    def look(self):
        """The variables in scope at the end, printed."""
        out = []
        for v, _ in self.seen():
            if v.type in (INT, STR, LIST, STRS, OPT):
                out.append(f'print("{v.type} {{{T(v)}}}")')
            elif v.type == BOX:
                out.append(f'print("{{{T(v)}.x}} {{{T(v)}.y}} {{{T(v)}.z}}")')
            elif v.type == FN:
                out.append(f'print("{{{T(v)}(5)}}")')
            elif v.type == HANDLER:
                out.append(f'print("{{ask({T(v)})}}")')
        return "\n".join(out)

    def tiny(self, k, name=None):
        """A function small enough to be put in its caller's place."""
        r = self.rng
        params, ret = [r.choice([INT, INT, LIST, STR]) for _ in range(r.randint(1, 2))], r.choice([INT, INT, STR])
        self.scopes, self.floor, self.generic = [{}], 0, False
        small, self.small, self.tiny_ = self.small, [], True
        vs = [self.new(t, "parameter") for t in params]
        if len({v.name for v in vs}) < len(vs):
            vs, params = vs[:1], params[:1]
        self.bind(*vs)
        lines = [self.let_small() for _ in range(r.randint(0, 2))]
        loop = r.random() < 0.3
        if loop:
            lines.append(self.fill(1))
        body = "\n".join([*lines, self.expr(ret, 1)])
        self.small, self.tiny_ = small, False
        name = name or f"f{k}"
        self.small.append((name, params, ret))
        head = ", ".join(f"{T(v)}: {v.type}" for v in vs)
        return f"fn {name}({head}) -> {ret} {{\n{body}\n}}\n"

    def let_small(self):
        t = self.rng.choice([INT, STR, LIST])
        init = self.expr(t, 1)
        kind = self.rng.choice(["let", "var"])
        v = self.new(t, kind, kind)
        self.bind(v)
        return f"{kind} {T(v)} = {init}"

    def function(self, k, generic):
        self.generic, self.floor = generic, 0
        v = self.new(INT, "parameter")
        w = self.new(LIST, "parameter")
        self.scopes = [{}]
        vs = [v] if v.name == w.name else [v, w]
        self.bind(*vs)
        self.scopes.append({})
        lines = [self.stmt(3) for _ in range(self.rng.randint(4, 7))]
        text = "\n".join(["var acc = 1", *lines, self.look(), "acc"])
        head = ", ".join(([f"zz: T"] if generic else []) + [f"{T(x)}: {x.type}" for x in vs])
        args = ", ".join("5" if x.type == INT else "[4, 6]" for x in vs)
        calls = [f"g{k}({a}, {args})" for a in [self.rng.choice(["true", '"t"', "[8]"])]] if generic else [f"g{k}({args})"]
        return f"fn g{k}{'[T]' if generic else ''}({head}) -> i64 {{\n{text}\n}}\n", [f'print("g{k} {{{c}}}")' if '"' not in c else f'let r{k} = {c}\nprint("g{k} {{r{k}}}")' for c in calls]

    def program(self):
        r = self.rng
        out, calls = [PRELUDE, "fn discard(x: i64) {}\n"], []
        # Constants and functions by the names variables have.
        consts = r.sample([*self.pool, "w"], 1)
        self.consts = {}
        for n in consts:
            out.append(f"let {n} = {r.choice(['41', '[1, 2]', chr(34) + 'c' + chr(34)])}\n")
        for k in range(4):
            free = [n for n in self.pool if n not in consts and n not in [f[0] for f in self.small]]
            out.append(self.tiny(k, r.choice(free) if free and r.random() < 0.5 else None))
        for k in range(4):
            text, c = self.function(k, k % 2 == 1)
            out.append(text)
            calls += c
        out.append("fn main() {\n" + "\n".join(calls) + "\n}\n")
        return "".join(out)


# What a small function does with its two arguments, by what they are, by how
# it is called, by where: a call the native build puts in its caller's place
# although the two use the same names. `%` before a name marks the function's
# own, which the second spelling calls something else. R(e) reads a value, C(v)
# changes a variable, V is what the call gave.
KINDS = {
    "a struct": ("Cell", lambda n: f'Cell{{ v: {n}, w: "{"w" * n}" }}', "(@.v * 10 + @.w.len())", "@.v = @.v + 5"),
    "a list": ("[i64]", lambda n: f"[{n}, 2, 3]", "(@.sum() + @.len())", "@.push(6)"),
    "a text": ("str", lambda n: f'"{"t" * n}"', "(@.len() + 1)", '@ = @ + "zz"'),
}
CALLEES = {
    "reads both": ("i64", "R(%a) * 100 + R(%b)"),
    "binds a parameter again": ("i64", "let %a = %b\nR(%a) * 100 + R(%b)"),
    "changes a copy": ("i64", "var %out = %a\nC(%out)\nR(%out) * 100 + R(%a) * 10 + R(%b)"),
    "hands one back": ("T", "if R(%a) > R(%b) { %a } else { %b }"),
    "fills a list": ("i64", "var %out = [0]\nfor %i in 0..3 { %out.push(R(%a) + %i) }\n%out.sum() * 10 + R(%b)"),
    "joins a text": ("i64", 'var %s = "q"\nfor %i in 0..3 { %s = %s + "{%i}" }\n%s.len() * 100 + R(%a) * 10 + R(%b)'),
    "reads a constant": ("i64", "let %x = lim + R(%a)\n%x * 10 + R(%b)"),
    "builds a key": ("i64", 'let %k = "k{R(%a) % 2}"\n({"k0": 3, "k1": 4}.get(%k) ?? 0) * 10 + R(%b)'),
}
CALLED = {
    "in order": "f(a, b)",
    "crossed": "f(b, a)",
    "one twice": "f(a, a)",
    "changed between": "f(a, {\nC(a)\na\n})",
    "changed before": "f({\nC(b)\nb\n}, b)",
    "one made": "f(b, same(a))",
    # An element is lent to the body put in place; its list goes meanwhile.
    "an element, its list replaced": "f(rows[0], {\nrows = [b, a]\nrows[0]\n})",
    "an element, its list emptied": "f(rows[1], {\nrows = []\nrows.push(a)\nrows.push(b)\na\n})",
}
AROUND = {
    "alone": "let got = @\nacc = mix(acc, V)\n",
    "filling a list": 'var out = [1]\nfor i in 0..3 {\nout.push(i)\nlet got = @\nacc = mix(acc, V)\n}\nprint("{out}")\n',
    "joining a text": 'var s = "a"\nfor i in 0..3 {\ns = s + "x{i}"\nlet got = @\nacc = mix(acc, V)\n}\nprint("{s}")\n',
    "reading a list": 'var out = [4, 5, 6]\nfor i in 0..3 {\nacc = mix(acc, out[i])\nlet got = @\nacc = mix(acc, V)\nout[i] = acc % 9\n}\nprint("{out}")\n',
    "in a closure": "let g = |out| {\nlet got = @\nV + out\n}\nacc = mix(acc, g(4))\n",
    "by the constant's name": "let lim = 500\nlet got = @\nacc = mix(acc, V + lim)\n",
    "between two uses of a key": 'let m = {"a0": 7, "a1": 8}\nfor i in 0..2 {\nlet k = "a{i}"\nacc = mix(acc, m.get(k) ?? 0)\nlet got = @\nacc = mix(acc, V)\nacc = mix(acc, m.get(k) ?? 0)\n}\n',
}


def spliced():
    """(what it is, its cells, the program with % before the callee's names)."""
    for (kind, (t, made, read, change)), (what, (ret, body)) in itertools.product(KINDS.items(), CALLEES.items()):
        say = lambda x: re.sub(r"C\((%?\w+)\)", lambda m: change.replace("@", m[1]), re.sub(r"R\((%?\w+)\)", lambda m: read.replace("@", m[1]), x))
        out = ['type Cell = { v: i64, w: str }\nlet lim = 5\nfn mix(a: i64, x: i64) -> i64 { (a * 31 + x + 7) % 1000003 }\n']
        out.append(f"fn same(a: {t}) -> {t} {{ a }}\n")
        out.append(f"fn f(%a: {t}, %b: {t}) -> {t if ret == 'T' else ret} {{\n{say(body)}\n}}\n")
        n = 0
        for call, around in itertools.product(CALLED.values(), AROUND.items()):
            if around[0] == "in a closure" and ("C(" in call or "rows =" in call):
                continue  # a closure does not change what it captured
            out.append(f'fn t{n}() -> i64 {{\nvar acc = 1\nvar a = {made(3)}\nvar b = {made(5)}\nvar rows = [b, a]\n{around[1].replace("@", say(call)).replace("V", read.replace("@", "got") if ret == "T" else "got")}print("{{{read.replace("@", "a")}}} {{{read.replace("@", "b")}}} {{rows}}")\nacc\n}}\n')
            n += 1
        out.append("fn main() {\n" + "".join(f'print("{k} {{t{k}()}}")\n' for k in range(n)) + "}\n")
        yield f"{kind}, {what}", n, "".join(out)


# Names that run together: of modules, functions, types, fields, generic
# parameters. `c` of `a_b` and `b_c` of `a`; a struct `T` and a parameter `T`;
# `T0`, as the checker writes a parameter; a type with the character that
# stands for no type in its name; functions called as built-in methods are.
MODS = ["a", "a_b", "b", "b_c", "a_b_c", "_a", "h"]
FNS = ["c", "b_c", "b", "c_d", "d", "_b", "a", "again_1", "c__n3i64", "b_c_d", "trim", "words", "first", "a_b", "d_", "len_"]
TYPES = ["T", "T0", "T1", "A", "A_b", "A_b_c", "B", "P", "P_i64", "b_c", "_T", "U", "A_", "n3i64"]
GENERICS = ["T", "U", "A", "B", "_T", "T1", "P"]
FIELDS = ["a", "a_b", "b", "b_c", "T", "_a"]
VARIANTS = ["Has", "Has_a", "_Not", "V_1", "V"]
EFFECTS = ["E", "E_a", "S", "S_b"]
# Two of these had one name inside the native build.
TUPLES = [("((i64, str), f64, bool)", '((1, "p"), 2.5, true)'), ("((i64, str, f64), bool)", '((1, "p", 2.5), true)'),
          ("(i64, str)", '(7, "q")'), ("((i64, str), str)", '((7, "q"), "r")'), ("(i64, (str, str))", '(7, ("q", "r"))')]


class Meet:
    """A program of several modules whose names run together."""

    def __init__(self, rng):
        self.rng, self.names, self.files, self.free = rng, [], {}, {}

    def name(self, pool, where):
        """A name not taken in `where`, as a mark for `spelt`."""
        left = self.free.setdefault(where, self.rng.sample(pool, len(pool)))
        self.names.append(left.pop())
        return f"\x03{len(self.names) - 1}\x04"

    def spelt(self, text, own):
        def one(m):
            n = self.names[int(m[1])]
            return (("Q" if n.strip("_")[:1].isupper() else "q") + f"{m[1]}q") if own else n
        return re.sub("\x03(\\d+)\x04", one, text)

    def back(self, text):
        """What the second spelling printed, with the names of the first."""
        return re.sub(r"\b[Qq](\d+)q\b", lambda m: self.names[int(m[1])], text)

    def program(self):
        r = self.rng
        mods = [self.name(MODS, "modules") for _ in range(3)]
        out = {m: [] for m in mods}
        put = lambda text: out[r.choice(mods)].append(text)
        structs = []
        for _ in range(3):
            t, fs = self.name(TYPES, "types"), []
            for ft, v in r.sample([("i64", "4702111234474983745"), ("str", '"w"'), ("[i64]", "[3, 4]"), ("(i64, str)", '(2, "z")'), ("f64", "1.5")], r.randint(1, 3)):
                fs.append((self.name(FIELDS, t), ft, v))
            put(f"type {t} = {{ {', '.join(f'{n}: {ft}' for n, ft, _ in fs)} }}\n")
            structs.append((t, fs, f"{t}{{ {', '.join(f'{n}: {v}' for n, _, v in fs)} }}"))
        box, g = self.name(TYPES, "types"), self.name(GENERICS, "of box")
        one, many = self.name(FIELDS, "box"), self.name(FIELDS, "box")
        put(f"type {box}[{g}] = {{ {one}: {g}, {many}: [{g}] }}\n")
        sum_, alias, eff = self.name(TYPES, "types"), self.name(TYPES, "types"), self.name(EFFECTS, "types")
        st, sf, sv = r.choice(structs)
        va, vb = self.name(VARIANTS, "variants"), self.name(VARIANTS, "variants")
        put(f"type {sum_} = | {va}(x: {st}) | {vb}\n")
        put(f"type {alias} = [{st}]\n")
        put(f"effect {eff} {{\n    fn op(n: i64) -> str\n}}\n")
        put(f"let K{len(self.names)}: i64 = 1\n")
        values = [("i64", "3"), ("str", '"s"'), ("f64", "2.5"), ("bool", "true"), ("[i64]", "[1, 2]"), *TUPLES,
                  *((t, v) for t, _, v in structs), (f"[{st}]", f"[{sv}]"), (f"({st}, i64)", f"({sv}, 5)")]
        prints = []
        for m in mods:
            mk, konst, small = self.name(FNS, m), f"K_{len(self.names)}", self.name(FNS, m)
            f0 = sf[0][0]
            out[m].append(f"let {konst}: {st} = {sv}\nlet {konst}s: [{st}] = [{sv}]\n")
            out[m].append(f"fn {mk}() -> {alias} {{ [{sv}] }}\n")
            out[m].append(f"fn {small}(n: i64) -> {sf[0][1]} {{\nlet y: {st} = {sv}\ny.{f0}\n}}\n")
            for body in r.sample([
                '"{x}"',
                "let y: G = x\nlet z = [y, x]\n\"{z} {z[1]}\"",
                'let f = |n| {\nlet y: G = x\n"{y}{n}"\n}\nf(1)',
                f'let a = {mk}()\n"{{a[0].{f0}}} {{a}} {{x}}"',
                f'let a: {alias} = {mk}()\nvar b: {alias} = []\nb.push(a[0])\n"{{b[0].{f0}}} {{b}} {{x}}"',
                f'"{{{konst}.{f0}}} {{{konst}}} {{{konst}s[0].{f0}}} {{x}}"',
                f'"{{{small}(4)}} {{x}}"',
                f'var b = {box}{{ {one}: x, {many}: [] }}\nb.{many}.push(x)\n"{{b}} {{b.{many}[0]}}"',
                f'var b = {box}{{ {one}: 1, {many}: [] }}\nb.{many}.push(5)\n"{{b.{many}[0] + b.{one}}} {{b}} {{x}}"',
                f'var r = ""\nwith {eff} handled_by {eff}Handler{{ op: |n| "{{x}}:{{n}}" }} {{ r = {eff}.op(1) }}\nr',
                f'match {va}({sv}) {{\n{va}(q) -> "{{q.{f0}}} {{q}} {{x}}"\n{vb} -> "none"\n}}',
                f'let q = ({sv}, x)\n"{{q.0.{f0}}} {{q}}"',
            ], 5):
                f, g = self.name(FNS, m), self.name(GENERICS, f"g{len(self.names)}")
                out[m].append(f"pub fn {f}[{g}](x: {g}) -> str {{\n{body.replace(': G', f': {g}')}\n}}\n")
                # A closure of a generic function is built for one set of types
                # only (docs/known-issues.md).
                for _, v in r.sample(values, 1 if "|n| {" in body else 5):
                    prints.append(f"let v{len(prints)} = {m}.{f}({v})\nprint(v{len(prints)})\n")
            f, g = self.name(FNS, m), self.name(GENERICS, f"g{len(self.names)}")
            out[m].append(f"pub fn {f}[{g}](x: [{g}], n: i64) -> {g} {{\nlet y = x[0]\nif n > 0 {{ {f}(x, n - 1) }} else {{ y }}\n}}\n")
            for t, v in r.sample(values, 4):
                prints.append(f'let v{len(prints)} = {m}.{f}([{v}], 2)\nprint("{{v{len(prints)}}}")\n')
            for t, fs, v in structs:
                k = len(prints)
                prints.append(f'let v{k} = {m}.{f}([({v}, "t")], 1)\nlet w{k} = {m}.{f}([{v}], 1)\nprint("{{v{k}.0.{fs[0][0]}}} {{w{k}.{fs[0][0]}}} {{v{k}}}")\n')
        files = {m: "".join(t) for m, t in out.items()}
        files["main"] = "".join(f"import {m}\n" for m in mods) + "fn main() {\n" + "".join(prints) + "}\n"
        return files, len(prints)


# A second `let` of a name in its own block: the first value cannot be named
# from there on and goes back at once, unless something still reads it. HELD is
# what may, READ what it says afterwards, AGAIN what the second is made of, IN
# the block it all stands in. `%` marks the second binding.
FIRST = {
    "a list": ("[i64]", "[n, 2, 3]", "xs.sum()", "xs.len()"),
    "a text": ("str", '"t{n}t"', "xs.len()", "xs.len()"),
    "structs": ("[Cell]", '[Cell{ v: n, w: "w{n}" }, Cell{ v: 7, w: "seven{n}" }]', "xs[1].v", "xs[0].w.len()"),
    "lists": ("[[i64]]", "[[n], [n, 7]]", "xs[1].sum()", "xs[0][0]"),
}
HELD = {
    "nothing": ("", "0"),
    "another name": ("let ys = xs", "V(ys)"),
    "an element": ("let e = ELEM", '"{e}".len()'),
    "a closure": ("let f = |k| V(xs) + k", "f(1)"),
    "a tuple": ("let t = (xs, 1)", "V(t.0) + t.1"),
    "a handler": ("let h = CfgHandler{ value: || V(xs) }", "ask(h)"),
    "a task": ("var got = [0]\nparallel {\nspawn { got[0] = V(xs) }\n}", "got[0]"),
    "a loop that reads": ("var sum = 0\nfor i in 0..2 { sum = sum + W(xs) + i }", "sum"),
    "a loop over it": ('var said = ""\nfor x in EACH { said = said + "{x}" }', "said.len()"),
    "a loop that fills": ("var zs = [xs]\nfor i in 0..2 { zs.push(xs) }", "V(zs[2])"),
}
AGAIN = {
    "its length": "[V(xs)]",
    "itself": "xs",
    "one of two": "if n > 1 { xs } else { SAME }",
    "a call": "same(xs)",
    "a map": "EACH.map(|x| \"{x}\".len())",
}
WITHIN = {
    "a block": "DO",
    "a loop": "for n in 0..3 {\nDO\n}",
    "a branch that leaves": "for n in 0..4 {\nif n == 2 {\nDO\ncontinue\n}\nif n == 3 { break }\nDO\n}",
}


def again():
    """(what it is, how many cases, the program with % before the second binding's name)."""
    for (kind, (t, made, v, w)), (within, form) in itertools.product(FIRST.items(), WITHIN.items()):
        out = [f"type Cell = {{ v: i64, w: str }}\neffect Cfg {{\n    fn value() -> i64\n}}\nfn ask(h: CfgHandler) -> i64 {{\nvar y = 0\nwith Cfg handled_by h {{ y = Cfg.value() }}\ny\n}}\nfn mix(a: i64, x: i64) -> i64 {{ (a * 31 + x + 7) % 1000003 }}\nfn same(a: {t}) -> {t} {{ a }}\nfn churn(n: i64) -> i64 {{\nlet more = (0..9).map(|i| \"some text {{i + n}}\")\nmore.len()\n}}\n"]
        n = 0
        for (hold, read), init in itertools.product(HELD.values(), AGAIN.values()):
            each = "xs.chars()" if kind == "a text" else "xs"
            say = lambda x: re.sub(r"\b([VW])\(([\w.\[\]]+)\)", lambda m: "(" + re.sub(r"\bxs\b", lambda _: m[2], v if m[1] == "V" else w) + ")", x).replace("EACH", each).replace("ELEM", f"{each}[1]").replace("SAME", made)
            do = f"let xs = {made}\n{say(hold)}\nlet %xs = {say(init)}\nacc = mix(acc, churn(n))\nacc = mix(acc, {say(read)})\nprint(\"{{%xs}}\")"
            out.append(f"fn t{n}(n: i64) -> i64 {{\nvar acc = 1\n{form.replace('DO', do)}\nacc\n}}\n")
            n += 1
        out.append("fn main() {\n" + "".join(f'print("{k} {{t{k}(4)}}")\n' for k in range(n)) + "}\n")
        yield f"bound again, {kind}, {within}", n, "".join(out)


def T(v):
    return f"\x01{v.id}\x02"


def written(text, names, own):
    """The program with its shared names, or with one of its own for each variable."""
    return re.sub("\x01(\\d+)\x02", lambda m: f"{names[int(m[1])]}_{m[1]}" if own else names[int(m[1])], text)


def said(r):
    if r is None:
        return "timed out"
    err = [l for l in r.stderr.splitlines() if l.startswith("panic")]
    return f"{r.stdout}{' '.join(err)}\nexit {r.returncode}"


def run(cmd, env=None):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60, env={**os.environ, **(env or {})})
    except subprocess.TimeoutExpired:
        return None


def why(built):
    """A refusal without its place and without the names."""
    text = (built.stdout + built.stderr).strip()
    line = next((l for l in text.splitlines() if "error" in l or "support" in l), text[:200])
    line = re.sub(r"\S*\.gr:\d+:\d+", "", line)
    return re.sub(r"`[^`]*`", "`_`", re.sub(r"_\d+", "", line))[:300]


# What is refused and does not fail the run: the words, as `why` gives them,
# and how many programs of the pinned runs (seed 1, by --count) they are. Other
# words fail it, and so does another number; a run of another seed or length is
# held to the words alone.
#
# The Rust command's native build only, both spellings alike. Open, S3:
# docs/known-issues.md, "Refused, not wrong, and still open", with a program:
# the closure's argument is a variable an inner block of a generic function
# binds to a value of its type parameter. Any other command builds every
# program.
NOT_BUILT = {
    "error: : native backend does not yet support a closure with parameters whose types nothing here fixes "
    "(annotate the binding, as in `_`, or make it a top-level `_`) \u2014 use `_` (interpreter) for now": {40: 8, 200: 32},
}
# `grasm run`, of either command. A type parameter that shares its name with a
# declared type hides it, so only the shared spelling is refused: no program of
# the language. The last is one, a block with a map literal in it, and open, S3:
# "A block whose value is a map literal is refused".
NOT_A_PROGRAM = {
    "shared spelling: : error: type mismatch: expected `_`, found `_`": {40: 2, 200: 5},
    "shared spelling: : error: `_` has unhandled effect(s) `_`": {40: 0, 200: 2},
    "both spellings: : error: expected `_` but found `_`": {40: 0, 200: 1},
}
RUST_BUILT = "Cranelift"  # in the line `grasm build --native` ends with


def not_as_said(got, known, pinned):
    """The refusals that `known` does not name, or counts otherwise."""
    out = [f"{n} refused, not said to be: {w}" for w, n in got.items() if w not in known]
    if pinned:
        out += [f"{got[w]} refused, said to be {of[pinned]}: {w}" for w, of in known.items() if got[w] != of[pinned]]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=200, help="programs, each in two spellings")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--stop", action="store_true", help="at the first wrong answer")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="grasm_fuzz_names_")
    met, tally, reasons, nones = (collections.Counter() for _ in range(4))
    rust = False
    calls = met_calls = rebound = 0
    meets = [(f"meeting {k}", 0, Meet(random.Random(a.seed * 100019 + k))) for k in range(max(a.count // 5, 6))]
    for k, n, text in (*spliced(), *again(), *meets, *((k, 0, None) for k in range(a.count))):
        meet = text if isinstance(text, Meet) else None
        srcs = [os.path.join(tmp, f"{s}/main.gr" if meet else f"{s}.gr") for s in ("shared", "own")]
        if meet:
            files, c = meet.program()
            met_calls, seen = met_calls + c, {}
            for src, own in zip(srcs, (False, True)):
                shutil.rmtree(os.path.dirname(src), ignore_errors=True)
                os.mkdir(os.path.dirname(src))
                for m, t in files.items():
                    with open(os.path.join(os.path.dirname(src), meet.spelt(m, own) + ".gr"), "w") as f:
                        f.write(meet.spelt(t, own))
            spell = None
        elif text is None:
            g = Gen(random.Random(a.seed * 100003 + k), ["x", "y", "z"][: 1 + k % 3])
            text, names, seen = g.program(), g.names, g.met
            spell = lambda own: written(text, names, own)
        else:
            if k.startswith("bound again"):
                rebound += n
            else:
                calls += n
            seen = {}
            spell = lambda own: re.sub(r"%(?=[a-z])", "own_" if own else "", text)
        for src, own in zip(srcs, (False, True)):
            if spell:
                with open(src, "w") as f:
                    f.write(spell(own))
                for what, shape in NOT_WRITTEN.items():
                    assert not shape.search(spell(own)), f"{src} has {what}"
        runs = [run([GRASM, "run", s]) for s in srcs]
        if any(r is None or r.returncode not in (0, 101) for r in runs):
            tally["not a program"] += 1
            whys = [why(r) if r and r.returncode not in (0, 101) else "" if r else "timed out" for r in runs]
            which = "both spellings" if whys[0] and whys[1] else "shared spelling" if whys[0] else "own spelling"
            nones[f"{which}: {whys[0] or whys[1]}"] += 1
            if a.keep:
                keep(srcs, tmp, f"none{k}")
            continue
        if meet:  # the names are in what is printed
            runs[1].stdout = meet.back(runs[1].stdout)
        if said(runs[0]) != said(runs[1]):
            tally["the spellings differ"] += 1
            print(f"program {k}: `grasm run` says something else of each spelling; kept {keep(srcs, tmp, f"spelling {k}".replace(" ", "_"))}")
            continue
        met.update(seen)
        tally["programs"] += 1
        tally["panicking"] += runs[0].returncode == 101
        exes, builds = [os.path.join(tmp, n) for n in ("shared.bin", "own.bin")], []
        for s, x in zip(srcs, exes):
            builds.append(subprocess.run([GRASM, "build", s, "--native", "--no-incremental", "-o", x], capture_output=True, text=True))
        rust = rust or any(RUST_BUILT in b.stdout + b.stderr for b in builds if not b.returncode)
        wrong = False
        for n, b, x in zip(("shared", "own"), builds, exes):
            if b.returncode:
                continue
            ran = run([x], SCRIBBLE)
            if meet and n == "own" and ran:
                ran.stdout = meet.back(ran.stdout)
            got = said(ran)
            if got != said(runs[0]):
                wrong = True
                tally[f"wrong, {n} names"] += 1
                print(f"WRONG, program {k}, {n} names\n   run    {first(said(runs[0]), got)!r}\n   native {first(got, said(runs[0]))!r}")
        whys = [why(b) if b.returncode else "" for b in builds]
        # A name as the compiler has it is no name to show.
        if any(re.search(r"#\d{7}", b.stdout + b.stderr) for b in builds):
            wrong = True
            tally["a made name shown"] += 1
            print(f"A MADE NAME SHOWN, program {k}: {[b.stderr[:300] for b in builds]}")
        if any("internal compiler error" in b.stdout + b.stderr for b in builds):
            tally["internal errors"] += 1
        if whys[0] != whys[1]:
            wrong = True
            tally["refused for its names"] += 1
            print(f"REFUSED FOR ITS NAMES, program {k}: {whys}")
        elif whys[0]:
            tally["both refused"] += 1
            reasons[whys[0]] += 1
        if wrong:
            print(f"   kept: {keep(srcs, tmp, f'wrong {k}'.replace(' ', '_'))}")
            if a.stop:
                break
    print(f"calls of a small function put in place, by names its caller has: {calls} in {len(KINDS) * len(CALLEES)} programs")
    print(f"second bindings of a name in its own block, the first value held in some way: {rebound} in {len(FIRST) * len(WITHIN)} programs")
    print(f"calls between modules, types and parameters whose names run together: {met_calls} in {len(meets)} programs")
    print("a name bound while another variable of it was in scope, as:")
    rows = ["let", "var", "tuple let", "for", "pattern", "guarded pattern", "tuple pattern", "closure parameter", "parameter"]
    for r in rows:
        print(f"  {met[r]:6}  {r}")
    for title, of in (("not built", reasons), ("not a program", nones)):
        for r, n in of.most_common(12):
            print(f"  {n:4}  {title}, {r}")
    pinned = a.count if a.seed == 1 and a.count in (40, 200) and not a.stop else None
    unsaid = not_as_said(reasons, NOT_BUILT if rust else {}, pinned) + not_as_said(nones, NOT_A_PROGRAM, pinned)
    for u in unsaid:
        print(f"NOT AS SAID: {u}")
    bad = sum(n for t, n in tally.items() if t.startswith("wrong") or t in ("refused for its names", "the spellings differ", "internal errors", "a made name shown"))
    empty = [r for r in rows if r != "parameter" and not met[r]]
    print(f"programs: {tally['programs']}   wrong with shared names: {tally['wrong, shared names']}   wrong with own names: {tally['wrong, own names']}   refused for its names: {tally['refused for its names']}   both refused: {tally['both refused']}   internal errors: {tally['internal errors']}   spellings differ: {tally['the spellings differ']}   not a program: {tally['not a program']}   panicking: {tally['panicking']}   empty rows: {len(empty)}   refusals not as said: {len(unsaid)}")
    if not bad and not unsaid and not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    # A gate that ran nothing has compared nothing.
    return 1 if bad or empty or unsaid or tally["programs"] - tally["both refused"] < len(KINDS) * len(CALLEES) + len(FIRST) * len(WITHIN) + len(meets) // 2 + a.count // 2 else 0


def first(a, b):
    """The first line of `a` that `b` does not have there."""
    x, y = a.splitlines(), b.splitlines()
    k = next((i for i, l in enumerate(x) if i >= len(y) or y[i] != l), 0)
    return "\n".join(x[k : k + 2])[:300]


def keep(srcs, tmp, name):
    to = os.path.join(tmp, name)
    for s in srcs:
        if s.endswith("/main.gr"):
            shutil.copytree(os.path.dirname(s), f"{to}_{os.path.basename(os.path.dirname(s))}", dirs_exist_ok=True)
        else:
            shutil.copy(s, f"{to}_{os.path.basename(s)}")
    return to


if __name__ == "__main__":
    sys.exit(main())
