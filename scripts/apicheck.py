#!/usr/bin/env python3
"""What a program could meet when the libraries go from one commit to another.

    python3 scripts/apicheck.py OLD [NEW]

A patch release may not stop a program from compiling (docs/stability.md). For
each library under packages/ that differs between the two commits (NEW is the
checked-out tree if it is left out), itself or in what it depends on, this names
every

- package that it gained, as a dependency or as a dependency's own, however far
  down: a program with a package of that name, or with a type named as one of
  that package's types, no longer compiles;
- type that is new: type names are global to a program;
- type or public signature that changed or is gone, as `grasm api` prints them.

A type that no public function takes or gives, itself or inside another, is the
library's own state: a change of its fields is printed and not counted.
A new public function is allowed: it is reached by its module's name. Packages
with a `main` are programs and have no callers. It is no gate, as it needs the
commit of the last release. Exit 1 if anything is named, or nothing was read.

It first holds every manifest against the sources beside it, in both commits: a
package that is imported and is not among the dependencies read is an error, so
that no dependency goes unnamed because the manifests were not understood.
"""
import os
import re
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRASM = os.path.abspath(os.environ.get("GRASM", ROOT + "/target/release/grasm"))


def run(*args):
    r = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        sys.exit(f"{' '.join(args)}: {(r.stdout + r.stderr)[:500]}")
    return r.stdout


def sources(tree, package):
    at = f"{tree}/packages/{package}/src"
    return sorted(os.path.join(d, f) for d, _, files in os.walk(at) for f in files if f.endswith(".gr"))


def manifests(tree):
    "What each package under packages/ names as a dependency, each import among them."
    needs, held = {}, 0
    for p in sorted(os.listdir(tree + "/packages")):
        manifest = f"{tree}/packages/{p}/grasm.toml"
        if not os.path.exists(manifest):
            continue
        with open(manifest, "rb") as f:
            needs[p] = set(tomllib.load(f).get("dependencies", {}))
    for p in needs:
        files = sources(tree, p)
        own = {os.path.basename(f)[:-3] for f in files}
        for f in files:
            for name in re.findall(r"^import (\w+)", open(f).read(), re.M):
                if name in needs and name not in own:
                    held += 1
                    if name not in needs[p]:
                        sys.exit(f"{f}: imports {name}, which was not read from its manifest")
    if not held:
        sys.exit(f"{tree}: no import was held against a manifest")
    return needs, held


def below(needs, package):
    "Every package that one brings with it, however far down."
    got, left = set(), [package]
    while left:
        for n in needs.get(left.pop(), ()):
            if n not in got:
                got.add(n)
                left.append(n)
    return got


def read(tree, package):
    "(types, public functions) of a package, or None for a program or nothing."
    files = sources(tree, package)
    if not files or any(re.search(r"^fn main\(", open(f).read(), re.M) for f in files):
        return None
    types, functions = {}, {}
    for f in files:
        for line in run(GRASM, "api", f).splitlines():
            _, name, text = line.split("\t", 2)
            at = os.path.relpath(f, f"{tree}/packages/{package}/src") + " " + name
            (functions if text.startswith("pub ") else types)[at] = text
    return types, functions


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
    packages = {f.split("/")[1] for f in changed if f.count("/") > 1}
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
        (was, held_was), (now, held) = (manifests(tree) for tree in trees)
        brings = {p: below(now, p) - below(was, p) for p in was}
        for p in sorted(packages | {p for p in brings if brings[p]}):
            a, b = (read(tree, p) for tree in trees)
            if a is None:
                continue
            libraries += 1
            if b is None:
                found.append(f"{p}: is no library any more")
                continue
            for n in sorted(brings.get(p, ())):
                names = sorted(t.split()[-1] for t in (read(trees[1], n) or [{}])[0])
                found.append(f"{p}: brings the package {n}, types: {', '.join(names) or 'none'}")
            found += [f"{p}: new type {n}" for n in sorted(b[0].keys() - a[0].keys())]
            seen = reached(*a) | reached(*b)
            for x, y in zip(a, b):
                for n in sorted(x):
                    if x[n] != y.get(n):
                        own = x is a[0] and n.split()[-1] not in seen
                        (inner if own else found).append(f"{p}: {n}\n    was {x[n]}\n    is  {y.get(n, 'gone')}")
    for title, those in (("the library's own state, not counted:", inner), ("for a program to meet:", found)):
        if those:
            print(title, *those, sep="\n")
    print(f"libraries compared: {libraries}   imports held against manifests: {held_was} and {held}   named: {len(found)}")
    sys.exit(1 if found or not libraries else 0)


main()
