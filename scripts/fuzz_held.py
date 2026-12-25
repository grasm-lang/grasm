#!/usr/bin/env python3
"""What a loop holds on to, and everything that can take it away.

A native build keeps things about a variable for the whole of a loop: that
`b.at(i)` is inside the buffer when `i < n`, a pointer to a list's elements,
the open buffer of a list or a string being filled, a list's element lent
instead of copied. Each is right only while the loop does nothing else with
that variable, and each was decided by a walk that skipped what it did not
know. So a native build of the Rust command read and wrote outside a buffer,
read a stale length, changed a copy, and took an inner variable for the outer
one (docs/known-issues.md, found 2026-12-24 and 2026-12-25).

The grid is every held thing, by every way of touching the variable (a read, a
call that lends it, one that takes it `inout`, an assignment, a write in place),
by every kind of syntax that touch can sit in (NODES), by where in the loop it
is; then every held thing by every way an inner variable takes its name
(SHADOWS), by every way a second holder keeps the list (HOLDERS), what a
function put in its caller's place finds there (SPLICES), and a list handed on
while an element read out of it is still wanted (GIVEN, AFTER, FROM); and what
is kept for a name alone, by every inner variable of that name (NAMED).
`grasm run` holds nothing, and is the reference. A program whose reference panics is run a cell
at a time, so that an index out of bounds is compared too: the native build
must stop at it, not read on.

The table at the end says how many cells of each kind ran; a row without any
fails the run.

    GRASM=... scripts/fuzz_held.py [--count N] [--seed S] [--generic | --plain] [--keep] [--stop]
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

# Freed memory is overwritten, and new memory is not zero, in what the native
# build gets from the system: a read of a freed list is then a wrong answer,
# not a lucky right one. (macOS; elsewhere these mean nothing.)
SCRIBBLE = {"MallocNanoZone": "0", "MallocScribble": "1", "MallocPreScribble": "1"}

PRELUDE = """type Bx = { v: [i64], n: i64 }
type Pt = { x: i64, y: i64 }
type Sh = | Num(n: i64) | Nil

let lim = 5
let table = [3, 1, 4, 1]

fn mix(a: i64, x: i64) -> i64 { (a * 31 + x + 7) % 1000003 }
fn idn(x: i64) -> i64 { x }
fn may(x: i64) -> i64 ! str { if x < 0 - 9 { fail("low") } else { x } }
fn setto[T](inout x: T, y: T) -> i64 {
    x = y
    1
}
fn total(v: [i64]) -> i64 { v.sum() }
fn swap4(inout v: [i64]) -> i64 {
    v = [40, 41, 42, 43, 44, 45]
    1
}
fn cut(inout v: [i64]) -> i64 {
    v = [50, 51]
    1
}
fn poke(inout v: [i64]) -> i64 {
    v[0] = v[0] + 60
    1
}
fn grow(inout v: [i64]) -> i64 {
    v.push(61)
    v.len()
}
fn blen(b: bytes) -> i64 { b.len() }
fn bcut(inout b: bytes) -> i64 {
    b = "xy".to_bytes()
    1
}
fn bput(inout b: bytes) -> i64 {
    b = "ABCDEFGHIJKL".to_bytes()
    1
}
fn up(inout n: i64) -> i64 {
    n = 12
    1
}
fn hop(inout i: i64) -> i64 {
    i = i + 5
    1
}
fn slen(s: str) -> i64 { s.len() }
fn sput(inout s: str) -> i64 {
    s = "new{s.len()}"
    1
}
"""

# Every kind of node an `i64` can sit in, with @ where it does.
NODES = {
    "alone": "@",
    "call": "idn(@)",
    "operand": "(1 + @)",
    "right operand": "(2 * (3 + @))",
    "negation": "(0 - (-(@)))",
    "text": '"{@}".len()',
    "if": "if acc >= 0 { @ } else { 0 }",
    "else": "if acc < 0 { 0 } else { @ }",
    "else if": "if acc < 0 { 0 } else if acc >= 0 { @ } else { 2 }",
    "condition": "if @ > 0 { 1 } else { 2 }",
    "else-if condition": "if acc < 0 { 0 } else if @ > 0 { 1 } else { 2 }",
    "arm": "match acc % 1 {\n0 -> @\n_ -> 0\n}",
    "guard": "match acc % 1 {\nq if @ > 0 -> 1\n_ -> 2\n}",
    "scrutinee": "match @ {\n1 -> 5\n_ -> 6\n}",
    "block": "{\nlet z = @\nz + 1\n}",
    "tuple let": "{\nlet (y, z) = (@, 1)\ny + z\n}",
    "assignment": "{\nvar z = 0\nz = @\nz\n}",
    "index": "[5, 6, 7][(@) % 3]",
    "list": "[@, 2].sum()",
    "tuple": "(@, 2).0",
    "map value": '({"k": @}.get("k") ?? 0)',
    "map key": "({@: 3}.get(1) ?? 0)",
    "struct": "(Pt{ x: @, y: 1 }).x",
    "variant": "match Num(@) {\nNum(q) -> q\nNil -> 0\n}",
    "range start": "((@)..90).len()",
    "range end": "(0..(@)).len()",
    "for header": "{\nvar z = 0\nfor q in 0..(@) % 7 { z += q + 1 }\nz\n}",
    "for body": "{\nvar z = 0\nfor q in 0..1 { z += @ }\nz\n}",
    "while header": "{\nvar z = 0\nwhile z + (@) * 0 < 2 { z += 1 }\nz\n}",
    "while body": "{\nvar z = 0\nwhile z < 1 { z = z + 1 + (@) }\nz\n}",
    "method": "(@).max(0)",
    "method argument": "(3).max(@)",
    "option": "(Some(@) ?? 0)",
    "try": "try may(@)",
    "unsafe": "unsafe { @ }",
}
# A closure cannot write what it captured, nor can a region give it back.
READ_NODES = {
    "closure": "(|| @)()",
    "closure argument": "[@].map(|q| q + 1).sum()",
    "map closure": "[1, 2].map(|q| q + (@)).sum()",
}

# target: (reads, writes). A write that shortens may make the next index panic.
LIST_T = (
    {"length": "v.len()", "element": "v[1]", "lent": "total(v)", "method": "v.sum()"},
    {
        "replaced inout": "swap4(v)",
        "shortened inout": "cut(v)",
        "poked inout": "poke(v)",
        "grown inout": "grow(v)",
        "generic inout": "setto(v, [80, 81, 82, 83, 84])",
        "assigned": "{\nv = [70, 71, 72, 73, 74]\n1\n}",
        "written": "{\nv[1] = v[1] + 5\n1\n}",
        "pushed": "{\nv.push(9)\n1\n}",
    },
)
BYTES_T = (
    {"length": "b.len()", "byte": "b.at(1)", "lent": "blen(b)", "bound": "n", "index": "i"},
    {
        "shortened inout": "bcut(b)",
        "replaced inout": "bput(b)",
        "assigned": '{\nb = "pq".to_bytes()\n1\n}',
        "bound inout": "up(n)",
        "bound method": "n.up()",
        "bound generic": "setto(n, 12)",
        "bound assigned": "{\nn = 12\n1\n}",
        "index inout": "hop(i)",
        "index assigned": "{\ni = i + 5\n1\n}",
    },
)
STR_T = (
    {"length": "s.len()", "lent": "slen(s)", "compared": 'if s == "a" { 1 } else { 2 }', "piece": '"{s}!".len()'},
    {"inout": "sput(s)", "assigned": '{\ns = "zz"\n1\n}', "appended": '{\ns = s + "k"\n1\n}'},
)

LIST = "var v = [11, 12, 13, 14]\n"
PTS = "var v = [Pt{ x: 1, y: 2 }, Pt{ x: 3, y: 4 }, Pt{ x: 5, y: 6 }, Pt{ x: 7, y: 8 }]\n"


class Held:
    """A loop that holds `name`: its text with ^0 at the head of the body and ^1
    after the use, and ^H for a condition, and the same use of a fresh `name`."""

    def __init__(self, loop, targets, name, fresh, use, show):
        self.loop, self.targets, self.name = loop, targets, name
        self.fresh, self.use, self.show = fresh, use, show


HELD = {
    "bytes, read, step": Held(
        'var b = "abcdefgh".to_bytes()\nvar n = 8\nvar i = 0\nwhile i < n {\n^0acc = mix(acc, b.at(i))\n^1i = i + 1\n}\n',
        BYTES_T, "b", '"xy".to_bytes()', "b.at(1)", "{b.len()} {n} {i}",
    ),
    "bytes, step, read": Held(
        'var b = "abcdefgh".to_bytes()\nvar n = 7\nvar i = 0\nwhile i < n {\n^0i += 1\nacc = mix(acc, b.at(i))\n^1}\n',
        BYTES_T, "b", '"xy".to_bytes()', "b.at(1)", "{b.len()} {n} {i}",
    ),
    "list, read, for": Held(
        LIST + "for i in 0..4 {\n^0acc = mix(acc, v[i])\n^1}\n", LIST_T, "v", "[90, 91, 92, 93]", "v[i]", "{v}"
    ),
    "list, write, for": Held(
        LIST + "for i in 0..4 {\n^0v[i] = v[i] * 2 + i\n^1}\n", LIST_T, "v", "[90, 91, 92, 93]", "v[i]", "{v}"
    ),
    "list, add, while": Held(
        LIST + "var i = 0\nwhile i < v.len() and i < 9 and ^H {\n^0v[i] += 3\n^1i += 1\n}\n",
        LIST_T, "v", "[90, 91, 92, 93, 94, 95, 96, 97, 98]", "v[i]", "{v}",
    ),
    "list, read, while": Held(
        LIST + "var i = 0\nwhile i < 4 and ^H {\n^0acc = mix(acc, v[i])\n^1i += 1\n}\n",
        LIST_T, "v", "[90, 91, 92, 93]", "v[i]", "{v}",
    ),
    "list, outer loop": Held(
        LIST + "for i in 0..4 {\n^0for j in 0..2 {\nacc = mix(acc, v[j] + v[i])\n}\n^1}\n",
        LIST_T, "v", "[90, 91, 92, 93]", "v[i]", "{v}",
    ),
    "list, pushed, for": Held(
        LIST + "for i in 0..4 {\n^0v.push(i)\n^1}\n", LIST_T, "v", "[90, 91, 92, 93]", "v[i]", "{v}"
    ),
    "list, pushed, while": Held(
        LIST + "var i = 0\nwhile i < 4 and ^H {\n^0v.push(i)\n^1i += 1\n}\n",
        LIST_T, "v", "[90, 91, 92, 93]", "v[i]", "{v}",
    ),
    "text, joined, for": Held(
        'var s = "a"\nfor i in 0..4 {\n^0s = s + "x{i}"\n^1}\n', STR_T, "s", '"inner{i}"', "s.len()", "{s}"
    ),
    "text, added, while": Held(
        'var s = "a{acc}"\nvar i = 0\nwhile i < 4 and ^H {\n^0s += "x{i}"\n^1i += 1\n}\n',
        STR_T, "s", '"inner{i}"', "s.len()", "{s}",
    ),
}

# An inner variable by the name of the held one, and a use of it.
SHADOWS = {
    "let": "let $ = %\nacc = mix(acc, @)\n",
    "let in a branch": "if i > 1 {\nlet $ = %\nacc = mix(acc, @)\n}\n",
    "tuple let": "let ($, q) = (%, 1)\nacc = mix(acc, @ + q)\n",
    "for": "for $ in [%] { acc = mix(acc, @) }\n",
    "match": "acc = mix(acc, match Some(%) {\nSome($) -> @\nNone -> 0\n})\n",
    "tuple pattern": "acc = mix(acc, match (%, 1) {\n($, q) -> @ + q\n})\n",
    "closure": "let f = |$| @\nacc = mix(acc, f(%))\n",
    "map closure": "acc = mix(acc, [%].map(|$| @).sum())\n",
}
# The same, where the inner one is what the loop's use looks like.
INNER_USE = {
    "v": [
        "if i > 1 {\nvar v = [70, 71, 72, 73, 74, 75, 76, 77, 78, 79]\nv[i] = 5\nacc = mix(acc, v[i])\n}\n",
        "if i > 1 {\nvar v = [70]\nv.push(i)\nacc = mix(acc, v.len())\n}\n",
        "if i > 1 {\nvar v = [70]\nfor k in 0..3 { v.push(k) }\nfor k in 0..3 { v[k] = v[k] + v[k + 1] }\nacc = mix(acc, v[2])\n}\n",
    ],
    "s": [
        'if i > 1 {\nvar s = "q"\ns = s + "y{i}"\nacc = mix(acc, s.len())\n}\n',
        'if i > 1 {\nvar s = "q"\nfor k in 0..3 { s += "y{k}" }\nacc = mix(acc, s.len())\n}\n',
    ],
    "b": [
        'if i > 1 {\nlet b = "pqr".to_bytes()\nvar j = 0\nwhile j < 3 {\nacc = mix(acc, b.at(j))\nj += 1\n}\n}\n',
        "if i > 1 {\nlet n = 3\nacc = mix(acc, b.at(n))\n}\n",
    ],
}

# Another holder of the list: taken at the head of the body, looked at after.
HOLDERS = {
    "let": ("let h = v\n", "h.sum()"),
    "tuple let": ("let (h, q) = (v, 1)\n", "h.sum()"),
    "tuple": ("let h = (v, 1)\n", "h.0.sum()"),
    "list": ("let h = [v]\n", "h[0].sum()"),
    "map": ('let h = {"a": v}\n', '(h.get("a") ?? []).sum()'),
    "struct": ("let h = Bx{ v: v, n: 1 }\n", "h.v.sum()"),
    "struct update": ("let g = Bx{ v: [1], n: 1 }\nlet h = Bx{ ..g, v: v }\n", "h.v.sum()"),
    "option": ("let h = Some(v)\n", "(h ?? []).sum()"),
    "closure": ("let h = || v[1] * 100 + v.len()\n", "h()"),
    "closure by index": ("let h = |q| v[q]\n", "h(0) + h(1)"),
    "kept": ("kept.push(v)\n", "kept[kept.len() - 1].sum()"),
    "if": ("let h = if i > 0 { v } else { [0] }\n", "h.sum()"),
    "match": ("let h = match i {\n0 -> [0]\n_ -> v\n}\n", "h.sum()"),
    "block": ("let h = {\nlet z = v\nz\n}\n", "h.sum()"),
    "unsafe": ("let h = unsafe { v }\n", "h.sum()"),
    "call": ("let h = same(v)\n", "h.sum()"),
    "for": ("var h = [0]\nfor q in [v] { h = q }\n", "h.sum()"),
    "assigned": ("var h = [0]\nh = v\n", "h.sum()"),
}

# A whole function body each: what a function finds where its caller stands,
# the versioned `for`, a lent element, a list of structs.
SPLICES = {
    "own text": 'var s = "a"\nfor i in 0..3 {\ns = s + "x{i}"\nacc = mix(acc, tag(i))\n}\nprint("{s}")',
    "own list": 'var v = [1]\nfor i in 0..3 {\nv.push(i)\nacc = mix(acc, fill(i))\n}\nprint("{v}")',
    "own indexed list": 'var v = [1, 2, 3]\nfor i in 0..3 {\nv[i] += 1\nacc = mix(acc, pick(i))\n}\nprint("{v}")',
    "a constant": 'let lim = 100\nacc = mix(acc, addlim(1))\nprint("{lim}")',
    "a constant list": 'var table = [10, 20, 30, 40]\nfor i in 0..3 {\nacc = mix(acc, fromtable(i))\ntable[i] += 1\n}\nprint("{table}")',
    "a constant read then bound": "let lim = 100\nacc = mix(acc, relim(1) + lim)",
    "a function": "let idn = |x| x + 100\nacc = mix(acc, twice(1) + idn(1))",
    "a lent element": "acc = mix(acc, replaced(3))",
    "a lent element, by a range": "acc = mix(acc, reranged(3))",
    "a parameter's name": "var x = 3\nvar y = 10\ny += twice(y + x)\nacc = mix(acc, y + x)",
    "for, the index rebound": "var v = [1, 2, 3]\nfor i in 0..3 {\nlet i = i + 50\nacc += v[i]\n}",
    "for, a write, the index rebound": 'var v = [1, 2, 3]\nvar w = [4, 5, 6]\nfor i in 0..3 {\nlet i = i + 4\nv[i] = 77\n}\nprint("{v} {w}")',
    "for, the offset rebound": "var v = [1, 2, 3]\nvar k = 0\nfor i in 0..3 {\nlet k = 9\nacc += v[i + k]\n}",
    "for, the offset assigned": "var v = [1, 2, 3]\nvar k = 0\nfor i in 0..3 {\nacc += v[i + k]\nk = k + 1\n}",
    "for, the list rebound": "var v = [1, 2, 3]\nfor i in 0..3 {\nlet v = [9]\nacc += v[i]\n}",
    "for, past the end": "var v = [1, 2, 3]\nfor i in 0..4 {\nacc += v[i]\n}",
    "for, below the start": "var v = [1, 2, 3]\nfor i in 0..3 {\nacc += v[i - 1]\n}",
    "for, inclusive": "var v = [1, 2, 3]\nfor i in 0..=3 {\nv[i] = acc\n}",
    "for, floats": 'var v = [1.5, 2.5, 3.5, 4.5, 5.5]\nlet w = v\nfor i in 0..5 { v[i] = v[i] * 2.0 + w[i] }\nprint("{v} {w}")',
    "structs, written": 'PTSlet w = v\nfor i in 0..4 { v[i] = Pt{ x: i, y: w[i].x } }\nfor i in 0..4 { acc = mix(acc, v[i].x * 10 + w[i].x) }',
    "structs, read then written": "PTSlet w = v\nfor i in 0..4 {\nvar p = v[i]\np.x += 5\nv[i] = p\n}\nfor i in 0..4 { acc = mix(acc, v[i].x * 10 + w[i].x) }",
    "structs, held in the loop": "PTSfor i in 0..4 {\nlet h = v\nv[i] = Pt{ x: 9, y: 9 }\nacc = mix(acc, h[i].x * 10 + v[i].x)\n}",
    "structs, while": "PTSlet w = v\nvar i = 0\nwhile i < v.len() {\nv[i] = Pt{ x: v[i].y, y: i }\ni += 1\n}\nfor i in 0..4 { acc = mix(acc, v[i].x * 10 + w[i].x) }",
    "header, grown": 'var v = [1, 2, 3]\nwhile grow(v) < 9 { v[0] = v[0] + v[1] }\nprint("{v}")',
    "header, in a map": 'var v = [1, 2]\nwhile ({"a": v}.get("a") ?? []).len() < 6 { v.push(1) }\nprint("{v}")',
    "header, a range": 'var s = "a"\nwhile (0..s.len()).len() < 5 { s = s + "x" }\nprint("{s}")',
    "header, a text": 'var s = "a"\nwhile "{s}".len() < 5 { s += "x" }\nprint("{s}")',
    "a generic's text": 'print("{gtext(true, 1)} {gtext(1.5, 1)} {gtext([1], 1)} {gtext(7, 1)}")',
    "a generic's list": 'print("{glist(true, 1)} {glist(1.5, 1)} {glist([1], 1)} {glist(7, 1)}")',
    "a generic's map": 'print("{gmap(true, 1)} {gmap(1.5, 1)} {gmap([1], 1)} {gmap(7, 1)}")',
    "index, a range": "var v = [1, 2, 3, 4, 5, 6]\nacc += v[(0..swap4(v) + 2).len()] * 100 + v[0]",
}
HELPERS = """
fn same(v: [i64]) -> [i64] { v }
fn tag(k: i64) -> i64 {
    var s = "q"
    s = s + "y{k}"
    s.len()
}
fn fill(k: i64) -> i64 {
    var v = [k]
    v.push(k + 1)
    v.sum()
}
fn pick(k: i64) -> i64 {
    let v = [70, 80, 90]
    v[k]
}
fn addlim(x: i64) -> i64 { x + lim }
fn relim(x: i64) -> i64 {
    let lim = lim + x
    lim
}
fn fromtable(x: i64) -> i64 { table[x] }
fn twice(x: i64) -> i64 {
    let y = idn(x)
    y * 2
}
type Nm = { name: str, a: i64, b: i64, c: i64, d: i64, e: i64 }
fn named(k: i64) -> [Nm] {
    [Nm{ name: "n{k}", a: k, b: k, c: k, d: k, e: k }, Nm{ name: "mm{k}", a: k, b: k, c: k, d: k, e: k }]
}
fn replaced(k: i64) -> i64 {
    var xs = named(k)
    let node = xs[1]
    xs = named(9)
    node.name.len() * 100 + node.a * 10 + xs[0].a
}
fn reranged(k: i64) -> i64 {
    var xs = named(k)
    let node = xs[1]
    let r = (0..{
        xs = named(9)
        2
    }).len()
    r * 1000 + node.name.len() * 100 + node.a * 10 + xs[0].a
}
fn gtext[T](x: T, k: i64) -> str {
    let n = k
    var s = "a"
    for i in 0..3 {
        let n = x
        s = s + "{n},"
    }
    var i = 0
    while i < 3 {
        let (n, m) = (x, i)
        s += "{n}{m},"
        i += 1
    }
    for n in [x, x] {
        s += "{n},"
    }
    s + "{n}"
}
fn glist[T](x: T, k: i64) -> str {
    let n = k
    let a = [{
        let n = x
        n
    }]
    let (b, c) = ([{
        let (n, m) = (x, k)
        n
    }], [match Some(x) {
        Some(n) -> n
        None -> x
    }])
    "{a} {b} {c} {n}"
}
fn gmap[T](x: T, k: i64) -> str {
    let n = k
    let a = [1, 2].map(|i| {
        let n = x
        n
    })
    let b = [n, 2].map(|n| x)
    "{a} {b} {n}"
}
type Rw = { items: [Nm], n: i64 }
fn gone(v: [Nm]) -> i64 {
    var w = v
    w[0] = Nm{ name: "zz", a: 90, b: 91, c: 92, d: 93, e: 94 }
    w.push(w[0])
    w[1].a
}
fn taken(own v: [Nm]) -> i64 {
    var w = v
    w[0] = Nm{ name: "zz", a: 90, b: 91, c: 92, d: 93, e: 94 }
    w[1].a
}
fn second(r: Rw) -> i64 { r.items[1].a }
fn busy(k: i64) -> i64 {
    var n = 0
    for i in 0..40 {
        let v = named(800 + i)
        n += v[1].a
    }
    n + k
}
effect Cfg {
    fn value() -> i64
}
let kw = "q"
fn ask(h: CfgHandler) -> i64 {
    var got = 0
    with Cfg handled_by h { got = Cfg.value() }
    got
}
fn made(k: i64) -> CfgHandler { CfgHandler{ value: || k } }
fn ownh(k: i64) -> i64 {
    let h = CfgHandler{ value: || 33 + k }
    ask(h)
}
fn letkey(m: Map[str, i64], i: i64) -> i64 {
    let kw = "b{i % 2}"
    m.get(kw) ?? 0
}
fn ownkey(m: Map[str, i64], kw: str) -> i64 { m.get(kw) ?? 0 }
fn constkey(m: Map[str, i64]) -> i64 { m.get(kw) ?? 0 }
fn constkeyc(m: Map[str, i64], k: i64) -> i64 {
    if k < 0 { return constkeyc(m, k + 1) }
    m.get(kw) ?? 0
}
fn four(a: i64, b: i64, c: i64, d: i64) -> i64 { a * 1000 + b + c * 100 + d }
"""

Named = collections.namedtuple("Named", "name bound uses fresh others body")

# How a list with an element lent out of it is handed on; where in the function's
# last expression the element is read again; and what the list was to begin with.
GIVEN = {
    "an argument": "gone(items)",
    "an own argument": "taken(items)",
    "a field": "second(Rw{ items: items, n: 1 })",
    "an argument, two deep": "idn(gone(items))",
}
AFTER = {
    "arguments": ("i64", "four(@, busy(1), e.a, e.name.len())"),
    "a list's items": ("[i64]", "[@, busy(1), e.a, e.name.len()]"),
    "a tuple's items": ("(i64, i64, i64, i64)", "(@, busy(1), e.a, e.name.len())"),
    "a struct's fields": ("Bx", "Bx{ v: [@, busy(1)], n: e.a * 100 + e.name.len() }"),
}
FROM = {
    "a local": ("k: i64", "    let items = named(k)\n", "k"),
    "a parameter": ("items: [Nm]", "", "named(k)"),
    "a field's list": ("r: Rw", "    let items = r.items\n", "Rw{ items: named(k), n: 1 }"),
}
CALLED = {
    "in place": 'print("{@}")',
    "in a closure": "let f = |q| @\nprint(\"{f(1)} {f(2)}\")",
    "in par_map": 'print("{[1, 2].par_map(|q| @)}")',
    "in a loop": 'for q in 0..2 { print("{@}") }',
}


def handed_on():
    """(cell, the functions it calls) for each way of handing a list on. The
    struct is named in no closure here, nor in a list of lists: the native
    build would keep it in a box, and an element of it is then not lent. What a
    cell calls has a `return` within it, so that it stays a call, and the
    function it calls is the one put in its place."""
    for (g, given), (a, (ret, after)), (f, (params, start, arg)) in itertools.product(GIVEN.items(), AFTER.items(), FROM.items()):
        name = f"handed{list(GIVEN).index(g)}{list(AFTER).index(a)}{list(FROM).index(f)}"
        fn = f"fn {name}({params}) -> {ret} {{\n{start}    let e = items[0]\n    {after.replace('@', given)}\n}}\n"
        fn += f"fn {name}k(k: i64) -> {ret} {{\n    if k < 0 {{ return {name}k(k + 1) }}\n    {name}({arg})\n}}\n"
        for c, call in CALLED.items():
            yield Cell(("a lent element, its list handed on", g, f"{a}, from {f}", c), call.replace("@", f"{name}k(3)") + "\n", ""), fn


# What is kept for a name that has no variable: a handler literal, found by the
# name it was bound to, and a text that is only a map's key, left in the buffer
# it was written into. Each: how it is bound, its uses, the values an inner
# variable of the name gets, what a function put in its caller's place does with
# the same name, and how the uses stand in the body.
NAMED = {
    "a handler, by its name": Named(
        "h",
        {
            "a literal": "let h = CfgHandler{ value: || 7 }\n",
            "a literal that captures": "let k = acc % 10 + 2\nlet h = CfgHandler{ value: || k }\n",
            "a call": "let h = made(4)\n",
        },
        {
            "handed on": "ask(h)",
            "installed": "{\nvar got = 0\nwith Cfg handled_by h { got = Cfg.value() }\ngot\n}",
            "bound again": "{\nlet j = h\nask(j)\n}",
        },
        {
            "a literal": "CfgHandler{ value: || 90 }",
            "a literal that captures": "CfgHandler{ value: || acc % 50 }",
            "a call": "made(60)",
        },
        {"another function's": "ownh(1)", "another's parameter": "ask(made(5))", "a captured name's": "{\nlet k = 300\n@ + k\n}"},
        "^",
    ),
    "a map key, by its name": Named(
        "kw",
        {"a text": 'let kw = "a{i % 2}"\n', "a join": 'let kw = "a" + "{i % 2}"\n'},
        {"read": "(m.get(kw) ?? 0)", "counted": "{\nm.set(kw, (m.get(kw) ?? 0) + 1)\nm.get(kw) ?? 0\n}"},
        {"a text": '"q"', "a built text": '"b{i % 2}"'},
        {
            "another function's": "letkey(m, i)",
            "another's parameter": 'ownkey(m, "q")',
            "a constant": "constkey(m)",
            "a constant, called": "constkeyc(m, 1)",
        },
        'var m: Map[str, i64] = {"a0": 1, "a1": 2, "b0": 30, "b1": 40, "q": 500}\nfor i in 0..3 {\n^}\nprint("{m}")\n',
    ),
}


def by_name():
    for held, n in NAMED.items():
        for (bname, start), (uname, use) in itertools.product(n.bound.items(), n.uses.items()):
            inner = {f"{sname}, {fname}": sh.replace("$", n.name).replace("%", fresh) for sname, sh in SHADOWS.items() for fname, fresh in n.fresh.items()}
            inner |= {k: f"acc = mix(acc, {v})\n" for k, v in n.others.items()}
            for iname, t in inner.items():
                if "m.set" in use and "closure" in iname:
                    continue  # a closure does not change what it captured
                t = t.replace("i > 1", "acc >= 0").replace("@", use)
                body = f"{start}acc = mix(acc, {use})\n{t}acc = mix(acc, {use})\n"
                yield Cell((held, uname, iname, bname), n.body.replace("^", body), "")


Cell = collections.namedtuple("Cell", "keys body tail")

# Cells the Rust command's native build refuses, and the words it does so with.
# Open, S3: docs/known-issues.md, "Refused, not wrong, and still open". The loop
# is compiled twice, with and without the bound's check, and the closure with it.
# Each is built by itself in every pass. Refused in these words, it is left out
# and counted; in others, or built by that command after all, it fails the run.
# A command that is not the Rust one has no exception.
REFUSED = {
    ("bytes, read, step", "shadow", "closure", "head"): "Duplicate definition of identifier: gc_",
    ("bytes, read, step", "shadow", "closure", "after"): "Duplicate definition of identifier: gc_",
}
RUST_BUILT = "Cranelift"  # in the line `grasm build --native` ends with


def leave_out(every, generic, tmp):
    """The cells to run, how many were left out, and how many of REFUSED are not as it says."""
    keep_in, out, other = [], 0, 0
    for c in every:
        if c.keys in REFUSED:
            src, exe = os.path.join(tmp, "one.gr"), os.path.join(tmp, "one.bin")
            with open(src, "w") as f:
                f.write(program([c], generic))
            r = subprocess.run([GRASM, "build", src, "--native", "--no-incremental", "-o", exe], capture_output=True, text=True)
            words = r.stdout + r.stderr
            if r.returncode and REFUSED[c.keys] in words:
                out += 1
                continue
            if r.returncode:
                print(f"REFUSED IN OTHER WORDS: {' / '.join(c.keys)}: {words[:400]}")
                other += 1
                continue
            if RUST_BUILT in words:
                print(f"BUILT AFTER ALL, take it out of REFUSED: {' / '.join(c.keys)}")
                other += 1
        keep_in.append(c)
    return keep_in, out, other


def cells():
    for hname, h in HELD.items():
        reads, writes = h.targets
        where = ["head", "after"] + (["condition"] if "^H" in h.loop else [])
        for reading, touches in ((True, reads), (False, writes)):
            for tname, touch in touches.items():
                for nname, node in {**NODES, **(READ_NODES if reading else {})}.items():
                    if nname == "text" and "\n" in touch:
                        continue  # an interpolation is one line
                    e = node.replace("@", touch)
                    for w in where:
                        put = {"^0": "", "^1": "", "^H": "acc >= 0"}
                        if w == "condition":
                            put["^H"] = f"mix(1, {e}) >= 0"
                        else:
                            put["^0" if w == "head" else "^1"] = f"acc = mix(acc, {e})\n"
                        yield Cell((hname, tname, nname, w), fill(h, put), h.show)
        for sname, shadow in SHADOWS.items():
            t = shadow.replace("$", h.name).replace("%", h.fresh).replace("@", h.use)
            # Ahead of the use, in a block of its own: the use is of the outer.
            for w, put in (("head", {"^0": f"if acc >= 0 {{\n{t}}}\n"}), ("after", {"^1": t})):
                yield Cell((hname, "shadow", sname, w), fill(h, put), h.show)
        for k, t in enumerate(INNER_USE[h.name]):
            for w, at in (("head", "^0"), ("after", "^1")):
                yield Cell((hname, "shadow", f"used {k + 1}", w), fill(h, {at: t}), h.show)
        if h.name == "v":
            for kname, (take, look) in HOLDERS.items():
                put = {"^0": take, "^1": f"acc = mix(acc, {look})\n"}
                yield Cell((hname, "holder", kname, "around"), fill(h, put), h.show)
                put = {"^0": f"if i > 0 {{\n{take}acc = mix(acc, {look})\n}}\n", "^1": f"{take}acc = mix(acc, {look})\n"}
                yield Cell((hname, "holder", kname, "each side"), fill(h, put), h.show)
    for sname, body in SPLICES.items():
        yield Cell(("a whole body", "splice", sname, "-"), body.replace("PTS", PTS) + "\n", "")
    for cell, _ in handed_on():
        yield cell
    yield from by_name()


def fill(h, put):
    t = h.loop
    for k in ("^0", "^1", "^H"):
        t = t.replace(k, put.get(k, "acc >= 0" if k == "^H" else ""))
    return t


def random_cells(rng, n):
    """Two or three touches in one loop, each under two nodes."""
    out = []
    names = list(HELD)
    for _ in range(n):
        hname = rng.choice(names)
        h = HELD[hname]
        put = {"^0": "", "^1": "", "^H": "acc >= 0"}
        for _ in range(rng.randint(2, 3)):
            reads, writes = h.targets
            reading = rng.random() < 0.5
            touch = rng.choice(list((reads if reading else writes).values()))
            for _ in range(2):
                nodes = {**NODES, **(READ_NODES if reading else {})}
                # Two closures deep `try` leaves the closure, not the function.
                nn = rng.choice([k for k in nodes if k not in ("try", "map key", "for header") and not (k == "text" and "\n" in touch)])
                touch = nodes[nn].replace("@", f"({touch})" if "\n" not in touch and not touch.startswith("if") else touch)
            where = rng.choice(["^0", "^1"])
            if "^H" in h.loop and rng.random() < 0.2:
                put["^H"] = f"mix(1, {touch}) >= 0"
            else:
                put[where] += f"acc = mix(acc, {touch})\n"
        out.append(Cell((hname, "random", "random", "-"), fill(h, put), h.show))
    return out


# Every second program is written with names that run together: one that begins
# another, one with the character a joint of two is made with. What is kept
# under a name made of several is then another's, if the joint can be mistaken.
MEET = {
    "Bx": "A", "Pt": "A_b", "Nm": "A_b_c", "Rw": "b_A", "Sh": "A_b_", "Num": "_N", "Nil": "_N_",
    "gone": "a", "taken": "a_b", "busy": "a_b_c", "second": "b_c", "idn": "a_c", "same": "a_c_", "named": "A_b_n",
}


def program(cs, generic=False, meet=False):
    out = [PRELUDE, HELPERS, *dict.fromkeys(fn for _, fn in handed_on())]
    for k, c in enumerate(cs):
        out.append(f"fn c{k}{'[T](zz: T)' if generic else '()'} -> i64 ! str {{\nvar acc = 1\nvar kept: [[i64]] = []\n{c.body}")
        out.append(f'print("{c.tail}")\nacc + kept.len()\n}}\n' if c.tail else "acc + kept.len()\n}\n")
        out.append(f'fn r{k}() {{\nmatch c{k}({0 if generic else ''}) {{\nOk(n) -> print("c{k} {{n}}")\nErr(e) -> print("c{k} failed {{e}}")\n}}\n}}\n')
    out.append("fn one(k: i64) {\nmatch k {\n")
    out.extend(f"{k} -> r{k}()\n" for k in range(len(cs)))
    out.append("_ -> {}\n}\n}\n")
    out.append("fn main() {\nlet a = args()\nif a.len() > 0 {\none(a[0].parse_int() ?? 0)\n} else {\n")
    out.append(f"for k in 0..{len(cs)} {{ one(k) }}\n}}\n}}\n")
    text = "".join(out)
    if meet:
        text = re.sub(r"\b(" + "|".join(MEET) + r")\b", lambda m: MEET[m[1]], text)
    return text


def said(r):
    """What a run said, without a panic's trace, which only one engine has."""
    if r is None:
        return "timed out"
    err = [l for l in r.stderr.splitlines() if l.startswith("panic")]
    return f"{r.stdout}{' '.join(err)}\nexit {r.returncode}"


def run(cmd, env=None):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60, env={**os.environ, **(env or {})})
    except subprocess.TimeoutExpired:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=400, help="random cells after the grid")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--per", type=int, default=40, help="cells in a program")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--generic", action="store_true", help="only the pass with every cell in a generic function, whose body the checker leaves without types")
    ap.add_argument("--plain", action="store_true", help="only the pass without")
    ap.add_argument("--stop", action="store_true", help="at the first wrong answer")
    a = ap.parse_args()
    passes = [False] * (not a.generic) + [True] * (not a.plain)
    return max(one_pass(a, generic) for generic in passes)


def one_pass(a, generic):
    print("every cell in a generic function" if generic else "every cell in a function of its own")
    grid = list(cells())
    every = grid + random_cells(random.Random(a.seed), a.count)
    tmp = tempfile.mkdtemp(prefix="grasm_fuzz_held_")
    planned = len(every)
    known = {c.keys for c in every} & set(REFUSED)
    every, left_out, other = leave_out(every, generic, tmp)
    other += len(REFUSED) - len(known)  # a key of REFUSED that names no cell
    # Cells that write are the ones that may panic; together, they cost a run
    # apiece only where they are.
    calm = [c for c in every if c.keys[1] in LIST_T[0] or c.keys[1] in BYTES_T[0] or c.keys[1] in STR_T[0] or c.keys[1] in ("shadow", "holder")]
    rest = [c for c in every if c not in set(calm)]
    ran, wrong, panicked = [collections.Counter() for _ in range(4)], 0, 0
    unbuilt = 0
    for group in (calm, rest):
        for at in range(0, len(group), a.per):
            cs = group[at : at + a.per]
            src = os.path.join(tmp, "p.gr")
            with open(src, "w") as f:
                f.write(program(cs, generic, meet=at // a.per % 2 == 1))
            want = run([GRASM, "run", src])
            if want is not None and want.returncode not in (0, 101):
                print(f"NOT RUN: {want.stderr[:600]}")
                keep(src, tmp, f"refused{at}")
                unbuilt += 1
                continue
            exe = os.path.join(tmp, "p.bin")
            built = subprocess.run([GRASM, "build", src, "--native", "-o", exe], capture_output=True, text=True)
            if built.returncode:
                print(f"NOT BUILT: {(built.stdout + built.stderr)[:600]}")
                keep(src, tmp, f"unbuilt{at}")
                unbuilt += 1
                continue
            got = run([exe], SCRIBBLE)
            bad = []
            if want is None or want.returncode == 101 or said(want) != said(got):
                for k, c in enumerate(cs):
                    w, g = run([GRASM, "run", src, "--", str(k)]), run([exe, str(k)], SCRIBBLE)
                    panicked += w is not None and w.returncode == 101
                    if said(w) != said(g):
                        bad.append((k, c, said(w), said(g)))
            for c in cs:
                for i, k in enumerate(c.keys):
                    ran[i][k] += 1
            for k, c, w, g in bad:
                wrong += 1
                if wrong <= 60:
                    print(f"WRONG {' / '.join(c.keys)}\n   run    {w!r}\n   native {g!r}"[:700])
            if bad:
                print(f"   kept: {keep(src, tmp, f'wrong{at}')}")
                if a.stop:
                    report(ran, planned, wrong, unbuilt, panicked, left_out)
                    return 1
    missing = report(ran, planned, wrong, unbuilt, panicked, left_out)
    if other:
        print(f"not refused as REFUSED says: {other}")
    if not a.keep and not wrong and not unbuilt:
        shutil.rmtree(tmp, ignore_errors=True)
    # Every cell was compared, or left out by name.
    short = sum(ran[0].values()) + left_out != planned
    return 1 if wrong or unbuilt or missing or other or short else 0


def keep(src, tmp, name):
    to = os.path.join(tmp, f"{name}_{abs(hash(src)) % 1000}_{len(os.listdir(tmp))}.gr")
    shutil.copy(src, to)
    return to


def report(ran, planned, wrong, unbuilt, panicked, left_out):
    rows = [
        ("held", [*HELD, "a whole body", "a lent element, its list handed on", *NAMED]),
        ("touched", [*LIST_T[0], *LIST_T[1], *BYTES_T[0], *BYTES_T[1], *STR_T[0], *STR_T[1], "shadow", "holder", "splice", *GIVEN, *(u for n in NAMED.values() for u in n.uses)]),
        ("inside", [*NODES, *READ_NODES, *SHADOWS, *HOLDERS, *SPLICES, *(f"{a}, from {f}" for a in AFTER for f in FROM), *dict.fromkeys(c.keys[2] for c in by_name())]),
        ("where", ["head", "after", "condition", "around", "each side", *CALLED, *(b for n in NAMED.values() for b in n.bound)]),
    ]
    missing = 0
    for (title, names), count in zip(rows, ran):
        print(f"{title}:")
        for n in dict.fromkeys(names):
            missing += not count[n]
            print(f"  {count[n]:5}  {n}")
    total = sum(ran[0].values())
    print(f"cells: {total} of {planned}   wrong: {wrong}   left out, known to be refused: {left_out}   programs refused: {unbuilt}   cells that panic: {panicked}   empty rows: {missing}")
    return missing


if __name__ == "__main__":
    sys.exit(main())
