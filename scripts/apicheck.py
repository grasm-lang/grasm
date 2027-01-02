#!/usr/bin/env python3
"""What a program could meet when the libraries go from one commit to another.

    python3 scripts/apicheck.py OLD [NEW]

A patch release may not stop a program from compiling (docs/stability.md). For
each library under packages/ that differs between the two commits (NEW is the
checked-out tree if it is left out) this names every

- dependency that it gained: a program with a package of that name, or with a
  type of one of that package's types' names, no longer compiles;
- type that is new: type names are global to a program;
- type or public signature that changed or is gone, as `grasm api` prints them.

A type that no public function takes or gives, itself or inside another, is the
library's own state: a change of its fields is printed and not counted.
A new public function is allowed: it is reached by its module's name. Packages
with a `main` are programs and have no callers. It is no gate, as it needs the
commit of the last release. Exit 1 if anything is named, or nothing was read.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRASM = os.path.abspath(os.environ.get("GRASM", ROOT + "/target/release/grasm"))


def run(*args):
    r = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        sys.exit(f"{' '.join(args)}: {(r.stdout + r.stderr)[:500]}")
    return r.stdout


def read(tree, package):
    "(dependencies, types, public functions) of a package, or None for a program or nothing."
    d = f"{tree}/packages/{package}"
    if not os.path.exists(d + "/grasm.toml") or not os.path.isdir(d + "/src"):
        return None
    sources = sorted(os.path.join(at, f) for at, _, files in os.walk(d + "/src") for f in files if f.endswith(".gr"))
    if any(re.search(r"^fn main\(", open(f).read(), re.M) for f in sources):
        return None
    table = re.search(r"^\[dependencies\]\n(.*?)(?=^\[|\Z)", open(d + "/grasm.toml").read(), re.M | re.S)
    needs = set(re.findall(r'^"?([\w-]+)"?\s*=', table[1], re.M)) if table else set()
    types, functions = {}, {}
    for f in sources:
        for line in run(GRASM, "api", f).splitlines():
            _, name, text = line.split("\t", 2)
            at = os.path.relpath(f, d + "/src") + " " + name
            (functions if text.startswith("pub ") else types)[at] = text
    return needs, types, functions


def reached(types, functions):
    "The types that a caller can hold: those in a public signature, and those inside them."
    of = {name.split()[-1]: text.split("=", 1)[1] for name, text in types.items()}
    got, left = set(), " ".join(functions.values())
    while new := {n for n in re.findall(r"\w+", left) if n in of} - got:
        got |= new
        left = " ".join(of[n] for n in new)
    return got


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    old, new = sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None
    changed = run("git", "diff", "--name-only", old, *([new] if new else []), "--", "packages").split("\n")
    packages = sorted({f.split("/")[1] for f in changed if f.count("/") > 1})
    found, inner, libraries = [], [], 0
    with tempfile.TemporaryDirectory() as where:
        trees = []
        for n, commit in enumerate((old, new)):
            if commit is None:
                trees.append(ROOT)
                continue
            d = f"{where}/{n}"
            os.mkdir(d)
            tar = subprocess.run(["git", "archive", commit, "packages"], capture_output=True, cwd=ROOT, check=True).stdout
            subprocess.run(["tar", "-x", "-C", d], input=tar, check=True)
            trees.append(d)
        for p in packages:
            a, b = (read(tree, p) for tree in trees)
            if a is None:
                continue
            libraries += 1
            if b is None:
                found.append(f"{p}: is no library any more")
                continue
            found += [f"{p}: new dependency {n}" for n in sorted(b[0] - a[0])]
            found += [f"{p}: new type {n}" for n in sorted(b[1].keys() - a[1].keys())]
            seen = reached(a[1], a[2]) | reached(b[1], b[2])
            for x, y in zip(a[1:], b[1:]):
                for n in sorted(x):
                    if x[n] != y.get(n):
                        own = x is a[1] and n.split()[-1] not in seen
                        (inner if own else found).append(f"{p}: {n}\n    was {x[n]}\n    is  {y.get(n, 'gone')}")
    for title, those in (("the library's own state, not counted:", inner), ("for a program to meet:", found)):
        if those:
            print(title, *those, sep="\n")
    print(f"libraries compared: {libraries}   named: {len(found)}")
    sys.exit(1 if found or not libraries else 0)


main()
