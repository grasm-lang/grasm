#!/usr/bin/env python3
"""Random programs in the S3 subset, through the Grasm backend and Cranelift.

The corpus programs in the subset (`scripts/s3subset.sh`) are small, and
written to state one rule each: few of them have a function with more live
values than there are registers, a call inside a loop inside a match, or an
`inout` argument written back across a branch. This generates programs that
do, from the whole subset (`scripts/s3_subset.py`) and nothing outside it:

  * every integer type, each expression typed throughout, literals at the ends
    of their ranges as well as near zero;
  * `+ - * / %` with divisors that cannot be zero, `^` on i64, unary minus,
    every comparison, `and`/`or`/`not`, `if` and `match` (literal, or- and
    binding patterns, guards) as values and as statements, block values;
  * `let`, `var`, `=`, `+=`-style assignment, `while`, `for` over exclusive and
    inclusive ranges, `break` and `continue`;
  * functions that call earlier ones, with `inout` parameters, one that
    recurses, constants, `print` and `eprint` of interpolated values;
  * functions that call themselves (`RecGen`): once, twice or three times,
    the call either side of its operator, its answer dropped, after an early
    `return`, inside a loop; `inout` parameters handed on and swapped,
    strings, lists, a struct, a closure, doubles and nine parameters; one
    that fails and `try`s itself, and a mutual pair; at depths up to the
    10,000 calls guaranteed, and as `main`'s ending a panic, a division by
    zero or a stack overflow inside a recursion;
  * heap values (`HeapGen`): strings built and appended to, lists pushed,
    popped, indexed, assigned and walked with `break` and `continue`, a
    struct with a list in it changed through field and element paths and
    passed `inout`, a sum type matched with guards, maps, tuples and
    `let (a, b)`, options under `??`, and functions that can fail -- `fail`,
    `try` through each other, and their results matched as `Ok`/`Err` or
    under `??`;
  * doubles (`FloatGen`): literals at the edges and NaN and the infinities,
    arithmetic, every comparison as a value and as a branch with NaN among
    the operands, conversions to and from every integer type and the bits,
    the math methods, doubles in lists, structs, tuples, options, maps and
    results, a call with twelve arguments (two doubles on the stack), and
    twenty doubles live across calls;
  * closures and function values (`ClosureGen`): captures of every kind,
    closures stored and called, named functions as values, closures made by
    functions, the higher-order list methods, `sort_by`, closures answering
    `Ok`/`Err`, a closure making another;
  * part four's constructs (`Part4Gen`): references written and read through,
    a structure of them matched, released and asked after; ranges held as
    values; an effect handled, nested; `parallel` tasks; the parallel maps; a
    struct updated with `..`; a builder; the bit operations at a width;
  * now and then a deliberate panic, a failed `assert` or an `exit`.

Each program must be in the subset by the rule, compile with the backend (a
refusal is a failure, not a skip), link, and print and exit exactly as the
Cranelift build does -- and again with the allocator held to three registers,
so the same program runs mostly out of spill slots. One that returns from
`main` is run once more with `GRASM_LEAK_CHECK=1`, and must have nothing
live at exit.

`S3_TARGET=x86_64` fuzzes the x86-64 backend instead (`lib/s3engine.py`):
each program is compiled with `--target x86_64`, linked for x86-64, and held
to the Cranelift build for x86_64-apple-darwin, both run under Rosetta.

    scripts/fuzz_s3.py [--programs N] [--seed S] [--keep]
"""

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRASM = os.environ.get("GRASM") or os.path.join(ROOT, "target", "release", "grasm")
import importlib.util as _ilu


def _lib(name):
    spec = _ilu.spec_from_file_location(
        name, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib", f"{name}.py"))
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


build_native = _lib("inplace").build
ENGINE = _lib("s3engine")
X64 = ENGINE.target() == "x86_64"
RUNTIME = ENGINE.runtime(ROOT)
# What a binary for the target runs under, and how long it may take there.
RUNNER = ENGINE.runner()
LIMIT = 40 if X64 else 20
_lib("fresh").fresh_or_stop(GRASM)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s3_subset  # noqa: E402

KINDS = {"i64": (64, True), "i32": (32, True), "i16": (16, True), "i8": (8, True),
         "u64": (64, False), "u32": (32, False), "u16": (16, False), "u8": (8, False)}
INT_WEIGHTS = ["i64"] * 6 + ["i32", "i16", "i8", "u64", "u32", "u16", "u8"]


def lo(k):
    bits, signed = KINDS[k]
    return -(1 << (bits - 1)) if signed else 0


def hi(k):
    bits, signed = KINDS[k]
    return (1 << (bits - 1)) - 1 if signed else (1 << bits) - 1


class Gen:
    """One program. A scope is a list of (name, type, mutable)."""

    def __init__(self, rng):
        self.rng = rng
        self.fns = []
        self.consts = []
        self.n = 0
        self.depth = 0

    def fresh(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def ind(self):
        return "    " * self.depth

    # ----- expressions -------------------------------------------------------

    def literal(self, k):
        r = self.rng
        x = r.random()
        if x < 0.2:
            v = r.choice([lo(k), hi(k), lo(k) + 1, hi(k) - 1])
        elif x < 0.7:
            v = r.randint(max(lo(k), -20), min(hi(k), 20))
        else:
            v = r.randint(lo(k), hi(k))
        return f"({v})" if v < 0 else str(v)

    def vars_of(self, scope, k):
        return [n for (n, t, _m) in scope if t == k]

    def divisor(self, k, scope):
        """An expression of type k that is never zero."""
        r = self.rng
        vs = self.vars_of(scope, k)
        if r.random() < 0.5 or not vs:
            if KINDS[k][1]:
                v = r.choice([1, -1, 2, 3, 7, 10, 16, 100, -2, -7])
            else:
                v = r.choice([1, 2, 3, 7, 10, 16, 100])
            return f"({v})" if v < 0 else str(v)
        x = r.choice(vs)
        return f"({x} % 7 + 9)" if KINDS[k][1] else f"({x} % 7 + 1)"

    def anchored_kind(self, scope):
        """An integer type that has a variable in scope, so an expression of
        it is typed by that variable rather than by its literals."""
        ks = sorted(set(t for (_n, t, _m) in scope if t in KINDS))
        if ks and self.rng.random() < 0.85:
            return self.rng.choice(ks)
        return "i64"

    def anchored(self, k, scope, d):
        vs = self.vars_of(scope, k)
        if not vs:
            return self.int_expr(k, scope, d, slot=k == "i64")
        v = self.rng.choice(vs)
        if self.rng.random() < 0.4:
            return v
        op = self.rng.choice(["+", "-", "*"])
        return f"({v} {op} {self.int_expr(k, scope, d + 1)})"

    def has_anchor(self, k, scope):
        """Whether something of type k other than a literal is at hand: a
        literal of a narrow type takes that type only where the position or
        the other operand gives it one; on its own it is an i64."""
        return (k == "i64" or bool(self.vars_of(scope, k))
                or any(t == k for (_n, t) in self.consts)
                or any(f[2] == k and self.callable(f, scope) for f in self.fns))

    def strong(self, k, scope):
        """A leaf of type k that is not a literal (k must have an anchor)."""
        r = self.rng
        vs = self.vars_of(scope, k)
        cs = [n for (n, t) in self.consts if t == k]
        if vs and (r.random() < 0.8 or not cs):
            return r.choice(vs)
        if cs:
            return r.choice(cs)
        call = self.call_expr(k, scope, plain=True)
        if call:
            return call
        return self.literal(k)

    def int_expr(self, k, scope, d=0, ml=False, slot=True):
        """An expression of integer type k. `slot`: the position gives the
        type, so a bare literal is one; otherwise, for a narrow type, the
        expression is anchored by a variable, constant or call. Multi-line
        forms (`match`, block values) only where `ml` says a statement starts
        here."""
        r = self.rng
        narrow = k != "i64"
        anchor = self.has_anchor(k, scope)
        if narrow and not anchor:
            return self.literal(k)
        if d >= 3 or r.random() < 0.3:
            if narrow and not slot:
                return self.strong(k, scope)
            vs = self.vars_of(scope, k)
            cs = [n for (n, t) in self.consts if t == k]
            if vs and r.random() < 0.7:
                return r.choice(vs)
            if cs and r.random() < 0.3:
                return r.choice(cs)
            return self.literal(k)
        c = r.random()
        if ml and c < 0.15:
            return self.match_expr(k, scope)
        if ml and c < 0.22:
            t = self.fresh("b")
            inner = scope + [(t, k, False)]
            self.depth += 1
            first = f"{self.ind()}let {t}: {k} = {self.int_expr(k, scope, d + 1)}"
            last = f"{self.ind()}{self.int_expr(k, inner, d + 1, slot=False)}"
            self.depth -= 1
            return f"{{\n{first}\n{last}\n{self.ind()}}}"
        if c < 0.45:
            op = r.choice(["+", "-", "*", "+", "-"])
            return f"({self.int_expr(k, scope, d + 1, slot=False)} {op} {self.int_expr(k, scope, d + 1)})"
        if c < 0.55:
            op = r.choice(["/", "%"])
            return f"({self.int_expr(k, scope, d + 1, slot=False)} {op} {self.divisor(k, scope)})"
        if c < 0.60 and KINDS[k][1]:
            return f"(-{self.int_expr(k, scope, d + 1, slot=False)})"
        if c < 0.63 and k == "i64":
            return f"({self.int_expr(k, scope, d + 1)} ^ {r.randint(0, 4)})"
        if c < 0.72:
            return (f"(if {self.bool_expr(scope, d + 1)} {{ {self.int_expr(k, scope, d + 1, slot=False)} }}"
                    f" else {{ {self.int_expr(k, scope, d + 1, slot=False)} }})")
        if c < 0.88:
            call = self.call_expr(k, scope)
            if call:
                return call
        if narrow and not slot:
            return self.strong(k, scope)
        return self.literal(k)

    def bool_expr(self, scope, d=0):
        r = self.rng
        bs = [n for (n, t, _m) in scope if t == "bool"]
        if d >= 3 or r.random() < 0.2:
            if bs and r.random() < 0.6:
                return r.choice(bs)
            return r.choice(["true", "false"])
        c = r.random()
        if c < 0.6:
            k = self.anchored_kind(scope)
            op = r.choice(["<", "<=", ">", ">=", "==", "!="])
            return f"({self.anchored(k, scope, d + 1)} {op} {self.int_expr(k, scope, d + 1)})"
        if c < 0.8:
            op = r.choice(["and", "or"])
            return f"({self.bool_expr(scope, d + 1)} {op} {self.bool_expr(scope, d + 1)})"
        if c < 0.9:
            return f"(not {self.bool_expr(scope, d + 1)})"
        return f"({self.bool_expr(scope, d + 1)} == {self.bool_expr(scope, d + 1)})"

    def match_expr(self, k, scope):
        r = self.rng
        scrut = self.anchored(k, scope, 1)
        arms = []
        used = set()
        for _ in range(r.randint(1, 3)):
            v = r.randint(max(lo(k), -3), min(hi(k), 5))
            if v in used:
                continue
            used.add(v)
            pat = str(v)
            if r.random() < 0.3 and lo(k) <= v + 1 <= hi(k) and v + 1 not in used:
                used.add(v + 1)
                pat = f"{pat} | {v + 1}"
            arms.append(f"{pat} -> {self.int_expr(k, scope, 1, slot=False)}")
        if r.random() < 0.4:
            b = self.fresh("m")
            inner = scope + [(b, k, False)]
            arms.append(f"{b} if {self.bool_expr(inner, 1)} -> {self.int_expr(k, inner, 1, slot=False)}")
        if r.random() < 0.3:
            b = self.fresh("m")
            arms.append(f"{b} -> {self.int_expr(k, scope + [(b, k, False)], 1, slot=False)}")
        else:
            arms.append(f"_ -> {self.int_expr(k, scope, 1, slot=False)}")
        self.depth += 1
        body = "\n".join(f"{self.ind()}{a}" for a in arms)
        self.depth -= 1
        return f"match {scrut} {{\n{body}\n{self.ind()}}}"

    def call_expr(self, k, scope, plain=False):
        r = self.rng
        if k == "i64" and not plain and r.random() < 0.15:
            # Bounded, so both builds recurse well inside the depth the
            # language guarantees ([E-RECURSION-DEPTH]).
            return f"rec(({self.int_expr('i64', scope, 3)}) % 40, {self.int_expr('i64', scope, 3)})"
        cands = [f for f in self.fns if f[2] == k and self.callable(f, scope)]
        if not cands:
            return None
        name, params, _ret = r.choice(cands)
        args = []
        taken = set()
        for (mode, t) in params:
            if mode == "inout":
                # One place cannot be passed `inout` twice in one call.
                vs = [n for (n, tt, m) in scope if tt == t and m and n not in taken]
                v = r.choice(vs)
                taken.add(v)
                args.append(v)
            else:
                args.append(self.int_expr(t, scope, 3))
        return f"{name}({', '.join(args)})"

    def callable(self, f, scope):
        """Whether `f` can be called here: a distinct mutable local of the
        right type for each of its `inout` parameters."""
        need = {}
        for (mode, t) in f[1]:
            if mode == "inout":
                need[t] = need.get(t, 0) + 1
        for t, n in need.items():
            if len([1 for (_v, tt, m) in scope if tt == t and m]) < n:
                return False
        return True

    # ----- statements -----------------------------------------------------------

    def block(self, scope, n, loop=False, budget=2):
        """Statements one level in; answers the lines and the scope after them."""
        out = []
        scope = list(scope)
        self.depth += 1
        for _ in range(n):
            out.extend(self.stmt(scope, loop, budget))
        self.depth -= 1
        return out, scope

    def stmt(self, scope, loop, budget):
        r = self.rng
        i = self.ind()
        c = r.random()
        if c < 0.22 or not scope:
            k = r.choice(INT_WEIGHTS) if r.random() < 0.85 else "bool"
            name = self.fresh("v")
            mut = r.random() < 0.6
            e = self.bool_expr(scope) if k == "bool" else self.int_expr(k, scope, 0, True)
            scope.append((name, k, mut))
            return [f"{i}{'var' if mut else 'let'} {name}: {k} = {e}"]
        muts = [(n, t) for (n, t, m) in scope if m]
        if c < 0.40 and muts:
            name, k = r.choice(muts)
            if k == "bool":
                return [f"{i}{name} = {self.bool_expr(scope)}"]
            op = r.choice(["=", "+=", "-=", "*=", "/="])
            if op == "/=":
                return [f"{i}{name} /= {self.divisor(k, scope)}"]
            return [f"{i}{name} {op} {self.int_expr(k, scope, 0, op == '=')}"]
        if c < 0.55:
            return [self.print_stmt(scope)]
        if c < 0.65 and budget > 0:
            out = [f"{i}if {self.bool_expr(scope)} {{"]
            body, _ = self.block(scope, r.randint(1, 3), loop, budget - 1)
            out += body
            if r.random() < 0.6:
                out.append(f"{i}}} else {{")
                body, _ = self.block(scope, r.randint(1, 3), loop, budget - 1)
                out += body
            out.append(f"{i}}}")
            return out
        if c < 0.73 and budget > 0:
            ctr = self.fresh("w")
            lim = r.randint(0, 6)
            out = [f"{i}var {ctr}: i64 = 0", f"{i}while {ctr} < {lim} {{", f"{i}    {ctr} += 1"]
            body, _ = self.block(scope + [(ctr, "i64", False)], r.randint(1, 3), True, budget - 1)
            out += body
            out.append(f"{i}}}")
            return out
        if c < 0.81 and budget > 0:
            v = self.fresh("i")
            a = r.randint(-3, 3)
            b = a + r.randint(-1, 6)
            span = f"{a}..={b}" if r.random() < 0.4 else f"{a}..{b}"
            out = [f"{i}for {v} in {span} {{"]
            body, _ = self.block(scope + [(v, "i64", False)], r.randint(1, 3), True, budget - 1)
            out += body
            out.append(f"{i}}}")
            return out
        if c < 0.85 and loop:
            return [f"{i}if {self.bool_expr(scope)} {{", f"{i}    {r.choice(['break', 'continue'])}", f"{i}}}"]
        if c < 0.92:
            k = r.choice(INT_WEIGHTS)
            call = self.call_expr(k, scope)
            if call:
                name = self.fresh("r")
                scope.append((name, k, False))
                return [f"{i}let {name}: {k} = {call}"]
        if c < 0.97 and budget > 0:
            k = self.anchored_kind(scope)
            out = [f"{i}match {self.anchored(k, scope, 1)} {{"]
            self.depth += 1
            for v in sorted(set(r.randint(max(lo(k), -2), min(hi(k), 3)) for _ in range(2))):
                out.append(f"{self.ind()}{v} -> {{")
                body, _ = self.block(scope, 1, loop, budget - 1)
                out += body
                out.append(f"{self.ind()}}}")
            out.append(f"{self.ind()}_ -> {{")
            body, _ = self.block(scope, 1, loop, budget - 1)
            out += body
            out.append(f"{self.ind()}}}")
            self.depth -= 1
            out.append(f"{i}}}")
            return out
        return [self.print_stmt(scope)]

    def print_stmt(self, scope):
        r = self.rng
        parts = []
        for _ in range(r.randint(1, 3)):
            if r.random() < 0.8:
                k = self.anchored_kind(scope)
                parts.append(f"{{{self.anchored(k, scope, 2)}}}")
            else:
                parts.append(f"{{{self.bool_expr(scope, 2)}}}")
        word = r.choice(["print", "print", "print", "eprint"])
        return f"{self.ind()}{word}(\"{self.fresh('p')}: {' '.join(parts)}\")"

    # ----- the program -------------------------------------------------------------

    def function(self, idx):
        r = self.rng
        name = f"f{idx}"
        ret = r.choice(INT_WEIGHTS)
        params = []
        scope = []
        for j in range(r.randint(0, 5)):
            k = r.choice(INT_WEIGHTS)
            mode = "inout" if r.random() < 0.2 else "let"
            params.append((mode, k))
            scope.append((f"a{j}", k, mode == "inout"))
        self.depth = 0
        body, after = self.block(scope, r.randint(2, 7))
        sig = ", ".join(f"{'inout ' if m == 'inout' else ''}a{j}: {k}" for j, (m, k) in enumerate(params))
        self.depth = 1
        tail = self.int_expr(ret, after, 1)
        self.fns.append((name, params, ret))
        return [f"fn {name}({sig}) -> {ret} {{"] + body + [f"    {tail}", "}", ""]

    def program(self):
        r = self.rng
        lines = []
        for c in range(r.randint(0, 2)):
            k = r.choice(INT_WEIGHTS)
            name = f"K{c}"
            lines.append(f"let {name}: {k} = {self.literal(k)}")
            self.consts.append((name, k))
        if lines:
            lines.append("")
        # One function that reaches itself, so the stack check is exercised.
        lines += [
            "fn rec(n: i64, acc: i64) -> i64 {",
            "    if n <= 0 {",
            "        acc",
            "    } else {",
            "        rec(n - 1, acc * 3 + n)",
            "    }",
            "}",
            "",
        ]
        for idx in range(r.randint(2, 6)):
            lines += self.function(idx)
        # Heap values and fallible code, in functions of their own that
        # `main` calls among its scalar statements.
        hg = HeapGen(random.Random(r.random()))
        lines += HEAP_DECLS.split("\n")
        lines += hg.fallible_fns()
        nheap = r.randint(1, 3)
        for k in range(nheap):
            lines += hg.function(f"heap{k}")
        # Doubles, likewise.
        fg = FloatGen(random.Random(r.random()))
        lines += FLOAT_DECLS.split("\n")
        nflt = r.randint(1, 2)
        for k in range(nflt):
            lines += fg.function(f"flt{k}")
        # And closures.
        cg = ClosureGen(random.Random(r.random()))
        lines += CLOSURE_DECLS.split("\n")
        nclo = r.randint(1, 2)
        for k in range(nclo):
            lines += cg.function(f"clo{k}")
        # And part four's references, ranges, effects and tasks.
        pg = Part4Gen(random.Random(r.random()))
        lines += PART4_DECLS.split("\n")
        npart4 = r.randint(1, 2)
        for k in range(npart4):
            lines += pg.function(f"p4_{k}")
        # And functions that call themselves.
        rg = RecGen(random.Random(r.random()))
        nrec = r.randint(1, 3)
        for k in range(nrec):
            lines += rg.function(f"recs{k}")
        self.depth = 0
        body, _ = self.block([], r.randint(6, 14), budget=2)
        # Between two of main's own statements: before a line that starts
        # one, or at the end.
        calls = ([f"heap{k}" for k in range(nheap)] + [f"flt{k}" for k in range(nflt)]
                 + [f"clo{k}" for k in range(nclo)] + [f"p4_{k}" for k in range(npart4)]
                 + [f"recs{k}" for k in range(nrec)])
        for name in calls:
            spots = [i for i, line in enumerate(body)
                     if line.startswith("    ") and line[4:5] not in (" ", "}")] + [len(body)]
            body.insert(r.choice(spots), f"    {name}()")
        ending = []
        c = r.random()
        if c < 0.05:
            ending = ["    let z: i64 = 0", "    print(\"{1 / z}\")"]
        elif c < 0.08:
            ending = ["    assert(1 > 2)"]
        elif c < 0.12:
            ending = [f"    exit({r.randint(0, 300)})"]
        elif c < 0.15:
            ending = ["    panic(\"stopped on purpose\")"]
        elif c < 0.21:
            decl, ending = rg.ending()
            lines += decl + [""]
            ending = ["    " + x for x in ending]
        lines += ["fn main() {"] + body + ending + ["}"]
        return "\n".join(lines) + "\n"


HEAP_DECLS = """type Pt = { a: i64, s: str, tags: [str] }

type Sh = | Ci(r: i64) | Sq(w: i64, h: i64) | Lbl(name: str, p: Pt) | Nothing

type Oops = | Small(n: i64) | Named(why: str)

fn describe(xs: [i64], label: str) -> str {
    var out = label
    for x in xs {
        out += "{x},"
    }
    out
}

fn first_long(xs: [str], k: i64) -> str {
    for x in xs {
        if x.len() > k {
            return x
        }
    }
    "none"
}

fn bump(inout p: Pt, by: i64) {
    p.a += by
    p.tags.push("b{by}")
}

fn edit(inout t: str) -> str {
    t = t + "~"
    "E{t.len()}"
}

fn seen(n: i64) -> i64 {
    print("seen {n}")
    n
}

fn more(inout m: Map[str, i64]) -> i64 {
    m.set("a", 50)
    m.set("more", (m.get("more") ?? 1) + m.len())
    m.len()
}
"""

WORDS = ["a", "bc", "Dog", "xyz", "", "hello world", "q-r", "ZZ top", "e"]


class HeapGen:
    """Statements over strings, lists, structs, a sum type, maps, tuples,
    options and fallible functions -- every heap construct of the subset --
    each printing what it computed, so a wrong count or a wrong value shows.
    Loops `break` and `continue` and helpers `return` early with values live,
    which is where a missing or an extra release would hide."""

    def __init__(self, rng):
        self.rng = rng
        self.n = 0
        self.nfall = 0

    def fresh(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def lit(self):
        return json.dumps(self.rng.choice(WORDS))

    def small(self):
        return str(self.rng.randint(-5, 9))

    def fallible_fns(self):
        """Functions that can fail, some through others' `try`."""
        r = self.rng
        out = []
        self.nfall = r.randint(1, 3)
        for k in range(self.nfall):
            m = r.randint(2, 5)
            out += [
                f"fn ck{k}(x: i64) -> i64 ! Oops {{",
                f"    if x % {m} == {r.randint(0, m - 1)} {{",
                "        fail(Small(x))",
                "    }",
                f"    if x < {r.randint(-9, 0)} {{",
                "        fail(Named(\"neg {x}\"))",
                "    }",
                f"    x * {r.randint(1, 4)} + {r.randint(-3, 3)}",
                "}",
                "",
                f"fn chain{k}(x: i64) -> str ! Oops {{",
                f"    let a = try ck{k}(x)",
                f"    let b = try ck{r.randint(0, k)}(a + {r.randint(1, 3)})",
                "    var parts: [str] = []",
                "    parts.push(\"{a}\")",
                "    parts.push(\"{b}\")",
                "    parts.join(\"-\")",
                "}",
                "",
            ]
        return out

    def function(self, name):
        r = self.rng
        lines = [f"fn {name}() {{"]
        self.vars = {"str": [], "list": [], "slist": [], "pt": [], "map": []}
        for _ in range(r.randint(8, 16)):
            lines += ["    " + x for x in self.stmt()]
        lines += ["}", ""]
        return lines

    def pick(self, kind):
        vs = self.vars[kind]
        return self.rng.choice(vs) if vs else None

    def step(self, i):
        """An `i64` computed while a string grows or a count is made: some
        print, and some leave the loop."""
        r = self.rng
        c = r.random()
        if c < 0.12:
            return f"if {i} == {r.randint(0, 5)} {{ {r.choice(['break', 'continue'])} }} else {{ {i} }}"
        if c < 0.14:
            return f"if {i} == {r.randint(2, 5)} {{ return }} else {{ {i} }}"
        return r.choice([i, f"seen({i})", f"{i} * {r.choice([7, -7, 100003, 4611686018427387904])}", self.small()])

    def text(self, i, target, other, brk=True):
        """An interpolation or another string, now and then of the string it
        is to be appended to, or writing it."""
        r = self.rng
        read = r.choice([other, other, other, target])
        if r.random() < 0.35:
            return r.choice([read, self.lit(), f"edit({read})", f"({read} + {self.lit()})"])
        out = ""
        for _ in range(r.randint(1, 3)):
            out += r.choice(["", ".", "<", "long enough to spill out of a box, "])
            out += "{" + r.choice([self.step(i) if brk else i, self.step(i) if brk else i, read, f"{read}.len()",
                                   f"edit({read})", f"{i} > 1", f"{i}.as_f64() / 4.0", f"[{i}, 1]"]) + "}"
        return f'"{out}"'

    def grow(self):
        """A string grown in a loop, by interpolations and by chains, alone
        or while a copy of it is held."""
        r = self.rng
        t, o, h, i = self.fresh("g"), self.fresh("o"), self.fresh("h"), self.fresh("i")
        start = r.choice([self.pick("str"), self.lit(), '"x".repeat(45)', '"{' + self.small() + '}"'])
        parts = [self.text(i, t, o) for _ in range(r.randint(1, 4))]
        grown = f"{t} = {t} + " if r.random() < 0.6 else f"{t} += "
        out = [f"var {t} = {start}", f"var {o} = {self.pick('str')}", f"var {h} = {t}",
               f"for {i} in 0..{r.randint(2, 6)} {{", f"    {grown}{' + '.join(parts)}"]
        if r.random() < 0.5:
            out.append(f"    if {i} == {r.randint(0, 3)} {{ {h} = {t} }}")
        if r.random() < 0.5:
            out.append(f"    {o} = {o} + {self.text(i, t, o, False)}")
        if r.random() < 0.4:
            out.append(f"    print({t})")
        return out + ["}", f'print("{{{t}}} {{{t}.len()}} {{{h}}} {{{o}}}")']

    def count(self):
        """Counts made in a loop under a key written twice or bound first,
        the map alone or held by a copy too."""
        r = self.rng
        m, h, i, o = self.fresh("m"), self.fresh("h"), self.fresh("i"), self.fresh("o")
        out = [f"var {m}: Map[str, i64] = {{}}", f"var {h} = {m}", f"var {o} = {self.pick('str')}",
               f"for {i} in 0..{r.randint(2, 8)} {{"]
        for _ in range(r.randint(1, 3)):
            key = r.choice([o, self.lit(), f'"k{{{i} % 2}}"', f'{o} + "{{{i} % 3}}"'])
            if r.random() < 0.5:
                k = self.fresh("key")
                out.append(f"    let {k} = {r.choice([key, self.text(i, o, o), f'"n{{more({m})}}"', f'"k{{{m}.len()}}"'])}")
                key = k
            n = r.choice([self.step(i), self.step(i), "1", f"more({m})", f"{m}.len()", f"edit({o}).len()"])
            out.append(f"    {m}.set({key}, ({m}.get({key}) ?? {r.choice(['0', '0', i, '7', '-1', f'seen({i})'])}) {r.choice('++-')} ({n}))")
        if r.random() < 0.6:
            out.append(f"    if {i} == {r.randint(0, 3)} {{ {h} = {m} }}")
        return out + ["}", f'print("{{{m}}} {{{h}}} {{{o}}}")']

    def stmt(self):
        r = self.rng
        if self.vars["str"] and r.random() < 0.25:
            return self.grow() if r.random() < 0.6 else self.count()
        c = r.random()
        if c < 0.12 or not self.vars["str"]:
            v = self.fresh("s")
            self.vars["str"].append(v)
            if r.random() < 0.5:
                return [f"var {v} = {self.lit()}"]
            return [f"var {v} = \"<{{{self.small()}}}|{{{self.lit()}}}>\""]
        if c < 0.20:
            v = self.pick("str")
            if r.random() < 0.5:
                return [f"{v} += {self.lit()}", f"print({v})"]
            o = self.pick("str")
            return [f"{v} = {v} + \"[\" + {o} + \"]\"", f"print({v})"]
        if c < 0.27:
            v = self.pick("str")
            return [f"print(\"{{{v}.len()}} {{{v}.to_upper()}} {{{v}.contains(\"o\")}} "
                    f"{{{v}.trim()}} {{{v}.replace(\"o\", \"0\")}} {{{v}.split(\" \").join(\"_\")}} "
                    f"{{{v}.pad_start(8, \".\")}} {{{v} == {self.lit()}}} {{{v} < {self.lit()}}}\")"]
        if c < 0.35 or not self.vars["list"]:
            v = self.fresh("xs")
            self.vars["list"].append(v)
            items = ", ".join(self.small() for _ in range(r.randint(1, 5)))
            return [f"var {v} = [{items}]"]
        if c < 0.43:
            v = self.pick("list")
            k = r.randint(0, 7)
            out = [f"{v}.push({self.small()})", f"{v}[{k} % {v}.len()] = {self.small()}"]
            if r.random() < 0.4:
                out += [f"if {v}.len() > 1 {{", f"    print(\"popped {{{v}.pop() ?? -100}}\")", "}"]
            if r.random() < 0.3:
                out += [f"{v}.sort()"]
            return out + [f"print(\"{{{v}}} {{{v}.sum()}} {{{v}.rev()}} {{{v}.slice(1, 3)}} "
                          f"{{{v}.contains(3)}} {{{v}.get({k}) ?? -1}} {{describe({v}, \"L\")}}\")"]
        if c < 0.50:
            v = self.pick("list")
            acc = self.fresh("acc")
            lim = r.randint(0, 6)
            return [f"var {acc} = \"\"",
                    f"for x in {v} {{",
                    f"    if x > {lim} {{",
                    f"        {r.choice(['break', 'continue'])}",
                    "    }",
                    "    let t = \"<{x}>\"",
                    f"    if x == {r.randint(-2, 4)} {{",
                    "        continue",
                    "    }",
                    f"    {acc} += t",
                    "}",
                    f"print({acc})"]
        if c < 0.58:
            v = self.fresh("p")
            self.vars["pt"].append(v)
            s = self.pick("str")
            return [f"var {v} = Pt{{ a: {self.small()}, s: {s}, tags: [{self.lit()}] }}",
                    f"{v}.a += {self.small()}",
                    f"{v}.tags.push({s})",
                    f"bump({v}, {self.small()})",
                    f"print({v})"]
        if c < 0.64 and self.vars["pt"]:
            p = self.pick("pt")
            ps = self.fresh("ps")
            return [f"var {ps}: [Pt] = [{p}]",
                    f"{ps}.push(Pt{{ a: 1, s: \"n\", tags: [] }})",
                    f"{ps}[0].a = {self.small()}",
                    f"{ps}[1].tags.push({self.lit()})",
                    f"print({ps})",
                    f"print({p}.s)"]
        if c < 0.72:
            sh = self.fresh("sh")
            s = self.pick("str")
            ctor = r.choice([f"Ci({self.small()})", f"Sq({self.small()}, {self.small()})",
                             f"Lbl({s}, Pt{{ a: 2, s: {s}, tags: [{s}] }})", "Nothing"])
            return [f"let {sh} = {ctor}",
                    f"match {sh} {{",
                    f"    Ci(r) if r > {r.randint(0, 5)} -> print(\"big circle {{r}}\")",
                    "    Ci(r) -> print(\"circle {r}\")",
                    "    Sq(w, h) -> print(\"square {w * h}\")",
                    "    Lbl(n, q) -> print(\"label {n} {q.a} {q.tags}\")",
                    "    Nothing -> print(\"nothing\")",
                    "}",
                    f"print({sh})"]
        if c < 0.80:
            m = self.fresh("m")
            s = self.pick("str")
            out = [f"var {m}: Map[str, i64] = {{}}"]
            for _ in range(r.randint(1, 4)):
                out.append(f"{m}.set({r.choice([s, self.lit()])}, {self.small()})")
            out += [f"print(\"{{{m}}} {{{m}.len()}} {{{m}.get({s}) ?? -1}} {{{m}.has({self.lit()})}} {{{m}.keys()}}\")",
                    f"print({m}.delete({self.lit()}))"]
            return out
        if c < 0.86:
            t = self.fresh("t")
            s = self.pick("str")
            return [f"let {t} = ({self.small()}, {s})",
                    f"let ({t}a, {t}b) = {t}",
                    f"print(\"{{{t}.0}} {{{t}.1}} {{{t}a}} {{{t}b}} {{{t}}}\")",
                    f"match {t} {{",
                    f"    ({r.randint(-1, 3)}, w) -> print(\"tuple {{w}}\")",
                    "    _ -> print(\"tuple other\")",
                    "}"]
        if c < 0.94 and self.nfall > 0:
            k = r.randrange(self.nfall)
            x = self.small()
            return [f"match ck{k}({x}) {{",
                    "    Ok(v) -> print(\"ok {v}\")",
                    "    Err(Small(n)) -> print(\"small {n}\")",
                    "    Err(Named(w)) -> print(\"named {w}\")",
                    "}",
                    f"print(\"{{ck{k}({self.small()}) ?? -7}}\")",
                    f"match chain{k}({x}) {{",
                    "    Ok(s) -> print(\"chain {s}\")",
                    "    Err(e) -> print(\"chain failed {e}\")",
                    "}"]
        sl = self.fresh("ws")
        s = self.pick("str")
        return [f"let {sl} = [{self.lit()}, {s}, {self.lit()}]",
                f"print(first_long({sl}, {r.randint(0, 5)}))",
                f"print(\"{{{sl}}} {{{sl}.len()}} {{{sl}.join(\"+\")}}\")"]


FLOAT_DECLS = """type Vec2 = { x: f64, y: f64, tag: i64 }

fn fnan() -> f64 {
    let z = 0.0
    z / z
}

fn finf() -> f64 {
    1.0 / 0.0
}

fn fmix(a: f64, b: i64, c: f64, d: f64, e: f64, f: f64, g: f64, h: f64, i: f64, j: f64, k: i64, l: f64) -> f64 {
    a * 1.5 + b.as_f64() - c / 2.0 + d * e - f + g * h + i - j + k.as_f64() * l
}

fn fdiv(x: f64, y: f64) -> f64 ! str {
    if y == 0.0 {
        fail("divide {x} by zero")
    }
    x / y
}

fn fchain(x: f64, y: f64) -> f64 ! str {
    let q = try fdiv(x, y)
    let r = try fdiv(q, x - 1.0)
    q + r
}

fn fscale(inout v: Vec2, by: f64) {
    v.x *= by
    v.y = v.y * by + 0.5
    v.tag += 1
}

fn fsum(xs: [f64]) -> f64 {
    var t = 0.0
    for x in xs {
        if x != x {
            continue
        }
        t += x
    }
    t
}
"""

FLOAT_LITS = ["0.0", "-0.0", "1.0", "-1.0", "0.5", "-2.5", "0.1", "3.0", "1e300", "-1e300",
              "2.5e-3", "1e-310", "123456.789", "9007199254740993.0", "4.9e-324", "255.9", "-128.5",
              "1.7976931348623157e308", "0.30000000000000004", "65535.5"]


class FloatGen:
    """Statements over `f64`: literals at the edges (both zeros, subnormals,
    the largest finite values) and NaN and the infinities computed; the four
    operations, `%` and `^`; every comparison, as a value and as a branch, NaN
    among the operands; conversions to and from every integer type and to the
    bits; the methods compiled as instructions and the ones the runtime does;
    doubles in lists, structs (one changed through an `inout` parameter),
    tuples, options, maps and results; a call with twelve arguments, ten of
    them doubles, so two travel on the stack; and twenty doubles live across
    calls, more than the registers a call preserves."""

    def __init__(self, rng):
        self.rng = rng
        self.n = 0

    def fresh(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def lit(self):
        x = self.rng.choice(FLOAT_LITS)
        return f"({x})" if x.startswith("-") else x

    def leaf(self, fs):
        r = self.rng.random()
        if fs and r < 0.55:
            return self.rng.choice(fs)
        if r < 0.65:
            return self.rng.choice(["fnan()", "finf()", "(-finf())"])
        return self.lit()

    def fexpr(self, fs, d=0):
        r = self.rng
        if d >= 3 or r.random() < 0.3:
            return self.leaf(fs)
        c = r.random()
        if c < 0.45:
            op = r.choice(["+", "-", "*", "/", "+", "*"])
            return f"({self.fexpr(fs, d + 1)} {op} {self.fexpr(fs, d + 1)})"
        if c < 0.52:
            return f"({self.fexpr(fs, d + 1)} % {self.fexpr(fs, d + 1)})"
        if c < 0.56:
            return f"({self.fexpr(fs, d + 1)} ^ {r.choice(['2.0', '0.5', '-1.0', '3.0'])})"
        if c < 0.64:
            return f"(-{self.fexpr(fs, d + 1)})"
        if c < 0.80:
            m = r.choice(["abs", "sqrt", "floor", "ceil", "round", "sin", "exp", "ln"])
            return f"{self.fexpr(fs, d + 1)}.{m}()"
        if c < 0.86:
            m = r.choice(["min", "max", "atan2", "hypot"])
            return f"{self.fexpr(fs, d + 1)}.{m}({self.fexpr(fs, d + 1)})"
        if c < 0.92:
            return f"({r.randint(-9, 9)}).as_f64()"
        cmp = r.choice(["<", "<=", ">", ">=", "==", "!="])
        return (f"(if {self.fexpr(fs, d + 1)} {cmp} {self.fexpr(fs, d + 1)} "
                f"{{ {self.fexpr(fs, d + 1)} }} else {{ {self.fexpr(fs, d + 1)} }})")

    def function(self, name):
        r = self.rng
        lines = [f"fn {name}() {{"]
        fs = []
        for _ in range(r.randint(2, 4)):
            v = self.fresh("g")
            lines.append(f"    var {v}: f64 = {self.fexpr(fs)}")
            fs.append(v)
        for _ in range(r.randint(8, 14)):
            lines += ["    " + x for x in self.stmt(fs)]
        lines += ["}", ""]
        return lines

    def stmt(self, fs):
        r = self.rng
        c = r.random()
        a = r.choice(fs)
        b = r.choice(fs)
        if c < 0.10:
            v = self.fresh("g")
            line = f"var {v}: f64 = {self.fexpr(fs)}"
            fs.append(v)
            return [line]
        if c < 0.18:
            op = r.choice(["=", "+=", "-=", "*=", "/="])
            return [f"{a} {op} {self.fexpr(fs)}", f"print({a})"]
        if c < 0.26:
            return [f"print(\"{{{a} < {b}}} {{{a} <= {b}}} {{{a} > {b}}} {{{a} >= {b}}} {{{a} == {b}}} {{{a} != {b}}}\")"]
        if c < 0.34:
            cmp = r.choice(["<", "<=", ">", ">=", "==", "!="])
            neg = r.choice(["", "not "])
            return [f"if {neg}({a} {cmp} {b}) {{",
                    f"    print(\"{self.fresh('br')} taken {{{a}}}\")",
                    "} else {",
                    f"    print(\"{self.fresh('br')} not taken {{{b}}}\")",
                    "}"]
        if c < 0.42:
            return [f"print(\"{{{a}.as_i64()}} {{{a}.as_u64()}} {{{a}.as_u8()}} {{{a}.as_i8()}} {{{a}.as_i32()}} "
                    f"{{{a}.as_u16()}} {{{a}.to_bits()}} {{{a}.to_bits().from_bits()}} {{{a}.is_nan()}} {{{a}.is_finite()}}\")"]
        if c < 0.50:
            n = r.randint(-300, 300)
            u = r.randint(0, 2 ** 64 - 1)
            ci = self.fresh("ci")
            cu = self.fresh("cu")
            return [f"let {ci}: i32 = {n}",
                    f"let {cu}: u64 = {u}",
                    f"print(\"{{{ci}.as_f64()}} {{{cu}.as_f64() / 3.0}} {{{a}.to_str()}} {{{a}.to_fixed({r.randint(0, 4)})}} {{{a}.cmp({b})}}\")"]
        if c < 0.58:
            xs = self.fresh("fl")
            return [f"var {xs}: [f64] = [{a}, {self.fexpr(fs)}, {self.lit()}]",
                    f"{xs}.push({b})",
                    f"{xs}[{r.randint(0, 3)}] = {self.fexpr(fs)}",
                    f"{xs}[0] += 1.5",
                    f"print(\"{{{xs}}} {{{xs}.len()}} {{fsum({xs})}} {{{xs}[1]}}\")",
                    f"{xs}.sort()",
                    f"print(\"{{{xs}}} {{{xs}.contains({a})}}\")"]
        if c < 0.66:
            p = self.fresh("vv")
            return [f"var {p} = Vec2{{ x: {a}, y: {self.fexpr(fs)}, tag: {r.randint(-3, 3)} }}",
                    f"fscale({p}, {self.fexpr(fs)})",
                    f"{p}.y -= {b}",
                    f"var {p}s: [Vec2] = [{p}]",
                    f"{p}s[0].x = {self.lit()}",
                    f"fscale({p}s[0], 2.0)",
                    f"print(\"{{{p}}} {{{p}.x + {p}.y}} {{{p}s}}\")"]
        if c < 0.72:
            t = self.fresh("ft")
            return [f"let {t} = ({a}, {r.randint(0, 9)}, {b})",
                    f"let ({t}a, {t}n, {t}b) = {t}",
                    f"let {t}o: Option[f64] = if {t}n > 4 {{ Some({t}a) }} else {{ None }}",
                    f"var {t}m: Map[str, f64] = {{}}",
                    f"{t}m.set(\"k\", {t}b)",
                    f"print(\"{{{t}}} {{{t}.0}} {{{t}a * {t}b}} {{{t}o ?? -1.0}} {{{t}m.get(\"k\") ?? 0.0}} {{{t}m}}\")"]
        if c < 0.80:
            return [f"match fdiv({a}, {r.choice([b, '0.0', self.lit()])}) {{",
                    "    Ok(q) -> print(\"quotient {q}\")",
                    "    Err(e) -> print(\"failed: {e}\")",
                    "}",
                    f"print(\"{{fchain({a}, {b}) ?? -9.5}}\")"]
        if c < 0.88:
            args = [self.fexpr(fs, 2) if k not in (1, 10) else str(r.randint(-5, 5)) for k in range(12)]
            return [f"print(fmix({', '.join(args)}))"]
        # Twenty doubles live across a call.
        names = [self.fresh("h") for _ in range(20)]
        out = []
        for k, nm in enumerate(names):
            out.append(f"let {nm} = {r.choice(fs)} * {k + 1}.0 + {self.lit()}")
        margs = [("2" if k == 1 else "3" if k == 10 else names[k]) for k in range(12)]
        out.append(f"print(\"mid {{fsum([{names[0]}, {names[1]}])}} {{fmix({', '.join(margs)})}}\")")
        out.append(f"print({' + '.join(names)})")
        return out


CLOSURE_DECLS = """type Ops = { name: str, f: fn(i64) -> i64 }

fn cl_add(x: i64) -> i64 {
    x + 1
}

fn cl_adder(n: i64) -> fn(i64) -> i64 {
    |x| x + n
}

fn cl_apply(f: fn(i64) -> i64, x: i64) -> i64 {
    f(x)
}

fn cl_twice(f: fn(i64) -> i64) -> fn(i64) -> i64 {
    |x| f(f(x))
}

fn cl_label(tag: str) -> fn(i64) -> str {
    |x| "{tag}{x}"
}
"""


class ClosureGen:
    """Closures and function values: closures capturing integers, strings,
    doubles, lists and structs by value, made, stored (in variables, a list,
    a struct's field) and called; named functions as values; closures
    answered by functions and closing over their parameters; the
    higher-order list methods with closure literals and named functions,
    `sort_by` through a struct's field; closures that answer `Ok` or `Err`;
    a closure making and calling another. Each prints what it computed."""

    def __init__(self, rng):
        self.rng = rng
        self.n = 0

    def fresh(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def small(self):
        return str(self.rng.randint(-4, 9))

    def function(self, name):
        r = self.rng
        c = self.fresh("c")
        s = self.fresh("s")
        f = self.fresh("fl")
        xs = self.fresh("xs")
        ws = self.fresh("ws")
        items = ", ".join(self.small() for _ in range(r.randint(0, 6)))
        lines = [f"fn {name}() {{",
                 f"    let {c} = {self.small()}",
                 f"    let {s} = {json.dumps(r.choice(WORDS))}",
                 f"    let {f} = {r.choice(['0.5', '1.25', '-2.0', '3.0'])}",
                 f"    var {xs}: [i64] = [{items}]",
                 f"    let {ws}: [str] = [{', '.join(json.dumps(r.choice(WORDS)) for _ in range(r.randint(0, 4)))}]"]
        for _ in range(r.randint(6, 12)):
            lines += ["    " + x for x in self.stmt(c, s, f, xs, ws)]
        lines += ["}", ""]
        return lines

    def stmt(self, c, s, f, xs, ws):
        r = self.rng
        k = r.random()
        if k < 0.10:
            g = self.fresh("g")
            return [f"let {g}: fn(i64) -> i64 = |x| x * {c} + {self.small()}",
                    f"print(\"{{{g}(3)}} {{cl_apply({g}, {self.small()})}} {{cl_twice({g})(1)}}\")"]
        if k < 0.20:
            op = r.choice(["+", "-", "*"])
            return [f"print({xs}.map(|x| x {op} {c}))",
                    f"print({xs}.filter(|x| x % 2 == 0 or x > {c}))"]
        if k < 0.28:
            return [f"print(\"{{{xs}.fold(0, |a, x| a + x * {c})}} {{{xs}.any(|x| x > {c})}} "
                    f"{{{xs}.all(|x| x != {c})}} {{{xs}.find(|x| x > {c})}}\")"]
        if k < 0.36:
            return [f"print({ws}.map(|w| w + {s}))",
                    f"print({ws}.filter(|w| w.len() > {r.randint(0, 3)}))",
                    f"print({ws}.fold({s}, |a, w| a + \"|\" + w))"]
        if k < 0.42:
            return [f"print({xs}.map(|x| x.as_f64() * {f}))",
                    f"print({xs}.map(|x| \"<{{x}}{{{s}}}>\"))"]
        if k < 0.50:
            ys = self.fresh("ys")
            return [f"var {ys} = {xs}",
                    f"{ys}.push({self.small()})",
                    f"{ys}.sort_by(|x| {r.choice(['0 - x', 'x * x', 'x % 3'])})",
                    f"print({ys})"]
        if k < 0.56:
            h = self.fresh("h")
            return [f"let {h}: fn(i64) -> i64 = cl_add",
                    f"print({xs}.map(cl_add))",
                    f"print(\"{{{h}(41)}} {{cl_adder({c})(10)}} {{cl_label({s})(7)}} {{{h}}}\")"]
        if k < 0.64:
            o = self.fresh("ops")
            return [f"let {o} = [Ops{{ name: {s}, f: |x| x + {c} }}, Ops{{ name: \"sq\", f: |x| x * x }}, Ops{{ name: \"k\", f: cl_adder({self.small()}) }}]",
                    f"for op in {o} {{",
                    f"    print(\"{{op.name}} {{op.f({self.small()})}}\")",
                    "}",
                    f"print({o}.map(|op| op.f(2)))"]
        if k < 0.72:
            rs = self.fresh("rs")
            return [f"let {rs} = {xs}.map(|x| if x > {c} {{ Err(\"big {{x}}\") }} else {{ Ok(x * 2) }})",
                    f"print({rs})",
                    f"if {rs}.len() > 0 {{",
                    f"    print({rs}[0] ?? -1)",
                    "}"]
        if k < 0.80:
            o = self.fresh("outer")
            return [f"let {o}: fn(i64) -> i64 = |a| {{",
                    f"    let inner: fn(i64) -> i64 = |b| a + b + {c}",
                    "    inner(a * 2)",
                    "}",
                    f"print(\"{{{o}(1)}} {{{o}({self.small()})}}\")"]
        if k < 0.88:
            sq = self.fresh("pq")
            return [f"var {sq}: [Ops] = []",
                    f"for i in 0..{r.randint(0, 3)} {{",
                    f"    {sq}.push(Ops{{ name: \"n{{i}}\", f: cl_adder(i * {c}) }})",
                    "}",
                    f"print({sq}.map(|op| op.f({self.small()})))"]
        return [f"print((0..{r.randint(0, 5)}).map(|i| i * {c}))",
                f"print((1..={r.randint(1, 6)}).filter(|i| i % 2 == 1))"]


PART4_DECLS = """type RNode = | RLeaf(n: i64) | RPair(l: ref RNode, r: ref RNode)

type RCell = { v: i64, items: [i64], tag: str }

effect REmit {
    fn emit(n: i64) -> i64
}

fn rn_sum(t: ref RNode) -> i64 {
    match t {
        RLeaf(n) -> n
        RPair(l, r) -> rn_sum(l) * 2 + rn_sum(r)
    }
}

fn r_bump(c: ref RCell, k: i64) {
    c.v += k
    c.items.push(k)
    c.tag += "+"
}

fn r_span(a: i64, n: i64) -> range {
    a..(a + n)
}

fn r_emit_twice(x: i64) -> i64 / {REmit} {
    REmit.emit(x) + REmit.emit(x + 1)
}
"""


class Part4Gen:
    """Part four's constructs: references -- cells written through `.value`
    and through fields and elements, a structure of them matched, a list of
    them, released and asked after -- ranges held as values and walked, an
    effect handled (nested, the innermost answering), `parallel` tasks in
    order, a parallel map, a struct updated with `..`, a builder, and the
    bit operations at a width. Each prints what it computed.

    A string field is appended to through a reference with `+=`: the second
    `+=` on a heap string was a use after free in the Cranelift build, which
    this generator found (docs/known-issues.md, 2026-10-25)."""

    def __init__(self, rng):
        self.rng = rng
        self.n = 0

    def fresh(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def small(self):
        return str(self.rng.randint(-4, 9))

    def function(self, name):
        lines = [f"fn {name}() {{"]
        for _ in range(self.rng.randint(4, 9)):
            lines += ["    " + x for x in self.stmt()]
        lines += ["}", ""]
        return lines

    def stmt(self):
        r = self.rng
        k = r.random()
        if k < 0.12:
            c = self.fresh("cell")
            return [f"let {c} = ref({self.small()})",
                    f"{c}.value += {self.small()}",
                    f"{c}.value = {c}.value * {self.small()}",
                    f"print(\"{{{c}.value}} {{alive({c})}}\")"]
        if k < 0.24:
            c = self.fresh("rc")
            return [f"let {c} = ref(RCell{{ v: {self.small()}, items: [], tag: {json.dumps(r.choice(WORDS))} }})",
                    f"r_bump({c}, {self.small()})",
                    f"r_bump({c}, {self.small()})",
                    f"{c}.items[{r.randint(0, 1)}] = {self.small()}",
                    f"{c}.items.push({c}.v)",
                    f"print(\"{{{c}.v}} {{{c}.items}} {{{c}.tag}}\")"]
        if k < 0.34:
            t = self.fresh("tree")
            a, b, c = self.small(), self.small(), self.small()
            return [f"let {t} = ref(RPair(ref(RLeaf({a})), ref(RPair(ref(RLeaf({b})), ref(RLeaf({c}))))))",
                    f"print(rn_sum({t}))"]
        if k < 0.44:
            rs = self.fresh("rs")
            tot = self.fresh("tot")
            return [f"let {rs} = [ref({self.small()}), ref({self.small()}), ref({self.small()})]",
                    f"{rs}[{r.randint(0, 2)}].value = {self.small()}",
                    f"var {tot} = 0",
                    f"for x in {rs} {{",
                    f"    {tot} += x.value",
                    "}",
                    f"release({rs}[2])",
                    f"print(\"{{{tot}}} {{{rs}[0] == {rs}[0]}} {{{rs}[0] == {rs}[1]}} {{alive({rs}[2])}}\")"]
        if k < 0.56:
            g = self.fresh("rg")
            a, n = self.small(), r.randint(0, 5)
            incl = r.choice(["..", "..="])
            return [f"let {g} = r_span({a}, {n})",
                    f"let {g}b = {a}{incl}{r.randint(-2, 8)}",
                    f"print(\"{{{g}}} {{{g}.len()}} {{{g}.sum()}} {{{g}.to_list()}} {{{g}b}} {{{g}b.len()}} {{{g} == {g}b}}\")",
                    f"print({g}.map(|i| i * {self.small()}))",
                    f"for i in {g}b {{",
                    "    print(i)",
                    "}"]
        if k < 0.66:
            m = self.small()
            return [f"with REmit handled_by REmitHandler{{ emit: |n| n * {m} }} {{",
                    f"    print(r_emit_twice({self.small()}))",
                    f"    with REmit handled_by REmitHandler{{ emit: |n| n + {self.small()} }} {{",
                    f"        print(REmit.emit({self.small()}))",
                    "    }",
                    f"    print(REmit.emit({self.small()}))",
                    "}"]
        if k < 0.74:
            lg = self.fresh("log")
            return [f"var {lg} = \"\"",
                    "parallel {",
                    "    spawn {",
                    f"        {lg} += \"a\"",
                    "    }",
                    "    spawn {",
                    f"        {lg} += \"{r.choice(WORDS)}\"",
                    "    }",
                    "}",
                    f"print({lg})"]
        if k < 0.82:
            xs = ", ".join(self.small() for _ in range(r.randint(0, 7)))
            return [f"print([{xs}].par_map(|x| x * {self.small()} + 1))",
                    f"print([{xs}].par_filter(|x| x % 2 == 0))"]
        if k < 0.88:
            c = self.fresh("up")
            return [f"let {c} = RCell{{ v: {self.small()}, items: [{self.small()}], tag: \"t\" }}",
                    f"let {c}b = RCell{{ ..{c}, v: {self.small()} }}",
                    f"print(\"{{{c}}} {{{c}b}}\")"]
        if k < 0.94:
            sb = self.fresh("sb")
            return [f"var {sb} = str_builder()",
                    f"{sb}.push_str({json.dumps(r.choice(WORDS))})",
                    f"{sb}.push_str(\"{{{self.small()}}}\")",
                    f"print(\"{{{sb}.len()}} {{{sb}.to_str()}}\")"]
        w = r.choice(["u8", "i8", "u16", "i32", "u64", "i64"])
        v = self.fresh("bv")
        return [f"let {v}: {w} = {r.randint(0, 120)}",
                f"print(\"{{{v}.count_ones()}} {{{v}.leading_zeros()}} {{{v}.trailing_zeros()}} "
                f"{{{v}.rotate_left({r.randint(0, 70)})}} {{{v}.rotate_right({r.randint(0, 70)})}} {{{v}.swap_bytes()}}\")"]



class RecGen:
    """Functions that call themselves, the shapes the one-level splice of a
    small self-recursive function meets (`compiler/mir/src/inline.gr`,
    docs/self-hosting.md section 6.40): one call of itself or two or three, the
    call left or right of its operator, a statement whose answer is dropped,
    an early `return`, a call inside a loop; `inout` parameters handed on,
    two of them swapped; strings, lists, a struct, a closure and doubles as
    parameters; nine parameters, so some go on the stack; a function that
    can fail and `try`s itself; and a pair recursing through each other
    beside one of them calling itself, which is not spliced. Depths run from
    zero to the 10,000 calls [E-RECURSION-DEPTH] guarantees. Each prints what
    it computed. `ending` is a panic inside a recursion -- `panic`, a
    division by zero, a stack overflow, at an even or an odd depth, so on a
    spliced level or a real one -- for the end of `main`."""

    def __init__(self, rng):
        self.rng = rng
        self.n = 0

    def fresh(self, base):
        self.n += 1
        return f"{base}{self.n}"

    def small(self):
        return str(self.rng.randint(-4, 9))

    def depth(self, top=10000):
        r = self.rng
        return min(top, r.choice([0, 1, 2, 3, 4, 7, 64, 999, 4000, 9999, 10000]))

    def function(self, name):
        """A function and the driver `name()` that calls it and prints."""
        r = self.rng
        shape = r.choice(["linear", "linear", "tree", "tree", "three", "inout", "swap", "strlen",
                          "strcat", "list", "closure", "loop", "early", "stmt", "float", "struct",
                          "many", "fallible", "mutual"])
        f = self.fresh("rec")
        decl, drive = getattr(self, "shape_" + shape)(f)
        return decl + [""] + [f"fn {name}() {{"] + ["    " + x for x in drive] + ["}", ""]

    def shape_linear(self, f):
        r = self.rng
        m, d, c = r.randint(-5, 7), r.randint(2, 9), self.small()
        step = r.choice([1, 1, 2])
        test = r.choice(["n <= 0", "n < 1"] + (["n == 0"] if step == 1 else []))
        combine = r.choice([
            f"{f}(n - {step}, acc * {m} + n % {d}) + {c}",
            f"{c} - {f}(n - {step}, acc + n)",
            f"(n * {m} + {f}(n - {step}, acc - {c})) % 1000003",
            f"{f}(n - {step}, n + acc * {m})",
        ])
        decl = [f"fn {f}(n: i64, acc: i64) -> i64 {{",
                f"    if {test} {{",
                "        acc",
                "    } else {",
                f"        {combine}",
                "    }",
                "}"]
        return decl, [f"print(\"{{{f}({self.depth()}, {self.small()})}} {{{f}({self.depth()}, {self.small()})}}\")"]

    def shape_tree(self, f):
        r = self.rng
        t, t2 = r.randint(1, 3), r.randint(1, 3)
        m, c1, c2, c3 = r.randint(1, 5), self.small(), self.small(), r.randint(1, 4)
        op = r.choice(["+", "-", "*"])
        decl = [f"fn {f}(n: i64, k: i64) -> i64 {{",
                f"    if n < {t} {{",
                f"        n * k + {c1}",
                "    } else {",
                f"        {f}(n - 1, k + {c2}) * {m} {op} {f}(n - {t2}, k * {c3})",
                "    }",
                "}"]
        return decl, [f"print(\"{{{f}({r.randint(0, 18)}, {self.small()})}}\")"]

    def shape_three(self, f):
        r = self.rng
        decl = [f"fn {f}(n: i64, k: i64) -> i64 {{",
                "    if n < 3 {",
                "        k - n",
                "    } else {",
                f"        {f}(n - 1, k) + {f}(n - 2, k) - {f}(n - 3, k + {self.small()})",
                "    }",
                "}"]
        return decl, [f"print(\"{{{f}({r.randint(0, 15)}, {self.small()})}}\")"]

    def shape_inout(self, f):
        r = self.rng
        m = r.randint(-3, 5)
        tail = r.choice([f"{f}(n - 1, acc) + acc",
                         f"acc + {f}(n - 1, acc)",
                         f"{f}(n - 1, acc) * 3 - acc"])
        decl = [f"fn {f}(n: i64, inout acc: i64) -> i64 {{",
                f"    acc = acc * {m} + n",
                "    if n <= 0 {",
                "        acc",
                "    } else {",
                f"        {tail}",
                "    }",
                "}"]
        a = self.fresh("a")
        return decl, [f"var {a} = {self.small()}",
                      f"let {a}r = {f}({self.depth(3000)}, {a})",
                      f"print(\"{{{a}r}} {{{a}}}\")"]

    def shape_swap(self, f):
        decl = [f"fn {f}(n: i64, inout a: i64, inout b: i64) -> i64 {{",
                "    a = a + n",
                "    if n <= 0 {",
                "        a - b",
                "    } else {",
                f"        {f}(n - 1, b, a)",
                "    }",
                "}"]
        x, y = self.fresh("x"), self.fresh("y")
        return decl, [f"var {x} = {self.small()}",
                      f"var {y} = {self.small()}",
                      f"let {x}r = {f}({self.depth(2000)}, {x}, {y})",
                      f"print(\"{{{x}r}} {{{x}}} {{{y}}}\")"]

    def shape_strlen(self, f):
        decl = [f"fn {f}(n: i64, s: str) -> i64 {{",
                "    if n <= 0 {",
                "        s.len()",
                "    } else {",
                f"        {f}(n - 1, s) + {self.small()}",
                "    }",
                "}"]
        w = json.dumps(self.rng.choice(WORDS))
        v = self.fresh("w")
        return decl, [f"let {v} = {w} + \"{{{self.small()}}}\"",
                      f"print(\"{{{f}({self.depth()}, {v})}} {{{v}}}\")"]

    def shape_strcat(self, f):
        r = self.rng
        p = r.randint(2, 5)
        decl = [f"fn {f}(n: i64, s: str) -> str {{",
                "    if n <= 0 {",
                "        s",
                f"    }} else if n % {p} == {r.randint(0, p - 1)} {{",
                f"        {f}(n - 1, s + \"{{n}}\")",
                "    } else {",
                f"        {f}(n - 1, s)",
                "    }",
                "}"]
        t = self.fresh("t")
        return decl, [f"let {t} = {f}({r.randint(0, 60)}, {json.dumps(r.choice(WORDS))})",
                      f"print(\"{{{t}.len()}} {{{t}}}\")"]

    def shape_list(self, f):
        r = self.rng
        decl = [f"fn {f}(n: i64, xs: [i64]) -> i64 {{",
                "    if n <= 0 {",
                "        xs.len()",
                "    } else {",
                f"        {f}(n - 1, xs) + " + r.choice(["xs.len()", f"xs[n % xs.len()] * {self.small()}"]),
                "    }",
                "}"]
        items = ", ".join(self.small() for _ in range(r.randint(1, 5)))
        v = self.fresh("xs")
        return decl, [f"let {v}: [i64] = [{items}]",
                      f"print(\"{{{f}({self.depth()}, {v})}} {{{v}.len()}}\")"]

    def shape_closure(self, f):
        decl = [f"fn {f}(n: i64, g: fn(i64) -> i64) -> i64 {{",
                "    if n <= 0 {",
                "        g(0)",
                "    } else {",
                f"        g(n) % 1000 + {f}(n - 1, g)",
                "    }",
                "}"]
        c = self.fresh("c")
        return decl, [f"let {c} = {self.small()}",
                      f"print(\"{{{f}({self.depth(4000)}, |x| x * {c} + {self.small()})}}\")"]

    def shape_loop(self, f):
        decl = [f"fn {f}(n: i64) -> i64 {{",
                "    var t = 1",
                "    var i = 0",
                "    while i < n {",
                f"        t = (t + {f}(i) * {self.rng.randint(1, 5)}) % 1000",
                "        i += 1",
                "    }",
                "    t",
                "}"]
        return decl, [f"print(\"{{{f}({self.rng.randint(0, 11)})}}\")"]

    def shape_early(self, f):
        r = self.rng
        p = r.randint(2, 7)
        decl = [f"fn {f}(n: i64, k: i64) -> i64 {{",
                "    if n <= 0 {",
                "        return k",
                "    }",
                f"    let a = {f}(n - 1, k + {self.small()})",
                f"    if a % {p} == 0 {{",
                "        return a / 2",
                "    }",
                "    a + n",
                "}"]
        return decl, [f"print(\"{{{f}({self.depth()}, {self.small()})}}\")"]

    def shape_stmt(self, f):
        decl = [f"fn {f}(n: i64, inout acc: i64) -> i64 {{",
                f"    acc += n * {self.small()}",
                "    if n > 0 {",
                f"        {f}(n - 1, acc)",
                "    }",
                "    acc",
                "}"]
        b = self.fresh("b")
        return decl, [f"var {b} = {self.small()}",
                      f"print(\"{{{f}({self.depth(3000)}, {b})}} {{{b}}}\")"]

    def shape_float(self, f):
        r = self.rng
        decl = [f"fn {f}(n: i64, x: f64) -> f64 {{",
                "    if n <= 0 {",
                "        x",
                "    } else {",
                f"        {f}(n - 1, x * {r.choice(['0.5', '0.75', '-0.5'])} + {r.choice(['1.25', '2.0', '-3.5'])})",
                "    }",
                "}"]
        return decl, [f"print(\"{{{f}({self.depth()}, {r.choice(['0.0', '3.0', '-1.5'])})}}\")"]

    def shape_struct(self, f):
        decl = [f"fn {f}(n: i64, p: Pt) -> i64 {{",
                "    if n <= 0 {",
                "        p.a + p.tags.len()",
                "    } else {",
                "        " + self.rng.choice([f"{f}(n - 1, p) + p.a",
                                     f"{f}(n - 1, Pt{{ a: p.a + n % {self.rng.randint(2, 9)}, s: p.s, tags: p.tags }})"]),
                "    }",
                "}"]
        return decl, [f"print(\"{{{f}({self.depth(3000)}, Pt{{ a: {self.small()}, s: \"q\", tags: [\"t\"] }})}}\")"]

    def shape_many(self, f):
        decl = [f"fn {f}(n: i64, a: i64, b: i64, c: i64, d: i64, e: i64, g: i64, h: i64, k: i64) -> i64 {{",
                "    if n <= 0 {",
                "        a - b + c - d + e - g + h - k",
                "    } else {",
                f"        {f}(n - 1, b, c, d, e, g, h, k, a + n)",
                "    }",
                "}"]
        args = ", ".join(self.small() for _ in range(8))
        return decl, [f"print(\"{{{f}({self.depth()}, {args})}}\")"]

    def shape_fallible(self, f):
        r = self.rng
        decl = [f"fn {f}(n: i64, stop: i64) -> i64 ! Oops {{",
                "    if n == stop {",
                "        fail(Small(n))",
                "    }",
                "    if n <= 0 {",
                "        return 0",
                "    }",
                f"    let x = try {f}(n - 1, stop)",
                f"    x + n % {r.randint(2, 9)}",
                "}"]
        n = self.depth(3000)
        return decl, [f"match {f}({n}, {r.randint(-1, max(0, n))}) {{",
                      "    Ok(v) -> print(\"ok {v}\")",
                      "    Err(Small(k)) -> print(\"small {k}\")",
                      "    Err(Named(w)) -> print(\"named {w}\")",
                      "}"]

    def shape_mutual(self, f):
        g = f + "b"
        decl = [f"fn {f}(n: i64) -> i64 {{",
                "    if n <= 0 {",
                f"        {self.small()}",
                "    } else {",
                f"        ({g}(n - 1) + {f}(n - 2)) % 1000003",
                "    }",
                "}",
                "",
                f"fn {g}(n: i64) -> i64 {{",
                "    if n <= 0 {",
                f"        {self.small()}",
                "    } else {",
                f"        {f}(n - 1) * 2 % 1000003",
                "    }",
                "}"]
        return decl, [f"print(\"{{{f}({self.rng.randint(0, 22)})}} {{{g}({self.rng.randint(0, 22)})}}\")"]

    def ending(self):
        """A panic inside a recursion, as `main`'s last statements: the
        declarations and the statements."""
        r = self.rng
        f = self.fresh("recend")
        n = r.randint(1, 400)
        k = r.random()
        if k < 0.4:
            decl = [f"fn {f}(n: i64, stop: i64) -> i64 {{",
                    "    if n == stop {",
                    "        panic(\"stopped at {n}\")",
                    "    }",
                    f"    if n <= 0 {{ 0 }} else {{ {f}(n - 1, stop) + 1 }}",
                    "}"]
            return decl, [f"print(\"{{{f}({n}, {r.randint(0, n)})}}\")"]
        if k < 0.7:
            decl = [f"fn {f}(n: i64, at: i64) -> i64 {{",
                    "    if n <= 0 {",
                    "        0",
                    "    } else {",
                    f"        100 / (n - at) + {f}(n - 1, at)",
                    "    }",
                    "}"]
            return decl, [f"print(\"{{{f}({n}, {r.randint(1, n)})}}\")"]
        if k < 0.85:
            decl = [f"fn {f}(n: i64, s: str) -> i64 {{",
                    "    if n == 0 {",
                    "        panic(\"deep {s.len()}\")",
                    "    }",
                    f"    {f}(n - 1, s + \"x\") + 1",
                    "}"]
            return decl, [f"let {f}s = \"w\"", f"print(\"{{{f}({n}, {f}s)}}\")"]
        # Past any depth: the stack check's panic, from a frame or a copy.
        decl = [f"fn {f}(n: i64) -> i64 {{",
                f"    {f}(n + 1) + 1",
                "}"]
        return decl, [f"print(\"{{{f}(0)}}\")"]


def run(cmd, timeout=None, env=None):
    timeout = timeout or LIMIT
    try:
        p = subprocess.run(RUNNER + cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, b"", b"timeout"


def run_tool(cmd):
    """A build step, which runs on the host whatever the target."""
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, b"", b"timeout"


def link_in_place(obj, out):
    """Links `obj` into `out`, keeping `out`'s inode (`lib/inplace.py`), with
    `cc` or the linker `S3_LINKER` names (`lib/s3engine.py`)."""
    stage = out + ".stage"
    p = subprocess.run(ENGINE.link_command(obj, RUNTIME, stage), capture_output=True, text=True)
    if p.returncode != 0:
        return p
    ENGINE.write_in_place(stage, out)
    return p


def build_reference(src, ref):
    """The Cranelift build of `src` into `ref`: `grasm build --native`, or
    for x86-64 the object `--target x86_64-apple-darwin` emits, linked by
    `cc -arch x86_64` with the x86-64 runtime. Answers (ok, why)."""
    if not X64:
        b = build_native(GRASM, src, ref, "--native")
        return b.returncode == 0 and os.path.exists(ref), b.stderr or ""
    obj = ref + ".o"
    if os.path.exists(obj):
        os.remove(obj)
    b = subprocess.run([GRASM, "build", src, "--native", "--target", ENGINE.X64_TRIPLE, "-o", ref],
                       capture_output=True, text=True)
    if b.returncode != 0 or not os.path.exists(obj):
        return False, b.stderr or b.stdout
    stage = ref + ".stage"
    p = subprocess.run(["cc", "-arch", "x86_64", obj, RUNTIME, "-o", stage, "-Wl,-dead_strip"],
                       capture_output=True, text=True)
    if p.returncode != 0:
        return False, p.stderr
    ENGINE.write_in_place(stage, ref)
    return True, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--programs", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261021)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    work = tempfile.mkdtemp(prefix="fuzz_s3_")
    # `S3=<binary>` fuzzes that driver instead of one built here, with
    # `S3_EXTRA` added to each compilation, as the other S3 gates take them
    # (`scripts/s3controls.sh` points them at a deliberately broken one).
    s3 = os.environ.get("S3") or os.path.join(work, "s3")
    extra = ENGINE.driver_args() + (os.environ.get("S3_EXTRA") or "").split()
    if not os.path.isfile(RUNTIME):
        print(f"the runtime {RUNTIME} is missing")
        return 1
    if not os.environ.get("S3"):
        p = subprocess.run([GRASM, "build", os.path.join(ROOT, "compiler/s3/src/main.gr"), "--native", "-o", s3],
                           capture_output=True, text=True, cwd=ROOT)
        if p.returncode != 0:
            print("compiler/s3 does not build:")
            print(p.stdout + p.stderr)
            return 1
    rng = random.Random(args.seed)
    made = 0
    not_checked = 0
    agree = 0
    stressed = 0
    panicked = 0
    leak_checked = 0
    failures = []
    for idx in range(args.programs):
        g = Gen(random.Random(rng.random()))
        src_text = g.program()
        src = os.path.join(work, "p.gr")
        with open(src, "w") as f:
            f.write(src_text)
        tir = os.path.join(work, "p.tir")
        # `FRONT=` makes the TIR with that frontend (scripts/withstage.sh).
        p = subprocess.run([os.environ.get("FRONT") or GRASM, "tir", src], capture_output=True, text=True)
        if p.returncode != 0:
            # The generator wrote something the checker refuses: a generator
            # bug, counted and shown, never compared.
            not_checked += 1
            if not_checked <= 3:
                print(f"program {idx} does not check:\n{p.stderr[:600]}")
                if args.keep:
                    bad = os.path.join(work, f"unchecked_{idx}.gr")
                    with open(bad, "w") as f:
                        f.write(src_text)
                    print(f"  kept: {bad}")
            continue
        with open(tir, "w") as f:
            f.write(p.stdout)
        made += 1
        reasons = s3_subset.classify(s3_subset.parse(p.stdout))
        if reasons:
            failures.append((idx, "outside the subset: " + "; ".join(sorted(set(reasons)))[:300], src_text))
            continue
        ref = os.path.join(work, "ref")
        built, why = build_reference(src, ref)
        if not built:
            failures.append((idx, "the Cranelift build fails: " + why[:300], src_text))
            continue
        want = run([ref])
        if want[0] == 101:
            panicked += 1
        ok = True
        for regs in (None, 3):
            obj = os.path.join(work, "p.o")
            cmd = [s3, tir, "-o", obj] + ([] if regs is None else ["--max-regs", str(regs)]) + extra
            c = run_tool(cmd)
            if c[0] != 0:
                failures.append((idx, f"the backend answered {c[0]} (regs {regs}): {c[2][:300]!r}", src_text))
                ok = False
                break
            exe = os.path.join(work, "s3exe")
            ln = link_in_place(obj, exe)
            if ln.returncode != 0:
                failures.append((idx, f"the object does not link: {ln.stderr[:300]}", src_text))
                ok = False
                break
            got = run([exe])
            if got != want:
                failures.append((idx, f"regs {regs}: Cranelift exit {want[0]}, s3 exit {got[0]}\n"
                                      f"  Cranelift: {want[1][-300:]!r} {want[2][-200:]!r}\n"
                                      f"  s3:        {got[1][-300:]!r} {got[2][-200:]!r}", src_text))
                ok = False
                break
            # Its reference counting: nothing live when `main` returns
            # (`scripts/s3rc.sh` checks the corpus the same way).
            if regs is None and want[0] == 0:
                lk = run([exe], env=dict(os.environ, GRASM_LEAK_CHECK="1"))
                if lk[0] != 0 or b"leak check: nothing live at exit" not in lk[2]:
                    failures.append((idx, f"the leak check: exit {lk[0]}, {lk[2][-200:]!r}", src_text))
                    ok = False
                    break
                leak_checked += 1
            if regs is not None:
                stressed += 1
        if ok:
            agree += 1
    for idx, why, text in failures[:5]:
        print(f"FAILED program {idx}: {why}")
        if args.keep:
            path = os.path.join(work, f"failed_{idx}.gr")
            with open(path, "w") as f:
                f.write(text)
            print(f"  kept: {path}")
    if not args.keep:
        shutil.rmtree(work, ignore_errors=True)
    print(f"target: {'x86_64 (under Rosetta)' if X64 else 'arm64'}   programs: {args.programs}   compared: {made}   identical: {agree}   stressed: {stressed}   "
          f"leak-checked: {leak_checked}   panicked: {panicked}   failed: {len(failures)}   "
          f"not checked: {not_checked}")
    if failures:
        return 1
    # Most programs end by returning from `main`, and every one of those was
    # leak-checked; a fuzzer whose programs all panicked checked no counts.
    if leak_checked < agree // 2:
        print(f"only {leak_checked} of {agree} programs were leak-checked")
        return 1
    # A generator whose programs mostly fail to check is testing nothing.
    if not_checked * 10 > args.programs or agree < args.programs * 8 // 10:
        print("too few programs were compared for this to mean anything")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
