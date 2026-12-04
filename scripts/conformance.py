#!/usr/bin/env python3
"""The specification's conformance suite, over the command
(docs/self-hosting.md §6.36, decision (Q3)): `crates/grasm_spec/tests/
conformance.rs` ported from the Rust interpreter, in-process, to `grasm run`
and `grasm test`, so that it runs with no cargo and holds whichever command
`GRASM=` names -- the stage-2 command at the cutover.

Two obligations, as before, and the specification cannot drift from the
implementation without one of them failing:

1. Every program in `spec/conformance/` behaves exactly as its `//! expect:`
   header declares: run by `GRASM run FILE` from an empty directory with stdin
   closed, or for `test-output` by `GRASM test FILE --seed 1234 --cases 500`
   (the in-process harness's seed and count), and judged as the harness
   judged it -- output (exit 0, stdout the lines), output-failing (a non-zero
   exit, the lines on stdout, or on stdout then stderr: the fault the harness
   appended to the text is on stderr, [E-PANIC-EXIT]), error (each needle in
   the diagnostics), panic (exit 101, each needle in the text), test-output
   (each needle in the report).
2. Every normative tag in `spec/*.md` has a conformance program, and every
   program names a tag that exists.

And the eight checks of the documents beside them: file names match tags,
the tutorial's runnable blocks compile and run, the stability tally and
headings, the stability policy's three levels, and the language pack current
and context-sized. Each check's count is printed and the totals asserted, so
a suite that found nothing fails.

    GRASM=<grasm> python3 scripts/conformance.py
"""

import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "spec")
GRASM = os.environ.get("GRASM") or os.path.join(ROOT, "target", "release", "grasm")
sys.path.insert(0, os.path.join(ROOT, "scripts", "lib"))
import fresh  # noqa: E402

FAILURES = []


def fail(msg):
    FAILURES.append(msg)


def parse_case(path):
    src = open(path, encoding="utf-8").read()
    if src.startswith("﻿"):
        src = src[1:]
    name = os.path.basename(path)
    tag = kind = None
    lines = []
    for line in src.splitlines():
        if not line.startswith("//!"):
            if tag is not None:
                break
            continue
        rest = line[3:]
        rest = rest[1:] if rest.startswith(" ") else rest
        if rest.startswith("tag:"):
            tag = rest[4:].strip()
        elif rest.startswith("expect:"):
            kind = rest[7:].strip()
        else:
            lines.append(rest)
    if tag is None:
        sys.exit(f"{name}: missing `//! tag:` header")
    if kind not in ("output", "output-failing", "error", "panic", "test-output"):
        sys.exit(f"{name}: unknown expectation `{kind}`")
    return {"name": name, "tag": tag, "kind": kind, "lines": lines, "path": path, "source": src}


def all_cases():
    d = os.path.join(SPEC, "conformance")
    paths = sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".gr"))
    if not paths:
        sys.exit(f"no conformance programs found in {d}")
    return [parse_case(p) for p in paths]


def declared_tags():
    tags = set()
    for doc in ("grammar.md", "types.md", "semantics.md", "library.md"):
        text = open(os.path.join(SPEC, doc), encoding="utf-8").read()
        for m in re.finditer(r"\*\*\[([A-Z0-9-]+)\]\*\*", text):
            tags.add(m.group(1))
    if not tags:
        sys.exit("no normative tags found in spec/*.md")
    return tags


def run(args, cwd):
    p = subprocess.run([GRASM] + args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def behaves(cases, work):
    for c in cases:
        name, kind, lines = c["name"], c["kind"], c["lines"]
        if kind == "test-output":
            code, out, err = run(["test", c["path"], "--seed", "1234", "--cases", "500"], work)
            report = out + err
            if code not in (0, 1):
                fail(f"{name}: `grasm test` exited {code}: {err[:300]!r}")
                continue
            for needle in lines:
                if needle.strip() not in report:
                    fail(f"{name}: test report missing {needle.strip()!r}\n  actual: {report[:600]!r}")
            continue
        code, out, err = run(["run", c["path"]], work)
        want = "\n".join(lines)
        if kind in ("output", "output-failing"):
            got = out.rstrip("\n")
            if got != want and kind == "output-failing" and code != 0:
                got = (out + err).rstrip("\n")
            if got != want:
                fail(f"{name}: output mismatch\n  expected: {want!r}\n  actual:   {got!r}\n  stderr: {err[:300]!r}")
            if kind == "output" and code != 0:
                fail(f"{name}: expected exit 0, got {code}: {err[:300]!r}")
            if kind == "output-failing" and code == 0:
                fail(f"{name}: expected a non-zero exit, got 0")
        elif kind == "error":
            if code == 0:
                fail(f"{name}: expected a compile error, but it compiled and ran")
                continue
            for needle in lines:
                if needle not in err:
                    fail(f"{name}: diagnostics missing {needle!r}\n  actual: {err[:600]!r}")
        elif kind == "panic":
            if code != 101:
                fail(f"{name}: expected exit 101 (panic), got {code}; stderr: {err[:300]!r}")
            for needle in lines:
                if needle not in out + err:
                    fail(f"{name}: panic message missing {needle!r}\n  actual: {(out + err)[:300]!r}")


def tutorial_programs():
    text = open(os.path.join(ROOT, "docs", "tutorial.md"), encoding="utf-8").read().splitlines()
    out, cur = [], None
    for i, line in enumerate(text):
        width = len(line) - len(line.lstrip("`"))
        if width >= 3:
            if cur is not None and width >= cur[1]:
                if cur[3]:
                    out.append((cur[0], "\n".join(cur[2])))
                cur = None
                continue
            if cur is None:
                info = line[width:].strip()
                cur = (i + 2, width, [], info in ("", "grasm"))
                continue
        if cur is not None:
            cur[2].append(line)
    out = [(n, s) for n, s in out if "import " not in s and "[package]" not in s]
    out = [(n, s) for n, s in out if "fn " in s or 'test "' in s or 'bench "' in s]
    return [(n, s if "fn main(" in s else s + "\n\nfn main() {\n}\n") for n, s in out]


def tutorial(work):
    programs = tutorial_programs()
    if len(programs) < 12:
        fail(f"expected the tutorial to contain runnable programs, found {len(programs)}")
    for n, src in programs:
        p = os.path.join(work, f"tutorial_{n}.gr")
        open(p, "w", encoding="utf-8").write(src)
        sub = ["test", p] if ('test "' in src or 'bench "' in src) else ["run", p]
        code, out, err = run(sub, work)
        if code != 0:
            fail(f"docs/tutorial.md:{n}: `grasm {sub[0]}` exited {code}: {err[:300]}\n{src}")
    return len(programs)


def stability_levels():
    out = {}
    for line in open(os.path.join(SPEC, "stability.md"), encoding="utf-8").read().splitlines():
        if not line.startswith("- `"):
            continue
        rest = line[3:]
        if "`" not in rest:
            sys.exit(f"malformed stability entry: {line}")
        tag, tail = rest.split("`", 1)
        level = tail.replace(" — ", "", 1).strip() if tail.startswith(" — ") else tail.strip()
        if tag in out:
            sys.exit(f"`{tag}` is listed twice in spec/stability.md (first as {out[tag]})")
        out[tag] = level
    return out


def documents(cases, declared):
    covered = {c["tag"] for c in cases}
    uncovered = sorted(declared - covered)
    if uncovered:
        fail(f"{len(uncovered)} normative clause(s) have no conformance program:\n  " + "\n  ".join(uncovered))
    orphans = [f"{c['name']} claims tag `{c['tag']}`" for c in cases if c["tag"] not in declared]
    if orphans:
        fail("conformance programs reference tags that no longer exist in spec/*.md:\n  " + "\n  ".join(orphans))
    mism = [f"{c['name']} declares tag `{c['tag']}`" for c in cases if c["name"][:-3] != c["tag"]]
    if mism:
        fail("file names must match their tag so coverage is greppable:\n  " + "\n  ".join(mism))
    levels = stability_levels()
    count = lambda w: sum(1 for v in levels.values() if v == w)  # noqa: E731
    want = (f"Today: {count('stable')} stable, {count('provisional')} provisional, "
            f"{count('experimental')} experimental, of {len(levels)}.")
    text = open(os.path.join(SPEC, "stability.md"), encoding="utf-8").read()
    line = next((l for l in text.splitlines() if l.startswith("Today: ")), None)
    if line != want:
        fail(f"spec/stability.md's own tally is wrong: {line!r}, the listing says {want!r}")
    missing = sorted(t for t in declared if t not in levels)
    if missing:
        fail(f"{len(missing)} clause(s) have no stability level:\n  " + "\n  ".join(missing))
    orphaned = sorted(t for t in levels if t not in declared)
    if orphaned:
        fail(f"{len(orphaned)} stability entr(ies) name a clause that does not exist:\n  " + "\n  ".join(orphaned))
    bad = sorted(f"{k} = {v!r}" for k, v in levels.items() if v not in ("stable", "provisional", "experimental"))
    if bad:
        fail("unknown stability level(s):\n  " + "\n  ".join(bad))
    policy = open(os.path.join(ROOT, "docs", "stability.md"), encoding="utf-8").read()
    for level in ("stable", "provisional", "experimental"):
        if f"**`{level}`**" not in policy:
            fail(f"docs/stability.md does not define the `{level}` level")
    section, wrong = None, []
    for l in text.splitlines():
        if l.startswith("## "):
            section = l[3:].strip().lower()
            continue
        if not l.startswith("- `") or "` — " not in l:
            continue
        tag, level = l[3:].split("` — ", 1)
        if section is not None and section != level.strip():
            wrong.append(f"`{tag}` is `{level.strip()}` but sits under `## {section}`")
    if wrong:
        fail(f"{len(wrong)} clause(s) are filed under the wrong heading in spec/stability.md:\n  " + "\n  ".join(wrong))
    dist = os.path.join(ROOT, "dist")

    def read(n):
        p = os.path.join(dist, n)
        if not os.path.exists(p):
            fail(f"dist/{n} is missing -- regenerate it with scripts/language_pack.sh")
            return ""
        return open(p, encoding="utf-8").read()
    pack = read("grasm-language-pack.md")
    areas = ("grammar", "types", "semantics", "library")
    parts = {a: read(f"grasm-conformance-{a}.md") for a in areas}
    conf = "\n".join(parts.values())
    for tag in sorted(declared):
        if f"[{tag}]" not in pack:
            fail(f"the language pack is missing clause `{tag}` -- regenerate it")
    for c in cases:
        if f"`{c['name']}`" not in conf:
            fail(f"no conformance part carries program `{c['name']}` -- regenerate them")
    if os.path.exists(os.path.join(dist, "grasm-conformance-misc.md")):
        fail("dist/grasm-conformance-misc.md exists: a clause tag starts with a letter that is not G, T, E or L")
    if len(pack.encode()) >= 200_000:
        fail(f"the language definition has grown to {len(pack.encode())} bytes -- it must stay context-sized")
    for a, part in parts.items():
        if len(part.encode()) >= 200_000:
            fail(f"dist/grasm-conformance-{a}.md has grown to {len(part.encode())} bytes -- split that area further")
    return len(levels)


def main():
    fresh.fresh_or_stop(GRASM)
    if not os.access(GRASM, os.X_OK):
        sys.exit(f"error: {GRASM} is not an executable")
    cases = all_cases()
    declared = declared_tags()
    work = tempfile.mkdtemp(prefix="conformance.")
    behaves(cases, os.path.join(work))
    tw = os.path.join(work, "tutorial")
    os.makedirs(tw)
    ntut = tutorial(tw)
    nlev = documents(cases, declared)
    for f in FAILURES:
        print(f)
        print()
    kinds = {}
    for c in cases:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"programs: {len(cases)}   tags: {len(declared)}   tutorial programs: {ntut}   "
          f"stability entries: {nlev}   failures: {len(FAILURES)}")
    print("   ".join(f"{k}: {v}" for k, v in sorted(kinds.items())))
    if len(cases) != len(declared) and not FAILURES:
        FAILURES.append("the programs and the tags do not pair one to one")
    sys.exit(1 if FAILURES else 0)


if __name__ == "__main__":
    main()
